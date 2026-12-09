"""Global/inline recovery banner: message + optional recovery actions.

Used for states that need a way out rather than a modal: no Administrator
rights, a cancelled scan that is only partial, a staging folder that vanished.
Colours come from the stylesheet through a "kind" property, so the banner
follows the light/dark theme without being rebuilt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

_KINDS = ("info", "success", "warning", "error")


class Banner(QFrame):
    """A dismissible strip with a coloured edge, text and optional buttons."""

    dismissed = Signal()

    def __init__(self, kind: str = "info", title: str = "", detail: str = "",
                 dismissible: bool = True, parent=None):
        super().__init__(parent)
        kind = kind if kind in _KINDS else "info"
        self.setObjectName("banner")
        self.setProperty("kind", kind)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 8, 8)
        row.setSpacing(10)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self._title_label = QLabel(title)
        self._title_label.setObjectName("bannerTitle")
        self._title_label.setProperty("kind", kind)
        title_font = self._title_label.font()
        title_font.setBold(True)
        title_font.setPointSize(10)
        self._title_label.setFont(title_font)
        self._title_label.setWordWrap(True)
        text_col.addWidget(self._title_label)

        self._detail_label = QLabel(detail)
        self._detail_label.setObjectName("bannerDetail")
        self._detail_label.setWordWrap(True)
        self._detail_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        text_col.addWidget(self._detail_label)
        row.addLayout(text_col, 1)

        self._actions_box = QHBoxLayout()
        self._actions_box.setSpacing(6)
        row.addLayout(self._actions_box)

        self._close_button = QPushButton("\u00d7")
        self._close_button.setObjectName("bannerClose")
        self._close_button.setFlat(True)
        self._close_button.setFixedSize(26, 26)
        self._close_button.setToolTip("Dismiss this message")
        self._close_button.clicked.connect(self._on_dismiss)
        row.addWidget(self._close_button, 0, Qt.AlignmentFlag.AlignTop)
        self._close_button.setVisible(dismissible)

        if not title:
            self._title_label.hide()

    # -- API ---------------------------------------------------------------

    def set_text(self, title: str = "", detail: str = ""):
        self._title_label.setText(title)
        self._title_label.setVisible(bool(title))
        self._detail_label.setText(detail)

    def add_action(self, label: str, slot, primary: bool = False) -> QPushButton:
        """Append a recovery button; returns it so callers can tweak it."""
        button = QPushButton(label)
        if primary:
            button.setObjectName("primary")
            button.setProperty("compact", True)
        else:
            button.setObjectName("bannerAction")
        button.clicked.connect(slot)
        self._actions_box.addWidget(button)
        return button

    def clear_actions(self):
        while self._actions_box.count():
            item = self._actions_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _on_dismiss(self):
        self.dismissed.emit()
        self.hide()
