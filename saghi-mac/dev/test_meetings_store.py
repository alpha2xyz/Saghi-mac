#!/usr/bin/env python3
"""Meetings store: CRUD, cascade delete, edit + FTS re-index, Arabic search variants. No model.

Run (from saghi-mac/):
    PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python dev/test_meetings_store.py
"""
import os
import sys
import tempfile

os.environ.setdefault("SAGHI_DATA_DIR", tempfile.mkdtemp(prefix="saghi-meet-store-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from saghi.meetings import store  # noqa: E402

_n = 0


def check(cond, msg):
    global _n
    assert cond, f"FAILED: {msg}"
    _n += 1
    print(f"ok: {msg}")


def seg(i, text, flags=()):
    return {"start_s": i * 5.0, "end_s": i * 5.0 + 4, "raw_text": text, "text": text, "flags": list(flags)}


m1 = store.create_meeting("اجتماع الميزانية", duration_s=60)
m2 = store.create_meeting("اجتماع المبيعات", duration_s=30, status="done")
ids1 = store.add_segments(m1, [seg(0, "ناقشنا الميزانية السنوية"), seg(1, "المنصة الجديدة جاهزة", ["number"]), seg(2, "شكرا")])
ids2 = store.add_segments(m2, [seg(0, "أرقام المبيعات ممتازة")])

check(len(store.list_meetings()) == 2, "two meetings listed")
check(store.list_meetings()[0]["id"] == m2, "newest first")
check(store.get_meeting(m1)["title"] == "اجتماع الميزانية", "get meeting")
check([s["idx"] for s in store.list_segments(m1)] == [0, 1, 2], "segments ordered")
check(store.list_segments(m1)[1]["flags"] == ["number"], "flags round trip")
check(store.get_meeting(99) is None, "missing meeting is None")

# search: ال / أ / ة variants
h = store.search("الميزانيه")
check(len(h) == 1 and h[0]["meeting_id"] == m1 and h[0]["idx"] == 0 and h[0]["start_s"] == 0.0, "ة/ه + ال variant finds line")
check(len(store.search("منصه")) == 1, "ة typed as ه finds المنصة")
check(len(store.search("اجتماع")) == 0, "title is not searched, only lines")
check(len(store.search("ارقام")) == 1 and store.search("ارقام")[0]["meeting_id"] == m2, "أ typed as ا finds أرقام")
check(len(store.search("أرقام المبيعات")) == 1, "two-word AND query")
check(len(store.search("ميزانيه مبيعات")) == 0, "AND across different lines is empty")
check(len(store.search("شك")) == 1, "short query uses LIKE fallback")
check(store.search("") == [] and store.search("   ") == [], "empty query")
check(len(store.search('"') ) == 0, "quote char does not crash")

# edit re-indexes
store.update_segment_edit(ids1[2], "شكرا لحضوركم الكريم")
check(len(store.search("لحضوركم")) == 1, "edited text searchable")
check(len(store.search("شكرا")) == 1 and store.search("شكرا")[0]["text"] == "شكرا لحضوركم الكريم", "hit returns edited text")
store.update_segment_edit(ids1[0], "ناقشنا التسويق")
check(store.search("الميزانيه") == [], "old text no longer matches after edit")
check(store.get_segment(ids1[0])["raw_text"] == "ناقشنا الميزانية السنوية", "raw_text never changes")
store.update_segment_edit(ids1[0], None)
check(len(store.search("الميزانيه")) == 1, "clearing the edit restores the search")

# cascade
store.delete_meeting(m1)
check(store.get_meeting(m1) is None and store.list_segments(m1) == [], "delete cascades to segments")
check(store.search("الميزانيه") == [] and store.search("لحضوركم") == [], "deleted lines leave the index")
check(len(store.search("ارقام")) == 1, "other meeting untouched")
store.update_meeting(m2, title="x", status="failed")
check(store.get_meeting(m2)["status"] == "failed", "update meeting")
print(f"{_n} checks passed")
