"""
Settings persistence: `settings.json` in the data dir (see paths.py),
atomic write (tmp file + os.replace, same pattern filejobs.py already
uses for manifest.json/staged outputs).

Deliberately has ZERO Qt dependency -- this module is plain Python so it
can be imported and unit-tested without a QApplication, and so any future
non-GUI consumer (e.g. a Phase 5 hotkey/recorder daemon) can read/write the
same settings file without pulling in PySide6.

Fields (per README_AR.md's «الإعدادات»
page):

    hotkey          str   default "ctrl+cmd" -- global hotkey, 1-2 keys (see hotkey_spec.py)
    microphone      str|None  device name, None = system default
    cleanup_level   str   "none" | "light" | "medium", default "light"
    autopaste       bool  default True
    live_typing     bool  default False -- type the stable words at the cursor
                                    while the user talks (livetype.py); needs
                                    autopaste. Off = one paste at the end
    save_recordings bool  default False
    waveform_style  str   "bars" | "line" | "dots" | "pulse", default "bars"
    waveform_color  str   hex color, default "#4A90D9"
    language        str   "ar" | "en", default "ar"
    launch_at_login bool  default False

    Phase 6 additions (README_AR.md's «مساعد OpenRouter الاختياري»). The
    API KEY itself is NOT one of these fields -- it's a secret, stored in
    the macOS Keychain via saghi/openrouter.py, never in settings.json. The
    model id and instructions below are not secrets, so they live here like
    every other setting.

    openrouter_enabled       bool  default False -- «إعادة الصياغة بعد التفريغ»
    openrouter_model         str   default "" -- free-form model id, e.g.
                                    "google/gemini-3.1-flash-lite"; any id
                                    valid on the user's OpenRouter account,
                                    never validated against a fixed list
    openrouter_instructions  str   default "" -- free-form rephrase
                                    instructions the user writes themselves

    Later additions:

    tap_to_toggle           bool  default True -- a quick tap of the hotkey
                                    (under 0.35 s) keeps recording until the
                                    next tap; holding still works as
                                    press-and-hold. Off = hold-only

    sound_feedback          bool  default True -- short system sound when a
                                    dictation starts, finishes, or fails
    history_retention_days  int   0 | 7 | 30 | 90, default 0 (keep forever);
                                    older history rows are pruned on start-up
                                    and whenever this changes
    auto_check_updates      bool  default False -- ask GitHub once a day
                                    whether a newer release exists (only a
                                    notice; nothing is installed without
                                    the user clicking "update"). Off by
                                    default so the app stays offline unless
                                    the user asks otherwise.
    last_update_check       str   UTC ISO-8601 of the last automatic check,
                                    "" = never
    glass_effect            bool  default True -- translucent macOS sidebar
                                    (ui/macos_glass.py); applies at the next
                                    launch
    floating_pill_mode      str   "always" | "active", default "always" --
                                    the old floating pill (removed; kept so old settings.json files load)
                                    stays on screen, or shows only while
                                    dictating
    floating_pill_pos       [x, y] | None -- where the user dragged the pill
                                    (global screen coordinates of its
                                    centre); None = default, bottom centre
    engine                  str   "gguf" | "pytorch", default "gguf" --
                                    the speech engine (engines.py). "gguf"
                                    runs the model quantized on
                                    transcribe.cpp (gguf_engine.py); applies
                                    at the next launch. SAGHI_ENGINE overrides.
                                    "pytorch" needs a model folder that
                                    releases from 0.3.0 no longer ship
                                    (developer machines only).
    gguf_model              str   default "" -- path to the .gguf file; ""
                                    = SAGHI_GGUF_MODEL or the bundled one
    gguf_variant            str   "fast" | "full", default "fast" -- which
                                    bundled GGUF: "fast" = Q6_K, "full" =
                                    Q8_0 (gguf_engine.find_model); applies at
                                    the next launch. A saved engine "pytorch"
                                    with no PyTorch folder means "full"
                                    (engines.model_choice).
    minutes_model           str   default "" -- Ollama model used for meeting
                                    minutes (the «النماذج» page); "" or a model
                                    that is no longer installed = the automatic
                                    pick (llm.detect), i.e. today's behaviour.

    Optional features, every switch off by default:

    fn_key                  bool  default False -- Fn alone is the dictation
                                    key; the saved hotkey does nothing while
                                    this is on (macOS only)
    mic_key                 bool  default False -- the same for the microphone
                                    key, F5 without Fn (mic_key.py, macOS only);
                                    fn_key wins if a file has both
    mute_while_dictating    bool  default False -- mute the Mac's output while
                                    recording (system_mute.py)
    recording_bar           bool  default False -- a floating bar with
                                    cancel / confirm buttons while recording
    quick_text_enabled      bool  default False -- two quick taps of the
                                    dictation key type `quick_text` instead of
                                    recording
    quick_text              str   default "" -- that text; "" = the switch
                                    does nothing
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable, Optional

from . import paths
from .hotkey_spec import normalize_hotkey

logger = logging.getLogger("saghi.settings")

_FILENAME = "settings.json"

VALID_CLEANUP_LEVELS = ("none", "light", "medium")
VALID_WAVEFORM_STYLES = ("bars", "line", "dots", "pulse")
VALID_LANGUAGES = ("ar", "en")
# The original two-modifier presets, kept as known-good examples. Any valid
# 1-2 key shortcut is accepted (hotkey_spec.parse_hotkey), not only these.
VALID_HOTKEYS = ("ctrl+cmd", "alt+cmd", "shift+cmd", "ctrl+alt", "ctrl+shift")
VALID_RETENTION_DAYS = (0, 7, 30, 90)
VALID_PILL_MODES = ("always", "active")
VALID_ENGINES = ("pytorch", "gguf")
VALID_GGUF_VARIANTS = ("fast", "full")


@dataclass
class Settings:
    hotkey: str = "ctrl+cmd"
    microphone: Optional[str] = None
    cleanup_level: str = "light"
    autopaste: bool = True
    live_typing: bool = False
    save_recordings: bool = False
    waveform_style: str = "bars"
    waveform_color: str = "#4A90D9"
    language: str = "ar"
    launch_at_login: bool = False
    openrouter_enabled: bool = False
    openrouter_model: str = ""
    openrouter_instructions: str = ""
    sound_feedback: bool = True
    tap_to_toggle: bool = True
    history_retention_days: int = 0
    auto_check_updates: bool = False
    last_update_check: str = ""
    glass_effect: bool = True
    floating_pill_mode: str = "always"
    floating_pill_pos: Optional[list] = None
    engine: str = "gguf"
    gguf_model: str = ""
    gguf_variant: str = "fast"
    minutes_model: str = ""
    fn_key: bool = False
    mic_key: bool = False
    mute_while_dictating: bool = False
    recording_bar: bool = False
    quick_text_enabled: bool = False
    quick_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def settings_path() -> Path:
    return paths.data_dir() / _FILENAME


def _coerce(data: dict) -> Settings:
    """
    Build a Settings from a raw dict, falling back to the default value for
    any field that's missing or has an invalid enum value -- never raises
    on a partial/corrupt file. Unknown extra keys in the file are ignored.
    """
    defaults = Settings()
    kwargs = {}
    for f in fields(Settings):
        kwargs[f.name] = data.get(f.name, getattr(defaults, f.name))
    s = Settings(**kwargs)

    if s.cleanup_level not in VALID_CLEANUP_LEVELS:
        s.cleanup_level = defaults.cleanup_level
    if s.waveform_style not in VALID_WAVEFORM_STYLES:
        s.waveform_style = defaults.waveform_style
    if s.language not in VALID_LANGUAGES:
        s.language = defaults.language
    s.hotkey = normalize_hotkey(s.hotkey, defaults.hotkey)
    if s.microphone is not None and not isinstance(s.microphone, str):
        s.microphone = defaults.microphone
    if s.waveform_color is not None and not isinstance(s.waveform_color, str):
        s.waveform_color = defaults.waveform_color
    if not isinstance(s.openrouter_model, str):
        s.openrouter_model = defaults.openrouter_model
    if not isinstance(s.openrouter_instructions, str):
        s.openrouter_instructions = defaults.openrouter_instructions
    if s.floating_pill_mode not in VALID_PILL_MODES:
        s.floating_pill_mode = defaults.floating_pill_mode
    s.floating_pill_pos = _coerce_point(s.floating_pill_pos)
    if s.engine not in VALID_ENGINES:
        s.engine = defaults.engine
    if not isinstance(s.gguf_model, str):
        s.gguf_model = defaults.gguf_model
    if s.gguf_variant not in VALID_GGUF_VARIANTS:
        s.gguf_variant = defaults.gguf_variant
    if not isinstance(s.minutes_model, str):
        s.minutes_model = defaults.minutes_model
    if not isinstance(s.last_update_check, str):
        s.last_update_check = defaults.last_update_check
    retention = s.history_retention_days
    if isinstance(retention, bool) or not isinstance(retention, (int, float)) or retention not in VALID_RETENTION_DAYS:
        s.history_retention_days = defaults.history_retention_days
    else:
        s.history_retention_days = int(retention)
    for bool_field in (
        "autopaste",
        "live_typing",
        "save_recordings",
        "launch_at_login",
        "openrouter_enabled",
        "sound_feedback",
        "tap_to_toggle",
        "auto_check_updates",
        "glass_effect",
        "fn_key",
        "mic_key",
        "mute_while_dictating",
        "recording_bar",
        "quick_text_enabled",
    ):
        if not isinstance(getattr(s, bool_field), bool):
            setattr(s, bool_field, getattr(defaults, bool_field))
    if not isinstance(s.quick_text, str):
        s.quick_text = defaults.quick_text
    if s.fn_key:
        s.mic_key = False

    return s


def _coerce_point(value) -> Optional[list]:
    """[x, y] of finite numbers (bools rejected) -> [int, int]; anything else -> None."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    out = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 1e6:
            return None
        out.append(int(round(v)))
    return out


def load() -> Settings:
    """Load settings.json. Missing file or any parse/validation problem -> defaults (file is NOT written)."""
    path = settings_path()
    if not path.exists():
        return Settings()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("settings.json root is not a JSON object")
        return _coerce(data)
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        logger.warning("settings.json missing/corrupt (%s) -- using defaults", exc)
        return Settings()


def save(settings: Settings) -> None:
    """Atomically write settings.json (tmp file + os.replace)."""
    paths.ensure_dirs()
    path = settings_path()
    tmp = path.parent / (path.name + ".tmp")
    tmp.write_text(json.dumps(settings.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class SettingsManager:
    """
    Stateful wrapper used by the GUI: holds the current Settings in memory
    (loaded once at construction), persists to disk on every change, and
    notifies registered listener callbacks -- the "simple change-
    notification hook" the Phase 4 task asks for, so UI widgets (and any
    later phase) can react without polling settings.json themselves.
    """

    def __init__(self) -> None:
        self._settings = load()
        self._listeners: list[Callable[[Settings], None]] = []

    @property
    def current(self) -> Settings:
        return self._settings

    def on_change(self, callback: Callable[[Settings], None]) -> None:
        self._listeners.append(callback)

    def update(self, **kwargs) -> Settings:
        """Set one or more fields, save immediately, and notify listeners."""
        for key, value in kwargs.items():
            if not hasattr(self._settings, key):
                raise AttributeError(f"Unknown setting: {key!r}")
            setattr(self._settings, key, value)
        save(self._settings)
        for cb in list(self._listeners):
            try:
                cb(self._settings)
            except Exception:
                logger.exception("Settings change-listener raised")
        return self._settings

    def reload(self) -> Settings:
        """Re-read settings.json from disk, replacing the in-memory copy (does not notify listeners)."""
        self._settings = load()
        return self._settings
