"""
Vocabulary page: review what Saghi learned from the user's corrections.

Suggestions (sorted by how often they were seen) can be approved, archived or
deleted; approved rules can be deleted; the user can also type a word by hand.
Nothing is applied until approved. Not wired into the main window here: the
parent adds it to the sidebar. Other pages call `offer_learn(parent, before,
after)` after the user corrects a text.

Arabic strings are local to this page on purpose (strings.py belongs to
another change).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import vocab_store

TITLE = "القاموس"
SUBTITLE = "كلمات تعلّمها صاغي من تصحيحاتك. لا شيء يُطبَّق قبل موافقتك."
SUGGESTIONS = "اقتراحات"
APPROVED = "القواعد المعتمدة"
APPROVE = "اعتماد"
ARCHIVE = "أرشفة"
DELETE = "حذف"
EMPTY_SUGGESTIONS = "لا توجد اقتراحات بعد. عدّل نصاً وسيظهر هنا ما تعلّمته."
EMPTY_APPROVED = "لا توجد قواعد معتمدة."
COMMON_WARNING = "تنبيه: كلمة شائعة، اعتمادها قد يغيّر كلاماً عادياً"
ADD_PLACEHOLDER = "أضف كلمة: الإملاء الصحيح، أو خطأ => صواب"
ADD = "إضافة"
HITS = "مرات"
SAME_WORD = "ربما نفس الكلمة: "
REMEMBER_TITLE = "تتذكر هذا التصحيح؟"
REMEMBER_TEXT = "سيظهر كاقتراح في القاموس ولا يُطبَّق إلا إذا اعتمدته."
REMEMBER_YES = "تذكّر"
REMEMBER_NO = "لا"


def offer_learn(parent, before: str, after: str) -> list:
    """Ask 'Remember this correction?'; on yes record it as suggestions. Returns rule ids."""
    try:
        if not vocab_store._pairs(before, after):
            return []
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(REMEMBER_TITLE)
        box.setText(REMEMBER_TITLE)
        box.setInformativeText(REMEMBER_TEXT)
        yes = box.addButton(REMEMBER_YES, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(REMEMBER_NO, QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            return vocab_store.learn(before, after)
    except Exception:
        pass  # the dictionary must never break the page that offered it
    return []


class VocabularyPage(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        title = QLabel(TITLE)
        title.setObjectName("pageTitle")
        sub = QLabel(SUBTITLE)
        sub.setObjectName("pageSubtitle")
        sub.setWordWrap(True)
        outer.addWidget(title)
        outer.addWidget(sub)

        add_row = QHBoxLayout()
        self.add_edit = QLineEdit()
        self.add_edit.setPlaceholderText(ADD_PLACEHOLDER)
        self.add_btn = QPushButton(ADD)
        add_row.addWidget(self.add_edit, 1)
        add_row.addWidget(self.add_btn)
        outer.addLayout(add_row)
        self.add_edit.returnPressed.connect(self._add)
        self.add_btn.clicked.connect(self._add)

        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._body)
        outer.addWidget(scroll, 1)
        self.refresh()

    # ---- actions ----
    def _add(self) -> None:
        try:
            if vocab_store.add_manual(self.add_edit.text()):
                self.add_edit.clear()
        except Exception:
            pass
        self.refresh()

    def _act(self, fn, rid: int) -> None:
        try:
            fn(rid)
        except Exception:
            pass
        self.refresh()

    # ---- rendering ----
    def _clear(self) -> None:
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _heading(self, text: str) -> None:
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        self._body_layout.addWidget(lbl)

    def _row(self, r: dict, suggested: bool) -> QWidget:
        w = QWidget()
        w.setObjectName("vocabRow")
        col = QVBoxLayout(w)
        line = QHBoxLayout()
        text = QLabel(f"{r['heard']}  ←  {r['correct']}")
        text.setObjectName("vocabRule")
        line.addWidget(text, 1)
        if suggested:
            line.addWidget(QLabel(f"{r['hits']} {HITS}"))
            for label, fn, name in ((APPROVE, vocab_store.approve, "approve"),
                                    (ARCHIVE, vocab_store.archive, "archive"),
                                    (DELETE, vocab_store.delete, "delete")):
                b = QPushButton(label)
                b.setObjectName(name)
                b.clicked.connect(lambda _=False, f=fn, i=r["id"]: self._act(f, i))
                line.addWidget(b)
        else:
            b = QPushButton(DELETE)
            b.setObjectName("delete")
            b.clicked.connect(lambda _=False, i=r["id"]: self._act(vocab_store.delete, i))
            line.addWidget(b)
        col.addLayout(line)
        if suggested and r.get("example"):
            ex = QLabel(f"{r['example']['before']}\n{r['example']['after']}")
            ex.setWordWrap(True)
            ex.setObjectName("vocabExample")
            col.addWidget(ex)
        if suggested and r.get("common"):
            warn = QLabel(COMMON_WARNING)
            warn.setObjectName("vocabWarning")
            warn.setStyleSheet("color: #c0392b;")
            col.addWidget(warn)
        return w

    def refresh(self) -> None:
        self._clear()
        try:
            sug = vocab_store.suggestions()
            app = vocab_store.rules("approved")
            clusters = vocab_store.similar_clusters()
        except Exception:
            sug, app, clusters = [], [], []
        self._heading(SUGGESTIONS)
        for c in clusters:
            hint = QLabel(SAME_WORD + " / ".join(c))
            hint.setObjectName("vocabCluster")
            self._body_layout.addWidget(hint)
        if not sug:
            self._body_layout.addWidget(QLabel(EMPTY_SUGGESTIONS))
        for r in sug:
            self._body_layout.addWidget(self._row(r, True))
        self._heading(APPROVED)
        if not app:
            self._body_layout.addWidget(QLabel(EMPTY_APPROVED))
        for r in app:
            self._body_layout.addWidget(self._row(r, False))
