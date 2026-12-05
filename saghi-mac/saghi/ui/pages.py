"""
The one list of the window's pages (design: docs/UI_DESIGN.md).

Each PageSpec says where a page sits (`group`: "main" at the top of the sidebar,
"settings" under the Settings entry), what it is called, its SF Symbol, how to
build its widget and what to refresh when it comes to the front. The sidebar,
the page stack, the toolbar titles and MainWindow.navigate() are all built from
PAGES, in this order.

To add a page: write its widget in its own module and add one PageSpec here.

A page widget may offer two optional things the window picks up:
  bar      a widgets.PageBar with its toolbar items (else it gets a title-only bar)
  changed  a signal emitted when something a sidebar badge counts may have changed
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtWidgets import QWidget

from . import strings

MAIN = "main"
SETTINGS = "settings"


@dataclass
class Context:
    """What a page may need to build itself."""

    settings_manager: object
    engine: object
    engine_status: object
    window: object  # the MainWindow; `window.settings_page` exists before any page is built


@dataclass(frozen=True)
class PageSpec:
    key: str  # "home", "settings.models": what navigate() takes
    title: str
    build: Callable[[Context], QWidget]
    icon: str = ""  # SF Symbol, main entries only
    group: str = MAIN
    attr: str = ""  # the widget is also stored on the window under this name
    on_show: Optional[Callable[[Context, QWidget], None]] = None
    badge: Optional[Callable[[], int]] = None  # a count shown on the sidebar row (0 hides it)


# ---- builders (imports stay inside: a page module loads only when the window builds it) ----


def _home(c: Context) -> QWidget:
    from .home_page import HomePage

    return HomePage(c.settings_manager)


def _meetings(c: Context) -> QWidget:
    from .meetings_page import MeetingsPage

    return MeetingsPage(c.engine)


def _filejob(c: Context) -> QWidget:
    from .filejob_page import FileJobPage

    return FileJobPage(c.engine, c.engine_status, settings_manager=c.settings_manager)


def _history(c: Context) -> QWidget:
    from .history_page import HistoryPage

    return HistoryPage()


def _vocabulary(c: Context) -> QWidget:
    from .vocabulary_page import VocabularyPage

    return VocabularyPage()


def _models(c: Context) -> QWidget:
    from .models_page import ModelsPage

    return ModelsPage(c.settings_manager, c.engine)


def _settings_section(name: str) -> Callable[[Context], QWidget]:
    return lambda c: c.window.settings_page.section_widget(name)


def _pending_suggestions() -> int:
    try:
        from .. import vocab_store

        return len(vocab_store.suggestions())
    except Exception:  # noqa: BLE001 -- a badge must never break navigation
        return 0


PAGES: tuple[PageSpec, ...] = (
    PageSpec("home", strings.NAV_HOME, _home, icon="house", attr="home_page",
             on_show=lambda c, p: p.refresh(count_up=True)),
    PageSpec("meetings", strings.NAV_MEETINGS, _meetings, icon="person.2", attr="meetings_page",
             on_show=lambda c, p: p.refresh()),
    PageSpec("filejob", strings.NAV_FILEJOB, _filejob, icon="waveform", attr="filejob_page"),
    PageSpec("history", strings.NAV_HISTORY, _history, icon="clock", attr="history_page",
             on_show=lambda c, p: p.refresh()),
    PageSpec("vocabulary", strings.NAV_VOCABULARY, _vocabulary, icon="character.book.closed", attr="vocabulary_page",
             on_show=lambda c, p: p.refresh(), badge=_pending_suggestions),
    PageSpec("settings.dictation", strings.SETTINGS_SECTION_DICTATION, _settings_section("dictation"), group=SETTINGS,
             on_show=lambda c, p: c.window.settings_page.refresh_microphones()),
    PageSpec("settings.text", strings.SETTINGS_SECTION_TEXT, _settings_section("text"), group=SETTINGS),
    PageSpec("settings.models", strings.NAV_MODELS, _models, group=SETTINGS, attr="models_page"),
    PageSpec("settings.app", strings.SETTINGS_SECTION_APP, _settings_section("app"), group=SETTINGS,
             on_show=lambda c, p: c.window.settings_page.refresh_history_count()),
)

# Keys older code and saved habits still use.
ALIASES = {
    "settings": "settings.dictation",
    "models": "settings.models",
    "settings.vocabulary": "vocabulary",
}


def resolve(key: str) -> str:
    return ALIASES.get(key, key)


def in_group(group: str) -> tuple[PageSpec, ...]:
    return tuple(p for p in PAGES if p.group == group)
