"""The round Didi bubble on Windows: the window is cut to a circle when small, a rounded card when open,
on the window's own thread, and never left square (simulated Windows: no real window needed)."""
import ctypes
import sys
import time
import types
import unittest
from unittest import mock

from pragya.agent import winos


class Event:
    def __init__(self): self.handlers = []
    def __iadd__(self, fn): self.handlers.append(fn); return self
    def fire(self):
        for fn in self.handlers: fn(None, None)


class FakeForm:
    def __init__(self, w, h):
        self.Width, self.Height, self.WindowState = w, h, "Normal"
        self.SizeChanged, self.DpiChanged = Event(), Event()
        self.Handle = types.SimpleNamespace(ToInt32=lambda: 4242)
        self.invoked = 0
    def resize(self, w, h):
        self.Width, self.Height = w, h; self.SizeChanged.fire()
    def BeginInvoke(self, action):
        self.invoked += 1; action()


class FakeWin:
    def __init__(self, dpi):
        self.dpi, self.shapes = dpi, []
        self.user32 = types.SimpleNamespace(GetDpiForWindow=lambda h: self.dpi,
                                            SetWindowRgn=lambda h, rgn, redraw: self.shapes.append(rgn) or 1)
        self.gdi32 = types.SimpleNamespace(CreateEllipticRgn=lambda *a: ("circle",) + a[2:],
                                           CreateRoundRectRgn=lambda *a: ("card",) + a[2:4],
                                           DeleteObject=lambda r: None)


class OrbShapeTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeWin(dpi=120)  # 125% scaling, the usual school laptop
        self.patches = [mock.patch.object(winos, "IS_WIN", True),
                        mock.patch.object(ctypes, "windll", self.fake, create=True),
                        mock.patch.dict(sys.modules, {"System": types.SimpleNamespace(Action=lambda fn: fn)})]
        for p in self.patches: p.start()
        self.logs = []

    def tearDown(self):
        for p in self.patches: p.stop()

    def last(self):
        return self.fake.shapes[-1][0]

    def test_open_collapse_minimize_restore(self):
        form = FakeForm(550, 675)  # 440x540 CSS at 125%
        win = types.SimpleNamespace(native=form)
        self.assertTrue(winos.round_window(win, log=self.logs.append))
        self.assertEqual(self.last(), "card")
        form.resize(105, 105)  # collapsed: 84x84 CSS at 125%
        self.assertEqual(self.last(), "circle")
        n = len(self.fake.shapes)
        form.WindowState = "Minimized"; form.resize(160, 28)  # Windows' minimized strip
        self.assertEqual(len(self.fake.shapes), n, "no shape while minimized")
        form.WindowState = "Normal"; form.resize(105, 105)
        self.assertEqual(self.last(), "circle", "round again after restore")
        self.assertTrue(any("circle 105x105" in m for m in self.logs))

    def test_reshape_runs_on_window_thread_and_ends_round(self):
        form = FakeForm(550, 675)
        win = types.SimpleNamespace(native=form)
        winos.round_window(win, log=self.logs.append)
        # quick open-then-close: the late re-shapes must leave the circle, never a square
        form.Width, form.Height = 105, 105
        winos.reshape(win, self.logs.append)
        time.sleep(0.9)
        self.assertEqual(form.invoked, 3)
        self.assertEqual(self.last(), "circle")
        self.assertNotIn(0, self.fake.shapes, "the shape is never removed")

    def test_other_scaling(self):
        self.fake.dpi = 144  # 150%
        form = FakeForm(126, 126)
        winos.round_window(types.SimpleNamespace(native=form), log=self.logs.append)
        self.assertEqual(self.last(), "circle")
        form.DpiChanged.fire()
        self.assertEqual(self.last(), "circle")


if __name__ == "__main__":
    unittest.main()
