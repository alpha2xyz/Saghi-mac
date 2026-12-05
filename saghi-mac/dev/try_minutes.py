#!/usr/bin/env python3
"""
Manual trial of saghi.minutes against a local Ollama model (not part of the suite).

    PYTHONPATH=. python3 dev/try_minutes.py transcript.json [--model NAME] [--attendee N]... [--vocab W]...

The JSON is either a list of segments or {"segments": [...]}; a segment has
`text` and `start_s`/`end_s` (or `s`/`e`), and optionally `id`, `speaker`, `flags`.
Output goes to stdout only: nothing is written to disk, so a private transcript
never ends up in the repo.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from saghi import llm, minutes  # noqa: E402


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = d["segments"] if isinstance(d, dict) else d
    return [{
        "id": s.get("id", i), "start_s": s.get("start_s", s.get("s", 0.0)),
        "end_s": s.get("end_s", s.get("e", 0.0)), "speaker": s.get("speaker"),
        "text": s["text"], "flags": s.get("flags", []),
    } for i, s in enumerate(raw)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--model")
    ap.add_argument("--attendee", action="append", default=[])
    ap.add_argument("--vocab", action="append", default=[])
    a = ap.parse_args()

    segs = load(a.transcript)
    found = llm.detect()
    model = a.model or found.default
    if not model:
        sys.exit("no local model found (is Ollama running?)")
    print(f"model={model} ram={found.ram_gb:.0f}GB segments={len(segs)}", file=sys.stderr)
    backend = llm.OllamaBackend(model)
    t0 = time.time()
    try:
        out = minutes.build_minutes(segs, backend, a.attendee, a.vocab)
    finally:
        backend.unload()
    dt = time.time() - t0

    kept = sum(len(out[k]) for k in minutes.SECTIONS)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"\ntime={dt:.1f}s kept={kept} rejected={len(out['rejected'])}", file=sys.stderr)
    for k in minutes.SECTIONS:
        print(f"  {k}: {len(out[k])}", file=sys.stderr)
    for r in out["rejected"]:
        print(f"  rejected [{r.get('reason')}]", file=sys.stderr)


if __name__ == "__main__":
    main()
