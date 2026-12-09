"""Settings: staging folder, scan defaults and exclusions."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..widgets.action_bar import ActionBar
from .common import card, page_heading


class SettingsPage(QWidget):
    """Rarely-used configuration lives here, out of the daily workflow."""

    browse_staging_requested = Signal()
    open_staging_requested = Signal()
    reset_staging_requested = Signal()
    open_settings_requested = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("settingsBody")
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.addLayout(page_heading(
            "Settings",
            "Where files go, what a scan does by default, and what is excluded.",
        ), 1)
        open_settings = QPushButton("Open settings folder")
        open_settings.setToolTip(
            "Open the folder that holds the settings, exclusions, history and last scan results."
        )
        open_settings.clicked.connect(self.open_settings_requested.emit)
        header.addWidget(open_settings, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(header)

        layout.addWidget(self._build_staging_card())
        layout.addWidget(self._build_scan_card())
        layout.addWidget(self._build_exclusions_card(controller), 1)
        layout.addStretch(1)

    # -- cards -------------------------------------------------------------

    def _build_staging_card(self) -> QFrame:
        frame, column = card("Safe delete staging folder")
        note = QLabel(
            "Safe delete moves a runtime or SDK folder here instead of destroying it. "
            "History can restore it while the staged copy exists."
        )
        note.setWordWrap(True)
        note.setProperty("role", "body")
        note.setStyleSheet("font-size: 12px;")
        column.addWidget(note)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.staging_edit = QLineEdit()
        self.staging_edit.setReadOnly(True)
        self.staging_edit.setToolTip("Chosen by Browse; safe delete always shows this destination first.")
        row.addWidget(self.staging_edit, 1)

        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse_staging_requested.emit)
        row.addWidget(browse)

        open_button = QPushButton("Open")
        open_button.clicked.connect(self.open_staging_requested.emit)
        row.addWidget(open_button)

        reset = QPushButton("Reset to default")
        reset.clicked.connect(self.reset_staging_requested.emit)
        row.addWidget(reset)
        column.addLayout(row)

        hint = QLabel(
            "The default staging folder is C:\\DotnetScannerStaging. "
            "Changing it updates the destination used by the next safe delete."
        )
        hint.setWordWrap(True)
        hint.setProperty("role", "mutedSmall")
        column.addWidget(hint)
        return frame

    def _build_scan_card(self) -> QFrame:
        frame, column = card("Default scan options")
        note = QLabel("These defaults are applied whenever the scan dialog opens.")
        note.setProperty("role", "body")
        note.setStyleSheet("font-size: 12px;")
        column.addWidget(note)

        self.default_skip_windows_check = QCheckBox(
            "Skip Windows, Program Files and other system folders"
        )
        self.default_skip_windows_check.setToolTip(
            "Much faster, and avoids scanning OS-owned folders that cannot be cleaned anyway."
        )
        column.addWidget(self.default_skip_windows_check)

        self.default_probe_check = QCheckBox("Also probe single-file apps (.exe next to a runtimeconfig)")
        self.default_probe_check.setToolTip(
            "Finds apps published as a single executable instead of a folder of DLLs."
        )
        column.addWidget(self.default_probe_check)
        return frame

    def _build_exclusions_card(self, controller) -> QFrame:
        frame, column = card("Exclusions")
        note = QLabel(
            "Folders and versions hidden from future scans. Folder rows come first, and the "
            "always-skipped Windows temp and staging folders are listed at the bottom. "
            "Tick rows and choose Restore selected to bring them back."
        )
        note.setWordWrap(True)
        note.setProperty("role", "body")
        note.setStyleSheet("font-size: 12px;")
        column.addWidget(note)

        self.ignored_table = controller._make_table(
            ["", "Kind", "Name", "Framework", "Version", "Path", "Ignored at", "Order"],
            stretch_col=5,
            default_sort=(7, Qt.SortOrder.AscendingOrder),
        )
        self.ignored_table.setColumnHidden(7, True)
        self.ignored_table.setColumnWidth(1, 80)
        self.ignored_table.setColumnWidth(2, 170)
        self.ignored_table.setColumnWidth(3, 130)
        self.ignored_table.setColumnWidth(4, 90)
        self.ignored_table.setColumnWidth(6, 150)
        self.ignored_table.setMinimumHeight(240)
        column.addWidget(self.ignored_table, 1)

        self.ignored_bar = ActionBar()
        self.ignored_bar.bind_table(controller, self.ignored_table, "ignored")
        column.addWidget(self.ignored_bar)

        self.ignored_store_label = QLabel("")
        self.ignored_store_label.setWordWrap(True)
        self.ignored_store_label.setProperty("role", "mutedSmall")
        column.addWidget(self.ignored_store_label)
        return frame

    # -- data --------------------------------------------------------------

    def set_staging(self, path: str):
        shown = path or ""
        if shown:
            try:
                shown = os.path.normpath(shown)
            except (OSError, ValueError):
                shown = path
        self.staging_edit.setText(shown)

    def set_ignored_store(self, path: str):
        self.ignored_store_label.setText("Exclusions are stored at: " + (path or "-"))
