"""First-launch setup wizard for downloading Python 3.12 and MarkItDown extras."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from markfunnel import APP_NAME, INDEPENDENCE_NOTICE
from markfunnel.config import AppConfig
from markfunnel.formats import (
    AUDIO_AND_FFMPEG_NOTICE,
    EXTRA_OPTIONS,
    get_builtin_labels_summary,
    normalize_extras,
)
from markfunnel.paths import get_app_dir, get_uv_path
from markfunnel.runtime_manager import RuntimeManager
from markfunnel.theme import ThemePalette, get_palette
from markfunnel.ui.icons import get_icon, render_svg_pixmap
from markfunnel.ui.widgets import ExpandableLogWidget
from PySide6.QtGui import QCloseEvent, QDesktopServices, QPainter, QPaintEvent
from markfunnel.theme import ThemePalette, apply_theme, get_palette, paint_ambient_backdrop


class SetupDialog(QDialog):
    """Guides the user through selecting optional MarkItDown components on first run."""

    def __init__(
        self,
        config: AppConfig,
        runtime_manager: RuntimeManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._runtime_manager = runtime_manager
        self._palette: ThemePalette = get_palette(config.theme)
        self._checkboxes: dict[str, QCheckBox] = {}
        self._installing = False
        self._signals_connected = False

        self.setWindowTitle(f"{APP_NAME} — First-Time Setup")
        self.setModal(True)
        self.resize(650, 720)
        self.setMinimumSize(560, 560)

        self._build_ui()
        self._connect_runtime_signals()
        self._load_initial_selection()
        self.apply_palette(self._palette)

        if not self._runtime_manager.has_uv():
            self._show_error(
                f"uv.exe was not found at {get_uv_path()}. "
                "Please extract the complete MarkFunnel release archive and click Retry."
            )
            self._retry_btn.setVisible(True)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        # Header
        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        self._app_badge = QLabel(self)
        self._app_badge.setFixedSize(40, 40)
        self._app_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_row.addWidget(self._app_badge)

        header_text = QVBoxLayout()
        header_text.setSpacing(2)

        title = QLabel(f"Welcome to {APP_NAME}", self)
        title.setObjectName("pageTitle")
        header_text.addWidget(title)

        subtitle = QLabel(
            "Select the file formats you need. Python 3.12 and MarkItDown are downloaded "
            f"locally inside {get_app_dir().name}\\runtime.",
            self,
        )
        subtitle.setObjectName("secondaryText")
        subtitle.setWordWrap(True)
        header_text.addWidget(subtitle)

        header_row.addLayout(header_text, 1)
        root.addLayout(header_row)

        # Scrollable main body so nothing clips on scaled displays (125%–175%).
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget(scroll)
        body.setObjectName("scrollContent")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 4, 0)
        body_layout.setSpacing(12)

        # Built-in formats info banner
        builtin_banner = QFrame(body)
        builtin_banner.setObjectName("infoBanner")
        builtin_layout = QHBoxLayout(builtin_banner)
        builtin_layout.setContentsMargins(12, 10, 12, 10)
        builtin_layout.setSpacing(10)

        self._info_icon = QLabel(builtin_banner)
        self._info_icon.setFixedSize(18, 18)
        builtin_layout.addWidget(self._info_icon, 0, Qt.AlignmentFlag.AlignTop)

        builtin_text = QLabel(
            f"Built-in formats work without any extra component: {get_builtin_labels_summary()}.",
            builtin_banner,
        )
        builtin_text.setObjectName("secondaryText")
        builtin_text.setWordWrap(True)
        builtin_layout.addWidget(builtin_text, 1)
        body_layout.addWidget(builtin_banner)

        # Extras card
        card = QFrame(body)
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        select_header = QHBoxLayout()
        select_title = QLabel("Optional Components", card)
        select_title.setObjectName("sectionTitle")
        select_header.addWidget(select_title)
        select_header.addStretch(1)

        self._select_all_cb = QCheckBox("Select all", card)
        self._select_all_cb.setTristate(True)
        self._select_all_cb.clicked.connect(self._on_select_all_clicked)
        select_header.addWidget(self._select_all_cb)
        card_layout.addLayout(select_header)

        divider = QFrame(card)
        divider.setObjectName("divider")
        card_layout.addWidget(divider)

        for extra in EXTRA_OPTIONS:
            row_layout = QVBoxLayout()
            row_layout.setContentsMargins(0, 2, 0, 2)
            row_layout.setSpacing(2)

            cb = QCheckBox(f"{extra.label} ({extra.id})", card)
            cb.stateChanged.connect(self._sync_select_all)
            self._checkboxes[extra.id] = cb
            row_layout.addWidget(cb)

            meta_parts = [extra.description]
            if extra.requires_internet:
                meta_parts.append("Requires internet")
            if extra.may_require_ffmpeg:
                meta_parts.append("May require FFmpeg")
            meta_label = QLabel(" · ".join(meta_parts), card)
            meta_label.setObjectName("mutedText")
            meta_label.setWordWrap(True)
            meta_label.setContentsMargins(26, 0, 0, 0)
            row_layout.addWidget(meta_label)

            card_layout.addLayout(row_layout)

        body_layout.addWidget(card)

        # Audio / FFmpeg warning banner
        warn_banner = QFrame(body)
        warn_banner.setObjectName("warningBanner")
        warn_layout = QHBoxLayout(warn_banner)
        warn_layout.setContentsMargins(12, 10, 12, 10)
        warn_layout.setSpacing(10)

        self._warn_icon = QLabel(warn_banner)
        self._warn_icon.setFixedSize(18, 18)
        warn_layout.addWidget(self._warn_icon, 0, Qt.AlignmentFlag.AlignTop)

        warn_label = QLabel(AUDIO_AND_FFMPEG_NOTICE, warn_banner)
        warn_label.setObjectName("secondaryText")
        warn_label.setWordWrap(True)
        warn_layout.addWidget(warn_label, 1)
        body_layout.addWidget(warn_banner)

        # Progress area
        self._progress_card = QFrame(body)
        self._progress_card.setObjectName("card")
        prog_layout = QVBoxLayout(self._progress_card)
        prog_layout.setContentsMargins(14, 12, 14, 12)
        prog_layout.setSpacing(8)

        self._status_label = QLabel("Ready to install.", self._progress_card)
        self._status_label.setObjectName("secondaryText")
        self._status_label.setWordWrap(True)
        prog_layout.addWidget(self._status_label)

        self._progress_bar = QProgressBar(self._progress_card)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        prog_layout.addWidget(self._progress_bar)

        self._progress_card.setVisible(False)
        body_layout.addWidget(self._progress_card)

        # Error banner (shown only when an error occurs)
        self._error_banner = QFrame(body)
        self._error_banner.setObjectName("errorBanner")
        err_layout = QHBoxLayout(self._error_banner)
        err_layout.setContentsMargins(12, 10, 12, 10)
        err_layout.setSpacing(10)

        self._error_icon = QLabel(self._error_banner)
        self._error_icon.setFixedSize(18, 18)
        err_layout.addWidget(self._error_icon, 0, Qt.AlignmentFlag.AlignTop)

        self._error_label = QLabel("", self._error_banner)
        self._error_label.setObjectName("statusError")
        self._error_label.setWordWrap(True)
        self._error_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        err_layout.addWidget(self._error_label, 1)

        self._error_banner.setVisible(False)
        body_layout.addWidget(self._error_banner)

        # Expandable installation log
        self._log_widget = ExpandableLogWidget(self._palette, parent=body)
        body_layout.addWidget(self._log_widget)

        body_layout.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # Footer divider
        footer_divider = QFrame(self)
        footer_divider.setObjectName("divider")
        root.addWidget(footer_divider)

        # Footer independence note + buttons
        disclaimer = QLabel(INDEPENDENCE_NOTICE, self)
        disclaimer.setObjectName("mutedText")
        disclaimer.setWordWrap(True)
        root.addWidget(disclaimer)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self._cancel_exit_btn = QPushButton("Exit", self)
        self._cancel_exit_btn.clicked.connect(self._on_cancel_or_exit)
        btn_row.addWidget(self._cancel_exit_btn)

        btn_row.addStretch(1)

        self._retry_btn = QPushButton("Retry", self)
        self._retry_btn.setIconSize(QSize(15, 15))
        self._retry_btn.setVisible(False)
        self._retry_btn.clicked.connect(self._start_setup)
        btn_row.addWidget(self._retry_btn)

        self._install_btn = QPushButton("Install && Continue", self)
        self._install_btn.setObjectName("primaryButton")
        self._install_btn.setIconSize(QSize(16, 16))
        self._install_btn.setDefault(True)
        self._install_btn.clicked.connect(self._start_setup)
        btn_row.addWidget(self._install_btn)

        root.addLayout(btn_row)

    def _connect_runtime_signals(self) -> None:
        if self._signals_connected:
            return
        self._runtime_manager.operation_started.connect(self._on_operation_started)
        self._runtime_manager.progress_changed.connect(self._on_progress_changed)
        self._runtime_manager.log_line.connect(self._on_log_line)
        self._runtime_manager.operation_finished.connect(self._on_operation_finished)
        self._signals_connected = True

    def _disconnect_runtime_signals(self) -> None:
        if not self._signals_connected:
            return
        self._runtime_manager.operation_started.disconnect(self._on_operation_started)
        self._runtime_manager.progress_changed.disconnect(self._on_progress_changed)
        self._runtime_manager.log_line.disconnect(self._on_log_line)
        self._runtime_manager.operation_finished.disconnect(self._on_operation_finished)
        self._signals_connected = False

    def _load_initial_selection(self) -> None:
        selected = set(normalize_extras(self._config.selected_extras))
        for extra_id, cb in self._checkboxes.items():
            cb.blockSignals(True)
            cb.setChecked(extra_id in selected)
            cb.blockSignals(False)
        self._sync_select_all()

    def _selected_extras(self) -> list[str]:
        return [extra.id for extra in EXTRA_OPTIONS if self._checkboxes[extra.id].isChecked()]

    def _all_selected(self) -> bool:
        return all(cb.isChecked() for cb in self._checkboxes.values())

    def _sync_select_all(self) -> None:
        checked_count = sum(1 for cb in self._checkboxes.values() if cb.isChecked())
        total = len(self._checkboxes)
        self._select_all_cb.blockSignals(True)
        if checked_count == 0:
            self._select_all_cb.setCheckState(Qt.CheckState.Unchecked)
        elif checked_count == total:
            self._select_all_cb.setCheckState(Qt.CheckState.Checked)
        else:
            self._select_all_cb.setCheckState(Qt.CheckState.PartiallyChecked)
        self._select_all_cb.blockSignals(False)

    def _on_select_all_clicked(self) -> None:
        check_all = not self._all_selected()
        for cb in self._checkboxes.values():
            cb.blockSignals(True)
            cb.setChecked(check_all)
            cb.blockSignals(False)
        self._sync_select_all()

    def _set_controls_locked(self, locked: bool) -> None:
        self._select_all_cb.setEnabled(not locked)
        for cb in self._checkboxes.values():
            cb.setEnabled(not locked)
        self._install_btn.setEnabled(not locked)
        self._retry_btn.setEnabled(not locked)
        self._cancel_exit_btn.setText("Cancel" if locked else "Exit")

    def _show_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_banner.setVisible(True)

    def _hide_error(self) -> None:
        self._error_label.setText("")
        self._error_banner.setVisible(False)

    def _start_setup(self) -> None:
        if self._installing or self._runtime_manager.is_busy():
            return

        self._hide_error()
        self._retry_btn.setVisible(False)
        self._progress_card.setVisible(True)
        self._progress_bar.setValue(0)
        self._status_label.setText("Starting setup...")

        extras = self._selected_extras()
        self._config.selected_extras = list(extras)
        started = self._runtime_manager.setup_runtime(extras)
        if not started:
            self._show_error("Another runtime operation is currently running. Please wait and retry.")
            self._retry_btn.setVisible(True)

    def _on_operation_started(self, op_name: str, description: str) -> None:
        if op_name != "setup":
            return
        self._installing = True
        self._progress_card.setVisible(True)
        self._status_label.setText(description)
        self._set_controls_locked(True)

    def _on_progress_changed(self, percent: int, status_text: str) -> None:
        if not self._installing:
            return
        clamped = max(0, min(100, percent))
        self._progress_bar.setValue(clamped)
        self._status_label.setText(f"{clamped}% — {status_text}")

    def _on_log_line(self, line: str, is_error: bool) -> None:
        self._log_widget.append_line(line, is_error=is_error)

    def _on_operation_finished(
        self,
        success: bool,
        op_name: str,
        version: str,
        installed_extras: list,
        error_message: str,
    ) -> None:
        if op_name != "setup":
            return
        self._installing = False
        self._set_controls_locked(False)

        if success:
            self._progress_bar.setValue(100)
            version_text = f" v{version}" if version else ""
            self._status_label.setText(f"MarkItDown{version_text} is ready.")
            self.accept()
            return

        self._status_label.setText("Setup did not complete.")
        self._show_error(error_message or "Setup failed. Check the log details below and click Retry.")
        self._retry_btn.setVisible(True)
        self._log_widget.set_expanded(True)

    def _on_cancel_or_exit(self) -> None:
        if self._installing:
            self._cancel_exit_btn.setEnabled(False)
            self._status_label.setText("Cancelling setup...")
            self._runtime_manager.cancel()
            self._cancel_exit_btn.setEnabled(True)
            return
        self.reject()

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        dpr = max(1.0, float(self.devicePixelRatioF()))

        app_icon = self.windowIcon()
        if not app_icon.isNull():
            self._app_badge.setPixmap(app_icon.pixmap(QSize(36, 36)))
        else:
            self._app_badge.setPixmap(
                render_svg_pixmap("download", palette.accent, size=32, device_pixel_ratio=dpr)
            )

        self._info_icon.setPixmap(
            render_svg_pixmap("info", palette.info, size=18, device_pixel_ratio=dpr)
        )
        self._warn_icon.setPixmap(
            render_svg_pixmap("warning", palette.warning, size=18, device_pixel_ratio=dpr)
        )
        self._error_icon.setPixmap(
            render_svg_pixmap("error", palette.danger, size=18, device_pixel_ratio=dpr)
        )
        self._retry_btn.setIcon(
            get_icon("refresh", palette.text, size=15, device_pixel_ratio=dpr)
        )
        self._install_btn.setIcon(
            get_icon("download", palette.accent_text, size=16, device_pixel_ratio=dpr)
        )
        self._log_widget.apply_palette(palette)
        self.update()

    def done(self, result: int) -> None:
        self._disconnect_runtime_signals()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._installing:
            reply = QMessageBox.question(
                self,
                f"{APP_NAME} — Cancel Setup?",
                "Setup is currently in progress. Do you want to cancel it and exit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._runtime_manager.cancel()
        self._disconnect_runtime_signals()
        super().closeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_ambient_backdrop(painter, self.rect(), self._palette)
        painter.end()