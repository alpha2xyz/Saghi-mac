"""
Checks for saghi/ui/recording_bar.py (the recording bar), driven with a fake clock.

Run from saghi-mac/:
  QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_recording_bar.py
"""

import math
import sys

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from saghi.ui import recording_bar  # noqa: E402

failures = 0
checks = 0


def check(cond, label):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        print("FAIL:", label)


T = [0.0]
isl = recording_bar.RecordingBar(clock=lambda: T[0])
isl.set_opens(True)  # the checks below cover the drawing code; the default is closed
states = []
isl.state_changed.connect(states.append)


def run(sec, step=0.016):
    for _ in range(int(sec / step)):
        T[0] += step
        isl._tick()


def render() -> QImage:
    img = QImage(isl.size(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    isl.render(img)
    return img


# --- pure helpers ---
check(recording_bar.level_from_rms(0.0) == 0.0, "silence maps to exactly 0")
check(recording_bar.level_from_rms(-1.0) == 0.0, "negative rms maps to 0")
check(recording_bar.level_from_rms(10.0) == 1.0, "loud is clamped to 1")
check(0 < recording_bar.level_from_rms(0.01) < recording_bar.level_from_rms(0.03) < 1, "level grows with rms")


class FakeScreen:
    def __init__(self, geo, free, dpi):
        self._v = (geo, free, dpi)

    def geometry(self):
        return self._v[0]

    def availableGeometry(self):
        return self._v[1]

    def physicalDotsPerInch(self):
        return self._v[2]


full = QRect(0, 0, 1470, 956)
cx, bottom = recording_bar.bar_position(FakeScreen(full, QRect(0, 33, 1470, 923), 128.5))
check(cx == 735 and abs((956 - bottom) / 128.5 * 2.54 - 2.0) < 0.01, "centred, 2 cm above the screen's edge")
cx, bottom = recording_bar.bar_position(FakeScreen(full, QRect(0, 33, 1470, 782), 128.5))
check(bottom == 815 - recording_bar._DOCK_GAP, "a tall Dock lifts it")
cx, bottom = recording_bar.bar_position(FakeScreen(QRect(1470, -200, 1920, 1080), QRect(1470, -200, 1920, 1080), 0.0))
check(cx == 1470 + 960 and 880 - 100 < bottom < 880 - 70, "second screen, unknown physical size")
check(len(recording_bar.bar_position(None)) == 2, "no screen: no crash")

# --- springs ---
s = recording_bar._Spring(recording_bar._OPEN_K, recording_bar._OPEN_C)
s.set(1.0, recording_bar._OPEN_K, recording_bar._OPEN_C)
peak = 0.0
for _ in range(200):
    s.step(0.01)
    peak = max(peak, s.x)
check(peak > 1.02, "open spring overshoots (bounce)")
check(s.settled and s.x == 1.0, "open spring settles on its target")
c = recording_bar._Spring(recording_bar._CLOSE_K, recording_bar._CLOSE_C)
c.x = 1.0
c.set(0.0, recording_bar._CLOSE_K, recording_bar._CLOSE_C)
low = 1.0
for _ in range(200):
    c.step(0.01)
    low = min(low, c.x)
check(low >= -0.01, "close spring does not undershoot (critically damped)")

# --- states ---
check(isl.state == "hidden", "starts hidden")
check(isl._shape()[2] == 0.0, "closed: invisible")

silence = lambda: (np.zeros(8), 0.0)  # noqa: E731
isl.show_recording(silence)
check(isl.state == "recording" and states[-1] == "recording", "show_recording -> recording")
run(1.0)
check(abs(isl._shape()[1].height() - recording_bar._STRIP) < 1.5 and isl._shape()[2] == 1.0, "recording opens the strip")
check(len(isl._levels) >= 4 and all(v == 0.0 for v in isl._levels), "silence records flat levels")
a = render().constBits().tobytes()
run(0.016 * 3)
check(all(v == 0.0 for v in isl._levels), "still flat after more frames")

loud = lambda: (np.zeros(8), 0.08)  # noqa: E731
isl.show_recording(loud)
run(1.0)
check(any(v > 0.5 for v in isl._levels), "voice gives tall bars")

isl.show_processing()
check(isl.state == "processing", "processing state")
check(isl._label, "processing shows a label")
run(0.1)
isl.hide_indicator()
check(isl.state == "hidden", "an early hide is idle at once")
check(abs(isl._shape()[1].height() - recording_bar._STRIP) < 1.5 and isl._shape()[2] == 1.0, "but stays open for the minimum processing time")
run(0.8)
check(isl._pending_close_at is None, "then closes")
run(1.0)
check(isl._shape()[2] == 0.0, "closed: invisible again")
check(not isl._timer.isActive(), "animation timer stops when settled")

isl.show_recording(silence)
run(0.3)
isl.show_discarded()
check(isl.state == "hidden", "discard closes at once")
run(1.0)

isl.show_error("x", auto_hide_ms=500)
check(isl.state == "error", "error state")

clicked = []
isl.open_requested.connect(lambda: clicked.append(1))
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(10, 10), QPointF(10, 10), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
isl.mouseReleaseEvent(ev)
check(clicked == [], "a click on the open bar never opens Saghi")

# idle = dormant: nothing drawn, mouse passes through to the app below
check(not isl.dormant, "open (error) is not dormant")
isl.hide_indicator()  # the error timer runs on the real clock
run(2.0)
check(isl.state == "hidden" and isl.dormant, "closed and settled goes dormant")
img = QImage(isl.size(), QImage.Format.Format_ARGB32)
img.fill(QColor(0, 0, 0, 0))
isl.render(img)
check(all(img.pixelColor(x, y).alpha() == 0 for x in range(0, img.width(), 4) for y in range(0, img.height(), 4)), "dormant bar paints nothing")
check(isl.mask().boundingRect().width() <= 1, "dormant mask is empty")
isl.mouseReleaseEvent(ev)
check(clicked == [], "a click while dormant does not open Saghi")
isl.show_recording(silence)
check(not isl.dormant, "dictation wakes the bar at once")
run(0.6)
check(abs(isl._shape()[1].height() - recording_bar._STRIP) < 1.5 and isl._shape()[2] == 1.0, "and it opens as before")
isl.hide_indicator()
run(2.0)
check(isl.dormant, "dormant again after dictation")

# set_opens(False): the bar never opens, but the state still changes
isl.set_opens(False)
isl.show_recording(silence)
check(isl.state == "recording" and isl.dormant, "closed bar: recording state, still dormant")
run(0.6)
check(isl._shape()[2] == 0.0, "closed bar: nothing opens while recording")
isl.hide_indicator()
run(2.0)


# --- cancel / confirm buttons ---
def mouse(w, kind, pos, button=Qt.MouseButton.LeftButton):
    types = {
        "press": QEvent.Type.MouseButtonPress,
        "release": QEvent.Type.MouseButtonRelease,
        "move": QEvent.Type.MouseMove,
        "double": QEvent.Type.MouseButtonDblClick,
    }
    held = Qt.MouseButton.NoButton if kind == "release" else button
    btn = Qt.MouseButton.NoButton if kind == "move" else button
    QApplication.sendEvent(w, QMouseEvent(types[kind], pos, pos, btn, held, Qt.KeyboardModifier.NoModifier))


got = []
isl.cancel_clicked.connect(lambda: got.append("cancel"))
isl.confirm_clicked.connect(lambda: got.append("confirm"))


def click(pos, button=Qt.MouseButton.LeftButton):
    got.clear()
    mouse(isl, "press", pos, button)
    mouse(isl, "release", pos, button)
    return list(got)


def centres():
    c = isl._button_centres()
    return c["cancel"], c["confirm"]


# default: a fresh bar stays closed, has nothing to click and passes the mouse through
fresh = recording_bar.RecordingBar(clock=lambda: T[0])
fresh_got = []
fresh.cancel_clicked.connect(lambda: fresh_got.append(1))
fresh.confirm_clicked.connect(lambda: fresh_got.append(1))
fresh.show_recording(silence)
for _ in range(60):
    T[0] += 0.016
    fresh._tick()
check(not fresh.opens and fresh.dormant and fresh.mask().boundingRect().width() <= 1, "default: closed, dormant, click-through")
check(fresh.state == "recording", "default: the state still changes")
for pos in fresh._button_centres().values():
    mouse(fresh, "press", pos)
    mouse(fresh, "release", pos)
check(fresh_got == [], "default: no signals")
fresh.hide_indicator()

isl.set_opens(True)
isl.show_recording(silence)
run(1.0)
x, ok = centres()
check(click(x) == ["cancel"], "X emits cancel exactly once")
check(click(ok) == ["confirm"], "check emits confirm exactly once")
check(x.x() < isl.width() / 2 < ok.x(), "X on the left, check on the right")
check(abs((x.x() + ok.x()) / 2 - isl.width() / 2) < 0.01, "equal side margins")
check(abs(x.y() - isl._shape()[1].center().y()) < 0.1, "vertically centred")
app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
check(centres()[0].x() < centres()[1].x() and click(centres()[0]) == ["cancel"], "not mirrored in right-to-left")
app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

wave = isl._wave_rect()
r = recording_bar._BTN / 2
check(wave.width() >= 100, "wave keeps at least 100 pt")
check(wave.left() - (x.x() + r) >= 6 and (ok.x() - r) - wave.right() >= 6, "wave does not touch the buttons")
for c in (x, ok):
    edge = [(c.x() + r * math.cos(a), c.y() + r * math.sin(a)) for a in [i * math.pi / 8 for i in range(16)]]
    check(all(isl.mask().contains(QPoint(int(px), int(py))) for px, py in edge), "mask covers the whole button")

check(click(QPointF(isl.width() / 2, x.y())) == [], "a click on the wave does nothing")
check(click(QPointF(x.x(), 1)) == [], "a click above a button does nothing")
check(click(x, Qt.MouseButton.RightButton) == [], "right button does nothing")

got.clear()
mouse(isl, "press", x)
mouse(isl, "move", QPointF(isl.width() / 2, x.y()))
check(not isl._pointer_in, "sliding off drops the pressed look")
mouse(isl, "release", QPointF(isl.width() / 2, x.y()))
check(got == [], "press, slide off, release: nothing")
mouse(isl, "press", x)
mouse(isl, "release", ok)
check(got == [], "press X, release on check: nothing")
mouse(isl, "press", QPointF(isl.width() / 2, x.y()))
mouse(isl, "release", ok)
check(got == [], "press elsewhere, release on a button: nothing")
got.clear()
mouse(isl, "press", ok)
mouse(isl, "release", ok)
mouse(isl, "double", ok)
mouse(isl, "release", ok)
check(got == ["confirm"], "a double click confirms once")

# an early hide leaves the bar open for a moment: the buttons must be dead
isl.show_processing()
check(click(x) == [] and click(ok) == [], "not live in processing")
run(0.3)
check(isl._btn_op.v == 0.0, "buttons vanish in processing")
isl.hide_indicator()
check(isl._open and click(ok) == [], "not live once idle, even while still open")
run(2.0)

isl.show_recording(silence)
run(1.0)
mouse(isl, "press", x)
got.clear()
isl.show_processing()
mouse(isl, "release", x)
check(got == [], "state change under a press: nothing")
isl.show_error("x", auto_hide_ms=60000)
run(0.5)
check(click(x) == [] and click(ok) == [], "not live in error")
check(isl._btn_op.v == 0.0, "buttons vanish in error")
isl.hide_indicator()
run(2.0)
check(click(x) == [] and isl.dormant, "dormant again after close, nothing to click")

# switch off while open
isl.show_recording(silence)
run(1.0)
x, ok = centres()
mouse(isl, "press", ok)
got.clear()
isl.set_opens(False)
mouse(isl, "release", ok)
check(got == [] and click(ok) == [], "off while open: buttons dead at once")
run(2.0)
check(isl.dormant and isl.mask().boundingRect().width() <= 1, "off while open: closes")
check(isl.state == "recording", "off while open: the state is the controller's")
isl.hide_indicator()

# set_buttons(False) and a failed native pin: open bar, no buttons
isl.set_opens(True)
isl.set_buttons(False)
isl.show_recording(silence)
run(1.0)
check(click(centres()[0]) == [] and isl._wave_rect().width() > 150, "set_buttons(False): full wave, no buttons")
isl.set_buttons(True)
isl._pin_ok = False
check(click(centres()[0]) == [] and isl._wave_rect().width() > 150, "no native pin: no buttons")
isl._pin_ok = True
check(click(centres()[0]) == ["cancel"], "pinned: buttons back")
isl.hide_indicator()
run(2.0)

# it is placed again each time it opens, never while it is on screen
places = []
_bp = recording_bar.bar_position
recording_bar.bar_position = lambda screen: (places.append(1), (700.0 + 100 * len(places), 500.0))[1]
isl.show_recording(silence)
run(1.0)
at = isl.pos()
isl.show_processing()
run(0.3)
check(len(places) == 1 and isl.pos() == at, "placed once per opening")
isl.hide_indicator()
run(2.0)
isl.show_recording(silence)
check(len(places) == 2 and isl.pos() != at, "the next opening follows the screen")
run(1.0)
check(QRect(QPoint(0, 0), isl.size()).contains(isl._shape()[1].toAlignedRect()), "the capsule fits its window")
isl.hide_indicator()
run(2.0)
recording_bar.bar_position = _bp

# drop-in API used by ui/dictation.py
for name in ("set_style", "set_color", "set_idle_mode", "set_glass_enabled", "set_anchor", "set_idle_status", "place_top", "place_bottom", "anchor"):
    check(callable(getattr(isl, name, None)), f"has {name}")

if failures:
    print(f"{failures} of {checks} checks FAILED")
    sys.exit(1)
print(f"ALL PASSED ({checks} checks)")
