"""Path resolution helpers anchored to the executable location (never cwd)."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    """Return the MarkFunnel application root directory.

    When frozen with PyInstaller (one-folder mode), this is the folder containing
    MarkFunnel.exe. When running from source, this is the repository root folder.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_internal_dir() -> Path:
    """Return PyInstaller's internal resource directory (_internal) or repo root."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return get_app_dir() / "_internal"
    return get_app_dir()


def get_asset_path(filename: str) -> Path:
    """Resolve an asset file inside assets/, checking _internal first when frozen."""
    internal_candidate = get_internal_dir() / "assets" / filename
    if internal_candidate.is_file():
        return internal_candidate

    app_candidate = get_app_dir() / "assets" / filename
    if app_candidate.is_file():
        return app_candidate

    return internal_candidate


def get_config_path() -> Path:
    """Return the path to config.json beside the executable."""
    return get_app_dir() / "config.json"


def get_licenses_dir() -> Path:
    """Return the path to the bundled licenses/ folder."""
    return get_app_dir() / "licenses"


def get_runtime_dir() -> Path:
    """Return the path to runtime/ inside the application folder."""
    return get_app_dir() / "runtime"


def get_python_install_dir() -> Path:
    """Return UV_PYTHON_INSTALL_DIR (runtime/python)."""
    return get_runtime_dir() / "python"


def get_uv_cache_dir() -> Path:
    """Return UV_CACHE_DIR (runtime/cache)."""
    return get_runtime_dir() / "cache"


def get_venv_dir() -> Path:
    """Return the managed MarkItDown virtual environment directory (runtime/env)."""
    return get_runtime_dir() / "env"


def get_venv_scripts_dir() -> Path:
    """Return runtime/env/Scripts on Windows (or bin elsewhere)."""
    folder_name = "Scripts" if sys.platform == "win32" else "bin"
    return get_venv_dir() / folder_name


def get_venv_python_path() -> Path:
    """Return the Python executable inside runtime/env."""
    exe_name = "python.exe" if sys.platform == "win32" else "python"
    return get_venv_scripts_dir() / exe_name


def get_markitdown_exe_path() -> Path:
    """Return the MarkItDown CLI executable inside runtime/env."""
    exe_name = "markitdown.exe" if sys.platform == "win32" else "markitdown"
    return get_venv_scripts_dir() / exe_name


def get_uv_path() -> Path:
    """Return the path to uv.exe beside MarkFunnel.exe.

    When running from source in PyCharm, also falls back to vendor/uv.exe so local
    testing works before running the PyInstaller build script.
    """
    bundled = get_app_dir() / "uv.exe"
    if bundled.is_file():
        return bundled

    if not is_frozen():
        vendor_candidate = get_app_dir() / "vendor" / "uv.exe"
        if vendor_candidate.is_file():
            return vendor_candidate

    return bundled


def ensure_runtime_dirs() -> None:
    """Create runtime/, runtime/python/, and runtime/cache/ if they do not exist."""
    get_runtime_dir().mkdir(parents=True, exist_ok=True)
    get_python_install_dir().mkdir(parents=True, exist_ok=True)
    get_uv_cache_dir().mkdir(parents=True, exist_ok=True)


def normalize_dir_key(path: Path | str) -> str:
    """Return a canonical comparable string for detecting moved app folders."""
    resolved = str(Path(path).resolve())
    return os.path.normcase(os.path.normpath(resolved))


def is_dir_writable(directory: Path) -> bool:
    """Return True if a temporary file can actually be created and deleted in directory."""
    try:
        if not directory.exists() or not directory.is_dir():
            return False
        fd, temp_name = tempfile.mkstemp(
            prefix=".markfunnel_write_test_",
            suffix=".tmp",
            dir=str(directory),
        )
        os.close(fd)
        try:
            Path(temp_name).unlink(missing_ok=True)
        except OSError:
            pass
        return True
    except OSError:
        return False