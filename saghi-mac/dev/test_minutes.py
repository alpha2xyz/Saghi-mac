#!/usr/bin/env python3
"""
Tests for saghi.minutes (fact checker, softening, chunk merge, ask) and the
loopback-only rule of saghi.llm. A fake backend stands in for the model: no
network, no model. The meeting below is SYNTHETIC.

    PYTHONPATH=. python3 dev/test_minutes.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from saghi import llm, minutes  # noqa: E402

SEGS = [
    {"id": 1, "start_s": 0, "end_s": 20, "speaker": None, "flags": [],
     "text": "اجتماع اليوم عن مشروع المتجر الجديد وخلينا نبدأ بالميزانية"},
    {"id": 2, "start_s": 20, "end_s": 45, "speaker": None, "flags": [],
     "text": "الميزانية المقترحة خمسة آلاف ريال والتسليم يوم الخميس"},
    {"id": 3, "start_s": 45, "end_s": 70, "speaker": None, "flags": [],
     "text": "اتفقنا نعتمد التصميم الأزرق ونطلق النسخة التجريبية بعد ٣ أسابيع"},
    {"id": 4, "start_s": 70, "end_s": 95, "speaker": None, "flags": [],
     "text": "سامي بيجهز الصور للمتجر والدفع عن طريق Stripe يمكن نغيره"},
    {"id": 5, "start_s": 95, "end_s": 120, "speaker": None, "flags": [],
     "text": "ما حددنا بعد مين يتواصل مع شركة الشحن"},
]
ATT = ["سامي", "ليلى"]


class Fake:
    """Returns a fixed JSON answer per call (last one repeats)."""

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def complete(self, prompt, *, json_schema=None, max_tokens=1024):
        self.prompts.append((prompt, json_schema))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)


def run(items, segs=SEGS, **kw):
    base = {"summary": [], "decisions": [], "actions": [], "open_questions": []}
    base.update(items)
    return minutes.build_minutes(segs, Fake(base), attendees=ATT, **kw)


def reasons(r):
    return [x["reason"] for x in r["rejected"]]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    return cond


def main():
    ok = []

    r = run({"summary": [{"text": "الميزانية المقترحة خمسة آلاف ريال", "evidence": [2]}]})
    ok.append(check("correct item kept", len(r["summary"]) == 1 and not r["rejected"]
                    and r["summary"][0]["status"] == "ok" and r["summary"][0]["evidence"] == [2]))

    r = run({"summary": [{"text": "الميزانية المقترحة 5000 ريال", "evidence": [2]}]})
    ok.append(check("digits match number words", len(r["summary"]) == 1))

    r = run({"summary": [{"text": "الميزانية المقترحة ٥ آلاف ريال", "evidence": [2]}]})
    ok.append(check("digits + scale word accepted", len(r["summary"]) == 1))
    r = run({"summary": [{"text": "الميزانية المقترحة ٣ آلاف ريال", "evidence": [2]}]})
    ok.append(check("invented amount rejected", not r["summary"] and reasons(r) == ["number:3000"]
                    and r["rejected"][0]["status"] == "unsupported"))

    r = run({"summary": [{"text": "التسليم يوم الأحد", "evidence": [2]}]})
    ok.append(check("invented date rejected", reasons(r) == ["date:الاحد"]))

    r = run({"summary": [{"text": "الإطلاق التجريبي بعد أسبوعين", "evidence": [3]}]})
    ok.append(check("dual form counts as a number (2)", reasons(r) == ["number:2"]))
    r = run({"summary": [{"text": "الإطلاق التجريبي بعد ٣ أسابيع", "evidence": [3]}]})
    ok.append(check("Arabic-Indic digits accepted", len(r["summary"]) == 1))

    r = run({"summary": [{"text": "ليلى ستجهز الصور للمتجر", "evidence": [4]}]})
    ok.append(check("invented attendee name rejected", reasons(r) == ["name:" + minutes.norm("ليلى")]))

    r = run({"summary": [{"text": "الدفع عن طريق Stripe", "evidence": [4]}]})
    ok.append(check("Latin name present accepted", len(r["summary"]) == 1))
    r = run({"summary": [{"text": "الدفع عن طريق PayPal", "evidence": [4]}]})
    ok.append(check("invented Latin name rejected", reasons(r) == ["name:paypal"]))

    r = run({"summary": [{"text": "الميزانية خمسة آلاف ريال", "evidence": [99]}]})
    ok.append(check("bad evidence id rejected", reasons(r) == ["bad_evidence"]))
    r = run({"summary": [{"text": "الميزانية خمسة آلاف ريال", "evidence": []}]})
    ok.append(check("empty evidence rejected", reasons(r) == ["bad_evidence"]))

    r = run({"summary": [{"text": "تم التعاقد مع محامي لمراجعة العقد الدولي", "evidence": [1]}]})
    ok.append(check("unrelated claim rejected (low overlap)", reasons(r) == ["low_overlap"]))

    r = run({"summary": [{"text": "نطلق النسخة التجريبية بعد أسابيع ويتجهز الصور للمتجر", "evidence": [3]}]})
    ok.append(check("topic overlap may use the neighbouring segment", len(r["summary"]) == 1))
    r = run({"summary": [{"text": "الميزانية المقترحة خمسة آلاف ريال", "evidence": [3]}]})
    ok.append(check("number not in the cited segment rejected", reasons(r) == ["number:5000"]))

    r = run({"decisions": [{"text": "اعتماد التصميم الأزرق", "evidence": [3]}]})
    d = r["decisions"][0]
    ok.append(check("decisive phrase keeps the decision", not d.get("softened")
                    and d["text"] == "اعتماد التصميم الأزرق"))

    r = run({"decisions": [{"text": "تغيير طريقة الدفع", "evidence": [4]}]})
    d = r["decisions"][0]
    ok.append(check("no decisive phrase -> softened", d["softened"]
                    and d["text"].startswith(minutes.DISCUSSED) and d["status"] == "ok"))

    r = run({"actions": [
        {"text": "تجهيز الصور للمتجر", "owner": "سامي", "due": "", "evidence": [4]},
        {"text": "تجهيز الصور للمتجر", "owner": "ليلى", "due": "يوم السبت", "evidence": [4]},
        {"text": "تسليم المشروع", "owner": "", "due": "يوم الخميس", "evidence": [2]},
    ]})
    a = r["actions"]
    ok.append(check("owner kept only if in evidence", a[0]["owner"] == "سامي" and a[0]["due"] == minutes.NO_DUE))
    ok.append(check("invented owner/due dropped", len(a) == 2 and a[1]["due"] == "يوم الخميس"
                    and a[1]["owner"] == minutes.NO_OWNER))

    # unclear marker in the prompt, never "fixed"
    segs = [dict(SEGS[0]), dict(SEGS[1], flags=["number"])]
    fake = Fake({"summary": [], "decisions": [], "actions": [], "open_questions": []})
    minutes.build_minutes(segs, fake, ATT)
    prompt, schema = fake.prompts[0]
    ok.append(check("prompt numbers lines, marks unclear", "[1] 00:00 " in prompt
                    and "[2] 00:20 " in prompt and "(unclear)" in prompt
                    and prompt.count("(unclear)") >= 1))
    ok.append(check("schema forces evidence on every item",
                    all(schema["properties"][k]["items"]["required"][:2] == ["text", "evidence"]
                        and schema["properties"][k]["items"]["properties"]["evidence"]["minItems"] == 1
                        for k in minutes.SECTIONS)))

    # chunk merge: two 25-minute chunks, duplicate item merged with evidence kept
    long = [
        {"id": 1, "start_s": 0, "end_s": 30, "speaker": None, "flags": [],
         "text": "الميزانية المقترحة خمسة آلاف ريال للمتجر"},
        {"id": 2, "start_s": 1700, "end_s": 1730, "speaker": None, "flags": [],
         "text": "نرجع للميزانية المقترحة خمسة آلاف ريال للمتجر"},
    ]
    item = lambda i: {"summary": [{"text": "الميزانية المقترحة خمسة آلاف ريال للمتجر", "evidence": [i]}],  # noqa: E731
                      "decisions": [], "actions": [], "open_questions": []}
    fake = Fake(item(1), item(2))
    r = minutes.build_minutes(long, fake)
    ok.append(check("long meeting split into chunks", len(minutes.chunk_segments(long)) == 2
                    and len(fake.prompts) == 2))
    ok.append(check("chunk merge dedupes, keeps all evidence", len(r["summary"]) == 1
                    and r["summary"][0]["evidence"] == [1, 2]))

    # model answers with garbage -> clear error, never a fake result
    try:
        minutes.build_minutes(SEGS, Fake("not json"))
        ok.append(check("garbage output raises", False))
    except minutes.MinutesError:
        ok.append(check("garbage output raises", True))

    # ask()
    a = minutes.ask("كم الميزانية؟", SEGS, Fake({"found": True, "answer": "خمسة آلاف ريال", "evidence": [2]}))
    ok.append(check("ask: supported answer", a["found"] and a["evidence"] == [2]))
    a = minutes.ask("كم الميزانية؟", SEGS, Fake({"found": True, "answer": "عشرة آلاف ريال", "evidence": [2]}))
    ok.append(check("ask: invented number -> fixed text", not a["found"] and a["answer"] == minutes.NOT_FOUND))
    a = minutes.ask("من المحامي؟", SEGS, Fake({"found": False, "answer": "", "evidence": []}))
    ok.append(check("ask: not found -> fixed text", a["answer"] == "لا أجد هذا في اجتماعاتك"))

    # llm: loopback only, default model by RAM
    for bad in ("http://example.com:11434", "http://localhost:11434", "https://127.0.0.1",
                "http://127.0.0.1@evil.com", "http://10.0.0.5:11434"):
        try:
            llm.OllamaBackend("m", base_url=bad)
            ok.append(check(f"remote host refused: {bad}", False))
        except ValueError:
            ok.append(check(f"remote host refused: {bad}", True))
    try:
        llm.LlamaServerBackend("http://192.168.1.2:8080")
        ok.append(check("llama-server remote refused", False))
    except ValueError:
        ok.append(check("llama-server remote refused", True))
    names = ["gemma4:26b", "gemma4-e4b-arabic:q4km", "gemma4:e2b", "other:7b"]
    ok.append(check("default: E4B on 16 GB", llm.pick_default(names, 16) == "gemma4-e4b-arabic:q4km"))
    ok.append(check("26B hidden below 32 GB", "gemma4:26b" not in llm.allowed_models(names, 16)))
    ok.append(check("26B allowed at 32 GB", "gemma4:26b" in llm.allowed_models(names, 32)))
    ok.append(check("no small model: 26B only on 32 GB+", llm.pick_default(["gemma4:26b"], 16) is None
                    and llm.pick_default(["gemma4:26b"], 32) == "gemma4:26b"))

    failed = ok.count(False)
    print(f"\n{len(ok) - failed}/{len(ok)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
