"""
Dictionary page: what Saghi learned from the user's corrections, and the
words the user approved.

One sentence says what the page is for. Then two groups:

  suggestions   one row per correction seen: the right spelling, what Saghi
                wrote instead and how often, the sentence it came from. One
                button, «اعتمد». A small x dismisses it for good (archived, so
                the same correction is not suggested again; a deleted rule
                would come back the next time).
  my words      the approved rules, each with a trash button, and two fields
                to add one by hand (the right spelling; optionally how it gets
                written wrongly).

Nothing is applied until approved. `changed` fires after every action so the
sidebar's count of waiting suggestions stays right.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import vocab_store
from . import strings, widgets


class VocabularyPage(QWidget):
    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        page = QWidget()
        page.setObjectName("scrollBody")
        scroll.setWidget(page)
        column = QVBoxLayout(page)
        column.setContentsMargins(24, 8, 24, 20)
        column.setSpacing(14)

        self.intro = widgets.label(strings.VOCAB_INTRO, "pageCaption", wrap=True)
        column.addWidget(self.intro)

        # Rebuilt by refresh(): the suggestions group, then the list of approved words.
        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(6)
        self._body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        column.addWidget(self._body)

        # Adding a word by hand: the right spelling, and optionally the wrong one.
        self.add_edit = QLineEdit()
        self.add_edit.setPlaceholderText(strings.VOCAB_ADD_PLACEHOLDER)
        self.heard_edit = QLineEdit()
        self.heard_edit.setPlaceholderText(strings.VOCAB_ADD_HEARD_PLACEHOLDER)
        self.add_btn = QPushButton(strings.VOCAB_ADD)
        self.add_btn.setEnabled(False)
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        add_row.addWidget(self.add_edit, 3)
        add_row.addWidget(self.heard_edit, 2)
        add_row.addWidget(self.add_btn)
        column.addLayout(add_row)
        column.addStretch()
        self.add_edit.textChanged.connect(lambda t: self.add_btn.setEnabled(bool(t.strip())))
        self.add_edit.returnPressed.connect(self._add)
        self.heard_edit.returnPressed.connect(self._add)
        self.add_btn.clicked.connect(self._add)
        self.refresh()

    # ---- actions ----
    def _add(self) -> None:
        correct = self.add_edit.text().strip()
        heard = self.heard_edit.text().strip()
        if not correct:
            return
        try:
            # vocab_store's own form: "wrong => right", or just the right spelling.
            if vocab_store.add_manual(f"{heard} => {correct}" if heard and "=>" not in correct else correct):
                self.add_edit.clear()
                self.heard_edit.clear()
        except Exception:  # noqa: BLE001 -- the dictionary must never break the window
            pass
        self.refresh()
        self.changed.emit()

    def _act(self, fn, rid: int) -> None:
        try:
            fn(rid)
        except Exception:  # noqa: BLE001
            pass
        self.refresh()
        self.changed.emit()

    # ---- rendering ----
    def _clear(self) -> None:
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                # detach now: deleteLater alone leaves the old rows painted
                # under the new ones until the event loop runs
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _heading(self, text: str, top_gap: bool = False) -> None:
        lbl = widgets.label(text, "sectionTitle")
        if top_gap:
            lbl.setContentsMargins(0, 12, 0, 0)
        self._body_layout.addWidget(lbl)

    @staticmethod
    def _texts(title: str, *hints) -> QVBoxLayout:
        """The word, then small lines under it: (text, object name) pairs."""
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(widgets.label(title, "rowTitle"))
        for text, name in hints:
            if text:
                col.addWidget(widgets.label(text, name, wrap=True))
        return col

    def _suggestion_row(self, r: dict) -> QWidget:
        w = QWidget()
        w.setObjectName("suggestionRow")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        example = (r.get("example") or {}).get("after") or ""
        h.addLayout(
            self._texts(
                r["correct"],
                (strings.vocab_instead_of(r["heard"], r.get("hits", 0)), "rowHint"),
                (strings.vocab_example(example) if example else "", "rowHint"),
                (strings.VOCAB_COMMON_WARNING if r.get("common") else "", "warningText"),
            ),
            1,
        )
        approve = QPushButton(strings.VOCAB_APPROVE)
        approve.setObjectName("approve")
        approve.clicked.connect(lambda _=False, i=r["id"]: self._act(vocab_store.approve, i))
        h.addWidget(approve, 0, Qt.AlignmentFlag.AlignVCenter)
        dismiss = widgets.IconButton("xmark", strings.VOCAB_DISMISS_TIP, size=12)
        dismiss.setProperty("action", "dismiss")
        dismiss.clicked.connect(lambda _=False, i=r["id"]: self._act(vocab_store.archive, i))
        h.addWidget(dismiss, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def _word_row(self, r: dict) -> QWidget:
        w = QWidget()
        w.setObjectName("wordRow")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        # A word typed by hand has no wrong form: show it once.
        hint = strings.vocab_instead_of(r["heard"]) if r["heard"] != r["correct"] else ""
        h.addLayout(self._texts(r["correct"], (hint, "rowHint")), 1)
        delete = widgets.IconButton("trash", strings.VOCAB_DELETE_TIP, size=14)
        delete.setProperty("action", "delete")
        delete.clicked.connect(lambda _=False, i=r["id"]: self._act(vocab_store.delete, i))
        h.addWidget(delete, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def refresh(self) -> None:
        self._clear()
        try:
            sug = vocab_store.suggestions()
            app = vocab_store.rules("approved")
            clusters = vocab_store.similar_clusters()
        except Exception:  # noqa: BLE001 -- a locked or broken database shows an empty page
            sug, app, clusters = [], [], []

        self._heading(strings.VOCAB_SUGGESTIONS)
        card = widgets.SettingsCard()
        if not sug:
            card.add_widget(widgets.label(strings.VOCAB_SUGGESTIONS_EMPTY, "rowHint", wrap=True))
        for r in sug:
            card.add_widget(self._suggestion_row(r))
        self._body_layout.addWidget(card)
        for c in clusters:
            self._body_layout.addWidget(widgets.label(strings.VOCAB_SAME_WORD + " / ".join(c), "pageCaption", wrap=True))

        self._heading(strings.VOCAB_MINE, top_gap=True)
        card = widgets.SettingsCard()
        if not app:
            card.add_widget(widgets.label(strings.VOCAB_MINE_EMPTY, "rowHint", wrap=True))
        for r in app:
            card.add_widget(self._word_row(r), margins=(0, 6, 0, 6))
        self._body_layout.addWidget(card)
