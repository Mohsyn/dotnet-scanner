"""Empty and loading states for every list screen.

Rule from the flow spec: an empty table never ships as a bare empty grid -
it gets a title, a reason and at most one recovery action; long operations
show skeleton rows instead of a spinner trapped in a card.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import theme


class EmptyState(QWidget):
    """Centred placeholder: title + one line of detail + optional CTA."""

    action_clicked = Signal()

    def __init__(self, title: str, detail: str = "", action_label: str = "",
                 parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 32, 24, 32)
        layout.setSpacing(6)
        layout.addStretch(1)

        self._title_label = QLabel(title)
        font = self._title_label.font()
        font.setPointSize(13)
        font.setBold(True)
        self._title_label.setFont(font)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._title_label)

        self._detail_label = QLabel(detail)
        self._detail_label.setWordWrap(True)
        self._detail_label.setProperty("role", "muted")
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._detail_label)

        self._action_button = QPushButton(action_label)
        self._action_button.setObjectName("primary")
        self._action_button.setProperty("compact", True)
        self._action_button.setMinimumWidth(200)
        self._action_button.clicked.connect(self.action_clicked.emit)
        self._action_button.setVisible(bool(action_label))
        layout.addSpacing(10)
        layout.addWidget(self._action_button, 0, Qt.AlignmentFlag.AlignCenter)

        layout.addStretch(1)
        self.setMinimumHeight(160)

    # -- API ---------------------------------------------------------------

    def set_state(self, title: str, detail: str = "", action_label: str = ""):
        self._title_label.setText(title)
        self._detail_label.setText(detail)
        self._action_button.setText(action_label)
        self._action_button.setVisible(bool(action_label))

    def set_action(self, label: str):
        """Change just the CTA label (handler is connected via the signal)."""
        self._action_button.setText(label)
        self._action_button.setVisible(bool(label))


class SkeletonRows(QWidget):
    """Grey placeholder bars drawn where table rows will land."""

    def __init__(self, rows: int = 8, columns: int = 5, parent=None):
        super().__init__(parent)
        self._rows = rows
        self._columns = columns
        self._bar_color = QColor(theme.c("skeleton"))
        self._gap = 14
        self._bar_height = 14
        self.setMinimumHeight(rows * (self._bar_height + self._gap) + 24)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt naming)
        return QSize(600, self.minimumHeight())

    def set_shape(self, rows: int, columns: int):
        self._rows = rows
        self._columns = columns
        self.setMinimumHeight(rows * (self._bar_height + self._gap) + 24)
        self.update()

    def paintEvent(self, event):  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width() - 24
        if width <= 0:
            return
        column_width = width / max(self._columns, 1)
        # Vary the bar lengths slightly so it reads as content, not a grid.
        for row in range(self._rows):
            y = 12 + row * (self._bar_height + self._gap)
            x = 12
            for col in range(self._columns):
                fill = column_width * (0.55 + 0.12 * ((row + col) % 4))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme.c("skeleton")))
                painter.drawRoundedRect(
                    QRectF(x, y, max(fill - 10, 12), self._bar_height), 5, 5
                )
                x += column_width
        painter.end()
