"""Persistent application chrome: header, navigation rail, page stack.

The shell is built once. Pages are added to a QStackedWidget and switched by
the rail; the shell owns no application state beyond which page is showing and
which badges/banners are visible.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .widgets.banner import Banner

SP = QStyle.StandardPixmap

NAV_ITEMS = [
    ("overview", "Overview", SP.SP_DesktopIcon),
    ("apps", "Detected apps", SP.SP_DirIcon),
    ("installed", "Installed versions", SP.SP_DriveHDIcon),
    ("history", "History", SP.SP_BrowserReload),
    ("separator", "", None),
    ("settings", "Settings", SP.SP_FileDialogDetailedView),
    ("separator", "", None),
    ("about", "About", SP.SP_MessageBoxInformation),
]


class HeaderBar(QFrame):
    """Product identity plus the always-available global actions."""

    refresh_requested = Signal()
    load_requested = Signal()
    theme_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("header")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(12)

        self.logo_label = QLabel()
        self.logo_label.setFixedSize(44, 44)
        layout.addWidget(self.logo_label, 0, Qt.AlignmentFlag.AlignVCenter)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_label = QLabel("Dotnet Scanner")
        title_font = title_label.font()
        title_font.setBold(True)
        title_font.setPointSize(15)
        title_label.setFont(title_font)
        title_row.addWidget(title_label)
        by_label = QLabel("by mohsyn")
        by_font = by_label.font()
        by_font.setPointSize(9)
        by_font.setItalic(True)
        by_label.setFont(by_font)
        by_label.setProperty("role", "mutedSmall")
        title_row.addWidget(by_label, 0, Qt.AlignmentFlag.AlignBottom)
        title_row.addStretch(1)
        titles.addLayout(title_row)

        self.subtitle_label = QLabel("Find deployed .NET apps, then retire the runtimes nothing uses.")
        self.subtitle_label.setProperty("role", "mutedSmall")
        titles.addWidget(self.subtitle_label)
        layout.addLayout(titles, 1)

        self.refresh_button = QPushButton("Refresh versions")
        self.refresh_button.setIcon(
            QApplication.style().standardIcon(SP.SP_BrowserReload)
        )
        self.refresh_button.setFixedHeight(30)
        self.refresh_button.setToolTip(
            "Re-read installed runtimes and SDKs from disk, then re-evaluate which are unused."
        )
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        layout.addWidget(self.refresh_button)

        self.load_results_button = QPushButton("Load previous results")
        self.load_results_button.setIcon(
            QApplication.style().standardIcon(SP.SP_DialogOpenButton)
        )
        self.load_results_button.setFixedHeight(30)
        self.load_results_button.setToolTip(
            "Reload the apps from the last drive scan without scanning again."
        )
        self.load_results_button.clicked.connect(self.load_requested.emit)
        layout.addWidget(self.load_results_button)

        # Tiny light/dark switch. The check state means "dark mode is on".
        self.theme_button = QToolButton()
        self.theme_button.setText("Dark")
        self.theme_button.setCheckable(True)
        self.theme_button.setFixedHeight(30)
        self.theme_button.setToolTip("Switch between light and dark mode")
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.toggled.connect(self.theme_toggled.emit)
        layout.addWidget(self.theme_button)

    def set_theme_mode(self, mode: str):
        dark = str(mode).lower() == "dark"
        self.theme_button.blockSignals(True)
        self.theme_button.setChecked(dark)
        self.theme_button.setText("Dark" if not dark else "Light")
        self.theme_button.blockSignals(False)


class _NavItem(QPushButton):
    """Rail row: label, optional icon, optional right-aligned count badge."""

    def __init__(self, key: str, label: str, icon=None, parent=None):
        super().__init__(label, parent)
        self.key = key
        self.setCheckable(True)
        self.setProperty("nav", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if icon is not None:
            self.setIcon(QApplication.style().standardIcon(icon))
            self.setIconSize(QSize(16, 16))
        self._badge = QLabel(self)
        self._badge.setObjectName("badge")
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._badge.hide()

    def set_badge(self, count, accent: bool = False):
        if count is None:
            self._badge.hide()
            return
        try:
            value = int(count)
        except (TypeError, ValueError):
            value = 0
        if value <= 0:
            self._badge.hide()
            return
        text = "{:,}".format(value)
        self._badge.setText(text)
        self._badge.setProperty("accent", bool(accent))
        self._badge.style().unpolish(self._badge)
        self._badge.style().polish(self._badge)
        self._badge.setFixedHeight(18)
        self._badge.setFixedWidth(max(self._badge.sizeHint().width() + 6, 20))
        self._badge.show()
        self._place_badge()

    def badge_value(self):
        return "" if self._badge.isHidden() else self._badge.text()

    def _place_badge(self):
        if self._badge.isHidden():
            return
        self._badge.move(
            self.width() - self._badge.width() - 10,
            (self.height() - self._badge.height()) // 2,
        )

    def resizeEvent(self, event):  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._place_badge()


class NavRail(QFrame):
    """Vertical navigation with badges; one section always checked."""

    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("rail")
        self.setFixedWidth(224)
        self._items: dict[str, _NavItem] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 14, 10, 14)
        layout.setSpacing(4)

        title = QLabel("WORKSPACE")
        title.setObjectName("railTitle")
        layout.addWidget(title)
        layout.addSpacing(6)

        for key, label, icon in NAV_ITEMS:
            if key == "separator":
                line = QFrame()
                line.setObjectName("railSeparator")
                line.setFrameShape(QFrame.Shape.HLine)
                layout.addSpacing(8)
                layout.addWidget(line)
                layout.addSpacing(8)
                continue
            item = _NavItem(key, label, icon)
            item.clicked.connect(lambda _checked=False, k=key: self.selected.emit(k))
            self._group.addButton(item)
            self._items[key] = item
            layout.addWidget(item)

        layout.addStretch(1)

        hint = QLabel("Ctrl+K  search apps")
        hint.setObjectName("railHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        self._hint = hint

    def select(self, key: str):
        item = self._items.get(key)
        if item is None:
            return
        item.blockSignals(True)
        item.setChecked(True)
        item.blockSignals(False)

    def set_badge(self, key: str, count, accent: bool = False):
        item = self._items.get(key)
        if item is not None:
            item.set_badge(count, accent)

    def item(self, key: str):
        return self._items.get(key)


class AppShell(QWidget):
    """Header + rail + page stack + banner slot. Built once by MainWindow."""

    page_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("shell")
        self._pages: dict[str, int] = {}
        self._keys: dict[int, str] = {}
        self._banners: dict[str, Banner] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = HeaderBar()
        outer.addWidget(self.header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = NavRail()
        body.addWidget(self.rail)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        self._banner_host = QWidget()
        self._banner_layout = QVBoxLayout(self._banner_host)
        self._banner_layout.setContentsMargins(18, 12, 18, 0)
        self._banner_layout.setSpacing(8)
        self._banner_host.hide()
        right.addWidget(self._banner_host)

        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        body.addLayout(right, 1)
        outer.addLayout(body, 1)

        self.rail.selected.connect(self.show_page)

    # -- pages -------------------------------------------------------------

    def add_page(self, key: str, widget: QWidget):
        index = self.stack.addWidget(widget)
        self._pages[key] = index
        self._keys[index] = key
        if len(self._pages) == 1:
            self.rail.select(key)

    def show_page(self, key: str):
        index = self._pages.get(key)
        if index is None:
            return
        self.stack.setCurrentIndex(index)
        self.rail.select(key)
        self.page_changed.emit(key)

    def current_page(self) -> str:
        return self._keys.get(self.stack.currentIndex(), "")

    # -- badges ------------------------------------------------------------

    def set_badge(self, key: str, count, accent: bool = False):
        self.rail.set_badge(key, count, accent)

    # -- banners -----------------------------------------------------------

    def show_banner(self, key: str, kind: str, title: str, detail: str = "",
                    actions=(), dismissible: bool = True) -> Banner:
        """Add or replace a banner; actions are (label, slot[, primary]) tuples."""
        self.hide_banner(key)
        banner = Banner(kind, title, detail, dismissible)
        for spec in actions:
            label, slot = spec[0], spec[1]
            primary = bool(spec[2]) if len(spec) > 2 else False
            banner.add_action(label, slot, primary)
        banner.dismissed.connect(lambda k=key: self.hide_banner(k))
        self._banner_layout.addWidget(banner)
        self._banners[key] = banner
        self._banner_host.show()
        return banner

    def hide_banner(self, key: str):
        banner = self._banners.pop(key, None)
        if banner is None:
            return
        self._banner_layout.removeWidget(banner)
        banner.setParent(None)
        banner.deleteLater()
        if not self._banners:
            self._banner_host.hide()

    def has_banner(self, key: str) -> bool:
        return key in self._banners
