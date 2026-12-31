"""
Main window (design: docs/UI_DESIGN.md): a sidebar on the reading side (the
right in Arabic) and, beside it, a toolbar row over the page in front.

  toolbar row   sidebar toggle, the page's title, the page's own actions
  sidebar       the pages from pages.PAGES, Settings at the foot, engine status

Pages are not named here: the window builds whatever pages.PAGES lists, so a
new page is one entry there. Each page widget is also reachable by the name
its entry gives it (`home_page`, `meetings_page`, ...).

There is no menu-bar icon and no Dock icon: the window is opened from the
notch island or by launching Saghi again, and closing it only hides it.

RTL note: the app sets `QApplication.setLayoutDirection(RightToLeft)` once,
globally, in ui/app.py. Qt then mirrors every QHBoxLayout, so the body is
built in plain "sidebar first, then content" order.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import pages, strings, theme, widgets
from .engine_status import EngineStatusBridge
from .settings_page import SettingsPage
from .sidebar import SidebarNav

_SIDEBAR_WIDTH = 176
_TOOLBAR_HEIGHT = 44
# Below this window width the sidebar folds away on its own, so the page in
# front keeps the room; the toggle button brings it back at any width.
_AUTO_COLLAPSE_WIDTH = 760


class MainWindow(QMainWindow):
    def changeEvent(self, event):  # noqa: N802 (Qt API name)
        # macOS light/dark (or accent colour) switch while the app is open:
        # rebuild the stylesheet and the tinted icons so nothing keeps the
        # old colours.
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange):
            # (Can fire while __init__ is still building the widgets.)
            if hasattr(self, "nav") and not getattr(self, "_restyling", False):
                self._restyling = True
                try:
                    self._apply_theme()
                finally:
                    self._restyling = False
        super().changeEvent(event)

    # Asked of the app (ui/app.py), which owns the process lifecycle.
    quit_requested = Signal()
    restart_requested = Signal()

    def __init__(self, settings_manager, engine, engine_status: EngineStatusBridge, parent=None):
        super().__init__(parent)
        self.setWindowTitle(strings.APP_TITLE)
        self.resize(820, 600)
        self.setMinimumSize(440, 420)

        central = QWidget()
        body_layout = QHBoxLayout(central)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # ---- sidebar ---------------------------------------------------------
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.sidebar.setFixedWidth(_SIDEBAR_WIDTH)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(0, 0, 0, 12)
        side.setSpacing(0)

        brand = QWidget()
        brand.setFixedHeight(_TOOLBAR_HEIGHT + 8)  # lines up with the toolbar row beside it
        bh = QHBoxLayout(brand)
        bh.setContentsMargins(16, 0, 16, 0)
        bh.setSpacing(8)
        self._logo = QLabel()
        from .tray import _ICON_PATH

        logo_px = QPixmap(str(_ICON_PATH))
        if not logo_px.isNull():
            logo_px.setDevicePixelRatio(2.0)
            self._logo.setPixmap(logo_px.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        bh.addWidget(self._logo)
        bh.addWidget(widgets.label(strings.APP_TITLE, "appName"))
        bh.addStretch()
        side.addWidget(brand)

        self.nav = SidebarNav()
        side.addWidget(self.nav, 1)
        side.addSpacing(6)

        local_row = QWidget()
        lh = QHBoxLayout(local_row)
        lh.setContentsMargins(18, 4, 18, 2)
        lh.setSpacing(8)
        self.local_dot = widgets.StatusDot()
        self.local_dot.set_state("local")
        lh.addWidget(self.local_dot)
        self.local_chip = QLabel(strings.LOCAL_CHIP)
        self.local_chip.setObjectName("statusChip")
        lh.addWidget(self.local_chip)
        lh.addStretch()
        side.addWidget(local_row)

        status_row = QWidget()
        sh = QHBoxLayout(status_row)
        sh.setContentsMargins(18, 2, 18, 2)
        sh.setSpacing(8)
        self.status_dot = widgets.StatusDot()
        self.status_dot.set_state(engine_status.state)
        self._engine_state = (engine_status.state, engine_status.device)
        self._mic_stuck = False
        sh.addWidget(self.status_dot)
        self.status_chip = QLabel(strings.format_engine_status(engine_status.state, engine_status.device))
        self.status_chip.setObjectName("statusChip")
        sh.addWidget(self.status_chip)
        sh.addStretch()
        side.addWidget(status_row)

        # ---- content: toolbar row over the pages ---------------------------------
        content = QWidget()
        content.setObjectName("contentArea")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)

        self.toolbar = QWidget()
        self.toolbar.setObjectName("windowToolbar")
        self.toolbar.setFixedHeight(_TOOLBAR_HEIGHT)
        th = QHBoxLayout(self.toolbar)
        # The sidebar is on the right in an RTL window, so the symbol is the right-hand one.
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        # Margins are physical in Qt: small beside the sidebar, the page margin at the far edge.
        th.setContentsMargins(*((20, 6, 10, 0) if rtl else (10, 6, 20, 0)))
        th.setSpacing(8)
        self.sidebar_toggle = widgets.IconButton("sidebar.right" if rtl else "sidebar.left", strings.SIDEBAR_TOGGLE_TIP, size=18)
        self.sidebar_toggle.clicked.connect(lambda: self.set_sidebar_open(not self._sidebar_open, by_user=True))
        th.addWidget(self.sidebar_toggle)
        self.bars = QStackedWidget()  # one PageBar per page, switched with the page
        th.addWidget(self.bars, 1)
        cv.addWidget(self.toolbar)

        self.pages = widgets.FadeStack()
        cv.addWidget(self.pages)

        # Every settings control lives in SettingsPage; pages.PAGES lists its groups.
        self.settings_page = SettingsPage(settings_manager, self)
        self.settings_page.hide()  # never shown itself; its groups are pages
        self.settings_page.quit_requested.connect(self.quit_requested.emit)
        self.settings_page.restart_requested.connect(self.restart_requested.emit)

        self._ctx = pages.Context(settings_manager, engine, engine_status, self)
        self._specs = {}
        self._widgets = {}
        self._page_index = {}
        for spec in pages.PAGES:
            widget = spec.build(self._ctx)
            if spec.attr:
                setattr(self, spec.attr, widget)
            bar = getattr(widget, "bar", None)
            if bar is None:
                bar = widgets.PageBar(spec.title)
            self._specs[spec.key] = spec
            self._widgets[spec.key] = widget
            self._page_index[spec.key] = self.pages.count()
            self.pages.addWidget(widget)
            self.bars.addWidget(bar)
            changed = getattr(widget, "changed", None)
            if changed is not None:
                changed.connect(self.refresh_badges)

        self.settings_page.history_cleared.connect(self.history_page.refresh)
        # Optional extras on History and Home: told only when a switch changes.
        self.history_page.set_retry_context(engine, settings_manager)
        self._retry_on = False
        self._recent_on = False
        self._apply_page_switches(settings_manager.current)
        settings_manager.on_change(self._apply_page_switches)
        self.models_page.restart_requested.connect(self.restart_requested.emit)

        self.nav.navigated.connect(self.navigate)
        self.nav.select("home", emit=False)

        body_layout.addWidget(self.sidebar)
        body_layout.addWidget(content, 1)
        self.setCentralWidget(central)

        self._sidebar_open = True
        self._sidebar_user_choice = None  # None = follow the window width
        self._sidebar_anim = QVariantAnimation(self)
        self._sidebar_anim.setDuration(180)
        self._sidebar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sidebar_anim.valueChanged.connect(lambda w: self.sidebar.setFixedWidth(int(w)))

        # The standard macOS shortcut for an app's settings (Saghi has no menu bar to hold it).
        QShortcut(QKeySequence(QKeySequence.StandardKey.Preferences), self, activated=lambda: self.navigate("settings"))

        self._apply_theme()
        self.refresh_badges()
        engine_status.status_changed.connect(self._on_engine_status_changed)

    def _apply_page_switches(self, settings) -> None:
        if settings.retranscribe_button != self._retry_on:
            self._retry_on = settings.retranscribe_button
            self.history_page.set_retry_enabled(self._retry_on)
        if settings.home_recent != self._recent_on:
            self._recent_on = settings.home_recent
            self.home_page.set_recent_enabled(self._recent_on)

    # ---- sidebar fold ----------------------------------------------------------

    @property
    def sidebar_open(self) -> bool:
        return self._sidebar_open

    def set_sidebar_open(self, on: bool, by_user: bool = False, animate: bool = True) -> None:
        if by_user:
            # A click wins until the window crosses the auto-fold width again.
            self._sidebar_user_choice = on
        if on == self._sidebar_open:
            return
        self._sidebar_open = on
        target = _SIDEBAR_WIDTH if on else 0
        self._sidebar_anim.stop()
        if animate and self.isVisible():
            self._sidebar_anim.setStartValue(self.sidebar.width())
            self._sidebar_anim.setEndValue(target)
            self._sidebar_anim.start()
        else:
            self.sidebar.setFixedWidth(target)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API name)
        super().resizeEvent(event)
        narrow = event.size().width() < _AUTO_COLLAPSE_WIDTH
        was_narrow = event.oldSize().width() < _AUTO_COLLAPSE_WIDTH if event.oldSize().isValid() else None
        if was_narrow is not None and narrow != was_narrow:
            self._sidebar_user_choice = None  # crossing the line resets a manual choice
        if self._sidebar_user_choice is None:
            self.set_sidebar_open(not narrow, animate=was_narrow is not None)

    def set_dictation_busy_check(self, check) -> None:
        """`check()` is True while a dictation is recording/processing: meeting
        imports and History's "transcribe again" wait for it."""
        self.meetings_page.set_busy_check(check)
        self.history_page.set_busy_check(check)

    def restyle(self) -> None:
        """Re-apply the stylesheet after a theme input changed (e.g. the interface font)."""
        self._apply_theme()
        for widget in self.findChildren(QWidget):
            widget.updateGeometry()

    def _apply_theme(self) -> None:
        self.setStyleSheet("")
        self.setStyleSheet(theme.stylesheet())
        # Anything that tints its own icons or paints with theme colours.
        for widget in self.findChildren(QWidget):
            restyle = getattr(widget, "restyle", None)
            if callable(restyle):
                restyle()

    # ---- navigation / status -----------------------------------------------

    @property
    def title_label(self) -> QLabel:
        """The title shown in the toolbar for the page in front."""
        return self.bars.currentWidget().title

    def navigate(self, key: str) -> None:
        """Show a page by its key in pages.PAGES (older keys are mapped by pages.resolve)."""
        key = pages.resolve(key)
        if self.nav.current != key:
            self.nav.select(key, emit=False)
        index = self._page_index[key]
        self.bars.setCurrentIndex(index)
        self.pages.setCurrentIndex(index)
        spec = self._specs[key]
        if spec.on_show is not None:
            spec.on_show(self._ctx, self._widgets[key])
        self.refresh_badges()

    def refresh_badges(self) -> None:
        for spec in pages.PAGES:
            if spec.badge is not None:
                self.nav.set_badge(spec.key, spec.badge())

    def _on_engine_status_changed(self, state: str, device: str, stack_path: str) -> None:
        self._engine_state = (state, device)
        if self._mic_stuck:
            return  # the red "mic stuck" light wins until the mic answers
        self.status_chip.setText(strings.format_engine_status(state, device))
        self.status_dot.set_state(state)

    def set_mic_stuck(self, stuck: bool) -> None:
        """Red light + "restart" text while the mic is stuck; the engine status otherwise."""
        self._mic_stuck = stuck
        if stuck:
            self.status_chip.setText(strings.INDICATOR_ERROR_MIC_STUCK)
            self.status_dot.set_state("error")
        else:
            state, device = self._engine_state
            self.status_chip.setText(strings.format_engine_status(state, device))
            self.status_dot.set_state(state)

    def closeEvent(self, event) -> None:  # noqa: N802 -- Qt override naming
        # Closing the window just hides it: dictation, the notch island and
        # the API server keep running (see ui/app.py).
        event.ignore()
        self.hide()
