"""mic_key.py against a fake hidutil: the user's own key mappings survive, and only ours is undone."""

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["SAGHI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from saghi import mic_key  # noqa: E402
from saghi.hotkey_labels import hotkey_label  # noqa: E402
from saghi.hotkey_spec import MIC_HOTKEY, is_valid_hotkey  # noqa: E402

_checks = 0


def check(ok, what):
    global _checks
    _checks += 1
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        sys.exit(1)


CAPS, ESC = 0x700000039, 0x700000029
state: dict = {}
calls: list = []
broken: set = set()


def listing():
    """Same shape as the real tool: one table row per keyboard, the mapping repeated."""
    if not state:
        return "RegistryID  Key                   Value\n10000075d   UserKeyMapping   (null)\n100000b5d   UserKeyMapping   (\n)\n"
    rows = ",\n".join(
        "        {\n        HIDKeyboardModifierMappingDst = %d;\n        HIDKeyboardModifierMappingSrc = %d;\n    }" % (d, s)
        for s, d in state.items()
    )
    return "RegistryID  Key                   Value\n" + "".join(
        f"{rid}   UserKeyMapping   (\n{rows}\n)\n" for rid in ("10000075d", "1000008c0")
    )


def fake(*args):
    calls.append(args[0])
    if args[0] in broken:
        return None
    if args[0] == "--get":
        return listing()
    state.clear()
    for item in json.loads(args[1])["UserKeyMapping"]:
        state[item["HIDKeyboardModifierMappingSrc"]] = item["HIDKeyboardModifierMappingDst"]
    return ""


mic_key._hidutil = fake
marker = mic_key._marker()

mic_key.disable()
check(calls == [], "never chosen: nothing is run")
check(mic_key.enable() and state == {mic_key.SRC: mic_key.DST} and marker.exists(), "on: mapped, marker written")
mic_key.disable()
check(state == {} and not marker.exists(), "off: mapping and marker gone")

state[CAPS] = ESC
mic_key.enable()
check(state == {CAPS: ESC, mic_key.SRC: mic_key.DST}, "the user's own mapping is kept when switching on")
mic_key.disable()
check(state == {CAPS: ESC}, "... and when switching off")

state[mic_key.SRC] = 0x70000003E
marker.touch()
mic_key.disable()
check(state[mic_key.SRC] == 0x70000003E, "someone else's mapping of the mic key is not removed")
state.clear()

broken.add("--get")
calls.clear()
check(mic_key.enable() is False and calls == ["--get"], "unreadable state: nothing is written")
broken.clear()
mic_key.enable()
broken.add("--set")
mic_key.disable()
check(marker.exists(), "undo failed: the marker stays for the next start")
broken.clear()
mic_key.disable()
check(state == {} and not marker.exists(), "... which finishes it")

check(MIC_HOTKEY == "vk:79" and is_valid_hotkey(MIC_HOTKEY), "the listener gets F18")
check("F5" in hotkey_label("mic"), "the label names the printed key")
print(f"\nALL PASSED ({_checks} checks)")
