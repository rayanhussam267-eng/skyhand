"""SkyHand desktop: a floating pointer with its words beside it, and a tray icon."""
from collections import deque
import base64, ctypes, io, json, os, queue, sys, threading, time
import tkinter as tk

import keyboard
import pystray
from PIL import ImageTk

import art
import chat
import live
import overlay
import theme

CFG = os.path.join(os.path.expanduser("~"), ".skyhand-desktop.json")
DEFAULTS = {"key": "", "name": "سكاي", "voice": "Sulafat", "wake": False, "memory": [],
            "headphones": False, "barge": True, "follow": False, "pos": None, "speed": "عادي",
            "theme": "أزرق", "font": "عادي", "pointer": "كريستالي", "pointer_color": "أزرق", "size": "وسط",
            "opacity": "واضح", "halo": True, "dialect": "شامي", "length": "حسب السؤال", "tone": "ودود",
            "mode": "تلقائي", "web": True, "winlang": "تلقائي", "round": 30, "chat": []}
FONTS = {"صغير": -1, "عادي": 0, "كبير": 2, "كبير جداً": 4}
BG, SOFT, INK, MUTED, ACCENT, LINE, ON_ACCENT = "#0A1022", "#17233F", "#F8FAFC", "#94A3B8", "#38BDF8", "#24355C", "#040711"
STARTUP = r"Software\Microsoft\Windows\CurrentVersion\Run"
FONT = "Segoe UI"


def rtl(text):
    """Tk lays text out left to right, which misplaces Arabic punctuation and English words."""
    return "\n".join("\u202b" + line + "\u202c" for line in text.split("\n"))


def load():
    try:
        with open(CFG, encoding="utf-8") as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(cfg):
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)


def recolor(name):
    """The windows take the chosen colour the next time they open."""
    global BG, SOFT, ACCENT, LINE
    BG, SOFT, ACCENT, LINE = (theme.hexa(theme.shift(c, name)) for c in
                              ((10, 16, 34), (23, 35, 63), (56, 189, 248), (36, 53, 92)))


def starts_with_windows(value=None):
    """Reads, or with True/False sets, whether the packaged app starts when you sign in."""
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, STARTUP, 0, winreg.KEY_ALL_ACCESS) as k:  # may not exist yet
        if value is True:
            winreg.SetValueEx(k, "SkyHand", 0, winreg.REG_SZ, f'"{sys.executable}"')
        elif value is False:
            try:
                winreg.DeleteValue(k, "SkyHand")
            except FileNotFoundError:
                pass
        try:
            return bool(winreg.QueryValueEx(k, "SkyHand"))
        except FileNotFoundError:
            return False


def button(parent, text, command, color=None, fg=INK):
    color = color or SOFT
    return tk.Button(parent, text=text, command=command, bg=color, fg=fg, activebackground=color,
                     activeforeground=fg, relief="flat", bd=0, font=(FONT, 11), padx=18, pady=7, cursor="hand2")


class App:
    def __init__(self, root, capturable=False):
        self.root, self.cfg, self.events = root, load(), queue.Queue()
        self.session = None
        self.settings_win = self.type_win = self.ask_win = self.log_win = None
        self.log, self.log_open = deque(maxlen=200), None     # [who, text]; log_open = who is still talking
        self.answer = None
        self.chat_win, self.chat_token, self.chat_busy, self.chat_live, self.chat_image = None, 0, False, "", None
        recolor(self.cfg["theme"])
        root.withdraw()
        try:
            root.iconbitmap(default=os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(__file__)), "icon.ico"))
        except tk.TclError:
            pass

        self.pointer = overlay.Overlay(self.events, self.cfg["pos"], self.cfg["follow"], capturable)
        self.pointer.speed = live.SPEEDS.get(self.cfg["speed"], live.SPEEDS["عادي"])[0]
        self.pointer.dress(self.cfg)
        self.pointer.start()
        self.pointer.ready.wait(10)
        if self.pointer.error or not self.pointer.hwnd:
            raise RuntimeError(f"ما قدرت أرسم المؤشر: {self.pointer.error}")

        post = lambda kind: lambda *_: self.events.put((kind, None))
        self.tray = pystray.Icon("SkyHand", art.app_icon(64), "SkyHand", pystray.Menu(
            pystray.MenuItem("إظهار / إخفاء المؤشر", post("show"), default=True),
            pystray.MenuItem("تشغيل", post("start")), pystray.MenuItem("إيقاف", post("stop")),
            pystray.MenuItem("اكتب أمر", post("type")), pystray.MenuItem("المحادثة", post("chat")),
            pystray.MenuItem("السجل", post("log")), pystray.MenuItem("الإعدادات", post("settings")), pystray.MenuItem("خروج", post("quit"))))
        self.tray.run_detached()
        for keys, kind in (("ctrl+alt+space", "mute"), ("ctrl+alt+x", "stop"), ("ctrl+alt+s", "show"),
                           ("ctrl+alt+t", "type"), ("ctrl+alt+c", "chat"), ("ctrl+alt+q", "quit"),
                           ("ctrl+space", "talk"), ("esc", "esc")):
            try:
                keyboard.add_hotkey(keys, post(kind))
            except (ValueError, OSError):
                pass
        root.after(30, self.tick)

    # ----- events -----
    def tick(self):
        while not self.events.empty():
            kind, v = self.events.get()
            if kind == "quit":
                return self.quit()
            try:
                self.handle(kind, v)
            except Exception as e:
                self.pointer.say("انتبه", str(e)[:160], 8)
        s = self.session
        if not s:
            self.pointer.state = "off"
        else:
            self.pointer.state = ("connecting" if not s.connected else "working" if s.working else
                                  "speaking" if s.speaking() else "muted" if s.muted else "listening")
        self.root.after(30, self.tick)

    def handle(self, kind, v):
        say, name = self.pointer.say, self.cfg["name"]
        if kind == "level":
            self.pointer.level = v
        elif kind == "heard":
            say("أنت", v)
            self.note("أنت", v, live_words=True)
        elif kind in ("said", "doing"):
            say(name, v)
            self.note(name if kind == "said" else "فعل", v, live_words=kind == "said")
        elif kind == "turn":
            self.log_open = None
        elif kind == "warn":
            say("انتبه", v, 6)
            self.note("انتبه", v)
        elif kind == "mark":
            self.pointer.mark(*v)
        elif kind == "log":
            self.show_log()
        elif kind == "talk":
            if not self.session:
                self.start()
            elif self.session.muted:
                self.mute()
            else:
                self.type_box()
        elif kind == "esc":
            s = self.session
            # ignore the Esc the assistant itself just pressed
            if s and s.busy() and time.monotonic() - s.acted_at > 0.6:
                s.abort_actions()
                self.pointer.marked = None
                say(name, "وقّفت اللي كنت أعمله", 3)
        elif kind == "status":
            say(name, v, 2.5)
        elif kind == "point":
            self.pointer.point(*v)
        elif kind == "remember":
            self.cfg["memory"] = (self.cfg["memory"] + [v])[-50:]
            save(self.cfg)
            say(name, "حفظت: " + v)
        elif kind == "ask":
            self.ask(*v)
        elif kind == "failed" and v[0] is self.session:
            self.session = None
            say("انتبه", v[1], 12)
            self.note("انتبه", v[1])
        elif kind == "stopped" and v is self.session:
            self.session = None
        elif kind == "click":
            self.stop() if self.session else self.start()
        elif kind == "mute":
            self.mute()
        elif kind == "start":
            self.start()
        elif kind == "stop":
            self.stop()
        elif kind == "show":
            self.pointer.visible = not self.pointer.visible
        elif kind == "type":
            self.type_box()
        elif kind == "settings":
            self.settings()
        elif kind == "chat":
            self.show_chat()
        elif kind == "chat_text" and v[0] == self.chat_token:
            self.chat_live = v[1]
            self.fill_chat()
        elif kind == "chat_done" and v[0] == self.chat_token:
            _, question, ok, answer = v
            self.chat_busy, self.chat_live = False, ""
            turns = [{"who": "me", "text": question}, {"who": "ai" if ok else "error", "text": answer}]
            self.cfg["chat"] = (self.cfg["chat"] + turns)[-40:]
            save(self.cfg)
            self.fill_chat()
        elif kind == "follow":
            self.cfg["follow"] = self.pointer.follow = not self.pointer.follow
            save(self.cfg)
        elif kind == "moved":
            self.cfg["pos"] = list(v)
            save(self.cfg)

    # ----- session -----
    def start(self, text=None):
        if self.session:
            return
        if not self.cfg["key"]:
            return self.settings()
        s = self.session = live.LiveSession(self.cfg, self.events, self.confirm, self.pointer.ghost)
        self.pointer.visible = True
        if text:
            s.send_text(text)

        def run():
            try:
                s.run_blocking()
            except Exception as e:
                self.events.put(("failed", (s, str(e)[:160])))
            self.events.put(("stopped", s))

        threading.Thread(target=run, daemon=True).start()
        self.pointer.say(self.cfg["name"], "عم بتصل...", 8)

    def stop(self):
        if self.answer:
            self.answer(False)
        if self.session:
            self.session.stop()
            self.session = None
        self.pointer.marked = None
        self.pointer.say(self.cfg["name"], "وقّفت. اكبس عليّ عشان أرجع", 3)

    def mute(self):
        if not self.session:
            return self.start()
        self.session.muted = not self.session.muted
        self.pointer.say(self.cfg["name"], "المايك مسكّر" if self.session.muted else "عم بسمعك", 2.5)

    def quit(self):
        self.stop()
        self.tray.stop()
        self.pointer.close()
        self.root.destroy()

    # ----- windows -----
    def note(self, who, text, live_words=False):
        """Keeps the history; speech that is still arriving replaces its own line."""
        if not text.strip():
            return
        if live_words and self.log_open == who and self.log:
            self.log[-1][1] = text
        else:
            self.log.append([who, text])
        self.log_open = who if live_words else None
        self.fill_log()

    def fill_log(self):
        if not (self.log_win and self.log_win.winfo_exists()):
            return
        box = self.log_win.box
        box.config(state="normal")
        box.delete("1.0", "end")
        for who, text in self.log or [["", "لسا ما في إشي. احكي معي أو اكتبلي."]]:
            if who:
                box.insert("end", rtl(who) + "\n", "who")
            box.insert("end", rtl(text) + "\n", "said")
        box.config(state="disabled")
        box.see("end")

    def show_log(self):
        if not (self.log_win and self.log_win.winfo_exists()):
            w = self.log_win = self.dialog("سجل SkyHand")
            w.box = tk.Text(w, width=46, height=18, bg=BG, fg=INK, relief="flat", wrap="word", font=(FONT, 11))
            w.box.pack(fill="both", expand=True)
            w.box.tag_config("who", foreground=MUTED, font=(FONT, 9, "bold"), justify="right", spacing1=10)
            w.box.tag_config("said", justify="right")
            self.place(w)
        self.log_win.lift()
        self.fill_log()

    def dialog(self, title, borderless=False):
        w = tk.Toplevel(self.root, bg=BG, padx=20, pady=16)
        w.title(title)
        try:          # dark title bar to match
            w.update_idletasks()
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(w.winfo_id()), 20,
                                                       ctypes.byref(dark), 4)
        except (AttributeError, OSError):
            pass
        if borderless:
            w.overrideredirect(True)
            w.config(highlightthickness=2, highlightbackground=ACCENT, highlightcolor=ACCENT)
        w.attributes("-topmost", True)
        return w

    def place(self, w, x=None, y=None):
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        width, height = w.winfo_reqwidth(), w.winfo_reqheight()
        x = (sw - width) // 2 if x is None else x
        y = (sh - height) // 2 if y is None else y
        w.geometry(f"+{int(min(max(x, 8), sw - width - 8))}+{int(min(max(y, 8), sh - height - 48))}")

    def type_box(self):
        if self.type_win:
            self.type_win.destroy()
        w = self.type_win = self.dialog("اكتب", borderless=True)
        entry = tk.Entry(w, width=38, bg=SOFT, fg=INK, insertbackground=INK, relief="flat",
                         justify="right", font=(FONT, 12))
        entry.pack(ipady=8)
        tk.Label(w, text=rtl("شو بدك أعمل؟   Enter للإرسال  •  Esc للإغلاق"), bg=BG, fg=MUTED, font=(FONT, 9)).pack(pady=(8, 0))

        def close(_=None):
            w.destroy()
            self.type_win = None

        def send(_=None):
            text = entry.get().strip()
            close()
            if text:
                self.pointer.say("أنت", text)
                self.note("أنت", text)
                self.session.send_text(text) if self.session else self.start(text)

        entry.bind("<Return>", send)
        entry.bind("<Escape>", close)
        self.pointer.words = None       # the bubble would sit on top of the box
        w.update_idletasks()
        self.place(w, self.pointer.pos[0] + self.pointer.size - w.winfo_reqwidth(),
                   self.pointer.pos[1] - w.winfo_reqheight() - 8)
        w.focus_force()
        entry.focus_set()

    def confirm(self, question):
        """Called from the assistant's thread; waits for your answer."""
        done, box = threading.Event(), []
        self.events.put(("ask", (question, done, box)))
        done.wait(90)
        if not done.is_set():
            box.append(False)
            self.events.put(("status", "ما وصلني جواب، فما عملتها"))
        return bool(box and box[0])

    def ask(self, question, done, box):
        if self.answer:
            self.answer(False)
        w = self.ask_win = self.dialog("SkyHand")
        tk.Label(w, text=rtl(question), bg=BG, fg=INK, font=(FONT, 13), wraplength=380, justify="right").pack(pady=(4, 16))
        row = tk.Frame(w, bg=BG)
        row.pack()

        def answer(yes):
            box.append(yes)
            done.set()
            self.answer = None
            w.destroy()

        self.answer = answer
        no = button(row, "لا", lambda: answer(False))
        no.pack(side="right", padx=6)
        button(row, "آه، اعملها", lambda: answer(True), ACCENT, ON_ACCENT).pack(side="right", padx=6)
        w.bind("<Escape>", lambda _: answer(False))
        w.protocol("WM_DELETE_WINDOW", lambda: answer(False))
        self.place(w)
        w.focus_force()
        no.focus_set()

    # ----- chat -----
    def chat_font(self, extra=0):
        return (FONT, 12 + FONTS.get(self.cfg["font"], 0) + extra)

    def show_chat(self):
        if self.chat_win and self.chat_win.winfo_exists():
            self.chat_win.lift()
            return self.chat_win.entry.focus_force()
        w = self.chat_win = self.dialog("محادثة SkyHand")
        top = tk.Frame(w, bg=BG)
        top.pack(fill="x")
        mode = tk.StringVar(value=self.cfg["mode"])

        def set_mode(*_):
            self.cfg["mode"] = mode.get()
            save(self.cfg)

        mode.trace_add("write", set_mode)
        self.menu(top, mode, theme.MODES).pack(side="right")

        def fresh():
            self.chat_token += 1
            self.chat_busy, self.chat_live, self.cfg["chat"] = False, "", []
            save(self.cfg)
            self.fill_chat()

        button(top, "محادثة جديدة", fresh).pack(side="left")
        button(top, "انسخ آخر رد", self.copy_answer).pack(side="left", padx=6)
        bottom = tk.Frame(w, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(10, 0))
        w.entry = tk.Entry(bottom, bg=SOFT, fg=INK, insertbackground=INK, relief="flat", justify="right",
                           font=self.chat_font())
        button(bottom, "إرسال", self.send_chat, ACCENT, ON_ACCENT).pack(side="left")
        w.shot = button(bottom, "📷 الشاشة", self.attach_screen)
        w.shot.pack(side="left", padx=6)
        w.entry.pack(side="right", fill="x", expand=True, ipady=8)
        w.entry.bind("<Return>", lambda _: self.send_chat())
        w.box = tk.Text(w, width=58, height=20, bg=BG, fg=INK, relief="flat", wrap="word", font=self.chat_font())
        w.box.pack(fill="both", expand=True, pady=(10, 0))
        w.box.tag_config("who", foreground=ACCENT, font=(FONT, 9, "bold"), justify="right", spacing1=12)
        w.box.tag_config("me", justify="right", background=SOFT)
        w.box.tag_config("ai", justify="right")
        w.box.tag_config("error", justify="right", foreground="#FB7185")
        self.chat_image = None
        self.fill_chat()
        self.place(w)
        w.entry.focus_force()

    def fill_chat(self):
        if not (self.chat_win and self.chat_win.winfo_exists()):
            return
        box = self.chat_win.box
        at_end = box.yview()[1] > 0.95
        turns = self.cfg["chat"] + ([{"who": "me", "text": self.chat_question},
                                     {"who": "ai", "text": self.chat_live or "…"}] if self.chat_busy else [])
        box.config(state="normal")
        box.delete("1.0", "end")
        hello = f"أهلين! أنا {self.cfg['name']}. اسألني أي إشي: سيارات، كمبيوترات، دراسة، أي شي."
        for turn in turns or [{"who": "ai", "text": hello}]:
            box.insert("end", rtl("أنت" if turn["who"] == "me" else self.cfg["name"]) + "\n", "who")
            box.insert("end", rtl(turn["text"].replace("**", "")) + "\n", turn["who"])
        box.config(state="disabled")
        if at_end:
            box.see("end")

    def copy_answer(self):
        answers = [t["text"] for t in self.cfg["chat"] if t["who"] == "ai"]
        if answers:
            self.root.clipboard_clear()
            self.root.clipboard_append(answers[-1])

    def attach_screen(self):
        """Adds a picture of the screen to the next message; the chat window hides while it is taken."""
        w = self.chat_win
        if self.chat_image:
            self.chat_image = None
            return w.shot.config(text="📷 الشاشة")
        w.withdraw()
        self.root.update()
        time.sleep(0.25)
        try:
            self.chat_image = live._shot()
            w.shot.config(text="✓ صورة مرفقة")
        finally:
            w.deiconify()

    def send_chat(self):
        w = self.chat_win
        text = w.entry.get().strip() or ("شو في بالصورة؟" if self.chat_image else "")
        if not text or self.chat_busy:
            return
        if not self.cfg["key"]:
            return self.settings()
        contents = [{"role": "user" if t["who"] == "me" else "model", "parts": [{"text": t["text"]}]}
                    for t in self.cfg["chat"] if t["who"] != "error"]
        parts = [{"text": text}]
        image, self.chat_image = self.chat_image, None
        if image:
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": image}})
        contents.append({"role": "user", "parts": parts})
        w.shot.config(text="📷 الشاشة")
        w.entry.delete(0, "end")
        self.chat_token += 1
        token, cfg = self.chat_token, dict(self.cfg)
        self.chat_busy, self.chat_question, self.chat_live = True, text, ""
        self.fill_chat()
        w.box.see("end")
        model = chat.pick_model(cfg["mode"], text, bool(image))

        def run():
            try:
                ok, answer = chat.ask(cfg, contents, model,
                                      lambda so_far: self.events.put(("chat_text", (token, so_far))), cfg["web"])
            except Exception as e:
                ok, answer = False, str(e)[:160]
            self.events.put(("chat_done", (token, text, ok, answer)))

        threading.Thread(target=run, daemon=True).start()

    # ----- settings -----
    def menu(self, parent, var, choices):
        m = tk.OptionMenu(parent, var, *choices)
        m.config(bg=SOFT, fg=INK, activebackground=LINE, activeforeground=INK, relief="flat", bd=0,
                 highlightthickness=0, font=(FONT, 11), cursor="hand2")
        m["menu"].config(bg=SOFT, fg=INK, activebackground=ACCENT, activeforeground=ON_ACCENT)
        return m

    def settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            return self.settings_win.lift()
        w = self.settings_win = self.dialog("إعدادات SkyHand")
        head = tk.Frame(w, bg=BG)
        head.pack(fill="x")
        w.logo = ImageTk.PhotoImage(art.app_icon(48))
        tk.Label(head, image=w.logo, bg=BG).pack(side="right")
        tk.Label(head, text="SkyHand", bg=BG, fg=INK, font=(FONT, 18, "bold")).pack(side="right", padx=10)
        w.preview = tk.Label(head, bg=BG)
        w.preview.pack(side="left")
        columns = tk.Frame(w, bg=BG)
        columns.pack(fill="both")
        right, left = (tk.Frame(columns, bg=BG) for _ in range(2))
        right.pack(side="right", anchor="n", padx=(16, 0))
        left.pack(side="right", anchor="n")
        fields, checks = {}, {}

        def title(col, text):
            tk.Label(col, text=text, bg=BG, fg=ACCENT, font=(FONT, 12, "bold")).pack(anchor="e", pady=(10, 2))

        def row(col, key, text, choices):
            line = tk.Frame(col, bg=BG)
            line.pack(fill="x", pady=1)
            tk.Label(line, text=text, bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="right")
            var = fields[key] = tk.StringVar(value=self.cfg[key])
            self.menu(line, var, choices).pack(side="left")

        def check(col, key, text, value=None):
            var = checks[key] = tk.BooleanVar(value=self.cfg[key] if value is None else value)
            tk.Checkbutton(col, text=text, variable=var, bg=BG, fg=INK, activebackground=BG, activeforeground=INK,
                           selectcolor=SOFT, font=(FONT, 10)).pack(anchor="e")

        def entry(col, key, text):
            tk.Label(col, text=text, bg=BG, fg=MUTED, font=(FONT, 10)).pack(anchor="e")
            var = fields[key] = tk.StringVar(value=self.cfg[key])
            tk.Entry(col, textvariable=var, width=34, show="•" if key == "key" else "", bg=SOFT, fg=INK,
                     insertbackground=INK, relief="flat", font=(FONT, 11)).pack(fill="x", ipady=5)

        title(right, "✦ المؤشر")
        row(right, "pointer", "الشكل", theme.POINTERS)
        row(right, "pointer_color", "اللون", theme.COLORS)
        row(right, "size", "الحجم", list(theme.SIZES))
        row(right, "opacity", "الشفافية", list(theme.OPACITY))
        row(right, "speed", "السرعة", list(live.SPEEDS))
        check(right, "halo", "هالة ودوائر حواليه")
        tk.Label(right, text=rtl("حدّة زوايا المؤشر (يمين = أنعم)"), bg=BG, fg=MUTED, font=(FONT, 10)).pack(anchor="e")
        fields["round"] = tk.IntVar(value=self.cfg["round"])
        tk.Scale(right, variable=fields["round"], from_=0, to=100, orient="horizontal", showvalue=False, bg=ACCENT,
                 troughcolor=SOFT, highlightthickness=0, bd=0, length=170).pack(anchor="e")
        check(right, "follow", "المؤشر يمشي مع الماوس")
        title(right, "🎨 الشكل")
        row(right, "theme", "لون التطبيق", theme.COLORS)
        row(right, "font", "خط المحادثة", list(FONTS))
        frozen = getattr(sys, "frozen", False)
        if frozen:
            check(right, "startup", "يشتغل مع تشغيل الويندوز", starts_with_windows())

        title(left, "🔑 الاتصال")
        entry(left, "key", "مفتاح Gemini")
        entry(left, "name", "اسم المساعد")
        title(left, "🔊 الصوت والمحادثة")
        row(left, "winlang", "لغة الويندوز", ["تلقائي", "عربي", "إنجليزي"])
        row(left, "voice", "الصوت", theme.VOICES)
        row(left, "dialect", "اللهجة", list(theme.DIALECTS))
        row(left, "length", "طول الرد", list(theme.LENGTHS))
        row(left, "tone", "الأسلوب", list(theme.TONES))
        check(left, "headphones", "لابس سماعات (أسرع بالمقاطعة)")
        check(left, "barge", "قاطعه وهو بيحكي")
        check(left, "wake", "لا ترد إلا لما أناديك باسمك (تجريبي)")
        check(left, "web", "المحادثة تبحث بجوجل")

        def preview(*_):
            size = theme.SIZES[fields["size"].get()]
            frame = art.cursor_frame(size, 0.4, "listening", 2, None, theme.POINTERS.index(fields["pointer"].get()),
                                     fields["pointer_color"].get(), checks["halo"].get(),
                                     fields["round"].get())
            w.preview_image = ImageTk.PhotoImage(frame)
            w.preview.config(image=w.preview_image)

        for var in (fields["pointer"], fields["pointer_color"], fields["size"], checks["halo"], fields["round"]):
            var.trace_add("write", preview)
        preview()

        def clear():
            self.cfg["memory"] = []
            save(self.cfg)
            self.pointer.say(self.cfg["name"], "مسحت الذاكرة", 2.5)

        def apply():
            before = [self.cfg[k] for k in ("key", "name", "voice", "dialect", "length", "tone", "wake", "winlang")]
            for k, var in fields.items():
                value = var.get()
                self.cfg[k] = value.strip() or self.cfg[k] if isinstance(value, str) else value
            for k, var in checks.items():
                if k == "startup":
                    starts_with_windows(var.get())
                else:
                    self.cfg[k] = var.get()
            self.pointer.follow = self.cfg["follow"]
            self.pointer.speed = live.SPEEDS[self.cfg["speed"]][0]
            self.pointer.dress(self.cfg)
            recolor(self.cfg["theme"])
            save(self.cfg)
            w.destroy()
            if self.chat_win and self.chat_win.winfo_exists():
                self.chat_win.destroy()
                self.show_chat()
            # a new look must not cut the call; a new voice or key has to
            changed = before != [self.cfg[k] for k in ("key", "name", "voice", "dialect", "length", "tone", "wake", "winlang")]
            if self.cfg["key"] and (changed or not self.session):
                self.stop()
                self.start()

        foot = tk.Frame(w, bg=BG)
        foot.pack(fill="x", pady=(14, 0))
        button(foot, "حفظ", apply, ACCENT, ON_ACCENT).pack(side="right")
        button(foot, "امسح الذاكرة", clear).pack(side="left")
        tk.Label(foot, text=rtl("المطوّر: ريان حسام  •  الإصدار 2.5"), bg=BG, fg=MUTED, font=(FONT, 9)).pack()
        self.place(w)
        w.focus_force()


def selftest(folder):
    """Run by the build on real Windows: draws everything, clicks it, takes pictures."""
    import mss, mss.tools, pyautogui, sounddevice, traceback
    global CFG
    os.makedirs(folder, exist_ok=True)
    CFG = os.path.join(folder, "config.json")
    report = []

    def check(name, ok):
        report.append(("ok   " if ok else "FAIL ") + name)

    try:
        root = tk.Tk()
        app = App(root, capturable=True)
        pointer = app.pointer

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                root.update()
                time.sleep(0.01)

        def shot(name):
            with mss.mss() as s:
                img = s.grab(s.monitors[1])
            mss.tools.to_png(img.rgb, img.size, output=os.path.join(folder, name + ".png"))

        def click_pointer():
            mid = pointer.size // 2
            pyautogui.click(int(pointer.pos[0]) + mid, int(pointer.pos[1]) + mid)
            pump(1.0)

        sounddevice.get_portaudio_version()
        check("audio library", True)
        lines = live.screen_elements()
        report.append("elements: " + " | ".join(lines[:12]))
        check("windows lists clickable elements with positions", len(lines) > 0)
        pump(1.0)
        click_pointer()
        check("click opens settings without a key", bool(app.settings_win and app.settings_win.winfo_exists()))
        shot("1-settings")
        if app.settings_win:
            app.settings_win.destroy()

        # fake session so the pointer keeps the state we want to photograph
        class Fake:
            connected, working, muted, talking = True, False, False, False
            def speaking(self): return self.talking
            def stop(self): pass
        fake = app.session = Fake()
        pointer.say("أنت", "افتح يوتيوب وشغّل أغنية لفيروز")
        pump(1.2)
        shot("2-listening")
        fake.working = True
        pointer.say("سكاي", "عم بفتح youtube.com وبدوّر على الأغنية، ثانية بس 👀")
        pointer.mark(200, 230, 260, 80)
        pointer.point(260, 260)
        pump(1.2)
        check("highlight frame is drawn", pointer.shown_mark is not None)
        shot("3-working")
        check("pointer flies to the click target",
              abs(pointer.pos[0] + art.TIP[0] * pointer.size / art.VIEW - 260) < 8)
        fake.working = False
        pump(2.0)
        pointer.ghost(True)
        click_pointer()
        check("click passes through while the assistant acts", app.session is fake)
        pointer.ghost(False)
        click_pointer()
        check("click stops the assistant", app.session is None)
        app.note("أنت", "افتح يوتيوب وشغّل أغنية لفيروز")
        app.note("فعل", "عم بفتح youtube.com")
        app.note("سكاي", "تمام، هي الأغنية شغّالة.")
        app.show_log()
        pump(1.0)
        check("history window opens", bool(app.log_win and app.log_win.winfo_exists()))
        shot("7-log")
        app.log_win.destroy()
        app.cfg.update(theme="بنفسجي", pointer="سهم أسود", pointer_color="بنفسجي", size="كبير", key="x")
        recolor(app.cfg["theme"])
        pointer.dress(app.cfg)
        app.cfg["chat"] = [{"who": "me", "text": "ليش السيارة بتسخن؟"},
                           {"who": "ai", "text": "أكثر إشي: نقص مي الرديتر، أو المروحة ما بتشتغل. افحص المي والسيارة باردة."}]
        app.show_chat()
        pump(1.0)
        check("chat window opens", bool(app.chat_win and app.chat_win.winfo_exists()))
        shot("8-chat")
        app.chat_win.destroy()
        app.settings()
        pump(1.0)
        shot("9-settings-purple")
        app.settings_win.destroy()
        check("new pointer look is applied", pointer.size == int(104 * pointer.scale) and pointer.style == 4)
        app.cfg.update(pointer="أسود بوجه", pointer_color="وردي", round=100)
        pointer.dress(app.cfg)
        pointer.point(200, 150)
        pump(0.25)
        check("the pointer leaves a trail while it moves", len(pointer.tail) > 1)
        shot("10-trail")
        pump(2.0)
        app.cfg["key"] = ""
        app.type_box()
        pump(1.0)
        shot("4-type")
        app.type_win.destroy()
        mid = pointer.size // 2
        pyautogui.rightClick(int(pointer.pos[0]) + mid, int(pointer.pos[1]) + mid)
        pump(1.0)
        check("right click opens the menu", pointer.in_menu)
        shot("6-menu")
        pyautogui.press("esc")
        pump(0.8)
        check("menu closes", not pointer.in_menu)
        done, box = threading.Event(), []
        app.ask("أبعت الرسالة لأحمد؟", done, box)
        pump(0.8)
        shot("5-confirm")
        app.answer(False)
        check("confirm answers no", box == [False])
        check("no drawing errors " + str(pointer.error or ""), pointer.error is None)
        app.quit()
    except Exception:
        report.append("FAIL " + traceback.format_exc())
    with open(os.path.join(folder, "result.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    os._exit(1 if any(r.startswith("FAIL") for r in report) else 0)


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass
    if "--selftest" in sys.argv:
        selftest(os.path.abspath(sys.argv[sys.argv.index("--selftest") + 1]))
    ctypes.windll.kernel32.CreateMutexW(None, False, "SkyHandComputer")
    if ctypes.windll.kernel32.GetLastError() == 183:          # already running
        ctypes.windll.user32.MessageBoxW(None, "SkyHand شغّال من قبل. دوّر على المؤشر العائم.", "SkyHand", 0x40)
        return
    root = tk.Tk()
    try:
        app = App(root)
    except RuntimeError as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), "SkyHand", 0x10)
        return
    root.after(300, app.start if app.cfg["key"] else app.settings)
    root.mainloop()


if __name__ == "__main__":
    main()
