"""Didi's windows stay on the screen at every Windows display scaling (100%, 125%, 150%, 200%).
pywebview's move() multiplies by the scaling, so positions must be worked out from the scaled-down screen size.
Simulated Windows: no real window needed."""
import ctypes
import types
import unittest
from unittest import mock

from pragya.agent import service, winos


def fake_windows(width, height, dpi):
    def dpi_for_monitor(_monitor, _kind, x, _y):
        x._obj.value = dpi
        return 0
    return types.SimpleNamespace(
        user32=types.SimpleNamespace(GetSystemMetrics=lambda i: (width, height)[i], GetDpiForSystem=lambda: 96,
                                     MonitorFromWindow=mock.Mock(return_value=1)),
        shcore=types.SimpleNamespace(GetDpiForMonitor=dpi_for_monitor))


class FakeWindow:
    """Like pywebview on Windows: sizes and positions are given in scaled units."""
    def __init__(self, x, y, w, h, state="Normal"):
        self.x, self.y, self.width, self.height, self.on_top = x, y, w, h, False
        self.native = types.SimpleNamespace(WindowState=state)
    def resize(self, w, h): self.width, self.height = w, h
    def move(self, x, y): self.x, self.y = x, y
    def restore(self): self.native.WindowState = "Normal"
    def maximize(self): self.native.WindowState = "Maximized"


class WindowPlaceTest(unittest.TestCase):
    SCREENS = [(1366, 768, 96), (1366, 768, 120), (1920, 1080, 96), (1920, 1080, 120), (1920, 1080, 144), (3840, 2160, 192)]

    def on(self, width, height, dpi):
        p1 = mock.patch.object(winos, "IS_WIN", True)
        p2 = mock.patch.object(ctypes, "windll", fake_windows(width, height, dpi), create=True)
        p1.start(); p2.start(); self.addCleanup(p1.stop); self.addCleanup(p2.stop)

    def assert_visible(self, win, width, height, dpi):
        s = dpi / 96
        self.assertGreaterEqual(win.x, 0); self.assertGreaterEqual(win.y, 0)
        self.assertLessEqual((win.x + win.width) * s, width, f"{width}x{height} at {s:.0%}: off the right edge")

    def test_didi_opens_and_drags_on_the_screen(self):
        for width, height, dpi in self.SCREENS:
            with self.subTest(width=width, dpi=dpi):
                self.on(width, height, dpi)
                x, y = service.place_orb()
                win = FakeWindow(x, y, *service.EXPANDED)
                self.assert_visible(win, width, height, dpi)
                orb = service.OrbApi.__new__(service.OrbApi)
                orb._win, orb._log = win, lambda m: None
                win.resize(*service.COLLAPSED)
                orb.move_by(5000, 5000)  # dragged far past the corner
                self.assert_visible(win, width, height, dpi)
                self.assertLessEqual((win.y + win.height) * dpi / 96, height)

    def test_small_helper_window_and_back(self):
        from pragya.api import Api
        self.on(1920, 1080, 144)
        api = Api.__new__(Api)
        api._coach_prev, api._log = None, lambda m: self.fail(m)
        api._window = win = FakeWindow(50, 40, 1200, 600, "Maximized")
        api.coach(True)
        self.assertEqual((win.width, win.height, win.on_top), (440, 330, True))
        self.assertEqual(win.native.WindowState, "Normal", "a maximised window must be restored before it shrinks")
        self.assert_visible(win, 1920, 1080, 144)
        api.coach(False)
        self.assertEqual((win.x, win.y, win.width, win.height, win.on_top), (50, 40, 1200, 600, False))
        self.assertEqual(win.native.WindowState, "Maximized")


if __name__ == "__main__":
    unittest.main()
