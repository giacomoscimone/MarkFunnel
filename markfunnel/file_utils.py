"""Filesystem helpers for non-destructive output naming and input validation."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from markfunnel.paths import is_dir_writable

_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


@dataclass(frozen=True)
class CollectedPaths:
    """Result of validating dropped or selected filesystem paths."""

    files: list[Path]
    directories: list[Path]
    missing: list[Path]


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from subprocess output."""
    return _ANSI_ESCAPE_RE.sub("", text)


def normalize_path_key(path: Path | str) -> str:
    """Return a canonical case-normalized key suitable for Windows deduplication."""
    try:
        resolved = str(Path(path).resolve())
    except OSError:
        resolved = os.path.abspath(str(path))
    return os.path.normcase(os.path.normpath(resolved))


def collect_input_files(raw_paths: Iterable[Path | str]) -> CollectedPaths:
    """Partition incoming paths into existing files, directories, and missing entries."""
    files: list[Path] = []
    directories: list[Path] = []
    missing: list[Path] = []
    seen_files: set[str] = set()

    for raw in raw_paths:
        if not raw:
            continue
        candidate = Path(raw)
        try:
            exists = candidate.exists()
        except OSError:
            missing.append(candidate)
            continue

        if not exists:
            missing.append(candidate)
            continue

        if candidate.is_dir():
            directories.append(candidate)
            continue

        if candidate.is_file():
            try:
                resolved = candidate.resolve()
            except OSError:
                resolved = candidate
            key = normalize_path_key(resolved)
            if key not in seen_files:
                seen_files.add(key)
                files.append(resolved)

    return CollectedPaths(files=files, directories=directories, missing=missing)


def check_output_directory_writable(directory: Path) -> tuple[bool, str]:
    """Verify that the target folder exists and allows creating new files."""
    if not directory.exists():
        return False, f"Destination folder does not exist: {directory}"
    if not directory.is_dir():
        return False, f"Destination path is not a folder: {directory}"
    if not is_dir_writable(directory):
        return (
            False,
            f"Destination folder is not writable: {directory}. "
            "Check folder permissions or move the file to a writable folder.",
        )
    return True, ""


def build_unique_output_path(
    input_path: Path | str,
    reserved_keys: set[str] | None = None,
) -> Path:
    """Return a non-existing .md path beside input_path using 'name (1).md' suffixes."""
    src = Path(input_path)
    parent = src.parent
    stem = src.stem if src.stem else src.name

    reserved = reserved_keys if reserved_keys is not None else set()

    candidate = parent / f"{stem}.md"
    counter = 1
    while candidate.exists() or normalize_path_key(candidate) in reserved:
        candidate = parent / f"{stem} ({counter}).md"
        counter += 1

    return candidate


def format_file_size(num_bytes: int) -> str:
    """Format a byte count into a short human-readable string."""
    if num_bytes < 0:
        return "0 B"
    if num_bytes < 1024:
        return f"{num_bytes} B"

    units = ("KB", "MB", "GB", "TB")
    size = float(num_bytes)
    for unit in units:
        size /= 1024.0
        if size < 1024.0 or unit == units[-1]:
            return f"{size:.1f} {unit}"
    return f"{num_bytes} B"


def safe_file_size(path: Path) -> int:
    """Return file size in bytes, or -1 if unavailable."""
    try:
        return path.stat().st_size
    except OSError:
        return -1