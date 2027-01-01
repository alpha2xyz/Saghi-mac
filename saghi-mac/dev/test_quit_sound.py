#!/usr/bin/env python3
"""
Ending the app mid-recording must not leave the Mac muted: a quit that bypasses
the menu's quit, SIGTERM (dev/install_local.sh), and SIGTERM with a frozen UI.

Each case runs the real app.main() in a child process with a fake engine, API
server, keyboard listener, microphone and audio device: nothing on the real Mac
is touched.

Run:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) <venv>/bin/python dev/test_quit_sound.py
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def child(mode: str) -> None:
    import numpy as np
    from PySide6.QtCore import QTimer

    from saghi import engines, login_item, paths, system_mute
    from saghi.ui import app as app_module, dictation, single_instance, sounds

    def trail(text: str) -> None:
        with open(paths.data_dir() / "trail.txt", "a", encoding="utf-8") as handle:
            handle.write(text + "\n")

    class Backend:
        muted = False

        def default_output(self):
            return 1

        def uid(self, device):
            return "fake"

        def find(self, uid):
            return 1

        def can_mute(self, device):
            return True

        def get_mute(self, device):
            return self.muted

        def set_mute(self, device, muted):
            self.muted = muted
            trail("muted" if muted else "unmuted")

    class Listener:
        def __init__(self, combo="ctrl+cmd", **_callbacks):
            self.combo = combo

        def __getattr__(self, name):
            return lambda *a, **k: True

    class Recorder:
        device_name = None

        def start(self, device=None): ...

        def stop(self):
            return np.zeros(0, dtype=np.float32)

        def cancel(self): ...

        def level(self):
            return 0.0

    class Api:
        def __init__(self, *a, **k): ...

        def start(self): ...

        def stop(self): ...

    class Engine:
        is_loaded = True
        device = "cpu"
        stack_path = ""

        def status(self):
            return {"loaded": True, "device": "cpu", "stack_path": ""}

    real_mute = system_mute.SystemMute
    system_mute.SystemMute = lambda: real_mute(backend=Backend())
    dictation.HotkeyListener = Listener
    dictation.Recorder = Recorder
    sounds.play = lambda name: None
    app_module.ApiServerThread = Api
    engines.make_engine = lambda *a, **k: Engine()
    login_item.is_supported = lambda: False
    single_instance.notify_running = lambda *a: False
    single_instance.listen = lambda show: None

    real_build = app_module.build

    def build(argv=None):
        ctx = real_build(argv)
        ctx.settings_manager.update(mute_while_dictating=True, sound_feedback=False)

        def record():
            ctx.dictation._on_hold_started()
            deadline = time.time() + 5
            while not (paths.data_dir() / "trail.txt").exists() and time.time() < deadline:
                time.sleep(0.01)
            print("ready", flush=True)
            if mode == "bypass":
                ctx.app.exit(0)  # the event loop ends without _quit()
            elif mode == "frozen":
                time.sleep(30)  # the event loop is stuck: the scheduled quit never runs

        QTimer.singleShot(200, record)
        return ctx

    app_module.build = build
    sys.exit(app_module.main([]))


def run(mode: str) -> tuple:
    """(exit code, seconds from the signal to the exit, mute trail, child log)."""
    with tempfile.TemporaryDirectory() as data:
        env = dict(os.environ, SAGHI_DATA_DIR=data, QT_QPA_PLATFORM="offscreen")
        log = Path(data) / "child.log"
        with open(log, "w") as err:
            proc = subprocess.Popen(
                [sys.executable, __file__, mode], env=env, stdout=subprocess.PIPE, stderr=err, text=True
            )
        try:
            assert proc.stdout.readline().strip() == "ready", log.read_text()[-3000:]
            time.sleep(0.3)
            t0 = time.monotonic()
            if mode != "bypass":
                proc.send_signal(signal.SIGTERM)
            code = proc.wait(timeout=20)
            seconds = time.monotonic() - t0
        finally:
            proc.kill()
        trail = Path(data) / "trail.txt"
        return code, seconds, trail.read_text().split() if trail.exists() else [], log.read_text()


def main() -> None:
    checks = 0

    def check(cond, msg):
        nonlocal checks
        assert cond, f"FAILED: {msg}"
        checks += 1
        print(f"ok: {msg}")

    code, _s, trail, _log = run("bypass")
    check(code == 0 and trail == ["muted", "unmuted"], f"a quit that bypasses _quit() restores the sound ({code}, {trail})")

    code, seconds, trail, log = run("sigterm")
    check(trail == ["muted", "unmuted"], f"SIGTERM mid-recording restores the sound ({trail})")
    check(code == 0 and seconds < 2.0, f"... and the process ends within 2s (code {code}, {seconds:.2f}s)")
    check(log.count("Quitting Saghi") == 1, "... through the normal quit path")

    code, seconds, trail, _log = run("frozen")
    check(code == 0 and seconds < 2.0, f"SIGTERM still ends a frozen app within 2s (code {code}, {seconds:.2f}s)")
    check(trail == ["muted", "unmuted"], f"... with the sound restored ({trail})")

    print(f"\nALL PASSED ({checks} checks)")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        child(sys.argv[1])
    else:
        main()
