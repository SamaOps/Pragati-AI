"""
Check the desktop agent's Windows abilities on a real Sama laptop, before the pilot.

Run on the laptop (no admin needed):
    python tools/agent_selftest.py            quick checks, nothing changes
    python tools/agent_selftest.py --act      also opens Notepad, presses keys, shows the pointer

Prints PASS / WARN / FAIL for each ability. Send the output to the dev team.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pragya.agent import winos  # noqa: E402


def report(name, ok, detail=""):
    tag = {True: "PASS", False: "FAIL", None: "WARN"}[ok]
    print(f"[{tag}] {name}{': ' + str(detail) if detail else ''}")


def main():
    if not winos.IS_WIN:
        print("Run this on the Windows laptop.")
        return
    winos.make_dpi_aware()
    act = "--act" in sys.argv
    os_ = winos.WinOS(log=lambda m: print("   log:", m))
    print(f"Windows build {sys.getwindowsversion().build}, screen {os_.screen_size()}, uiautomation: {bool(os_._uia)}")

    fg = os_.foreground()
    report("read the front window", bool(fg["process"]), f"{fg['process']} / {fg['title'][:40]}")
    for a in ("taskbar", "start_button", "search_box", "tray", "recycle_bin"):
        r = os_.anchor(a)
        report(f"find {a} on screen", True if r else (None if a in ("search_box", "recycle_bin") else False), r)
    report("battery", True if os_.battery() else None, os_.battery())
    report("clipboard", True, f"seq {os_.clipboard_seq()}")
    for app in ("notepad", "paint", "calculator", "settings", "word", "excel", "powerpoint"):
        report(f"app available: {app}", os_.installed(app) or None)
    report("start with Windows is on", winos.autostart_enabled() or None)

    if not act:
        print("\nAdd --act to try real actions (opens Notepad, presses Windows key, shows the pointer).")
        return

    from pragya.agent.overlay import Pointer

    p = Pointer(log=print)
    time.sleep(1)
    sb = os_.anchor("start_button")
    p.show(sb, "👆 Start")
    print("   A glowing ring should be around the Start button for 4 seconds.")
    time.sleep(4)
    p.hide()
    report("pointer overlay", p.ok, "check with your eyes")

    os_.keys("win")
    time.sleep(1.2)
    report("Start menu opens and is detected", os_.start_open(), os_.foreground()["process"])
    os_.keys("esc")
    time.sleep(0.8)
    report("Start menu closes", not os_.start_open())

    os_.open_app("notepad")
    hwnd = None
    for _ in range(20):
        hwnd = os_.find_app_window("notepad")
        if hwnd:
            break
        time.sleep(0.3)
    report("open Notepad and find its window", bool(hwnd), os_.window_title(hwnd) if hwnd else "")
    if hwnd:
        os_.focus(hwnd)
        os_.type_text("Pragati test नमस्ते")
        time.sleep(0.6)
        t = os_.window_title(hwnd)
        report("type text (Hindi too) and see the unsaved mark", "*" in t or None, t)
        os_.keys("ctrl", "a")
        seq = os_.clipboard_seq()
        os_.keys("ctrl", "c")
        time.sleep(0.4)
        report("copy is detected", os_.clipboard_seq() != seq)
        for op, want in (("minimize", "minimized"), ("restore", "normal"), ("maximize", "maximized")):
            os_.window_op(hwnd, op)
            time.sleep(0.6)
            report(f"window {op}", os_.window_state(hwnd) == want, os_.window_state(hwnd))
        print("   Closing Notepad: click Don't save when it asks.")
        os_.window_op(hwnd, "close")
    print("\nDone.")


if __name__ == "__main__":
    main()

