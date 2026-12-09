"""Detected apps: search, scan the list, inspect one app in detail."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..widgets.action_bar import ActionBar
from ..widgets.empty_state import EmptyState, SkeletonRows
from ..widgets.table_stage import TableStage
from .common import page_heading


class AppsPage(QWidget):
    """Filter box + table. Behaviour is wired by MainWindow."""

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.addLayout(page_heading(
            "Detected apps",
            "Apps found on disk and the .NET versions they ask for. Double-click a row for details.",
        ), 1)
        self.showing_label = QLabel("")
        self.showing_label.setProperty("role", "muted")
        self.showing_label.setStyleSheet("font-size: 12px;")
        header.addWidget(self.showing_label, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(header)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(
            "Filter by name, path, version, framework or status"
        )
        search_row.addWidget(self.search_edit, 1)
        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(self.search_edit.clear)
        search_row.addWidget(clear_button)
        layout.addLayout(search_row)

        self.table = controller._make_table(
            [
                "", "App", "TFM", "Requested framework", "Resolved version",
                "Status", "Detection", "Folder",
            ],
            stretch_col=7,
        )
        self.table.setColumnWidth(1, 150)
        self.table.setColumnWidth(2, 85)
        self.table.setColumnWidth(3, 185)
        self.table.setColumnWidth(4, 175)
        self.table.setColumnWidth(5, 115)
        self.table.setColumnWidth(6, 130)

        self.empty = EmptyState(
            "No apps to show yet",
            "Run a scan to find deployed .NET apps on your drives.",
            "Start a scan",
        )
        self.skeleton = SkeletonRows(8, 8)
        self.stage = TableStage(self.table, self.empty, self.skeleton)
        layout.addWidget(self.stage, 1)

        self.action_bar = ActionBar()
        self.action_bar.bind_table(controller, self.table, "app")
        layout.addWidget(self.action_bar)

    # -- state -------------------------------------------------------------

    def set_showing(self, visible: int, total: int):
        if total == 0:
            self.showing_label.setText("")
        else:
            self.showing_label.setText("showing {} of {}".format(visible, total))
