"""Installed versions: runtimes and SDKs, each list with its own verbs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..widgets.action_bar import ActionBar
from .common import page_heading


class InstalledPage(QWidget):
    """Two stacked lists so the runtime candidates stay the main event."""

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.addLayout(page_heading(
            "Installed versions",
            "Runtimes and SDKs on this machine, matched against the apps above. "
            "Only versions nothing uses can be removed.",
        ), 1)
        self.only_unused_check = QCheckBox("Only unused runtime candidates")
        self.only_unused_check.setToolTip(
            "Hide runtimes that are in use or still unknown, so only deletion candidates remain."
        )
        header.addWidget(self.only_unused_check, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        runtime_group = QGroupBox("Installed runtimes")
        runtime_layout = QVBoxLayout(runtime_group)
        runtime_layout.setContentsMargins(10, 18, 10, 10)
        runtime_layout.setSpacing(8)
        self.runtime_table = controller._make_table(
            ["", "Framework", "Version", "Status", "Used by", "Path", "Source"],
            stretch_col=5,
        )
        self.runtime_table.setColumnWidth(1, 190)
        self.runtime_table.setColumnWidth(2, 90)
        self.runtime_table.setColumnWidth(3, 240)
        runtime_layout.addWidget(self.runtime_table, 1)
        self.runtime_bar = ActionBar()
        self.runtime_bar.bind_table(controller, self.runtime_table, "runtime")
        runtime_layout.addWidget(self.runtime_bar)
        splitter.addWidget(runtime_group)

        sdk_group = QGroupBox("Installed SDKs")
        sdk_layout = QVBoxLayout(sdk_group)
        sdk_layout.setContentsMargins(10, 18, 10, 10)
        sdk_layout.setSpacing(8)
        self.sdk_table = controller._make_table(
            ["", "Version", "Band", "Apps targeting band", "Status", "Path", "Source"],
            stretch_col=5,
        )
        self.sdk_table.setColumnWidth(1, 100)
        self.sdk_table.setColumnWidth(2, 70)
        self.sdk_table.setColumnWidth(3, 150)
        self.sdk_table.setColumnWidth(4, 230)
        self.sdk_table.setColumnWidth(6, 115)
        sdk_layout.addWidget(self.sdk_table, 1)
        self.sdk_bar = ActionBar()
        self.sdk_bar.bind_table(controller, self.sdk_table, "sdk")
        sdk_layout.addWidget(self.sdk_bar)
        splitter.addWidget(sdk_group)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        warning = QLabel(
            "SDK folders are build tools: deployed apps do not use an SDK at runtime, "
            "so a scan can never mark an SDK as unused."
        )
        warning.setWordWrap(True)
        warning.setProperty("role", "mutedSmall")
        layout.addWidget(warning)
