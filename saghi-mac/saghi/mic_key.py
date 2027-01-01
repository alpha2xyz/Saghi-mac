"""
The microphone key (F5 pressed without Fn) as the dictation key, macOS only.

On Apple-silicon MacBooks that key does not send F5: the keyboard turns it into
the "voice command" consumer key, and macOS opens its own dictation or Siri.
While the user has chosen it in Settings, Saghi asks macOS (`hidutil`) to
deliver it as F18, a key no Mac laptop has, and listens for F18. Fn+F5 stays a
real F5 and every other key is untouched.

The change lives in memory only: macOS forgets it at restart. Saghi sets it
while it runs and takes it back on quit. A marker file says it is ours, so the
next start can undo it after a crash, and nothing is ever run for a user who
never chose this key. Other key mappings the user has are kept.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from typing import Optional

from . import paths

logger = logging.getLogger("saghi.mic_key")

MARKER_NAME = "mic_key_mapped"
SRC = 0xC000000CF  # consumer page, "voice command": the mic key without Fn
DST = 0x70000006D  # keyboard page, F18 (virtual key 79, hotkey_spec.MIC_HOTKEY)

_TIMEOUT_S = 2.0
_BLOCK = re.compile(r"\{([^{}]*)\}")
_FIELD = re.compile(r"HIDKeyboardModifierMapping(Src|Dst)\s*=\s*\"?(\d+)")


def _hidutil(*args: str) -> Optional[str]:
    try:
        done = subprocess.run(
            ["/usr/bin/hidutil", "property", *args], capture_output=True, text=True, timeout=_TIMEOUT_S
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("hidutil did not run: %s", exc)
        return None
    if done.returncode != 0:
        logger.warning("hidutil failed (%s): %s", done.returncode, done.stderr.strip()[:200])
        return None
    return done.stdout


def _parse(text: str) -> dict[int, int]:
    """Every {source: destination} in hidutil's listing (it repeats them per keyboard)."""
    out: dict[int, int] = {}
    for block in _BLOCK.findall(text):
        pair = {name: int(value) for name, value in _FIELD.findall(block)}
        if len(pair) == 2:
            out[pair["Src"]] = pair["Dst"]
    return out


def _write(mapping: dict[int, int]) -> bool:
    items = [
        {"HIDKeyboardModifierMappingSrc": src, "HIDKeyboardModifierMappingDst": dst} for src, dst in mapping.items()
    ]
    return _hidutil("--set", json.dumps({"UserKeyMapping": items})) is not None


def _marker():
    return paths.data_dir() / MARKER_NAME


def enable() -> bool:
    """Deliver the mic key as F18. False = macOS refused, nothing changed."""
    listing = _hidutil("--get", "UserKeyMapping")
    if listing is None:  # unknown state: writing could wipe the user's own mappings
        return False
    try:
        paths.ensure_dirs()
        _marker().touch()  # before the change, so a crash in between is still undone
    except OSError:
        logger.warning("Could not write the mic key marker", exc_info=True)
        return False
    mapping = _parse(listing)
    mapping[SRC] = DST
    if not _write(mapping):
        return False
    logger.info("Mic key is the dictation key")
    return True


def disable() -> None:
    """Give the mic key back to macOS. Does nothing unless Saghi took it."""
    if not _marker().exists():
        return
    listing = _hidutil("--get", "UserKeyMapping")
    if listing is None:
        return
    mapping = _parse(listing)
    if mapping.get(SRC) == DST:
        del mapping[SRC]
        if not _write(mapping):
            return  # the marker stays: tried again at the next start
    _marker().unlink(missing_ok=True)
    logger.info("Mic key given back to macOS")
