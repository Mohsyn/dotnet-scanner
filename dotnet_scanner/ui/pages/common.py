"""Small layout helpers shared by the page modules."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

def page_heading(title: str, subtitle: str = "") -> QVBoxLayout:
    """Page title plus one line of orientation text."""
    column = QVBoxLayout()
    column.setSpacing(2)

    title_label = QLabel(title)
    font = title_label.font()
    font.setPointSize(16)
    font.setBold(True)
    title_label.setFont(font)
    column.addWidget(title_label)

    if subtitle:
        subtitle_label = QLabel(subtitle)
        subtitle_label.setWordWrap(True)
        subtitle_label.setProperty("role", "muted")
        subtitle_label.setStyleSheet("font-size: 12px;")
        column.addWidget(subtitle_label)
    return column


def card(title: str = "") -> tuple:
    """A white rounded card; returns (frame, content_layout)."""
    frame = QFrame()
    frame.setObjectName("card")
    column = QVBoxLayout(frame)
    column.setContentsMargins(16, 12, 16, 14)
    column.setSpacing(8)
    if title:
        heading = QLabel(title)
        font = heading.font()
        font.setBold(True)
        font.setPointSize(11)
        heading.setFont(font)
        column.addWidget(heading)
    return frame, column
