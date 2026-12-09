"""PySide6 desktop UI for Dotnet Scanner."""

from __future__ import annotations

import os
import sys
import threading
import traceback
from datetime import datetime, timezone

from PySide6.QtCore import QDir, QObject, QThread, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFileSystemModel,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # pragma: no cover
    QSvgRenderer = None

from .analysis import UsageInfo, analyse, apps_targeting_band
from .config import (
    DEFAULT_STAGING_DIR,
    config_dir,
    default_config_path,
    get_staging_dir,
    load_config,
    set_staging_dir,
    update_config,
)
from .deletion import (
    MANIFEST_NAME,
    delete_version,
    folder_size,
    load_manifest,
    move_version,
    restore_moved_entry,
)
from .exporter import write_csv_report, write_json_report
from .history import (
    add_history_entry,
    default_history_path,
    load_history,
    new_entry,
    update_history_entry,
)
from .ignored import add_ignored, default_ignored_path, ignored_app_folders, load_ignored, remove_ignored
from .installed import enumerate_installed
from .models import AppRequirement, DotNetApp, IgnoredItem
from .results import default_results_path, load_results, save_results
from .scanner import (
    ScanOptions,
    count_folders,
    enumerate_fixed_drives,
    scan_paths,
    system_temp_folders,
)
from .versions import runtime_key
from .ui import theme as ui_theme
from .ui.dialogs.item_detail import ItemDetailDialog
from .ui.pages import (
    AboutPage,
    AppsPage,
    HistoryPage,
    InstalledPage,
    OverviewPage,
    SettingsPage,
)
from .ui.shell import AppShell

USER_ROLE = Qt.ItemDataRole.UserRole


def status_colour(key):
    """A themed QColor for table foregrounds (refreshed on theme change)."""
    return QColor(ui_theme.c(key))


def format_bytes(num) -> str:
    value = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return "{:.1f} {}".format(value, unit)
        value /= 1024.0
    return str(num)


def _asset_path(name) -> str:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(os.path.join(meipass, "assets", name))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "..", "assets", name))
    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    candidates.append(os.path.join(exe_dir, "assets", name))
    for candidate in candidates:
        if os.path.exists(candidate):
            return os.path.normpath(candidate)
    return candidates[0] if candidates else name


def load_logo_pixmap(size=256) -> QPixmap:
    svg_path = _asset_path("dotnet-scanner.svg")
    if QSvgRenderer is not None and os.path.exists(svg_path):
        renderer = QSvgRenderer(svg_path)
        if renderer.isValid():
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            return pixmap
    png_path = _asset_path("logo.png")
    if os.path.exists(png_path):
        return QPixmap(png_path)
    return QPixmap()


class ScanWorker(QObject):
    progress = Signal(str, int)
    counting = Signal(int)
    counted = Signal(int)
    finished = Signal(list, bool)
    failed = Signal(str)

    def __init__(self, roots, options, expected_total=0):
        super().__init__()
        self.roots = roots
        self.options = options
        self.expected_total = int(expected_total or 0)
        self.cancel_event = threading.Event()

    def stop(self):
        self.cancel_event.set()

    @Slot()
    def run(self):
        try:
            total = self.expected_total
            if total <= 0:
                total = count_folders(
                    self.roots,
                    self.options,
                    progress=lambda count: self.counting.emit(count),
                    cancel=self.cancel_event,
                )
                if self.cancel_event.is_set():
                    self.finished.emit([], True)
                    return
            self.counted.emit(total)
            apps = scan_paths(
                self.roots,
                self.options,
                progress=lambda message, folders: self.progress.emit(message, folders),
                cancel=self.cancel_event,
            )
            self.finished.emit(apps, self.cancel_event.is_set())
        except Exception:
            self.failed.emit(traceback.format_exc())


class DeletePreviewDialog(QDialog):
    """Confirm a permanent delete with just a count and total size."""

    def __init__(self, parent, title, items, warning_text, action="Delete"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(520, 250)
        self.count = len(items)
        total = 0
        for _label, path in items:
            total += folder_size(path) if path and os.path.isdir(path) else 0
        layout = QVBoxLayout(self)
        warning = QLabel(warning_text)
        warning.setWordWrap(True)
        layout.addWidget(warning)
        summary = QLabel(
            "<b>{} item(s)</b> will be permanently deleted.<br>Total size: <b>{}</b>".format(
                self.count, format_bytes(total)
            )
        )
        summary.setWordWrap(True)
        summary.setStyleSheet("font-size: 14px; padding: 8px 0;")
        layout.addWidget(summary)
        self.confirm_check = QCheckBox(
            "I understand these version folders will be permanently deleted."
        )
        layout.addWidget(self.confirm_check)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_button.setText("{} {} item(s)".format(action, self.count))
        ok_button.setEnabled(False)
        self.confirm_check.toggled.connect(lambda checked: ok_button.setEnabled(checked))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)


class SafeDeleteDialog(QDialog):
    """Confirm moving folders to staging with just a count and total size."""

    def __init__(self, parent, items, warning_text, default_dir):
        super().__init__(parent)
        self.setWindowTitle("Safe delete - move to staging folder")
        self.setModal(True)
        self.resize(580, 330)
        self.count = len(items)
        total = 0
        for _label, path in items:
            total += folder_size(path) if path and os.path.isdir(path) else 0
        layout = QVBoxLayout(self)
        warning = QLabel(warning_text)
        warning.setWordWrap(True)
        layout.addWidget(warning)
        summary = QLabel(
            "<b>{} item(s)</b> will be moved to the staging folder.<br>Total size: <b>{}</b>".format(
                self.count, format_bytes(total)
            )
        )
        summary.setWordWrap(True)
        summary.setStyleSheet("font-size: 14px; padding: 8px 0;")
        layout.addWidget(summary)
        picker_row = QHBoxLayout()
        picker_row.addWidget(QLabel("Move to staging folder:"))
        self.path_edit = QLineEdit(default_dir)
        picker_row.addWidget(self.path_edit, 1)
        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self._browse)
        picker_row.addWidget(browse_button)
        layout.addLayout(picker_row)
        note = QLabel(
            "Nothing is deleted. Each folder is moved into the staging folder and recorded "
            "in the Deleted items tab and dotnet-scanner-manifest.json, so you can restore "
            "or delete it later."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.confirm_check = QCheckBox(
            "I understand these version folders will be moved out of the dotnet install folder."
        )
        layout.addWidget(self.confirm_check)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.move_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.move_button.setText("Move {} item(s)".format(self.count))
        self.move_button.setEnabled(False)
        self.confirm_check.toggled.connect(lambda checked: self.move_button.setEnabled(checked))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _browse(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select staging folder", self.path_edit.text())
        if chosen:
            self.path_edit.setText(chosen)

    def staging_path(self) -> str:
        return self.path_edit.text().strip()


class FolderPickerDialog(QDialog):
    """Pick one or more folders to skip during future scans."""

    def __init__(self, parent, start_dir=""):
        super().__init__(parent)
        self.setWindowTitle("Add folders to ignore")
        self.setModal(True)
        self.resize(660, 500)
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Choose one or more folders. They are skipped during future scans, so apps "
            "inside them are not reported. Hold Ctrl or Shift to select several folders."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        # Root at "" so every drive (C:, D:, ...) is shown, not just the current folder.
        self.model.setRootPath("")
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setRootIndex(self.model.index(""))
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setUniformRowHeights(True)
        self.tree.setColumnWidth(0, 340)
        for column in range(1, self.model.columnCount()):
            self.tree.hideColumn(column)
        layout.addWidget(self.tree, 1)
        if start_dir:
            start_index = self.model.index(start_dir)
            if start_index.isValid():
                self.tree.setCurrentIndex(start_index)
                parent = start_index.parent()
                while parent.isValid():
                    self.tree.expand(parent)
                    parent = parent.parent()
                self.tree.scrollTo(start_index)

        self.status_label = QLabel("No folder selected.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText("Ignore selected folder(s)")
        self.ok_button.setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.tree.selectionModel().selectionChanged.connect(self._update_selection)

    def _selected_paths(self):
        rows = self.tree.selectionModel().selectedRows(0) if self.tree.selectionModel() else []
        paths = []
        for index in rows:
            path = self.model.filePath(index)
            if path:
                paths.append(os.path.normpath(path))
        return paths

    def _update_selection(self, *_args):
        paths = self._selected_paths()
        if paths:
            shown = "\n".join(paths[:4])
            if len(paths) > 4:
                shown += "\n... and {} more".format(len(paths) - 4)
            self.status_label.setText("{:,} folder(s) selected:\n{}".format(len(paths), shown))
        else:
            self.status_label.setText("No folder selected.")
        self.ok_button.setEnabled(bool(paths))

    def selected_folders(self):
        return self._selected_paths()


class ScanDialog(QDialog):
    """Drives + options + progress. Start begins a scan, Cancel stops it."""

    start_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent, drives):
        super().__init__(parent)
        self.setWindowTitle("Start a scan")
        self.setModal(False)
        self.resize(580, 440)
        self.scanning = False
        self._ignored_folders = set()
        self._staging_folders = set()
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        drives_group = QGroupBox("Fixed drives to scan")
        drives_layout = QVBoxLayout(drives_group)
        drives_layout.setContentsMargins(12, 18, 12, 12)
        drives_layout.setSpacing(6)
        self.drive_checks = {}
        if not drives:
            drives_layout.addWidget(QLabel("No fixed drives detected."))
        for drive in drives:
            text = drive.root
            if drive.total_bytes:
                text += "  ({} free of {})".format(
                    format_bytes(drive.free_bytes), format_bytes(drive.total_bytes)
                )
            check = QCheckBox(text)
            check.setChecked(True)
            self.drive_checks[drive.root] = check
            drives_layout.addWidget(check)
        layout.addWidget(drives_group)

        # Its own group means every checkbox starts at the same left edge.
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout(options_group)
        options_layout.setContentsMargins(12, 18, 12, 12)
        options_layout.setSpacing(6)
        self.skip_windows_check = QCheckBox("Skip the Windows folder (much faster)")
        self.skip_windows_check.setChecked(True)
        options_layout.addWidget(self.skip_windows_check)
        self.probe_check = QCheckBox(
            "Also probe standalone .exe files for single-file .NET apps (slower)"
        )
        self.probe_check.setChecked(True)
        options_layout.addWidget(self.probe_check)
        layout.addWidget(options_group)

        self._total_folders = 0
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("")
        self.progress_bar.setMinimumHeight(24)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Choose drives and options, then press Start scan.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.scan_toggle_button = QPushButton("Start scan")
        self.scan_toggle_button.setObjectName("primary")
        self.scan_toggle_button.setProperty("compact", True)
        self.scan_toggle_button.setMinimumHeight(36)
        self.scan_toggle_button.setMinimumWidth(130)
        self.scan_toggle_button.clicked.connect(self._toggle_scan)
        buttons.addWidget(self.scan_toggle_button)
        self.close_button = QPushButton("Close")
        self.close_button.setMinimumHeight(36)
        self.close_button.clicked.connect(self._close_clicked)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    # -- dialog state ------------------------------------------------------

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _set_primary_action(self, widget):
        for candidate in (self.scan_toggle_button, self.close_button):
            candidate.setObjectName("primary" if candidate is widget else "")
            candidate.setProperty("compact", True)
            self._repolish(candidate)
        is_close = widget is self.close_button
        self.close_button.setDefault(is_close)
        self.scan_toggle_button.setDefault(not is_close)

    def reset_for_open(self):
        if self.scanning:
            return
        self.scan_toggle_button.setText("Start scan")
        self.status_label.setText("Choose drives and options, then press Start scan.")
        self._set_primary_action(self.scan_toggle_button)

    def set_ignored_folders(self, folders):
        self._ignored_folders = set(folders or set())

    def set_staging_folders(self, folders):
        self._staging_folders = set(folders or set())

    def selected_roots(self):
        return [root for root, check in self.drive_checks.items() if check.isChecked()]

    def scan_options(self):
        return ScanOptions(
            skip_windows=self.skip_windows_check.isChecked(),
            probe_single_file=self.probe_check.isChecked(),
            ignored_folders=set(self._ignored_folders),
            staging_folders=set(self._staging_folders),
        )

    def _toggle_scan(self):
        if self.scanning:
            self.cancel_requested.emit()
        else:
            self.start_requested.emit()

    def set_scanning(self, scanning, message=None, completed=False):
        self.scanning = scanning
        self.scan_toggle_button.setText("Cancel scan" if scanning else "Start scan")
        if scanning:
            self._set_primary_action(self.scan_toggle_button)
        elif completed:
            # The scan is done: Close is the next action, so it takes the
            # accent colour and the keyboard focus.
            self._set_primary_action(self.close_button)
            self.close_button.setFocus()
        else:
            self._set_primary_action(self.scan_toggle_button)
        if message:
            self.status_label.setText(message)

    def set_counting(self, folders):
        # Preparing: counting folders to get a real percentage for the bar.
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFormat("Counting folders... {:,}".format(folders))
        self.status_label.setText("Preparing scan - counting folders...")

    def set_total_folders(self, total):
        self._total_folders = max(0, int(total or 0))
        if self._total_folders:
            self.progress_bar.setRange(0, self._total_folders)
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("0%")
        else:
            self.progress_bar.setRange(0, 0)
            self.progress_bar.setFormat("")

    def set_progress(self, message, folders):
        if self._total_folders > 0:
            value = min(folders, self._total_folders)
            percent = int(round(value * 100.0 / self._total_folders))
            self.progress_bar.setRange(0, self._total_folders)
            self.progress_bar.setValue(value)
            self.progress_bar.setFormat("{}%  -  {:,} folders scanned".format(percent, folders))
        else:
            self.progress_bar.setRange(0, 0)
            self.progress_bar.setFormat("{:,} folders scanned".format(folders))
        self.status_label.setText(message)

    def reset_progress(self):
        # Back to the original state: empty bar, no text (never "0%").
        self._total_folders = 0
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("")

    def _close_clicked(self):
        if self.scanning:
            self.cancel_requested.emit()
        self.hide()

    def closeEvent(self, event):
        if self.scanning:
            self.cancel_requested.emit()
        self.hide()
        event.ignore()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dotnet Scanner")
        self.resize(1280, 820)
        logo = load_logo_pixmap(256)
        if not logo.isNull():
            self.setWindowIcon(QIcon(logo))
        self.drives = enumerate_fixed_drives()
        self.apps = []
        self.runtimes = []
        self.sdks = []
        self.usage = UsageInfo()
        self.scan_state = "none"
        self.last_roots = []
        self.thread = None
        self.worker = None
        self.ignored = load_ignored()
        self.history = load_history()
        self.deleted_entries = list(self.history)
        self._populating = False
        self._unmovable = set()
        self._staging_dir = get_staging_dir()
        self._last_scan_at = ""
        self._all_tables = []
        self.scan_dialog = None
        app = QApplication.instance()
        self._theme_mode = str(load_config().get("theme") or "light")
        if app is not None:
            ui_theme.apply(app, self._theme_mode)
        self._build_ui()
        self.refresh_installed()

    # -- UI construction -----------------------------------------------------

    def _status(self, message):
        self.statusBar().showMessage(message)

    def _build_ui(self):
        self.shell = AppShell()
        self.setCentralWidget(self.shell)

        logo_pixmap = load_logo_pixmap(44)
        if not logo_pixmap.isNull():
            self.shell.header.logo_label.setPixmap(logo_pixmap)

        self.shell.header.refresh_requested.connect(self.refresh_installed)
        self.shell.header.load_requested.connect(self.load_previous_results)
        self.shell.header.theme_toggled.connect(self._on_theme_toggled)
        self.shell.header.set_theme_mode(self._theme_mode)

        self.overview_page = OverviewPage()
        self.apps_page = AppsPage(self)
        self.installed_page = InstalledPage(self)
        self.history_page = HistoryPage(self)
        self.settings_page = SettingsPage(self)
        self.about_page = AboutPage()

        self.shell.add_page("overview", self.overview_page)
        self.shell.add_page("apps", self.apps_page)
        self.shell.add_page("installed", self.installed_page)
        self.shell.add_page("history", self.history_page)
        self.shell.add_page("settings", self.settings_page)
        self.shell.add_page("about", self.about_page)
        self.shell.page_changed.connect(self._on_page_changed)

        self.ignored_store_path = default_ignored_path()

        # -- table interactions ------------------------------------------------
        self.apps_table.cellDoubleClicked.connect(
            lambda row, _col: self._open_item_detail(
                "app", self._row_source_index(self.apps_table, row)
            )
        )
        self.runtime_table.cellDoubleClicked.connect(
            lambda row, _col: self._open_item_detail(
                "runtime", self._row_source_index(self.runtime_table, row)
            )
        )
        self.sdk_table.cellDoubleClicked.connect(
            lambda row, _col: self._open_item_detail(
                "sdk", self._row_source_index(self.sdk_table, row)
            )
        )
        self.ignored_table.cellDoubleClicked.connect(
            lambda row, _col: self._open_item_detail(
                "ignored", self._row_source_index(self.ignored_table, row)
            )
        )
        self.deleted_table.cellDoubleClicked.connect(
            lambda row, _col: self._open_item_detail(
                "deleted", self._row_source_index(self.deleted_table, row)
            )
        )

        self.apps_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.apps_table, pos, "app")
        )
        self.runtime_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.runtime_table, pos, "runtime")
        )
        self.sdk_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.sdk_table, pos, "sdk")
        )
        self.ignored_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.ignored_table, pos, "ignored")
        )
        self.deleted_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.deleted_table, pos, "deleted")
        )

        self.app_search_edit.textChanged.connect(self._apply_app_filter)
        self.apps_page.empty.action_clicked.connect(self._on_apps_empty_action)

        self._wire_action_bars()

        # -- overview shortcuts ------------------------------------------------
        self.overview_page.scan_requested.connect(self._open_scan_dialog)
        self.overview_page.candidates_requested.connect(
            lambda: self._on_kpi_activated("candidates")
        )
        self.overview_page.history_requested.connect(
            lambda: self.shell.show_page("history")
        )
        self.overview_page.kpi_activated.connect(self._on_kpi_activated)

        # -- settings ----------------------------------------------------------
        self.settings_page.browse_staging_requested.connect(self._choose_staging_dir)
        self.settings_page.open_staging_requested.connect(
            lambda: self._open_path(self._staging_dir)
        )
        self.settings_page.reset_staging_requested.connect(self._reset_staging_dir)
        self.settings_page.open_settings_requested.connect(
            lambda: self._open_path(config_dir())
        )
        self.settings_page.default_skip_windows_check.toggled.connect(
            self._save_scan_defaults
        )
        self.settings_page.default_probe_check.toggled.connect(self._save_scan_defaults)

        # -- installed filter --------------------------------------------------
        self.installed_page.only_unused_check.toggled.connect(self._apply_runtime_filter)

        self._build_scan_progress()
        self._build_menu()
        self._apply_scan_defaults()
        self._sync_settings()
        self._refresh_banners()
        self._status("Ready. Installed versions are loading automatically.")

    def _build_scan_progress(self):
        self._scan_progress = QProgressBar()
        self._scan_progress.setFixedWidth(220)
        self._scan_progress.setFixedHeight(14)
        self._scan_progress.setTextVisible(False)
        self._scan_progress.hide()
        self._scan_cancel_button = QPushButton("Cancel")
        self._scan_cancel_button.setFixedHeight(22)
        self._scan_cancel_button.hide()
        self._scan_cancel_button.clicked.connect(self._cancel_scan)
        self.statusBar().addPermanentWidget(self._scan_progress)
        self.statusBar().addPermanentWidget(self._scan_cancel_button)

    def _set_scan_progress(self, visible, value=None, total=None):
        if visible:
            self._scan_progress.show()
            self._scan_cancel_button.show()
            self._scan_cancel_button.setEnabled(True)
            if total is None:
                self._scan_progress.setRange(0, 0)
            else:
                self._scan_progress.setRange(0, max(int(total), 1))
                self._scan_progress.setValue(min(int(value or 0), self._scan_progress.maximum()))
        else:
            self._scan_progress.hide()
            self._scan_cancel_button.hide()

    # -- page accessors -----------------------------------------------------

    @property
    def apps_table(self):
        return self.apps_page.table

    @property
    def app_search_edit(self):
        return self.apps_page.search_edit

    @property
    def runtime_table(self):
        return self.installed_page.runtime_table

    @property
    def sdk_table(self):
        return self.installed_page.sdk_table

    @property
    def ignored_table(self):
        return self.settings_page.ignored_table

    @property
    def deleted_table(self):
        return self.history_page.table

    @property
    def scan_button(self):
        return self.overview_page.scan_button

    @property
    def load_results_button(self):
        return self.shell.header.load_results_button

    @property
    def logo_label(self):
        return self.shell.header.logo_label

    # -- navigation ---------------------------------------------------------

    def _on_page_changed(self, key):
        if key == "settings":
            self._sync_settings()
        elif key == "history":
            self.history_page.set_staging(self._staging_dir)
        elif key == "about":
            self.about_page.reload()

    def _on_kpi_activated(self, key):
        if key == "candidates":
            if self.scan_state == "complete":
                self._show_installed(candidates_only=True)
            else:
                self._open_scan_dialog()
        elif key in ("runtimes", "sdks"):
            self._show_installed(candidates_only=False)
        elif key == "apps":
            self.shell.show_page("apps")
        elif key == "restorable":
            self.shell.show_page("history")

    def _show_installed(self, candidates_only=False):
        self.shell.show_page("installed")
        check = self.installed_page.only_unused_check
        if not candidates_only:
            return
        if check.isEnabled():
            check.setChecked(True)
        else:
            self._status(
                "Run a complete scan first - until then every runtime is marked Unknown."
            )

    def _focus_app_search(self):
        self.shell.show_page("apps")
        self.app_search_edit.setFocus()
        self.app_search_edit.selectAll()

    def _build_menu(self):
        menu = self.menuBar()

        file_menu = menu.addMenu("&File")
        scan = file_menu.addAction("&Start a scan...")
        scan.setShortcut("Ctrl+N")
        scan.triggered.connect(self._open_scan_dialog)
        refresh = file_menu.addAction("&Refresh versions")
        refresh.setShortcut("Ctrl+R")
        refresh.triggered.connect(self.refresh_installed)
        load = file_menu.addAction("&Load previous results")
        load.setShortcut("Ctrl+O")
        load.triggered.connect(self.load_previous_results)
        file_menu.addSeparator()
        settings = file_menu.addAction("&Settings")
        settings.setShortcut("Ctrl+,")
        settings.triggered.connect(lambda: self.shell.show_page("settings"))
        file_menu.addSeparator()
        quit_action = file_menu.addAction("E&xit")
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)

        view_menu = menu.addMenu("&View")
        for short, key, label in (
            ("Alt+1", "overview", "&Overview"),
            ("Alt+2", "apps", "&Detected apps"),
            ("Alt+3", "installed", "&Installed versions"),
            ("Alt+4", "history", "&History"),
            ("Alt+5", "settings", "&Settings"),
            ("Alt+6", "about", "&About"),
        ):
            action = view_menu.addAction(label)
            action.setShortcut(short)
            action.triggered.connect(lambda _checked=False, k=key: self.shell.show_page(k))
        view_menu.addSeparator()
        find = view_menu.addAction("Focus app search")
        find.setShortcut("Ctrl+K")
        find.triggered.connect(self._focus_app_search)

        help_menu = menu.addMenu("&Help")
        about = help_menu.addAction("&About Dotnet Scanner")
        about.triggered.connect(lambda: self.shell.show_page("about"))

    def _show_about(self):
        self.shell.show_page("about")

    # -- action bars --------------------------------------------------------

    def _wire_action_bars(self):
        apps = self.apps_page.action_bar
        apps.add_verb("Open folder", self.explore_selected_app)
        apps.add_verb("Ignore selected", lambda: self.ignore_selected(self.apps_table, "app"))
        apps.add_more("Details...", lambda: self._open_selected_detail("app", self.apps_table))
        apps.add_more("Copy path", lambda: self._copy_selected_path("app", self.apps_table))
        apps.add_separator_to_more()
        apps.add_more("Export report (CSV)", self.export_csv, needs_selection=False)
        apps.add_more("Export report (JSON)", self.export_json, needs_selection=False)

        runtimes = self.installed_page.runtime_bar
        runtimes.add_verb(
            "Safe delete (move)...",
            self.safe_delete_selected_runtimes,
            tooltip="Move the selected unused versions into the staging folder. Restorable from History.",
            primary=True,
        )
        runtimes.add_verb(
            "Ignore selected",
            lambda: self.ignore_selected(self.runtime_table, "runtime"),
            tooltip="Hide these versions from this list and from future scans.",
        )
        runtimes.add_more(
            "Delete permanently...",
            self.delete_selected_runtimes,
            tooltip="Irreversible. Only possible for versions no app uses.",
        )
        runtimes.add_more("Open folder", self.explore_selected_runtime)
        runtimes.add_more(
            "Details...", lambda: self._open_selected_detail("runtime", self.runtime_table)
        )

        sdks = self.installed_page.sdk_bar
        sdks.add_verb(
            "Safe delete (move)...",
            self.safe_delete_selected_sdks,
            tooltip="Move the selected SDK folders into the staging folder. Restorable from History.",
            primary=True,
        )
        sdks.add_verb(
            "Ignore selected",
            lambda: self.ignore_selected(self.sdk_table, "sdk"),
            tooltip="Hide these SDKs from this list and from future scans.",
        )
        sdks.add_more(
            "Delete permanently...",
            self.delete_selected_sdks,
            tooltip="Irreversible. A deployed-app scan cannot prove an SDK is unused.",
        )
        sdks.add_more("Open folder", self.explore_selected_sdk)
        sdks.add_more("Details...", lambda: self._open_selected_detail("sdk", self.sdk_table))

        history = self.history_page.action_bar
        history.add_verb(
            "Restore selected",
            self.restore_selected_deleted,
            tooltip="Move staged folders back to their original locations.",
            primary=True,
        )
        history.add_verb(
            "Refresh history", self.reload_history, needs_selection=False
        )
        history.add_more("Open folder", self.explore_selected_deleted)
        history.add_more(
            "Details...", lambda: self._open_selected_detail("deleted", self.deleted_table)
        )

        exclusions = self.settings_page.ignored_bar
        exclusions.add_verb(
            "Add folders...",
            self.add_folders_to_ignore,
            tooltip="Choose folders that should be skipped during future scans.",
            needs_selection=False,
        )
        exclusions.add_verb(
            "Restore selected",
            self.restore_selected_ignored,
            tooltip="Remove the ignore so these items appear again.",
            primary=True,
        )
        exclusions.add_more("Open folder", self.explore_selected_ignored)
        exclusions.add_more(
            "Details...", lambda: self._open_selected_detail("ignored", self.ignored_table)
        )

    def _open_selected_detail(self, kind, table):
        indices = self._target_source_indices(table)
        if indices:
            self._open_item_detail(kind, indices[0])

    def _copy_selected_path(self, kind, table):
        path = self._path_from_table(table, kind)
        if path:
            QApplication.clipboard().setText(path)
            self._status("Copied path: " + path)

    def _open_item_detail(self, kind, index):
        if index is None or index < 0:
            return
        dialog = ItemDetailDialog(self, kind, index, self)
        dialog.exec()

    def _select_source_index(self, table, index):
        for row in range(table.rowCount()):
            if table.isRowHidden(row):
                continue
            if self._row_source_index(table, row) == index:
                table.clearSelection()
                table.selectRow(row)
                table.setCurrentCell(row, 1)
                return True
        return False

    def _ignore_at(self, kind, index):
        table = {
            "app": self.apps_table,
            "runtime": self.runtime_table,
            "sdk": self.sdk_table,
        }.get(kind)
        if table is not None and self._select_source_index(table, index):
            self.ignore_selected(table, kind)

    def _restore_ignored_at(self, index):
        if self._select_source_index(self.ignored_table, index):
            self.restore_selected_ignored()

    def _restore_deleted_at(self, index):
        if self._select_source_index(self.deleted_table, index):
            self.restore_selected_deleted()

    def _sdk_band_count(self, sdk):
        if self.scan_state == "none":
            return "-"
        return apps_targeting_band(sdk.version, self.apps)

    # -- settings -----------------------------------------------------------

    def _sync_settings(self):
        self.settings_page.set_staging(self._staging_dir)
        self.settings_page.set_ignored_store(default_ignored_path())
        self.history_page.set_staging(self._staging_dir)

    def _on_theme_toggled(self, dark):
        mode = "dark" if dark else "light"
        self._theme_mode = ui_theme.apply(QApplication.instance(), mode)
        self.shell.header.set_theme_mode(self._theme_mode)
        try:
            update_config(theme=self._theme_mode)
        except OSError:
            pass
        # Status cells carry explicit foreground colours, so repaint them.
        self._populate_runtimes()
        self._populate_sdks()
        self._populate_apps()
        self._populate_ignored()
        self._populate_deleted()
        self._update_kpis()
        self._sync_empty_states()
        self._apply_runtime_filter(self.installed_page.only_unused_check.isChecked())
        self._status("Switched to {} mode.".format(self._theme_mode))

    def _choose_staging_dir(self):
        chosen = QFileDialog.getExistingDirectory(
            self, "Select staging folder", self._staging_dir or DEFAULT_STAGING_DIR
        )
        if not chosen:
            return
        self._staging_dir = set_staging_dir(chosen)
        self._sync_settings()
        self._refresh_banners()
        self._status("Staging folder set to " + self._staging_dir)

    def _reset_staging_dir(self):
        self._staging_dir = set_staging_dir(DEFAULT_STAGING_DIR)
        self._sync_settings()
        self._refresh_banners()
        self._status("Staging folder reset to " + self._staging_dir)

    def _apply_scan_defaults(self):
        config = load_config()
        skip = bool(config.get("default_skip_windows", True))
        probe = bool(config.get("default_probe_single_file", True))
        self._scan_defaults = {"skip_windows": skip, "probe_single_file": probe}
        for checkbox, value in (
            (self.settings_page.default_skip_windows_check, skip),
            (self.settings_page.default_probe_check, probe),
        ):
            checkbox.blockSignals(True)
            checkbox.setChecked(value)
            checkbox.blockSignals(False)

    def _save_scan_defaults(self, *_args):
        self._scan_defaults = {
            "skip_windows": self.settings_page.default_skip_windows_check.isChecked(),
            "probe_single_file": self.settings_page.default_probe_check.isChecked(),
        }
        try:
            update_config(
                default_skip_windows=self._scan_defaults["skip_windows"],
                default_probe_single_file=self._scan_defaults["probe_single_file"],
            )
        except OSError:
            self._status("Could not save the default scan options.")

    # -- banners / elevation ------------------------------------------------

    @staticmethod
    def _is_admin():
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return True

    def _refresh_banners(self):
        if not self._is_admin() and not self.shell.has_banner("admin"):
            self.shell.show_banner(
                "admin",
                "warning",
                "Running without Administrator rights",
                "Deleting folders under Program Files needs elevation; those deletes will fail until you restart elevated.",
                [("Restart as admin", self._restart_as_admin, True)],
            )
        if self._staging_dir and not os.path.isdir(self._staging_dir):
            self.shell.show_banner(
                "staging",
                "info",
                "Staging folder is not available yet",
                "{} does not exist. Safe delete creates it on first use, or pick another folder in Settings.".format(
                    self._staging_dir
                ),
                [("Choose folder...", self._choose_staging_dir, True)],
            )
        else:
            self.shell.hide_banner("staging")

    def _restart_as_admin(self):
        try:
            import ctypes

            if getattr(sys, "frozen", False):
                params = ""
            else:
                params = '"{}"'.format(os.path.abspath(sys.argv[0]))
            code = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, params, None, 1
            )
            if code <= 32:
                raise OSError("ShellExecuteW returned {}".format(code))
            self.close()
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Could not elevate",
                "Restarting as Administrator failed:\n{}".format(exc),
            )

    def _apply_runtime_filter(self, checked):
        # Until a complete scan exists no runtime can be a candidate, so the
        # filter is meaningless (and would hide every row).
        only_unused = bool(checked) and self.scan_state == "complete"
        for row in range(self.runtime_table.rowCount()):
            item = self.runtime_table.item(row, 3)
            candidate = item is not None and item.text().startswith("Not used")
            self.runtime_table.setRowHidden(row, only_unused and not candidate)
        self.installed_page.runtime_bar.refresh()

    def _on_apps_empty_action(self):
        if self.app_search_edit.text().strip() and self.apps:
            self.app_search_edit.clear()
        else:
            self._open_scan_dialog()

    def _sync_empty_states(self):
        apps_page = self.apps_page
        if not self.apps:
            if self.scan_state == "none":
                apps_page.empty.set_state(
                    "Nothing scanned yet",
                    "Pick the drives to scan and Dotnet Scanner will list the deployed .NET apps it finds.",
                    "Start a scan",
                )
            else:
                apps_page.empty.set_state(
                    "No apps found in scope",
                    "The scan found no deployed .NET apps. Try another drive, or include the Windows folder.",
                    "Scan again",
                )
            apps_page.stage.show_empty()
        else:
            visible = sum(
                1 for row in range(self.apps_table.rowCount())
                if not self.apps_table.isRowHidden(row)
            )
            if visible == 0:
                apps_page.empty.set_state(
                    "No apps match this filter",
                    "Clear the search box to see all {} detected apps.".format(len(self.apps)),
                    "Clear filter",
                )
                apps_page.stage.show_empty()
            else:
                apps_page.stage.show_table()
        if self.deleted_entries:
            self.history_page.stage.show_table()
        else:
            self.history_page.stage.show_empty()

    def _make_table(self, columns, stretch_col=None, default_sort=(1, Qt.SortOrder.AscendingOrder)):
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.verticalHeader().setVisible(False)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        if stretch_col is not None:
            header.setSectionResizeMode(stretch_col, QHeaderView.ResizeMode.Stretch)
            table.setColumnWidth(stretch_col, 380)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(0, 36)
        table.horizontalScrollBar().setVisible(True)
        table._sort_state = default_sort
        table._default_sort = default_sort
        header.sortIndicatorChanged.connect(
            lambda col, order, tbl=table: self._on_sort_indicator(tbl, col, order)
        )
        self._all_tables.append(table)
        return table

    def _on_sort_indicator(self, table, column, order):
        if not self._populating:
            table._sort_state = (column, order)

    def _finish_populate(self, table):
        self._populating = False
        table.setSortingEnabled(True)
        col, order = getattr(table, "_sort_state", table._default_sort)
        table.sortItems(col, order)
        table.setSortingEnabled(True)
        bar = self._bar_for_table(table)
        if bar is not None:
            bar.refresh()

    def _bar_for_table(self, table):
        mapping = (
            (self.apps_page.action_bar, self.apps_page.table),
            (self.installed_page.runtime_bar, self.installed_page.runtime_table),
            (self.installed_page.sdk_bar, self.installed_page.sdk_table),
            (self.settings_page.ignored_bar, self.settings_page.ignored_table),
            (self.history_page.action_bar, self.history_page.table),
        )
        for bar, candidate in mapping:
            if candidate is table:
                return bar
        return None

    def _begin_populate(self, table):
        self._populating = True
        table.setSortingEnabled(False)

    def _check_item(self, table, row, index):
        item = QTableWidgetItem()
        item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        item.setCheckState(Qt.CheckState.Unchecked)
        item.setData(USER_ROLE, index)
        table.setItem(row, 0, item)
        return item

    def _set_item(self, table, row, col, value, index=None, colour=None, bold=False, tooltip=None, numeric=False):
        item = QTableWidgetItem(str(value))
        if index is not None:
            item.setData(USER_ROLE, index)
        if numeric:
            try:
                item.setData(Qt.ItemDataRole.DisplayRole, int(str(value)))
            except (TypeError, ValueError):
                pass
        if colour is not None:
            item.setForeground(colour)
        if bold:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        if tooltip:
            item.setToolTip(tooltip)
        table.setItem(row, col, item)
        return item

    # -- population ----------------------------------------------------------

    def _ignored_runtime_keys(self):
        keys = set()
        for item in self.ignored:
            if item.kind == "runtime" and "|" in item.key:
                framework, version = item.key.split("|", 1)
                keys.add((framework.strip().lower(), version.strip().lower()))
        return keys

    def _ignored_sdk_versions(self):
        return {i.key.strip().lower() for i in self.ignored if i.kind == "sdk"}

    def refresh_installed(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            drive_roots = [d.root for d in self.drives]
            all_runtimes, all_sdks = enumerate_installed(drive_roots)
            hidden_runtimes = self._ignored_runtime_keys()
            hidden_sdks = self._ignored_sdk_versions()
            self.runtimes = [
                r for r in all_runtimes if (r.framework.strip().lower(), r.version.strip().lower()) not in hidden_runtimes
            ]
            self.sdks = [s for s in all_sdks if s.version.strip().lower() not in hidden_sdks]
            self._all_runtimes_count = len(all_runtimes)
            self._all_sdks_count = len(all_sdks)
            hidden_folders = ignored_app_folders(self.ignored)
            if hidden_folders:
                self.apps = [a for a in self.apps if not self._inside_ignored(a.folder, hidden_folders)]
            self.usage = analyse(self.apps, self.runtimes) if self.apps else UsageInfo()
            self._populate_runtimes()
            self._populate_sdks()
            self._populate_apps()
            self._populate_ignored()
            self.reload_history()
            self._sync_empty_states()
            self._update_kpis()
            self._apply_runtime_filter(self.installed_page.only_unused_check.isChecked())
        finally:
            QApplication.restoreOverrideCursor()

    def _is_unmovable(self, kind, framework, version):
        key = (kind, (framework or "").strip().lower(), (version or "").strip().lower())
        return key in self._unmovable

    def _mark_unmovable(self, kind, framework, version):
        key = (kind, (framework or "").strip().lower(), (version or "").strip().lower())
        self._unmovable.add(key)

    def _runtime_status(self, runtime):
        key = runtime_key(runtime.framework, runtime.version)
        used_by = self.usage.used_by.get(key, 0)
        if self._is_unmovable("runtime", runtime.framework, runtime.version):
            return "Unmovable (locked) - delete directly", str(used_by) if used_by else "-", status_colour("danger")
        if self.scan_state == "none":
            return "Not scanned yet", "", status_colour("muted")
        if self.scan_state == "incomplete":
            return "Unknown (scan incomplete)", str(used_by), status_colour("muted")
        if key in self.usage.used_keys:
            return "In use", str(used_by), status_colour("success")
        return "Not used - deletion candidate", "0", status_colour("warning")

    def _populate_runtimes(self):
        self._begin_populate(self.runtime_table)
        try:
            self.runtime_table.setRowCount(len(self.runtimes))
            for row, runtime in enumerate(self.runtimes):
                status, used_by, colour = self._runtime_status(runtime)
                self._check_item(self.runtime_table, row, row)
                self._set_item(self.runtime_table, row, 1, runtime.framework, index=row)
                self._set_item(self.runtime_table, row, 2, runtime.version, index=row)
                self._set_item(
                    self.runtime_table, row, 3, status, index=row, colour=colour,
                    bold=status.startswith("Not used") or status == "In use",
                    tooltip=status + " - " + runtime.path,
                )
                self._set_item(self.runtime_table, row, 4, used_by if used_by != "" else "-", index=row, numeric=True, tooltip="Apps resolving to this exact version")
                self._set_item(self.runtime_table, row, 5, runtime.path, index=row, tooltip=runtime.path)
                self._set_item(self.runtime_table, row, 6, runtime.source, index=row, tooltip=runtime.source)
        finally:
            self._finish_populate(self.runtime_table)

    def _populate_sdks(self):
        self._begin_populate(self.sdk_table)
        try:
            self.sdk_table.setRowCount(len(self.sdks))
            for row, sdk in enumerate(self.sdks):
                if self.scan_state == "none":
                    band_count = "-"
                else:
                    band_count = str(apps_targeting_band(sdk.version, self.apps))
                self._check_item(self.sdk_table, row, row)
                self._set_item(self.sdk_table, row, 1, sdk.version, index=row)
                self._set_item(self.sdk_table, row, 2, sdk.band, index=row)
                self._set_item(self.sdk_table, row, 3, band_count, index=row, numeric=True)
                if self._is_unmovable("sdk", "", sdk.version):
                    sdk_status, sdk_colour = "Unmovable (locked) - delete directly", status_colour("danger")
                    sdk_tooltip = "A previous move/delete failed; the folder is locked or access was denied."
                else:
                    sdk_status, sdk_colour = "Unknown - deployed scan cannot tell", status_colour("muted")
                    sdk_tooltip = "Deployed apps do not use an SDK at runtime"
                self._set_item(self.sdk_table, row, 4, sdk_status, index=row, colour=sdk_colour, tooltip=sdk_tooltip)
                self._set_item(self.sdk_table, row, 5, sdk.path, index=row, tooltip=sdk.path)
                self._set_item(self.sdk_table, row, 6, sdk.source, index=row, tooltip=sdk.source)
        finally:
            self._finish_populate(self.sdk_table)

    def _populate_apps(self):
        self._begin_populate(self.apps_table)
        try:
            self.apps_table.setRowCount(len(self.apps))
            for row, app in enumerate(self.apps):
                resolutions = self.usage.resolutions[row] if row < len(self.usage.resolutions) else []
                requested = "; ".join(
                    "{} {} ({})".format(req.framework, req.version, req.roll_forward) for req in app.requirements
                )
                resolved_text = "; ".join(
                    "{} {}".format(req.framework, resolved) if resolved else req.framework + " MISSING"
                    for req, resolved in resolutions
                )
                if resolutions and all(resolved for _req, resolved in resolutions):
                    status, colour = "OK", status_colour("success")
                elif resolutions:
                    status, colour = "Missing runtime", status_colour("danger")
                else:
                    status, colour = "Unknown", status_colour("muted")
                self._check_item(self.apps_table, row, row)
                self._set_item(self.apps_table, row, 1, app.name, index=row, tooltip=app.name)
                self._set_item(self.apps_table, row, 2, app.tfm, index=row)
                self._set_item(self.apps_table, row, 3, requested, index=row, tooltip=requested)
                self._set_item(self.apps_table, row, 4, resolved_text, index=row, tooltip=resolved_text)
                self._set_item(self.apps_table, row, 5, status, index=row, colour=colour)
                self._set_item(self.apps_table, row, 6, app.detection, index=row, tooltip=app.detection)
                self._set_item(self.apps_table, row, 7, app.folder, index=row, tooltip=app.folder)
        finally:
            self._finish_populate(self.apps_table)
            if self.app_search_edit.text():
                self._apply_app_filter(self.app_search_edit.text())
            # Re-sync table/empty/skeleton here as well: loading previous
            # results (and ignore/restore) populate the table without going
            # through the filter, which used to leave the empty state on top.
            self._sync_empty_states()

    def _system_exclusions(self):
        """Paths the scanner always skips, shown as read-only exclusion rows."""
        staging = []
        for path in (self._staging_dir, DEFAULT_STAGING_DIR):
            if not path:
                continue
            try:
                normalised = os.path.normpath(os.path.abspath(path))
            except (OSError, ValueError):
                continue
            if all(normalised.lower() != known.lower() for known in staging):
                staging.append(normalised)
        rows = [("Windows temp folder", path) for path in system_temp_folders()]
        rows.extend(("Safe-delete staging folder", path) for path in staging)
        return rows

    def _populate_ignored(self):
        kind_labels = {"app": "App", "folder": "Folder", "runtime": "Runtime", "sdk": "SDK"}
        system_rows = self._system_exclusions()
        self._begin_populate(self.ignored_table)
        try:
            self.ignored_table.setRowCount(len(self.ignored) + len(system_rows))
            for row, item in enumerate(self.ignored):
                self._check_item(self.ignored_table, row, row)
                self._set_item(
                    self.ignored_table, row, 1, kind_labels.get(item.kind, item.kind.title()), index=row
                )
                self._set_item(self.ignored_table, row, 2, item.name, index=row, tooltip=item.name)
                self._set_item(self.ignored_table, row, 3, item.framework, index=row)
                self._set_item(self.ignored_table, row, 4, item.version, index=row)
                self._set_item(self.ignored_table, row, 5, item.path, index=row, tooltip=item.path)
                self._set_item(self.ignored_table, row, 6, item.ignored_at, index=row, tooltip=item.ignored_at)
                # Hidden sort key: folder ignores always sort above the other ignored items.
                self._set_item(
                    self.ignored_table, row, 7, "0" if item.kind == "folder" else "1", index=row
                )
            for offset, (name, path) in enumerate(system_rows):
                row = len(self.ignored) + offset
                marker = QTableWidgetItem()
                marker.setFlags(Qt.ItemFlag.ItemIsEnabled)
                marker.setData(USER_ROLE, -1)
                self.ignored_table.setItem(row, 0, marker)
                values = (
                    (1, "System"),
                    (2, name),
                    (3, ""),
                    (4, ""),
                    (5, path),
                    (6, "Always skipped"),
                    (7, "2"),
                )
                for column, value in values:
                    cell = self._set_item(
                        self.ignored_table, row, column, value, index=-1, tooltip=path
                    )
                    cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
        finally:
            self._finish_populate(self.ignored_table)

    def _staging_roots(self):
        """Staging folders whose manifests feed the Deleted items tab."""
        roots = []
        for candidate in (self._staging_dir, DEFAULT_STAGING_DIR):
            if not candidate:
                continue
            normalised = os.path.normpath(os.path.abspath(candidate))
            if normalised not in roots:
                roots.append(normalised)
        for entry in self.history:
            staged = str(entry.get("staged_path") or "")
            if not staged:
                continue
            parent = os.path.dirname(os.path.normpath(staged))
            for _ in range(3):
                if not parent or parent in roots:
                    break
                if os.path.isfile(os.path.join(parent, MANIFEST_NAME)):
                    roots.append(parent)
                    break
                parent = os.path.dirname(parent)
        return roots

    def _manifest_entries(self):
        entries = []
        seen = set()
        for root in self._staging_roots():
            if not os.path.isdir(root):
                continue
            for raw in load_manifest(root):
                entry = dict(raw)
                entry.setdefault("action", "moved")
                entry.setdefault("status", entry.get("action") or "moved")
                key = str(entry.get("id") or "").strip()
                if not key:
                    key = "manifest:" + str(entry.get("staged_path") or "").lower()
                    entry["id"] = key
                if key in seen:
                    continue
                seen.add(key)
                entries.append(entry)
        return entries

    def _merged_deleted_entries(self):
        entries = [dict(entry) for entry in self.history]
        known = {entry.get("id") for entry in entries if entry.get("id")}
        for entry in self._manifest_entries():
            if entry.get("id") in known:
                continue
            known.add(entry.get("id"))
            entries.append(entry)
        return entries

    def reload_history(self):
        self.history = load_history()
        self.deleted_entries = self._merged_deleted_entries()
        self._populate_deleted()
        if hasattr(self, "shell"):
            self._sync_empty_states()
            self._update_kpis()

    def _populate_deleted(self):
        self._begin_populate(self.deleted_table)
        try:
            self.deleted_table.setRowCount(len(self.deleted_entries))
            for row, entry in enumerate(self.deleted_entries):
                action = str(entry.get("action") or "")
                status = str(entry.get("status") or action)
                staged = str(entry.get("staged_path") or "")
                if action == "moved" and status == "moved":
                    if staged and os.path.isdir(staged):
                        status_text, colour = "Moved - restorable", status_colour("warning")
                    else:
                        status_text, colour = "Moved - staged folder missing", status_colour("muted")
                elif status == "restored":
                    status_text, colour = "Restored", status_colour("success")
                elif action == "deleted":
                    status_text, colour = "Deleted - cannot restore", status_colour("danger")
                else:
                    status_text, colour = status.title(), status_colour("muted")
                self._check_item(self.deleted_table, row, row)
                self._set_item(self.deleted_table, row, 1, action.title(), index=row)
                self._set_item(self.deleted_table, row, 2, entry.get("kind", ""), index=row)
                self._set_item(self.deleted_table, row, 3, entry.get("name", ""), index=row, tooltip=entry.get("name", ""))
                self._set_item(self.deleted_table, row, 4, entry.get("framework", ""), index=row)
                self._set_item(self.deleted_table, row, 5, entry.get("version", ""), index=row)
                original = entry.get("original_path", "")
                self._set_item(self.deleted_table, row, 6, original, index=row, tooltip=original)
                self._set_item(self.deleted_table, row, 7, staged, index=row, tooltip=staged)
                self._set_item(self.deleted_table, row, 8, format_bytes(entry.get("size_bytes") or 0), index=row)
                self._set_item(self.deleted_table, row, 9, status_text, index=row, colour=colour, bold=True)
                moved_at = str(entry.get("moved_at") or "").replace("T", " ")
                self._set_item(self.deleted_table, row, 10, moved_at[:19], index=row)
        finally:
            self._finish_populate(self.deleted_table)

    def _update_kpis(self):
        candidates = None
        if self.scan_state == "complete":
            candidates = sum(
                1 for runtime in self.runtimes
                if runtime_key(runtime.framework, runtime.version) not in self.usage.used_keys
            )
        visible_apps = sum(
            1 for row in range(self.apps_table.rowCount())
            if not self.apps_table.isRowHidden(row)
        ) if hasattr(self, "apps_table") else len(self.apps)
        restorable = sum(
            1 for entry in self.deleted_entries
            if entry.get("action") == "moved"
            and entry.get("status") != "restored"
            and os.path.isdir(str(entry.get("staged_path") or ""))
        )
        drive_letters = sorted(
            {str(root).strip()[0].upper() + ":" for root in self.last_roots if str(root).strip()}
        )

        self.shell.set_badge("apps", len(self.apps))
        self.shell.set_badge("installed", candidates, accent=True)
        self.shell.set_badge("history", restorable)
        self.shell.set_badge("settings", len(self.ignored))

        self.apps_page.set_showing(visible_apps, len(self.apps))

        only_unused = self.installed_page.only_unused_check
        complete = self.scan_state == "complete"
        if not complete and only_unused.isChecked():
            only_unused.blockSignals(True)
            only_unused.setChecked(False)
            only_unused.blockSignals(False)
        only_unused.setEnabled(complete)
        only_unused.setToolTip(
            "Hide runtimes that are in use or still unknown, so only deletion candidates remain."
            if complete
            else "Run a complete scan first; until then no runtime can be proven unused."
        )

        scope_parts = []
        if drive_letters:
            scope_parts.append("scope " + " ".join(drive_letters))
        scope_parts.append("{} app(s)".format(len(self.apps)))
        if self.scan_state == "complete":
            scope_parts.append("scan complete")
        elif self.scan_state == "incomplete":
            scope_parts.append("scan incomplete - statuses unknown")
        else:
            scope_parts.append("no scan yet")
        if self._last_scan_at:
            scope_parts.append("last scan " + self._last_scan_at)
        scope_text = "  \u00b7  ".join(scope_parts)

        if candidates is None:
            hero_value = "\u2014"
            hero_caption = "Run a complete scan to find runtime versions that no app uses."
            hero_action = "Run a scan"
        elif candidates:
            hero_value = str(candidates)
            if candidates == 1:
                hero_caption = "runtime version is not used by any scanned app."
            else:
                hero_caption = "runtime versions are not used by any scanned app."
            hero_action = "Review candidates"
        else:
            hero_value = "0"
            hero_caption = "No unused runtime versions were found in the scanned apps."
            hero_action = "Review candidates"

        self.overview_page.set_summary(
            runtimes=len(self.runtimes),
            sdks=len(self.sdks),
            apps=len(self.apps),
            candidates=candidates if candidates is not None else "\u2014",
            restorable=restorable,
            scope_text=scope_text,
        )
        self.overview_page.set_hero(hero_value, hero_caption)
        self.overview_page.set_primary_label(hero_action)
        self.overview_page.set_recent(self.deleted_entries)

    # -- filtering -----------------------------------------------------------

    def _apply_app_filter(self, text):
        needle = (text or "").strip().lower()
        visible = 0
        for row in range(self.apps_table.rowCount()):
            if not needle:
                self.apps_table.setRowHidden(row, False)
                visible += 1
                continue
            haystack = " ".join(
                (self.apps_table.item(row, col).text() if self.apps_table.item(row, col) else "")
                for col in range(self.apps_table.columnCount())
            ).lower()
            show = needle in haystack
            self.apps_table.setRowHidden(row, not show)
            if show:
                visible += 1
        self._update_kpis()
        self._sync_empty_states()
        if needle:
            self._status("Filter '{}': showing {} of {} detected apps.".format(text, visible, len(self.apps)))

    # -- row helpers ---------------------------------------------------------

    def _row_source_index(self, table, row):
        for col in (1, 0):
            item = table.item(row, col)
            if item is not None:
                data = item.data(USER_ROLE)
                if isinstance(data, int):
                    return data
        return row

    def _target_source_indices(self, table):
        checked = []
        for row in range(table.rowCount()):
            if table.isRowHidden(row):
                continue
            item = table.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                index = self._row_source_index(table, row)
                if index >= 0:
                    checked.append(index)
        if checked:
            return checked
        selected_rows = sorted({
            index.row()
            for index in table.selectionModel().selectedIndexes()
            if not table.isRowHidden(index.row())
        })
        selected = [self._row_source_index(table, row) for row in selected_rows]
        selected = [index for index in selected if index >= 0]
        if selected:
            return selected
        current = table.currentRow()
        if current < 0 or table.isRowHidden(current):
            return []
        index = self._row_source_index(table, current)
        return [index] if index >= 0 else []

    def _open_path(self, path):
        if not path:
            self._status("This item has no known folder path.")
            QMessageBox.information(self, "No folder", "This item has no known folder path.")
            return
        if not os.path.exists(path):
            self._status("Folder no longer exists: " + path)
            QMessageBox.warning(self, "Not found", "Folder no longer exists:\n" + path)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self._status("Opened " + path + " in Explorer.")

    def _explore_runtime_row(self, row):
        self._open_path(self.runtimes[self._row_source_index(self.runtime_table, row)].path)

    def _explore_sdk_row(self, row):
        self._open_path(self.sdks[self._row_source_index(self.sdk_table, row)].path)

    def _explore_app_row(self, row):
        self._open_path(self.apps[self._row_source_index(self.apps_table, row)].folder)

    def _explore_ignored_row(self, row):
        self._open_path(self.ignored[self._row_source_index(self.ignored_table, row)].path)

    def explore_selected_runtime(self):
        indices = self._target_source_indices(self.runtime_table)
        if indices:
            self._open_path(self.runtimes[indices[0]].path)

    def explore_selected_sdk(self):
        indices = self._target_source_indices(self.sdk_table)
        if indices:
            self._open_path(self.sdks[indices[0]].path)

    def explore_selected_app(self):
        indices = self._target_source_indices(self.apps_table)
        if indices:
            self._open_path(self.apps[indices[0]].folder)

    def explore_selected_ignored(self):
        indices = self._target_source_indices(self.ignored_table)
        if indices:
            self._open_path(self.ignored[indices[0]].path)

    def _deleted_path(self, entry):
        staged = str(entry.get("staged_path") or "")
        if staged and os.path.exists(staged):
            return staged
        return str(entry.get("original_path") or "")

    def _explore_deleted_row(self, row):
        idx = self._row_source_index(self.deleted_table, row)
        if 0 <= idx < len(self.deleted_entries):
            self._open_path(self._deleted_path(self.deleted_entries[idx]))

    def explore_selected_deleted(self):
        indices = self._target_source_indices(self.deleted_table)
        if indices:
            idx = indices[0]
            if 0 <= idx < len(self.deleted_entries):
                self._open_path(self._deleted_path(self.deleted_entries[idx]))

    def restore_selected_deleted(self):
        indices = self._target_source_indices(self.deleted_table)
        if not indices:
            self._status("Nothing selected to restore.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select a history row first.")
            return
        restored = 0
        skipped = 0
        failures = []
        for idx in sorted(set(indices)):
            if idx < 0 or idx >= len(self.deleted_entries):
                continue
            entry = self.deleted_entries[idx]
            if entry.get("action") != "moved" or entry.get("status") == "restored":
                skipped += 1
                continue
            ok, message = restore_moved_entry(entry)
            if ok:
                restored += 1
                changes = {
                    "status": "restored",
                    "restored_at": datetime.now(timezone.utc).isoformat(),
                    "note": message,
                }
                entry_id = entry.get("id")
                if any(existing.get("id") == entry_id for existing in self.history):
                    update_history_entry(entry_id, **changes)
                else:
                    # The entry came from a staging manifest only; record it as restored.
                    recorded = dict(entry)
                    recorded.update(changes)
                    add_history_entry(recorded)
            else:
                failures.append(message)
        self.reload_history()
        self.refresh_installed()
        parts = ["Restored {} item(s).".format(restored)]
        if skipped:
            parts.append(
                "Skipped {} item(s) that were permanently deleted or already restored.".format(skipped)
            )
        if failures:
            parts.append(
                "{} item(s) could not be restored:\n{}".format(len(failures), "\n".join(failures))
            )
        text = "\n\n".join(parts)
        self._status(text.replace("\n", " "))
        QMessageBox.information(self, "Restore finished", text)

    # -- context menu / ignore ------------------------------------------------

    def _show_context_menu(self, table, pos, kind):
        row = table.rowAt(pos.y())
        if row >= 0:
            table.clearSelection()
            table.selectRow(row)
            table.setCurrentCell(row, 1)
        menu = QMenu(self)
        details_action = menu.addAction("Details...")
        menu.addSeparator()
        explore_action = menu.addAction("Explore folder")
        copy_action = menu.addAction("Copy path")
        menu.addSeparator()
        if kind == "ignored":
            restore_action = menu.addAction("Restore from exclusions")
            ignore_action = None
        elif kind == "deleted":
            restore_action = menu.addAction("Restore selected")
            ignore_action = None
        else:
            restore_action = None
            ignore_action = menu.addAction("Ignore from future searches")
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == details_action:
            indices = self._target_source_indices(table)
            if indices:
                self._open_item_detail(kind, indices[0])
        elif chosen == explore_action:
            self._explore_from_table(table, kind)
        elif chosen == copy_action:
            path = self._path_from_table(table, kind)
            if path:
                QApplication.clipboard().setText(path)
                self._status("Copied path: " + path)
        elif restore_action is not None and chosen == restore_action:
            if kind == "deleted":
                self.restore_selected_deleted()
            else:
                self.restore_selected_ignored()
        elif ignore_action is not None and chosen == ignore_action:
            self.ignore_selected(table, kind)

    def _explore_from_table(self, table, kind):
        indices = self._target_source_indices(table)
        if not indices:
            return
        idx = indices[0]
        if kind == "runtime":
            self._open_path(self.runtimes[idx].path)
        elif kind == "sdk":
            self._open_path(self.sdks[idx].path)
        elif kind == "app":
            self._open_path(self.apps[idx].folder)
        elif kind == "ignored":
            self._open_path(self.ignored[idx].path)
        elif kind == "deleted":
            if 0 <= idx < len(self.deleted_entries):
                self._open_path(self._deleted_path(self.deleted_entries[idx]))

    def _path_from_table(self, table, kind):
        indices = self._target_source_indices(table)
        if not indices:
            return ""
        idx = indices[0]
        if kind == "runtime":
            return self.runtimes[idx].path
        if kind == "sdk":
            return self.sdks[idx].path
        if kind == "app":
            return self.apps[idx].folder
        if kind == "ignored":
            return self.ignored[idx].path
        if kind == "deleted":
            if 0 <= idx < len(self.deleted_entries):
                return self._deleted_path(self.deleted_entries[idx])
            return ""
        return ""

    def _app_snapshot(self, app):
        return {
            "folder": app.folder,
            "name": app.name,
            "tfm": app.tfm,
            "detection": app.detection,
            "executable_path": app.executable_path,
            "runtimeconfig_path": app.runtimeconfig_path,
            "deps_path": app.deps_path,
            "requirements": [
                {"framework": r.framework, "version": r.version, "roll_forward": r.roll_forward}
                for r in app.requirements
            ],
        }

    def _app_from_snapshot(self, snap):
        requirements = [
            AppRequirement(str(r.get("framework") or ""), str(r.get("version") or ""), str(r.get("roll_forward") or "Minor"))
            for r in (snap.get("requirements") or [])
        ]
        return DotNetApp(
            folder=str(snap.get("folder") or ""),
            name=str(snap.get("name") or ""),
            requirements=requirements,
            tfm=str(snap.get("tfm") or ""),
            detection=str(snap.get("detection") or ""),
            executable_path=str(snap.get("executable_path") or ""),
            runtimeconfig_path=str(snap.get("runtimeconfig_path") or ""),
            deps_path=str(snap.get("deps_path") or ""),
        )

    @staticmethod
    def _inside_ignored(path, folders):
        if not path:
            return False
        target = os.path.normpath(os.path.abspath(path)).lower()
        for folder in folders:
            if target == folder or target.startswith(folder.rstrip("\\/") + os.sep.lower()):
                return True
        return False

    def add_folders_to_ignore(self):
        picker = FolderPickerDialog(self, os.path.expanduser("~"))
        if picker.exec() != QDialog.DialogCode.Accepted:
            return
        folders = []
        skipped_roots = []
        for path in picker.selected_folders():
            normalised = os.path.normpath(os.path.abspath(path))
            if not os.path.isdir(normalised):
                continue
            _drive, tail = os.path.splitdrive(normalised)
            if not tail.strip("\\/"):
                skipped_roots.append(normalised)
                continue
            if normalised not in folders:
                folders.append(normalised)
        added = 0
        for folder in folders:
            name = os.path.basename(folder.rstrip("\\/")) or folder
            item = IgnoredItem(kind="folder", key=folder, name=name, path=folder)
            _items, was_added = add_ignored(item)
            added += 1 if was_added else 0
        self.ignored = load_ignored()
        hidden = ignored_app_folders(self.ignored)
        remaining = [a for a in self.apps if not self._inside_ignored(a.folder, hidden)]
        if len(remaining) != len(self.apps):
            self.apps = remaining
            self.usage = analyse(self.apps, self.runtimes)
            self._populate_apps()
            self._populate_runtimes()
            self._populate_sdks()
        self._populate_ignored()
        self._update_kpis()
        message = "Added {} folder(s) to ignore. They are shown first under Settings > Exclusions and skipped in future scans.".format(added)
        if skipped_roots:
            message += " Drive roots cannot be ignored."
            QMessageBox.warning(
                self,
                "Drive roots not added",
                "The whole drive cannot be ignored:\n" + "\n".join(skipped_roots),
            )
        self._status(message)

    def ignore_selected(self, table, kind):
        indices = self._target_source_indices(table)
        if not indices:
            self._status("Nothing selected to ignore. Tick a checkbox or select a row first.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select a row first.")
            return
        added = 0
        if kind == "app":
            folders = {os.path.normpath(a.folder).lower() for a in self.apps}
            for idx in sorted(set(indices)):
                if idx >= len(self.apps):
                    continue
                app = self.apps[idx]
                item = IgnoredItem(
                    kind="app",
                    key=os.path.normpath(app.folder),
                    name=app.name,
                    path=app.folder,
                    framework=app.requirements[0].framework if app.requirements else "",
                    version=app.requirements[0].version if app.requirements else "",
                    app_snapshot=self._app_snapshot(app),
                )
                _items, was_added = add_ignored(item)
                added += 1 if was_added else 0
                folders.discard(os.path.normpath(app.folder).lower())
            self.ignored = load_ignored()
            self.apps = [a for a in self.apps if os.path.normpath(a.folder).lower() in folders]
            self.usage = analyse(self.apps, self.runtimes)
            self._populate_apps()
            self._populate_runtimes()
            self._populate_sdks()
        elif kind == "runtime":
            for idx in sorted(set(indices)):
                if idx >= len(self.runtimes):
                    continue
                runtime = self.runtimes[idx]
                item = IgnoredItem(
                    kind="runtime",
                    key="{}|{}".format(runtime.framework, runtime.version),
                    name=runtime.framework,
                    path=runtime.path,
                    framework=runtime.framework,
                    version=runtime.version,
                )
                _items, was_added = add_ignored(item)
                added += 1 if was_added else 0
            self.ignored = load_ignored()
            self.refresh_installed()
        elif kind == "sdk":
            for idx in sorted(set(indices)):
                if idx >= len(self.sdks):
                    continue
                sdk = self.sdks[idx]
                item = IgnoredItem(
                    kind="sdk",
                    key=sdk.version,
                    name="SDK " + sdk.version,
                    path=sdk.path,
                    framework="",
                    version=sdk.version,
                )
                _items, was_added = add_ignored(item)
                added += 1 if was_added else 0
            self.ignored = load_ignored()
            self.refresh_installed()
        self._populate_ignored()
        self._update_kpis()
        message = "Ignored {} item(s). See Settings > Exclusions ({} stored at {}).".format(
            added, len(self.ignored), default_ignored_path()
        )
        self._status(message)

    def restore_selected_ignored(self):
        indices = self._target_source_indices(self.ignored_table)
        if not indices:
            self._status("Nothing selected to restore.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select an ignored row first.")
            return
        targets = [self.ignored[i] for i in sorted(set(indices)) if i < len(self.ignored)]
        needs_refresh = False
        restored_apps = 0
        for item in targets:
            remove_ignored(item.kind, item.key)
            if item.kind == "app" and item.app_snapshot:
                restored = self._app_from_snapshot(item.app_snapshot)
                if restored.folder and all(
                    os.path.normpath(a.folder).lower() != os.path.normpath(restored.folder).lower()
                    for a in self.apps
                ):
                    self.apps.append(restored)
                    restored_apps += 1
            elif item.kind in ("runtime", "sdk"):
                needs_refresh = True
        self.ignored = load_ignored()
        if needs_refresh:
            self.refresh_installed()
        else:
            self.usage = analyse(self.apps, self.runtimes)
            self._populate_apps()
            self._populate_runtimes()
            self._populate_sdks()
            self._populate_ignored()
            self._update_kpis()
        self._status("Restored {} ignored item(s).".format(len(targets)))

    # -- scan dialog / worker --------------------------------------------------

    def load_previous_results(self):
        data = load_results()
        if not data or not data.get("apps"):
            self._status("No previous scan results were found.")
            QMessageBox.information(
                self,
                "No previous results",
                "No previous scan results were found yet. Run a drive scan first; the results are saved automatically.",
            )
            return
        scanned_at = str(data.get("scanned_at") or "").replace("T", " ")[:19] or "an earlier time"
        roots = ", ".join(data.get("roots") or []) or "unknown drives"
        answer = QMessageBox.question(
            self,
            "Load previous results",
            "These results are from the scan on {} of {}.\n\n"
            "Apps may have been upgraded, moved, or uninstalled since then, and those changes "
            "will NOT be reflected. Load the previous results anyway?".format(scanned_at, roots),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self._status("Loading previous results cancelled.")
            return
        snapshots = data.get("apps") or []
        missing = []
        apps = []
        for snap in snapshots:
            folder = str(snap.get("folder") or "")
            present = bool(folder) and os.path.isdir(folder)
            if present:
                markers = [
                    str(snap.get(key) or "")
                    for key in ("executable_path", "runtimeconfig_path", "deps_path")
                ]
                markers = [marker for marker in markers if marker]
                if markers and not any(os.path.exists(marker) for marker in markers):
                    present = False
            if not present:
                missing.append(str(snap.get("name") or folder or "unknown app"))
                continue
            apps.append(self._app_from_snapshot(snap))
        if missing:
            shown = "\n".join(missing[:20])
            if len(missing) > 20:
                shown += "\n... and {} more".format(len(missing) - 20)
            QMessageBox.warning(
                self,
                "Some items are missing",
                "{} of {} app folder(s) from the previous scan are no longer present on disk:\n\n"
                "{}\n\nThey will be omitted from the loaded results.".format(
                    len(missing), len(snapshots), shown
                ),
            )
        self.apps = apps
        self.last_roots = list(data.get("roots") or [])
        self._last_scan_at = scanned_at
        self.scan_state = data.get("scan_state") or "complete"
        if self.scan_state not in ("complete", "incomplete"):
            self.scan_state = "complete"
        self.usage = analyse(self.apps, self.runtimes)
        self._populate_runtimes()
        self._populate_sdks()
        self._populate_apps()
        self._update_kpis()
        self._apply_runtime_filter(self.installed_page.only_unused_check.isChecked())
        text = "Loaded previous results from {}: {} app(s).".format(scanned_at, len(apps))
        if missing:
            text += " {} app folder(s) were missing and omitted.".format(len(missing))
        self._status(text)
        # Same landing spot as a finished scan: show the list that was loaded.
        self.shell.show_page("apps")

    def _open_scan_dialog(self):
        if self.scan_dialog is None:
            self.scan_dialog = ScanDialog(self, self.drives)
            self.scan_dialog.start_requested.connect(self._start_scan_from_dialog)
            self.scan_dialog.cancel_requested.connect(self._cancel_scan)
        defaults = getattr(
            self, "_scan_defaults", {"skip_windows": True, "probe_single_file": True}
        )
        self.scan_dialog.skip_windows_check.setChecked(defaults["skip_windows"])
        self.scan_dialog.probe_check.setChecked(defaults["probe_single_file"])
        self.scan_dialog.set_ignored_folders(ignored_app_folders(self.ignored))
        self.scan_dialog.set_staging_folders(
            [self._staging_dir, DEFAULT_STAGING_DIR] if self._staging_dir != DEFAULT_STAGING_DIR
            else [DEFAULT_STAGING_DIR]
        )
        self.scan_dialog.reset_for_open()
        self.scan_dialog.show()
        self.scan_dialog.raise_()
        self.scan_dialog.activateWindow()

    def _start_scan_from_dialog(self):
        dialog = self.scan_dialog
        roots = dialog.selected_roots()
        if not roots:
            dialog.status_label.setText("Tick at least one fixed drive to scan.")
            self._status("No drives selected for scanning.")
            return
        self.last_roots = roots
        expected_total = 0
        previous = load_results()
        if (
            previous
            and previous.get("scan_state") == "complete"
            and int(previous.get("folders_scanned") or 0) > 0
            and sorted(previous.get("roots") or []) == sorted(roots)
        ):
            # Reuse the last scan's folder count so repeat scans skip the counting pass.
            expected_total = int(previous.get("folders_scanned") or 0)
        self._scan_folders = 0
        self._set_scan_progress(True, total=None)
        self.scan_button.setEnabled(False)
        self.overview_page.review_button.setEnabled(False)
        dialog.set_scanning(True, "Scanning " + ", ".join(roots) + " ...")
        self._status("Scanning " + ", ".join(roots) + " ...")
        self.thread = QThread(self)
        self.worker = ScanWorker(roots, dialog.scan_options(), expected_total=expected_total)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.counting.connect(self._on_scan_counting)
        self.worker.counted.connect(self._on_scan_counted)
        self.worker.progress.connect(self._on_scan_progress)
        self.worker.finished.connect(self._on_scan_finished)
        self.worker.failed.connect(self._on_scan_failed)
        self.thread.start()

    def _cancel_scan(self):
        self._scan_cancel_button.setEnabled(False)
        if self.worker is not None:
            self.worker.stop()
        if self.scan_dialog is not None:
            self.scan_dialog.status_label.setText("Cancelling scan...")
        self._status("Cancelling scan...")

    def _on_scan_counting(self, count):
        if self.scan_dialog is not None:
            self.scan_dialog.set_counting(count)
        self._set_scan_progress(True, total=None)
        self._status("Preparing scan - counting folders... ({:,})".format(count))

    def _on_scan_counted(self, total):
        if self.scan_dialog is not None:
            self.scan_dialog.set_total_folders(total)
        self._set_scan_progress(True, value=0, total=total)
        self._status("Scanning {:,} folder(s)...".format(total))

    def _on_scan_progress(self, message, folders):
        self._scan_folders = folders
        if self.scan_dialog is not None:
            self.scan_dialog.set_progress(message, folders)
        total = getattr(self.scan_dialog, "_total_folders", 0) or None
        self._set_scan_progress(True, value=folders, total=total)
        self._status(message)

    def _cleanup_thread(self):
        self._set_scan_progress(False)
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait(5000)
            self.thread.deleteLater()
            self.thread = None
        self.worker = None
        self.scan_button.setEnabled(True)
        self.overview_page.review_button.setEnabled(True)

    def _end_scan_dialog(self, message, completed=False):
        if self.scan_dialog is not None:
            self.scan_dialog.reset_progress()
            self.scan_dialog.set_scanning(False, message, completed=completed)

    def _on_scan_finished(self, apps, cancelled):
        hidden_folders = ignored_app_folders(self.ignored)
        self.apps = [a for a in list(apps) if not self._inside_ignored(a.folder, hidden_folders)]
        self.scan_state = "incomplete" if cancelled else "complete"
        self.usage = analyse(self.apps, self.runtimes)
        try:
            save_results(
                [self._app_snapshot(app) for app in self.apps],
                self.last_roots,
                self.scan_state,
                folders_scanned=self._scan_folders,
            )
        except OSError:
            pass
        self._cleanup_thread()
        if cancelled:
            text = "Scan cancelled. {} app(s) found so far; statuses are Unknown because the scan is incomplete.".format(len(self.apps))
        else:
            text = "Scan complete. {} deployed .NET app(s) found.".format(len(self.apps))
        self._last_scan_at = datetime.now().strftime("%d %b %Y %H:%M")
        self._populate_runtimes()
        self._populate_sdks()
        self._populate_apps()
        self._sync_empty_states()
        self._update_kpis()
        self._apply_runtime_filter(self.installed_page.only_unused_check.isChecked())
        self._end_scan_dialog(text, completed=not cancelled)
        self._status(text)
        if cancelled:
            self.shell.show_banner(
                "scan",
                "warning",
                "Scan cancelled - results are partial",
                "{} app(s) found so far. Every runtime is marked Unknown, so deletion stays "
                "blocked until a complete scan.".format(len(self.apps)),
                [
                    ("Retry scan", self._open_scan_dialog, True),
                    ("Review apps", lambda: self.shell.show_page("apps")),
                ],
            )
            self.shell.show_page("apps")
        else:
            self.shell.hide_banner("scan")
            self.shell.show_page("apps")

    def _on_scan_failed(self, details):
        self._cleanup_thread()
        self._end_scan_dialog("Scan failed. See the error dialog for details.")
        self._status("Scan failed. See the error dialog for details.")
        self.shell.show_banner(
            "scan",
            "error",
            "Scan failed",
            "Nothing was changed. Retry the scan, or open Help > About for the project page.",
            [("Retry scan", self._open_scan_dialog, True)],
        )
        QMessageBox.critical(self, "Scan failed", details)

    # -- delete / safe delete ---------------------------------------------------

    def _runtime_targets(self):
        indices = self._target_source_indices(self.runtime_table)
        return [self.runtimes[i] for i in sorted(set(indices)) if i < len(self.runtimes)]

    def _sdk_targets(self):
        indices = self._target_source_indices(self.sdk_table)
        return [self.sdks[i] for i in sorted(set(indices)) if i < len(self.sdks)]

    def _check_runtime_targets(self, targets):
        if not targets:
            self._status("Nothing selected. Tick a checkbox or select a row first.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select a runtime row first.")
            return False
        if self.scan_state != "complete":
            self._status("Run a complete drive scan before deleting runtimes.")
            QMessageBox.warning(
                self,
                "Scan not complete",
                "Run a complete drive scan first. Until then Dotnet Scanner cannot prove a version is unused, so deletion is blocked.",
            )
            return False
        in_use = [t for t in targets if runtime_key(t.framework, t.version) in self.usage.used_keys]
        if in_use:
            names = "\n".join("{} {}".format(t.framework, t.version) for t in in_use)
            self._status("Cannot delete in-use runtime(s): " + "; ".join("{} {}".format(t.framework, t.version) for t in in_use))
            QMessageBox.warning(
                self,
                "In use - not safe",
                "These selected versions are resolved to by at least one scanned app:\n\n"
                + names
                + "\n\nIt is not safe to move or delete them from here. If you really need to "
                "remove one, delete it directly in Explorer, then press Refresh Versions.",
            )
            return False
        blocked = [t for t in targets if self._is_unmovable("runtime", t.framework, t.version)]
        if blocked:
            names = "\n".join("{} {}".format(t.framework, t.version) for t in blocked)
            self._status("Cannot move/delete unmovable runtime(s): " + "; ".join("{} {}".format(t.framework, t.version) for t in blocked))
            QMessageBox.warning(
                self,
                "Unmovable - not safe",
                "These items are marked unmovable because a previous move or delete failed (a file may be locked, or Windows denied access):\n\n"
                + names
                + "\n\nIt is not safe to move or delete them from here. You can delete them directly in Explorer, then press Refresh Versions.",
            )
            return False
        return True

    def _check_sdk_targets(self, targets):
        if not targets:
            self._status("Nothing selected. Tick a checkbox or select an SDK row first.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select an SDK row first.")
            return False
        blocked = [t for t in targets if self._is_unmovable("sdk", "", t.version)]
        if blocked:
            names = "\n".join("SDK " + t.version for t in blocked)
            self._status("Cannot move/delete unmovable SDK(s): " + "; ".join("SDK " + t.version for t in blocked))
            QMessageBox.warning(
                self,
                "Unmovable - not safe",
                "These items are marked unmovable because a previous move or delete failed (a file may be locked, or Windows denied access):\n\n"
                + names
                + "\n\nIt is not safe to move or delete them from here. You can delete them directly in Explorer, then press Refresh Versions.",
            )
            return False
        return True

    def delete_selected_runtimes(self):
        targets = self._runtime_targets()
        if not self._check_runtime_targets(targets):
            return
        items = [("{} {}".format(t.framework, t.version), t.path) for t in targets]
        warning = (
            "No scanned app resolves to these exact versions, so apps that need that framework "
            "will roll forward to the lowest remaining compatible version. "
            "Deleting under Program Files needs Administrator rights."
        )
        dialog = DeletePreviewDialog(self, "Preview deletion", items, warning)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        results = []
        for target in targets:
            size = folder_size(target.path)
            ok, message = delete_version(target.path, "runtime", target.framework, target.version)
            results.append(("OK: " if ok else "FAILED: ") + message)
            if ok:
                add_history_entry(
                    new_entry(
                        "deleted", "runtime", target.framework, target.version,
                        "{} {}".format(target.framework, target.version), target.path,
                        size_bytes=size, status="deleted",
                    )
                )
            elif os.path.isdir(target.path):
                self._mark_unmovable("runtime", target.framework, target.version)
        self.reload_history()
        self._status("Deletion finished. " + results[0] if results else "Deletion finished.")
        QMessageBox.information(self, "Deletion finished", "\n".join(results))
        self.refresh_installed()

    def safe_delete_selected_runtimes(self):
        targets = self._runtime_targets()
        if not self._check_runtime_targets(targets):
            return
        items = [("{} {}".format(t.framework, t.version), t.path) for t in targets]
        warning = (
            "Safe delete moves (does not delete) these unused runtime folders into a staging "
            "folder you choose, so you can test that nothing breaks and restore or delete them later."
        )
        self._run_safe_delete("runtime", [(t.framework, t.version, t.path) for t in targets], items, warning)

    def delete_selected_sdks(self):
        targets = self._sdk_targets()
        if not self._check_sdk_targets(targets):
            return
        items = [("SDK " + t.version, t.path) for t in targets]
        warning = (
            "WARNING: a deployed-app scan cannot tell whether an SDK is in use, because apps do "
            "not need an SDK at runtime. Only delete an SDK if you no longer build .NET projects "
            "with it. Deleting under Program Files needs Administrator rights."
        )
        dialog = DeletePreviewDialog(self, "Preview SDK deletion", items, warning)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        results = []
        for target in targets:
            size = folder_size(target.path)
            ok, message = delete_version(target.path, "sdk", None, target.version)
            results.append(("OK: " if ok else "FAILED: ") + message)
            if ok:
                add_history_entry(
                    new_entry(
                        "deleted", "sdk", "", target.version, "SDK " + target.version,
                        target.path, size_bytes=size, status="deleted",
                    )
                )
            elif os.path.isdir(target.path):
                self._mark_unmovable("sdk", "", target.version)
        self.reload_history()
        self._status("SDK deletion finished. " + results[0] if results else "SDK deletion finished.")
        QMessageBox.information(self, "Deletion finished", "\n".join(results))
        self.refresh_installed()

    def safe_delete_selected_sdks(self):
        targets = self._sdk_targets()
        if not self._check_sdk_targets(targets):
            return
        items = [("SDK " + t.version, t.path) for t in targets]
        warning = (
            "Safe delete moves (does not delete) these SDK folders into a staging folder you choose. "
            "Note a deployed-app scan cannot prove an SDK is unused - only stage SDKs you no longer "
            "build .NET projects with."
        )
        self._run_safe_delete("sdk", [(None, t.version, t.path) for t in targets], items, warning)

    def _run_safe_delete(self, kind, targets, items, warning):
        dialog = SafeDeleteDialog(self, items, warning, self._staging_dir)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        staging = dialog.staging_path()
        if not staging:
            self._status("Safe delete cancelled: no staging folder selected.")
            QMessageBox.warning(self, "No staging folder", "Choose a staging folder to move the items into.")
            return
        try:
            self._staging_dir = set_staging_dir(staging)
        except OSError:
            self._staging_dir = staging
        results = []
        moved = 0
        for framework, version, path in targets:
            ok, message, entry, unmovable = move_version(path, kind, framework, version, staging)
            if entry:
                add_history_entry(entry)
            if ok:
                moved += 1
            elif unmovable and os.path.isdir(path):
                self._mark_unmovable(kind, framework, version)
            results.append(("OK: " if ok else "FAILED: ") + message)
        manifest = os.path.join(staging, "dotnet-scanner-manifest.json")
        summary = "Safe delete finished: moved {} item(s) to {}. Manifest: {}".format(moved, staging, manifest)
        self.reload_history()
        self._status(summary)
        QMessageBox.information(self, "Safe delete finished", summary + "\n\n" + "\n".join(results))
        self.refresh_installed()

    # -- export -------------------------------------------------------------------

    def _build_report(self):
        apps_data = []
        for index, app in enumerate(self.apps):
            resolutions = self.usage.resolutions[index] if index < len(self.usage.resolutions) else []
            reqs = []
            for pos, req in enumerate(app.requirements):
                resolved = resolutions[pos][1] if pos < len(resolutions) else None
                if self.scan_state == "none":
                    status = "Not resolved (no scan yet)"
                elif resolved:
                    status = "Resolved to " + str(resolved)
                else:
                    status = "Missing runtime"
                reqs.append(
                    {
                        "framework": req.framework,
                        "requested_version": req.version,
                        "roll_forward": req.roll_forward,
                        "resolved_version": resolved,
                        "status": status,
                    }
                )
            apps_data.append(
                {
                    "name": app.name,
                    "folder": app.folder,
                    "executable": app.executable_path,
                    "tfm": app.tfm,
                    "detection": app.detection,
                    "runtimeconfig": app.runtimeconfig_path,
                    "deps": app.deps_path,
                    "requirements": reqs,
                }
            )
        runtimes_data = []
        for runtime in self.runtimes:
            _status, used_by, _colour = self._runtime_status(runtime)
            runtimes_data.append(
                {
                    "framework": runtime.framework,
                    "version": runtime.version,
                    "status": self._runtime_status_text(runtime),
                    "used_by": used_by,
                    "path": runtime.path,
                    "source": runtime.source,
                }
            )
        sdks_data = []
        for sdk in self.sdks:
            sdks_data.append(
                {
                    "version": sdk.version,
                    "band": sdk.band,
                    "apps_targeting_band": "" if self.scan_state == "none" else apps_targeting_band(sdk.version, self.apps),
                    "status": "Unknown - deployed-app scan cannot tell SDK usage",
                    "path": sdk.path,
                    "source": sdk.source,
                }
            )
        ignored_data = [
            {
                "kind": item.kind,
                "name": item.name,
                "framework": item.framework,
                "version": item.version,
                "path": item.path,
                "ignored_at": item.ignored_at,
            }
            for item in self.ignored
        ]
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "scan_state": self.scan_state,
            "drives_scanned": list(self.last_roots),
            "apps": apps_data,
            "runtimes": runtimes_data,
            "sdks": sdks_data,
            "ignored": ignored_data,
        }

    def _runtime_status_text(self, runtime):
        return self._runtime_status(runtime)[0]

    def export_csv(self):
        path, _filter = QFileDialog.getSaveFileName(self, "Export report (CSV)", "dotnet-scanner-report.csv", "CSV files (*.csv)")
        if not path:
            self._status("CSV export cancelled.")
            return
        try:
            write_csv_report(self._build_report(), path)
        except OSError as exc:
            self._status("CSV export failed: " + str(exc))
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        self._status("Exported CSV report to " + path)

    def export_json(self):
        path, _filter = QFileDialog.getSaveFileName(self, "Export report (JSON)", "dotnet-scanner-report.json", "JSON files (*.json)")
        if not path:
            self._status("JSON export cancelled.")
            return
        try:
            write_json_report(self._build_report(), path)
        except OSError as exc:
            self._status("JSON export failed: " + str(exc))
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        self._status("Exported JSON report to " + path)

    def closeEvent(self, event):
        if self.worker is not None:
            self.worker.stop()
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait(5000)
        super().closeEvent(event)


def main(argv=None):
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("Dotnet Scanner")
    logo = load_logo_pixmap(256)
    if not logo.isNull():
        app.setWindowIcon(QIcon(logo))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
