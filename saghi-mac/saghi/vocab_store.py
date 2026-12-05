"""
Learning dictionary: suggestions from the user's corrections.

When the user fixes a transcript, `learn(before, after)` aligns the two texts
word by word and records every small replacement as a *suggestion* in
`vocab_rules` (status 'suggested'). Nothing is ever applied automatically:
the user approves a suggestion on the Vocabulary page, and only approved
rules reach `approved_vocabulary()`, which merges them with `vocabulary.txt`
(file rules win on conflict; the file is never written).

Tables live in `saghi.db` (see paths.py), created on demand. The `history`
table is never touched. One short-lived connection per call, like history.py.
"""

from __future__ import annotations

import difflib
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

from . import vocabulary
from .paths import db_path, ensure_dirs
from .vocabulary import Vocabulary, normalize

_SCHEMA = """
CREATE TABLE IF NOT EXISTS vocab_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  heard TEXT NOT NULL, heard_norm TEXT NOT NULL, correct TEXT NOT NULL,
  scope TEXT NOT NULL DEFAULT 'global',
  status TEXT NOT NULL DEFAULT 'suggested',
  hits INTEGER NOT NULL DEFAULT 1,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  UNIQUE(heard_norm, correct)
);
CREATE TABLE IF NOT EXISTS vocab_examples (
  rule_id INTEGER NOT NULL REFERENCES vocab_rules(id) ON DELETE CASCADE,
  meeting_id INTEGER, segment_id INTEGER,
  before TEXT NOT NULL, after TEXT NOT NULL, created_at TEXT NOT NULL
);
"""

STATUSES = ("suggested", "approved", "archived")
_TOKEN = re.compile(r"[\w\u064B-\u0652\u0640\u0670]+")  # letters/digits + diacritics, no punctuation
_MAX_EXAMPLES_PER_RULE = 5

# Roughly the most common Arabic words (function words, pronouns, frequent
# verbs and nouns). A rule whose heard word is one of these would rewrite
# ordinary speech, so the UI warns before approving. Stored normalized.
_COMMON_RAW = """
في من على الى إلى عن مع هذا هذه ذلك تلك هذي هذا هناك هنا هنالك هو هي هم هن انا أنا انت أنت انتم نحن
ما ماذا لماذا كيف متى اين أين من لا نعم لم لن لو ان أن إن انه أنه انها أنها كان كانت كانوا يكون تكون
يكن ليس ليست قد كل بعض غير بين حتى بعد قبل عند عندما حيث ثم او أو و ف ب ل ك بل لكن لكنه لكنها
الذي التي الذين اللذان هذان اي أي اذا إذا اذ إذ مثل مثلا مثلاً جدا جداً فقط ايضا أيضا كذلك لذلك
لان لأن بسبب خلال ضد نحو دون سوى عبر حول فوق تحت امام أمام خلف داخل خارج الان الآن اليوم امس أمس غدا
غداً بكرة دائما دائماً احيانا أحيانا ابدا أبداً دايما شو وش ايش إيش ليش وين كيف كذا كده هكذا
قال قالت يقول تقول قالوا قل كان يكون عمل يعمل اعمل جاء يجي جا اجي ذهب يذهب راح يروح اخذ أخذ ياخذ
اعطى أعطى يعطي رأى شاف يشوف عرف يعرف اعرف علم يعلم اراد أراد يريد اريد ابي ابغى ابغا يبي
وجد يجد وضع يضع جعل يجعل بدأ يبدأ انتهى ينتهي خلص يخلص استطاع يستطيع اقدر يقدر تقدر
يمكن ممكن لازم لازمه يجب ينبغي مهم مهمه كثير كثيره قليل قليله كبير كبيره صغير صغيره جديد جديده
قديم قديمه كل كلها كلهم جميع نفس نفسه نفسها واحد واحده اثنين ثلاثه اربعه خمسه اول اولا أول أولا
ثاني ثانيا ثالث اخر آخر اخرى أخرى بعد بعدين طيب تمام زين ماشي اوكي يعني مو موب مب
ناس شخص رجل امراه مره مرة بيت شركه شركة عمل مشروع موضوع شي شيء امر أمر وقت يوم سنه سنة شهر اسبوع
ساعه ساعة دقيقه دقيقة وقت مكان مكانه بلد دوله دولة عالم حياه حياة طريق طريقه فكره فكرة سؤال جواب
مشكله مشكلة حل نظام خدمه خدمة منتج سعر مبلغ فلوس مال عميل عملاء زبون موظف مدير فريق اجتماع
الله ان شاء انشاء إن شاء الحمد لله شكرا شكراً مرحبا اهلا أهلا السلام عليكم سلام
هل لما يا انت اني إني انك إنك انها إنها انهم إنهم عليه عليها عليهم منه منها منهم له لها لهم به بها بهم
فيه فيها فيهم عنه عنها معه معها معهم الي إلي اليه اليها اليهم لي لك لنا لكم بي بك بنا بكم مني منك منا
مثله مثلها مثلهم ضمن امام عبر حسب وفق طوال اثناء أثناء بينما كما لقد قد سوف سيكون ستكون
كانه كأنه كأن لعل ليت ربما لعله اذن إذن اذا إذاً اما أما الا إلا وكذلك وايضا وأيضا
"""
COMMON_WORDS = frozenset(normalize(w) for w in _COMMON_RAW.split())


def is_common(heard: str) -> bool:
    """True if `heard` is (after normalizing) a very common Arabic word."""
    return normalize(heard.strip()) in COMMON_WORDS or _strip_prefix(normalize(heard.strip())) in COMMON_WORDS


def _strip_prefix(n: str) -> str:
    for pre in ("وال", "ال", "و"):
        if n.startswith(pre) and len(n) > len(pre) + 1:
            return n[len(pre):]
    return n


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(str(db_path()))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["common"] = is_common(d["heard"])
    return d


# ---- alignment ---------------------------------------------------------------


def _core(word: str) -> str:
    """Comparison form: no diacritics/spelling variants, no leading و/ال, no punctuation."""
    return _strip_prefix(normalize(word))


def _pairs(before: str, after: str) -> list[tuple[str, str]]:
    """(heard, correct) phrase pairs from a word-level diff, 1-1 / 1-2 / 2-1 only."""
    a = _TOKEN.findall(before or "")
    b = _TOKEN.findall(after or "")
    an = [normalize(t) for t in a]
    bn = [normalize(t) for t in b]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, an, bn, autojunk=False).get_opcodes():
        if tag != "replace":
            continue
        n_old, n_new = i2 - i1, j2 - j1
        # names are often one to three words on either side («لوما تيك» -> «لومي تك»)
        # bigger rewrites (3 -> 1) are sentence edits, not names
        if not (1 <= n_old <= 3 and 1 <= n_new <= 3 and abs(n_old - n_new) <= 1):
            continue
        heard = " ".join(a[i1:i2])
        correct = " ".join(b[j1:j2])
        # both sides equal once prefixes/spacing are ignored: not a real edit
        if "".join(_core(t) for t in a[i1:i2]) == "".join(_core(t) for t in b[j1:j2]):
            continue
        out.append((heard, correct))
    return out


def learn(before: str, after: str, meeting_id: Optional[int] = None,
          segment_id: Optional[int] = None) -> list[int]:
    """Record suggestions from one correction. Returns the rule ids touched."""
    pairs = _pairs(before, after)
    if not pairs:
        return []
    ids = []
    now = _now()
    with _connect() as c:
        for heard, correct in pairs:
            hn = " ".join(normalize(t) for t in heard.split())
            if not hn:
                continue
            row = c.execute("SELECT id FROM vocab_rules WHERE heard_norm=? AND correct=?", (hn, correct)).fetchone()
            if row:
                rid = row["id"]
                c.execute("UPDATE vocab_rules SET hits=hits+1, last_seen=? WHERE id=?", (now, rid))
            else:
                rid = c.execute(
                    "INSERT INTO vocab_rules (heard, heard_norm, correct, first_seen, last_seen) VALUES (?,?,?,?,?)",
                    (heard, hn, correct, now, now),
                ).lastrowid
            c.execute(
                "INSERT INTO vocab_examples (rule_id, meeting_id, segment_id, before, after, created_at) VALUES (?,?,?,?,?,?)",
                (rid, meeting_id, segment_id, before, after, now),
            )
            # keep only the latest few examples per rule
            c.execute(
                "DELETE FROM vocab_examples WHERE rule_id=? AND rowid NOT IN "
                "(SELECT rowid FROM vocab_examples WHERE rule_id=? ORDER BY rowid DESC LIMIT ?)",
                (rid, rid, _MAX_EXAMPLES_PER_RULE),
            )
            ids.append(rid)
    return ids


# ---- API ---------------------------------------------------------------------


def rules(status: Optional[str] = None) -> list[dict]:
    """Rules sorted by hits (then recency); each has `common` and `example` (latest or None)."""
    with _connect() as c:
        if status:
            rows = c.execute("SELECT * FROM vocab_rules WHERE status=? ORDER BY hits DESC, last_seen DESC", (status,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM vocab_rules ORDER BY hits DESC, last_seen DESC").fetchall()
        res = []
        for r in rows:
            d = _row(r)
            ex = c.execute("SELECT before, after FROM vocab_examples WHERE rule_id=? ORDER BY rowid DESC LIMIT 1", (d["id"],)).fetchone()
            d["example"] = dict(ex) if ex else None
            res.append(d)
        return res


def suggestions() -> list[dict]:
    return rules("suggested")


def _set_status(rule_id: int, status: str) -> None:
    with _connect() as c:
        c.execute("UPDATE vocab_rules SET status=? WHERE id=?", (status, rule_id))


def approve(rule_id: int) -> None:
    _set_status(rule_id, "approved")


def archive(rule_id: int) -> None:
    _set_status(rule_id, "archived")


def delete(rule_id: int) -> None:
    with _connect() as c:
        c.execute("DELETE FROM vocab_examples WHERE rule_id=?", (rule_id,))
        c.execute("DELETE FROM vocab_rules WHERE id=?", (rule_id,))


def add_manual(text: str) -> Optional[int]:
    """User-typed rule: `wrong => right`, or just a correct spelling. Approved at once (the user wrote it)."""
    text = (text or "").strip()
    if not text:
        return None
    if "=>" in text:
        heard, correct = (s.strip() for s in text.split("=>", 1))
    else:
        heard = correct = text
    if not heard or not correct:
        return None
    hn = " ".join(normalize(t) for t in heard.split())
    now = _now()
    with _connect() as c:
        row = c.execute("SELECT id FROM vocab_rules WHERE heard_norm=? AND correct=?", (hn, correct)).fetchone()
        if row:
            c.execute("UPDATE vocab_rules SET status='approved', last_seen=? WHERE id=?", (now, row["id"]))
            return row["id"]
        return c.execute(
            "INSERT INTO vocab_rules (heard, heard_norm, correct, status, first_seen, last_seen) VALUES (?,?,?,'approved',?,?)",
            (heard, hn, correct, now, now),
        ).lastrowid


def _approved_rows() -> list:
    """Approved rules, read-only and never blocking: no file is created, a busy
    or locked database gives up after 0.2 s (the caller falls back to the file)."""
    p = db_path()
    if not p.exists():
        return []
    conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=0.2)
    try:
        return conn.execute(
            "SELECT heard_norm, correct FROM vocab_rules WHERE status='approved' ORDER BY hits ASC, last_seen ASC"
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return []
        raise
    finally:
        conn.close()


def approved_vocabulary(path=None) -> Vocabulary:
    vocab = Vocabulary.load(path)
    rules, phrases = {}, {}
    for heard_norm, correct in _approved_rows():  # most-used last so it wins between DB rules
        (phrases if " " in heard_norm else rules)[heard_norm] = correct
    rules.update(vocab.rules)  # file rules win on conflict
    phrases.update(vocab.phrases)
    return Vocabulary(rules, phrases)


def _distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similar_clusters(max_distance: int = 2) -> list[list[str]]:
    """
    Groups of spellings (heard words in suggestions) that probably are the same
    word: normalized forms within `max_distance` edits and sharing the first
    letter. Only groups with 2+ different spellings are returned.
    """
    words = {}
    for r in rules("suggested"):
        words.setdefault(_core(r["heard"]) or r["heard_norm"], set()).add(r["heard"])
    keys = sorted(words)
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if a[:1] == b[:1] and _distance(a, b) <= max_distance:
                parent[find(a)] = find(b)
    groups = {}
    for k in keys:
        groups.setdefault(find(k), set()).update(words[k])
    return [sorted(g) for g in groups.values() if len(g) > 1]
