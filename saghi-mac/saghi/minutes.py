"""
Meeting minutes with a deterministic fact checker.

The model only proposes. Every item it returns must cite transcript segment
ids (`evidence`), and a checker that does not use any model then verifies it:

  * evidence ids exist;
  * every number / percent / amount / date word in the item is in the cited
    segments (Western and Arabic-Indic digits, Arabic number words);
  * every proper name (attendees, vocabulary, Latin-script words) in the item
    is in the cited segments (text or speaker label);
  * enough of the item's content words occur in the cited segments;
  * an owner / due date is kept only if it is in the evidence;
  * a "decision" with no decisive phrase in its evidence is softened to
    «نُوقش ولم يُحسم».

Items that fail go to `rejected` with status "unsupported" and are never shown
as facts. Output of `build_minutes`:

    {"summary": [...], "decisions": [...], "actions": [...],
     "open_questions": [...], "rejected": [...]}

item = {"text", "evidence": [segment ids], "status": "ok"|"unsupported", ...}
Actions also carry "owner" and "due"; rejected items carry "kind" and "reason".
"""

from __future__ import annotations

import json
import re
from typing import Optional

from .vocabulary import normalize as _norm_word

NOT_FOUND = "لا أجد هذا في اجتماعاتك"
NO_OWNER = "بلا مسؤول"
NO_DUE = "بلا موعد"
DISCUSSED = "نُوقش ولم يُحسم"

CHUNK_SECONDS = 25 * 60
CHUNK_CHARS = 14000
OVERLAP_MIN = 0.4
SECTIONS = ("summary", "decisions", "actions", "open_questions")

DECISIVE = ("اتفقنا", "خلاص", "نعتمد", "قررنا", "تم الاتفاق", "اعتمدنا", "تقرر")


class MinutesError(RuntimeError):
    """The model did not return usable JSON."""


# ---------------------------------------------------------------- normalizing

_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_PREFIXES = ("وبال", "وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف", "ك")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
_WORD_RE = re.compile(r"[^\W\d_]+")
_LATIN_RE = re.compile(r"[a-z][a-z0-9\-]+")


def norm(text: str) -> str:
    t = (text or "").translate(_DIGIT_MAP)
    t = t.replace("٫", ".").replace("٬", ",").replace("،", " ")
    return _norm_word(t.lower())


def _tokens(text: str) -> list:
    return _WORD_RE.findall(norm(text))


def _variants(tok: str) -> set:
    out = {tok}
    for p in _PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) >= (2 if len(p) > 1 else 3):
            out.add(tok[len(p):])
    return out


def _num_value(s: str) -> float:
    if "," in s:
        head, _, tail = s.rpartition(",")
        s = (head + tail) if len(tail) == 3 else (head + "." + tail)
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return float("nan")


# ------------------------------------------------------------ number words

def _n(s: str) -> str:
    return _norm_word(s)


_UNITS = {}
for _w, _v in (("اثنين", 2), ("اثنان", 2), ("شهرين", 2), ("يومين", 2), ("اسبوعين", 2), ("ساعتين", 2), ("سنتين", 2), ("اثنتين", 2), ("ثنتين", 2), ("ثلاث", 3), ("ثلاثه", 3),
               ("اربع", 4), ("اربعه", 4), ("خمس", 5), ("خمسه", 5), ("ست", 6), ("سته", 6),
               ("سبع", 7), ("سبعه", 7), ("ثمان", 8), ("ثماني", 8), ("ثمانيه", 8),
               ("تسع", 9), ("تسعه", 9), ("عشر", 10), ("عشره", 10), ("احدعشر", 11),
               ("عشرين", 20), ("عشرون", 20), ("ثلاثين", 30), ("ثلاثون", 30),
               ("اربعين", 40), ("اربعون", 40), ("خمسين", 50), ("خمسون", 50),
               ("ستين", 60), ("ستون", 60), ("سبعين", 70), ("سبعون", 70),
               ("ثمانين", 80), ("ثمانون", 80), ("تسعين", 90), ("تسعون", 90)):
    _UNITS[_n(_w)] = _v

_HUNDRED = {_n(w) for w in ("ميه", "مايه", "مئه", "ميت", "مائه")}
_TWO_HUNDRED = {_n(w) for w in ("ميتين", "مئتين", "ميتان", "مئتان")}
_FUSED = {}  # ثلاثميه -> 300
for _stem, _v in (("ثلاث", 3), ("اربع", 4), ("خمس", 5), ("ست", 6), ("سبع", 7), ("ثمان", 8), ("تسع", 9)):
    for _suffix in ("ميه", "مايه", "مئه", "مائه", "ميت"):
        _FUSED[_n(_stem + _suffix)] = _v * 100
_THOUSAND = {_n(w) for w in ("الف", "الاف", "آلاف")}
_TWO_THOUSAND = {_n("الفين")}
_MILLION = {_n(w) for w in ("مليون", "ملايين")}
_BILLION = {_n(w) for w in ("مليار", "مليارات", "بليون")}


def _word_numbers(tokens: list) -> set:
    """Values of Arabic number-word phrases in a token list ("ثلاثة آلاف" -> 3000)."""
    vals, total, cur, active = set(), 0, 0, False

    def flush():
        nonlocal total, cur, active
        if active and total + cur > 0:
            vals.add(float(total + cur))
        total = cur = 0
        active = False

    for tok in tokens:
        hit = False
        for v in _variants(tok):
            if v in _UNITS:
                cur += _UNITS[v]; hit = True
            elif v in _FUSED:
                cur += _FUSED[v]; hit = True
            elif v in _TWO_HUNDRED:
                cur += 200; hit = True
            elif v in _HUNDRED:
                cur = cur * 100 if 0 < cur < 10 else cur + 100; hit = True
            elif v in _TWO_THOUSAND:
                total += 2000 + cur * 0; cur = 0; hit = True
            elif v in _THOUSAND:
                total += (cur or 1) * 1000; cur = 0; hit = True
            elif v in _MILLION:
                total += (cur or 1) * 1_000_000; cur = 0; hit = True
            elif v in _BILLION:
                total += (cur or 1) * 1_000_000_000; cur = 0; hit = True
            if hit:
                active = True
                break
        if not hit:
            flush()
    flush()
    return vals


_SCALED = re.compile(r"(\d+(?:\.\d+)?)\s*(الاف|الف|مليون|ملايين|مليار|مليارات)")
_SCALE = {"الاف": 1e3, "الف": 1e3, "مليون": 1e6, "ملايين": 1e6, "مليار": 1e9, "مليارات": 1e9}


def numbers(text: str) -> set:
    t = norm(text)
    # "3 آلاف" / "2.5 مليون": digits followed by a scale word
    t = _SCALED.sub(lambda m: f" {float(m.group(1)) * _SCALE[m.group(2)]:.0f} ", t)
    vals = {_num_value(m) for m in _NUM_RE.findall(t)}
    vals |= _word_numbers(_WORD_RE.findall(t))
    return {v for v in vals if v == v}


# ------------------------------------------------------------------- words

_DATE_WORDS = {_n(w) for w in (
    "يناير", "فبراير", "مارس", "ابريل", "مايو", "يونيو", "يوليو", "اغسطس", "سبتمبر",
    "اكتوبر", "نوفمبر", "ديسمبر", "كانون", "شباط", "اذار", "نيسان", "ايار", "حزيران",
    "تموز", "ايلول", "تشرين", "محرم", "رجب", "شعبان", "رمضان", "شوال", "الاحد", "الاثنين",
    "الثلاثاء", "الاربعاء", "الخميس", "الجمعه", "السبت", "بكره", "بكرا", "غدا", "امس")}

_STOP = {_n(w) for w in (
    "في", "من", "الى", "على", "عن", "مع", "هذا", "هذه", "ذلك", "تلك", "التي", "الذي",
    "كان", "كانت", "يكون", "تكون", "ان", "انه", "انها", "ثم", "او", "لا", "ما", "هو", "هي",
    "تم", "تمت", "ناقش", "ناقشوا", "نوقش", "نوقشت", "الاجتماع", "اجتماع", "المشاركون",
    "اتفق", "اتفقوا", "المتحدث", "بخصوص", "حول", "تناول", "تناولوا", "تحدث", "تحدثوا",
    "ذكر", "ذكروا", "ايضا", "كما", "عند", "بعد", "قبل", "كل", "بين", "هناك", "خلال",
    "لكن", "قال", "قالوا", "يجب", "ينبغي", "سيتم", "يتم", "الفريق", "المشاركين", "طرح",
    "اقترح", "اقترحوا", "تحديد", "مناقشه", "نقاش", "موضوع", "الموضوع", "حتى", "اذا", "لم",
    "قد", "لن", "ايضاح", "التاكيد", "بشان", "حيث", "اي", "وقد", "فقط", "ضروره")}


def _content_stems(text: str) -> list:
    out = []
    for tok in _tokens(text):
        if len(tok) < 3 or tok in _STOP or tok in _DATE_WORDS or _LATIN_RE.fullmatch(tok):
            continue
        if _word_numbers([tok]):
            continue
        out.append(tok)
    return out


def _stems_match(a: str, b: str) -> bool:
    va, vb = _variants(a), _variants(b)
    if va & vb:
        return True
    for x in va:
        for y in vb:
            n = min(len(x), len(y))
            if n >= 4 and abs(len(x) - len(y)) <= 3 and x[:n - 1 if n > 4 else n] == y[:n - 1 if n > 4 else n]:
                return True
    return False


def overlap(item_text: str, evidence_text: str) -> float:
    words = _content_stems(item_text)
    if not words:
        return 1.0
    ev = list({t for t in _tokens(evidence_text) if len(t) >= 2})
    hit = sum(1 for w in words if any(_stems_match(w, e) for e in ev))
    return hit / len(words)


# ----------------------------------------------------------------- checker

def _name_words(names) -> list:
    out = []
    for name in names or []:
        words = [w for w in _tokens(str(name)) if len(w) >= 3]
        if words:
            out.append(words)
    return out


class Checker:
    """Deterministic support check for one transcript."""

    def __init__(self, segments: list, attendees=(), vocabulary=()):
        self.by_id = {s["id"]: s for s in segments}
        self.pos = {s["id"]: k for k, s in enumerate(segments)}
        self.order = [s["id"] for s in segments]
        self.names = _name_words(list(attendees) + list(vocabulary))

    def evidence_text(self, ids) -> str:
        parts = []
        for i in ids:
            s = self.by_id[i]
            parts.append(s.get("text") or "")
            if s.get("speaker"):
                parts.append(str(s["speaker"]))
        return "\n".join(parts)

    def near_text(self, ids) -> str:
        """Cited segments plus their direct neighbours: used for the topic-overlap check
        only (a sentence often continues in the next segment); facts stay strict."""
        keep = set()
        for i in ids:
            k = self.pos[i]
            keep.update(self.order[max(0, k - 1):k + 2])
        return self.evidence_text([i for i in self.order if i in keep])

    def clean_ids(self, raw) -> Optional[list]:
        """Evidence ids as ints that all exist, or None."""
        if not isinstance(raw, list) or not raw:
            return None
        ids = []
        for x in raw:
            if isinstance(x, bool):
                return None
            if isinstance(x, str) and x.strip().lstrip("-").isdigit():
                x = int(x.strip())
            if not isinstance(x, int) or x not in self.by_id:
                return None
            if x not in ids:
                ids.append(x)
        return sorted(ids)

    def facts_problem(self, text: str, ev_text: str) -> Optional[str]:
        """First fact in `text` (number, date word, name, Latin word) missing from evidence."""
        missing = sorted(numbers(text) - numbers(ev_text))
        if missing:
            v = missing[0]
            return f"number:{int(v) if v == int(v) else v}"
        ev_tokens = _tokens(ev_text)
        ev_variants = set().union(*[_variants(t) for t in ev_tokens]) if ev_tokens else set()
        txt_tokens = _tokens(text)
        for tok in txt_tokens:
            if _variants(tok) & _DATE_WORDS and not (_variants(tok) & ev_variants):
                return f"date:{tok}"
        for words in self.names:
            for w in words:
                if any(w in _variants(t) for t in txt_tokens) and w not in ev_variants:
                    return f"name:{w}"
        ev_lower = norm(ev_text)
        for w in _LATIN_RE.findall(norm(text)):
            if w not in ev_lower:
                return f"name:{w}"
        return None

    def check(self, text: str, evidence, *, allow_empty_text=False) -> tuple:
        """-> (ids, problem). problem is None when supported."""
        ids = self.clean_ids(evidence)
        if ids is None:
            return None, "bad_evidence"
        if not isinstance(text, str) or (not text.strip() and not allow_empty_text):
            return ids, "empty"
        ev = self.evidence_text(ids)
        prob = self.facts_problem(text, ev)
        if prob:
            return ids, prob
        if overlap(text, self.near_text(ids)) < OVERLAP_MIN:
            return ids, "low_overlap"
        return ids, None

    def supported_owner(self, owner, ev_text: str) -> str:
        if not isinstance(owner, str) or not owner.strip():
            return NO_OWNER
        words = [w for w in _tokens(owner) if len(w) >= 3]
        ev = set().union(*[_variants(t) for t in _tokens(ev_text)]) if ev_text else set()
        if words and all(w in ev for w in words):
            return owner.strip()
        return NO_OWNER

    def supported_due(self, due, ev_text: str) -> str:
        if not isinstance(due, str) or not due.strip():
            return NO_DUE
        if self.facts_problem(due, ev_text) or overlap(due, ev_text) < 0.5:  # strict: cited text only
            return NO_DUE
        return due.strip()


def is_decisive(ev_text: str) -> bool:
    t = norm(ev_text)
    return any(norm(p) in t for p in DECISIVE)


def verify_item(chk: Checker, kind: str, raw: dict) -> dict:
    """Turn one model item into a checked item. Never raises on bad model output."""
    if not isinstance(raw, dict):
        return {"text": str(raw), "evidence": [], "status": "unsupported", "kind": kind,
                "reason": "malformed"}
    text = raw.get("text")
    ids, prob = chk.check(text, raw.get("evidence"))
    item = {"text": text.strip() if isinstance(text, str) else "", "evidence": ids or [],
            "status": "ok" if prob is None else "unsupported"}
    if prob:
        item["kind"] = kind
        item["reason"] = prob
        return item
    ev = chk.evidence_text(ids)
    if kind == "decisions" and not is_decisive(ev):
        item["text"] = f"{DISCUSSED}: {item['text']}"
        item["softened"] = True
    if kind == "actions":
        item["owner"] = chk.supported_owner(raw.get("owner"), ev)
        item["due"] = chk.supported_due(raw.get("due"), ev)
    return item


# ---------------------------------------------------------------- the model

def _item_schema(extra: Optional[dict] = None) -> dict:
    props = {"text": {"type": "string"},
             "evidence": {"type": "array", "items": {"type": "integer"}, "minItems": 1}}
    req = ["text", "evidence"]
    if extra:
        props.update(extra)
        req += list(extra)
    return {"type": "object", "properties": props, "required": req}


def minutes_schema() -> dict:
    arr = lambda extra=None: {"type": "array", "items": _item_schema(extra)}  # noqa: E731
    return {
        "type": "object",
        "properties": {
            "summary": arr(), "decisions": arr(),
            "actions": arr({"owner": {"type": "string"}, "due": {"type": "string"}}),
            "open_questions": arr(),
        },
        "required": list(SECTIONS),
    }


ASK_SCHEMA = {
    "type": "object",
    "properties": {"found": {"type": "boolean"}, "answer": {"type": "string"},
                   "evidence": {"type": "array", "items": {"type": "integer"}}},
    "required": ["found", "answer", "evidence"],
}


def _stamp(sec: float) -> str:
    sec = int(max(0, sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


# Flags that mean the line itself may be misheard. "number" only marks a line
# that holds a number (so the UI can point the user at it): it is not unclear.
UNCLEAR_FLAGS = frozenset({"repetition", "latin", "unclear"})


def transcript_lines(segments: list) -> str:
    out = []
    for s in segments:
        mark = " (unclear)" if UNCLEAR_FLAGS & set(s.get("flags") or []) else ""
        who = f" {s['speaker']}:" if s.get("speaker") else ""
        out.append(f"[{s['id']}] {_stamp(s.get('start_s', 0))}{who} {s['text']}{mark}")
    return "\n".join(out)


def _context(attendees, vocabulary) -> str:
    lines = []
    if attendees:
        lines.append("Attendees: " + ", ".join(attendees))
    if vocabulary:
        lines.append("Known spellings (names and terms, use exactly): " + ", ".join(vocabulary))
    return ("\n".join(lines) + "\n\n") if lines else ""


def minutes_prompt(segments: list, attendees=(), vocabulary=()) -> str:
    return (
        "You write meeting minutes from a transcript. The transcript is Arabic, "
        "automatic, and may contain recognition mistakes.\n"
        "Rules:\n"
        "1. Write every item in Arabic script only (Modern Standard Arabic, short sentences). "
        "Never write English sentences. Keep a brand or term in Latin letters only if the lines "
        "contain it in Latin letters.\n"
        "2. Use ONLY what is said in the transcript. Never add a name, person, number, "
        "amount, date or fact that is not in the lines. If unsure, leave it out.\n"
        "3. Every item needs `evidence`: the ids (the number in square brackets) of the "
        "lines that say it. Cite only lines that really contain the fact.\n"
        "4. Lines marked (unclear) may be wrongly transcribed. Do not correct or guess "
        "them, and do not take numbers, names or dates from them.\n"
        "5. Do not say who said or must do something unless the lines say it.\n"
        "6. decisions: only what the group clearly agreed. actions: tasks someone must "
        "do; `owner` and `due` only if stated, otherwise empty strings. open_questions: "
        "raised but not answered. summary: the main points.\n"
        "7. A section with nothing to report is an empty list.\n"
        "8. Each item is ONE short sentence (at most 20 words) in clear Modern Standard "
        "Arabic, in your own words. Never copy a transcript line; the summary has at most "
        "8 items for the main points only.\n"
        "Return JSON only.\n\n"
        f"{_context(attendees, vocabulary)}Transcript:\n{transcript_lines(segments)}\n\n"
        "اكتب كل البنود بالعربية فقط، وأرفق أرقام الأسطر في evidence لكل بند.\n")


def _parse(text: str) -> dict:
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        m = re.search(r"\{.*\}", text or "", re.S)
        try:
            d = json.loads(m.group(0)) if m else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise MinutesError("the model did not return JSON")
    return d


def _complete_json(llm, prompt: str, schema: dict, max_tokens: int) -> dict:
    last = None
    for _ in range(2):
        try:
            return _parse(llm.complete(prompt, json_schema=schema, max_tokens=max_tokens))
        except MinutesError as e:
            last = e
    raise last


def chunk_segments(segments: list, seconds: float = CHUNK_SECONDS,
                   chars: int = CHUNK_CHARS) -> list:
    chunks, cur, t0, size = [], [], None, 0
    for s in segments:
        start = s.get("start_s", 0)
        if cur and (start - t0 > seconds or size + len(s["text"]) > chars):
            chunks.append(cur)
            cur, t0, size = [], None, 0
        if t0 is None:
            t0 = start
        cur.append(s)
        size += len(s["text"])
    if cur:
        chunks.append(cur)
    return chunks


def _stem_set(text: str) -> set:
    return {sorted(_variants(t), key=len)[0] for t in _content_stems(text)}


def _merge(items: list, threshold: float = 0.6) -> list:
    """Drop near-duplicates (same section), keeping the union of evidence."""
    out, sets = [], []
    for it in items:
        s = _stem_set(it["text"])
        for k, o in enumerate(out):
            u = s | sets[k]
            if u and len(s & sets[k]) / len(u) >= threshold:
                o["evidence"] = sorted(set(o["evidence"]) | set(it["evidence"]))
                break
        else:
            out.append(it)
            sets.append(s)
    return out


def build_minutes(segments: list, llm, attendees=(), vocabulary=()) -> dict:
    attendees, vocabulary = list(attendees or []), list(vocabulary or [])
    chk = Checker(segments, attendees, vocabulary)
    result = {k: [] for k in (*SECTIONS, "rejected")}
    for chunk in chunk_segments(segments):
        raw = _complete_json(llm, minutes_prompt(chunk, attendees, vocabulary),
                             minutes_schema(), 2048)
        for kind in SECTIONS:
            entries = raw.get(kind)
            for entry in entries if isinstance(entries, list) else []:
                item = verify_item(chk, kind, entry)
                (result[kind] if item["status"] == "ok" else result["rejected"]).append(item)
    for kind in (*SECTIONS, "rejected"):
        result[kind] = _merge(result[kind])
    return result


# --------------------------------------------------------------------- ask

def ask(question: str, segments: list, llm) -> dict:
    """Answer only from `segments`. -> {"found", "answer", "evidence"}; fixed text if unsupported."""
    nope = {"found": False, "answer": NOT_FOUND, "evidence": []}
    if not segments or not (question or "").strip():
        return nope
    prompt = (
        "Answer the question using ONLY the transcript lines below. Answer in Arabic, "
        "briefly. Cite the ids (numbers in square brackets) of the lines that contain the "
        "answer. Never add a name, number, amount or date that is not in those lines. "
        "If the lines do not answer it, set found=false and answer \"\". Lines marked "
        "(unclear) may be wrongly transcribed.\n"
        "Return JSON only.\n\n"
        f"Question: {question.strip()}\n\nTranscript:\n{transcript_lines(segments)}\n\n"
        "اكتب الجواب بالعربية فقط.\n")
    raw = _complete_json(llm, prompt, ASK_SCHEMA, 512)
    if raw.get("found") is not True:
        return nope
    chk = Checker(segments)
    ids, prob = chk.check(raw.get("answer"), raw.get("evidence"))
    if prob:
        return nope
    return {"found": True, "answer": raw["answer"].strip(), "evidence": ids}
