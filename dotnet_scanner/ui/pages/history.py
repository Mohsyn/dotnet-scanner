"""History: what was moved or deleted, and how to put it back."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..widgets.action_bar import ActionBar
from ..widgets.empty_state import EmptyState, SkeletonRows
from ..widgets.table_stage import TableStage
from .common import page_heading


class HistoryPage(QWidget):
    """Restorable moves plus a record of permanent deletions."""

    open_staging_requested = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        layout.addLayout(page_heading(
            "History",
            "Folders moved to staging or permanently deleted. Moved folders can be restored.",
        ))

        strip = QFrame()
        strip.setObjectName("card")
        strip_row = QHBoxLayout(strip)
        strip_row.setContentsMargins(12, 8, 12, 8)
        strip_row.setSpacing(10)
        self.staging_label = QLabel("Staging folder: -")
        self.staging_label.setWordWrap(True)
        self.staging_label.setProperty("role", "body")
        self.staging_label.setStyleSheet("font-size: 12px;")
        strip_row.addWidget(self.staging_label, 1)
        open_button = QPushButton("Open staging folder")
        open_button.clicked.connect(self.open_staging_requested.emit)
        strip_row.addWidget(open_button)
        layout.addWidget(strip)

        self.table = controller._make_table(
            [
                "", "Action", "Kind", "Name", "Framework", "Version",
                "Original path", "Staged path", "Size", "Status", "Date",
            ],
            stretch_col=6,
        )
        self.empty = EmptyState(
            "No moves or deletions yet",
            "Safe-deleted folders land here, with a Restore action while the staged copy exists.",
            "",
        )
        self.skeleton = SkeletonRows(8, 8)
        self.stage = TableStage(self.table, self.empty, self.skeleton)
        layout.addWidget(self.stage, 1)

        self.action_bar = ActionBar()
        self.action_bar.bind_table(controller, self.table, "deleted")
        layout.addWidget(self.action_bar)

        hint = QLabel(
            "Rows found only in a staging manifest are shown here too. "
            "If a staged folder is gone, the row stays as a record but cannot be restored."
        )
        hint.setWordWrap(True)
        hint.setProperty("role", "mutedSmall")
        layout.addWidget(hint)

    def set_staging(self, path: str):
        self.staging_label.setText("Staging folder: " + (path or "-"))
