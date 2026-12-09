"""The Overview KPI strip: clickable tiles that double as navigation.

Each tile answers "how much?" and, when clicked, jumps to the page that lets
the user act on that number - the KPI *is* the shortcut (Hub and Spoke).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)



class _KpiTile(QFrame):
    """One tile: caption above, big value below."""

    clicked = Signal(str)

    def __init__(self, key: str, label: str, value: str, accent: bool = False,
                 hint: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self._accent = accent
        self.setObjectName("kpiTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(132)
        self.setMinimumHeight(74)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 11)
        layout.setSpacing(2)

        self._caption = QLabel(label.upper())
        caption_font = self._caption.font()
        caption_font.setPointSize(8)
        caption_font.setBold(True)
        caption_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        self._caption.setFont(caption_font)
        self._caption.setStyleSheet("background: transparent; color: #e8e8ea;")
        layout.addWidget(self._caption)

        self._value = QLabel(value)
        value_font = self._value.font()
        value_font.setPointSize(18)
        value_font.setBold(True)
        self._value.setFont(value_font)
        self._value.setStyleSheet("background: transparent; color: #ffffff;")
        layout.addWidget(self._value)

        if hint:
            hint_label = QLabel(hint)
            hint_label.setStyleSheet("background: transparent; color: #e8e8ea; font-size: 10px;")
            layout.addWidget(hint_label)

        self.setProperty("accent", bool(accent))

    def set_value(self, value: str):
        self._value.setText(value)

    def mouseReleaseEvent(self, event):  # noqa: N802 (Qt naming)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)


class KpiStrip(QWidget):
    """Horizontal row of KPI tiles; rebuild with set_tiles()."""

    activated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)
        self._tiles: dict[str, _KpiTile] = {}

    def set_tiles(self, tiles):
        """tiles: iterable of dicts with key/label/value and optional accent/hint."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._tiles = {}
        for spec in tiles:
            tile = _KpiTile(
                spec["key"],
                spec.get("label", spec["key"]),
                str(spec.get("value", "-")),
                accent=bool(spec.get("accent", False)),
                hint=spec.get("hint", ""),
            )
            tile.clicked.connect(self.activated.emit)
            self._layout.addWidget(tile, 1)
            self._tiles[tile.key] = tile

    def set_value(self, key: str, value: str):
        tile = self._tiles.get(key)
        if tile is not None:
            tile.set_value(value)

    def tile_keys(self):
        return list(self._tiles)
