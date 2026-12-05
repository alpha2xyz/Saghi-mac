"""
«النماذج» page (a Settings section): which model does each job.

  1. Transcription (dictation, meeting import, file transcription): the speech
     models found on disk. Switching applies from the next take; a dictation in
     progress finishes with the model it started with.
  2. Minutes: the local Ollama models. The list is fetched on a worker thread
     (127.0.0.1, short timeout), so a missing or slow Ollama never freezes the
     window; it just shows a plain hint.

In both lists the selected row is the model in use. With no saved minutes
choice the recommended model is the selected one (nothing is written until the
user picks a row), and it carries «موصى به» once.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import models
from . import strings, widgets

logger = logging.getLogger("saghi.ui.models")


class _FetchThread(QThread):
    done = Signal(object, object, int)  # models (None = Ollama down), recommended, generation

    def __init__(self, generation: int, parent=None) -> None:
        super().__init__(parent)
        self._generation = generation

    def run(self) -> None:  # noqa: N802 -- QThread override
        try:
            found, rec = models.minutes_models()
        except Exception:  # noqa: BLE001 -- never let the thread die loudly
            found, rec = None, None
        self.done.emit(found, rec, self._generation)


class _RadioRow(QWidget):
    """Title + small hint on one side, a radio button on the other; a click anywhere picks it."""

    def __init__(self, title: str, hint: str, radio: QRadioButton) -> None:
        super().__init__()
        self.radio = radio
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        h.addWidget(radio, 0, Qt.AlignmentFlag.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(widgets.label(title, "rowTitle"))
        if hint:
            texts.addWidget(widgets.label(hint, "rowHint", wrap=True))
        h.addLayout(texts, 1)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 -- Qt override
        if event.button() == Qt.MouseButton.LeftButton and self.radio.isEnabled():
            self.radio.click()
        super().mouseReleaseEvent(event)


def _transcription_texts(m: dict) -> tuple:
    """Plain names for the bundled files; anything else keeps its own label."""
    name = Path(m["id"]).name
    if name.endswith("Q6_K.gguf"):
        return strings.MODELS_FAST, strings.MODELS_FAST_HINT
    if name.endswith("Q8_0.gguf"):
        return strings.MODELS_FULL, strings.MODELS_FULL_HINT
    return strings.isolate_ltr(m["label"]), ""


def _size(n: int) -> str:
    text = models.format_size(n)
    return strings.isolate_ltr(text) if text else ""


def _join(*parts: str) -> str:
    return "  ·  ".join(p for p in parts if p)


class ModelsPage(QWidget):
    # The choice needs a restart (PyTorch on developer machines) and the user asked for it now.
    restart_requested = Signal()

    def __init__(self, settings_manager, engine=None, parent=None) -> None:
        super().__init__(parent)
        self._sm = settings_manager
        self._engine = engine
        self._generation = 0
        self._threads: list = []
        self._minutes: tuple = (None, None, False)  # models, recommended, loaded
        self._needs_restart = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("scrollBody")
        self._v = QVBoxLayout(body)
        self._v.setContentsMargins(24, 8, 24, 20)
        self._v.setSpacing(20)
        scroll.setWidget(body)

        self._asr_box = QVBoxLayout()
        self._asr_box.setSpacing(6)
        self._min_box = QVBoxLayout()
        self._min_box.setSpacing(6)
        self._v.addLayout(self._asr_box)
        self._v.addLayout(self._min_box)
        self._v.addStretch()

        self._sm.on_change(self._on_settings_changed)
        self._build_transcription()
        self._build_minutes()

    # ---- helpers ----
    @staticmethod
    def _clear(layout) -> None:
        while layout.count():
            w = layout.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    @staticmethod
    def _radio(checked: bool, on_pick) -> QRadioButton:
        r = QRadioButton()
        r.setChecked(checked)
        r.toggled.connect(lambda on, f=on_pick: on and f())
        return r

    @staticmethod
    def _heading(title: str, extra: QWidget = None) -> QWidget:
        """A section title, with an optional small button at its trailing end."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(widgets.label(title, "sectionTitle"))
        h.addStretch()
        if extra is not None:
            h.addWidget(extra)
        return w

    # ---- transcription ----
    def _build_transcription(self) -> None:
        self._clear(self._asr_box)
        card = widgets.SettingsCard()
        items = models.transcription_models()
        active = models.active_transcription_id(self._sm.current)
        self._asr_group = QButtonGroup(card)
        self.asr_radios: dict = {}
        if not items:
            card.add_widget(widgets.label(strings.MODELS_NO_TRANSCRIPTION, "rowHint", wrap=True))
        for m in items:
            title, hint = _transcription_texts(m)
            r = self._radio(m["id"] == active, lambda i=m["id"]: self._pick_transcription(i))
            self._asr_group.addButton(r)
            self.asr_radios[m["id"]] = r
            card.add_widget(_RadioRow(title, _join(hint, _size(m["size"])), r))
        self.asr_note = widgets.label(strings.MODELS_RESTART_NOTE, "rowHint", wrap=True)
        self.restart_btn = QPushButton(strings.MODELS_RESTART_BUTTON)
        self.restart_btn.clicked.connect(self.restart_requested.emit)
        self._restart_row = card.add_widget(widgets.hbox(self.asr_note, self.restart_btn, spacing=12))
        self._set_restart_note(self._needs_restart)
        self._asr_box.addWidget(self._heading(strings.MODELS_TRANSCRIPTION))
        self._asr_box.addWidget(card)
        self._asr_box.addWidget(widgets.label(strings.MODELS_TRANSCRIPTION_HINT, "pageCaption", wrap=True))

    def _set_restart_note(self, on: bool) -> None:
        # The row and the hairline above it: a hidden row must not leave its separator behind.
        self._needs_restart = on
        self._restart_row.setVisible(on)
        self.asr_note.setVisible(on)
        lay = self._restart_row.parentWidget().layout()
        sep = lay.itemAt(lay.indexOf(self._restart_row) - 1).widget()
        if sep is not None and sep.objectName() == "separator":
            sep.setVisible(on)

    def _pick_transcription(self, model_id: str) -> None:
        if model_id == models.active_transcription_id(self._sm.current):
            return
        live = models.apply_transcription(self._sm, model_id, self._engine)
        self._set_restart_note(not live)

    def _on_settings_changed(self, _s) -> None:
        try:
            self._build_transcription()
            if self._minutes[2]:
                self._build_minutes()
        except RuntimeError:
            pass  # page deleted while the listener stayed registered

    # ---- minutes ----
    def _build_minutes(self) -> None:
        self._clear(self._min_box)
        found, rec, loaded = self._minutes
        card = widgets.SettingsCard()
        self.min_radios: dict = {}
        self.minutes_status = None
        if not loaded:
            self.minutes_status = widgets.label(strings.MODELS_LOADING, "rowHint")
            card.add_widget(self.minutes_status)
        elif not found:
            text = strings.MODELS_OLLAMA_DOWN if found is None else strings.MODELS_OLLAMA_EMPTY
            self.minutes_status = widgets.label(text, "rowHint", wrap=True)
            card.add_widget(self.minutes_status)
        else:
            s = self._sm.current
            # The model minutes would be written with right now: the saved one if
            # it is installed, else the recommended one. Its row is the checked one.
            active = models.active_minutes_model(s, found, rec)
            group = QButtonGroup(card)
            for m in found:
                r = self._radio(m["name"] == active, lambda n=m["name"]: self._pick_minutes(n))
                group.addButton(r)
                self.min_radios[m["name"]] = r
                hint = _join(_size(m["size"]), strings.MODELS_RECOMMENDED if m["name"] == rec else "")
                card.add_widget(_RadioRow(strings.isolate_ltr(m["name"]), hint, r))
            if s.minutes_model and s.minutes_model not in self.min_radios:
                self.minutes_status = widgets.label(strings.MODELS_SAVED_MISSING, "rowHint", wrap=True)
                card.add_widget(self.minutes_status)
        self.refresh_btn = widgets.IconButton("arrow.clockwise", strings.MODELS_REFRESH_TIP, size=14)
        self.refresh_btn.clicked.connect(self.refresh)
        self._min_box.addWidget(self._heading(strings.MODELS_MINUTES, self.refresh_btn))
        self._min_box.addWidget(card)
        self._min_box.addWidget(widgets.label(strings.MODELS_MINUTES_HINT, "pageCaption", wrap=True))

    def _pick_minutes(self, name: str) -> None:
        if name != self._sm.current.minutes_model:
            self._sm.update(minutes_model=name)

    def refresh(self) -> None:
        """Re-read the Ollama list on a worker thread; the UI shows the old list meanwhile."""
        self._generation += 1
        t = _FetchThread(self._generation, self)
        t.done.connect(self._on_fetched)
        t.finished.connect(lambda t=t: self._threads.remove(t) if t in self._threads else None)
        self._threads.append(t)
        t.start()

    def _on_fetched(self, found, rec, generation: int) -> None:
        if generation != self._generation:
            return  # a newer refresh is already on its way
        self._minutes = (found, rec, True)
        self._build_minutes()

    def showEvent(self, event) -> None:  # noqa: N802 -- Qt override
        super().showEvent(event)
        self.refresh()

    def wait_for_fetch(self, timeout_ms: int = 5000) -> None:
        """Tests: block until every worker thread is done, then deliver its result."""
        from PySide6.QtWidgets import QApplication

        for t in list(self._threads):
            t.wait(timeout_ms)
        QApplication.processEvents()
