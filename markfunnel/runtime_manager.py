"""Asynchronous management of the local uv / Python 3.12 / MarkItDown runtime."""

from __future__ import annotations

import os
import shutil
import stat
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QThread, Signal

from markfunnel.config import AppConfig, save_config, utc_now_iso
from markfunnel.file_utils import strip_ansi
from markfunnel.formats import build_markitdown_requirement, normalize_extras
from markfunnel.paths import (
    ensure_runtime_dirs,
    get_app_dir,
    get_markitdown_exe_path,
    get_python_install_dir,
    get_uv_cache_dir,
    get_uv_path,
    get_venv_dir,
    get_venv_python_path,
    normalize_dir_key,
)


@dataclass(frozen=True)
class _RuntimeStep:
    """A single asynchronous step inside a runtime workflow."""

    kind: str  # "remove_venv" | "command" | "health_cli" | "version_probe"
    title: str
    start_percent: int
    end_percent: int
    program: str = ""
    arguments: tuple[str, ...] = ()
    working_dir: str = ""
    env_overrides: tuple[tuple[str, str], ...] = ()
    allow_failure: bool = False


class _RemoveDirectoryThread(QThread):
    """Delete runtime/env off the GUI thread so the window stays responsive."""

    finished_result = Signal(bool, str)

    def __init__(self, target_dir: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._target_dir = target_dir
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        target = self._target_dir
        if not target.exists():
            self.finished_result.emit(True, "")
            return

        def _force_remove(func: Callable[[str], Any], path: str) -> None:
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
            func(path)

        try:
            for root, dirs, files in os.walk(str(target), topdown=False):
                if self._cancel_event.is_set():
                    self.finished_result.emit(False, "Operation cancelled.")
                    return

                for name in files:
                    if self._cancel_event.is_set():
                        self.finished_result.emit(False, "Operation cancelled.")
                        return
                    file_path = os.path.join(root, name)
                    try:
                        os.unlink(file_path)
                    except OSError:
                        _force_remove(os.unlink, file_path)

                for name in dirs:
                    if self._cancel_event.is_set():
                        self.finished_result.emit(False, "Operation cancelled.")
                        return
                    dir_path = os.path.join(root, name)
                    try:
                        os.rmdir(dir_path)
                    except OSError:
                        _force_remove(os.rmdir, dir_path)

            if target.exists():
                try:
                    os.rmdir(str(target))
                except OSError:
                    shutil.rmtree(str(target), ignore_errors=False)

            self.finished_result.emit(True, "")
        except OSError as exc:
            self.finished_result.emit(
                False,
                (
                    f"Could not remove the existing runtime environment at {target}: {exc}. "
                    "Close any running conversion or antivirus scan locking that folder and retry."
                ),
            )


def _check_pyvenv_cfg(venv_dir: Path) -> tuple[bool, str]:
    """Validate that pyvenv.cfg exists and points to an existing Python home directory."""
    cfg_path = venv_dir / "pyvenv.cfg"
    if not cfg_path.is_file():
        return False, "runtime/env/pyvenv.cfg is missing."

    try:
        content = cfg_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return False, f"Could not read runtime/env/pyvenv.cfg: {exc}"

    home_value = ""
    for line in content.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip().lower() == "home":
            home_value = value.strip()
            break

    if not home_value:
        return False, "runtime/env/pyvenv.cfg does not define a Python home directory."

    if not Path(home_value).is_dir():
        return (
            False,
            f"The environment points to a missing Python folder ({home_value}). "
            "The MarkFunnel folder may have been moved.",
        )

    return True, ""


def _build_uv_env_overrides() -> tuple[tuple[str, str], ...]:
    """Return environment overrides keeping Python and uv cache inside runtime/."""
    return (
        ("UV_PYTHON_INSTALL_DIR", str(get_python_install_dir())),
        ("UV_CACHE_DIR", str(get_uv_cache_dir())),
        ("NO_COLOR", "1"),
        ("PYTHONUTF8", "1"),
        ("PYTHONIOENCODING", "utf-8"),
    )


def _build_cli_env_overrides() -> tuple[tuple[str, str], ...]:
    """Return UTF-8 environment overrides for running MarkItDown / env Python."""
    return (
        ("PYTHONUTF8", "1"),
        ("PYTHONIOENCODING", "utf-8"),
        ("NO_COLOR", "1"),
    )


def _friendly_runtime_error(raw_output: str, fallback: str) -> str:
    """Translate common uv/network/disk errors into clearer English messages."""
    lower = raw_output.lower()
    if any(
        token in lower
        for token in (
            "failed to resolve",
            "dns",
            "network is unreachable",
            "connection refused",
            "connection reset",
            "timed out",
            "temporarily unavailable",
            "no such host",
            "failed to fetch",
            "connect error",
        )
    ):
        return (
            "A network error occurred while downloading Python or MarkItDown. "
            "Check your internet connection, firewall, or proxy settings, then click Retry."
        )
    if any(token in lower for token in ("certificate", "ssl", "tls")):
        return (
            "A TLS/SSL certificate error occurred while contacting PyPI. "
            "If you are on a corporate proxy, verify Windows trust certificates and retry."
        )
    if any(token in lower for token in ("no space left", "disk full", "not enough space")):
        return (
            "There is not enough free disk space to complete the installation. "
            "Free up space on this drive and click Retry."
        )
    if any(token in lower for token in ("access is denied", "permission denied", "winerror 5")):
        return (
            "Windows denied write access inside the MarkFunnel folder. "
            "Make sure the folder is writable and no antivirus or file lock is blocking it."
        )
    return fallback


class RuntimeManager(QObject):
    """Runs uv, Python environment checks, and MarkItDown installs via QProcess."""

    operation_started = Signal(str, str)  # (operation_name, description)
    progress_changed = Signal(int, str)  # (percent 0..100, status text)
    log_line = Signal(str, bool)  # (line text, is_error)
    health_check_finished = Signal(bool, bool, str, str)  # (healthy, needs_repair, version, reason)
    operation_finished = Signal(bool, str, str, list, str)  # (ok, op, version, extras, error)

    def __init__(self, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._config = config

        self._process: QProcess | None = None
        self._remove_thread: _RemoveDirectoryThread | None = None

        self._busy = False
        self._cancelled = False
        self._step_completed = False
        self._operation_name = ""
        self._steps: list[_RuntimeStep] = []
        self._step_index = -1

        self._stdout_buffer = ""
        self._stderr_buffer = ""
        self._captured_stdout: list[str] = []
        self._captured_stderr: list[str] = []
        self._combined_error_output: list[str] = []

        self._target_extras: list[str] = []
        self._detected_version = ""
        self._health_reason = ""

    def is_busy(self) -> bool:
        """Return True while a health check or runtime operation is in progress."""
        return self._busy

    def has_uv(self) -> bool:
        """Return True if uv.exe is present beside MarkFunnel.exe (or vendor/ in dev)."""
        return get_uv_path().is_file()

    def is_runtime_present(self) -> bool:
        """Return True if both Python and MarkItDown CLI executables exist in runtime/env."""
        return get_venv_python_path().is_file() and get_markitdown_exe_path().is_file()

    def was_app_folder_moved(self) -> bool:
        """Return True if config.last_app_dir differs from the current app directory."""
        if not self._config.last_app_dir:
            return False
        current_key = normalize_dir_key(get_app_dir())
        saved_key = normalize_dir_key(self._config.last_app_dir)
        return current_key != saved_key

    def run_health_check(self) -> bool:
        """Asynchronously verify runtime/env health and read installed MarkItDown version."""
        if self._busy:
            return False

        self._reset_state("health_check")
        self.operation_started.emit("health_check", "Checking local MarkItDown runtime...")
        self.progress_changed.emit(10, "Checking local runtime...")

        if not self._config.setup_completed and not self.is_runtime_present():
            self._finish_health_check(
                healthy=False,
                needs_repair=False,
                version="",
                reason="Initial setup has not been completed yet.",
            )
            return True

        if not self.has_uv():
            self._finish_health_check(
                healthy=False,
                needs_repair=False,
                version=self._config.markitdown_version,
                reason=(
                    f"uv.exe was not found at {get_uv_path()}. "
                    "Please re-extract the complete MarkFunnel release archive."
                ),
            )
            return True

        if self.was_app_folder_moved():
            self._finish_health_check(
                healthy=False,
                needs_repair=True,
                version=self._config.markitdown_version,
                reason=(
                    "The MarkFunnel folder was moved since MarkItDown was installed. "
                    "Repairing the local environment..."
                ),
            )
            return True

        if not self.is_runtime_present():
            self._finish_health_check(
                healthy=False,
                needs_repair=True,
                version=self._config.markitdown_version,
                reason="The local MarkItDown environment is incomplete or missing.",
            )
            return True

        cfg_ok, cfg_reason = _check_pyvenv_cfg(get_venv_dir())
        if not cfg_ok:
            self._finish_health_check(
                healthy=False,
                needs_repair=True,
                version=self._config.markitdown_version,
                reason=cfg_reason,
            )
            return True

        app_dir = str(get_app_dir())
        cli_env = _build_cli_env_overrides()
        self._steps = [
            _RuntimeStep(
                kind="health_cli",
                title="Verifying MarkItDown command-line executable...",
                start_percent=30,
                end_percent=70,
                program=str(get_markitdown_exe_path()),
                arguments=("--help",),
                working_dir=app_dir,
                env_overrides=cli_env,
            ),
            _RuntimeStep(
                kind="version_probe",
                title="Reading installed MarkItDown version...",
                start_percent=70,
                end_percent=95,
                program=str(get_venv_python_path()),
                arguments=("-c", "import importlib.metadata as m; print(m.version('markitdown'))"),
                working_dir=app_dir,
                env_overrides=cli_env,
                allow_failure=True,
            ),
        ]
        self._advance_step()
        return True

    def setup_runtime(self, extras: Iterable[str]) -> bool:
        """Create a fresh Python 3.12 runtime and install MarkItDown with selected extras."""
        normalized = normalize_extras(extras)
        return self._start_install_workflow(
            operation_name="setup",
            description="Creating Python 3.12 environment and installing MarkItDown...",
            extras=normalized,
            recreate_env=True,
            upgrade=False,
        )

    def install_extras(self, extras_to_add: Iterable[str]) -> bool:
        """Add one or more extras without removing already installed components."""
        combined = normalize_extras([*self._config.installed_extras, *extras_to_add])
        recreate = not self.is_runtime_present() or self.was_app_folder_moved()
        return self._start_install_workflow(
            operation_name="install_extras",
            description="Installing additional MarkItDown components...",
            extras=combined,
            recreate_env=recreate,
            upgrade=False,
        )

    def apply_extras(self, target_extras: Iterable[str]) -> bool:
        """Apply an exact set of extras; recreates runtime/env whenever any extra is removed."""
        normalized = normalize_extras(target_extras)
        current = set(normalize_extras(self._config.installed_extras))
        removed = bool(current - set(normalized))
        recreate = removed or not self.is_runtime_present() or self.was_app_folder_moved()

        description = (
            "Recreating environment to remove unselected components..."
            if removed
            else "Installing selected MarkItDown components..."
        )
        return self._start_install_workflow(
            operation_name="apply_extras",
            description=description,
            extras=normalized,
            recreate_env=recreate,
            upgrade=False,
        )

    def update_markitdown(self, extras: Iterable[str] | None = None) -> bool:
        """Upgrade MarkItDown and its selected extras from PyPI."""
        chosen = (
            normalize_extras(extras)
            if extras is not None
            else normalize_extras(self._config.installed_extras or self._config.selected_extras)
        )
        recreate = not self.is_runtime_present() or self.was_app_folder_moved()
        return self._start_install_workflow(
            operation_name="update",
            description="Updating MarkItDown from PyPI...",
            extras=chosen,
            recreate_env=recreate,
            upgrade=True,
        )

    def repair_runtime(self, extras: Iterable[str] | None = None) -> bool:
        """Rebuild runtime/env cleanly using cached Python 3.12 and packages when available."""
        chosen = (
            normalize_extras(extras)
            if extras is not None
            else normalize_extras(self._config.installed_extras or self._config.selected_extras)
        )
        return self._start_install_workflow(
            operation_name="repair",
            description="Repairing local Python 3.12 environment and MarkItDown...",
            extras=chosen,
            recreate_env=True,
            upgrade=False,
        )

    def cancel(self) -> None:
        """Request cancellation of the currently active operation."""
        if not self._busy:
            return
        self._cancelled = True
        self.log_line.emit("Cancellation requested...", True)

        if self._remove_thread is not None and self._remove_thread.isRunning():
            self._remove_thread.request_cancel()

        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.terminate()
            if not self._process.waitForFinished(1200):
                self._process.kill()

    def shutdown(self) -> None:
        """Cleanly terminate any active subprocess or worker thread on window close."""
        self.cancel()
        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(1500)
        if self._remove_thread is not None and self._remove_thread.isRunning():
            self._remove_thread.request_cancel()
            self._remove_thread.wait(2500)

    def _start_install_workflow(
        self,
        operation_name: str,
        description: str,
        extras: list[str],
        recreate_env: bool,
        upgrade: bool,
    ) -> bool:
        if self._busy:
            return False

        self._reset_state(operation_name)
        self._target_extras = list(extras)
        self.operation_started.emit(operation_name, description)

        uv_path = get_uv_path()
        if not uv_path.is_file():
            self._finish_operation(
                success=False,
                error_message=(
                    f"uv.exe was not found next to MarkFunnel.exe ({uv_path}). "
                    "Please extract the full MarkFunnel release zip and try again."
                ),
            )
            return True

        try:
            ensure_runtime_dirs()
        except OSError as exc:
            self._finish_operation(
                success=False,
                error_message=(
                    f"Could not create runtime folders inside {get_app_dir()}: {exc}"
                ),
            )
            return True

        app_dir = str(get_app_dir())
        venv_dir = str(get_venv_dir())
        uv_env = _build_uv_env_overrides()
        cli_env = _build_cli_env_overrides()
        requirement = build_markitdown_requirement(extras)

        steps: list[_RuntimeStep] = []
        if recreate_env:
            if get_venv_dir().exists():
                steps.append(
                    _RuntimeStep(
                        kind="remove_venv",
                        title="Removing previous virtual environment...",
                        start_percent=5,
                        end_percent=20,
                    )
                )
            steps.append(
                _RuntimeStep(
                    kind="command",
                    title="Creating Python 3.12 virtual environment...",
                    start_percent=20 if steps else 10,
                    end_percent=45,
                    program=str(uv_path),
                    arguments=("venv", venv_dir, "--managed-python", "--python", "3.12"),
                    working_dir=app_dir,
                    env_overrides=uv_env,
                )
            )
            pip_start = 45
        else:
            pip_start = 15

        pip_args = ["pip", "install", "--python", venv_dir]
        if upgrade:
            pip_args.append("--upgrade")
        pip_args.append(requirement)

        pip_title = (
            f"Updating {requirement} from PyPI..."
            if upgrade
            else f"Installing {requirement}..."
        )
        steps.append(
            _RuntimeStep(
                kind="command",
                title=pip_title,
                start_percent=pip_start,
                end_percent=88,
                program=str(uv_path),
                arguments=tuple(pip_args),
                working_dir=app_dir,
                env_overrides=uv_env,
            )
        )
        steps.append(
            _RuntimeStep(
                kind="version_probe",
                title="Checking installed MarkItDown version...",
                start_percent=88,
                end_percent=95,
                program=str(get_venv_python_path()),
                arguments=("-c", "import importlib.metadata as m; print(m.version('markitdown'))"),
                working_dir=app_dir,
                env_overrides=cli_env,
                allow_failure=True,
            )
        )
        steps.append(
            _RuntimeStep(
                kind="health_cli",
                title="Verifying MarkItDown executable...",
                start_percent=95,
                end_percent=99,
                program=str(get_markitdown_exe_path()),
                arguments=("--help",),
                working_dir=app_dir,
                env_overrides=cli_env,
            )
        )

        self._steps = steps
        self.log_line.emit(f"--- {description} ---", False)
        self.log_line.emit(f"App folder: {app_dir}", False)
        self.log_line.emit(f"Target requirement: {requirement}", False)
        self._advance_step()
        return True

    def _reset_state(self, operation_name: str) -> None:
        self._busy = True
        self._cancelled = False
        self._step_completed = False
        self._operation_name = operation_name
        self._steps = []
        self._step_index = -1
        self._stdout_buffer = ""
        self._stderr_buffer = ""
        self._captured_stdout = []
        self._captured_stderr = []
        self._combined_error_output = []
        self._detected_version = ""
        self._health_reason = ""

    def _current_step(self) -> _RuntimeStep | None:
        if 0 <= self._step_index < len(self._steps):
            return self._steps[self._step_index]
        return None

    def _advance_step(self) -> None:
        if self._cancelled:
            self._handle_workflow_failure("Operation was cancelled.")
            return

        self._step_index += 1
        if self._step_index >= len(self._steps):
            self._handle_workflow_success()
            return

        step = self._steps[self._step_index]
        self._step_completed = False
        self._stdout_buffer = ""
        self._stderr_buffer = ""
        self._captured_stdout = []
        self._captured_stderr = []

        self.progress_changed.emit(step.start_percent, step.title)

        if step.kind == "remove_venv":
            self.log_line.emit(step.title, False)
            thread = _RemoveDirectoryThread(get_venv_dir(), parent=self)
            self._remove_thread = thread
            thread.finished_result.connect(self._on_remove_finished)
            thread.start()
            return

        cmd_preview = " ".join(step.arguments)
        if step.kind == "command":
            self.log_line.emit(f"> {Path(step.program).name} {cmd_preview}", False)

        process = QProcess(self)
        process.setWorkingDirectory(step.working_dir)

        env = QProcessEnvironment.systemEnvironment()
        for key, value in step.env_overrides:
            env.insert(key, value)
        process.setProcessEnvironment(env)

        process.readyReadStandardOutput.connect(self._on_ready_stdout)
        process.readyReadStandardError.connect(self._on_ready_stderr)
        process.finished.connect(self._on_process_finished)
        process.errorOccurred.connect(self._on_process_error)

        self._process = process
        process.start(step.program, list(step.arguments))

    def _on_remove_finished(self, success: bool, error_message: str) -> None:
        thread = self._remove_thread
        self._remove_thread = None
        if thread is not None:
            thread.deleteLater()

        step = self._current_step()
        if self._cancelled:
            self._handle_workflow_failure("Operation was cancelled.")
            return

        if not success:
            self.log_line.emit(error_message, True)
            self._handle_workflow_failure(error_message)
            return

        if step is not None:
            self.progress_changed.emit(step.end_percent, step.title)
        self._advance_step()

    def _on_ready_stdout(self) -> None:
        if self._process is None:
            return
        chunk = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._consume_stream_chunk(chunk, is_error=False)

    def _on_ready_stderr(self) -> None:
        if self._process is None:
            return
        chunk = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace")
        self._consume_stream_chunk(chunk, is_error=True)

    def _consume_stream_chunk(self, chunk: str, is_error: bool) -> None:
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

        step = self._current_step()
        for raw_line in lines:
            clean = strip_ansi(raw_line).strip()
            if not clean:
                continue
            if is_error:
                self._captured_stderr.append(clean)
                self._combined_error_output.append(clean)
            else:
                self._captured_stdout.append(clean)
                self._combined_error_output.append(clean)

            # Avoid spamming the full --help text into the log during checks.
            if step is not None and step.kind in ("health_cli", "version_probe"):
                continue
            self.log_line.emit(clean, is_error)

    def _flush_stream_buffers(self) -> None:
        step = self._current_step()
        suppress = step is not None and step.kind in ("health_cli", "version_probe")

        if self._stdout_buffer:
            clean = strip_ansi(self._stdout_buffer).strip()
            self._stdout_buffer = ""
            if clean:
                self._captured_stdout.append(clean)
                self._combined_error_output.append(clean)
                if not suppress:
                    self.log_line.emit(clean, False)

        if self._stderr_buffer:
            clean = strip_ansi(self._stderr_buffer).strip()
            self._stderr_buffer = ""
            if clean:
                self._captured_stderr.append(clean)
                self._combined_error_output.append(clean)
                if not suppress:
                    self.log_line.emit(clean, True)

    def _on_process_error(self, error: QProcess.ProcessError) -> None:
        if self._step_completed or self._process is None:
            return

        if error != QProcess.ProcessError.FailedToStart:
            return

        step = self._current_step()
        error_text = self._process.errorString()
        self._step_completed = True
        self._cleanup_process()

        if self._cancelled:
            self._handle_workflow_failure("Operation was cancelled.")
            return

        if step is not None and step.allow_failure:
            self._advance_step()
            return

        program_name = Path(step.program).name if step is not None else "process"
        detail = f"Failed to start {program_name}: {error_text}"
        self.log_line.emit(detail, True)
        self._handle_workflow_failure(detail)

    def _on_process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        if self._step_completed:
            return
        self._step_completed = True

        self._on_ready_stdout()
        self._on_ready_stderr()
        self._flush_stream_buffers()
        self._cleanup_process()

        step = self._current_step()
        if self._cancelled:
            self._handle_workflow_failure("Operation was cancelled.")
            return

        if step is None:
            self._handle_workflow_failure("Unexpected internal runtime state.")
            return

        succeeded = exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0

        if step.kind == "version_probe" and succeeded and self._captured_stdout:
            self._detected_version = self._captured_stdout[-1].strip()
            self.log_line.emit(f"Detected MarkItDown version: {self._detected_version}", False)

        if not succeeded and not step.allow_failure:
            if self._operation_name == "health_check":
                self._health_reason = (
                    "The local MarkItDown executable failed to run properly. "
                    "It may be damaged or the app folder may have been moved."
                )
            else:
                tail = "\n".join(self._combined_error_output[-12:])
                fallback = f"{step.title} failed (exit code {exit_code})."
                if self._captured_stderr:
                    fallback = f"{fallback} {self._captured_stderr[-1]}"
                message = _friendly_runtime_error(tail, fallback)
                self.log_line.emit(fallback, True)
                self._handle_workflow_failure(message)
                return
            self._handle_workflow_failure(self._health_reason)
            return

        self.progress_changed.emit(step.end_percent, step.title)
        self._advance_step()

    def _cleanup_process(self) -> None:
        if self._process is not None:
            self._process.deleteLater()
            self._process = None

    def _handle_workflow_success(self) -> None:
        if self._operation_name == "health_check":
            version = self._detected_version or self._config.markitdown_version
            if version and version != self._config.markitdown_version:
                self._config.markitdown_version = version
                try:
                    save_config(self._config)
                except OSError:
                    pass
            self._finish_health_check(healthy=True, needs_repair=False, version=version, reason="")
            return

        version = self._detected_version or self._config.markitdown_version
        self._config.setup_completed = True
        self._config.selected_extras = list(self._target_extras)
        self._config.installed_extras = list(self._target_extras)
        self._config.markitdown_version = version
        self._config.last_app_dir = normalize_dir_key(get_app_dir())
        self._config.last_updated_utc = utc_now_iso()

        try:
            save_config(self._config)
        except OSError as exc:
            error_msg = f"Runtime finished, but config.json could not be saved: {exc}"
            self.log_line.emit(error_msg, True)
            self._finish_operation(success=False, error_message=error_msg)
            return

        self.progress_changed.emit(100, "Completed successfully.")
        self.log_line.emit("Runtime operation completed successfully.", False)
        self._finish_operation(success=True, error_message="")

    def _handle_workflow_failure(self, message: str) -> None:
        if self._operation_name == "health_check":
            self._finish_health_check(
                healthy=False,
                needs_repair=True,
                version=self._config.markitdown_version,
                reason=message or "The local runtime needs repair.",
            )
            return

        self._finish_operation(success=False, error_message=message)

    def _finish_health_check(
        self,
        healthy: bool,
        needs_repair: bool,
        version: str,
        reason: str,
    ) -> None:
        self._busy = False
        self.progress_changed.emit(100, "Ready." if healthy else reason)
        self.health_check_finished.emit(healthy, needs_repair, version, reason)

    def _finish_operation(self, success: bool, error_message: str) -> None:
        op_name = self._operation_name
        version = self._config.markitdown_version
        installed = list(self._config.installed_extras)
        self._busy = False
        self.operation_finished.emit(success, op_name, version, installed, error_message)