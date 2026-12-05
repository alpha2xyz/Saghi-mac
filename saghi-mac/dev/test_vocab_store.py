#!/usr/bin/env python3
"""
Tests for the learning dictionary (vocab_store) and its page. No model, no network.

Run:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) <venv>/bin/python dev/test_vocab_store.py
"""

from __future__ import annotations

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SAGHI_DATA_DIR"] = tempfile.mkdtemp(prefix="saghi-vocab-test-")
vocab_file = os.path.join(os.environ["SAGHI_DATA_DIR"], "vocabulary.txt")
os.environ["SAGHI_VOCAB_FILE"] = vocab_file

from saghi import vocab_store as vs  # noqa: E402
from saghi.vocabulary import Vocabulary  # noqa: E402


def check(cond, msg):
    assert cond, f"FAILED: {msg}"
    print(f"ok: {msg}")


# no approved rules: identical to the file-only behaviour
open(vocab_file, "w", encoding="utf-8").write("منصة\n")
check(vs.approved_vocabulary().rules == Vocabulary.load().rules, "empty DB gives the file vocabulary")
check(Vocabulary.load_merged().rules == Vocabulary.load().rules, "load_merged == load with empty DB")

# alignment
ids = vs.learn("نحن نستخدم زيلوبا في العمل", "نحن نستخدم زيلوفا في العمل")
check(len(ids) == 1, "1-to-1 replacement becomes one suggestion")
r = vs.suggestions()[0]
check(r["heard"] == "زيلوبا" and r["correct"] == "زيلوفا" and r["hits"] == 1, "rule content")
check(r["example"]["after"].startswith("نحن"), "example row stored")
vs.learn("زيلوبا ممتازة", "زيلوفا ممتازة")
check(vs.suggestions()[0]["hits"] == 2, "same correction bumps hits")

# prefixes: «والمنصه» -> «والمنصة» is a pure spelling variant, no suggestion
check(vs.learn("رحنا والمنصه", "رحنا والمنصة") == [], "ta-marbuta variant ignored")
check(vs.learn("قال المدير", "قال، المدير.") == [], "punctuation-only edit ignored")
check(vs.learn("قَالَ المدير", "قال المدير") == [], "diacritics-only edit ignored")
check(vs.learn("الاجتماع", "الإجتماع") == [], "alef variant ignored")
check(vs.learn("مرحبا بك", "مرحبا بك") == [], "identical text ignored")
check(vs.learn("a b c d e", "x y z w v") == [], "big replacement ignored")

# 1-to-2 and 2-to-1
check(vs.learn("زرنا دارفو اليوم", "زرنا دار فو اليوم") == [], "spacing-only edit ignored")
ids = vs.learn("زرنا دارفو اليوم", "زرنا دار فيكو اليوم")
check(len(ids) == 1, "1-to-2 replacement learned")
ids = vs.learn("زرنا دار في كو اليوم", "زرنا داف اليوم")
check(len(ids) == 0, "3-to-1 ignored")
ids = vs.learn("زرنا نيروس بلس اليوم", "زرنا نيرس اليوم")
check(len(ids) == 1, "2-to-1 replacement learned")

# common word flag
vs.learn("هذا مهم", "ذلك مهم")
common = [x for x in vs.suggestions() if x["heard"] == "هذا"]
check(common and common[0]["common"] is True, "common heard word flagged")
check(not [x for x in vs.suggestions() if x["heard"] == "زيلوبا"][0]["common"], "rare word not flagged")
check(len(vs.COMMON_WORDS) >= 250, "common-word list has ~300 entries")

# never auto-approved; approve then apply
check(vs.approved_vocabulary().apply("زيلوبا") == "زيلوبا", "suggestion is not applied")
rid = [x for x in vs.suggestions() if x["heard"] == "زيلوبا"][0]["id"]
vs.approve(rid)
v = vs.approved_vocabulary()
check(v.apply("نحن في زيلوبا") == "نحن في زيلوفا", "approved rule applies")
check(v.apply("منصه") == "منصة", "file rule still applies")
check(Vocabulary.load_merged().apply("زيلوبا") == "زيلوفا", "load_merged includes approved")

# file wins on conflict
open(vocab_file, "w", encoding="utf-8").write("زيلوبا => Zelova\n")
check(vs.approved_vocabulary().apply("زيلوبا") == "Zelova", "file rule beats approved rule")
check("Zelova" in open(vocab_file, encoding="utf-8").read() and "زيلوفا" not in open(vocab_file, encoding="utf-8").read(),
      "file is never written")

# archive / delete
vs.archive(rid)
check(vs.approved_vocabulary(vocab_file).rules.get("زيلوبا") == "Zelova", "archived rule not merged")
check(rid in [x["id"] for x in vs.rules("archived")], "archived listed")
vs.delete(rid)
check(rid not in [x["id"] for x in vs.rules()], "deleted")

# manual add
mid = vs.add_manual("دارفو => دار فو")
check(mid and vs.rules("approved")[0]["correct"] == "دار فو", "manual rule approved at once")

# clusters
vs.learn("كلمه ماركو", "كلمه ماركوس")
vs.learn("كلمه مارقو", "كلمه ماركوس")
cl = vs.similar_clusters()
check(any({"ماركو", "مارقو"} <= set(c) for c in cl), "similar spellings grouped")

# DB error: fallback to file vocabulary
orig = vs._connect


def broken():
    raise RuntimeError("db down")


vs._connect = broken
open(vocab_file, "w", encoding="utf-8").write("منصة\n")
check(Vocabulary.load_merged().apply("منصه") == "منصة", "DB error falls back to the file")
vs._connect = orig

# page smoke (offscreen)
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from saghi.ui.vocabulary_page import VocabularyPage  # noqa: E402

page = VocabularyPage()
page.show()
n_before = len(vs.rules("approved"))
page.add_edit.setText("تجربة => تجربه")
page.add_btn.click()
check(len(vs.rules("approved")) == n_before + 1, "page: add word")
sug_id = vs.suggestions()[0]["id"]
page.findChildren(type(page.add_btn), "approve")[0].click()
check(sug_id in [x["id"] for x in vs.rules("approved")], "page: approve button")
vs._connect = broken
page.refresh()  # must not raise
vs._connect = orig
check(True, "page survives DB error")

print("ALL OK")
