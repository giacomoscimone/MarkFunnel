"""Entry point for the MarkFunnel Windows desktop application."""

from __future__ import annotations

import ctypes
import sys
import traceback
from types import TracebackType

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from markfunnel import APP_NAME, APP_ORG, APP_USER_MODEL_ID, APP_VERSION
from markfunnel.config import load_config
from markfunnel.paths import get_app_dir, get_asset_path, is_dir_writable
from markfunnel.theme import apply_theme
from markfunnel.ui.main_window import MainWindow


def _configure_windows_app_id() -> None:
    """Set explicit AppUserModelID so Windows 10/11 groups taskbar icons properly."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        # Non-fatal: continue normally if Windows API call fails.
        pass


def _load_app_icon() -> QIcon:
    """Load the generated .ico when available, falling back to the source SVG."""
    ico_path = get_asset_path("app.ico")
    if ico_path.is_file():
        icon = QIcon(str(ico_path))
        if not icon.isNull():
            return icon

    svg_path = get_asset_path("markfunnel_icon.svg")
    if svg_path.is_file():
        icon = QIcon(str(svg_path))
        if not icon.isNull():
            return icon

    return QIcon()


def _install_exception_hook() -> None:
    """Surface unexpected runtime errors in a dialog when running without a console."""

    def _handle_exception(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return

        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        if sys.stderr is not None:
            sys.stderr.write(details)

        app = QApplication.instance()
        if app is not None:
            dialog = QMessageBox()
            dialog.setIcon(QMessageBox.Icon.Critical)
            dialog.setWindowTitle(f"{APP_NAME} — Unexpected Error")
            dialog.setText(f"An unexpected error occurred:\n\n{exc_value}")
            dialog.setDetailedText(details)
            dialog.exec()

    sys.excepthook = _handle_exception


def _check_app_directory_writable() -> bool:
    """Ensure config.json and runtime/ can be created beside the executable."""
    app_dir = get_app_dir()
    if is_dir_writable(app_dir):
        return True

    QMessageBox.critical(
        None,
        f"{APP_NAME} — Folder Is Not Writable",
        (
            f"{APP_NAME} stores its settings and local runtime inside its own folder:\n\n"
            f"{app_dir}\n\n"
            "Windows does not allow writing to this location (for example, inside "
            "\"Program Files\"). Please move the extracted MarkFunnel folder to a "
            "writable location such as your Desktop or Documents folder and launch it again."
        ),
    )
    return False


def main() -> int:
    _configure_windows_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_ORG)
    app.setQuitOnLastWindowClosed(True)

    if sys.platform == "win32":
        app.setFont(QFont("Segoe UI", 10))

    icon = _load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    _install_exception_hook()

    if not _check_app_directory_writable():
        return 1

    config = load_config()
    apply_theme(app, config.theme)

    window = MainWindow(config=config)
    if not icon.isNull():
        window.setWindowIcon(icon)

    # Keep following Windows Light/Dark changes live while theme mode is "system".
    style_hints = app.styleHints()
    if hasattr(style_hints, "colorSchemeChanged"):
        style_hints.colorSchemeChanged.connect(
            lambda _scheme: window.handle_system_color_scheme_changed()
        )

    window.show()
    QTimer.singleShot(0, window.start_initial_flow)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())