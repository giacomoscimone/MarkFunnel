"""Reusable Windows 11-styled widgets for MarkFunnel."""

from __future__ import annotations

from collections import deque
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QRadialGradient,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from markfunnel.conversion_queue import ConversionItem, ConversionStatus
from markfunnel.file_utils import format_file_size
from markfunnel.theme import ThemePalette
from markfunnel.ui.icons import get_icon, render_svg_pixmap


def _repolish(widget: QWidget) -> None:
    """Force Qt to re-evaluate stylesheet selectors after dynamic property changes."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ElidedLabel(QLabel):
    """Single-line label that elides long filenames or paths instead of forcing overflow."""

    def __init__(
        self,
        text: str = "",
        elide_mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self._elide_mode = elide_mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def full_text(self) -> str:
        return self._full_text

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        self._full_text = text
        super().setText(text)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        fm = self.fontMetrics()
        height = fm.height() + 2
        width = min(fm.horizontalAdvance(self._full_text) + 4, 240)
        return QSize(max(60, width), height)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full_text, self._elide_mode, max(0, self.width()))
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(
            self.rect(),
            int(self.alignment() | Qt.AlignmentFlag.AlignVCenter),
            elided,
        )
        painter.end()


class DropZoneWidget(QFrame):
    """Large drag-and-drop area with cobalt/violet radial glow that shrinks when queued."""

    files_dropped = Signal(list)  # list[str]
    clicked = Signal()

    def __init__(
        self,
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._compact = False
        self._enabled = True
        self._hovered = False
        self._pressed_inside = False

        self.setObjectName("dropZone")
        self.setProperty("dragActive", False)
        self.setProperty("compact", False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(260)

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)

        # Hero (empty-state) layout
        hero_page = QWidget(self)
        hero_page.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        hero_layout = QVBoxLayout(hero_page)
        hero_layout.setContentsMargins(36, 40, 36, 40)
        hero_layout.setSpacing(10)
        hero_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._hero_icon = QLabel(hero_page)
        self._hero_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(self._hero_icon)

        self._hero_title = QLabel("Drop files here to convert to Markdown", hero_page)
        self._hero_title.setObjectName("dropTitle")
        self._hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hero_title.setWordWrap(True)
        hero_layout.addWidget(self._hero_title)

        self._hero_subtitle = QLabel(
            "Or click anywhere in this area to choose files from your computer.",
            hero_page,
        )
        self._hero_subtitle.setObjectName("secondaryText")
        self._hero_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hero_subtitle.setWordWrap(True)
        hero_layout.addWidget(self._hero_subtitle)

        self._hero_hint = QLabel("", hero_page)
        self._hero_hint.setObjectName("mutedText")
        self._hero_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hero_hint.setWordWrap(True)
        hero_layout.addWidget(self._hero_hint)

        # Compact strip layout (shown once files are queued)
        compact_page = QWidget(self)
        compact_layout = QHBoxLayout(compact_page)
        compact_layout.setContentsMargins(20, 14, 20, 14)
        compact_layout.setSpacing(12)

        self._compact_icon = QLabel(compact_page)
        self._compact_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        compact_layout.addWidget(self._compact_icon)

        compact_text_col = QVBoxLayout()
        compact_text_col.setSpacing(2)

        self._compact_title = QLabel("Drop more files here or click to add", compact_page)
        self._compact_title.setObjectName("sectionTitle")
        compact_text_col.addWidget(self._compact_title)

        self._compact_subtitle = QLabel("New files are added to the queue below.", compact_page)
        self._compact_subtitle.setObjectName("mutedText")
        compact_text_col.addWidget(self._compact_subtitle)

        compact_layout.addLayout(compact_text_col, 1)

        self._add_hint = QLabel("Browse files", compact_page)
        self._add_hint.setObjectName("secondaryText")
        compact_layout.addWidget(self._add_hint)

        self._stack.addWidget(hero_page)
        self._stack.addWidget(compact_page)

        self.apply_palette(palette)

    def set_formats_hint(self, text: str) -> None:
        self._hero_hint.setText(text)

    def set_compact(self, compact: bool) -> None:
        if self._compact == compact:
            return
        self._compact = compact
        self.setProperty("compact", compact)
        if compact:
            self._stack.setCurrentIndex(1)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.setMinimumHeight(74)
            self.setMaximumHeight(82)
        else:
            self._stack.setCurrentIndex(0)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.setMinimumHeight(260)
            self.setMaximumHeight(16777215)
        _repolish(self)

    def set_interaction_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.setAcceptDrops(enabled)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        )
        if not enabled:
            self._hovered = False
            self._set_drag_active(False)

    def _refresh_icons(self) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        drag_active = bool(self.property("dragActive"))
        icon_color = self._palette.accent_secondary if drag_active else self._palette.accent
        self._hero_icon.setPixmap(
            render_svg_pixmap("upload", icon_color, size=48, device_pixel_ratio=dpr)
        )
        self._compact_icon.setPixmap(
            render_svg_pixmap("upload", icon_color, size=24, device_pixel_ratio=dpr)
        )

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._refresh_icons()
        _repolish(self)

    def _set_drag_active(self, active: bool) -> None:
        if bool(self.property("dragActive")) == active:
            return
        self.setProperty("dragActive", active)
        self._refresh_icons()
        _repolish(self)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        radius = 12.0 if self._compact else 16.0
        clip_rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(clip_rect, radius, radius)
        painter.setClipPath(clip_path)

        drag_active = bool(self.property("dragActive"))
        boost = 1.65 if drag_active else (1.28 if self._hovered and self._enabled else 1.0)
        is_dark = self._palette.mode == "dark"

        if self._compact:
            c1 = QPointF(clip_rect.left() + 44.0, clip_rect.center().y())
            c2 = QPointF(clip_rect.right() - 80.0, clip_rect.center().y())
            r1 = 150.0
            r2 = 220.0
        else:
            c1 = QPointF(
                clip_rect.center().x() - clip_rect.width() * 0.16,
                clip_rect.center().y() - 32.0,
            )
            c2 = QPointF(
                clip_rect.center().x() + clip_rect.width() * 0.18,
                clip_rect.center().y() + 26.0,
            )
            base = min(clip_rect.width(), clip_rect.height())
            r1 = max(180.0, base * 0.62)
            r2 = max(170.0, base * 0.56)

        for center, glow_radius, hex_color, base_alpha in (
            (c1, r1, self._palette.glow_cobalt, 64 if is_dark else 26),
            (c2, r2, self._palette.glow_violet, 62 if is_dark else 24),
        ):
            core = QColor(hex_color)
            core.setAlpha(min(255, int(base_alpha * boost)))
            edge = QColor(hex_color)
            edge.setAlpha(0)
            grad = QRadialGradient(center, glow_radius)
            grad.setColorAt(0.0, core)
            grad.setColorAt(1.0, edge)
            painter.fillRect(clip_rect, grad)

        if not self._compact and self._hero_icon.isVisible():
            icon_center = QPointF(
                self._hero_icon.mapTo(self, self._hero_icon.rect().center())
            )
            halo_core = QColor(self._palette.accent_secondary)
            halo_core.setAlpha(min(255, int((84 if is_dark else 38) * boost)))
            halo_mid = QColor(self._palette.glow_cobalt)
            halo_mid.setAlpha(min(255, int((36 if is_dark else 16) * boost)))
            halo_edge = QColor(self._palette.glow_cobalt)
            halo_edge.setAlpha(0)

            halo = QRadialGradient(icon_center, 74.0)
            halo.setColorAt(0.0, halo_core)
            halo.setColorAt(0.5, halo_mid)
            halo.setColorAt(1.0, halo_edge)
            painter.fillRect(clip_rect, halo)

        painter.end()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def _extract_local_paths(event: QDropEvent | QDragEnterEvent | QDragMoveEvent) -> list[str]:
        mime = event.mimeData()
        if mime is None or not mime.hasUrls():
            return []
        paths: list[str] = []
        for url in mime.urls():
            if url.isLocalFile():
                local = url.toLocalFile()
                if local:
                    paths.append(local)
        return paths

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - Qt override
        if self._enabled and self._extract_local_paths(event):
            event.acceptProposedAction()
            self._set_drag_active(True)
            return
        event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802 - Qt override
        if self._enabled and self._extract_local_paths(event):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # noqa: N802 - Qt override
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - Qt override
        self._set_drag_active(False)
        if not self._enabled:
            event.ignore()
            return
        paths = self._extract_local_paths(event)
        if paths:
            event.acceptProposedAction()
            self.files_dropped.emit(paths)
            return
        event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._enabled and event.button() == Qt.MouseButton.LeftButton:
            self._pressed_inside = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        was_pressed = self._pressed_inside
        self._pressed_inside = False
        if (
            self._enabled
            and was_pressed
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if self._enabled and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class FileRowWidget(QFrame):
    """Single queued file row showing name, size/location, status, and actions."""

    remove_requested = Signal(str)  # item_id
    open_output_requested = Signal(str)  # output_path
    show_details_requested = Signal(str)  # item_id

    def __init__(
        self,
        item: ConversionItem,
        palette: ThemePalette,
        missing_extra_label: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._item_id = item.id
        self._item = item
        self._palette = palette
        self._missing_extra_label = missing_extra_label
        self._output_path_str = ""

        self.setObjectName("fileRow")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(12)

        self._icon_label = QLabel(self)
        self._icon_label.setFixedSize(26, 26)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._icon_label)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        top_line = QHBoxLayout()
        top_line.setSpacing(8)

        self._name_label = ElidedLabel(item.input_path.name, Qt.TextElideMode.ElideMiddle, self)
        self._name_label.setObjectName("fileNameLabel")
        self._name_label.setToolTip(str(item.input_path))
        top_line.addWidget(self._name_label, 1)

        size_text = format_file_size(item.file_size) if item.file_size >= 0 else ""
        self._size_label = QLabel(size_text, self)
        self._size_label.setObjectName("mutedText")
        self._size_label.setVisible(bool(size_text))
        top_line.addWidget(self._size_label)

        text_col.addLayout(top_line)

        self._status_label = QLabel(self)
        self._status_label.setWordWrap(True)
        self._status_label.setObjectName("statusPending")
        text_col.addWidget(self._status_label)

        layout.addLayout(text_col, 1)

        self._details_btn = QPushButton(self)
        self._details_btn.setObjectName("iconButton")
        self._details_btn.setToolTip("Show error details")
        self._details_btn.setFixedSize(32, 32)
        self._details_btn.setIconSize(QSize(16, 16))
        self._details_btn.clicked.connect(lambda: self.show_details_requested.emit(self._item_id))
        layout.addWidget(self._details_btn)

        self._open_btn = QPushButton(self)
        self._open_btn.setObjectName("iconButton")
        self._open_btn.setToolTip("Show Markdown file in folder")
        self._open_btn.setFixedSize(32, 32)
        self._open_btn.setIconSize(QSize(16, 16))
        self._open_btn.clicked.connect(self._on_open_clicked)
        layout.addWidget(self._open_btn)

        self._remove_btn = QPushButton(self)
        self._remove_btn.setObjectName("iconButton")
        self._remove_btn.setToolTip("Remove from queue")
        self._remove_btn.setFixedSize(32, 32)
        self._remove_btn.setIconSize(QSize(14, 14))
        self._remove_btn.clicked.connect(lambda: self.remove_requested.emit(self._item_id))
        layout.addWidget(self._remove_btn)

        self.update_from_item(item, missing_extra_label=missing_extra_label, palette=palette)

    @property
    def item_id(self) -> str:
        return self._item_id

    def _on_open_clicked(self) -> None:
        if self._output_path_str:
            self.open_output_requested.emit(self._output_path_str)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update_from_item(
            self._item,
            missing_extra_label=self._missing_extra_label,
            palette=palette,
        )

    def update_from_item(
        self,
        item: ConversionItem,
        missing_extra_label: str = "",
        palette: ThemePalette | None = None,
    ) -> None:
        self._item = item
        self._missing_extra_label = missing_extra_label
        if palette is not None:
            self._palette = palette

        p = self._palette
        dpr = max(1.0, float(self.devicePixelRatioF()))

        self._name_label.setText(item.input_path.name)
        self._name_label.setToolTip(str(item.input_path))

        size_text = format_file_size(item.file_size) if item.file_size >= 0 else ""
        self._size_label.setText(size_text)
        self._size_label.setVisible(bool(size_text))

        self._details_btn.setIcon(get_icon("info", p.text_secondary, size=16, device_pixel_ratio=dpr))
        self._open_btn.setIcon(get_icon("folder", p.text_secondary, size=16, device_pixel_ratio=dpr))
        self._remove_btn.setIcon(get_icon("close", p.text_muted, size=14, device_pixel_ratio=dpr))

        status = item.status
        self._output_path_str = ""
        self._open_btn.setVisible(False)
        self._details_btn.setVisible(False)
        self._remove_btn.setEnabled(status != ConversionStatus.CONVERTING)

        if status == ConversionStatus.PENDING:
            parent_str = str(item.input_path.parent)
            if missing_extra_label:
                self._icon_label.setPixmap(
                    render_svg_pixmap("warning", p.warning, size=20, device_pixel_ratio=dpr)
                )
                self._status_label.setText(
                    f"Missing component: {missing_extra_label} — will prompt before converting"
                )
                self._status_label.setObjectName("statusCancelled")
            else:
                self._icon_label.setPixmap(
                    render_svg_pixmap("file", p.accent, size=20, device_pixel_ratio=dpr)
                )
                self._status_label.setText(f"Ready · {parent_str}")
                self._status_label.setObjectName("statusPending")
            self._status_label.setToolTip(parent_str)

        elif status == ConversionStatus.CONVERTING:
            target = item.output_path.name if item.output_path else "Markdown"
            self._icon_label.setPixmap(
                render_svg_pixmap("refresh", p.accent_secondary, size=20, device_pixel_ratio=dpr)
            )
            self._status_label.setText(f"Converting to {target}...")
            self._status_label.setObjectName("statusConverting")
            self._status_label.setToolTip(str(item.output_path) if item.output_path else "")

        elif status == ConversionStatus.SUCCEEDED:
            out_path: Path | None = item.output_path
            out_name = out_path.name if out_path is not None else "output.md"
            self._icon_label.setPixmap(
                render_svg_pixmap("check", p.success, size=20, device_pixel_ratio=dpr)
            )
            self._status_label.setText(f"Saved as {out_name}")
            self._status_label.setObjectName("statusSuccess")
            if out_path is not None:
                self._output_path_str = str(out_path)
                self._status_label.setToolTip(str(out_path))
                self._open_btn.setVisible(True)

        elif status == ConversionStatus.FAILED:
            self._icon_label.setPixmap(
                render_svg_pixmap("error", p.danger, size=20, device_pixel_ratio=dpr)
            )
            self._status_label.setText(item.error_message or "Conversion failed.")
            self._status_label.setObjectName("statusError")
            self._status_label.setToolTip(item.details or item.error_message)
            self._details_btn.setVisible(bool(item.details))

        elif status == ConversionStatus.CANCELLED:
            self._icon_label.setPixmap(
                render_svg_pixmap("warning", p.warning, size=20, device_pixel_ratio=dpr)
            )
            self._status_label.setText(item.error_message or "Cancelled.")
            self._status_label.setObjectName("statusCancelled")
            self._status_label.setToolTip("")

        _repolish(self._status_label)


class ExpandableLogWidget(QWidget):
    """Collapsible monospace log view with Copy/Clear actions and theme-safe colors."""

    toggled = Signal(bool)

    _MAX_LINES = 2000

    def __init__(
        self,
        palette: ThemePalette,
        collapsed_label: str = "Show log details",
        expanded_label: str = "Hide log details",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._collapsed_label = collapsed_label
        self._expanded_label = expanded_label
        self._expanded = False
        self._entries: deque[tuple[str, bool]] = deque(maxlen=self._MAX_LINES)
        self._rendered_count = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)

        self._toggle_btn = QPushButton(collapsed_label, self)
        self._toggle_btn.setObjectName("ghostButton")
        self._toggle_btn.setIconSize(QSize(14, 14))
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.clicked.connect(lambda: self.set_expanded(not self._expanded))
        header.addWidget(self._toggle_btn)

        header.addStretch(1)

        self._copy_btn = QPushButton("Copy log", self)
        self._copy_btn.setObjectName("ghostButton")
        self._copy_btn.setVisible(False)
        self._copy_btn.clicked.connect(self._copy_log)
        header.addWidget(self._copy_btn)

        self._clear_btn = QPushButton("Clear", self)
        self._clear_btn.setObjectName("ghostButton")
        self._clear_btn.setVisible(False)
        self._clear_btn.clicked.connect(self.clear_log)
        header.addWidget(self._clear_btn)

        layout.addLayout(header)

        self._text_edit = QPlainTextEdit(self)
        self._text_edit.setObjectName("logView")
        self._text_edit.setReadOnly(True)
        self._text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._text_edit.setMaximumBlockCount(self._MAX_LINES)
        self._text_edit.setMinimumHeight(140)
        self._text_edit.setMaximumHeight(220)
        self._text_edit.setVisible(False)
        layout.addWidget(self._text_edit)

        self.apply_palette(palette)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self._text_edit.setVisible(expanded)
        self._copy_btn.setVisible(expanded)
        self._clear_btn.setVisible(expanded)
        self._update_toggle_button()
        self.toggled.emit(expanded)

    def append_line(self, text: str, is_error: bool = False) -> None:
        entry = (text, is_error)
        self._entries.append(entry)
        self._insert_entry(text, is_error)

    def clear_log(self) -> None:
        self._entries.clear()
        self._rendered_count = 0
        self._text_edit.clear()

    def get_text(self) -> str:
        return "\n".join(line for line, _ in self._entries)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._update_toggle_button()
        self._rebuild_document()

    def _update_toggle_button(self) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        icon_name = "chevron_down" if self._expanded else "chevron_right"
        self._toggle_btn.setText(self._expanded_label if self._expanded else self._collapsed_label)
        self._toggle_btn.setIcon(
            get_icon(icon_name, self._palette.text_secondary, size=14, device_pixel_ratio=dpr)
        )

    def _insert_entry(self, text: str, is_error: bool) -> None:
        cursor = self._text_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._rendered_count > 0:
            cursor.insertBlock()
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(self._palette.log_error if is_error else self._palette.log_text))
        cursor.setCharFormat(fmt)
        cursor.insertText(text)
        self._rendered_count += 1
        self._text_edit.setTextCursor(cursor)
        scrollbar = self._text_edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _rebuild_document(self) -> None:
        self._text_edit.clear()
        self._rendered_count = 0
        for text, is_error in self._entries:
            self._insert_entry(text, is_error)

    def _copy_log(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.get_text())
        self._copy_btn.setText("Copied")
        QTimer.singleShot(1400, self._restore_copy_label)

    def _restore_copy_label(self) -> None:
        self._copy_btn.setText("Copy log")