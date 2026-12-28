"""Sequential non-blocking file conversion queue driven by QProcess."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from markfunnel.file_utils import (
    build_unique_output_path,
    check_output_directory_writable,
    normalize_path_key,
    safe_file_size,
    strip_ansi,
)
from markfunnel.formats import get_required_extra_for_path
from markfunnel.paths import get_app_dir, get_markitdown_exe_path


class ConversionStatus(str, Enum):
    """Lifecycle status for a queued file."""

    PENDING = "pending"
    CONVERTING = "converting"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ConversionItem:
    """Represents a single file added to the conversion queue."""

    id: str
    input_path: Path
    file_size: int = -1
    status: ConversionStatus = ConversionStatus.PENDING
    output_path: Path | None = None
    error_message: str = ""
    details: str = ""
    required_extra: str | None = None


def _friendly_conversion_error(
    raw_output: str,
    exit_code: int,
    required_extra: str | None,
) -> str:
    """Summarize markitdown.exe failures into clear, actionable English messages."""
    lower = raw_output.lower()

    if any(
        token in lower
        for token in ("missingdependencyexception", "no module named", "not installed")
    ):
        if required_extra:
            return (
                f"Required component '{required_extra}' is missing. "
                "Install it from Settings or accept the install prompt."
            )
        return (
            "A required MarkItDown dependency is missing. "
            "Open Settings to install missing components or repair the runtime."
        )

    if "ffmpeg" in lower:
        return (
            "Audio conversion failed because FFmpeg may be missing or not on PATH. "
            "Install FFmpeg separately and try again."
        )

    if any(token in lower for token in ("permission denied", "access is denied", "winerror 5")):
        return "Permission denied while reading the source file or writing the Markdown output."

    if any(token in lower for token in ("file not found", "no such file")):
        return "The source file or a required helper tool could not be found."

    if required_extra == "audio-transcription" and any(
        token in lower
        for token in ("connection", "network", "dns", "timed out", "request failed", "offline")
    ):
        return (
            "Audio transcription requires an active internet connection. "
            "Check your connection and try again."
        )

    if any(token in lower for token in ("encrypted", "password")):
        return "This file appears to be password-protected or encrypted."

    last_line = ""
    for line in reversed(raw_output.splitlines()):
        stripped = line.strip()
        if stripped:
            last_line = stripped
            break

    if last_line:
        return f"Conversion failed (code {exit_code}): {last_line}"
    return f"Conversion failed (exit code {exit_code})."


class ConversionQueue(QObject):
    """Converts queued files one at a time using markitdown.exe as a separate process."""

    item_updated = Signal(str)  # item_id
    queue_changed = Signal()
    conversion_started = Signal(int)  # total items to process in this run
    progress_changed = Signal(int, int)  # (completed, total)
    conversion_finished = Signal(int, int, bool)  # (succeeded, failed, cancelled)
    log_line = Signal(str, bool)  # (message, is_error)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._items: list[ConversionItem] = []
        self._items_by_id: dict[str, ConversionItem] = {}

        self._process: QProcess | None = None
        self._running = False
        self._cancelled = False
        self._step_completed = False

        self._run_queue_ids: list[str] = []
        self._run_total = 0
        self._run_succeeded = 0
        self._run_failed = 0
        self._current_item: ConversionItem | None = None
        self._current_output_path: Path | None = None
        self._markitdown_exe: Path = get_markitdown_exe_path()

        self._stdout_buffer = ""
        self._stderr_buffer = ""
        self._captured_output: list[str] = []

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def items(self) -> list[ConversionItem]:
        return list(self._items)

    def get_item(self, item_id: str) -> ConversionItem | None:
        return self._items_by_id.get(item_id)

    def pending_count(self) -> int:
        return sum(1 for item in self._items if item.status == ConversionStatus.PENDING)

    def failed_count(self) -> int:
        return sum(1 for item in self._items if item.status == ConversionStatus.FAILED)

    def has_pending_or_retryable(self) -> bool:
        return any(
            item.status in (ConversionStatus.PENDING, ConversionStatus.FAILED, ConversionStatus.CANCELLED)
            for item in self._items
        )

    def add_files(self, paths: Iterable[Path | str]) -> list[ConversionItem]:
        """Add valid non-duplicate file paths to the queue and return newly added items."""
        existing_keys = {normalize_path_key(item.input_path) for item in self._items}
        added: list[ConversionItem] = []

        for raw in paths:
            candidate = Path(raw)
            try:
                resolved = candidate.resolve()
            except OSError:
                resolved = candidate

            key = normalize_path_key(resolved)
            if key in existing_keys:
                continue
            existing_keys.add(key)

            extra = get_required_extra_for_path(resolved)
            item = ConversionItem(
                id=uuid.uuid4().hex,
                input_path=resolved,
                file_size=safe_file_size(resolved),
                status=ConversionStatus.PENDING,
                required_extra=extra.id if extra is not None else None,
            )
            self._items.append(item)
            self._items_by_id[item.id] = item
            added.append(item)

        if added:
            self.queue_changed.emit()
        return added

    def remove_item(self, item_id: str) -> bool:
        """Remove an item unless it is currently being converted."""
        item = self._items_by_id.get(item_id)
        if item is None or item.status == ConversionStatus.CONVERTING:
            return False

        self._items = [entry for entry in self._items if entry.id != item_id]
        del self._items_by_id[item_id]
        if item_id in self._run_queue_ids:
            self._run_queue_ids.remove(item_id)
        self.queue_changed.emit()
        return True

    def clear_all(self) -> None:
        """Remove all items when no conversion is running."""
        if self._running:
            return
        self._items.clear()
        self._items_by_id.clear()
        self.queue_changed.emit()

    def clear_completed(self) -> None:
        """Remove succeeded items from the queue."""
        remaining = [item for item in self._items if item.status != ConversionStatus.SUCCEEDED]
        if len(remaining) == len(self._items):
            return
        self._items = remaining
        self._items_by_id = {item.id: item for item in remaining}
        self.queue_changed.emit()

    def reset_failed(self) -> int:
        """Mark failed or cancelled items back to pending so they can be retried."""
        count = 0
        for item in self._items:
            if item.status in (ConversionStatus.FAILED, ConversionStatus.CANCELLED):
                item.status = ConversionStatus.PENDING
                item.error_message = ""
                item.details = ""
                item.output_path = None
                self.item_updated.emit(item.id)
                count += 1
        if count:
            self.queue_changed.emit()
        return count

    def start(self, markitdown_exe: Path | None = None) -> bool:
        """Start converting all pending items sequentially via QProcess."""
        if self._running:
            return False

        pending_ids = [item.id for item in self._items if item.status == ConversionStatus.PENDING]
        if not pending_ids:
            return False

        self._markitdown_exe = markitdown_exe if markitdown_exe is not None else get_markitdown_exe_path()
        self._running = True
        self._cancelled = False
        self._run_queue_ids = pending_ids
        self._run_total = len(pending_ids)
        self._run_succeeded = 0
        self._run_failed = 0
        self._current_item = None
        self._current_output_path = None

        self.conversion_started.emit(self._run_total)
        self.progress_changed.emit(0, self._run_total)
        self._process_next()
        return True

    def cancel(self) -> None:
        """Stop the current conversion and leave remaining queued items pending."""
        if not self._running:
            return
        self._cancelled = True
        self.log_line.emit("Stopping conversion queue...", True)
        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.terminate()
            if not self._process.waitForFinished(1200):
                self._process.kill()

    def shutdown(self) -> None:
        """Terminate any active markitdown.exe process when closing the app."""
        self.cancel()
        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(1500)

    def _process_next(self) -> None:
        if self._cancelled or not self._run_queue_ids:
            self._finish_run()
            return

        item_id = self._run_queue_ids.pop(0)
        item = self._items_by_id.get(item_id)
        if item is None:
            self._process_next()
            return

        self._current_item = item
        self._current_output_path = None
        self._step_completed = False
        self._stdout_buffer = ""
        self._stderr_buffer = ""
        self._captured_output = []

        # Validate source file and output folder permissions before launching subprocess.
        if not item.input_path.is_file():
            self._mark_item_failed(item, "Source file no longer exists or is inaccessible.", "")
            self._process_next()
            return

        if not self._markitdown_exe.is_file():
            self._mark_item_failed(
                item,
                "MarkItDown executable is missing. Open Settings to repair the installation.",
                str(self._markitdown_exe),
            )
            self._process_next()
            return

        writable, write_error = check_output_directory_writable(item.input_path.parent)
        if not writable:
            self._mark_item_failed(item, write_error, "")
            self._process_next()
            return

        output_path = build_unique_output_path(item.input_path)
        self._current_output_path = output_path

        item.status = ConversionStatus.CONVERTING
        item.output_path = output_path
        item.error_message = ""
        item.details = ""
        self.item_updated.emit(item.id)
        self.log_line.emit(f"Converting {item.input_path.name} -> {output_path.name}", False)

        process = QProcess(self)
        process.setWorkingDirectory(str(get_app_dir()))

        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUTF8", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        process.setProcessEnvironment(env)

        process.readyReadStandardOutput.connect(self._on_ready_stdout)
        process.readyReadStandardError.connect(self._on_ready_stderr)
        process.finished.connect(self._on_process_finished)
        process.errorOccurred.connect(self._on_process_error)

        self._process = process
        process.start(
            str(self._markitdown_exe),
            [str(item.input_path), "-o", str(output_path)],
        )

    def _on_ready_stdout(self) -> None:
        if self._process is None:
            return
        chunk = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._consume_chunk(chunk, is_error=False)

    def _on_ready_stderr(self) -> None:
        if self._process is None:
            return
        chunk = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace")
        self._consume_chunk(chunk, is_error=True)

    def _consume_chunk(self, chunk: str, is_error: bool) -> None:
        if not chunk:
            return
        normalized = chunk.replace("\r\n", "\n").replace("\r", "\n")
        if is_error:
            self._stderr_buffer += normalized
            lines = self._stderr_buffer.split("\n")
            self._stderr_buffer = lines.pop()
        else:
            self._stdout_buffer += normalized
            lines = self._stdout_buffer.split("\n")
            self._stdout_buffer = lines.pop()

        for raw_line in lines:
            clean = strip_ansi(raw_line).strip()
            if clean:
                self._captured_output.append(clean)
                self.log_line.emit(clean, is_error)

    def _flush_buffers(self) -> None:
        if self._stdout_buffer:
            clean = strip_ansi(self._stdout_buffer).strip()
            self._stdout_buffer = ""
            if clean:
                self._captured_output.append(clean)
                self.log_line.emit(clean, False)

        if self._stderr_buffer:
            clean = strip_ansi(self._stderr_buffer).strip()
            self._stderr_buffer = ""
            if clean:
                self._captured_output.append(clean)
                self.log_line.emit(clean, True)

    def _on_process_error(self, error: QProcess.ProcessError) -> None:
        if self._step_completed or self._process is None:
            return
        if error != QProcess.ProcessError.FailedToStart:
            return

        self._step_completed = True
        error_text = self._process.errorString()
        self._cleanup_process()

        item = self._current_item
        self._current_item = None
        if item is not None:
            if self._cancelled:
                item.status = ConversionStatus.CANCELLED
                item.error_message = "Cancelled by user."
                item.output_path = None
                self.item_updated.emit(item.id)
            else:
                self._remove_partial_output(self._current_output_path)
                self._mark_item_failed(
                    item,
                    f"Could not start markitdown.exe: {error_text}",
                    error_text,
                )

        self._process_next()

    def _on_process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        if self._step_completed:
            return
        self._step_completed = True

        self._on_ready_stdout()
        self._on_ready_stderr()
        self._flush_buffers()
        self._cleanup_process()

        item = self._current_item
        output_path = self._current_output_path
        self._current_item = None
        self._current_output_path = None

        if item is None:
            self._process_next()
            return

        if self._cancelled:
            self._remove_partial_output(output_path)
            item.status = ConversionStatus.CANCELLED
            item.output_path = None
            item.error_message = "Cancelled by user."
            self.item_updated.emit(item.id)
            self._finish_run()
            return

        raw_details = "\n".join(self._captured_output)
        if exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0:
            if output_path is not None and output_path.is_file():
                item.status = ConversionStatus.SUCCEEDED
                item.output_path = output_path
                item.error_message = ""
                item.details = raw_details
                self._run_succeeded += 1
                self.item_updated.emit(item.id)
                self.log_line.emit(f"Saved: {output_path}", False)
                self.progress_changed.emit(self._run_succeeded + self._run_failed, self._run_total)
            else:
                self._mark_item_failed(
                    item,
                    "MarkItDown exited cleanly but no Markdown output file was created.",
                    raw_details,
                )
        else:
            self._remove_partial_output(output_path)
            message = _friendly_conversion_error(raw_details, exit_code, item.required_extra)
            self._mark_item_failed(item, message, raw_details)

        self._process_next()

    def _mark_item_failed(self, item: ConversionItem, message: str, details: str) -> None:
        item.status = ConversionStatus.FAILED
        item.output_path = None
        item.error_message = message
        item.details = details
        self._run_failed += 1
        self.item_updated.emit(item.id)
        self.log_line.emit(f"Error ({item.input_path.name}): {message}", True)
        self.progress_changed.emit(self._run_succeeded + self._run_failed, self._run_total)

    def _remove_partial_output(self, output_path: Path | None) -> None:
        if output_path is None:
            return
        try:
            if output_path.is_file():
                output_path.unlink(missing_ok=True)
        except OSError:
            pass

    def _cleanup_process(self) -> None:
        if self._process is not None:
            self._process.deleteLater()
            self._process = None

    def _finish_run(self) -> None:
        self._running = False
        self._run_queue_ids.clear()
        self.queue_changed.emit()
        self.conversion_finished.emit(self._run_succeeded, self._run_failed, self._cancelled)