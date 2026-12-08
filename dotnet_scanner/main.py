"""PySide6 desktop UI for Dotnet Scanner."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import traceback
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QThread, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # pragma: no cover
    QSvgRenderer = None

from .analysis import UsageInfo, analyse, apps_targeting_band
from .deletion import delete_version, folder_size, move_version
from .exporter import write_csv_report, write_json_report
from .ignored import add_ignored, default_ignored_path, ignored_app_folders, load_ignored, remove_ignored
from .installed import enumerate_installed
from .models import AppRequirement, DotNetApp, IgnoredItem
from .scanner import ScanOptions, enumerate_fixed_drives, scan_paths
from .versions import runtime_key

GREEN = QColor("#1a7f37")
RED = QColor("#b42318")
ORANGE = QColor("#b54708")
GREY = QColor("#667085")
USER_ROLE = Qt.ItemDataRole.UserRole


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
    finished = Signal(list, bool)
    failed = Signal(str)

    def __init__(self, roots, options):
        super().__init__()
        self.roots = roots
        self.options = options
        self.cancel_event = threading.Event()

    def stop(self):
        self.cancel_event.set()

    @Slot()
    def run(self):
        try:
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
    def __init__(self, parent, title, items, warning_text, action="Delete"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        warning = QLabel(warning_text)
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.list_widget = QListWidget()
        total = 0
        for label, path in items:
            size = folder_size(path) if path and os.path.isdir(path) else 0
            total += size
            self.list_widget.addItem(label + "\n" + path + "  (" + format_bytes(size) + ")")
        layout.addWidget(self.list_widget)
        self.total_label = QLabel("Total size: " + format_bytes(total))
        layout.addWidget(self.total_label)
        self.confirm_check = QCheckBox(
            "I understand these version folders will be permanently deleted."
        )
        layout.addWidget(self.confirm_check)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_button.setText(action)
        ok_button.setEnabled(False)
        self.confirm_check.toggled.connect(lambda checked: ok_button.setEnabled(checked))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)


class SafeDeleteDialog(QDialog):
    """Preview for the safe-delete (move to staging folder) action."""

    def __init__(self, parent, items, warning_text, default_dir):
        super().__init__(parent)
        self.setWindowTitle("Safe delete - move to staging folder")
        self.setModal(True)
        self.resize(740, 460)
        layout = QVBoxLayout(self)
        warning = QLabel(warning_text)
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.list_widget = QListWidget()
        total = 0
        for label, path in items:
            size = folder_size(path) if path and os.path.isdir(path) else 0
            total += size
            self.list_widget.addItem(label + "\n" + path + "  (" + format_bytes(size) + ")")
        layout.addWidget(self.list_widget)
        self.total_label = QLabel("Total size: " + format_bytes(total))
        layout.addWidget(self.total_label)
        picker_row = QHBoxLayout()
        picker_row.addWidget(QLabel("Move to staging folder:"))
        self.path_edit = QLineEdit(default_dir)
        picker_row.addWidget(self.path_edit, 1)
        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self._browse)
        picker_row.addWidget(browse_button)
        layout.addLayout(picker_row)
        note = QLabel(
            "Nothing is deleted. Each folder is moved into the staging folder and a record "
            "(original path, staged path, date/time, size) is appended to "
            "dotnet-scanner-manifest.json inside that folder, so you can inspect and delete "
            "the staged folders yourself later."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.confirm_check = QCheckBox(
            "I understand these version folders will be moved out of the dotnet install folder."
        )
        layout.addWidget(self.confirm_check)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.move_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.move_button.setText("Move to staging")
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


class ScanDialog(QDialog):
    """Drives + options + progress. Start begins a scan, Cancel stops it."""

    start_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent, drives):
        super().__init__(parent)
        self.setWindowTitle("Scan drives")
        self.setModal(False)
        self.resize(560, 420)
        self.scanning = False
        self._ignored_folders = set()
        layout = QVBoxLayout(self)

        drives_group = QGroupBox("Fixed drives to scan")
        drives_layout = QVBoxLayout(drives_group)
        self.drive_checks = {}
        if not drives:
            drives_layout.addWidget(QLabel("No fixed drives detected."))
        for drive in drives:
            text = drive.root
            if drive.total_bytes:
                text += "  ({} free of {})".format(format_bytes(drive.free_bytes), format_bytes(drive.total_bytes))
            check = QCheckBox(text)
            check.setChecked(True)
            self.drive_checks[drive.root] = check
            drives_layout.addWidget(check)
        layout.addWidget(drives_group)

        self.skip_windows_check = QCheckBox("Skip the Windows folder (much faster)")
        self.skip_windows_check.setChecked(True)
        layout.addWidget(self.skip_windows_check)
        self.probe_check = QCheckBox("Also probe standalone .exe files for single-file .NET apps (slower)")
        self.probe_check.setChecked(True)
        layout.addWidget(self.probe_check)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("")
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Choose drives and options, then press Start scan.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Start scan")
        self.start_button.clicked.connect(self.start_requested.emit)
        buttons.addWidget(self.start_button)
        self.cancel_button = QPushButton("Cancel scan")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self._close_clicked)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    def set_ignored_folders(self, folders):
        self._ignored_folders = set(folders or set())

    def selected_roots(self):
        return [root for root, check in self.drive_checks.items() if check.isChecked()]

    def scan_options(self):
        return ScanOptions(
            skip_windows=self.skip_windows_check.isChecked(),
            probe_single_file=self.probe_check.isChecked(),
            ignored_folders=set(self._ignored_folders),
        )

    def set_scanning(self, scanning, message=None):
        self.scanning = scanning
        self.start_button.setEnabled(not scanning)
        self.cancel_button.setEnabled(scanning)
        if message:
            self.status_label.setText(message)

    def set_progress(self, message, folders):
        # Indeterminate bar; show only the numeric folder count as its text.
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFormat("{:,} folders scanned".format(folders))
        self.status_label.setText(message)

    def reset_progress(self):
        # Back to the original state: empty bar, no text (never "0%").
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
        self.resize(1220, 780)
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
        self._populating = False
        self._staging_dir = os.path.join(tempfile.gettempdir(), "DotnetScannerStaging")
        self._all_tables = []
        self.scan_dialog = None
        self._build_ui()
        self.refresh_installed()

    # -- UI construction -----------------------------------------------------

    def _status(self, message):
        self.statusBar().showMessage(message)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)

        header = QHBoxLayout()
        self.logo_label = QLabel()
        logo_pixmap = load_logo_pixmap(44)
        if not logo_pixmap.isNull():
            self.logo_label.setPixmap(logo_pixmap)
        self.logo_label.setFixedSize(48, 48)
        header.addWidget(self.logo_label)
        titles = QVBoxLayout()
        title_label = QLabel("Dotnet Scanner")
        title_font = title_label.font()
        title_font.setBold(True)
        title_font.setPointSize(16)
        title_label.setFont(title_font)
        titles.addWidget(title_label)
        subtitle = QLabel("Find deployed .NET apps, see which versions they use, clean up unused ones.")
        subtitle.setStyleSheet("color: #667085;")
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.sortable_check = QCheckBox("Sortable columns")
        self.sortable_check.setChecked(True)
        self.sortable_check.setToolTip("Toggle column sorting on all tables. Columns are always resizable by dragging their borders.")
        self.sortable_check.toggled.connect(self._apply_sortable)
        header.addWidget(self.sortable_check)
        refresh_button = QPushButton("Refresh installed versions")
        refresh_button.clicked.connect(lambda: self.refresh_installed())
        header.addWidget(refresh_button)
        root_layout.addLayout(header)

        toolbar = QHBoxLayout()
        self.scan_button = QPushButton("Scan drives  \u25bc")
        self.scan_button.setMinimumHeight(48)
        self.scan_button.setMinimumWidth(210)
        self.scan_button.setStyleSheet(
            "QPushButton { font-size: 15px; font-weight: 600; padding: 10px 22px; border-radius: 8px; }"
        )
        self.scan_button.setToolTip("Open the scan dialog: pick drives and options, then start the scan.")
        self.scan_button.clicked.connect(self._open_scan_dialog)
        toolbar.addWidget(self.scan_button)
        hint = QLabel("Opens scan options, drives and progress in a dialog.")
        hint.setStyleSheet("color: #667085;")
        toolbar.addWidget(hint)
        toolbar.addStretch(1)
        root_layout.addLayout(toolbar)

        self.chips_layout = QHBoxLayout()
        self.chips_layout.addStretch(1)
        root_layout.addLayout(self.chips_layout)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_installed_tab(), "Installed versions")
        self.tabs.addTab(self._build_apps_tab(), "Detected apps")
        self.tabs.addTab(self._build_ignored_tab(), "Ignored Items")
        root_layout.addWidget(self.tabs, 1)

        self.setStyleSheet(
            "QTableWidget::item:selected { background-color: #c7d2fe; color: #111827; }"
        )
        self._status("Ready. Installed versions are loading automatically.")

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

    def _apply_sortable(self, checked):
        for table in self._all_tables:
            table.setSortingEnabled(checked)
            if checked:
                col, order = getattr(table, "_sort_state", (1, Qt.SortOrder.AscendingOrder))
                table.sortItems(col, order)
        self._status("Column sorting " + ("enabled (click a column header)" if checked else "disabled") + ".")

    def _finish_populate(self, table):
        self._populating = False
        if self.sortable_check.isChecked():
            table.setSortingEnabled(True)
            col, order = getattr(table, "_sort_state", table._default_sort)
            table.sortItems(col, order)
            table.setSortingEnabled(True)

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

    def _build_installed_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        runtime_group = QGroupBox("Installed runtimes")
        runtime_layout = QVBoxLayout(runtime_group)
        self.runtime_table = self._make_table(
            ["", "Framework", "Version", "Status", "Used by", "Path", "Source"], stretch_col=5
        )
        self.runtime_table.cellDoubleClicked.connect(lambda r, _c: self._explore_runtime_row(r))
        self.runtime_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.runtime_table, pos, "runtime")
        )
        runtime_layout.addWidget(self.runtime_table)
        runtime_buttons = QHBoxLayout()
        b = QPushButton("Explore selected folder")
        b.clicked.connect(self.explore_selected_runtime)
        runtime_buttons.addWidget(b)
        b = QPushButton("Ignore selected")
        b.clicked.connect(lambda: self.ignore_selected(self.runtime_table, "runtime"))
        runtime_buttons.addWidget(b)
        self.delete_runtime_button = QPushButton("Delete selected unused...")
        self.delete_runtime_button.clicked.connect(self.delete_selected_runtimes)
        runtime_buttons.addWidget(self.delete_runtime_button)
        b = QPushButton("Safe delete (move)...")
        b.clicked.connect(self.safe_delete_selected_runtimes)
        runtime_buttons.addWidget(b)
        runtime_buttons.addStretch(1)
        runtime_layout.addLayout(runtime_buttons)
        layout.addWidget(runtime_group, 3)

        sdk_group = QGroupBox("Installed SDKs (listed separately - deployed apps do not use SDKs at runtime)")
        sdk_layout = QVBoxLayout(sdk_group)
        self.sdk_table = self._make_table(
            ["", "Version", "Band", "Apps targeting band", "Status", "Path", "Source"], stretch_col=5
        )
        self.sdk_table.cellDoubleClicked.connect(lambda r, _c: self._explore_sdk_row(r))
        self.sdk_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.sdk_table, pos, "sdk")
        )
        sdk_layout.addWidget(self.sdk_table)
        sdk_buttons = QHBoxLayout()
        b = QPushButton("Explore selected folder")
        b.clicked.connect(self.explore_selected_sdk)
        sdk_buttons.addWidget(b)
        b = QPushButton("Ignore selected")
        b.clicked.connect(lambda: self.ignore_selected(self.sdk_table, "sdk"))
        sdk_buttons.addWidget(b)
        b = QPushButton("Delete selected SDK...")
        b.clicked.connect(self.delete_selected_sdks)
        sdk_buttons.addWidget(b)
        b = QPushButton("Safe delete (move)...")
        b.clicked.connect(self.safe_delete_selected_sdks)
        sdk_buttons.addWidget(b)
        sdk_buttons.addStretch(1)
        sdk_layout.addLayout(sdk_buttons)
        layout.addWidget(sdk_group, 2)
        return page

    def _build_apps_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("Search:"))
        self.app_search_edit = QLineEdit()
        self.app_search_edit.setPlaceholderText("Filter by name, path, version, framework, status...")
        self.app_search_edit.textChanged.connect(self._apply_app_filter)
        search_row.addWidget(self.app_search_edit, 1)
        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(lambda: self.app_search_edit.clear())
        search_row.addWidget(clear_button)
        layout.addLayout(search_row)

        self.apps_table = self._make_table(
            ["", "App", "TFM", "Requested framework", "Resolved version", "Status", "Detection", "Folder"],
            stretch_col=7,
        )
        self.apps_table.cellDoubleClicked.connect(lambda r, _c: self._explore_app_row(r))
        self.apps_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.apps_table, pos, "app")
        )
        layout.addWidget(self.apps_table, 1)

        buttons = QHBoxLayout()
        b = QPushButton("Explore selected folder")
        b.clicked.connect(self.explore_selected_app)
        buttons.addWidget(b)
        b = QPushButton("Ignore selected")
        b.clicked.connect(lambda: self.ignore_selected(self.apps_table, "app"))
        buttons.addWidget(b)
        buttons.addStretch(1)
        self.export_csv_button = QPushButton("Export report (CSV)")
        self.export_csv_button.clicked.connect(self.export_csv)
        buttons.addWidget(self.export_csv_button)
        self.export_json_button = QPushButton("Export report (JSON)")
        self.export_json_button.clicked.connect(self.export_json)
        buttons.addWidget(self.export_json_button)
        layout.addLayout(buttons)
        return page

    def _build_ignored_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        info = QLabel(
            "Items you ignored from future searches. Ignored app folders are skipped during scans; "
            "ignored runtimes and SDKs stay hidden here until restored. Select rows (tick the checkbox "
            "or highlight them) and press Restore selected."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        self.ignored_store_path = default_ignored_path()
        self.ignored_table = self._make_table(
            ["", "Kind", "Name", "Framework", "Version", "Path", "Ignored at"], stretch_col=5
        )
        self.ignored_table.cellDoubleClicked.connect(lambda r, _c: self._explore_ignored_row(r))
        self.ignored_table.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self.ignored_table, pos, "ignored")
        )
        layout.addWidget(self.ignored_table, 1)
        buttons = QHBoxLayout()
        b = QPushButton("Restore selected")
        b.clicked.connect(lambda: self.restore_selected_ignored())
        buttons.addWidget(b)
        b = QPushButton("Explore selected folder")
        b.clicked.connect(self.explore_selected_ignored)
        buttons.addWidget(b)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return page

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
                self.apps = [
                    a for a in self.apps if os.path.normpath(a.folder).lower() not in hidden_folders
                ]
            self.usage = analyse(self.apps, self.runtimes) if self.apps else UsageInfo()
            self._populate_runtimes()
            self._populate_sdks()
            self._populate_apps()
            self._populate_ignored()
            self._update_chips()
        finally:
            QApplication.restoreOverrideCursor()

    def _runtime_status(self, runtime):
        key = runtime_key(runtime.framework, runtime.version)
        used_by = self.usage.used_by.get(key, 0)
        if self.scan_state == "none":
            return "Not scanned yet", "", GREY
        if self.scan_state == "incomplete":
            return "Unknown (scan incomplete)", str(used_by), GREY
        if key in self.usage.used_keys:
            return "In use", str(used_by), GREEN
        return "Not used - deletion candidate", "0", ORANGE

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
                self._set_item(self.sdk_table, row, 4, "Unknown - deployed scan cannot tell", index=row, colour=GREY, tooltip="Deployed apps do not use an SDK at runtime")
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
                    status, colour = "OK", GREEN
                elif resolutions:
                    status, colour = "Missing runtime", RED
                else:
                    status, colour = "Unknown", GREY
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

    def _populate_ignored(self):
        self._begin_populate(self.ignored_table)
        try:
            self.ignored_table.setRowCount(len(self.ignored))
            for row, item in enumerate(self.ignored):
                self._check_item(self.ignored_table, row, row)
                self._set_item(self.ignored_table, row, 1, item.kind, index=row)
                self._set_item(self.ignored_table, row, 2, item.name, index=row, tooltip=item.name)
                self._set_item(self.ignored_table, row, 3, item.framework, index=row)
                self._set_item(self.ignored_table, row, 4, item.version, index=row)
                self._set_item(self.ignored_table, row, 5, item.path, index=row, tooltip=item.path)
                self._set_item(self.ignored_table, row, 6, item.ignored_at, index=row, tooltip=item.ignored_at)
        finally:
            self._finish_populate(self.ignored_table)

    def _update_chips(self):
        while self.chips_layout.count():
            child = self.chips_layout.takeAt(0)
            widget = child.widget() if child is not None else None
            if widget is not None:
                widget.deleteLater()
        candidates = "-"
        if self.scan_state == "complete":
            candidates = str(sum(
                1 for r in self.runtimes if runtime_key(r.framework, r.version) not in self.usage.used_keys
            ))
        visible_apps = sum(
            1 for row in range(self.apps_table.rowCount()) if not self.apps_table.isRowHidden(row)
        ) if hasattr(self, "apps_table") else len(self.apps)
        chips = [
            ("Runtimes installed", str(len(self.runtimes))),
            ("SDKs installed", str(len(self.sdks))),
            ("Apps found", str(len(self.apps))),
            ("Apps shown", "{} of {}".format(visible_apps, len(self.apps))),
            ("Not-used candidates", candidates),
            ("Ignored items", str(len(self.ignored))),
            ("Drives scanned", ", ".join(self.last_roots) if self.last_roots else "-"),
        ]
        for label, value in chips:
            chip = QLabel("<b>{}:</b> {}".format(label, value))
            chip.setStyleSheet(
                "QLabel { background-color: #e0e7ff; color: #1e3a5f; border-radius: 10px; padding: 4px 12px; font-size: 12px; }"
            )
            self.chips_layout.addWidget(chip)
        self.chips_layout.addStretch(1)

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
        if hasattr(self, "chips_layout"):
            self._update_chips()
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
            item = table.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                checked.append(self._row_source_index(table, row))
        if checked:
            return checked
        selected_rows = sorted({idx.row() for idx in table.selectionModel().selectedIndexes()})
        if selected_rows:
            return [self._row_source_index(table, row) for row in selected_rows]
        current = table.currentRow()
        return [self._row_source_index(table, current)] if current >= 0 else []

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

    # -- context menu / ignore ------------------------------------------------

    def _show_context_menu(self, table, pos, kind):
        row = table.rowAt(pos.y())
        if row >= 0:
            table.clearSelection()
            table.selectRow(row)
            table.setCurrentCell(row, 1)
        menu = QMenu(self)
        explore_action = menu.addAction("Explore folder")
        copy_action = menu.addAction("Copy path")
        menu.addSeparator()
        if kind == "ignored":
            restore_action = menu.addAction("Restore from Ignored Items")
        else:
            restore_action = None
            ignore_action = menu.addAction("Ignore from future searches")
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == explore_action:
            self._explore_from_table(table, kind)
        elif chosen == copy_action:
            path = self._path_from_table(table, kind)
            if path:
                QApplication.clipboard().setText(path)
                self._status("Copied path: " + path)
        elif restore_action is not None and chosen == restore_action:
            self.restore_selected_ignored()
        elif restore_action is None and chosen == ignore_action:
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
        self._update_chips()
        message = "Ignored {} item(s). See the Ignored Items tab ({} stored at {}).".format(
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
            self._update_chips()
        self._status("Restored {} ignored item(s).".format(len(targets)))

    # -- scan dialog / worker --------------------------------------------------

    def _open_scan_dialog(self):
        if self.scan_dialog is None:
            self.scan_dialog = ScanDialog(self, self.drives)
            self.scan_dialog.start_requested.connect(self._start_scan_from_dialog)
            self.scan_dialog.cancel_requested.connect(self._cancel_scan)
        self.scan_dialog.set_ignored_folders(ignored_app_folders(self.ignored))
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
        self.scan_button.setEnabled(False)
        dialog.set_scanning(True, "Scanning " + ", ".join(roots) + " ...")
        self._status("Scanning " + ", ".join(roots) + " ...")
        self.thread = QThread(self)
        self.worker = ScanWorker(roots, dialog.scan_options())
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_scan_progress)
        self.worker.finished.connect(self._on_scan_finished)
        self.worker.failed.connect(self._on_scan_failed)
        self.thread.start()

    def _cancel_scan(self):
        if self.worker is not None:
            self.worker.stop()
        if self.scan_dialog is not None:
            self.scan_dialog.status_label.setText("Cancelling scan...")
        self._status("Cancelling scan...")

    def _on_scan_progress(self, message, folders):
        if self.scan_dialog is not None:
            self.scan_dialog.set_progress(message, folders)
        self._status(message)

    def _cleanup_thread(self):
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait(5000)
            self.thread.deleteLater()
            self.thread = None
        self.worker = None
        self.scan_button.setEnabled(True)

    def _end_scan_dialog(self, message):
        if self.scan_dialog is not None:
            self.scan_dialog.reset_progress()
            self.scan_dialog.set_scanning(False, message)

    def _on_scan_finished(self, apps, cancelled):
        hidden_folders = ignored_app_folders(self.ignored)
        self.apps = [
            a for a in list(apps)
            if os.path.normpath(a.folder).lower() not in hidden_folders
        ]
        self.scan_state = "incomplete" if cancelled else "complete"
        self.usage = analyse(self.apps, self.runtimes)
        self._cleanup_thread()
        if cancelled:
            text = "Scan cancelled. {} app(s) found so far; statuses are Unknown because the scan is incomplete.".format(len(self.apps))
        else:
            text = "Scan complete. {} deployed .NET app(s) found.".format(len(self.apps))
        self._populate_runtimes()
        self._populate_sdks()
        self._populate_apps()
        self._update_chips()
        self._end_scan_dialog(text)
        self._status(text)

    def _on_scan_failed(self, details):
        self._cleanup_thread()
        self._end_scan_dialog("Scan failed. See the error dialog for details.")
        self._status("Scan failed. See the error dialog for details.")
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
                "In use - cannot delete",
                "These selected versions are resolved to by at least one scanned app:\n\n" + names,
            )
            return False
        return True

    def delete_selected_runtimes(self):
        targets = self._runtime_targets()
        if not self._check_runtime_targets(targets):
            return
        items = [("{} {}".format(t.framework, t.version), t.path) for t in targets]
        warning = (
            "The following runtime version folders will be permanently deleted from disk. "
            "No scanned app resolves to these exact versions, so apps that need that framework "
            "will roll forward to the lowest remaining compatible version. "
            "Deleting under Program Files needs Administrator rights."
        )
        dialog = DeletePreviewDialog(self, "Preview deletion", items, warning)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        results = []
        for target in targets:
            ok, message = delete_version(target.path, "runtime", target.framework, target.version)
            results.append(("OK: " if ok else "FAILED: ") + message)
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
            "folder you choose, so you can test that nothing breaks and delete them yourself later."
        )
        self._run_safe_delete("runtime", [(t.framework, t.version, t.path) for t in targets], items, warning)

    def delete_selected_sdks(self):
        targets = self._sdk_targets()
        if not targets:
            self._status("Nothing selected. Tick a checkbox or select an SDK row first.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select an SDK row first.")
            return
        items = [("SDK " + t.version, t.path) for t in targets]
        warning = (
            "WARNING: a deployed-app scan cannot tell whether an SDK is in use, because apps do "
            "not need an SDK at runtime. Only delete an SDK if you no longer build .NET projects "
            "with it. These SDK version folders will be permanently deleted. "
            "Deleting under Program Files needs Administrator rights."
        )
        dialog = DeletePreviewDialog(self, "Preview SDK deletion", items, warning)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        results = []
        for target in targets:
            ok, message = delete_version(target.path, "sdk", None, target.version)
            results.append(("OK: " if ok else "FAILED: ") + message)
        self._status("SDK deletion finished. " + results[0] if results else "SDK deletion finished.")
        QMessageBox.information(self, "Deletion finished", "\n".join(results))
        self.refresh_installed()

    def safe_delete_selected_sdks(self):
        targets = self._sdk_targets()
        if not targets:
            self._status("Nothing selected. Tick a checkbox or select an SDK row first.")
            QMessageBox.information(self, "Nothing selected", "Tick the checkbox or select an SDK row first.")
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
        self._staging_dir = staging
        results = []
        moved = 0
        for framework, version, path in targets:
            ok, message, _entry = move_version(path, kind, framework, version, staging)
            if ok:
                moved += 1
            results.append(("OK: " if ok else "FAILED: ") + message)
        manifest = os.path.join(staging, "dotnet-scanner-manifest.json")
        summary = "Safe delete finished: moved {} item(s) to {}. Manifest: {}".format(moved, staging, manifest)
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
