"""Windows 11-inspired System / Light / Dark theming for MarkFunnel."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens used by both QPalette and the application stylesheet."""

    mode: str  # "light" | "dark"
    window_bg: str
    surface: str
    surface_alt: str
    surface_hover: str
    drop_bg: str
    drop_bg_active: str
    border: str
    border_strong: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_text: str
    accent_soft: str
    text: str
    text_secondary: str
    text_muted: str
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    danger: str
    danger_hover: str
    danger_bg: str
    info: str
    info_bg: str
    log_bg: str
    log_text: str
    log_error: str
    scrollbar_handle: str
    scrollbar_hover: str


LIGHT_PALETTE = ThemePalette(
    mode="light",
    window_bg="#F3F5F9",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    surface_hover="#EFF3F8",
    drop_bg="#FAFBFD",
    drop_bg_active="#EBF4FF",
    border="#DDE3EC",
    border_strong="#BFC9D8",
    accent="#0F6CBD",
    accent_hover="#115EA3",
    accent_pressed="#0C4F8A",
    accent_text="#FFFFFF",
    accent_soft="#E6F2FC",
    text="#1B1F24",
    text_secondary="#4B5563",
    text_muted="#6B7280",
    success="#107C41",
    success_bg="#E8F5ED",
    warning="#9A5B00",
    warning_bg="#FFF4E0",
    danger="#C42B1C",
    danger_hover="#A62216",
    danger_bg="#FDECEC",
    info="#0F6CBD",
    info_bg="#EAF3FC",
    log_bg="#F6F8FA",
    log_text="#24292F",
    log_error="#C42B1C",
    scrollbar_handle="#C2CBD8",
    scrollbar_hover="#9EAABA",
)

DARK_PALETTE = ThemePalette(
    mode="dark",
    window_bg="#181A1E",
    surface="#23262C",
    surface_alt="#2B2F37",
    surface_hover="#313640",
    drop_bg="#1E2126",
    drop_bg_active="#1B2E42",
    border="#363B45",
    border_strong="#4C5361",
    accent="#4BA3F2",
    accent_hover="#63B2F7",
    accent_pressed="#368FE0",
    accent_text="#0E141B",
    accent_soft="#1D354D",
    text="#F1F4F8",
    text_secondary="#C2C9D4",
    text_muted="#959EAD",
    success="#57C484",
    success_bg="#1B3426",
    warning="#F0B654",
    warning_bg="#3A2D18",
    danger="#F2786D",
    danger_hover="#E06156",
    danger_bg="#3E201E",
    info="#66B2F5",
    info_bg="#1B2F44",
    log_bg="#14161A",
    log_text="#D7DCE4",
    log_error="#F2786D",
    scrollbar_handle="#4A515E",
    scrollbar_hover="#636C7D",
)


def _read_windows_apps_theme() -> str | None:
    """Fallback reading Windows AppsUseLightTheme when Qt returns Unknown."""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) != 0 else "dark"
    except OSError:
        return None


def detect_system_theme(app: QApplication | None = None) -> str:
    """Return 'dark' or 'light' matching the current Windows appearance setting."""
    instance = app if app is not None else QApplication.instance()
    if isinstance(instance, QApplication):
        style_hints = instance.styleHints()
        if hasattr(style_hints, "colorScheme"):
            scheme = style_hints.colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"

    win_mode = _read_windows_apps_theme()
    if win_mode is not None:
        return win_mode

    return "light"


def resolve_theme_mode(theme_pref: str, app: QApplication | None = None) -> str:
    """Resolve 'system' | 'light' | 'dark' into a concrete 'light' | 'dark' mode."""
    normalized = (theme_pref or "system").strip().lower()
    if normalized == "dark":
        return "dark"
    if normalized == "light":
        return "light"
    return detect_system_theme(app)


def get_palette(theme_pref: str = "system", app: QApplication | None = None) -> ThemePalette:
    """Return the active ThemePalette for the given theme preference."""
    return DARK_PALETTE if resolve_theme_mode(theme_pref, app) == "dark" else LIGHT_PALETTE


def _build_qpalette(palette: ThemePalette) -> QPalette:
    """Build a matching QPalette so native Fusion controls (checkboxes, arrows) match."""
    qp = QPalette()
    text = QColor(palette.text)
    muted = QColor(palette.text_muted)
    window = QColor(palette.window_bg)
    surface = QColor(palette.surface)
    surface_alt = QColor(palette.surface_alt)
    accent = QColor(palette.accent)
    accent_text = QColor(palette.accent_text)
    border = QColor(palette.border)

    qp.setColor(QPalette.ColorRole.Window, window)
    qp.setColor(QPalette.ColorRole.WindowText, text)
    qp.setColor(QPalette.ColorRole.Base, surface)
    qp.setColor(QPalette.ColorRole.AlternateBase, surface_alt)
    qp.setColor(QPalette.ColorRole.ToolTipBase, surface)
    qp.setColor(QPalette.ColorRole.ToolTipText, text)
    qp.setColor(QPalette.ColorRole.Text, text)
    qp.setColor(QPalette.ColorRole.Button, surface)
    qp.setColor(QPalette.ColorRole.ButtonText, text)
    qp.setColor(QPalette.ColorRole.BrightText, accent_text)
    qp.setColor(QPalette.ColorRole.Link, accent)
    qp.setColor(QPalette.ColorRole.Highlight, accent)
    qp.setColor(QPalette.ColorRole.HighlightedText, accent_text)
    qp.setColor(QPalette.ColorRole.Mid, border)
    qp.setColor(QPalette.ColorRole.Dark, QColor(palette.border_strong))
    qp.setColor(QPalette.ColorRole.PlaceholderText, muted)

    disabled_text = QColor(palette.text_muted)
    qp.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, disabled_text)
    qp.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, disabled_text)
    qp.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, disabled_text)
    qp.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, surface_alt)
    qp.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, surface_alt)

    return qp


def build_stylesheet(p: ThemePalette) -> str:
    """Return a clean Windows 11-styled Qt stylesheet for the given palette."""
    return f"""
QMainWindow, QDialog {{
    background-color: {p.window_bg};
    color: {p.text};
}}

QWidget {{
    font-family: "Segoe UI", sans-serif;
    color: {p.text};
}}

QWidget#scrollContent {{
    background-color: transparent;
}}

QLabel {{
    background-color: transparent;
}}

QLabel#appTitle {{
    font-size: 20px;
    font-weight: 600;
    color: {p.text};
}}

QLabel#pageTitle {{
    font-size: 21px;
    font-weight: 600;
    color: {p.text};
}}

QLabel#dropTitle {{
    font-size: 18px;
    font-weight: 600;
    color: {p.text};
}}

QLabel#sectionTitle {{
    font-size: 13px;
    font-weight: 600;
    color: {p.text};
}}

QLabel#secondaryText {{
    font-size: 13px;
    color: {p.text_secondary};
}}

QLabel#mutedText {{
    font-size: 12px;
    color: {p.text_muted};
}}

QLabel#fileNameLabel {{
    font-size: 13px;
    font-weight: 600;
    color: {p.text};
}}

QLabel#statusPending {{
    font-size: 12px;
    color: {p.text_muted};
}}

QLabel#statusConverting {{
    font-size: 12px;
    font-weight: 600;
    color: {p.accent};
}}

QLabel#statusSuccess {{
    font-size: 12px;
    font-weight: 600;
    color: {p.success};
}}

QLabel#statusError {{
    font-size: 12px;
    color: {p.danger};
}}

QLabel#statusCancelled {{
    font-size: 12px;
    color: {p.warning};
}}

QLabel#versionBadge {{
    font-size: 12px;
    font-weight: 600;
    color: {p.accent};
    background-color: {p.accent_soft};
    border: 1px solid {p.border};
    border-radius: 10px;
    padding: 3px 10px;
}}

QFrame#card {{
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-radius: 10px;
}}

QFrame#fileRow {{
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-radius: 8px;
}}

QFrame#fileRow:hover {{
    border-color: {p.border_strong};
}}

QFrame#dropZone {{
    background-color: {p.drop_bg};
    border: 2px dashed {p.border_strong};
    border-radius: 14px;
}}

QFrame#dropZone:hover {{
    background-color: {p.surface_hover};
    border-color: {p.accent};
}}

QFrame#dropZone[dragActive="true"] {{
    background-color: {p.drop_bg_active};
    border: 2px solid {p.accent};
}}

QFrame#dropZone[compact="true"] {{
    border-radius: 10px;
}}

QFrame#infoBanner {{
    background-color: {p.info_bg};
    border: 1px solid {p.border};
    border-radius: 8px;
}}

QFrame#warningBanner {{
    background-color: {p.warning_bg};
    border: 1px solid {p.border};
    border-radius: 8px;
}}

QFrame#errorBanner {{
    background-color: {p.danger_bg};
    border: 1px solid {p.danger};
    border-radius: 8px;
}}

QFrame#successBanner {{
    background-color: {p.success_bg};
    border: 1px solid {p.border};
    border-radius: 8px;
}}

QFrame#divider {{
    background-color: {p.border};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QPushButton {{
    font-size: 13px;
    font-weight: 500;
    color: {p.text};
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 7px 14px;
}}

QPushButton:hover {{
    background-color: {p.surface_hover};
    border-color: {p.border_strong};
}}

QPushButton:pressed {{
    background-color: {p.surface_alt};
}}

QPushButton:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
    border-color: {p.border};
}}

QPushButton#primaryButton {{
    color: {p.accent_text};
    background-color: {p.accent};
    border: 1px solid {p.accent};
    font-weight: 600;
    padding: 8px 18px;
}}

QPushButton#primaryButton:hover {{
    background-color: {p.accent_hover};
    border-color: {p.accent_hover};
}}

QPushButton#primaryButton:pressed {{
    background-color: {p.accent_pressed};
    border-color: {p.accent_pressed};
}}

QPushButton#primaryButton:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
    border-color: {p.border};
}}

QPushButton#dangerButton {{
    color: #FFFFFF;
    background-color: {p.danger};
    border: 1px solid {p.danger};
    font-weight: 600;
    padding: 7px 14px;
}}

QPushButton#dangerButton:hover {{
    background-color: {p.danger_hover};
    border-color: {p.danger_hover};
}}

QPushButton#ghostButton {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {p.text_secondary};
    padding: 6px 10px;
}}

QPushButton#ghostButton:hover {{
    background-color: {p.surface_hover};
    color: {p.text};
}}

QPushButton#ghostButton:pressed {{
    background-color: {p.surface_alt};
}}

QPushButton#ghostButton:disabled {{
    color: {p.text_muted};
    background-color: transparent;
}}

QPushButton#iconButton {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px;
}}

QPushButton#iconButton:hover {{
    background-color: {p.surface_hover};
    border-color: {p.border};
}}

QPushButton#iconButton:pressed {{
    background-color: {p.surface_alt};
}}

QPushButton#linkButton {{
    background-color: transparent;
    border: none;
    color: {p.accent};
    font-size: 12px;
    font-weight: 500;
    padding: 2px 4px;
    text-align: left;
}}

QPushButton#linkButton:hover {{
    text-decoration: underline;
}}

QCheckBox {{
    spacing: 10px;
    font-size: 13px;
    color: {p.text};
    background-color: transparent;
}}

QCheckBox:disabled {{
    color: {p.text_muted};
}}

QComboBox {{
    font-size: 13px;
    color: {p.text};
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 6px 12px;
    min-width: 140px;
}}

QComboBox:hover {{
    border-color: {p.border_strong};
}}

QComboBox:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
}}

QComboBox QAbstractItemView {{
    background-color: {p.surface};
    border: 1px solid {p.border_strong};
    border-radius: 6px;
    selection-background-color: {p.accent_soft};
    selection-color: {p.text};
    outline: 0;
    padding: 4px;
}}

QProgressBar {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 4px;
    max-height: 8px;
    min-height: 8px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {p.accent};
    border-radius: 3px;
}}

QPlainTextEdit#logView {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    background-color: {p.log_bg};
    color: {p.log_text};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 8px;
}}

QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background-color: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background-color: {p.scrollbar_handle};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {p.scrollbar_hover};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}

QScrollBar:horizontal {{
    background-color: transparent;
    height: 10px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background-color: {p.scrollbar_handle};
    border-radius: 4px;
    min-width: 28px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: {p.scrollbar_hover};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0px;
}}

QToolTip {{
    background-color: {p.surface};
    color: {p.text};
    border: 1px solid {p.border_strong};
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}}

QTabWidget::pane {{
    border: 1px solid {p.border};
    border-radius: 10px;
    background-color: {p.surface};
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {p.text_secondary};
    font-size: 13px;
    font-weight: 500;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}}

QTabBar::tab:hover {{
    background-color: {p.surface_hover};
    color: {p.text};
}}

QTabBar::tab:selected {{
    color: {p.accent};
    font-weight: 600;
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-bottom-color: {p.surface};
}}
"""


def apply_theme(app: QApplication, theme_pref: str = "system") -> ThemePalette:
    """Apply Fusion style, QPalette, and Windows 11 stylesheet to the application."""
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")

    palette = get_palette(theme_pref, app)
    app.setPalette(_build_qpalette(palette))
    app.setStyleSheet(build_stylesheet(palette))
    return palette