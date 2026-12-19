"""
The agent's hands and eyes on Windows, using only built-in Windows APIs (ctypes) plus the optional
`uiautomation` package for finding taskbar buttons by name.

Safety: the agent can only press keys, open apps from the whitelist in agent.json, change
volume/brightness, and make or rename folders inside the student's own folder. It never runs
shell commands built from what a child said, and never deletes files.

On macOS/Linux a DevOS with the same methods is used, so the brain and guides can be tested.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000

# Commands that open each whitelisted app. Office apps open only if installed (App Paths).
LAUNCH = {
    "notepad": ["notepad.exe"],
    "paint": ["mspaint.exe"],
    "calculator": ["calc.exe"],
    "files": ["explorer.exe"],
    "browser": ["cmd", "/c", "start", "", "msedge"],
    "settings": "ms-settings:",
    "camera": "microsoft.windows.camera:",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
}
# How to recognise each app's window: process names and title words.
WINDOW_MATCH = {
    "notepad": (["notepad.exe"], ["notepad", "नोटपैड"]),
    "paint": (["mspaint.exe"], ["paint"]),
    "calculator": (["calculatorapp.exe", "calculator.exe"], ["calculator", "कैलकुलेटर"]),
    "files": (["explorer.exe"], []),
    "browser": (["msedge.exe", "chrome.exe", "firefox.exe"], ["edge", "chrome"]),
    "settings": (["systemsettings.exe"], ["settings", "सेटिंग"]),
    "camera": (["windowscamera.exe"], ["camera"]),
    "word": (["winword.exe"], ["word"]),
    "excel": (["excel.exe"], ["excel"]),
    "powerpoint": (["powerpnt.exe"], ["powerpoint"]),
}
START_PROCS = {"startmenuexperiencehost.exe", "searchhost.exe", "searchapp.exe", "shellexperiencehost.exe", "searchui.exe"}

VK = {"win": 0x5B, "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "enter": 0x0D, "tab": 0x09, "esc": 0x1B,
      "space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "f4": 0x73, "backspace": 0x08,
      "vol_mute": 0xAD, "vol_down": 0xAE, "vol_up": 0xAF}
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    VK[_c] = ord(_c.upper())


class DevOS:
    """Stand-in for development on a Mac: logs actions, opens a few apps, pretends the rest."""
    real = False

    def __init__(self, log=print):
        self.log = log
        self.calls: list[tuple] = []
        self._fg = {"hwnd": 1, "title": "Desktop", "process": "explorer.exe", "cls": "Progman"}

    def _rec(self, *a):
        self.calls.append(a)
        self.log(f"[devos] {a}")

    # actions
    def open_app(self, app):
        self._rec("open_app", app)
        return app in LAUNCH

    def open_folder(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)
        self._rec("open_folder", str(path))
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        return True

    def keys(self, *combo):
        self._rec("keys", *combo)

    def type_text(self, text):
        self._rec("type", text)

    def focus(self, hwnd):
        self._rec("focus", hwnd)

    def window_op(self, hwnd, op):
        self._rec("window", hwnd, op)
        return True

    def set_brightness(self, delta):
        self._rec("brightness", delta)
        return None

    # eyes
    def foreground(self):
        return dict(self._fg)

    def fullscreen_app(self) -> bool:
        """Is another app (a game, a video) filling the whole screen in front? Then Didi must not pop up."""
        return False

    def last_user_window(self):
        return dict(self._fg)

    def find_app_window(self, app):
        return None

    def window_state(self, hwnd):
        return "normal"

    def window_exists(self, hwnd):
        return False

    def window_rect(self, hwnd):
        return None

    def window_title(self, hwnd):
        return ""

    def anchor(self, name, hwnd=None):
        return None

    def clipboard_seq(self):
        return 0

    def clipboard_has_image(self):
        return False

    def battery(self):
        return None

    def installed(self, app):
        return app in LAUNCH

    def start_open(self):
        return False

    def screen_size(self):
        return (1366, 768)


class WinOS(DevOS):
    real = True

    def __init__(self, log=print):
        super().__init__(log)
        import ctypes
        from ctypes import wintypes

        self.ct, self.wt = ctypes, wintypes
        self.u32 = ctypes.windll.user32
        self.k32 = ctypes.windll.kernel32
        self.k32.OpenProcess.restype = wintypes.HANDLE
        self.u32.GetForegroundWindow.restype = wintypes.HWND
        self.u32.FindWindowW.restype = wintypes.HWND
        self.u32.FindWindowExW.restype = wintypes.HWND
        self.my_pid = os.getpid()
        self._last = None
        self._uia = None
        try:
            import uiautomation  # optional, finds Start/search buttons on Windows 10 and 11

            self._uia = uiautomation
        except Exception:  # noqa: BLE001
            pass
        # Remember the last window the student used (not Pragati's own), so "close this" means that window.
        threading.Thread(target=self._watch, daemon=True, name="fg-watch").start()

    # ------------------------------------------------------------ helpers
    def _title(self, hwnd):
        n = self.u32.GetWindowTextLengthW(hwnd)
        buf = self.ct.create_unicode_buffer(n + 1)
        self.u32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def _cls(self, hwnd):
        buf = self.ct.create_unicode_buffer(256)
        self.u32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def _pid(self, hwnd):
        pid = self.wt.DWORD()
        self.u32.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        return pid.value

    def _proc(self, pid):
        h = self.k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            size = self.wt.DWORD(520)
            buf = self.ct.create_unicode_buffer(520)
            if self.k32.QueryFullProcessImageNameW(h, 0, buf, self.ct.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            self.k32.CloseHandle(h)

    def _info(self, hwnd):
        if not hwnd:
            return {"hwnd": 0, "title": "", "process": "", "cls": ""}
        return {"hwnd": int(hwnd), "title": self._title(hwnd), "process": self._proc(self._pid(hwnd)), "cls": self._cls(hwnd)}

    def _watch(self):
        while True:
            try:
                h = self.u32.GetForegroundWindow()
                if h and self._pid(h) != self.my_pid:
                    self._last = int(h)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.4)

    def _top_windows(self):
        out = []
        proto = self.ct.WINFUNCTYPE(self.wt.BOOL, self.wt.HWND, self.wt.LPARAM)

        def cb(h, _):
            if self.u32.IsWindowVisible(h) and self.u32.GetWindowTextLengthW(h):
                out.append(h)
            return True

        self.u32.EnumWindows(proto(cb), 0)
        return out

    # ------------------------------------------------------------ actions
    def open_app(self, app):
        cmd = LAUNCH.get(app)
        if cmd is None or not self.installed(app):
            return False
        try:
            if isinstance(cmd, list):
                subprocess.Popen(cmd, creationflags=NO_WINDOW, close_fds=True)
            else:
                os.startfile(cmd)  # type: ignore[attr-defined]
            return True
        except OSError as e:
            self.log(f"open_app {app}: {e}")
            return False

    def open_folder(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)
        os.startfile(str(path))  # type: ignore[attr-defined]
        return True

    def keys(self, *combo):
        """Press keys together, e.g. keys('ctrl', 's'). Sent to whichever window has focus."""
        codes = [VK[k] for k in combo]
        for c in codes:
            self.u32.keybd_event(c, 0, 0, 0)
            time.sleep(0.02)
        for c in reversed(codes):
            self.u32.keybd_event(c, 0, 2, 0)  # KEYEVENTF_KEYUP
            time.sleep(0.02)

    def type_text(self, text):
        """Type any text, including Hindi, as real key presses (SendInput with KEYEVENTF_UNICODE)."""
        ct, wt = self.ct, self.wt

        class KI(ct.Structure):
            _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("extra", ct.c_size_t)]

        class MI(ct.Structure):
            _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ct.c_size_t)]

        class U(ct.Union):
            _fields_ = [("ki", KI), ("mi", MI)]

        class INPUT(ct.Structure):
            _fields_ = [("type", wt.DWORD), ("u", U)]

        for ch in text:
            code = ord(ch)
            if code > 0xFFFF:
                continue
            for flags in (0x0004, 0x0004 | 0x0002):  # UNICODE, then UNICODE|KEYUP
                inp = INPUT(type=1, u=U(ki=KI(wVk=0, wScan=code, dwFlags=flags, time=0, extra=0)))
                self.u32.SendInput(1, ct.byref(inp), ct.sizeof(INPUT))
            time.sleep(0.03)

    def focus(self, hwnd):
        if hwnd:
            if self.u32.IsIconic(hwnd):
                self.u32.ShowWindow(hwnd, 9)
            self.u32.SetForegroundWindow(hwnd)
            time.sleep(0.15)

    def window_op(self, hwnd, op):
        if not hwnd or self._pid(hwnd) == self.my_pid:
            return False
        if op == "close":
            self.u32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: the app still asks "save?"
        else:
            self.u32.ShowWindow(hwnd, {"minimize": 6, "maximize": 3, "restore": 9}[op])
        return True

    def set_brightness(self, delta):
        """Laptop screens only (WMI). Returns the new level, or None if not supported."""
        ps = ("$m=Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop;"
              f"$n=[Math]::Max(10,[Math]::Min(100,$m.CurrentBrightness+({int(delta)})));"
              "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods|"
              "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Brightness=[byte]$n;Timeout=0}|Out-Null;$n")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                 timeout=10, creationflags=NO_WINDOW)
            return int(out.stdout.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            return None

    # ------------------------------------------------------------ eyes
    def foreground(self):
        return self._info(self.u32.GetForegroundWindow())

    def fullscreen_app(self) -> bool:
        """Another app's window in front that covers its whole monitor (full-screen game or video).
        The desktop itself and our own windows do not count."""
        import ctypes
        from ctypes import wintypes

        try:
            # Check Windows user notification state (catches DirectX / exclusive fullscreen games cleanly).
            quns = wintypes.DWORD()
            if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(quns)) == 0:
                if quns.value in (2, 3, 4):  # QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE
                    h_fg = self.u32.GetForegroundWindow()
                    if not h_fg or self._pid(h_fg) != self.my_pid:
                        return True
            h = self.u32.GetForegroundWindow()
            if not h or self._pid(h) == self.my_pid or self._cls(h) in ("Progman", "WorkerW", "Shell_TrayWnd"):
                return False
            r = wintypes.RECT()
            if not self.u32.GetWindowRect(h, ctypes.byref(r)):
                return False

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                            ("dwFlags", wintypes.DWORD)]

            self.u32.MonitorFromWindow.restype = ctypes.c_void_p
            mon = ctypes.c_void_p(self.u32.MonitorFromWindow(h, 2))  # 2: the nearest monitor
            mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
            if not self.u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                return False
            m = mi.rcMonitor
            return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
        except Exception:  # noqa: BLE001
            return False

    def last_user_window(self):
        if self._last and self.u32.IsWindow(self._last):
            return self._info(self._last)
        return self.foreground()

    def find_app_window(self, app):
        procs, words = WINDOW_MATCH.get(app, ([], []))
        for h in self._top_windows():
            if self._pid(h) == self.my_pid:
                continue
            info = self._info(h)
            if app == "files" and info["cls"] != "CabinetWClass":
                continue
            if info["process"] in procs or any(w in info["title"].lower() for w in words):
                if info["cls"] in ("Progman", "WorkerW", "Shell_TrayWnd"):
                    continue
                return int(h)
        return None

    def window_exists(self, hwnd):
        return bool(hwnd and self.u32.IsWindow(hwnd) and self.u32.IsWindowVisible(hwnd))

    def window_state(self, hwnd):
        if not self.window_exists(hwnd):
            return "closed"
        if self.u32.IsIconic(hwnd):
            return "minimized"
        if self.u32.IsZoomed(hwnd):
            return "maximized"
        return "normal"

    def window_title(self, hwnd):
        return self._title(hwnd) if self.window_exists(hwnd) else ""

    def window_rect(self, hwnd):
        r = self.wt.RECT()
        if hwnd and self.u32.GetWindowRect(hwnd, self.ct.byref(r)):
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
        return None

    def screen_size(self):
        return (self.u32.GetSystemMetrics(0), self.u32.GetSystemMetrics(1))

    def start_open(self):
        fg = self.foreground()
        return fg["process"] in START_PROCS

    def clipboard_seq(self):
        return int(self.u32.GetClipboardSequenceNumber())

    def clipboard_has_image(self):
        return bool(self.u32.IsClipboardFormatAvailable(8) or self.u32.IsClipboardFormatAvailable(2))

    def battery(self):
        class SPS(self.ct.Structure):
            _fields_ = [("ac", self.ct.c_ubyte), ("flag", self.ct.c_ubyte), ("pct", self.ct.c_ubyte),
                        ("saver", self.ct.c_ubyte), ("life", self.wt.DWORD), ("full", self.wt.DWORD)]

        s = SPS()
        if not self.k32.GetSystemPowerStatus(self.ct.byref(s)) or s.flag == 128 or s.pct == 255:
            return None
        return {"percent": int(s.pct), "charging": s.ac == 1}

    def installed(self, app):
        exe = LAUNCH.get(app)
        if not isinstance(exe, str) or not exe.endswith(".exe"):
            return exe is not None
        import winreg

        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                winreg.CloseKey(winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"))
                return True
            except OSError:
                pass
        return False

    # ------------------------------------------------------------ where things are on screen
    def anchor(self, name, hwnd=None):
        """Screen rectangle (x, y, w, h) of a named thing, for the pointer. None if not found."""
        sw, sh = self.screen_size()
        tray = self.u32.FindWindowW("Shell_TrayWnd", None)
        tb = self.window_rect(tray) if tray else None
        if name == "screen":
            return (sw // 2 - 200, sh // 2 - 150, 400, 300)
        if name == "taskbar":
            return tb
        if name in ("start_button", "search_box"):
            r = self._uia_find(tray, name)
            if r:
                return r
            if name == "start_button" and tray:
                child = self.u32.FindWindowExW(tray, None, "Start", None)  # Windows 10
                if child:
                    return self.window_rect(child)
                if tb:  # Windows 11 fallback: centred icons, Start is the first one
                    return (tb[0] + tb[2] // 2 - 260, tb[1], 56, tb[3]) if self._centered_taskbar() else (tb[0], tb[1], 56, tb[3])
            return None
        if name == "tray":
            notify = self.u32.FindWindowExW(tray, None, "TrayNotifyWnd", None) if tray else None
            r = self.window_rect(notify) if notify else None
            return r or ((tb[0] + tb[2] - 260, tb[1], 250, tb[3]) if tb else None)
        if name == "recycle_bin":
            return self._uia_desktop_icon(["recycle", "रीसायकल"])
        target = hwnd or self.last_user_window()["hwnd"]
        r = self.window_rect(target)
        if not r:
            return None
        x, y, w, h = r
        if name == "window_center":
            return (x + w // 2 - 120, y + h // 2 - 80, 240, 160)
        if name == "window_title":
            return (x + 8, y, min(420, w - 160), 34)
        if name == "btn_close":
            return (x + w - 54, y, 50, 36)
        if name == "btn_maximize":
            return (x + w - 102, y, 48, 36)
        if name == "btn_minimize":
            return (x + w - 150, y, 48, 36)
        return None

    def _centered_taskbar(self):
        import winreg

        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced")
            v, _ = winreg.QueryValueEx(k, "TaskbarAl")
            return v != 0
        except OSError:
            return sys.getwindowsversion().build >= 22000  # Windows 11 default is centred

    def _uia_find(self, tray, name):
        if not self._uia or not tray:
            return None
        want = {"start_button": (["StartButton"], ["start", "प्रारंभ"]),
                "search_box": (["SearchButton", "SearchBoxButton", "SearchButtonWithCopilot"], ["search", "खोज"])}[name]
        try:
            root = self._uia.ControlFromHandle(tray)
            for c, _depth in self._uia.WalkControl(root, maxDepth=8):
                aid, nm = (c.AutomationId or ""), (c.Name or "").lower()
                if aid in want[0] or any(nm.startswith(w) for w in want[1]):
                    r = c.BoundingRectangle
                    if r.width() > 0:
                        return (r.left, r.top, r.width(), r.height())
        except Exception as e:  # noqa: BLE001
            self.log(f"uia {name}: {e}")
        return None

    def _uia_desktop_icon(self, words):
        if not self._uia:
            return None
        try:
            prog = self.u32.FindWindowW("Progman", None)
            view = self.u32.FindWindowExW(prog, None, "SHELLDLL_DefView", None)
            if not view:  # wallpaper slideshow moves the icons under a WorkerW window
                proto = self.ct.WINFUNCTYPE(self.wt.BOOL, self.wt.HWND, self.wt.LPARAM)
                found = []

                def cb(h, _):
                    v = self.u32.FindWindowExW(h, None, "SHELLDLL_DefView", None)
                    if v:
                        found.append(v)
                    return True

                self.u32.EnumWindows(proto(cb), 0)
                view = found[0] if found else None
            lst = self.u32.FindWindowExW(view, None, "SysListView32", None) if view else None
            if not lst:
                return None
            for c, _d in self._uia.WalkControl(self._uia.ControlFromHandle(lst), maxDepth=2):
                if any(w in (c.Name or "").lower() for w in words):
                    r = c.BoundingRectangle
                    return (r.left, r.top, r.width(), r.height())
        except Exception as e:  # noqa: BLE001
            self.log(f"uia desktop: {e}")
        return None


def make_os(log=print):
    return WinOS(log) if IS_WIN else DevOS(log)


# ---------------------------------------------------------------- global hotkey (Ctrl+Space by default)
MODS = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}


def start_hotkey(combo: str, callback, log=print) -> bool:
    """Calls callback() whenever the hotkey is pressed anywhere in Windows."""
    if not IS_WIN:
        return False
    parts = [p.strip().lower() for p in combo.split("+")]
    mods = 0x4000  # MOD_NOREPEAT
    for p in parts[:-1]:
        mods |= MODS.get(p, 0)
    key = VK.get(parts[-1])
    if key is None:
        return False

    def loop():
        import ctypes
        from ctypes import wintypes

        u32 = ctypes.windll.user32
        if not u32.RegisterHotKey(None, 1, mods, key):
            log(f"hotkey {combo} is taken by another app")
            return
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                try:
                    callback()
                except Exception as e:  # noqa: BLE001
                    log(f"hotkey callback: {e}")

    threading.Thread(target=loop, daemon=True, name="hotkey").start()
    return True


# ---------------------------------------------------------------- start with Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled: bool, exe_cmd: str) -> bool:
    """Start Pragati (as the desktop helper) when the student logs in. Current user only, no admin."""
    if not IS_WIN:
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, "PragyaAI", 0, winreg.REG_SZ, exe_cmd)
        else:
            try:
                winreg.DeleteValue(k, "PragyaAI")
            except OSError:
                pass
    return True


def autostart_enabled() -> bool:
    if not IS_WIN:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "PragyaAI")
            return True
    except OSError:
        return False


def round_window(window, collapsed_max: int = 150, radius: int = 16, log=print) -> bool:
    """Cut a pywebview window to its drawn shape on Windows: a circle while it is the small bubble, a
    rounded card when it is open. WebView2 cannot make a window see-through there, so without this the
    bubble sits on a dark square. Follows every size change. Sizes are CSS pixels (scaled by the DPI)."""
    if not IS_WIN:
        return False
    try:
        import ctypes

        form = window.native
        u32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
        last = {"shape": None}

        def apply(*_):
            try:
                if "Minimized" in str(getattr(form, "WindowState", "")):
                    return  # minimized to the taskbar: shaped again when it comes back (SizeChanged)
                hwnd = form.Handle.ToInt32()
                try:
                    scale = (u32.GetDpiForWindow(hwnd) or 96) / 96
                except Exception:  # noqa: BLE001  (older Windows 10)
                    scale = 1.0
                w, h = int(form.Width), int(form.Height)
                if w < 8 or h < 8:
                    return
                circle = w <= collapsed_max * scale and h <= collapsed_max * scale
                if circle:
                    rgn = gdi.CreateEllipticRgn(0, 0, w + 1, h + 1)
                else:
                    d = int(2 * radius * scale)
                    rgn = gdi.CreateRoundRectRgn(0, 0, w + 1, h + 1, d, d)
                if not u32.SetWindowRgn(hwnd, rgn, True):  # the window owns rgn once this succeeds
                    gdi.DeleteObject(rgn)
                    log(f"round_window: Windows refused the shape ({w}x{h})")
                    return
                shape = f"{'circle' if circle else 'card'} {w}x{h}"
                if shape != last["shape"]:  # once per change: pragya.log shows the bubble really is round
                    last["shape"] = shape
                    log(f"round_window: {shape} (scale {scale:g})")
            except Exception as e:  # noqa: BLE001
                log(f"round_window: {e}")

        form.SizeChanged += apply
        try:
            form.DpiChanged += apply  # moved to a screen with other scaling: the shape must follow
        except Exception:  # noqa: BLE001  (older .NET: SizeChanged still covers it)
            pass
        window._pragati_shape = apply  # reshape() runs it again on the window's own thread
        apply()
        return True
    except Exception as e:  # noqa: BLE001
        log(f"round_window: {e}")
        return False


def reshape(window, log=print) -> None:
    """Apply the window's shape again (after a resize from JS), on the window's own UI thread: Windows refuses
    window calls from other threads, which is how the bubble kept a dark square around it."""
    apply = getattr(window, "_pragati_shape", None)
    if not IS_WIN or apply is None:
        return
    try:
        from System import Action  # pythonnet, as used by pywebview on Windows

        form = window.native
        for delay in (0.0, 0.25, 0.7):  # WinForms finishes a resize a little later
            threading.Timer(delay, lambda: form.BeginInvoke(Action(apply))).start()
    except Exception as e:  # noqa: BLE001
        log(f"reshape: {e}")


def screen_area(log=print) -> tuple[int, int]:
    """Width and height of the main screen in the units pywebview's resize() and move() take (real pixels
    divided by the display scaling). webview.screens must not be used for this: after make_dpi_aware() it
    gives real pixels, pywebview multiplies them by the scaling again, and at 125% or 150% the window
    lands outside the screen."""
    if IS_WIN:
        import ctypes

        try:
            u32 = ctypes.windll.user32
            w, h = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
            dpi = 0
            try:  # the main screen's scaling now (it can change while Windows is running)
                x, y = ctypes.c_uint(), ctypes.c_uint()
                u32.MonitorFromWindow.restype = ctypes.c_void_p
                monitor = ctypes.c_void_p(u32.MonitorFromWindow(None, 1))  # 1: the main screen
                if ctypes.windll.shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(x), ctypes.byref(y)) == 0:
                    dpi = x.value
            except Exception:  # noqa: BLE001  (older Windows)
                pass
            scale = (dpi or u32.GetDpiForSystem() or 96) / 96
            if w > 0 and h > 0:
                return int(w / scale), int(h / scale)
        except Exception as e:  # noqa: BLE001
            log(f"screen_area: {e}")
    import webview

    scr = webview.screens[0]
    return scr.width, scr.height


def is_maximized(window) -> bool:
    """Is this pywebview window filling the screen now? (window.maximized is only how it was created.)"""
    try:
        return IS_WIN and str(window.native.WindowState) == "Maximized"
    except Exception:  # noqa: BLE001
        return False


def make_dpi_aware():
    """Real pixel coordinates, so the pointer lands exactly on the button on scaled screens."""
    if IS_WIN:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:  # noqa: BLE001
                pass
