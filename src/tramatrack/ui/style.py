"""Colors and Qt style sheet taken from the approved prototype."""

import re

BACKGROUND = "#F6F1E9"
SIDEBAR = "#EFE8DC"
SURFACE = "#FBF8F3"
BORDER = "#E1D7C6"
TEXT = "#2E2A26"
MUTED = "#6B635A"
ACCENT = "#A04A28"
ACCENT_HOVER = "#8C3F21"
FOCUS = "#4F6B58"
CONTROL_BORDER = "#D8CCB8"
STRONG_BORDER = "#8F8472"
"""Edges and tracks that must be seen to be used: 3:1 or more on the white and
cream backgrounds (RNF10)."""
BASE_TEXT_PX = 15
"""Body text size in the prototype, before "Tamanho do texto"."""

STYLE_SHEET = f"""
QMainWindow, QStackedWidget {{
    background: {BACKGROUND};
}}
QDialog {{
    background: {SURFACE};
}}
QToolTip {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
QWidget {{
    color: {TEXT};
    font-size: {BASE_TEXT_PX}px;
}}
QFrame#sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {BORDER};
}}
QLabel[role="brand"] {{
    font-family: Georgia;
    font-size: 22px !scale-free;
    font-weight: 600;
    padding: 0;
}}
QLabel[role="heading"] {{
    font-family: Georgia;
    font-size: 30px;
    font-weight: 600;
}}
QLabel[role="muted"] {{
    color: {MUTED};
}}
QLabel[role="step"] {{
    color: {MUTED};
}}
QLabel[role="step"][current="true"] {{
    color: {TEXT};
    font-weight: 700;
}}
QFrame#dropArea {{
    background: {SURFACE};
    border: 2px dashed {BORDER};
    border-radius: 10px;
}}
QPushButton {{
    min-height: 44px;
    padding: 0 20px;
    border-radius: 8px;
    border: 1px solid {BORDER};
    background: {SURFACE};
}}
/* The focus ring of the app takes the place of the one Qt draws inside. */
QPushButton {{
    outline: none;
}}
QPushButton:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="primary"] {{
    border: none;
    background: {ACCENT};
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton[role="primary"]:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton[role="nav"] {{
    text-align: left;
    padding: 0 12px;
    border: 1px solid transparent;
    background: transparent;
}}
QPushButton[role="nav"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="nav"]:checked {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    font-weight: 700;
}}
QPushButton[role="nav-secondary"] {{
    text-align: left;
    padding: 0 12px;
    border: 1px solid transparent;
    background: transparent;
    color: {MUTED};
}}
QPushButton[role="nav-secondary"]:checked {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    color: {TEXT};
    font-weight: 700;
}}
QLabel[role="section"] {{
    color: {MUTED};
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.6px;
    padding: 0 12px 8px 12px;
}}
QPushButton[role="folder"], QPushButton[role="folder-new"] {{
    min-height: 40px;
    max-height: 40px;
    padding: 0 12px;
    border: 1px solid transparent;
    background: transparent;
    text-align: left;
}}
QPushButton[role="folder"]:hover, QPushButton[role="folder-new"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="folder"]:checked {{
    background: {SURFACE};
    border: 1px solid {BORDER};
}}
QPushButton[role="folder-new"] {{
    color: {MUTED};
}}
QLabel[role="folder-name"][current="true"] {{
    font-weight: 700;
}}
QPushButton[role="folder-more"] {{
    min-height: 30px;
    max-height: 30px;
    min-width: 30px;
    max-width: 30px;
    padding: 0;
    border: 1px solid transparent;
    border-radius: 6px;
    background: transparent;
    color: {MUTED};
    font-size: 18px;
}}
QPushButton[role="folder-more"]:hover {{
    background: {SIDEBAR};
    color: {TEXT};
}}
QLineEdit[role="folder-field"] {{
    min-height: 34px;
    padding: 0 10px;
    border: 1px solid {FOCUS};
    border-radius: 6px;
    background: #FFFFFF;
    selection-background-color: {FOCUS};
    selection-color: #FFFFFF;
}}
QLineEdit#colorName {{
    min-height: 34px;
    margin: 7px 0;
    padding: 0 8px;
    border: 1px solid {STRONG_BORDER};
    border-radius: 6px;
    background: #FFFFFF;
    selection-background-color: {FOCUS};
    selection-color: #FFFFFF;
}}
QLineEdit#colorName:focus {{
    border: 1px solid {FOCUS};
}}
QLineEdit[role="search"], QComboBox[role="status-filter"] {{
    min-height: 40px;
    padding: 0 10px;
    border: 1px solid {BORDER};
    border-radius: 8px;
    background: #FFFFFF;
    selection-background-color: {FOCUS};
    selection-color: #FFFFFF;
}}
QLineEdit[role="search"]:focus, QComboBox[role="status-filter"]:focus {{
    border: 1px solid {FOCUS};
}}
QLabel[role="hint"] {{
    color: {MUTED};
    font-size: 13px;
}}
QLabel[role="estimate"] {{
    padding: 14px 16px;
    border: 1px solid {BORDER};
    border-radius: 10px;
    background: {SURFACE};
}}
QLabel[role="summary"] {{
    font-weight: 700;
}}
QTableWidget#colorTable {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QTableWidget#colorTable::item {{
    padding: 0 16px;
    border-bottom: 1px solid #F0EAE0;
}}
QTableWidget#colorTable QHeaderView::section {{
    min-height: 38px;
    padding: 0 16px;
    border: none;
    border-bottom: 1px solid {BORDER};
    background: {SURFACE};
    color: {MUTED};
    font-size: 13px;
    font-weight: 700;
}}
QSlider::groove:horizontal {{
    height: 4px;
    border-radius: 2px;
    background: {STRONG_BORDER};
}}
QSlider::sub-page:horizontal {{
    border-radius: 2px;
    background: {FOCUS};
}}
QSlider::handle:horizontal {{
    width: 18px;
    height: 18px;
    margin: -7px 0;
    border-radius: 9px;
    border: 1px solid {FOCUS};
    background: #FFFFFF;
}}
QLabel[role="error"] {{
    color: {ACCENT};
    font-size: 13px;
}}
QPushButton[role="link"] {{
    border: none;
    background: transparent;
    color: {ACCENT};
    padding: 0;
    text-align: left;
}}
QPushButton[role="link"]:hover {{
    color: {ACCENT_HOVER};
}}
QPushButton[role="session-text"] {{
    min-height: 26px;
    padding: 0 4px;
    border: none;
    background: transparent;
    color: {MUTED};
    font-size: 13px;
    text-decoration: underline;
}}
QPushButton[role="session-text"]:hover {{
    color: {TEXT};
}}
QFrame#sessionPopup, QFrame#shortcutsPopup {{
    background: {SURFACE};
    border: 1px solid {CONTROL_BORDER};
    border-radius: 10px;
}}
QScrollArea#cardsScroll, QScrollArea#cardsScroll > QWidget > QWidget {{
    background: transparent;
}}
QToolButton[role="photo"] {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QToolButton[role="photo"]:hover, QToolButton[role="photo"]:focus {{
    border-color: #C9BBA4;
}}
QFrame#projectCard {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#projectCard:hover, QFrame#projectCard:focus {{
    border-color: #C9BBA4;
}}
QLabel[role="card-name"] {{
    font-family: Georgia;
    font-size: 19px;
    font-weight: 600;
}}
QPushButton[role="card-more"] {{
    min-height: 34px;
    max-height: 34px;
    min-width: 34px;
    max-width: 34px;
    padding: 0;
    border: 1px solid transparent;
    border-radius: 8px;
    background: transparent;
    color: {MUTED};
    font-size: 20px;
}}
QPushButton[role="card-more"]:hover {{
    background: {SIDEBAR};
    color: {TEXT};
}}
QProgressBar {{
    border: none;
    border-radius: 3px;
    background: #E8E0D2;
}}
QProgressBar::chunk {{
    border-radius: 3px;
    background: {ACCENT};
}}
QMenu {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    min-height: 26px;
    padding: 4px 16px 4px 10px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {BACKGROUND};
    color: {TEXT};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 6px 4px;
}}
QPushButton[role="menu-danger"] {{
    min-height: 34px;
    padding: 0 10px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: {ACCENT};
    text-align: left;
}}
QPushButton[role="menu-danger"]:hover, QPushButton[role="menu-danger"]:focus {{
    background: {BACKGROUND};
}}
QFrame#toast {{
    background: {TEXT};
    border-radius: 10px;
}}
QFrame#toast QLabel {{
    color: #FFFFFF;
}}
QPushButton[role="toast"] {{
    min-height: 34px;
    padding: 0 12px;
    border: 1px solid rgba(255, 255, 255, 0.4);
    border-radius: 6px;
    background: transparent;
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton[role="toast"]:hover, QPushButton[role="toast-close"]:hover {{
    background: rgba(255, 255, 255, 0.12);
}}
QFrame#doubtNotice, QFrame#legendNotice, QFrame#similarNotice,
QFrame#leftOutNotice, QFrame#updateNotice {{
    background: #FBEFD9;
    border: 1px solid #E8CF9B;
    border-radius: 10px;
}}
QFrame#doubtNotice[done="true"] {{
    background: #EEF3EE;
    border: 1px solid #BFD0C3;
}}
QFrame#doubtNotice[done="true"] QLabel[role="note-icon"] {{
    color: {FOCUS};
}}
QFrame#doubtNotice[done="true"] QPushButton[role="note"] {{
    border-color: #8FA896;
}}
QLabel[role="note-icon"] {{
    color: #8A6414;
    font-size: 18px;
    font-weight: 700;
}}
QScrollArea#leftOutScroll, QScrollArea#leftOutScroll > QWidget > QWidget {{
    background: transparent;
}}
QPushButton[role="note-close"] {{
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
    padding: 0;
    border: 1px solid transparent;
    border-radius: 6px;
    background: transparent;
    color: #8A6414;
    font-size: 20px;
}}
QPushButton[role="note-close"]:hover, QPushButton[role="note-close"]:focus {{
    border-color: #C9A65A;
}}
QPushButton[role="note"] {{
    min-height: 36px;
    padding: 0 14px;
    border: 1px solid #C9A65A;
    background: #FFFFFF;
}}
QPushButton[role="note"]:hover {{
    background: {BACKGROUND};
}}
QFrame#reviewPanel {{
    background: {SURFACE};
    border-left: 1px solid {BORDER};
}}
QFrame#reviewFooter {{
    background: {SURFACE};
    border-top: 1px solid {BORDER};
}}
QLabel[role="panel-heading"] {{
    font-family: Georgia;
    font-size: 20px;
    font-weight: 600;
}}
QFrame#reviewCard {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#reviewDone {{
    background: #EEF3EE;
    border: 1px solid #C5D3C7;
    border-radius: 10px;
}}
QPushButton[role="link-quiet"] {{
    min-height: 0;
    padding: 0;
    border: none;
    background: transparent;
    color: {FOCUS};
    font-size: 14px;
    text-decoration: underline;
}}
QListWidget#doubtPoints {{
    background: transparent;
    border: none;
}}
QListWidget#doubtPoints::item {{
    min-height: 30px;
    padding: 0 10px;
    border: 1px solid #D9B26A;
    border-radius: 15px;
    font-size: 13px;
}}
QListWidget#doubtPoints::item:selected {{
    background: {TEXT};
    color: #FFFFFF;
    border: 1px solid {TEXT};
}}
QFrame#projectHeader {{
    background: {SURFACE};
    border-bottom: 1px solid {BORDER};
}}
QFrame#projectFooter {{
    background: {SURFACE};
    border-top: 1px solid {BORDER};
}}
QLabel[role="section"] {{
    color: {MUTED};
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel[role="card-title"] {{
    font-weight: 700;
}}
QPushButton#colorCard {{
    min-height: 64px;
    max-height: 64px;
    padding: 0;
    text-align: left;
    background: {BACKGROUND};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QPushButton#colorCard[tall="true"] {{
    min-height: 92px;
    max-height: 92px;
}}
QPushButton#colorCard:hover {{
    border-color: #C9BBA4;
}}
QPushButton#colorCard:checked {{
    background: #EEF3EE;
    border: 2px solid {FOCUS};
}}
QPushButton#colorCard:checked QProgressBar[role="card-bar"]::chunk {{
    background: {FOCUS};
}}
QPushButton[role="card-line"] {{
    min-height: 24px;
    max-height: 24px;
    padding: 0 10px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: 6px;
    background: #FFFFFF;
    font-size: 13px;
}}
QPushButton[role="all-colors"] {{
    min-width: 128px;
    min-height: 30px;
    max-height: 30px;
    padding: 0 12px;
    border: 1px solid {CONTROL_BORDER};
    background: {SURFACE};
}}
QPushButton[role="all-colors"]:checked {{
    background: {FOCUS};
    border-color: {FOCUS};
    color: #FFFFFF;
    font-weight: 700;
}}
QProgressBar[role="card-bar"] {{
    border-radius: 2px;
    background: #E8E0D2;
}}
QProgressBar[role="card-bar"]::chunk {{
    border-radius: 2px;
    background: #9C9384;
}}
QFrame#sidePanel {{
    background: {SURFACE};
    border-left: 1px solid {BORDER};
}}
QLabel[role="project-name"] {{
    font-family: Lora, Georgia;
    font-size: 21px;
    font-weight: 600;
}}
QLabel[role="credit"] {{
    color: {MUTED};
    font-size: 13px;
}}
QPushButton[role="back"] {{
    min-height: 40px;
    max-height: 40px;
    padding: 0 10px;
    border: none;
    background: transparent;
}}
QPushButton[role="back"]:hover, QPushButton[role="header"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="header"] {{
    min-height: 40px;
    max-height: 40px;
    padding: 0 14px;
    border: 1px solid {CONTROL_BORDER};
}}
QPushButton[role="session"] {{
    min-height: 24px;
    max-height: 24px;
    padding: 0 12px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: 6px;
    font-size: 13px;
}}
QPushButton[role="icon"] {{
    min-height: 40px;
    max-height: 40px;
    padding: 0;
    border: 1px solid {CONTROL_BORDER};
    font-size: 20px;
}}
QPushButton[role="icon"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="icon"]:disabled {{
    color: #9C9384;
}}
QPushButton[role="segment"] {{
    min-height: 40px;
    max-height: 40px;
    padding: 0 14px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: 0;
    background: {SURFACE};
}}
QPushButton[role="segment"]:checked {{
    background: {FOCUS};
    color: #FFFFFF;
    font-weight: 700;
}}
QLabel[role="key"] {{
    color: {MUTED};
    font-size: 13px;
    font-weight: 700;
}}
QLabel[role="footer"] {{
    color: {MUTED};
    font-size: 14px;
}}
QLabel[role="big"] {{
    font-size: 52px;
    font-weight: 700;
}}
QLabel[role="fact"] {{
    font-size: 19px;
    font-weight: 700;
}}
QScrollArea#importScroll, QScrollArea#importScroll > QWidget > QWidget,
QScrollArea#historyScroll, QScrollArea#historyScroll > QWidget > QWidget {{
    background: transparent;
}}
QScrollArea#cardsScroll QScrollBar:vertical,
QScrollArea#historyScroll QScrollBar:vertical,
QScrollArea#trashScroll QScrollBar:vertical,
QScrollArea#pageScroll QScrollBar:vertical,
QScrollArea#importScroll QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 0;
}}
QScrollArea#cardsScroll QScrollBar::handle:vertical,
QScrollArea#historyScroll QScrollBar::handle:vertical,
QScrollArea#trashScroll QScrollBar::handle:vertical,
QScrollArea#pageScroll QScrollBar::handle:vertical,
QScrollArea#importScroll QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 5px;
    min-height: 32px;
}}
QScrollArea#cardsScroll QScrollBar::add-line:vertical,
QScrollArea#historyScroll QScrollBar::add-line:vertical,
QScrollArea#trashScroll QScrollBar::add-line:vertical,
QScrollArea#pageScroll QScrollBar::add-line:vertical,
QScrollArea#importScroll QScrollBar::add-line:vertical,
QScrollArea#cardsScroll QScrollBar::sub-line:vertical,
QScrollArea#historyScroll QScrollBar::sub-line:vertical,
QScrollArea#trashScroll QScrollBar::sub-line:vertical,
QScrollArea#pageScroll QScrollBar::sub-line:vertical,
QScrollArea#importScroll QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollArea#cardsScroll QScrollBar::add-page:vertical,
QScrollArea#historyScroll QScrollBar::add-page:vertical,
QScrollArea#trashScroll QScrollBar::add-page:vertical,
QScrollArea#pageScroll QScrollBar::add-page:vertical,
QScrollArea#importScroll QScrollBar::add-page:vertical,
QScrollArea#cardsScroll QScrollBar::sub-page:vertical,
QScrollArea#historyScroll QScrollBar::sub-page:vertical,
QScrollArea#trashScroll QScrollBar::sub-page:vertical,
QScrollArea#pageScroll QScrollBar::sub-page:vertical,
QScrollArea#importScroll QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QAbstractScrollArea#sessionChart {{
    background: transparent;
}}
QAbstractScrollArea#sessionChart QScrollBar:horizontal {{
    height: 10px;
    border: none;
    border-radius: 5px;
    background: transparent;
}}
QAbstractScrollArea#sessionChart QScrollBar::handle:horizontal {{
    min-width: 32px;
    border-radius: 5px;
    background: #C9BBA4;
}}
QAbstractScrollArea#sessionChart QScrollBar::add-line:horizontal,
QAbstractScrollArea#sessionChart QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QAbstractScrollArea#sessionChart QScrollBar::add-page:horizontal,
QAbstractScrollArea#sessionChart QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QFrame#divider {{
    background: {BORDER};
}}
QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget > QWidget {{
    background: transparent;
}}
QPushButton[role="step"] {{
    min-height: 30px;
    max-height: 30px;
    min-width: 30px;
    max-width: 30px;
    padding: 0;
    border: 1px solid #C9BBA4;
    background: #FFFFFF;
    font-size: 18px;
}}
QPushButton[role="step"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="step"]:disabled {{
    color: #B8AD9B;
    border-color: #E4D9C6;
}}
QPushButton[role="started"] {{
    min-height: 30px;
    max-height: 30px;
    padding: 0 10px;
    border: 1px solid #C9BBA4;
    background: #FFFFFF;
    font-size: 14px;
}}
QPushButton[role="started"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="choice"] {{
    padding: 0 12px;
}}
QPushButton[role="choice"]:checked {{
    background: {FOCUS};
    border-color: {FOCUS};
    color: #FFFFFF;
    font-weight: 700;
}}
QLineEdit[role="strands"] {{
    min-height: 40px;
    padding: 0 10px;
    border: 2px solid {FOCUS};
    border-radius: 8px;
    background: #FFFFFF;
    font-weight: 700;
}}
QLabel[role="error"] {{
    color: #9B2C2C;
    font-size: 14px;
    font-weight: 700;
}}
QFrame#settingsCard {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QLabel[role="settings-title"] {{
    font-family: Lora, Georgia;
    font-size: 20px;
    font-weight: 600;
}}
QFrame#trashTable {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QScrollArea#trashScroll, QScrollArea#trashScroll > QWidget > QWidget {{
    background: #FFFFFF;
}}
QFrame#trashHeader {{
    background: {SURFACE};
    border-bottom: 1px solid {BORDER};
}}
QFrame#trashHeader QLabel {{
    color: {MUTED};
    font-size: 13px;
    font-weight: 700;
}}
QFrame#trashRow {{
    border-bottom: 1px solid #F0EAE0;
}}
QLabel[role="trash-name"] {{
    font-family: Lora, Georgia;
    font-size: 18px;
    font-weight: 600;
}}
QLabel[role="soon"] {{
    color: {ACCENT_HOVER};
    font-weight: 700;
}}
QPushButton[role="restore"] {{
    min-height: 36px;
    max-height: 36px;
    padding: 0 14px;
    border: 1px solid {FOCUS};
    background: #FFFFFF;
    color: {FOCUS};
    font-weight: 700;
}}
QPushButton[role="quiet"] {{
    min-height: 36px;
    max-height: 36px;
    padding: 0 12px;
    border: 1px solid transparent;
    background: transparent;
    color: {MUTED};
}}
QPushButton[role="restore"]:hover, QPushButton[role="quiet"]:hover {{
    background: {BACKGROUND};
}}
QPushButton[role="danger"] {{
    border: none;
    background: #9B2C2C;
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton[role="danger"]:hover {{
    background: #7F2222;
}}
QPushButton[role="toast-close"] {{
    min-height: 30px;
    max-height: 30px;
    min-width: 30px;
    max-width: 30px;
    padding: 0;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: #FFFFFF;
    font-size: 18px;
}}
"""


def style_sheet(scale: float = 1.0) -> str:
    """Return the style sheet with every text size multiplied.

    Args:
        scale: 1 for the sizes of the prototype.

    Returns:
        The style sheet.
    """
    return re.sub(
        r"font-size: (\d+)px;",
        lambda match: f"font-size: {round(int(match[1]) * scale)}px;",
        STYLE_SHEET,
    ).replace(" !scale-free", "")
