"""Main desktop window for MarkFunnel."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from markfunnel import APP_NAME, INDEPENDENCE_NOTICE
from markfunnel.config import AppConfig, save_config
from markfunnel.conversion_queue import ConversionItem, ConversionQueue, ConversionStatus
from markfunnel.file_utils import collect_input_files
from markfunnel.formats import (
    AUDIO_AND_FFMPEG_NOTICE,
    EXTRA_BY_ID,
    ExtraOption,
    build_file_dialog_filter,
    get_builtin_labels_summary,
    get_missing_extras_for_paths,
    normalize_extras,
)
from markfunnel.paths import get_app_dir, normalize_dir_key
from markfunnel.runtime_manager import RuntimeManager
from markfunnel.theme import ThemePalette, apply_theme, get_palette
from markfunnel.ui.icons import get_icon, render_svg_pixmap
from markfunnel.ui.settings_dialog import SettingsDialog
from markfunnel.ui.setup_dialog import SetupDialog
from markfunnel.ui.widgets import DropZoneWidget, ExpandableLogWidget, FileRowWidget
from PySide6.QtGui import QCloseEvent, QDesktopServices, QPainter, QPaintEvent
from markfunnel.theme import ThemePalette, apply_theme, get_palette, paint_ambient_backdrop

def _repolish(widget: QWidget) -> None:
    """Re-evaluate Qt stylesheet rules after changing objectName or properties."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class MainWindow(QMainWindow):
    """Primary MarkFunnel window featuring a large drop area and conversion queue."""

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._palette: ThemePalette = get_palette(config.theme)
        self._runtime_manager = RuntimeManager(config=config, parent=self)
        self._queue = ConversionQueue(parent=self)
        self._row_widgets: dict[str, FileRowWidget] = {}

        self._runtime_ready = False
        self._runtime_busy = False
        self._modal_open = False
        self._convert_after_install = False
        self._last_failed_runtime_op: tuple[str, list[str]] | None = None
        self._missing_extras_cache: list[ExtraOption] = []
        self._last_browse_dir = self._default_browse_dir()

        self.setWindowTitle(APP_NAME)
        self.resize(820, 620)
        self.setMinimumSize(640, 480)

        self._build_ui()
        self._connect_signals()
        self._update_header_badge()
        self.apply_palette(self._palette)

    @staticmethod
    def _default_browse_dir() -> str:
        home = Path.home()
        for candidate in (home / "Documents", home / "Desktop", home):
            if candidate.is_dir():
                return str(candidate)
        return str(get_app_dir())

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("centralSurface")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)

        # Minimal top header
        header = QHBoxLayout()
        header.setSpacing(10)

        self._brand_icon = QLabel(central)
        self._brand_icon.setFixedSize(28, 28)
        self._brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self._brand_icon)

        title = QLabel(APP_NAME, central)
        title.setObjectName("appTitle")
        header.addWidget(title)

        header.addStretch(1)

        self._runtime_badge = QLabel("Checking runtime...", central)
        self._runtime_badge.setObjectName("versionBadge")
        header.addWidget(self._runtime_badge)

        self._settings_btn = QPushButton("Settings", central)
        self._settings_btn.setObjectName("ghostButton")
        self._settings_btn.setIconSize(QSize(17, 17))
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._open_settings_dialog)
        header.addWidget(self._settings_btn)

        root.addLayout(header)

        # Runtime maintenance panel (auto-repair / missing-extra install / uv errors)
        self._runtime_panel = QFrame(central)
        self._runtime_panel.setObjectName("card")
        rp_layout = QVBoxLayout(self._runtime_panel)
        rp_layout.setContentsMargins(14, 12, 14, 12)
        rp_layout.setSpacing(8)

        rp_top = QHBoxLayout()
        rp_top.setSpacing(10)

        self._runtime_panel_icon = QLabel(self._runtime_panel)
        self._runtime_panel_icon.setFixedSize(18, 18)
        rp_top.addWidget(self._runtime_panel_icon, 0, Qt.AlignmentFlag.AlignTop)

        self._runtime_panel_label = QLabel("", self._runtime_panel)
        self._runtime_panel_label.setObjectName("secondaryText")
        self._runtime_panel_label.setWordWrap(True)
        self._runtime_panel_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        rp_top.addWidget(self._runtime_panel_label, 1)

        self._runtime_cancel_btn = QPushButton("Cancel", self._runtime_panel)
        self._runtime_cancel_btn.setVisible(False)
        self._runtime_cancel_btn.clicked.connect(self._on_cancel_runtime_clicked)
        rp_top.addWidget(self._runtime_cancel_btn)

        self._runtime_retry_btn = QPushButton("Retry", self._runtime_panel)
        self._runtime_retry_btn.setIconSize(QSize(14, 14))
        self._runtime_retry_btn.setVisible(False)
        self._runtime_retry_btn.clicked.connect(self._on_retry_runtime_clicked)
        rp_top.addWidget(self._runtime_retry_btn)

        self._runtime_dismiss_btn = QPushButton(self._runtime_panel)
        self._runtime_dismiss_btn.setObjectName("iconButton")
        self._runtime_dismiss_btn.setFixedSize(28, 28)
        self._runtime_dismiss_btn.setIconSize(QSize(13, 13))
        self._runtime_dismiss_btn.setToolTip("Dismiss message")
        self._runtime_dismiss_btn.setVisible(False)
        self._runtime_dismiss_btn.clicked.connect(lambda: self._runtime_panel.setVisible(False))
        rp_top.addWidget(self._runtime_dismiss_btn)

        rp_layout.addLayout(rp_top)

        self._runtime_progress = QProgressBar(self._runtime_panel)
        self._runtime_progress.setRange(0, 100)
        self._runtime_progress.setValue(0)
        self._runtime_progress.setTextVisible(False)
        self._runtime_progress.setVisible(False)
        rp_layout.addWidget(self._runtime_progress)

        self._runtime_log = ExpandableLogWidget(
            self._palette,
            collapsed_label="Show setup log",
            expanded_label="Hide setup log",
            parent=self._runtime_panel,
        )
        self._runtime_log.setVisible(False)
        rp_layout.addWidget(self._runtime_log)

        self._runtime_panel.setVisible(False)
        root.addWidget(self._runtime_panel)

        # Transient notice banner (e.g., folders ignored, missing source paths)
        self._notice_banner = QFrame(central)
        self._notice_banner.setObjectName("warningBanner")
        nb_layout = QHBoxLayout(self._notice_banner)
        nb_layout.setContentsMargins(12, 9, 10, 9)
        nb_layout.setSpacing(10)

        self._notice_icon = QLabel(self._notice_banner)
        self._notice_icon.setFixedSize(16, 16)
        nb_layout.addWidget(self._notice_icon, 0, Qt.AlignmentFlag.AlignTop)

        self._notice_label = QLabel("", self._notice_banner)
        self._notice_label.setObjectName("secondaryText")
        self._notice_label.setWordWrap(True)
        nb_layout.addWidget(self._notice_label, 1)

        self._notice_dismiss_btn = QPushButton(self._notice_banner)
        self._notice_dismiss_btn.setObjectName("iconButton")
        self._notice_dismiss_btn.setFixedSize(26, 26)
        self._notice_dismiss_btn.setIconSize(QSize(12, 12))
        self._notice_dismiss_btn.setToolTip("Dismiss notice")
        self._notice_dismiss_btn.clicked.connect(lambda: self._notice_banner.setVisible(False))
        nb_layout.addWidget(self._notice_dismiss_btn)

        self._notice_banner.setVisible(False)
        root.addWidget(self._notice_banner)

        # Main drop zone (fills empty window; becomes compact strip once files are queued)
        self._drop_zone = DropZoneWidget(self._palette, parent=central)
        self._drop_zone.set_formats_hint(
            f"Built-in: {get_builtin_labels_summary()} · Optional extras configurable in Settings"
        )
        root.addWidget(self._drop_zone, 1)

        # Queue section (hidden while empty)
        self._queue_container = QWidget(central)
        queue_layout = QVBoxLayout(self._queue_container)
        queue_layout.setContentsMargins(0, 0, 0, 0)
        queue_layout.setSpacing(10)

        # Queue toolbar
        q_header = QHBoxLayout()
        q_header.setSpacing(10)

        self._queue_count_label = QLabel("Files to convert", self._queue_container)
        self._queue_count_label.setObjectName("sectionTitle")
        q_header.addWidget(self._queue_count_label)

        self._queue_summary_label = QLabel("", self._queue_container)
        self._queue_summary_label.setObjectName("mutedText")
        q_header.addWidget(self._queue_summary_label)

        q_header.addStretch(1)

        self._clear_done_btn = QPushButton("Clear completed", self._queue_container)
        self._clear_done_btn.setObjectName("ghostButton")
        self._clear_done_btn.setVisible(False)
        self._clear_done_btn.clicked.connect(self._queue.clear_completed)
        q_header.addWidget(self._clear_done_btn)

        self._clear_all_btn = QPushButton("Clear list", self._queue_container)
        self._clear_all_btn.setObjectName("ghostButton")
        self._clear_all_btn.setIconSize(QSize(14, 14))
        self._clear_all_btn.clicked.connect(self._on_clear_all_clicked)
        q_header.addWidget(self._clear_all_btn)

        queue_layout.addLayout(q_header)

        # Missing component suggestion banner
        self._missing_banner = QFrame(self._queue_container)
        self._missing_banner.setObjectName("warningBanner")
        mb_layout = QHBoxLayout(self._missing_banner)
        mb_layout.setContentsMargins(12, 9, 12, 9)
        mb_layout.setSpacing(10)

        self._missing_icon = QLabel(self._missing_banner)
        self._missing_icon.setFixedSize(18, 18)
        mb_layout.addWidget(self._missing_icon, 0, Qt.AlignmentFlag.AlignTop)

        self._missing_label = QLabel("", self._missing_banner)
        self._missing_label.setObjectName("secondaryText")
        self._missing_label.setWordWrap(True)
        mb_layout.addWidget(self._missing_label, 1)

        self._install_missing_btn = QPushButton("Install missing", self._missing_banner)
        self._install_missing_btn.setIconSize(QSize(14, 14))
        self._install_missing_btn.clicked.connect(self._on_install_missing_clicked)
        mb_layout.addWidget(self._install_missing_btn)

        self._missing_banner.setVisible(False)
        queue_layout.addWidget(self._missing_banner)

        # Scrollable list of queued file rows
        self._rows_scroll = QScrollArea(self._queue_container)
        self._rows_scroll.setWidgetResizable(True)
        self._rows_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._rows_host = QWidget(self._rows_scroll)
        self._rows_host.setObjectName("scrollContent")
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 4, 0)
        self._rows_layout.setSpacing(8)
        self._rows_layout.addStretch(1)

        self._rows_scroll.setWidget(self._rows_host)
        queue_layout.addWidget(self._rows_scroll, 1)

        # Overall conversion progress bar
        self._conversion_progress = QProgressBar(self._queue_container)
        self._conversion_progress.setRange(0, 100)
        self._conversion_progress.setValue(0)
        self._conversion_progress.setTextVisible(False)
        self._conversion_progress.setVisible(False)
        queue_layout.addWidget(self._conversion_progress)

        # Collapsible conversion log
        self._conversion_log = ExpandableLogWidget(
            self._palette,
            collapsed_label="Show conversion log",
            expanded_label="Hide conversion log",
            parent=self._queue_container,
        )
        queue_layout.addWidget(self._conversion_log)

        # Bottom action bar (hidden when queue is empty)
        action_bar = QHBoxLayout()
        action_bar.setSpacing(10)

        self._output_hint = QLabel(
            "Markdown files are saved beside originals without overwriting (e.g., name (1).md).",
            self._queue_container,
        )
        self._output_hint.setObjectName("mutedText")
        self._output_hint.setWordWrap(True)
        action_bar.addWidget(self._output_hint, 1)

        self._retry_failed_btn = QPushButton("Retry failed", self._queue_container)
        self._retry_failed_btn.setIconSize(QSize(15, 15))
        self._retry_failed_btn.setVisible(False)
        self._retry_failed_btn.clicked.connect(self._on_retry_failed_clicked)
        action_bar.addWidget(self._retry_failed_btn)

        self._cancel_convert_btn = QPushButton("Cancel", self._queue_container)
        self._cancel_convert_btn.setIconSize(QSize(14, 14))
        self._cancel_convert_btn.setVisible(False)
        self._cancel_convert_btn.clicked.connect(self._queue.cancel)
        action_bar.addWidget(self._cancel_convert_btn)

        self._convert_btn = QPushButton("Convert", self._queue_container)
        self._convert_btn.setObjectName("primaryButton")
        self._convert_btn.setIconSize(QSize(15, 15))
        self._convert_btn.setMinimumWidth(124)
        self._convert_btn.clicked.connect(self._on_convert_clicked)
        action_bar.addWidget(self._convert_btn)

        queue_layout.addLayout(action_bar)

        self._queue_container.setVisible(False)
        root.addWidget(self._queue_container, 1)

        # Subtle footer independence notice
        footer_lbl = QLabel(INDEPENDENCE_NOTICE, central)
        footer_lbl.setObjectName("mutedText")
        footer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_lbl.setWordWrap(True)
        root.addWidget(footer_lbl)

    def _connect_signals(self) -> None:
        self._drop_zone.files_dropped.connect(self._add_raw_paths)
        self._drop_zone.clicked.connect(self._open_file_dialog)

        self._queue.queue_changed.connect(self._sync_queue_view)
        self._queue.item_updated.connect(self._on_queue_item_updated)
        self._queue.conversion_started.connect(self._on_conversion_started)
        self._queue.progress_changed.connect(self._on_conversion_progress)
        self._queue.conversion_finished.connect(self._on_conversion_finished)
        self._queue.log_line.connect(self._conversion_log.append_line)

        self._runtime_manager.operation_started.connect(self._on_runtime_operation_started)
        self._runtime_manager.progress_changed.connect(self._on_runtime_progress_changed)
        self._runtime_manager.log_line.connect(self._on_runtime_log_line)
        self._runtime_manager.health_check_finished.connect(self._on_health_check_finished)
        self._runtime_manager.operation_finished.connect(self._on_runtime_operation_finished)

    # ------------------------------------------------------------------
    # Startup flow & health check / auto-repair
    # ------------------------------------------------------------------

    def start_initial_flow(self) -> None:
        """Launch first-run setup or verify/auto-repair the local runtime."""
        if not self._config.setup_completed and not self._runtime_manager.is_runtime_present():
            self._open_setup_dialog(close_on_reject=True)
            return

        self._runtime_badge.setText("Checking runtime...")
        self._runtime_manager.run_health_check()

    def _open_setup_dialog(self, close_on_reject: bool = False) -> None:
        self._modal_open = True
        dialog = SetupDialog(self._config, self._runtime_manager, parent=self)
        result = dialog.exec()
        self._modal_open = False

        if result == SetupDialog.DialogCode.Accepted:
            self._runtime_ready = True
            self._runtime_busy = False
            self._update_header_badge()
            self._refresh_all_rows()
            self._update_controls_state()
            return

        if close_on_reject:
            self.close()

    def _on_health_check_finished(
        self,
        healthy: bool,
        needs_repair: bool,
        version: str,
        reason: str,
    ) -> None:
        if self._modal_open:
            return

        if healthy:
            self._runtime_ready = True
            self._runtime_busy = False
            if not self._config.setup_completed or not self._config.last_app_dir:
                self._config.setup_completed = True
                self._config.last_app_dir = normalize_dir_key(get_app_dir())
                if version:
                    self._config.markitdown_version = version
                try:
                    save_config(self._config)
                except OSError:
                    pass
            self._runtime_panel.setVisible(False)
            self._update_header_badge()
            self._refresh_all_rows()
            self._update_controls_state()
            return

        if not needs_repair:
            if not self._config.setup_completed and not self._runtime_manager.is_runtime_present():
                self._open_setup_dialog(close_on_reject=True)
                return

            self._runtime_ready = False
            self._runtime_busy = False
            self._runtime_badge.setText("Runtime unavailable")
            self._show_runtime_panel(
                message=reason or "uv.exe is missing. Please re-extract the full MarkFunnel zip.",
                kind="error",
                show_progress=False,
                show_cancel=False,
                show_retry=False,
                show_dismiss=False,
                show_log=False,
            )
            self._update_controls_state()
            return

        # Automatic repair when runtime/env is broken or the app folder was moved
        self._runtime_ready = False
        self._runtime_log.clear_log()
        self._runtime_log.append_line(reason or "Repairing local environment...", False)
        self._show_runtime_panel(
            message=(reason or "The local runtime needs repair.") + " Starting automatic repair...",
            kind="info",
            show_progress=True,
            show_cancel=True,
            show_retry=False,
            show_dismiss=False,
            show_log=True,
        )
        extras = normalize_extras(self._config.installed_extras or self._config.selected_extras)
        self._last_failed_runtime_op = None
        if not self._runtime_manager.repair_runtime(extras):
            self._update_controls_state()

    def _on_runtime_operation_started(self, op_name: str, description: str) -> None:
        if self._modal_open or op_name == "health_check":
            return
        self._runtime_busy = True
        self._runtime_progress.setValue(0)
        self._runtime_badge.setText(
            "Installing..." if op_name == "install_extras" else "Repairing..."
        )
        self._show_runtime_panel(
            message=description,
            kind="info",
            show_progress=True,
            show_cancel=True,
            show_retry=False,
            show_dismiss=False,
            show_log=True,
        )
        self._update_controls_state()

    def _on_runtime_progress_changed(self, percent: int, status_text: str) -> None:
        if self._modal_open or not self._runtime_busy:
            return
        clamped = max(0, min(100, percent))
        self._runtime_progress.setValue(clamped)
        self._runtime_panel_label.setText(f"{clamped}% — {status_text}")

    def _on_runtime_log_line(self, line: str, is_error: bool) -> None:
        if self._modal_open:
            return
        self._runtime_log.append_line(line, is_error=is_error)

    def _on_runtime_operation_finished(
        self,
        success: bool,
        op_name: str,
        version: str,
        installed_extras: list,
        error_message: str,
    ) -> None:
        if self._modal_open or op_name == "health_check":
            return

        self._runtime_busy = False
        should_convert = self._convert_after_install
        self._convert_after_install = False

        if success:
            self._last_failed_runtime_op = None
            self._runtime_ready = True
            self._runtime_progress.setValue(100)
            self._update_header_badge()
            self._refresh_all_rows()
            ver_suffix = f" (v{version})" if version else ""
            if op_name == "install_extras":
                msg = f"Components installed successfully{ver_suffix}."
            else:
                msg = f"Local runtime repaired successfully{ver_suffix}."
            self._show_runtime_panel(
                message=msg,
                kind="success",
                show_progress=False,
                show_cancel=False,
                show_retry=False,
                show_dismiss=True,
                show_log=True,
            )
            self._update_controls_state()
            if should_convert and self._queue.pending_count() > 0:
                self._start_queue_conversion()
            return

        self._runtime_ready = self._runtime_manager.is_runtime_present() and not (
            self._runtime_manager.was_app_folder_moved()
        )
        retry_extras = normalize_extras(
            self._config.installed_extras or self._config.selected_extras
        )
        if op_name == "install_extras" and self._missing_extras_cache:
            retry_extras = [extra.id for extra in self._missing_extras_cache]
        self._last_failed_runtime_op = (op_name, retry_extras)
        self._update_header_badge()
        self._show_runtime_panel(
            message=error_message or "The runtime operation failed. Check the log below and retry.",
            kind="error",
            show_progress=False,
            show_cancel=False,
            show_retry=True,
            show_dismiss=self._runtime_ready,
            show_log=True,
        )
        self._runtime_log.set_expanded(True)
        self._update_controls_state()

    def _on_cancel_runtime_clicked(self) -> None:
        if self._runtime_busy:
            self._convert_after_install = False
            self._runtime_panel_label.setText("Cancelling...")
            self._runtime_manager.cancel()

    def _on_retry_runtime_clicked(self) -> None:
        if self._runtime_busy or self._last_failed_runtime_op is None:
            return
        op_name, extras = self._last_failed_runtime_op
        if op_name == "install_extras":
            self._runtime_manager.install_extras(extras)
        else:
            self._runtime_manager.repair_runtime(extras)

    def _show_runtime_panel(
        self,
        message: str,
        kind: str,  # "info" | "success" | "warning" | "error"
        show_progress: bool,
        show_cancel: bool,
        show_retry: bool,
        show_dismiss: bool,
        show_log: bool,
    ) -> None:
        p = self._palette
        dpr = max(1.0, float(self.devicePixelRatioF()))

        banner_map = {
            "info": ("infoBanner", "secondaryText", "info", p.info),
            "success": ("successBanner", "statusSuccess", "check", p.success),
            "warning": ("warningBanner", "statusCancelled", "warning", p.warning),
            "error": ("errorBanner", "statusError", "error", p.danger),
        }
        frame_obj, label_obj, icon_name, icon_color = banner_map.get(kind, banner_map["info"])

        self._runtime_panel.setObjectName(frame_obj)
        self._runtime_panel_label.setObjectName(label_obj)
        self._runtime_panel_label.setText(message)
        self._runtime_panel_icon.setPixmap(
            render_svg_pixmap(icon_name, icon_color, size=18, device_pixel_ratio=dpr)
        )
        self._runtime_progress.setVisible(show_progress)
        self._runtime_cancel_btn.setVisible(show_cancel)
        self._runtime_retry_btn.setVisible(show_retry)
        self._runtime_dismiss_btn.setVisible(show_dismiss)
        self._runtime_log.setVisible(show_log)
        self._runtime_panel.setVisible(True)

        _repolish(self._runtime_panel)
        _repolish(self._runtime_panel_label)

    # ------------------------------------------------------------------
    # File selection, drop handling & queue UI
    # ------------------------------------------------------------------

    def _open_file_dialog(self) -> None:
        if self._queue.is_running or self._runtime_busy:
            return
        selected, _ = QFileDialog.getOpenFileNames(
            self,
            f"{APP_NAME} — Select Files to Convert",
            self._last_browse_dir,
            build_file_dialog_filter(),
        )
        if not selected:
            return
        try:
            self._last_browse_dir = str(Path(selected[0]).resolve().parent)
        except OSError:
            pass
        self._add_raw_paths(selected)

    def _add_raw_paths(self, raw_paths: list[str]) -> None:
        if self._queue.is_running or self._runtime_busy:
            return
        collected = collect_input_files(raw_paths)

        notices: list[str] = []
        if collected.directories:
            count = len(collected.directories)
            noun = "folder was" if count == 1 else "folders were"
            notices.append(f"{count} {noun} skipped — please drop individual files.")
        if collected.missing:
            count = len(collected.missing)
            noun = "path does" if count == 1 else "paths do"
            notices.append(f"{count} dropped {noun} not exist or could not be read.")

        if notices:
            self._notice_label.setText(" ".join(notices))
            self._notice_banner.setVisible(True)
        else:
            self._notice_banner.setVisible(False)

        if not collected.files:
            return

        added = self._queue.add_files(collected.files)
        if not added and not notices:
            self._notice_label.setText("Those files are already in the queue.")
            self._notice_banner.setVisible(True)

    def _missing_label_for_item(self, item: ConversionItem) -> str:
        if not item.required_extra:
            return ""
        installed = set(normalize_extras(self._config.installed_extras))
        if item.required_extra in installed:
            return ""
        extra = EXTRA_BY_ID.get(item.required_extra)
        return f"{extra.label} ({extra.id})" if extra is not None else item.required_extra

    def _sync_queue_view(self) -> None:
        items = self._queue.items
        has_items = bool(items)

        self._drop_zone.set_compact(has_items)
        self._queue_container.setVisible(has_items)

        # Synchronize row widgets with queue order
        valid_ids = {item.id for item in items}
        for existing_id in list(self._row_widgets.keys()):
            if existing_id not in valid_ids:
                row = self._row_widgets.pop(existing_id)
                self._rows_layout.removeWidget(row)
                row.deleteLater()

        for index, item in enumerate(items):
            missing_lbl = self._missing_label_for_item(item)
            row = self._row_widgets.get(item.id)
            if row is None:
                row = FileRowWidget(
                    item=item,
                    palette=self._palette,
                    missing_extra_label=missing_lbl,
                    parent=self._rows_host,
                )
                row.remove_requested.connect(self._on_remove_item_requested)
                row.open_output_requested.connect(self._open_output_in_explorer)
                row.show_details_requested.connect(self._show_item_error_details)
                self._row_widgets[item.id] = row
                self._rows_layout.insertWidget(index, row)
            else:
                row.update_from_item(item, missing_extra_label=missing_lbl, palette=self._palette)

        self._update_queue_summary()
        self._update_missing_banner()
        self._update_controls_state()

    def _on_queue_item_updated(self, item_id: str) -> None:
        item = self._queue.get_item(item_id)
        row = self._row_widgets.get(item_id)
        if item is None or row is None:
            return
        row.update_from_item(
            item,
            missing_extra_label=self._missing_label_for_item(item),
            palette=self._palette,
        )
        self._update_queue_summary()

    def _refresh_all_rows(self) -> None:
        for item in self._queue.items:
            row = self._row_widgets.get(item.id)
            if row is not None:
                row.update_from_item(
                    item,
                    missing_extra_label=self._missing_label_for_item(item),
                    palette=self._palette,
                )
        self._update_missing_banner()

    def _update_queue_summary(self) -> None:
        items = self._queue.items
        total = len(items)
        pending = sum(1 for i in items if i.status == ConversionStatus.PENDING)
        succeeded = sum(1 for i in items if i.status == ConversionStatus.SUCCEEDED)
        failed = sum(1 for i in items if i.status == ConversionStatus.FAILED)
        cancelled = sum(1 for i in items if i.status == ConversionStatus.CANCELLED)

        noun = "file" if total == 1 else "files"
        self._queue_count_label.setText(f"{total} {noun}")

        parts: list[str] = []
        if pending:
            parts.append(f"{pending} pending")
        if succeeded:
            parts.append(f"{succeeded} converted")
        if failed:
            parts.append(f"{failed} failed")
        if cancelled:
            parts.append(f"{cancelled} cancelled")
        self._queue_summary_label.setText(" · ".join(parts))

        self._clear_done_btn.setVisible(succeeded > 0 and not self._queue.is_running)
        self._retry_failed_btn.setVisible((failed > 0 or cancelled > 0) and not self._queue.is_running)

    def _update_missing_banner(self) -> None:
        pending_paths = [
            item.input_path
            for item in self._queue.items
            if item.status == ConversionStatus.PENDING
        ]
        missing = get_missing_extras_for_paths(pending_paths, self._config.installed_extras)
        self._missing_extras_cache = missing

        if not missing:
            self._missing_banner.setVisible(False)
            return

        names = ", ".join(f"{extra.label} ({extra.id})" for extra in missing)
        text = f"Missing optional components for queued files: {names}."
        if any(extra.id == "audio-transcription" for extra in missing):
            text += " Note: audio transcription requires internet and may require FFmpeg."
        self._missing_label.setText(text)
        self._missing_banner.setVisible(True)

    def _update_controls_state(self) -> None:
        converting = self._queue.is_running
        runtime_blocked = self._runtime_busy or not self._runtime_ready
        pending_count = self._queue.pending_count()

        self._drop_zone.set_interaction_enabled(not converting and not self._runtime_busy)
        self._settings_btn.setEnabled(not converting)
        self._clear_all_btn.setEnabled(not converting and bool(self._queue.items))
        self._clear_done_btn.setEnabled(not converting)
        self._install_missing_btn.setEnabled(not converting and not self._runtime_busy)
        self._retry_failed_btn.setEnabled(not converting and not runtime_blocked)

        self._cancel_convert_btn.setVisible(converting)
        self._convert_btn.setVisible(not converting)
        self._convert_btn.setEnabled(not converting and not runtime_blocked and pending_count > 0)

    def _on_remove_item_requested(self, item_id: str) -> None:
        self._queue.remove_item(item_id)

    def _on_clear_all_clicked(self) -> None:
        if self._queue.is_running:
            return
        self._queue.clear_all()
        self._conversion_progress.setVisible(False)
        self._conversion_progress.setValue(0)
        self._notice_banner.setVisible(False)

    def _on_install_missing_clicked(self) -> None:
        if self._runtime_busy or self._queue.is_running or not self._missing_extras_cache:
            return
        missing_ids = [extra.id for extra in self._missing_extras_cache]
        self._convert_after_install = False
        self._runtime_log.clear_log()
        self._runtime_manager.install_extras(missing_ids)

    # ------------------------------------------------------------------
    # Conversion execution
    # ------------------------------------------------------------------

    def _on_convert_clicked(self) -> None:
        if self._queue.is_running or self._runtime_busy or not self._runtime_ready:
            return

        pending_paths = [
            item.input_path
            for item in self._queue.items
            if item.status == ConversionStatus.PENDING
        ]
        if not pending_paths:
            return

        missing = get_missing_extras_for_paths(pending_paths, self._config.installed_extras)
        if missing:
            names = "\n".join(f"• {extra.label} ({extra.id})" for extra in missing)
            body = (
                "Some queued files need optional MarkItDown components that are not "
                f"installed yet:\n\n{names}"
            )
            if any(extra.id == "audio-transcription" for extra in missing):
                body += f"\n\n{AUDIO_AND_FFMPEG_NOTICE}"
            body += "\n\nWould you like to install them now before converting?"

            dialog = QMessageBox(self)
            dialog.setIcon(QMessageBox.Icon.Question)
            dialog.setWindowTitle(f"{APP_NAME} — Missing Components")
            dialog.setText(body)
            install_btn = dialog.addButton(
                "Install && Convert", QMessageBox.ButtonRole.AcceptRole
            )
            skip_btn = dialog.addButton(
                "Convert anyway", QMessageBox.ButtonRole.DestructiveRole
            )
            dialog.addButton(QMessageBox.StandardButton.Cancel)
            dialog.setDefaultButton(install_btn)
            dialog.exec()

            clicked = dialog.clickedButton()
            if clicked == install_btn:
                self._convert_after_install = True
                self._runtime_log.clear_log()
                self._runtime_manager.install_extras([extra.id for extra in missing])
                return
            if clicked != skip_btn:
                return

        self._start_queue_conversion()

    def _on_retry_failed_clicked(self) -> None:
        if self._queue.is_running or self._runtime_busy or not self._runtime_ready:
            return
        reset_count = self._queue.reset_failed()
        if reset_count > 0:
            self._on_convert_clicked()

    def _start_queue_conversion(self) -> None:
        self._conversion_progress.setValue(0)
        self._conversion_progress.setVisible(True)
        self._queue.start()

    def _on_conversion_started(self, total: int) -> None:
        self._conversion_progress.setRange(0, max(1, total))
        self._conversion_progress.setValue(0)
        self._conversion_progress.setVisible(True)
        self._conversion_log.append_line(f"--- Starting conversion of {total} file(s) ---", False)
        self._update_controls_state()

    def _on_conversion_progress(self, completed: int, total: int) -> None:
        self._conversion_progress.setRange(0, max(1, total))
        self._conversion_progress.setValue(min(completed, total))

    def _on_conversion_finished(self, succeeded: int, failed: int, cancelled: bool) -> None:
        if cancelled:
            self._conversion_log.append_line(
                f"Conversion stopped ({succeeded} succeeded, {failed} failed).",
                True,
            )
        else:
            self._conversion_log.append_line(
                f"Conversion finished ({succeeded} succeeded, {failed} failed).",
                failed > 0,
            )
        if failed > 0:
            self._conversion_log.set_expanded(True)
        self._update_queue_summary()
        self._update_missing_banner()
        self._update_controls_state()

    def _open_output_in_explorer(self, output_path_str: str) -> None:
        target = Path(output_path_str)
        if sys.platform == "win32" and target.is_file():
            started, _ = QProcess.startDetached("explorer.exe", [f"/select,{target}"])
            if started:
                return
        if target.parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent)))

    def _show_item_error_details(self, item_id: str) -> None:
        item = self._queue.get_item(item_id)
        if item is None:
            return
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Critical)
        dialog.setWindowTitle(f"{APP_NAME} — Error Details")
        dialog.setText(f"{item.input_path.name}\n\n{item.error_message}")
        if item.details:
            dialog.setDetailedText(item.details)
        dialog.exec()

    # ------------------------------------------------------------------
    # Settings & theming
    # ------------------------------------------------------------------

    def _open_settings_dialog(self) -> None:
        if self._queue.is_running:
            return
        self._modal_open = True
        dialog = SettingsDialog(self._config, self._runtime_manager, parent=self)
        dialog.theme_changed.connect(self._apply_theme_preference)
        dialog.runtime_updated.connect(self._on_settings_runtime_updated)
        dialog.exec()
        self._modal_open = False
        self._update_header_badge()
        self._refresh_all_rows()
        self._update_controls_state()

    def _on_settings_runtime_updated(self) -> None:
        self._runtime_ready = self._runtime_manager.is_runtime_present() and not (
            self._runtime_manager.was_app_folder_moved()
        )
        self._update_header_badge()
        self._refresh_all_rows()
        self._update_controls_state()
        if self._runtime_ready and self._runtime_panel.isVisible():
            if self._runtime_panel.objectName() == "errorBanner":
                self._runtime_panel.setVisible(False)

    def _update_header_badge(self) -> None:
        version = self._config.markitdown_version.strip()
        if self._runtime_busy:
            return
        if self._runtime_ready:
            self._runtime_badge.setText(f"MarkItDown v{version}" if version else "MarkItDown ready")
        elif not self._runtime_manager.has_uv():
            self._runtime_badge.setText("uv.exe missing")
        elif not self._config.setup_completed:
            self._runtime_badge.setText("Setup required")
        else:
            self._runtime_badge.setText("Repair needed")

    def _apply_theme_preference(self, theme_pref: str) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            palette = apply_theme(app, theme_pref)
        else:
            palette = get_palette(theme_pref)
        self.apply_palette(palette)

    def handle_system_color_scheme_changed(self) -> None:
        """Re-apply theme automatically when Windows switches Light/Dark in System mode."""
        if self._config.theme == "system":
            self._apply_theme_preference("system")

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        dpr = max(1.0, float(self.devicePixelRatioF()))

        app_icon = self.windowIcon()
        if not app_icon.isNull():
            self._brand_icon.setPixmap(app_icon.pixmap(QSize(26, 26)))
        else:
            self._brand_icon.setPixmap(
                render_svg_pixmap("file_md", palette.accent, size=24, device_pixel_ratio=dpr)
            )

        self._settings_btn.setIcon(
            get_icon("settings", palette.text_secondary, size=17, device_pixel_ratio=dpr)
        )
        self._clear_all_btn.setIcon(
            get_icon("trash", palette.text_secondary, size=14, device_pixel_ratio=dpr)
        )
        self._retry_failed_btn.setIcon(
            get_icon("refresh", palette.text, size=15, device_pixel_ratio=dpr)
        )
        self._cancel_convert_btn.setIcon(
            get_icon("stop", palette.text, size=13, device_pixel_ratio=dpr)
        )
        self._convert_btn.setIcon(
            get_icon("play", palette.accent_text, size=14, device_pixel_ratio=dpr)
        )
        self._install_missing_btn.setIcon(
            get_icon("download", palette.text, size=14, device_pixel_ratio=dpr)
        )
        self._runtime_retry_btn.setIcon(
            get_icon("refresh", palette.text, size=14, device_pixel_ratio=dpr)
        )
        self._runtime_dismiss_btn.setIcon(
            get_icon("close", palette.text_muted, size=12, device_pixel_ratio=dpr)
        )
        self._notice_icon.setPixmap(
            render_svg_pixmap("warning", palette.warning, size=16, device_pixel_ratio=dpr)
        )
        self._notice_dismiss_btn.setIcon(
            get_icon("close", palette.text_muted, size=12, device_pixel_ratio=dpr)
        )
        self._missing_icon.setPixmap(
            render_svg_pixmap("warning", palette.warning, size=18, device_pixel_ratio=dpr)
        )

        if self._runtime_panel.isVisible():
            obj_name = self._runtime_panel.objectName()
            icon_lookup = {
                "infoBanner": ("info", palette.info),
                "successBanner": ("check", palette.success),
                "warningBanner": ("warning", palette.warning),
                "errorBanner": ("error", palette.danger),
            }
            icon_name, icon_color = icon_lookup.get(obj_name, ("info", palette.info))
            self._runtime_panel_icon.setPixmap(
                render_svg_pixmap(icon_name, icon_color, size=18, device_pixel_ratio=dpr)
            )

        self._drop_zone.apply_palette(palette)
        self._runtime_log.apply_palette(palette)
        self._conversion_log.apply_palette(palette)
        for row in self._row_widgets.values():
            row.apply_palette(palette)
        self.update()

    # ------------------------------------------------------------------
    # Window lifecycle
    # ------------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_ambient_backdrop(painter, self.rect(), self._palette)
        painter.end()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._queue.is_running:
            reply = QMessageBox.question(
                self,
                f"{APP_NAME} — Conversion in Progress",
                "A file conversion is still running. Stop it and exit MarkFunnel?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        if self._runtime_busy:
            reply = QMessageBox.question(
                self,
                f"{APP_NAME} — Runtime Operation in Progress",
                "A runtime setup or repair operation is still running. Cancel it and exit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self._queue.shutdown()
        self._runtime_manager.shutdown()
        super().closeEvent(event)