"""
The pointer: a see-through layer over the whole screen that draws a glowing ring and an arrow
around the real button the student should click ("click here"). Clicks pass straight through it.

Uses Tkinter (part of Python) in its own thread. On non-Windows systems it only logs.
"""
from __future__ import annotations

import queue
import threading

from .winos import IS_WIN

KEY = "#010203"  # this colour is made fully transparent


class Pointer:
    def __init__(self, log=print):
        self.log = log
        self.q: queue.Queue = queue.Queue()
        self.ok = IS_WIN
        if self.ok:
            threading.Thread(target=self._run, daemon=True, name="pointer").start()

    # public, thread-safe
    def show(self, rect, label: str = ""):
        """rect = (x, y, w, h) in screen pixels."""
        if rect:
            self.q.put(("show", rect, label))

    def hide(self):
        self.q.put(("hide", None, ""))

    # Tk thread
    def _run(self):
        try:
            import ctypes
            import tkinter as tk

            root = tk.Tk()
            root.withdraw()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-transparentcolor", KEY)
            root.configure(bg=KEY)
            u32 = ctypes.windll.user32
            x0, y0 = u32.GetSystemMetrics(76), u32.GetSystemMetrics(77)  # virtual screen (all monitors)
            w, h = u32.GetSystemMetrics(78), u32.GetSystemMetrics(79)
            root.geometry(f"{w}x{h}+{x0}+{y0}")
            cv = tk.Canvas(root, bg=KEY, highlightthickness=0, width=w, height=h)
            cv.pack()
            root.update_idletasks()
            hwnd = u32.GetParent(root.winfo_id()) or root.winfo_id()
            # layered + transparent (click-through) + tool window (no taskbar button) + never takes focus
            ex = u32.GetWindowLongW(hwnd, -20)
            u32.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x80 | 0x08000000)
            state = {"rect": None, "label": "", "t": 0}

            def draw():
                cv.delete("all")
                if not state["rect"]:
                    return
                x, y, rw, rh = state["rect"]
                x, y = x - x0, y - y0
                cx, cy = x + rw / 2, y + rh / 2
                pulse = 6 + (state["t"] % 10)
                rad = max(rw, rh) / 2 + 10
                for i, col in enumerate(("#F59E0B", "#FDE68A")):
                    r = rad + pulse + i * 6
                    cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=col, width=6 - i * 2)
                # arrow from above (or from below if the target is at the top of the screen)
                down = cy > 200
                ay = cy - rad - 70 if down else cy + rad + 70
                tip = cy - rad - pulse - 8 if down else cy + rad + pulse + 8
                cv.create_line(cx, ay, cx, tip, fill="#F59E0B", width=10, arrow="last", arrowshape=(24, 28, 12))
                if state["label"]:
                    ty = ay - 26 if down else ay + 26
                    tid = cv.create_text(cx, ty, text=state["label"], fill="#FFFFFF", font=("Nirmala UI", 18, "bold"))
                    bx = cv.bbox(tid)
                    if bx:
                        bg = cv.create_rectangle(bx[0] - 14, bx[1] - 8, bx[2] + 14, bx[3] + 8, fill="#4F46E5", outline="#4F46E5")
                        cv.tag_lower(bg, tid)

            def tick():
                try:
                    while True:
                        cmd, rect, label = self.q.get_nowait()
                        if cmd == "show":
                            state.update(rect=rect, label=label, t=0)
                            root.deiconify()
                            root.attributes("-topmost", True)
                        else:
                            state["rect"] = None
                            root.withdraw()
                except queue.Empty:
                    pass
                if state["rect"]:
                    state["t"] += 1
                    draw()
                root.after(80, tick)

            tick()
            root.mainloop()
        except Exception as e:  # noqa: BLE001
            self.ok = False
            self.log(f"pointer unavailable: {e}")
