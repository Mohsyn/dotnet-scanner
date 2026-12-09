"""One action bar per table: selection count + the verbs for that table.

Replaces the ~16 per-tab buttons with a shared strip: the destructive verb is
the visible default, rarer verbs live behind "More", and the count teaches
what the buttons will act on.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)

class ActionBar(QWidget):
    """Selection counter and verbs bound to a single QTableWidget."""

    selection_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._controller = None
        self._table = None
        self._kind = ""
        self._verbs = []      # (button|action, needs_selection)
        self._more_actions = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        self._count_label = QLabel("Nothing selected")
        self._count_label.setProperty("role", "muted")
        self._count_label.setStyleSheet("font-size: 12px; font-weight: 600;")
        self._count_label.setMinimumWidth(112)
        layout.addWidget(self._count_label)

        self._verb_box = QHBoxLayout()
        self._verb_box.setSpacing(8)
        layout.addLayout(self._verb_box)
        layout.addStretch(1)

        self._more_button = QToolButton()
        self._more_button.setText("More")
        self._more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._more_menu = QMenu(self._more_button)
        self._more_button.setMenu(self._more_menu)
        self._more_button.hide()
        layout.addWidget(self._more_button)

    # -- binding -----------------------------------------------------------

    def bind_table(self, controller, table, kind: str):
        """Track a QTableWidget; count checkboxes/selection and enable verbs."""
        self._controller = controller
        self._table = table
        self._kind = kind
        table.itemChanged.connect(self._sync)
        if table.selectionModel() is not None:
            table.selectionModel().selectionChanged.connect(self._sync)
        table.model().modelReset.connect(self._sync)
        table.model().rowsInserted.connect(self._sync)
        table.model().rowsRemoved.connect(self._sync)
        self._sync()

    # -- verbs -------------------------------------------------------------

    def add_verb(self, label: str, slot, tooltip: str = "",
                 needs_selection: bool = True, primary: bool = False) -> QPushButton:
        button = QPushButton(label)
        if primary:
            button.setObjectName("primary")
            button.setProperty("compact", True)
        if tooltip:
            button.setToolTip(tooltip)
        button.clicked.connect(slot)
        self._verb_box.addWidget(button)
        self._verbs.append((button, needs_selection))
        return button

    def add_more(self, label: str, slot, tooltip: str = "",
                 needs_selection: bool = True):
        action = self._more_menu.addAction(label)
        if tooltip:
            action.setToolTip(tooltip)
        action.triggered.connect(slot)
        self._more_actions.append((action, needs_selection))
        self._more_button.show()
        return action

    def add_separator_to_more(self):
        self._more_menu.addSeparator()

    # -- state -------------------------------------------------------------

    def selection_count(self) -> int:
        table = self._table
        if table is None:
            return 0
        try:
            return self._count_on(table)
        except RuntimeError:
            # The table was torn down while a model signal was in flight.
            self._table = None
            return 0

    def _count_on(self, table) -> int:
        checked = 0
        for row in range(table.rowCount()):
            if table.isRowHidden(row):
                continue
            item = table.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                checked += 1
        if checked:
            return checked
        model = table.selectionModel()
        if model is not None:
            rows = {
                index.row()
                for index in model.selectedIndexes()
                if not table.isRowHidden(index.row())
            }
            if rows:
                return len(rows)
        # A current row without a checked box or a highlighted row is just
        # Qt's cursor (set to row 0 when a table is filled), not a selection -
        # counting it kept the bar at "1 selected" after the last untick.
        return 0

    def refresh(self):
        self._sync()

    def _sync(self, *_args):
        controller = self._controller
        if controller is not None and getattr(controller, "_populating", False):
            return
        try:
            count = self.selection_count()
        except RuntimeError:
            return
        if count == 0:
            self._count_label.setText("Nothing selected")
        elif count == 1:
            self._count_label.setText("1 selected")
        else:
            self._count_label.setText("%d selected" % count)
        try:
            for widget, needs_selection in self._verbs:
                widget.setEnabled(count > 0 if needs_selection else True)
            for action, needs_selection in self._more_actions:
                action.setEnabled(count > 0 if needs_selection else True)
        except RuntimeError:
            return
        self.selection_changed.emit(count)
