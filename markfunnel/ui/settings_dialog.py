"""Settings dialog covering Theme, MarkItDown updates, extras, repair, and About."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from markfunnel import (
    APP_LICENSE,
    APP_NAME,
    APP_VERSION,
    INDEPENDENCE_NOTICE,
    MARKITDOWN_REPO_URL,
    UV_REPO_URL,
)
from markfunnel.config import AppConfig, save_config
from markfunnel.formats import (
    AUDIO_AND_FFMPEG_NOTICE,
    EXTRA_OPTIONS,
    get_builtin_labels_summary,
    normalize_extras,
)
from markfunnel.paths import get_app_dir, get_licenses_dir, get_runtime_dir
from markfunnel.runtime_manager import RuntimeManager
from markfunnel.theme import ThemePalette, get_palette
from markfunnel.ui.icons import get_icon, render_svg_pixmap
from markfunnel.ui.widgets import ExpandableLogWidget
from PySide6.QtGui import QCloseEvent, QDesktopServices, QPainter, QPaintEvent
from markfunnel.theme import ThemePalette, apply_theme, get_palette, paint_ambient_backdrop


def _format_last_updated(iso_text: str) -> str:
    if not iso_text:
        return "Not recorded yet"
    try:
        dt = datetime.fromisoformat(iso_text)
        local_dt = dt.astimezone()
        return local_dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_text


class SettingsDialog(QDialog):
    """Application settings with live theme switching and runtime maintenance tools."""

    theme_changed = Signal(str)  # "system" | "light" | "dark"
    runtime_updated = Signal()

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
        self._installed_badges: dict[str, QLabel] = {}
        self._signals_connected = False
        self._busy = False
        self._last_failed_action: tuple[str, list[str]] | None = None

        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setModal(True)
        self.resize(660, 690)
        self.setMinimumSize(560, 540)

        self._build_ui()
        self._connect_runtime_signals()
        self._refresh_runtime_labels()
        self._sync_component_checkboxes()
        self.apply_palette(self._palette)

        if self._runtime_manager.is_busy():
            self._set_busy_state(True, "A runtime operation is currently running...")

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        self._tabs = QTabWidget(self)
        self._tabs.addTab(self._build_general_tab(), "General")
        self._tabs.addTab(self._build_components_tab(), "Components")
        self._tabs.addTab(self._build_about_tab(), "About")
        root.addWidget(self._tabs, 1)

        # Shared runtime status panel (shown during or after maintenance operations)
        self._activity_card = QFrame(self)
        self._activity_card.setObjectName("card")
        act_layout = QVBoxLayout(self._activity_card)
        act_layout.setContentsMargins(14, 12, 14, 12)
        act_layout.setSpacing(8)

        self._status_label = QLabel("", self._activity_card)
        self._status_label.setObjectName("secondaryText")
        self._status_label.setWordWrap(True)
        act_layout.addWidget(self._status_label)

        self._progress_bar = QProgressBar(self._activity_card)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        act_layout.addWidget(self._progress_bar)

        self._feedback_banner = QFrame(self._activity_card)
        self._feedback_banner.setObjectName("successBanner")
        fb_layout = QHBoxLayout(self._feedback_banner)
        fb_layout.setContentsMargins(10, 8, 10, 8)
        fb_layout.setSpacing(8)

        self._feedback_icon = QLabel(self._feedback_banner)
        self._feedback_icon.setFixedSize(16, 16)
        fb_layout.addWidget(self._feedback_icon, 0, Qt.AlignmentFlag.AlignTop)

        self._feedback_label = QLabel("", self._feedback_banner)
        self._feedback_label.setWordWrap(True)
        self._feedback_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        fb_layout.addWidget(self._feedback_label, 1)

        self._feedback_banner.setVisible(False)
        act_layout.addWidget(self._feedback_banner)

        self._log_widget = ExpandableLogWidget(self._palette, parent=self._activity_card)
        act_layout.addWidget(self._log_widget)

        self._activity_card.setVisible(False)
        root.addWidget(self._activity_card)

        # Footer buttons
        footer = QHBoxLayout()
        footer.setSpacing(10)

        self._cancel_op_btn = QPushButton("Cancel operation", self)
        self._cancel_op_btn.setVisible(False)
        self._cancel_op_btn.clicked.connect(self._on_cancel_operation)
        footer.addWidget(self._cancel_op_btn)

        self._retry_btn = QPushButton("Retry", self)
        self._retry_btn.setIconSize(QSize(15, 15))
        self._retry_btn.setVisible(False)
        self._retry_btn.clicked.connect(self._on_retry_clicked)
        footer.addWidget(self._retry_btn)

        footer.addStretch(1)

        self._close_btn = QPushButton("Close", self)
        self._close_btn.setDefault(True)
        self._close_btn.clicked.connect(self.close)
        footer.addWidget(self._close_btn)

        root.addLayout(footer)

    def _build_general_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        # Appearance card
        theme_card = QFrame(page)
        theme_card.setObjectName("card")
        theme_layout = QHBoxLayout(theme_card)
        theme_layout.setContentsMargins(16, 14, 16, 14)
        theme_layout.setSpacing(12)

        theme_text = QVBoxLayout()
        theme_text.setSpacing(2)
        theme_title = QLabel("Theme", theme_card)
        theme_title.setObjectName("sectionTitle")
        theme_text.addWidget(theme_title)
        theme_desc = QLabel(
            "Match Windows appearance or choose Light / Dark manually.",
            theme_card,
        )
        theme_desc.setObjectName("mutedText")
        theme_desc.setWordWrap(True)
        theme_text.addWidget(theme_desc)
        theme_layout.addLayout(theme_text, 1)

        self._theme_combo = QComboBox(theme_card)
        self._theme_combo.addItem("System", "system")
        self._theme_combo.addItem("Light", "light")
        self._theme_combo.addItem("Dark", "dark")
        current_idx = self._theme_combo.findData(self._config.theme)
        self._theme_combo.setCurrentIndex(current_idx if current_idx >= 0 else 0)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_selected)
        theme_layout.addWidget(self._theme_combo)

        layout.addWidget(theme_card)

        # Runtime card
        runtime_card = QFrame(page)
        runtime_card.setObjectName("card")
        rt_layout = QVBoxLayout(runtime_card)
        rt_layout.setContentsMargins(16, 14, 16, 14)
        rt_layout.setSpacing(12)

        rt_header = QHBoxLayout()
        rt_title = QLabel("MarkItDown Runtime", runtime_card)
        rt_title.setObjectName("sectionTitle")
        rt_header.addWidget(rt_title)
        rt_header.addStretch(1)

        self._version_badge = QLabel("", runtime_card)
        self._version_badge.setObjectName("versionBadge")
        rt_header.addWidget(self._version_badge)
        rt_layout.addLayout(rt_header)

        self._updated_label = QLabel("", runtime_card)
        self._updated_label.setObjectName("secondaryText")
        rt_layout.addWidget(self._updated_label)

        runtime_path_label = QLabel(f"Location: {get_runtime_dir()}", runtime_card)
        runtime_path_label.setObjectName("mutedText")
        runtime_path_label.setWordWrap(True)
        runtime_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rt_layout.addWidget(runtime_path_label)

        divider = QFrame(runtime_card)
        divider.setObjectName("divider")
        rt_layout.addWidget(divider)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self._update_btn = QPushButton("Update MarkItDown", runtime_card)
        self._update_btn.setObjectName("primaryButton")
        self._update_btn.setIconSize(QSize(15, 15))
        self._update_btn.clicked.connect(self._on_update_clicked)
        btn_row.addWidget(self._update_btn)

        self._repair_btn = QPushButton("Repair installation", runtime_card)
        self._repair_btn.setIconSize(QSize(15, 15))
        self._repair_btn.clicked.connect(self._on_repair_clicked)
        btn_row.addWidget(self._repair_btn)

        btn_row.addStretch(1)

        self._open_app_btn = QPushButton("Open app folder", runtime_card)
        self._open_app_btn.setObjectName("ghostButton")
        self._open_app_btn.setIconSize(QSize(15, 15))
        self._open_app_btn.clicked.connect(lambda: self._open_local_folder(get_app_dir()))
        btn_row.addWidget(self._open_app_btn)

        rt_layout.addLayout(btn_row)

        repair_hint = QLabel(
            "Updates download the latest release from PyPI. Repair rebuilds runtime\\env "
            "cleanly (for example after moving the MarkFunnel folder), reusing cached files when available.",
            runtime_card,
        )
        repair_hint.setObjectName("mutedText")
        repair_hint.setWordWrap(True)
        rt_layout.addWidget(repair_hint)

        layout.addWidget(runtime_card)
        layout.addStretch(1)
        return page

    def _build_components_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        builtin_note = QLabel(
            f"Built-in formats require no extra component: {get_builtin_labels_summary()}. "
            "Removing an installed component recreates runtime\\env cleanly.",
            page,
        )
        builtin_note.setObjectName("secondaryText")
        builtin_note.setWordWrap(True)
        layout.addWidget(builtin_note)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget(scroll)
        content.setObjectName("scrollContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 4, 0)
        content_layout.setSpacing(10)

        card = QFrame(content)
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Optional Components", card)
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)

        self._select_all_cb = QCheckBox("Select all", card)
        self._select_all_cb.setTristate(True)
        self._select_all_cb.clicked.connect(self._on_select_all_clicked)
        header.addWidget(self._select_all_cb)
        card_layout.addLayout(header)

        divider = QFrame(card)
        divider.setObjectName("divider")
        card_layout.addWidget(divider)

        for extra in EXTRA_OPTIONS:
            block = QVBoxLayout()
            block.setContentsMargins(0, 2, 0, 2)
            block.setSpacing(2)

            line = QHBoxLayout()
            cb = QCheckBox(f"{extra.label} ({extra.id})", card)
            cb.stateChanged.connect(self._on_component_selection_changed)
            self._checkboxes[extra.id] = cb
            line.addWidget(cb)

            badge = QLabel("Installed", card)
            badge.setObjectName("statusSuccess")
            badge.setVisible(False)
            self._installed_badges[extra.id] = badge
            line.addWidget(badge)
            line.addStretch(1)

            block.addLayout(line)

            meta_parts = [extra.description]
            if extra.requires_internet:
                meta_parts.append("Requires internet")
            if extra.may_require_ffmpeg:
                meta_parts.append("May require FFmpeg")
            meta_lbl = QLabel(" · ".join(meta_parts), card)
            meta_lbl.setObjectName("mutedText")
            meta_lbl.setWordWrap(True)
            meta_lbl.setContentsMargins(26, 0, 0, 0)
            block.addWidget(meta_lbl)

            card_layout.addLayout(block)

        content_layout.addWidget(card)

        # Audio / FFmpeg note
        warn_banner = QFrame(content)
        warn_banner.setObjectName("warningBanner")
        warn_layout = QHBoxLayout(warn_banner)
        warn_layout.setContentsMargins(12, 9, 12, 9)
        warn_layout.setSpacing(8)

        self._comp_warn_icon = QLabel(warn_banner)
        self._comp_warn_icon.setFixedSize(16, 16)
        warn_layout.addWidget(self._comp_warn_icon, 0, Qt.AlignmentFlag.AlignTop)

        warn_lbl = QLabel(AUDIO_AND_FFMPEG_NOTICE, warn_banner)
        warn_lbl.setObjectName("secondaryText")
        warn_lbl.setWordWrap(True)
        warn_layout.addWidget(warn_lbl, 1)
        content_layout.addWidget(warn_banner)

        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        self._changes_label = QLabel("No pending changes.", page)
        self._changes_label.setObjectName("mutedText")
        self._changes_label.setWordWrap(True)
        action_row.addWidget(self._changes_label, 1)

        self._apply_components_btn = QPushButton("Apply changes", page)
        self._apply_components_btn.setObjectName("primaryButton")
        self._apply_components_btn.setEnabled(False)
        self._apply_components_btn.clicked.connect(self._on_apply_components_clicked)
        action_row.addWidget(self._apply_components_btn)

        layout.addLayout(action_row)
        return page

    def _build_about_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        top_card = QFrame(page)
        top_card.setObjectName("card")
        top_layout = QHBoxLayout(top_card)
        top_layout.setContentsMargins(16, 14, 16, 14)
        top_layout.setSpacing(14)

        self._about_icon = QLabel(top_card)
        self._about_icon.setFixedSize(44, 44)
        self._about_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_layout.addWidget(self._about_icon)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(3)
        name_lbl = QLabel(f"{APP_NAME} v{APP_VERSION}", top_card)
        name_lbl.setObjectName("appTitle")
        meta_col.addWidget(name_lbl)

        sub_lbl = QLabel(
            f"Desktop GUI wrapper for MarkItDown · Licensed under {APP_LICENSE}",
            top_card,
        )
        sub_lbl.setObjectName("secondaryText")
        sub_lbl.setWordWrap(True)
        meta_col.addWidget(sub_lbl)
        top_layout.addLayout(meta_col, 1)

        layout.addWidget(top_card)

        # Independence notice banner
        ind_banner = QFrame(page)
        ind_banner.setObjectName("infoBanner")
        ind_layout = QHBoxLayout(ind_banner)
        ind_layout.setContentsMargins(14, 12, 14, 12)
        ind_layout.setSpacing(10)

        self._shield_icon = QLabel(ind_banner)
        self._shield_icon.setFixedSize(18, 18)
        ind_layout.addWidget(self._shield_icon, 0, Qt.AlignmentFlag.AlignTop)

        ind_text = QLabel(INDEPENDENCE_NOTICE, ind_banner)
        ind_text.setObjectName("secondaryText")
        ind_text.setWordWrap(True)
        ind_layout.addWidget(ind_text, 1)

        layout.addWidget(ind_banner)

        # Third-party & links card
        links_card = QFrame(page)
        links_card.setObjectName("card")
        links_layout = QVBoxLayout(links_card)
        links_layout.setContentsMargins(16, 14, 16, 14)
        links_layout.setSpacing(8)

        links_title = QLabel("Third-Party Components & Licenses", links_card)
        links_title.setObjectName("sectionTitle")
        links_layout.addWidget(links_title)

        third_party_desc = QLabel(
            "MarkFunnel uses PySide6 / Qt for Python (LGPLv3, dynamically linked in _internal\\) "
            "and bundles uv (Apache-2.0 / MIT). MarkItDown (MIT) is downloaded into runtime\\env\\ "
            "and executed strictly as a separate process.",
            links_card,
        )
        third_party_desc.setObjectName("mutedText")
        third_party_desc.setWordWrap(True)
        links_layout.addWidget(third_party_desc)

        md_link = QPushButton(f"MarkItDown repository: {MARKITDOWN_REPO_URL}", links_card)
        md_link.setObjectName("linkButton")
        md_link.setCursor(Qt.CursorShape.PointingHandCursor)
        md_link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(MARKITDOWN_REPO_URL)))
        links_layout.addWidget(md_link)

        uv_link = QPushButton(f"uv repository: {UV_REPO_URL}", links_card)
        uv_link.setObjectName("linkButton")
        uv_link.setCursor(Qt.CursorShape.PointingHandCursor)
        uv_link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(UV_REPO_URL)))
        links_layout.addWidget(uv_link)

        lic_btn_row = QHBoxLayout()
        self._open_licenses_btn = QPushButton("Open licenses folder", links_card)
        self._open_licenses_btn.setIconSize(QSize(15, 15))
        self._open_licenses_btn.clicked.connect(self._on_open_licenses_clicked)
        lic_btn_row.addWidget(self._open_licenses_btn)
        lic_btn_row.addStretch(1)
        links_layout.addLayout(lic_btn_row)

        layout.addWidget(links_card)
        layout.addStretch(1)
        return page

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

    def _refresh_runtime_labels(self) -> None:
        version = self._config.markitdown_version.strip()
        if version:
            self._version_badge.setText(f"Installed: v{version}")
        else:
            self._version_badge.setText("Version: unknown")
        self._updated_label.setText(
            f"Last updated: {_format_last_updated(self._config.last_updated_utc)}"
        )

    def _sync_component_checkboxes(self) -> None:
        installed = set(normalize_extras(self._config.installed_extras))
        for extra_id, cb in self._checkboxes.items():
            cb.blockSignals(True)
            cb.setChecked(extra_id in installed)
            cb.blockSignals(False)
            self._installed_badges[extra_id].setVisible(extra_id in installed)
        self._on_component_selection_changed()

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
        self._on_component_selection_changed()

    def _on_component_selection_changed(self) -> None:
        self._sync_select_all()
        installed = set(normalize_extras(self._config.installed_extras))
        selected = set(self._selected_extras())

        to_add = [extra.id for extra in EXTRA_OPTIONS if extra.id in (selected - installed)]
        to_remove = [extra.id for extra in EXTRA_OPTIONS if extra.id in (installed - selected)]

        parts: list[str] = []
        if to_add:
            parts.append(f"Add: {', '.join(to_add)}")
        if to_remove:
            parts.append(f"Remove (recreates env): {', '.join(to_remove)}")

        if parts:
            self._changes_label.setText(" · ".join(parts))
            self._apply_components_btn.setEnabled(not self._busy)
        else:
            self._changes_label.setText("No pending changes.")
            self._apply_components_btn.setEnabled(False)

    def _on_theme_selected(self) -> None:
        selected_theme = str(self._theme_combo.currentData() or "system")
        if selected_theme == self._config.theme:
            return
        self._config.theme = selected_theme
        try:
            save_config(self._config)
        except OSError as exc:
            QMessageBox.warning(
                self,
                f"{APP_NAME} — Settings",
                f"Could not save theme preference to config.json:\n\n{exc}",
            )
        self.theme_changed.emit(selected_theme)
        self.apply_palette(get_palette(selected_theme))

    def _on_update_clicked(self) -> None:
        if self._busy:
            return
        extras = normalize_extras(self._config.installed_extras or self._config.selected_extras)
        self._last_failed_action = None
        self._clear_feedback()
        if not self._runtime_manager.update_markitdown(extras):
            self._show_feedback("Another runtime operation is currently running.", is_error=True)

    def _on_repair_clicked(self) -> None:
        if self._busy:
            return
        reply = QMessageBox.question(
            self,
            f"{APP_NAME} — Repair Installation",
            (
                "Repair will recreate runtime\\env cleanly and reinstall MarkItDown "
                "with your selected components (reusing cached files in runtime\\ whenever available).\n\n"
                "Continue?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        extras = normalize_extras(self._config.installed_extras or self._config.selected_extras)
        self._last_failed_action = None
        self._clear_feedback()
        if not self._runtime_manager.repair_runtime(extras):
            self._show_feedback("Another runtime operation is currently running.", is_error=True)

    def _on_apply_components_clicked(self) -> None:
        if self._busy:
            return
        selected = self._selected_extras()
        installed = set(normalize_extras(self._config.installed_extras))
        removed = [extra_id for extra_id in installed if extra_id not in set(selected)]
        if removed:
            reply = QMessageBox.question(
                self,
                f"{APP_NAME} — Recreate Environment?",
                (
                    f"Removing components ({', '.join(removed)}) requires recreating "
                    "runtime\\env cleanly and reinstalling the remaining components.\n\n"
                    "Continue?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._last_failed_action = None
        self._clear_feedback()
        if not self._runtime_manager.apply_extras(selected):
            self._show_feedback("Another runtime operation is currently running.", is_error=True)

    def _on_retry_clicked(self) -> None:
        if self._busy or self._last_failed_action is None:
            return
        op_name, extras = self._last_failed_action
        self._clear_feedback()
        if op_name == "update":
            self._runtime_manager.update_markitdown(extras)
        elif op_name == "repair":
            self._runtime_manager.repair_runtime(extras)
        else:
            self._runtime_manager.apply_extras(extras)

    def _on_cancel_operation(self) -> None:
        if self._busy:
            self._status_label.setText("Cancelling...")
            self._runtime_manager.cancel()

    def _set_busy_state(self, busy: bool, status_text: str = "") -> None:
        self._busy = busy
        self._update_btn.setEnabled(not busy)
        self._repair_btn.setEnabled(not busy)
        self._select_all_cb.setEnabled(not busy)
        for cb in self._checkboxes.values():
            cb.setEnabled(not busy)
        self._cancel_op_btn.setVisible(busy)
        if busy:
            self._retry_btn.setVisible(False)
            self._apply_components_btn.setEnabled(False)
            self._activity_card.setVisible(True)
            if status_text:
                self._status_label.setText(status_text)
        else:
            self._on_component_selection_changed()

    def _clear_feedback(self) -> None:
        self._feedback_banner.setVisible(False)
        self._feedback_label.setText("")

    def _show_feedback(self, message: str, is_error: bool) -> None:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        self._feedback_banner.setObjectName("errorBanner" if is_error else "successBanner")
        self._feedback_label.setObjectName("statusError" if is_error else "statusSuccess")
        icon_name = "error" if is_error else "check"
        icon_color = self._palette.danger if is_error else self._palette.success
        self._feedback_icon.setPixmap(
            render_svg_pixmap(icon_name, icon_color, size=16, device_pixel_ratio=dpr)
        )
        self._feedback_label.setText(message)
        self._feedback_banner.setVisible(True)
        for w in (self._feedback_banner, self._feedback_label):
            w.style().unpolish(w)
            w.style().polish(w)
            w.update()

    def _on_operation_started(self, op_name: str, description: str) -> None:
        if op_name == "health_check":
            return
        self._progress_bar.setValue(0)
        self._clear_feedback()
        self._set_busy_state(True, description)

    def _on_progress_changed(self, percent: int, status_text: str) -> None:
        if not self._busy:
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
        if op_name == "health_check":
            return
        self._set_busy_state(False)
        self._refresh_runtime_labels()
        self._sync_component_checkboxes()

        if success:
            self._last_failed_action = None
            self._retry_btn.setVisible(False)
            self._progress_bar.setValue(100)
            self._status_label.setText("Completed.")
            ver_suffix = f" (v{version})" if version else ""
            if op_name == "update":
                self._show_feedback(f"MarkItDown updated successfully{ver_suffix}.", is_error=False)
            elif op_name == "repair":
                self._show_feedback(f"Installation repaired successfully{ver_suffix}.", is_error=False)
            else:
                self._show_feedback(f"Components updated successfully{ver_suffix}.", is_error=False)
            self.runtime_updated.emit()
            return

        retry_extras = (
            self._selected_extras()
            if op_name == "apply_extras"
            else normalize_extras(self._config.installed_extras or self._config.selected_extras)
        )
        self._last_failed_action = (op_name, retry_extras)
        self._status_label.setText("Operation failed.")
        self._show_feedback(error_message or "The operation failed. Check the log details.", is_error=True)
        self._retry_btn.setVisible(True)
        self._log_widget.set_expanded(True)

    def _open_local_folder(self, path) -> None:
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(
                self,
                f"{APP_NAME} — Folder Not Found",
                f"The folder does not exist yet:\n\n{path}",
            )

    def _on_open_licenses_clicked(self) -> None:
        licenses_dir = get_licenses_dir()
        if licenses_dir.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(licenses_dir)))
            return
        QMessageBox.information(
            self,
            f"{APP_NAME} — Licenses",
            (
                "The licenses folder is populated by scripts/build.py when creating "
                "the Windows release package.\n\n"
                "In the source repository, see LICENSE and THIRD_PARTY_NOTICES.md."
            ),
        )

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        dpr = max(1.0, float(self.devicePixelRatioF()))

        app_icon = self.windowIcon()
        if not app_icon.isNull():
            self._about_icon.setPixmap(app_icon.pixmap(QSize(40, 40)))
        else:
            self._about_icon.setPixmap(
                render_svg_pixmap("shield", palette.accent, size=34, device_pixel_ratio=dpr)
            )

        self._update_btn.setIcon(
            get_icon("download", palette.accent_text, size=15, device_pixel_ratio=dpr)
        )
        self._repair_btn.setIcon(
            get_icon("wrench", palette.text, size=15, device_pixel_ratio=dpr)
        )
        self._open_app_btn.setIcon(
            get_icon("folder", palette.text_secondary, size=15, device_pixel_ratio=dpr)
        )
        self._open_licenses_btn.setIcon(
            get_icon("folder", palette.text, size=15, device_pixel_ratio=dpr)
        )
        self._retry_btn.setIcon(
            get_icon("refresh", palette.text, size=15, device_pixel_ratio=dpr)
        )
        self._comp_warn_icon.setPixmap(
            render_svg_pixmap("warning", palette.warning, size=16, device_pixel_ratio=dpr)
        )
        self._shield_icon.setPixmap(
            render_svg_pixmap("info", palette.info, size=18, device_pixel_ratio=dpr)
        )
        self._log_widget.apply_palette(palette)

        if self._feedback_banner.isVisible():
            is_err = self._feedback_banner.objectName() == "errorBanner"
            self._feedback_icon.setPixmap(
                render_svg_pixmap(
                    "error" if is_err else "check",
                    palette.danger if is_err else palette.success,
                    size=16,
                    device_pixel_ratio=dpr,
                )
            )
        self.update()

    def done(self, result: int) -> None:
        self._disconnect_runtime_signals()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._busy:
            reply = QMessageBox.question(
                self,
                f"{APP_NAME} — Operation in Progress",
                "A runtime operation is still running. Cancel it and close Settings?",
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