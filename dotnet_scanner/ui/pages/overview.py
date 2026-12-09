"""Overview: the hub that answers "is it safe to clean up?".

Information pyramid: one hero number and its call to action, the KPI strip,
then details (scan scope, recent activity, the safety rules).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..widgets.kpi_strip import KpiStrip


def _clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        nested = item.layout()
        if nested is not None:
            _clear(nested)


class OverviewPage(QWidget):
    """Hub page: hero KPI, KPI strip, next actions and recent activity."""

    kpi_activated = Signal(str)
    scan_requested = Signal()
    candidates_requested = Signal()
    history_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("overviewBody")
        body.setStyleSheet("#overviewBody { background: transparent; }")
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Overview")
        font = title.font()
        font.setPointSize(16)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)

        subtitle = QLabel("Is it safe to clean up? Start with the unused runtimes, then check the details before moving anything.")
        subtitle.setWordWrap(True)
        subtitle.setProperty("role", "muted")
        subtitle.setStyleSheet("font-size: 12px;")
        layout.addWidget(subtitle)

        layout.addWidget(self._build_hero())

        self.kpi = KpiStrip()
        self.kpi.activated.connect(self.kpi_activated.emit)
        layout.addWidget(self.kpi)

        self.scope_label = QLabel("No scan yet. Installed versions are read automatically.")
        self.scope_label.setProperty("role", "mutedSmall")
        layout.addWidget(self.scope_label)

        layout.addWidget(self._build_recent_card(), 1)
        layout.addWidget(self._build_rules_card())
        layout.addStretch(1)

    # -- construction ------------------------------------------------------

    def _build_hero(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("hero")
        row = QHBoxLayout(hero)
        row.setContentsMargins(20, 16, 20, 16)
        row.setSpacing(20)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        eyebrow = QLabel("UNUSED RUNTIME VERSIONS")
        eyebrow_font = eyebrow.font()
        eyebrow_font.setPointSize(9)
        eyebrow_font.setBold(True)
        eyebrow.setFont(eyebrow_font)
        eyebrow.setProperty("role", "eyebrow")
        text_col.addWidget(eyebrow)

        self.hero_value = QLabel("\u2014")
        value_font = self.hero_value.font()
        value_font.setPointSize(34)
        value_font.setBold(True)
        self.hero_value.setFont(value_font)
        self.hero_value.setProperty("role", "hero")
        text_col.addWidget(self.hero_value)

        self.hero_caption = QLabel("Run a scan to find runtime versions that no app uses.")
        self.hero_caption.setWordWrap(True)
        self.hero_caption.setProperty("role", "body")
        self.hero_caption.setStyleSheet("font-size: 12px;")
        text_col.addWidget(self.hero_caption)
        row.addLayout(text_col, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        self.review_button = QPushButton("Review candidates")
        self.review_button.setObjectName("primary")
        self.review_button.setMinimumHeight(38)
        self.review_button.setMinimumWidth(190)
        self.review_button.clicked.connect(self.candidates_requested.emit)
        buttons.addWidget(self.review_button)

        self.scan_button = QPushButton("Run a scan")
        self.scan_button.setMinimumHeight(34)
        self.scan_button.setToolTip("Pick drives and scan options, then start the scan.")
        self.scan_button.clicked.connect(self.scan_requested.emit)
        buttons.addWidget(self.scan_button)
        buttons.addStretch(1)
        row.addLayout(buttons)
        return hero

    def _build_recent_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        column = QVBoxLayout(card)
        column.setContentsMargins(16, 12, 16, 12)
        column.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("Recent activity")
        title_font = title.font()
        title_font.setBold(True)
        title_font.setPointSize(11)
        title.setFont(title_font)
        header.addWidget(title)
        header.addStretch(1)
        view_all = QPushButton("View all")
        view_all.setProperty("flat", True)
        view_all.clicked.connect(self.history_requested.emit)
        header.addWidget(view_all)
        column.addLayout(header)

        self._recent_box = QVBoxLayout()
        self._recent_box.setSpacing(4)
        column.addLayout(self._recent_box)

        self._recent_empty = QLabel("No folders have been moved or deleted yet.")
        self._recent_empty.setProperty("role", "muted")
        self._recent_empty.setStyleSheet("font-size: 12px;")
        self._recent_box.addWidget(self._recent_empty)
        return card

    def _build_rules_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        column = QVBoxLayout(card)
        column.setContentsMargins(16, 12, 16, 12)
        column.setSpacing(4)

        title = QLabel("How cleanup stays safe")
        title_font = title.font()
        title_font.setBold(True)
        title_font.setPointSize(11)
        title.setFont(title_font)
        column.addWidget(title)

        for text in (
            "Only versions that no scanned app resolves to are offered as candidates.",
            "Safe delete moves a folder into the staging area; History can put it back.",
            "A cancelled or incomplete scan leaves every status Unknown, so deletion stays blocked.",
            "Permanent delete is one level deeper, behind the More menu and a confirmation.",
        ):
            bullet = QLabel("\u2022  " + text)
            bullet.setWordWrap(True)
            bullet.setProperty("role", "body")
            bullet.setStyleSheet("font-size: 12px;")
            column.addWidget(bullet)
        return card

    # -- data --------------------------------------------------------------

    def set_summary(self, runtimes, sdks, apps, candidates, restorable, scope_text):
        self.kpi.set_tiles([
            {
                "key": "candidates",
                "label": "Unused candidates",
                "value": candidates,
                "accent": True,
                "hint": "not used by any app",
            },
            {"key": "runtimes", "label": "Runtimes", "value": runtimes},
            {"key": "sdks", "label": "SDKs", "value": sdks},
            {"key": "apps", "label": "Apps found", "value": apps},
            {"key": "restorable", "label": "Restorable", "value": restorable},
        ])
        self.scope_label.setText(scope_text)

    def set_hero(self, value: str, caption: str):
        self.hero_value.setText(value)
        self.hero_caption.setText(caption)

    def set_primary_label(self, label: str):
        self.review_button.setText(label)
        # Until a complete scan exists the primary button *is* the scan
        # entry, so the secondary scan button would be a duplicate.
        self.scan_button.setVisible(label != "Run a scan")

    def set_recent(self, entries):
        _clear(self._recent_box)
        if not entries:
            empty = QLabel("No folders have been moved or deleted yet.")
            empty.setProperty("role", "muted")
            empty.setStyleSheet("font-size: 12px;")
            self._recent_box.addWidget(empty)
            return
        for entry in entries[:5]:
            name = str(
                entry.get("name")
                or " ".join(
                    part for part in (entry.get("framework"), entry.get("version")) if part
                )
                or entry.get("kind")
                or "item"
            )
            status = str(entry.get("status") or entry.get("action") or "").replace("_", " ").title()
            when = str(entry.get("moved_at") or entry.get("restored_at") or "")[:10]
            row = QLabel("%s  \u00b7  %s  \u00b7  %s" % (name, status, when))
            row.setWordWrap(True)
            row.setProperty("role", "body")
            row.setStyleSheet("font-size: 12px;")
            self._recent_box.addWidget(row)
