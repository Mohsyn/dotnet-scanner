"""Colours and stylesheet shared by every screen in the app.

Two palettes (light and dark) drive a single application stylesheet plus a
QPalette. Applying the palette as well as the stylesheet matters: on Windows
the OS dark theme otherwise hands widgets white text while our light
backgrounds stay light, which is why list text, checkboxes and line-edit text
used to vanish.
"""

from __future__ import annotations

from string import Template

from PySide6.QtGui import QColor, QPalette

LIGHT = {
    # brand / accent
    "accent": "#512bd4",
    "accent_hover": "#6d4bd8",
    "accent_dark": "#3f1fa8",
    "accent_soft": "#ece9f8",
    "on_accent": "#ffffff",
    # neutrals
    "page": "#f2f3f7",
    "surface": "#ffffff",
    "rail": "#f7f7fa",
    "input": "#ffffff",
    "alt": "#fafbfd",
    "section": "#f7f7fa",
    "section_text": "#475467",
    "text": "#1d2939",
    "body": "#475467",
    "muted": "#667085",
    "disabled": "#98a2b3",
    "border": "#d0d5dd",
    "selection": "#c7d2fe",
    "selection_text": "#111827",
    "hover": "#f5f6f8",
    "pressed": "#eceff4",
    "badge_bg": "#e4e7ec",
    "badge_text": "#344054",
    "skeleton": "#e4e7ec",
    # dark KPI tiles (kept as you styled them)
    "tile": "#686869",
    "tile_hover": "#7c7c7e",
    "on_tile": "#ffffff",
    "on_tile_muted": "#e8e8ea",
    # status
    "success": "#1a7f37",
    "success_bg": "#ecfdf3",
    "danger": "#b42318",
    "danger_bg": "#fef3f2",
    "warning": "#b54708",
    "warning_bg": "#fffaeb",
    "info": "#175cd3",
    "info_bg": "#eff8ff",
    # progress
    "progress_track": "#e6e1f7",
    "progress_chunk": "#9c80ee",
    "progress_text": "#241455",
}

DARK = {
    "accent": "#7c5cf0",
    "accent_hover": "#9277f5",
    "accent_dark": "#5b3ed6",
    "accent_soft": "#2a2350",
    "on_accent": "#ffffff",
    "page": "#12151b",
    "surface": "#1a1e26",
    "rail": "#151922",
    "input": "#222836",
    "alt": "#1e232d",
    "section": "#232a36",
    "section_text": "#b9c2d4",
    "text": "#e8ebf2",
    "body": "#c3cada",
    "muted": "#98a3b8",
    "disabled": "#6b7688",
    "border": "#333c4d",
    "selection": "#3b3470",
    "selection_text": "#f0f2ff",
    "hover": "#242a35",
    "pressed": "#2c3340",
    "badge_bg": "#2b3342",
    "badge_text": "#c7cfdd",
    "skeleton": "#2b3342",
    "tile": "#3a3f4b",
    "tile_hover": "#4a5060",
    "on_tile": "#ffffff",
    "on_tile_muted": "#d8dbe4",
    "success": "#4ade80",
    "success_bg": "#10291a",
    "danger": "#f87171",
    "danger_bg": "#2a1416",
    "warning": "#fbbf24",
    "warning_bg": "#2a2110",
    "info": "#60a5fa",
    "info_bg": "#101c2e",
    "progress_track": "#332b55",
    "progress_chunk": "#6b50d6",
    "progress_text": "#f5f3ff",
}

PALETTES = {"light": LIGHT, "dark": DARK}
_MODE = "light"


def set_mode(mode: str):
    global _MODE
    _MODE = mode if mode in PALETTES else "light"
    return _MODE


def mode() -> str:
    return _MODE


def c(key: str) -> str:
    """Current colour for a palette key."""
    return PALETTES[_MODE].get(key, "#000000")


def is_dark() -> bool:
    return _MODE == "dark"


_STYLESHEET = """
QMainWindow, QWidget#shell { background-color: $page; }
QWidget { color: $text; }

QLabel { color: $text; background: transparent; }
QLabel[role='muted'] { color: $muted; }
QLabel[role='mutedSmall'] { color: $muted; font-size: 11px; }
QLabel[role='body'] { color: $body; }
QLabel[role='bodySmall'] { color: $body; font-size: 11px; }
QLabel[role='strongBody'] { color: $body; font-size: 12px; font-weight: 600; }
QLabel[role='eyebrow'] { color: $muted; font-size: 11px; font-weight: 700; }
QLabel[role='hero'] { color: $accent; }
QLabel[role='summary'] { font-size: 14px; padding: 8px 0; }
QLabel#railTitle { color: $muted; font-size: 11px; font-weight: 700; }
QLabel#railHint { color: $muted; font-size: 10px; }
QLabel#badge { background-color: $badge_bg; color: $badge_text; border-radius: 9px;
  padding: 1px 7px; font-size: 11px; font-weight: 700; }
QLabel#badge[accent='true'] { background-color: $accent; color: $on_accent; }
QLabel#kindBadge { background-color: $accent; color: $on_accent; border-radius: 9px;
  padding: 2px 10px; font-size: 11px; font-weight: 700; }
QLabel#factsName { color: $muted; font-size: 11px; font-weight: 600; }
QLabel#factsValue { font-size: 12px; }
QLabel#detailHeading { font-size: 11px; font-weight: 700; }

/* -- surfaces ---------------------------------------------------------- */
QFrame#header { background-color: $surface; border-bottom: 1px solid $border; }
QFrame#hero { background-color: $surface; border: 1px solid $border; border-radius: 12px; }
QFrame#card { background-color: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#rail { background-color: $rail; border-right: 1px solid $border; }
QFrame#railSeparator { color: $border; background-color: $border; border: none; max-height: 1px; }
QGroupBox { font-size: 13px; font-weight: 700; color: $section_text;
  border: 1px solid $border; border-radius: 10px; margin-top: 14px;
  padding-top: 16px; background-color: $surface; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px;
  color: $section_text; background: transparent; }

/* -- navigation -------------------------------------------------------- */
QPushButton[nav='true'] { background: transparent; border: none;
  border-left: 3px solid transparent; text-align: left; padding: 8px 46px 8px 12px;
  border-radius: 6px; color: $section_text; font-size: 14px; font-weight: 600; }
QPushButton[nav='true']:hover { background-color: $hover; }
QPushButton[nav='true']:checked { background-color: $accent_soft; color: $accent;
  border-left: 3px solid $accent; }

/* -- buttons ----------------------------------------------------------- */
QPushButton { background-color: $surface; border: 1px solid $border; border-radius: 7px;
  padding: 6px 14px; color: $text; font-size: 13px; font-weight: 600; }
QPushButton:hover { background-color: $hover; border-color: $muted; }
QPushButton:pressed { background-color: $pressed; }
QPushButton:disabled { color: $disabled; background-color: $page; border-color: $border; }
QPushButton[flat='true'] { background: transparent; border: none; padding: 6px 10px;
  color: $body; }
QPushButton[flat='true']:hover { background-color: $hover; }
QPushButton#primary { font-size: 15px; font-weight: 700; padding: 9px 24px;
  border-radius: 8px; color: $on_accent; background-color: $accent;
  border: 1px solid $accent_dark; }
QPushButton#primary:hover { background-color: $accent_hover; }
QPushButton#primary:pressed { background-color: $accent_dark; }
QPushButton#primary:disabled { background-color: $border; border-color: $border;
  color: $disabled; }
QPushButton#primary[compact='true'] { padding: 6px 16px; font-size: 13px; }
QToolButton { background-color: $surface; border: 1px solid $border; border-radius: 7px;
  padding: 5px 10px; color: $text; font-size: 12px; font-weight: 600; }
QToolButton:hover { background-color: $hover; border-color: $muted; }
QToolButton:checked { background-color: $accent_soft; color: $accent;
  border-color: $accent; }
QToolButton::menu-indicator { image: none; }

/* -- lists and tables -------------------------------------------------- */
QTableWidget, QTableView, QListView, QTreeView {
  background-color: $surface; color: $text; border: 1px solid $border;
  border-radius: 8px; gridline-color: $border; font-size: 13px;
  alternate-background-color: $alt;
  selection-background-color: $selection; selection-color: $selection_text; }
QTableWidget::item, QTableView::item, QListView::item, QTreeView::item {
  color: $text; padding: 2px 4px; }
QTableWidget::item:selected, QTableView::item:selected,
QListView::item:selected, QTreeView::item:selected {
  background-color: $selection; color: $selection_text; }
QHeaderView::section { background-color: $section; color: $section_text;
  border: none; border-bottom: 1px solid $border; padding: 7px 8px;
  font-size: 12px; font-weight: 700; }
QHeaderView::section:disabled { color: $disabled; }
QTableCornerButton::section { background-color: $section; border: none; }

/* -- inputs ------------------------------------------------------------ */
QLineEdit, QSpinBox, QComboBox { background-color: $input; color: $text;
  border: 1px solid $border; border-radius: 7px; padding: 6px 10px;
  font-size: 13px; selection-background-color: $selection;
  selection-color: $selection_text; placeholder-text-color: $muted; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QLineEdit:read-only { color: $body; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background-color: $surface; color: $text;
  selection-background-color: $selection; selection-color: $selection_text; }
QCheckBox { color: $text; font-size: 13px; spacing: 8px; background: transparent; }
QCheckBox:disabled { color: $disabled; }
QCheckBox::indicator { width: 16px; height: 16px; }
QCheckBox::indicator:unchecked { border: 1px solid $muted; border-radius: 4px;
  background-color: $input; }
QTableWidget::indicator, QTableView::indicator { width: 16px; height: 16px; }
QTableWidget::indicator:unchecked, QTableView::indicator:unchecked {
  border: 1px solid $muted; border-radius: 3px; background-color: $input; }
QTextBrowser { background-color: $surface; color: $text; border: 1px solid $border;
  border-radius: 10px; padding: 10px 14px; }

/* -- scrolling --------------------------------------------------------- */
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget#qt_scrollarea_viewport { background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $border; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: $border; min-width: 24px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background-color: $border; }
QSplitter::handle:vertical { height: 3px; }

/* -- bars and popups --------------------------------------------------- */
QStatusBar { background-color: $surface; border-top: 1px solid $border; color: $body; }
QStatusBar QLabel { color: $body; }
QMenuBar { background-color: $surface; border-bottom: 1px solid $border; color: $text; }
QMenuBar::item { background: transparent; padding: 5px 10px; color: $text; }
QMenuBar::item:selected { background-color: $accent; color: $on_accent; }
QMenu { background-color: $surface; color: $text; border: 1px solid $border;
  padding: 4px; }
QMenu::item { padding: 5px 22px; border-radius: 4px; }
QMenu::item:selected { background-color: $accent; color: $on_accent; }
QMenu::separator { height: 1px; background-color: $border; margin: 4px 8px; }
QToolTip { background-color: $surface; color: $text; border: 1px solid $border;
  padding: 4px 6px; }
QProgressBar { border: 1px solid $border; border-radius: 6px; text-align: center;
  background-color: $progress_track; color: $progress_text;
  font-weight: 600; font-size: 11px; }
QProgressBar::chunk { background-color: $progress_chunk; border-radius: 4px; }
QDialog { background-color: $page; }
QMessageBox { background-color: $surface; }
QMessageBox QLabel { color: $text; }

/* -- banners ----------------------------------------------------------- */
QFrame#banner { border-radius: 8px; }
QFrame#banner[kind='info'] { background-color: $info_bg; border: 1px solid $info;
  border-left: 4px solid $info; }
QFrame#banner[kind='success'] { background-color: $success_bg; border: 1px solid $success;
  border-left: 4px solid $success; }
QFrame#banner[kind='warning'] { background-color: $warning_bg; border: 1px solid $warning;
  border-left: 4px solid $warning; }
QFrame#banner[kind='error'] { background-color: $danger_bg; border: 1px solid $danger;
  border-left: 4px solid $danger; }
QLabel#bannerTitle { background: transparent; font-weight: 700; font-size: 13px; }
QLabel#bannerTitle[kind='info'] { color: $info; }
QLabel#bannerTitle[kind='success'] { color: $success; }
QLabel#bannerTitle[kind='warning'] { color: $warning; }
QLabel#bannerTitle[kind='error'] { color: $danger; }
QLabel#bannerDetail { background: transparent; color: $body; }
QPushButton#bannerAction { background-color: $surface; border: 1px solid $border;
  padding: 5px 12px; }
QPushButton#bannerClose { background: transparent; border: none; color: $body;
  font-size: 14px; }
QPushButton#bannerClose:hover { background-color: $hover; border-radius: 6px; }

/* -- KPI tiles --------------------------------------------------------- */
QFrame#kpiTile { background-color: $tile; border-radius: 10px; border: none; }
QFrame#kpiTile[accent='true'] { background-color: $accent; }
QFrame#kpiTile:hover { background-color: $tile_hover; }
QFrame#kpiTile[accent='true']:hover { background-color: $accent_hover; }
"""


def stylesheet() -> str:
    return Template(_STYLESHEET).substitute(PALETTES[_MODE])


def palette(mode: str | None = None) -> QPalette:
    colours = PALETTES[mode or _MODE]
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: colours["page"],
        QPalette.ColorRole.WindowText: colours["text"],
        QPalette.ColorRole.Base: colours["input"],
        QPalette.ColorRole.AlternateBase: colours["alt"],
        QPalette.ColorRole.Text: colours["text"],
        QPalette.ColorRole.Button: colours["surface"],
        QPalette.ColorRole.ButtonText: colours["text"],
        QPalette.ColorRole.BrightText: colours["danger"],
        QPalette.ColorRole.Highlight: colours["accent"],
        QPalette.ColorRole.HighlightedText: colours["on_accent"],
        QPalette.ColorRole.ToolTipBase: colours["surface"],
        QPalette.ColorRole.ToolTipText: colours["text"],
        QPalette.ColorRole.PlaceholderText: colours["muted"],
        QPalette.ColorRole.Link: colours["accent"],
    }
    for role, value in roles.items():
        pal.setColor(role, QColor(value))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(colours["disabled"]))
    return pal


def apply(app, mode_name: str | None = None):
    """Apply a palette + full stylesheet to the running application."""
    if mode_name is not None:
        set_mode(mode_name)
    try:
        app.setStyle("Fusion")
    except Exception:  # pragma: no cover - never fatal
        pass
    app.setPalette(palette())
    app.setStyleSheet(stylesheet())
    return _MODE
