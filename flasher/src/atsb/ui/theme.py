# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Colours, sizes and style sheet of the interface, light and dark.

Amber is for the button that writes and for warnings, nothing else; a step that writes nothing is a light button. Green is a tick or a box that is there, red a fault. All the rest is
grey, also the chosen row. The colours are module variables that `apply` replaces when the system changes its appearance: read them as
`theme.X` at the moment of drawing, never keep a copy.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from ..platform.paths import asset

# -- colour ---------------------------------------------------------------------------------------
DARK = {
    "WINDOW": "#242426", "BAR": "#2a2a2c", "BAR_LINE": "#1a1a1b", "SURFACE": "#1d1d1f", "FRAME": "#38383c", "LINE": "#2e2e31",
    "SELECTED": "#37373b", "HOVER": "#262629", "CONTROL": "#47474c", "CONTROL_HOVER": "#525258", "CONTROL_PRESSED": "#3d3d42", "CONTROL_OFF": "#333336",
    "TEXT": "#e9e9eb", "TEXT_SECONDARY": "#b4b4b9", "TEXT_TERTIARY": "#96969c", "TEXT_OFF": "#77777d",
    "ACCENT": "#f0ad22", "ACCENT_HOVER": "#f9bb3a", "ACCENT_PRESSED": "#d99a14", "ON_ACCENT": "#1b1400",
    "GREEN": "#34c759", "AMBER": "#f0ad22", "RED": "#ff5a50", "TRACK": "#3d3d41",
    "CARD": "#3a3a3e", "CARD_LINE": "#515156", "SWITCH": "#1a1a1c", "SWITCH_LINE": "#3a3a3e", "SWITCH_ON": "#4a4a4f"}
LIGHT = {
    "WINDOW": "#f5f5f7", "BAR": "#ececef", "BAR_LINE": "#d2d2d7", "SURFACE": "#ffffff", "FRAME": "#d2d2d7", "LINE": "#e5e5e9",
    "SELECTED": "#e6e6eb", "HOVER": "#f4f4f7", "CONTROL": "#d9d9de", "CONTROL_HOVER": "#cfcfd5", "CONTROL_PRESSED": "#c3c3ca", "CONTROL_OFF": "#e6e6ea",
    "TEXT": "#1d1d1f", "TEXT_SECONDARY": "#48484d", "TEXT_TERTIARY": "#66666c", "TEXT_OFF": "#8e8e94",
    "ACCENT": "#f0ad22", "ACCENT_HOVER": "#f9bb3a", "ACCENT_PRESSED": "#d99a14", "ON_ACCENT": "#1b1400",
    "GREEN": "#1f8a41", "AMBER": "#8f6000", "RED": "#cc2a1e", "TRACK": "#d2d2d7",
    "CARD": "#ffffff", "CARD_LINE": "#c6c6cc", "SWITCH": "#e2e2e7", "SWITCH_LINE": "#cdcdd3", "SWITCH_ON": "#ffffff"}
globals().update(DARK)

def status_colour(status: str) -> str:
    return {"ok": GREEN, "warning": AMBER, "blocked": RED}.get(status, TEXT_TERTIARY)  # noqa: F821 - set above


# -- type -----------------------------------------------------------------------------------------
# The font of the system: San Francisco on the Mac, Segoe UI on Windows. Sizes in logical pixels, so they scale with the display.
WINDOWS = sys.platform == "win32"
FONT_FAMILY = "Segoe UI" if WINDOWS else None          # None: the system font of the platform
FONT = 13                                              # interface text
FONT_SMALL = 11                                        # names of facts, log
FONT_TITLE = 19                                        # name of the box, page title
WEIGHT = 600

# -- geometry -------------------------------------------------------------------------------------
S1, S2, S3, S4 = 4, 8, 12, 16
MARGIN = 24               # page edges
HEADER = 58               # line with the name of the box
ROW = 38                  # one firmware
ACTION_BAR = 64           # bottom of every page
CONTROL_HEIGHT = 32
RADIUS = 6
MARK = 13                 # tick, triangle, cross

QSS = """
* { color: {TEXT}; }
QMainWindow, QDialog, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget { background: {WINDOW}; border: none; }
QFrame#line { background: {LINE}; border: none; }
QWidget#actionbar { background: {BAR}; border-top: 1px solid {BAR_LINE}; }
QFrame#table { background: {SURFACE}; border: 1px solid {FRAME}; border-radius: {RADIUS}px; }
QFrame#card { background: {CARD}; border: 1px solid {CARD_LINE}; border-radius: 8px; }
QFrame#drop { background: transparent; border: 1px dashed {CARD_LINE}; border-radius: 8px; }
QFrame#drop[hot="true"] { background: {SURFACE}; border-color: {TEXT}; }
QFrame#switch { background: {SWITCH}; border: 1px solid {SWITCH_LINE}; border-radius: 7px; }
QLabel { background: transparent; }
QLabel[role="secondary"] { color: {TEXT_SECONDARY}; }
QLabel[role="tertiary"], QLabel[role="key"] { color: {TEXT_TERTIARY}; }
QLabel[role="small"] { color: {TEXT_TERTIARY}; font-size: {FONT_SMALL}px; }
QLabel[role="title"] { font-size: {FONT_TITLE}px; font-weight: {WEIGHT}; }
QLabel[role="strong"] { font-weight: {WEIGHT}; }
QLabel[role="name"] { font-weight: 500; }
QLabel[role="ok"] { color: {GREEN}; }
QLabel[role="warning"] { color: {AMBER}; }
QLabel[role="blocked"] { color: {RED}; }

QPushButton { background: {CONTROL}; border: none; border-radius: {RADIUS}px; padding: 0 {S4}px; min-height: {CONTROL_HEIGHT}px;
    min-width: 72px; font-weight: {WEIGHT}; }
QPushButton[wide="true"] { min-width: 122px; }
QPushButton:hover { background: {CONTROL_HOVER}; }
QPushButton:pressed { background: {CONTROL_PRESSED}; }
QPushButton:disabled { background: {CONTROL_OFF}; color: {TEXT_OFF}; }
QPushButton[role="primary"] { background: {ACCENT}; color: {ON_ACCENT}; }
QPushButton[role="primary"]:hover { background: {ACCENT_HOVER}; }
QPushButton[role="primary"]:pressed { background: {ACCENT_PRESSED}; }
QPushButton[role="primary"]:disabled { background: {CONTROL_OFF}; color: {TEXT_OFF}; }
QPushButton[role="segment"] { background: transparent; border-radius: 5px; padding: 0; min-height: 26px; min-width: 96px; font-weight: 500;
    color: {TEXT_TERTIARY}; }
QPushButton[role="segment"][narrow="true"] { min-width: 50px; max-width: 50px; }
QPushButton[role="segment"]:hover { color: {TEXT}; }
QPushButton[role="segment"]:checked { color: {TEXT}; }
QPushButton[role="segment"]:disabled { color: {TEXT_OFF}; }
QPushButton[role="next"] { background: {TEXT}; color: {WINDOW}; }
QPushButton[role="next"]:hover { background: {TEXT_SECONDARY}; }
QPushButton[role="next"]:pressed { background: {TEXT_TERTIARY}; }
QPushButton[role="next"]:disabled { background: {CONTROL_OFF}; color: {TEXT_OFF}; }
QPushButton[role="small"] { min-height: 24px; min-width: 92px; padding: 0 {S2}px; font-weight: 500; }
QPushButton[role="link"] { background: transparent; color: {TEXT_SECONDARY}; padding: 0; min-width: 0; font-weight: 400;
    text-decoration: underline; }
QPushButton[role="link"]:hover { color: {TEXT}; }

QCheckBox { spacing: {S2}px; background: transparent; min-height: 22px; }
QCheckBox:disabled { color: {TEXT_OFF}; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid {TEXT_TERTIARY}; border-radius: 3px; background: {SURFACE}; }
QCheckBox::indicator:checked { background: {TEXT}; border-color: {TEXT}; image: url({CHECK}); }

QProgressBar { background: {TRACK}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: {TEXT}; border-radius: 3px; }
QPlainTextEdit, QTextBrowser, QTreeWidget { background: {SURFACE}; border: 1px solid {FRAME}; border-radius: {RADIUS}px;
    selection-background-color: {CONTROL}; selection-color: {TEXT}; alternate-background-color: {WINDOW}; }
QTextBrowser#guide { background: transparent; border: none; }
QTreeWidget::item { padding: 3px; }
QTreeWidget::item:selected { background: {SELECTED}; color: {TEXT}; }
QHeaderView::section { background: {SURFACE}; border: none; border-bottom: 1px solid {LINE}; padding: {S1}px {S2}px;
    color: {TEXT_TERTIARY}; font-size: {FONT_SMALL}px; }
QComboBox, QLineEdit { background: {SURFACE}; border: 1px solid {FRAME}; border-radius: {RADIUS}px; padding: 0 {S2}px;
    min-height: 28px; selection-background-color: {CONTROL}; selection-color: {TEXT}; }
QComboBox { padding: 0 {S2}px 0 10px; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: none; }
QLineEdit:hover, QComboBox:hover { border-color: {CARD_LINE}; }
QComboBox QAbstractItemView { background: {CARD}; selection-background-color: {CONTROL}; selection-color: {TEXT}; }

QMenuBar { background: {BAR}; border-bottom: 1px solid {BAR_LINE}; }
QMenuBar::item { background: transparent; padding: {S1}px {S2}px; }
QMenuBar::item:selected { background: {SELECTED}; }
QMenuBar::item:disabled { color: {TEXT_OFF}; }
QMenu { background: {CARD}; border: 1px solid {CARD_LINE}; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 6px {S3}px 6px 28px; border-radius: 5px; }
QMenu::item:selected { background: {CONTROL_HOVER}; }
QMenu::item:disabled { color: {TEXT_OFF}; }
QMenu::indicator { width: 13px; height: 13px; left: 9px; }
QMenu::indicator:checked { image: url({TICK}); }
QMenu::separator { height: 1px; background: {CARD_LINE}; margin: {S1}px {S2}px; }

QScrollBar:vertical { background: transparent; width: 10px; padding-left: 2px; }
QScrollBar::handle:vertical { background: {CONTROL}; border-radius: 3px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 10px; padding-top: 2px; }
QScrollBar::handle:horizontal { background: {CONTROL}; border-radius: 3px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QAbstractScrollArea::corner { background: transparent; }
QToolTip { background: {CARD}; color: {TEXT}; border: 1px solid {CARD_LINE}; padding: {S1}px; }
"""


def style_sheet() -> str:
    """The sheet with the colours of now. Names in braces are the variables of this module."""
    sheet, names = QSS, {k: v for k, v in globals().items() if k.isupper() and isinstance(v, (str, int))}
    light = WINDOW == LIGHT["WINDOW"]                # noqa: F821 - set above
    # In a filled box the tick has the colour of the page, in a menu that of the words.
    names |= {"CHECK": asset("check-dark.png" if light else "check.png").as_posix(),
              "TICK": asset("check.png" if light else "check-dark.png").as_posix()}
    for name, value in names.items():
        sheet = sheet.replace("{" + name + "}", str(value))
    return sheet


def tabular(font: QFont) -> QFont:
    """Figures of equal width, so that versions and block counts stand one below the other and do not dance."""
    if hasattr(font, "setFeature"):
        font.setFeature(QFont.Tag("tnum"), 1)
    return font


def apply(app: QApplication, light: bool) -> None:
    """Take the light or the dark colours, for every widget that is there and those that come."""
    globals().update(LIGHT if light else DARK)
    palette = QPalette()
    for role, colour in ((QPalette.Window, "WINDOW"), (QPalette.Base, "SURFACE"), (QPalette.Text, "TEXT"),
                         (QPalette.WindowText, "TEXT"), (QPalette.PlaceholderText, "TEXT_TERTIARY"), (QPalette.Button, "SURFACE"),
                         (QPalette.ButtonText, "TEXT"), (QPalette.Highlight, "CONTROL"), (QPalette.HighlightedText, "TEXT"),
                         (QPalette.Link, "TEXT")):
        palette.setColor(role, QColor(globals()[colour]))
    app.setPalette(palette)
    app.setStyleSheet(style_sheet())
    for w in app.allWidgets():
        w.update()


def follow_system(app: QApplication) -> None:
    """Light or dark as the system is, also when it changes while the program runs."""
    hints = app.styleHints()
    apply(app, hints.colorScheme() is Qt.ColorScheme.Light)
    hints.colorSchemeChanged.connect(lambda scheme: apply(app, scheme is Qt.ColorScheme.Light))
