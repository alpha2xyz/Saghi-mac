"""
Integration checks for the learning dictionary on the dictation path.

  * multi-word rules (the usual case for names: «لوما تك» -> «لومي تك»)
    are applied, from vocabulary.txt and from approved learned rules;
  * reading approved rules never blocks: a locked database falls back to the
    file within well under a second, and a fresh data dir is not written to.

Run: QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_vocab_integration.py
"""

import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp())

from saghi import paths, vocab_store  # noqa: E402
from saghi.vocabulary import Vocabulary  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        failures.append(name)


# 1. multi-word rule from the file
v = Vocabulary.parse("لوما تك => لومي تك\nمنصة\n")
out = v.apply("رحنا معرض لوما تك مع فريق المنصه")
check("file phrase rule applied", out == "رحنا معرض لومي تك مع فريق المنصة", out)
check("phrase does not eat partial match", v.apply("لوما واحد") == "لوما واحد", v.apply("لوما واحد"))
check("single-word rules still work", Vocabulary.parse("منصة").apply("المنصه") == "المنصة")

# 2. a fresh data dir: reading approved rules must not create the DB
fresh = tempfile.mkdtemp()
os.environ["SAGHI_DATA_DIR"] = fresh
voc_file = Path(fresh) / "vocabulary.txt"
voc_file.write_text("منصة\n", encoding="utf-8")
merged = Vocabulary.load_merged(voc_file)
check("no DB yet: file rules returned", merged.apply("المنصه") == "المنصة")
check("no DB yet: nothing written", not paths.db_path().exists())

# 3. approved multi-word learned rule applies
vocab_store.learn("رحنا لوما تك امس", "رحنا لومي تك امس")
rid = [r for r in vocab_store.suggestions() if r["correct"].startswith("لومي")]
check("phrase suggestion recorded", len(rid) == 1, str(vocab_store.suggestions()))
before = Vocabulary.load_merged(voc_file).apply("لوما تك")
check("suggestion not applied before approval", before == "لوما تك", before)
if rid:
    vocab_store.approve(rid[0]["id"])
after = Vocabulary.load_merged(voc_file).apply("زرنا لوما تك")
check("approved phrase rule applied", after == "زرنا لومي تك", after)

# 4. locked database: fall back to the file fast
lock = sqlite3.connect(str(paths.db_path()), timeout=0)
lock.execute("PRAGMA journal_mode=DELETE")
lock.execute("BEGIN EXCLUSIVE")
t0 = time.monotonic()
v4 = Vocabulary.load_merged(voc_file)
dt = time.monotonic() - t0
lock.rollback()
lock.close()
check("locked DB falls back under 1 s", dt < 1.0, f"{dt:.2f}s")
check("locked DB still applies file rules", v4.apply("المنصه") == "المنصة")

# 5. a two-word name corrected as two words is learned (2-to-2)
ids = vocab_store.learn("نروح لوما تيك بكرة", "نروح لومي تك بكرة")
two = [r for r in vocab_store.suggestions() if r["heard"] == "لوما تيك"]
check("2-to-2 name correction becomes one suggestion", len(ids) == 1 and len(two) == 1 and two[0]["correct"] == "لومي تك")

# 6. the Dictionary page refresh leaves no stale rows behind
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

qapp = QApplication.instance() or QApplication(sys.argv)
from saghi.ui.vocabulary_page import VocabularyPage  # noqa: E402

page = VocabularyPage()
page.refresh()
page.refresh()
qapp.processEvents()
heads = [w for w in page._body.findChildren(QLabel) if w.objectName() == "sectionTitle" and w.parent() is page._body]
check("refresh twice: one set of section titles", len(heads) == 2)

print("\nFAILED: " + ", ".join(failures) if failures else "\nALL PASSED")
sys.exit(1 if failures else 0)
