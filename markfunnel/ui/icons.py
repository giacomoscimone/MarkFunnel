"""Minimal original SVG icons rendered crisply at any Windows display scale."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Original minimal stroke-based geometric glyphs (24x24 viewBox).
# No third-party or Microsoft logos are used.
_SVG_TEMPLATES: dict[str, str] = {
    "upload": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 16V4"/>'
        '<path d="M7.5 8.5L12 4L16.5 8.5"/>'
        '<path d="M4 15V18C4 19.1 4.9 20 6 20H18C19.1 20 20 19.1 20 18V15"/>'
        "</svg>"
    ),
    "file": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14 3H7C5.9 3 5 3.9 5 5V19C5 20.1 5.9 21 7 21H17C18.1 21 19 20.1 19 19V8L14 3Z"/>'
        '<path d="M14 3V8H19"/>'
        "</svg>"
    ),
    "file_md": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14 3H7C5.9 3 5 3.9 5 5V19C5 20.1 5.9 21 7 21H17C18.1 21 19 20.1 19 19V8L14 3Z"/>'
        '<path d="M14 3V8H19"/>'
        '<path d="M9 13.5H15"/>'
        '<path d="M9 17H13"/>'
        "</svg>"
    ),
    "settings": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83'
        'l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21'
        'a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33'
        'l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82'
        ' 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1'
        ' 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06'
        'a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3'
        'a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01'
        'a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06'
        'a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21'
        'a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'
        "</svg>"
    ),
    "close": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 6L18 18"/>'
        '<path d="M18 6L6 18"/>'
        "</svg>"
    ),
    "trash": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M4 7H20"/>'
        '<path d="M9 7V5C9 4.45 9.45 4 10 4H14C14.55 4 15 4.45 15 5V7"/>'
        '<path d="M6 7L7 19C7.1 20.1 7.9 21 9 21H15C16.1 21 16.9 20.1 17 19L18 7"/>'
        '<path d="M10 11V17"/>'
        '<path d="M14 11V17"/>'
        "</svg>"
    ),
    "check": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M8.5 12.2L10.8 14.5L15.8 9.5"/>'
        "</svg>"
    ),
    "error": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 7.8V12.6"/>'
        '<circle cx="12" cy="16.1" r="1.0" fill="{color}" stroke="none"/>'
        "</svg>"
    ),
    "warning": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M10.4 4.2L2.8 18C2.2 19.1 3 20.5 4.3 20.5H19.7'
        'C21 20.5 21.8 19.1 21.2 18L13.6 4.2C12.9 3 11.1 3 10.4 4.2Z"/>'
        '<path d="M12 9.4V13.8"/>'
        '<circle cx="12" cy="17.0" r="1.0" fill="{color}" stroke="none"/>'
        "</svg>"
    ),
    "info": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 11V16.2"/>'
        '<circle cx="12" cy="7.8" r="1.0" fill="{color}" stroke="none"/>'
        "</svg>"
    ),
    "clock": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 7V12L15.5 14"/>'
        "</svg>"
    ),
    "folder": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 7C3 5.9 3.9 5 5 5H9.5L11.5 7.5H19'
        'C20.1 7.5 21 8.4 21 9.5V17.5C21 18.6 20.1 19.5 19 19.5H5'
        'C3.9 19.5 3 18.6 3 17.5V7Z"/>'
        "</svg>"
    ),
    "refresh": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M20 12A8 8 0 1 1 17.6 6.3L20 8.5"/>'
        '<path d="M20 4V8.5H15.5"/>'
        "</svg>"
    ),
    "chevron_right": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M9 6L15 12L9 18"/>'
        "</svg>"
    ),
    "chevron_down": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 9L12 15L18 9"/>'
        "</svg>"
    ),
    "play": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="{color}" stroke="{color}" stroke-width="1.4" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M8 5.5L18.5 12L8 18.5Z"/>'
        "</svg>"
    ),
    "stop": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="{color}" stroke="{color}" stroke-width="1.2" '
        'stroke-linejoin="round">'
        '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/>'
        "</svg>"
    ),
    "download": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 4V15"/>'
        '<path d="M7.5 10.5L12 15L16.5 10.5"/>'
        '<path d="M5 19.5H19"/>'
        "</svg>"
    ),
    "plus": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 5V19"/>'
        '<path d="M5 12H19"/>'
        "</svg>"
    ),
    "wrench": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M15.5 4.5A5 5 0 0 0 10.8 11.1L4.6 17.3A1.7 1.7 0 1 0 7 19.7'
        'L13.2 13.5A5 5 0 0 0 19.8 8.8L16.8 11.8L12.5 7.5Z"/>'
        "</svg>"
    ),
    "shield": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3L19.5 6V11.5C19.5 16.2 16.3 19.9 12 21.2'
        'C7.7 19.9 4.5 16.2 4.5 11.5V6L12 3Z"/>'
        "</svg>"
    ),
}


def available_icon_names() -> list[str]:
    """Return all available SVG icon identifiers."""
    return list(_SVG_TEMPLATES.keys())


def render_svg_pixmap(
    name: str,
    color: str,
    size: int = 20,
    device_pixel_ratio: float = 2.0,
) -> QPixmap:
    """Render a named SVG icon into a crisp HiDPI QPixmap."""
    template = _SVG_TEMPLATES.get(name, _SVG_TEMPLATES["file"])
    svg_data = template.format(color=color).encode("utf-8")

    ratio = max(1.0, float(device_pixel_ratio))
    pixel_size = max(1, int(round(size * ratio)))

    pixmap = QPixmap(pixel_size, pixel_size)
    pixmap.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(QByteArray(svg_data))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0.0, 0.0, float(pixel_size), float(pixel_size)))
    painter.end()

    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def get_icon(
    name: str,
    color: str,
    size: int = 20,
    device_pixel_ratio: float = 2.0,
) -> QIcon:
    """Return a QIcon containing the rendered SVG icon."""
    return QIcon(render_svg_pixmap(name, color, size=size, device_pixel_ratio=device_pixel_ratio))