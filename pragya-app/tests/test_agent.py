"""Desktop agent: command understanding and real-screen guides, with a fake Windows."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya.agent import brain  # noqa: E402
from pragya.agent.winos import DevOS  # noqa: E402
from pragya.safety import Safety  # noqa: E402

CONTENT = ROOT / "ui" / "content"


class FakeOS(DevOS):
    real = True

    def __init__(self):
        super().__init__(log=lambda *_: None)
        self.start = False
        self.windows = {}  # app -> {"hwnd", "state", "title"}
        self.clip = 1
        self.fg = {"hwnd": 100, "title": "Desktop", "process": "explorer.exe", "cls": "Progman"}

    def open_app(self, app):
        self._rec("open_app", app)
        self.windows[app] = {"hwnd": 200 + len(self.windows), "state": "normal", "title": f"Untitled - {app}"}
        return True

    def open_folder(self, path):
        self._rec("open_folder", str(path))
        return True

    def keys(self, *combo):
        self._rec("keys", *combo)
        if combo == ("win",):
            self.start = True
        if combo in (("esc",), ("enter",)):
            self.start = False
        if combo == ("ctrl", "c"):
            self.clip += 1

    def start_open(self):
        return self.start

    def foreground(self):
        return dict(self.fg)

    def last_user_window(self):
        return dict(self.fg)

    def find_app_window(self, app):
        w = self.windows.get(app)
        return w["hwnd"] if w and w["state"] != "closed" else None

    def _by(self, hwnd):
        return next((w for w in self.windows.values() if w["hwnd"] == hwnd), None)

    def window_state(self, hwnd):
        w = self._by(hwnd)
        return w["state"] if w else "closed"

    def window_exists(self, hwnd):
        return self.window_state(hwnd) != "closed"

    def window_title(self, hwnd):
        w = self._by(hwnd)
        return w["title"] if w else ""

    def window_op(self, hwnd, op):
        self._rec("window", hwnd, op)
        w = self._by(hwnd)
        if w:
            w["state"] = {"minimize": "minimized", "maximize": "maximized", "restore": "normal", "close": "closed"}[op]
        return True

    def anchor(self, name, hwnd=None):
        return (10, 10, 40, 40) if name != "recycle_bin" else None

    def clipboard_seq(self):
        return self.clip

    def battery(self):
        return {"percent": 15, "charging": False}


class Pointer:
    def __init__(self):
        self.shown = []

    def show(self, rect, label=""):
        self.shown.append(rect)

    def hide(self):
        self.shown.append(None)


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def make(student_dir=None):
    said, ui, opened = [], [], []
    os_, ptr, clock = FakeOS(), Pointer(), Clock()
    st = {"id": "s1", "name": "Riya", "lang": "hi", "dir": str(student_dir)} if student_dir else None
    a = brain.Agent(CONTENT, os_, ptr, lambda m, lang: said.append(m), lambda s: ui.append(s),
                    ask=lambda q, lang, ctx, **k: {"text": {"en": "faq answer", "hi": "faq"}, "source": "faq"},
                    safety=Safety(CONTENT), student=lambda: st, open_lessons=lambda: opened.append(1),
                    log=lambda *_: None, clock=clock)
    brain.Runner._loop = lambda self: None  # tests drive tick() themselves
    return a, os_, ptr, clock, said, ui, opened


def last_en(said):
    m = said[-1]
    return m["en"] if isinstance(m, dict) else m


class Commands(unittest.TestCase):
    def test_open_app_in_three_languages(self):
        for text in ("open notepad", "notepad kholo", "नोटपैड खोलो", "notepad"):
            a, os_, *_ , said, ui, _ = make()
            self.assertEqual(a.handle(text), "open", text)
            self.assertIn(("open_app", "notepad"), os_.calls)
        self.assertIn("Windows key", last_en(said))  # teaches the shortcut

    def test_how_to_open_starts_guide_instead(self):
        a, os_, *_ = make()
        self.assertEqual(a.handle("notepad kaise kholte hain"), "guide:open_app")
        self.assertNotIn(("open_app", "notepad"), os_.calls)

    def test_volume_and_window_commands(self):
        a, os_, *_ = make()
        os_.fg = {"hwnd": 300, "title": "x", "process": "notepad.exe", "cls": "Notepad"}
        self.assertEqual(a.handle("awaaz badhao"), "volume_up")
        self.assertEqual(os_.calls.count(("keys", "vol_up")), 5)
        self.assertEqual(a.handle("volume kam karo"), "volume_down")
        self.assertEqual(a.handle("mute"), "mute")
        self.assertEqual(a.handle("isko band karo"), "close")
        self.assertIn(("window", 300, "close"), os_.calls)

    def test_close_on_desktop_does_nothing(self):
        a, os_, *_ = make()
        self.assertEqual(a.handle("close this"), "no_window")

    def test_what_is_this(self):
        a, os_, _, _, said, *_ = make()
        os_.fg = {"hwnd": 300, "title": "Untitled - Notepad", "process": "notepad.exe", "cls": "Notepad"}
        a.handle("yeh kya hai")
        self.assertIn("Notepad", last_en(said))
        os_.start = True
        a.handle("what is this")
        self.assertIn("Start menu", last_en(said))

    def test_battery_time_lessons_question(self):
        a, _, _, _, said, _, opened = make()
        self.assertEqual(a.handle("battery kitni hai"), "battery")
        self.assertIn("charger", last_en(said))
        self.assertEqual(a.handle("what time is it"), "time")
        self.assertEqual(a.handle("padhai shuru karo"), "lessons")
        self.assertEqual(opened, [1])
        self.assertEqual(a.handle("why does a computer need electricity to work every day"), "answer:faq")

    def test_safety_first(self):
        a, os_, *_ = make()
        self.assertEqual(a.handle("open notepad and show porn"), "safety")
        self.assertNotIn(("open_app", "notepad"), os_.calls)  # unsafe text never triggers an action

    def test_search_query_extraction(self):
        a, *_ = make()
        self.assertEqual(a.search_query("search for calculator"), "calculator")
        self.assertEqual(a.search_query("paint dhundo"), "paint")
        self.assertEqual(a.handle("search for calculator"), "guide:search_computer")

    def test_language_switch(self):
        a, _, _, _, said, *_ = make()
        a.handle("english")
        self.assertEqual(a.lang, "en")
        a.handle("hindi mein bolo")
        self.assertEqual(a.lang, "hi")

    def test_tour_offer_yes(self):
        a, _, _, _, said, ui, _ = make()
        a.greet(first_time=True)
        self.assertEqual(ui[-1]["mode"], "offer")
        self.assertEqual(a.handle("haan"), "guide:desktop_tour")


class Guides(unittest.TestCase):
    def test_open_app_guide_watches_real_screen(self):
        a, os_, ptr, clock, said, ui, _ = make()
        a.handle("how do I open paint")
        g = a.guide
        self.assertEqual(g.i, 0)
        self.assertIsNotNone(ptr.shown[-1])  # pointing at Start
        g.tick()
        self.assertEqual(g.i, 0)  # nothing happened yet
        os_.keys("win")  # the child presses Start
        g.tick()
        self.assertEqual(g.i, 1)
        self.assertIn("paint", said[-1]["en"])  # "Now type: paint"
        os_.open_app("paint")  # child typed and pressed Enter
        g.tick()  # confirm_or_app passes
        g.tick()  # app_open passes
        self.assertEqual(g.i, 3)
        clock.t += 3
        g.tick()
        self.assertFalse(g.active)
        self.assertEqual(ui[-1]["mode"], "done")

    def test_hints_then_offer_then_do_it(self):
        a, os_, ptr, clock, said, ui, _ = make()
        a.start_guide("switch_windows")
        g = a.guide
        clock.t = 21
        g.tick()
        self.assertEqual(g.hints, 1)
        clock.t = 41
        g.tick()
        self.assertEqual(a.pending, ("do_step",))
        self.assertTrue(ui[-1].get("offer_do"))
        self.assertEqual(a.handle("haan"), "guide_do")
        self.assertIn(("keys", "alt", "tab"), os_.calls)
        os_.fg = {"hwnd": 555, "title": "x", "process": "notepad.exe", "cls": "Notepad"}
        g.tick()
        self.assertEqual(g.i, 1)

    def test_make_folder_in_student_folder_only(self):
        with tempfile.TemporaryDirectory() as d:
            a, os_, *_ = make(Path(d))
            self.assertEqual(a.handle("folder kaise banate hain"), "guide:make_folder")
            g = a.guide
            self.assertIn(("open_folder", d), [(c[0], c[1]) for c in os_.calls if c[0] == "open_folder"])
            g.confirm()  # right-clicked (cannot be seen; trusted after "done")
            g.confirm()
            self.assertEqual(g.i, 1)
            (Path(d) / "New folder").mkdir()
            g.tick()
            self.assertEqual(g.i, 2)
            (Path(d) / "New folder").rename(Path(d) / "My Work")
            g.tick()
            self.assertEqual(g.i, 3)

    def test_window_buttons_guide(self):
        a, os_, ptr, clock, *_ = make()
        a.handle("minimize kaise karte hain")
        g = a.guide
        self.assertEqual(g.g["id"], "window_buttons")
        g.tick()
        hwnd = g.target
        self.assertIsNotNone(hwnd)
        for op in ("minimize", "restore", "maximize", "close"):
            os_.window_op(hwnd, op)
            g.tick()
        self.assertEqual(g.i, 4)

    def test_stop_and_tour_skips_missing_icon(self):
        a, os_, ptr, clock, said, ui, _ = make()
        a.start_guide("desktop_tour")
        g = a.guide
        clock.t = 5; g.tick()
        clock.t = 11; g.tick()
        os_.keys("win"); g.tick()
        os_.keys("esc"); g.tick()
        clock.t = 30; g.tick()  # tray step done -> recycle bin has no position -> skipped
        self.assertEqual(g.i, 6)
        self.assertEqual(a.handle("ruko"), "guide_stop")
        self.assertFalse(g.active)
        self.assertIsNone(ptr.shown[-1])

    def test_no_student_folder_guide_refuses_safely(self):
        a, *_ = make()
        a.handle("folder kaise banate hain")
        self.assertFalse(a.guide.active)


if __name__ == "__main__":
    unittest.main()
