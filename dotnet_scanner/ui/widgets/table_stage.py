"""A table plus its skeleton and empty-state overlays."""

from __future__ import annotations

from PySide6.QtWidgets import QStackedWidget, QTableWidget, QVBoxLayout, QWidget


class TableStage(QWidget):
    """Switches between the real table, a loading skeleton and an empty state.

    Keeping the swap in one widget means pages never have to add or remove
    layout items, so the table keeps its column widths and sort state.
    """

    def __init__(self, table: QTableWidget, empty: QWidget, skeleton: QWidget,
                 parent=None):
        super().__init__(parent)
        self.table = table
        self.empty = empty
        self.skeleton = skeleton

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._stack = QStackedWidget()
        self._stack.addWidget(table)
        self._stack.addWidget(empty)
        self._stack.addWidget(skeleton)
        layout.addWidget(self._stack)

    def show_table(self):
        self._stack.setCurrentWidget(self.table)

    def show_empty(self):
        self._stack.setCurrentWidget(self.empty)

    def show_skeleton(self):
        self._stack.setCurrentWidget(self.skeleton)
