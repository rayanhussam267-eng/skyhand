"""The floating pointer and its speech bubble: two per-pixel-transparent Windows windows
on their own thread. It only reports what the user did; the app decides what it means."""
import ctypes, math, re, threading, time
from ctypes import wintypes as W

from PIL import Image

import art
import theme

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                ("biClrImportant", W.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_byte)]


def _sig(dll, name, res, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = res, args


_P = ctypes.POINTER
_sig(user32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32, "RegisterClassW", W.ATOM, _P(WNDCLASS))
_sig(user32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
_sig(user32, "UpdateLayeredWindow", W.BOOL, W.HWND, W.HDC, _P(W.POINT), _P(W.SIZE), W.HDC, _P(W.POINT),
     W.COLORREF, _P(BLENDFUNCTION), W.DWORD)
_sig(user32, "ShowWindow", W.BOOL, W.HWND, ctypes.c_int)
_sig(user32, "GetMessageW", W.BOOL, _P(W.MSG), W.HWND, W.UINT, W.UINT)
_sig(user32, "TranslateMessage", W.BOOL, _P(W.MSG))
_sig(user32, "DispatchMessageW", LRESULT, _P(W.MSG))
_sig(user32, "SetTimer", ctypes.c_size_t, W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID)
_sig(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32, "PostQuitMessage", None, ctypes.c_int)
_sig(user32, "DestroyWindow", W.BOOL, W.HWND)
_sig(user32, "GetCursorPos", W.BOOL, _P(W.POINT))
_sig(user32, "SetCapture", W.HWND, W.HWND)
_sig(user32, "ReleaseCapture", W.BOOL)
_sig(user32, "LoadCursorW", W.HANDLE, W.HINSTANCE, W.LPVOID)
_sig(user32, "GetWindowLongW", W.LONG, W.HWND, ctypes.c_int)
_sig(user32, "SetWindowLongW", W.LONG, W.HWND, ctypes.c_int, W.LONG)
_sig(user32, "SetWindowPos", W.BOOL, W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT)
_sig(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
_sig(user32, "SystemParametersInfoW", W.BOOL, W.UINT, W.UINT, W.LPVOID, W.UINT)
_sig(user32, "GetDC", W.HDC, W.HWND)
_sig(user32, "ReleaseDC", ctypes.c_int, W.HWND, W.HDC)
_sig(user32, "CreatePopupMenu", W.HMENU)
_sig(user32, "AppendMenuW", W.BOOL, W.HMENU, W.UINT, ctypes.c_size_t, W.LPCWSTR)
_sig(user32, "TrackPopupMenu", W.BOOL, W.HMENU, W.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.LPVOID)
_sig(user32, "DestroyMenu", W.BOOL, W.HMENU)
_sig(user32, "SetForegroundWindow", W.BOOL, W.HWND)
_sig(user32, "DrawTextW", ctypes.c_int, W.HDC, W.LPCWSTR, ctypes.c_int, _P(W.RECT), W.UINT)
_sig(gdi32, "CreateCompatibleDC", W.HDC, W.HDC)
_sig(gdi32, "CreateDIBSection", W.HBITMAP, W.HDC, _P(BITMAPINFOHEADER), W.UINT, _P(ctypes.c_void_p), W.HANDLE, W.DWORD)
_sig(gdi32, "SelectObject", W.HGDIOBJ, W.HDC, W.HGDIOBJ)
_sig(gdi32, "DeleteObject", W.BOOL, W.HGDIOBJ)
_sig(gdi32, "DeleteDC", W.BOOL, W.HDC)
_sig(gdi32, "CreateFontW", W.HFONT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
     W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR)
_sig(gdi32, "SetTextColor", W.COLORREF, W.HDC, W.COLORREF)
_sig(gdi32, "SetBkMode", ctypes.c_int, W.HDC, ctypes.c_int)
_sig(gdi32, "GetDeviceCaps", ctypes.c_int, W.HDC, ctypes.c_int)
_sig(kernel32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)

GWL_EXSTYLE, WS_EX_TRANSPARENT = -20, 0x20
EX_STYLE = 0x80000 | 0x8 | 0x80 | 0x08000000   # layered, topmost, tool window, no activate
ARABIC = re.compile("[\u0590-\u08ff\ufb50-\ufefc]")


def _dib(dc, w, h):
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0)
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
    if not bitmap:
        raise ctypes.WinError(ctypes.get_last_error())
    return bitmap, bits


def text_mask(text, px, width, bold=False):
    """Text rendered by Windows itself (so Arabic joins correctly), as an 'L' image."""
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    user32.ReleaseDC(None, screen)
    font = gdi32.CreateFontW(-px, 0, 0, 0, 700 if bold else 400, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")
    old_font = gdi32.SelectObject(dc, font)
    flags = 0x10 | 0x800 | (0x20000 | 0x2 if ARABIC.search(text) else 0)
    rect = W.RECT(0, 0, width, 0)
    user32.DrawTextW(dc, text, -1, ctypes.byref(rect), flags | 0x400)
    w, h = max(1, min(rect.right, width)), max(1, rect.bottom)
    bitmap, bits = _dib(dc, w, h)
    old_bitmap = gdi32.SelectObject(dc, bitmap)
    gdi32.SetTextColor(dc, 0xFFFFFF)
    gdi32.SetBkMode(dc, 1)
    user32.DrawTextW(dc, text, -1, ctypes.byref(W.RECT(0, 0, w, h)), flags)
    gdi32.GdiFlush()
    mask = Image.frombuffer("RGBA", (w, h), ctypes.string_at(bits, w * h * 4), "raw", "BGRA", 0, 1).getchannel("G")
    gdi32.SelectObject(dc, old_bitmap)
    gdi32.SelectObject(dc, old_font)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteObject(font)
    gdi32.DeleteDC(dc)
    return mask


def _paint(hwnd, image, x, y, alpha=255):
    w, h = image.size
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bitmap, bits = _dib(dc, w, h)
    ctypes.memmove(bits, image.convert("RGBa").tobytes("raw", "BGRa"), w * h * 4)
    old = gdi32.SelectObject(dc, bitmap)
    user32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(W.POINT(x, y)), ctypes.byref(W.SIZE(w, h)), dc,
                               ctypes.byref(W.POINT(0, 0)), 0, ctypes.byref(BLENDFUNCTION(0, 0, alpha, 1)), 2)
    gdi32.SelectObject(dc, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)


def work_area():
    r = W.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
    return r.left, r.top, r.right, r.bottom


class Overlay(threading.Thread):
    def __init__(self, events, pos=None, follow=False, capturable=False):
        super().__init__(daemon=True)
        self.events, self.follow, self.capturable = events, follow, capturable
        self.state, self.level, self.visible = "off", 0.0, True
        self.words = None              # (who, text, hold seconds, time set)
        self.target = None             # (x, y, time) of a click the assistant is making
        self.marked = None             # (x, y, w, h, until) to frame something on screen
        self.speed = 0.45              # how fast the pointer flies to a target
        self.saved = pos
        self.style, self.color, self.halo, self.base, self.alpha = 0, "أزرق", True, 82, 255
        self.roundness, self.tail = 30, []
        self.ready = threading.Event()
        self.error = None
        self.hwnd = self.bubble_hwnd = None

    # ----- called from other threads -----
    def say(self, who, text, hold=4.0):
        self.words = (who, " ".join(text.split()), hold, time.monotonic()) if text.strip() else None

    def dress(self, cfg):
        """Takes the look chosen in the settings; safe to call from the app's thread."""
        self.style = theme.POINTERS.index(cfg["pointer"]) if cfg["pointer"] in theme.POINTERS else 0
        self.color, self.halo = cfg["pointer_color"], cfg["halo"]
        self.base = theme.SIZES.get(cfg["size"], 82)
        self.alpha = theme.OPACITY.get(cfg["opacity"], 255)
        self.roundness = int(cfg.get("round", 30))
        self.bubble_key = None

    def point(self, x, y):
        self.target = (x, y, time.monotonic())

    def mark(self, x, y, w, h, seconds=5.0):
        self.marked = (x, y, w, h, time.monotonic() + seconds)
        self.point(x + w // 2, y + h // 2)

    def ghost(self, on):
        """Let clicks pass through while the assistant is using the mouse."""
        for h in (self.hwnd, self.bubble_hwnd):
            if h:
                style = user32.GetWindowLongW(h, GWL_EXSTYLE)
                style = style | WS_EX_TRANSPARENT if on else style & ~WS_EX_TRANSPARENT
                user32.SetWindowLongW(h, GWL_EXSTYLE, style)

    def close(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, 0x10, 0, 0)

    # ----- window thread -----
    def run(self):
        try:
            self._create()
        except Exception as e:
            self.error = e
            self.ready.set()
            return
        self.ready.set()
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _create(self):
        screen = user32.GetDC(None)
        self.scale = max(1.0, gdi32.GetDeviceCaps(screen, 88) / 96)
        user32.ReleaseDC(None, screen)
        self.size = int(self.base * self.scale)
        left, top, right, bottom = work_area()
        x, y = self.saved or (right - self.size - int(16 * self.scale), bottom - self.size - int(40 * self.scale))
        self.home = [min(max(x, left), right - self.size), min(max(y, top), bottom - self.size)]
        self.pos = [float(self.home[0]), float(self.home[1])]
        self.press = None
        self.in_menu, self.ticks = False, 0
        self.bubble_key, self.bubble_img, self.bubble_side, self.fade = None, None, "right", 0.0
        self.ripple_at = None
        self.started = time.monotonic()

        self.proc = WNDPROC(self._proc)          # must stay referenced
        instance = kernel32.GetModuleHandleW(None)
        cls = WNDCLASS(0, self.proc, 0, 0, instance, None, user32.LoadCursorW(None, 32649), None, None,
                       "SkyHandPointer")
        user32.RegisterClassW(ctypes.byref(cls))
        make = lambda title: user32.CreateWindowExW(EX_STYLE, "SkyHandPointer", title, 0x80000000, 0, 0, 1, 1,
                                                    None, None, instance, None)
        self.mark_hwnd = make("SkyHand mark")
        self.shown_mark = None
        style = user32.GetWindowLongW(self.mark_hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.mark_hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT)   # never takes clicks
        self.tail_hwnd = make("SkyHand trail")          # made before the pointer, so it sits below it
        style = user32.GetWindowLongW(self.tail_hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(self.tail_hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT)
        self.bubble_hwnd = make("SkyHand words")
        self.hwnd = make("SkyHand")
        if not self.hwnd or not self.bubble_hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        if not self.capturable:                  # keep ourselves out of the assistant's screenshots
            try:
                for h in (self.hwnd, self.bubble_hwnd, self.mark_hwnd, self.tail_hwnd):
                    user32.SetWindowDisplayAffinity(W.HWND(h), 0x11)
            except (AttributeError, OSError):
                pass
        self._tick()
        user32.ShowWindow(self.hwnd, 4)
        user32.SetTimer(self.hwnd, 1, 33, None)

    def _proc(self, hwnd, msg, wp, lp):
        try:
            if msg == 0x113:                                 # timer
                self._tick()
                return 0
            if msg == 0x21:                                  # never take the keyboard focus
                return 3
            if msg == 0x201:                                 # left button down
                p = self._cursor()
                self.press = (p.x, p.y, self.pos[0], self.pos[1], False, hwnd)
                user32.SetCapture(hwnd)
                return 0
            if msg == 0x200 and self.press:                  # drag
                p = self._cursor()
                sx, sy, ox, oy, moved, h = self.press
                if moved or math.hypot(p.x - sx, p.y - sy) > 6 * self.scale:
                    self.press = (sx, sy, ox, oy, True, h)
                    self.home = [int(ox + p.x - sx), int(oy + p.y - sy)]
                    self.pos = [float(self.home[0]), float(self.home[1])]
                return 0
            if msg == 0x202 and self.press:                  # left button up
                moved, h = self.press[4], self.press[5]
                self.press = None
                user32.ReleaseCapture()
                if moved:
                    self.events.put(("moved", tuple(self.home)))
                else:
                    self.events.put(("type" if h == self.bubble_hwnd else "click", None))
                return 0
            if msg == 0x205:                                 # right button up
                self._menu()
                return 0
            if msg == 0x10:
                user32.DestroyWindow(self.mark_hwnd)
                user32.DestroyWindow(self.tail_hwnd)
                user32.DestroyWindow(self.bubble_hwnd)
                user32.DestroyWindow(self.hwnd)
                self.hwnd = self.bubble_hwnd = None
                user32.PostQuitMessage(0)
                return 0
        except Exception as e:                               # a drawing bug must not kill the app
            self.error = e
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _cursor(self):
        p = W.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p

    def _menu(self):
        menu = user32.CreatePopupMenu()
        items = [("click", "تشغيل" if self.state == "off" else "إيقاف"), ("mute", "كتم / فتح المايك"),
                 ("type", "اكتب أمر..."), ("chat", "💬 المحادثة"), ("follow", "يمشي مع الماوس"), (None, None),
                 ("log", "السجل"), ("settings", "الإعدادات"), ("show", "إخفاء المؤشر"), ("quit", "خروج")]
        for i, (cmd, label) in enumerate(items, 1):
            if cmd is None:
                user32.AppendMenuW(menu, 0x800, 0, None)
            else:
                user32.AppendMenuW(menu, 0x8 if cmd == "follow" and self.follow else 0, i, label)
        p = self._cursor()
        user32.SetForegroundWindow(self.hwnd)
        self.in_menu = True
        chosen = user32.TrackPopupMenu(menu, 0x100 | 0x2 | 0x8000 | 0x20, p.x, p.y, 0, self.hwnd, None)
        self.in_menu = False
        user32.DestroyMenu(menu)
        if chosen:
            self.events.put((items[chosen - 1][0], None))

    def _tick(self):
        now = time.monotonic()
        t = now - self.started
        self.size = size = int(self.base * self.scale)
        left, top, right, bottom = work_area()
        tipx, tipy = art.TIP[0] * size / art.VIEW, art.TIP[1] * size / art.VIEW
        goal, speed = self.home, 0.35
        if self.target and now - self.target[2] < 1.8:
            goal = (self.target[0] - tipx, self.target[1] - tipy)
            speed = self.speed
            if self.ripple_at != self.target[2] and math.dist(goal, self.pos) < 6:
                self.ripple_at, self.ripple_start = self.target[2], now
        elif self.follow and not self.press:
            p = self._cursor()
            goal, speed = (p.x + 18 * self.scale, p.y + 14 * self.scale), 0.25
        if not self.press:
            self.pos = [self.pos[i] + (goal[i] - self.pos[i]) * speed for i in (0, 1)]
        x, y = int(round(self.pos[0])), int(round(self.pos[1]))

        ripple = None
        if self.ripple_at is not None and now - self.ripple_start < 0.7:
            ripple = (now - self.ripple_start) / 0.7
        frame = art.cursor_frame(size, t, self.state, self.level, ripple, self.style, self.color, self.halo, self.roundness)
        x = min(x, right - size) if not self.target else x
        _paint(self.hwnd, frame, x, y, self.alpha if self.visible else 0)
        self._trail(now, x + tipx, y + tipy)
        self._bubble(now, x, y, left, top, right, bottom)
        self._mark(now)
        # stay above other always-on-top windows such as the taskbar
        self.ticks += 1
        for h in (self.bubble_hwnd, self.hwnd) if self.ticks % 30 == 1 and not self.in_menu else ():
            user32.SetWindowPos(h, W.HWND(-1), 0, 0, 0, 0, 0x13)

    def _trail(self, now, x, y):
        """A light that follows the tip while the assistant (not the user) moves the pointer."""
        moving = bool(self.target and now - self.target[2] < 1.8) and self.visible
        if moving and (not self.tail or math.dist((x, y), self.tail[-1][:2]) > 2):
            self.tail.append((x, y, now))
        self.tail = [p for p in self.tail if now - p[2] < 0.8]
        if len(self.tail) < 2 or not self.visible:
            user32.ShowWindow(self.tail_hwnd, 0)
            return
        image, left, top = art.trail([(px, py, 1 - (now - at) / 0.8) for px, py, at in self.tail],
                                     self.scale, self.color)
        _paint(self.tail_hwnd, image, left, top)
        user32.ShowWindow(self.tail_hwnd, 4)

    def _bubble(self, now, x, y, left, top, right, bottom):
        words = self.words
        alive = bool(words and self.visible and (now - words[3] < words[2] or self.state in ("working", "speaking")))
        self.fade = min(1.0, self.fade + 0.2) if alive else max(0.0, self.fade - 0.12)
        if self.fade <= 0:
            user32.ShowWindow(self.bubble_hwnd, 0)
            return
        side = self.bubble_side
        if words:
            width = self.bubble_img.width if self.bubble_img else int(400 * self.scale)
            side = "right" if x - width >= left else "left"     # tail side; "right" = bubble on the left
            key = (words[0], words[1], side)
            if key != self.bubble_key:
                self.bubble_key, self.bubble_side = key, side
                self.bubble_img = self._render(words[0], words[1], side)
                user32.ShowWindow(self.bubble_hwnd, 4)
        if not self.bubble_img:
            return
        user32.ShowWindow(self.bubble_hwnd, 4)
        img = self.bubble_img
        u = self.size / art.VIEW
        bx = x + int(10 * u) - img.width if self.bubble_side == "right" else x + self.size - int(10 * u)
        by = y + int(34 * u) - int(44 * self.scale)
        by = min(max(by, top), bottom - img.height)
        _paint(self.bubble_hwnd, img, bx, by, int(255 * self.fade))

    def _mark(self, now):
        m = self.marked
        if m and now < m[4] and self.visible:
            if m != self.shown_mark:
                image = art.highlight(m[2], m[3], self.scale)
                pad = (image.width - m[2]) // 2
                _paint(self.mark_hwnd, image, m[0] - pad, m[1] - pad)
                user32.ShowWindow(self.mark_hwnd, 4)
                self.shown_mark = m
        elif self.shown_mark:
            user32.ShowWindow(self.mark_hwnd, 0)
            self.shown_mark = self.marked = None

    def _render(self, who, text, side):
        s = self.scale
        width, limit = int(330 * s), int(120 * s)
        body = text_mask(text, int(16 * s), width)
        parts = text.split(" ")
        while body.height > limit and len(parts) > 4:     # keep the newest words
            parts = parts[max(1, len(parts) // 8):]
            body = text_mask("… " + " ".join(parts), int(16 * s), width)
        label = text_mask(who, int(13 * s), width, bold=True)
        accent = {"أنت": (251, 191, 36), "انتبه": (251, 113, 133)}.get(who, theme.shift((125, 211, 252), self.color))
        return art.bubble(body, label, s, side, accent)
