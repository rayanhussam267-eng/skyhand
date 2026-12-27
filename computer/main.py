"""SkyHand desktop: a floating bar, a pointer ring and a tray icon."""
import ctypes, json, math, os, queue, sys, threading
import tkinter as tk
from tkinter import messagebox, simpledialog

import keyboard
import pystray
from PIL import Image, ImageDraw

import live

CFG = os.path.join(os.path.expanduser("~"), ".skyhand-desktop.json")
DEFAULTS = {"key": "", "name": "سكاي", "voice": "Sulafat", "wake": False, "memory": []}
VOICES = ["Sulafat", "Kore", "Puck", "Charon"]
BG, ICE, DIM, PANEL = "#000000", "#BFE3FF", "#7F93A6", "#0A121B"


def load():
    try:
        with open(CFG, encoding="utf-8") as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(cfg):
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)


class App:
    def __init__(self, root):
        self.root, self.cfg, self.events = root, load(), queue.Queue()
        self.session, self.level, self.t, self.muted, self.hide_job = None, 0.0, 0.0, False, None
        root.withdraw()

        self.bar = bar = self.window(0.94)
        bar.geometry(f"460x52+{(root.winfo_screenwidth() - 460) // 2}+10")
        self.orb = tk.Canvas(bar, width=52, height=52, bg=BG, highlightthickness=0)
        self.orb.pack(side="left")
        self.status = tk.Label(bar, text="جاهز", fg=ICE, bg=BG, width=24, font=("Segoe UI", 10))
        self.status.pack(side="left")
        tk.Button(bar, text="■", command=self.stop, bg=PANEL, fg="#FF6B6B", relief="flat").pack(side="right", padx=6)
        self.entry = tk.Entry(bar, bg=PANEL, fg="white", insertbackground="white", relief="flat", justify="right")
        self.entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.entry.bind("<Return>", self.send_typed)
        self.orb.bind("<Button-1>", lambda e: self.mute())
        self.status.bind("<B1-Motion>", lambda e: bar.geometry(f"+{e.x_root - 150}+{e.y_root - 26}"))

        self.ring = self.window(1.0)
        self.ring.attributes("-transparentcolor", "black")
        c = tk.Canvas(self.ring, width=60, height=60, bg="black", highlightthickness=0)
        c.pack()
        c.create_oval(6, 6, 54, 54, outline=ICE, width=4)
        self.ring.withdraw()

        post = lambda kind: lambda *_: self.events.put((kind, None))
        img = Image.new("RGBA", (64, 64))
        ImageDraw.Draw(img).ellipse((6, 6, 58, 58), fill=ICE)
        self.tray = pystray.Icon("SkyHand", img, "SkyHand", pystray.Menu(
            pystray.MenuItem("إظهار / إخفاء البار", post("show"), default=True),
            pystray.MenuItem("تشغيل", post("start")), pystray.MenuItem("إيقاف", post("stop")),
            pystray.MenuItem("الإعدادات", post("settings")), pystray.MenuItem("خروج", post("quit"))))
        self.tray.run_detached()
        keyboard.add_hotkey("ctrl+alt+space", post("mute"))
        keyboard.add_hotkey("ctrl+alt+x", post("stop"))
        keyboard.add_hotkey("ctrl+alt+s", post("show"))
        root.after(30, self.tick)
        root.after(300, self.start if self.cfg["key"] else self.settings)

    def window(self, alpha):
        w = tk.Toplevel(self.root, bg=BG)
        w.overrideredirect(True)
        w.attributes("-topmost", True, "-alpha", alpha)
        return w

    def draw(self):
        self.orb.delete("all")
        r = 11 + min(self.level, 10) + 2 * math.sin(self.t * 3)
        color = "#555555" if self.muted or not self.session else ICE
        self.orb.create_oval(26 - r, 26 - r, 26 + r, 26 + r, fill=color, outline="")

    def say(self, text):
        self.status.config(text=text[-38:])

    def tick(self):
        self.t += 0.03
        while not self.events.empty():
            kind, v = self.events.get()
            if kind in ("status", "heard", "said"):
                self.say(v)
            elif kind == "level":
                self.level = v
            elif kind == "point":
                self.ring.geometry(f"60x60+{v[0] - 30}+{v[1] - 30}")
                self.ring.deiconify()
                if self.hide_job:
                    self.root.after_cancel(self.hide_job)
                self.hide_job = self.root.after(900, self.ring.withdraw)
            elif kind == "remember":
                self.cfg["memory"] = (self.cfg["memory"] + [v])[-50:]
                save(self.cfg)
                self.say("حفظت: " + v)
            elif kind == "ask":
                question, done, box = v
                box.append(messagebox.askyesno("SkyHand", question, default="no", parent=self.bar))
                done.set()
            elif kind == "failed" and v[0] is self.session:
                self.say("ما اتصل: " + v[1])
                self.session = None
            elif kind == "stopped" and v is self.session:
                self.session = None
            elif kind == "show":
                self.bar.deiconify() if self.bar.state() == "withdrawn" else self.bar.withdraw()
            elif kind == "mute":
                self.mute()
            elif kind == "start":
                self.start()
            elif kind == "stop":
                self.stop()
            elif kind == "settings":
                self.settings()
            elif kind == "quit":
                self.stop()
                self.tray.stop()
                self.root.destroy()
                return
        self.draw()
        self.root.after(30, self.tick)

    def confirm(self, question):
        done, box = threading.Event(), []
        self.events.put(("ask", (question, done, box)))
        done.wait(90)
        return bool(box and box[0])

    def mute(self):
        if not self.session:
            return self.start()
        self.muted = self.session.muted = not self.muted
        self.say("الميكروفون مسكّر" if self.muted else "عم بسمعك")

    def stop(self):
        if self.session:
            self.session.stop()
            self.session = None
        self.say("موقّف. اكبس الدائرة")

    def start(self, text=None):
        if self.session:
            return
        if not self.cfg["key"]:
            return self.settings()
        s = self.session = live.LiveSession(self.cfg, self.events, self.confirm)
        self.muted = False
        if text:
            s.send_text(text)

        def run():
            try:
                s.run_blocking()
            except Exception as e:
                self.events.put(("failed", (s, str(e)[:160])))
            self.events.put(("stopped", s))

        threading.Thread(target=run, daemon=True).start()
        self.say("عم بتصل...")

    def send_typed(self, _=None):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        if self.session:
            self.session.send_text(text)
        else:
            self.start(text)

    def settings(self):
        w = tk.Toplevel(self.root, padx=16, pady=12)
        w.title("إعدادات SkyHand")
        w.attributes("-topmost", True)
        fields = {}
        for key, label in (("key", "مفتاح Gemini"), ("name", "اسم المساعد"), ("voice", "الصوت")):
            tk.Label(w, text=label).pack()
            var = fields[key] = tk.StringVar(value=self.cfg[key])
            if key == "voice":
                tk.OptionMenu(w, var, *VOICES).pack(fill="x")
            else:
                tk.Entry(w, textvariable=var, width=40, show="*" if key == "key" else "").pack()
        wake = tk.BooleanVar(value=self.cfg["wake"])
        tk.Checkbutton(w, text="لا ترد إلا لما أناديك باسمك (تجريبي)", variable=wake).pack()

        def clear():
            self.cfg["memory"] = []
            save(self.cfg)

        def apply():
            for k, var in fields.items():
                self.cfg[k] = var.get().strip() or self.cfg[k]
            self.cfg["wake"] = wake.get()
            save(self.cfg)
            w.destroy()
            self.stop()
            self.start()

        tk.Button(w, text="امسح الذاكرة", command=clear).pack(pady=4)
        tk.Button(w, text="حفظ", command=apply).pack(fill="x")


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()
