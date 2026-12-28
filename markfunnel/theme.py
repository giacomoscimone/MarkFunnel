"""Windows 11-inspired System / Light / Dark theming with cobalt & violet ambient glow."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QRadialGradient
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens used by QPalette, stylesheets, icons, and ambient backdrop."""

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
    accent_secondary: str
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
    # Translucent QSS colors (integers 0..255 for full Qt6 compatibility)
    surface_glass: str
    row_glass: str
    drop_glass: str
    drop_hover_glass: str
    drop_active_glass: str
    log_bg_glass: str
    border_glass: str
    border_glow: str
    btn_bg: str
    btn_hover_bg: str
    badge_bg: str
    badge_border: str
    badge_text: str
    info_glass: str
    warning_glass: str
    danger_glass: str
    success_glass: str
    primary_grad: str
    primary_hover_grad: str
    primary_pressed_grad: str
    progress_grad: str
    # Soft ambient radial glow cores (pure hex)
    glow_cobalt: str
    glow_violet: str
    glow_indigo: str
    glow_cyan: str


LIGHT_PALETTE = ThemePalette(
    mode="light",
    window_bg="#F1F3FC",
    surface="#FFFFFF",
    surface_alt="#EEF1FB",
    surface_hover="#E5EAF9",
    drop_bg="#F7F8FE",
    drop_bg_active="#EBE8FF",
    border="#D5DCF2",
    border_strong="#A9B5E2",
    accent="#2563EB",
    accent_secondary="#7C3AED",
    accent_hover="#1D4ED8",
    accent_pressed="#4338CA",
    accent_text="#FFFFFF",
    accent_soft="#E7ECFF",
    text="#14192E",
    text_secondary="#3F4A6B",
    text_muted="#667399",
    success="#059669",
    success_bg="#E6F7F1",
    warning="#B45309",
    warning_bg="#FEF3DE",
    danger="#D92D4B",
    danger_hover="#B91C3C",
    danger_bg="#FDECEF",
    info="#2563EB",
    info_bg="#E8F0FE",
    log_bg="#F4F6FD",
    log_text="#1F2742",
    log_error="#C81E3E",
    scrollbar_handle="#B9C4E4",
    scrollbar_hover="#8D9CD0",
    surface_glass="rgba(255, 255, 255, 214)",
    row_glass="rgba(255, 255, 255, 226)",
    drop_glass="rgba(255, 255, 255, 184)",
    drop_hover_glass="rgba(241, 244, 255, 218)",
    drop_active_glass="rgba(235, 230, 255, 228)",
    log_bg_glass="rgba(244, 246, 253, 224)",
    border_glass="rgba(99, 115, 185, 62)",
    border_glow="rgba(109, 40, 217, 130)",
    btn_bg="rgba(255, 255, 255, 218)",
    btn_hover_bg="rgba(238, 242, 255, 236)",
    badge_bg="rgba(79, 70, 229, 28)",
    badge_border="rgba(99, 102, 241, 92)",
    badge_text="#4338CA",
    info_glass="rgba(37, 99, 235, 22)",
    warning_glass="rgba(245, 158, 11, 28)",
    danger_glass="rgba(225, 29, 72, 24)",
    success_glass="rgba(5, 150, 105, 24)",
    primary_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #2563EB, stop:0.55 #4F46E5, stop:1 #7C3AED)"
    ),
    primary_hover_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #3B82F6, stop:0.55 #6366F1, stop:1 #8B5CF6)"
    ),
    primary_pressed_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #1D4ED8, stop:0.55 #4338CA, stop:1 #6D28D9)"
    ),
    progress_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #0EA5E9, stop:0.45 #2563EB, stop:1 #7C3AED)"
    ),
    glow_cobalt="#3B82F6",
    glow_violet="#8B5CF6",
    glow_indigo="#6366F1",
    glow_cyan="#06B6D4",
)

DARK_PALETTE = ThemePalette(
    mode="dark",
    window_bg="#0A0D18",
    surface="#141A2D",
    surface_alt="#1C233C",
    surface_hover="#242E4F",
    drop_bg="#12182C",
    drop_bg_active="#241F4D",
    border="#2B365A",
    border_strong="#4C609E",
    accent="#60A5FA",
    accent_secondary="#A78BFA",
    accent_hover="#3B82F6",
    accent_pressed="#4F46E5",
    accent_text="#FFFFFF",
    accent_soft="#1D264D",
    text="#F1F5FF",
    text_secondary="#C5CFF0",
    text_muted="#8A97C0",
    success="#34D399",
    success_bg="#13332B",
    warning="#FBBF24",
    warning_bg="#3A2A14",
    danger="#FB7185",
    danger_hover="#F43F5E",
    danger_bg="#3F1C2C",
    info="#60A5FA",
    info_bg="#16264A",
    log_bg="#0C101E",
    log_text="#D7E0FC",
    log_error="#FB7185",
    scrollbar_handle="#3E4B78",
    scrollbar_hover="#6370AC",
    surface_glass="rgba(19, 25, 45, 198)",
    row_glass="rgba(22, 29, 52, 206)",
    drop_glass="rgba(16, 22, 43, 168)",
    drop_hover_glass="rgba(26, 33, 66, 194)",
    drop_active_glass="rgba(42, 31, 88, 210)",
    log_bg_glass="rgba(10, 14, 28, 214)",
    border_glass="rgba(122, 142, 232, 62)",
    border_glow="rgba(139, 92, 246, 150)",
    btn_bg="rgba(28, 36, 65, 204)",
    btn_hover_bg="rgba(42, 52, 92, 228)",
    badge_bg="rgba(99, 102, 241, 58)",
    badge_border="rgba(139, 92, 246, 122)",
    badge_text="#C4B5FD",
    info_glass="rgba(37, 99, 235, 42)",
    warning_glass="rgba(245, 158, 11, 36)",
    danger_glass="rgba(244, 63, 94, 42)",
    success_glass="rgba(16, 185, 129, 38)",
    primary_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #2563EB, stop:0.52 #4F46E5, stop:1 #7C3AED)"
    ),
    primary_hover_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #3B82F6, stop:0.52 #6366F1, stop:1 #9333EA)"
    ),
    primary_pressed_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #1D4ED8, stop:0.52 #4338CA, stop:1 #6D28D9)"
    ),
    progress_grad=(
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #38BDF8, stop:0.45 #3B82F6, stop:1 #8B5CF6)"
    ),
    glow_cobalt="#2563EB",
    glow_violet="#7C3AED",
    glow_indigo="#4F46E5",
    glow_cyan="#06B6D4",
)


def paint_ambient_backdrop(painter: QPainter, rect: QRect, palette: ThemePalette) -> None:
    """Paint a deep base plus soft blurred cobalt and violet radial glow orbs."""
    rf = QRectF(rect)
    if rf.isEmpty():
        return

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.fillRect(rf, QColor(palette.window_bg))

    width = rf.width()
    height = rf.height()
    span = max(width, height)
    is_dark = palette.mode == "dark"

    blobs: tuple[tuple[float, float, float, str, int], ...] = (
        (0.14, 0.14, 0.58, palette.glow_cobalt, 78 if is_dark else 36),
        (0.86, 0.15, 0.56, palette.glow_violet, 76 if is_dark else 34),
        (0.76, 0.88, 0.54, palette.glow_indigo, 58 if is_dark else 26),
        (0.18, 0.90, 0.45, palette.glow_cyan, 38 if is_dark else 20),
    )

    for rel_x, rel_y, radius_factor, hex_color, alpha in blobs:
        center = QPointF(rf.left() + width * rel_x, rf.top() + height * rel_y)
        radius = max(180.0, span * radius_factor)

        core = QColor(hex_color)
        core.setAlpha(alpha)
        mid = QColor(hex_color)
        mid.setAlpha(int(alpha * 0.42))
        edge = QColor(hex_color)
        edge.setAlpha(0)

        gradient = QRadialGradient(center, radius)
        gradient.setColorAt(0.0, core)
        gradient.setColorAt(0.45, mid)
        gradient.setColorAt(1.0, edge)
        painter.fillRect(rf, gradient)

    painter.restore()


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
    """Build a matching QPalette so native Fusion controls match the theme."""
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
    qp.setColor(QPalette.ColorRole.Highlight, QColor(palette.accent_hover))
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
    """Return a translucent cobalt/violet Windows 11-styled Qt stylesheet."""
    return f"""
QMainWindow, QDialog {{
    background-color: {p.window_bg};
    color: {p.text};
}}

QWidget {{
    font-family: "Segoe UI", sans-serif;
    color: {p.text};
}}

QWidget#centralSurface, QWidget#scrollContent {{
    background-color: transparent;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: transparent;
    border: none;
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
    font-size: 19px;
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
    color: {p.badge_text};
    background-color: {p.badge_bg};
    border: 1px solid {p.badge_border};
    border-radius: 11px;
    padding: 3px 11px;
}}

QFrame#card {{
    background-color: {p.surface_glass};
    border: 1px solid {p.border_glass};
    border-radius: 12px;
}}

QFrame#fileRow {{
    background-color: {p.row_glass};
    border: 1px solid {p.border_glass};
    border-radius: 10px;
}}

QFrame#fileRow:hover {{
    border-color: {p.border_glow};
}}

QFrame#dropZone {{
    background-color: {p.drop_glass};
    border: 2px dashed {p.border_strong};
    border-radius: 16px;
}}

QFrame#dropZone:hover {{
    background-color: {p.drop_hover_glass};
    border-color: {p.accent};
}}

QFrame#dropZone[dragActive="true"] {{
    background-color: {p.drop_active_glass};
    border: 2px solid {p.accent_secondary};
}}

QFrame#dropZone[compact="true"] {{
    border-radius: 12px;
}}

QFrame#infoBanner {{
    background-color: {p.info_glass};
    border: 1px solid {p.border_glass};
    border-radius: 10px;
}}

QFrame#warningBanner {{
    background-color: {p.warning_glass};
    border: 1px solid rgba(251, 191, 36, 95);
    border-radius: 10px;
}}

QFrame#errorBanner {{
    background-color: {p.danger_glass};
    border: 1px solid {p.danger};
    border-radius: 10px;
}}

QFrame#successBanner {{
    background-color: {p.success_glass};
    border: 1px solid rgba(52, 211, 153, 95);
    border-radius: 10px;
}}

QFrame#divider {{
    background-color: {p.border_glass};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QPushButton {{
    font-size: 13px;
    font-weight: 500;
    color: {p.text};
    background-color: {p.btn_bg};
    border: 1px solid {p.border_glass};
    border-radius: 8px;
    padding: 7px 14px;
}}

QPushButton:hover {{
    background-color: {p.btn_hover_bg};
    border-color: {p.border_glow};
}}

QPushButton:pressed {{
    background-color: {p.surface_alt};
}}

QPushButton:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
    border-color: {p.border_glass};
}}

QPushButton#primaryButton {{
    color: {p.accent_text};
    background: {p.primary_grad};
    border: 1px solid rgba(167, 139, 250, 110);
    font-weight: 600;
    padding: 8px 20px;
}}

QPushButton#primaryButton:hover {{
    background: {p.primary_hover_grad};
    border-color: rgba(196, 181, 253, 180);
}}

QPushButton#primaryButton:pressed {{
    background: {p.primary_pressed_grad};
}}

QPushButton#primaryButton:disabled {{
    color: {p.text_muted};
    background: {p.surface_alt};
    border-color: {p.border_glass};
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
    border-radius: 7px;
}}

QPushButton#ghostButton:hover {{
    background-color: {p.badge_bg};
    border-color: {p.border_glass};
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
    border-radius: 7px;
    padding: 6px;
}}

QPushButton#iconButton:hover {{
    background-color: {p.badge_bg};
    border-color: {p.border_glass};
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
    color: {p.accent_secondary};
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
    background-color: {p.btn_bg};
    border: 1px solid {p.border_glass};
    border-radius: 8px;
    padding: 6px 12px;
    min-width: 140px;
}}

QComboBox:hover {{
    border-color: {p.border_glow};
}}

QComboBox:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
}}

QComboBox QAbstractItemView {{
    background-color: {p.surface};
    border: 1px solid {p.border_glow};
    border-radius: 8px;
    selection-background-color: {p.accent_soft};
    selection-color: {p.text};
    outline: 0;
    padding: 4px;
}}

QProgressBar {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border_glass};
    border-radius: 4px;
    max-height: 8px;
    min-height: 8px;
    text-align: center;
}}

QProgressBar::chunk {{
    background: {p.progress_grad};
    border-radius: 3px;
}}

QPlainTextEdit#logView {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    background-color: {p.log_bg_glass};
    color: {p.log_text};
    border: 1px solid {p.border_glass};
    border-radius: 10px;
    padding: 8px;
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
    border: 1px solid {p.border_glow};
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 12px;
}}

QTabWidget::pane {{
    border: 1px solid {p.border_glass};
    border-radius: 12px;
    background-color: {p.surface_glass};
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {p.text_secondary};
    font-size: 13px;
    font-weight: 500;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}}

QTabBar::tab:hover {{
    background-color: {p.badge_bg};
    color: {p.text};
}}

QTabBar::tab:selected {{
    color: {p.badge_text};
    font-weight: 600;
    background-color: {p.surface_glass};
    border: 1px solid {p.border_glass};
    border-bottom-color: transparent;
}}
"""


def apply_theme(app: QApplication, theme_pref: str = "system") -> ThemePalette:
    """Apply Fusion style, QPalette, and translucent cobalt/violet stylesheet."""
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")

    palette = get_palette(theme_pref, app)
    app.setPalette(_build_qpalette(palette))
    app.setStyleSheet(build_stylesheet(palette))
    return palette