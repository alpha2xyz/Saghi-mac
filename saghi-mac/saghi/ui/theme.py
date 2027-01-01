"""
The app's look, in the style of current macOS (macOS 26/27 "Liquid Glass"):
a translucent sidebar, content on calm solid backgrounds (macOS 27 dialled
the glass back where text has to be read), grouped rounded cards like
System Settings, and the user's own system accent colour for selection.

Only containers are styled here (window areas, cards, separators, labels,
the sidebar list, the drop zone). Buttons, pop-ups and text fields are left
to Qt's native macOS style on purpose: those are drawn by AppKit itself, so
they automatically look exactly like the macOS version the user runs.

Colours follow macOS light/dark mode: `stylesheet()` is re-applied whenever
the palette changes (see MainWindow.changeEvent).
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

from PySide6.QtGui import QColor, QGuiApplication, QPalette

logger = logging.getLogger("saghi.ui.theme")

def fs(px: int) -> int:
    """A stylesheet/painting font size in px (the system font, no scaling)."""
    return px

# Saghi's own colours (from packaging/icon/make_icon.py) -- used for the
# logo-adjacent accents only, never for controls.
BRAND_NAVY = "#0F1B3D"
BRAND_BLUE = "#2F6BFF"
BRAND_MELON = "#FC6C85"

# Status dot colours (macOS system green / orange / gray).
STATUS_COLORS = {
    "ready": "#34C759",
    "loading": "#FF9F0A",
    "cold": "#34C759",  # loads on first use: shown as ready
    "local": "#0A84FF",
    "error": "#FF3B30",  # the mic is stuck (see DictationController)
}

# Preset colours offered for the recording indicator (Settings page); the
# first is settings.py's default waveform_color.
WAVEFORM_PRESETS = ("#4A90D9", BRAND_MELON, "#30D158", "#BF5AF2", "#FF9F0A", "#64D2FF")

# macOS system blue, used as the accent where the platform gives us no
# real system accent (Linux test runs / screenshots).
_FALLBACK_ACCENT = "#0A84FF"


@dataclass(frozen=True)
class Tokens:
    dark: bool
    window: str  # content area background
    sidebar: str  # sidebar background when there is no real glass
    card: str
    card_border: str
    separator: str
    text: str
    text_secondary: str
    hover: str
    accent: str
    accent_text: str
    danger: str
    success: str


def is_dark() -> bool:
    app = QGuiApplication.instance()
    if app is None:
        return False
    return app.palette().color(QPalette.ColorRole.Window).lightness() < 128


def accent_color() -> str:
    app = QGuiApplication.instance()
    if sys.platform == "darwin" and app is not None:
        # The accent colour of System Settings. Not Highlight: that is the pale
        # text-selection tint, and white text on it cannot be read.
        role = getattr(QPalette.ColorRole, "Accent", QPalette.ColorRole.Highlight)
        return app.palette().color(role).name()
    return _FALLBACK_ACCENT


def tokens() -> Tokens:
    accent = accent_color()
    if is_dark():
        return Tokens(
            dark=True,
            window="#1E1E20",
            sidebar="#27272A",
            card="#2B2B2E",
            card_border="rgba(255, 255, 255, 20)",
            separator="rgba(255, 255, 255, 18)",
            text="#F5F5F7",
            text_secondary="#98989D",
            hover="rgba(255, 255, 255, 14)",
            accent=accent,
            accent_text="#FFFFFF",
            danger="#FF453A",
            success="#30D158",
        )
    return Tokens(
        dark=False,
        window="#F5F5F7",
        sidebar="#E8E8ED",
        card="#FFFFFF",
        card_border="rgba(0, 0, 0, 18)",
        separator="rgba(0, 0, 0, 16)",
        text="#1D1D1F",
        text_secondary="#6E6E73",
        hover="rgba(0, 0, 0, 10)",
        accent=accent,
        accent_text="#FFFFFF",
        danger="#FF3B30",
        success="#248A3D",
    )


def qcolor(value: str) -> QColor:
    """Parse a token ('#RRGGBB' or 'rgba(r, g, b, a)') into a QColor."""
    value = value.strip()
    if value.startswith("rgba("):
        r, g, b, a = (int(float(x)) for x in value[5:-1].split(","))
        return QColor(r, g, b, a)
    return QColor(value)


def stylesheet(glass: bool = False) -> str:
    t = tokens()
    sidebar_bg = "transparent" if glass else t.sidebar
    return f"""
#contentArea {{
    background: {t.window};
}}
#sidebar {{
    background: {sidebar_bg};
    border: none;
}}
#sidebarDivider {{
    background: {t.separator};
}}
#appName {{
    font-size: {fs(15)}px;
    font-weight: 700;
    color: {t.text};
}}
#statusChip {{
    font-size: {fs(12)}px;
    color: {t.text_secondary};
}}
#windowToolbar {{
    background: {t.window};
}}
#toolbarTitle {{
    font-size: {fs(15)}px;
    font-weight: 600;
    color: {t.text};
}}
QToolButton#toolbarButton {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 5px 7px;
    color: {t.text};
    font-size: {fs(13)}px;
}}
QToolButton#toolbarButton:hover {{
    background: {t.hover};
}}
QToolButton#toolbarButton:pressed, QToolButton#toolbarButton:open {{
    background: {"rgba(255, 255, 255, 28)" if t.dark else "rgba(0, 0, 0, 22)"};
}}
QToolButton#toolbarButton:disabled {{
    color: {t.text_secondary};
}}
QToolButton#toolbarButton::menu-indicator {{
    image: none;
    width: 0px;
}}
#segmented {{
    background: {"rgba(255, 255, 255, 18)" if t.dark else "rgba(0, 0, 0, 14)"};
    border-radius: 8px;
}}
QPushButton#segment {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 2px 14px;
    min-height: 20px;
    color: {t.text};
    font-size: {fs(13)}px;
}}
QPushButton#segment:checked {{
    background: {"rgba(255, 255, 255, 46)" if t.dark else "#FFFFFF"};
    font-weight: 600;
}}
#pageCaption {{
    font-size: {fs(12)}px;
    color: {t.text_secondary};
    padding: 0px 4px;
}}
#badge {{
    background: {t.accent};
    color: {t.accent_text};
    border-radius: 8px;
    padding: 0px 6px;
    font-size: {fs(11)}px;
    font-weight: 600;
}}
#warningText {{
    font-size: {fs(11)}px;
    color: {"#FF9F0A" if t.dark else "#B25000"};
}}
#sectionTitle {{
    font-size: {fs(13)}px;
    font-weight: 600;
    color: {t.text_secondary};
    padding: 0px 4px;
}}
#card {{
    background: {t.card};
    border: 1px solid {t.card_border};
    border-radius: 16px;
}}
#statValue {{
    font-size: {fs(24)}px;
    font-weight: 700;
    color: {t.text};
}}
#keyCap {{
    background: {t.hover};
    border: 1px solid {t.card_border};
    border-radius: 7px;
    padding: 3px 10px;
    font-size: {fs(14)}px;
    font-weight: 600;
    color: {t.text};
}}
#quickText {{
    background: {t.hover};
    border: 1px solid {t.card_border};
    border-radius: 7px;
    padding: 4px 6px;
    color: {t.text};
}}
#separator {{
    background: {t.separator};
    border: none;
}}
#rowTitle {{
    font-size: {fs(13)}px;
    color: {t.text};
}}
#rowHint, #secondaryText {{
    font-size: {fs(11)}px;
    color: {t.text_secondary};
}}
#successText {{
    font-size: {fs(12)}px;
    color: {t.success};
}}
#errorText {{
    font-size: {fs(12)}px;
    color: {t.danger};
}}
#emptyTitle {{
    font-size: {fs(15)}px;
    font-weight: 600;
    color: {t.text};
}}
#dropCard {{
    background: {t.card};
    border: 1.5px dashed {t.card_border};
    border-radius: 14px;
}}
#dropCard[dragActive="true"] {{
    border: 1.5px dashed {t.accent};
}}
#dropTitle {{
    font-size: {fs(15)}px;
    font-weight: 600;
    color: {t.text};
}}
#fileName {{
    font-size: {fs(13)}px;
    font-weight: 600;
    color: {t.text};
}}
#cardText {{
    background: transparent;
    border: none;
    color: {t.text};
    font-size: {fs(14)}px;
}}
QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget > QWidget#scrollBody {{
    background: transparent;
    border: none;
}}
QListWidget#historyList, QListWidget#cardList {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget#cardList::item {{
    padding: 7px 10px;
    border-radius: 8px;
    color: {t.text};
}}
QListWidget#cardList::item:hover {{
    background: {t.hover};
}}
QListWidget#cardList::item:selected {{
    background: {"rgba(255, 255, 255, 24)" if t.dark else "rgba(0, 0, 0, 16)"};
    color: {t.text};
}}
QPlainTextEdit#lineEditor {{
    background: {"rgba(255, 255, 255, 16)" if t.dark else "#FFFFFF"};
    border: 0.5px solid {"rgba(255, 255, 255, 26)" if t.dark else "rgba(0, 0, 0, 30)"};
    border-radius: 6px;
    padding: 4px 6px;
    color: {t.text};
    font-size: {fs(14)}px;
}}
QProgressBar {{
    border: none;
    border-radius: 3px;
    background: {t.separator};
    max-height: 6px;
    min-height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    border-radius: 3px;
    background: {t.accent};
}}
QSplitter::handle {{
    background: transparent;
}}
/* macOS-style push buttons: the native bezel turns square once a button is
   taller than 32 px (Arabic text lines are), so draw the rounded look here. */
QPushButton {{
    background: {"rgba(255, 255, 255, 30)" if t.dark else "#FFFFFF"};
    border: 0.5px solid {"rgba(255, 255, 255, 22)" if t.dark else "rgba(0, 0, 0, 40)"};
    border-bottom-color: {"rgba(255, 255, 255, 12)" if t.dark else "rgba(0, 0, 0, 60)"};
    border-radius: 6px;
    padding: 4px 14px;
    min-height: 20px;
    color: {t.text};
    font-size: {fs(13)}px;
}}
QPushButton:hover {{
    background: {"rgba(255, 255, 255, 40)" if t.dark else "#F7F7F9"};
}}
QPushButton:pressed {{
    background: {"rgba(255, 255, 255, 18)" if t.dark else "#E5E5EA"};
}}
QPushButton:disabled {{
    color: {t.text_secondary};
    background: {"rgba(255, 255, 255, 14)" if t.dark else "#F2F2F4"};
}}
QPushButton:default, QPushButton#primaryButton {{
    background: {t.accent};
    border: none;
    color: {t.accent_text};
}}
QPushButton#primaryButton:hover {{
    background: {t.accent};
}}
QPushButton#dangerButton {{
    color: {t.danger};
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: {t.accent};
    padding: 2px 4px;
}}
QLineEdit {{
    background: {"rgba(255, 255, 255, 16)" if t.dark else "#FFFFFF"};
    border: 0.5px solid {"rgba(255, 255, 255, 26)" if t.dark else "rgba(0, 0, 0, 30)"};
    border-radius: 6px;
    padding: 4px 8px;
    color: {t.text};
    selection-background-color: {t.accent};
}}
QLineEdit:focus {{
    border: 2px solid {t.accent};
    padding: 3px 7px;
}}
"""
