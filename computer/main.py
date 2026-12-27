"""SkyHand desktop: a home screen with a living orb, a mic button and a text box."""
import json, math, os, queue, sys, threading
import tkinter as tk
from tkinter import messagebox, simpledialog

import live

CFG = os.path.join(os.path.expanduser("~"), ".skyhand-desktop.json")
DEFAULTS = {"key": "", "name": "سكاي", "voice": "Sulafat"}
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
        self.root = root
        self.cfg = load()
        self.events = queue.Queue()
        self.session = None
        self.level = 0.0
        self.t = 0.0
        root.title(self.cfg["name"])
        root.configure(bg=BG)
        root.geometry("400x680")

        self.orb = tk.Canvas(root, width=400, height=260, bg=BG, highlightthickness=0)
        self.orb.pack()
        tk.Label(root, text=self.cfg["name"], fg="white", bg=BG, font=("Segoe UI", 30, "bold")).pack()
        self.status = tk.Label(root, text="اكبس وحكي", fg=ICE, bg=BG, font=("Segoe UI", 13))
        self.status.pack(pady=(0, 14))
        self.heard = tk.Label(root, text="", fg=DIM, bg=BG, wraplength=340, font=("Segoe UI", 12))
        self.heard.pack(pady=4)
        self.said = tk.Label(root, text="", fg="white", bg=BG, wraplength=340, font=("Segoe UI", 13))
        self.said.pack(pady=4)
        self.btn = tk.Button(root, text="🎙  اكبس وحكي", font=("Segoe UI", 15, "bold"), bg=ICE, fg="black",
                             relief="flat", padx=20, pady=12, command=self.toggle)
        self.btn.pack(pady=18)

        row = tk.Frame(root, bg=BG)
        row.pack(side="bottom", fill="x", padx=20, pady=16)
        tk.Button(row, text="⚙", command=self.settings, bg=PANEL, fg=ICE, relief="flat", width=3).pack(side="right", padx=(8, 0))
        self.entry = tk.Entry(row, font=("Segoe UI", 13), bg=PANEL, fg="white", insertbackground="white", relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.entry.bind("<Return>", self.send_typed)

        root.after(30, self.tick)

    def draw(self):
        self.orb.delete("all")
        cx, cy = 200, 130
        r = 66 + min(self.level, 10) * 4 + 5 * math.sin(self.t * 2)
        for extra, color in ((30, "#0B1A2B"), (14, "#10263D")):
            rr = r + extra + 5 * math.sin(self.t * 3 + extra)
            self.orb.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline="", fill=color)
        self.orb.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ICE, width=2)

    def tick(self):
        self.t += 0.03
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.status.config(text=value)
            elif kind == "heard":
                self.heard.config(text=value)
            elif kind == "said":
                self.said.config(text=value)
            elif kind == "level":
                self.level = value
            elif kind == "turn":
                self.heard.config(text="")
            elif kind == "ask":
                question, done, box = value
                box.append(messagebox.askyesno("SkyHand", question, parent=self.root))
                done.set()
            elif kind == "failed":
                session, why = value
                if session is self.session:
                    self.status.config(text="ما قدرت أتصل")
                    self.said.config(text=why)
                    self.end()
            elif kind == "stopped":
                if value is self.session:
                    self.end()
        self.draw()
        self.root.after(30, self.tick)

    # runs in a worker thread: asks on the UI thread and waits for the answer
    def confirm(self, question):
        done, box = threading.Event(), []
        self.events.put(("ask", (question, done, box)))
        done.wait(90)
        return bool(box and box[0])

    def toggle(self):
        if self.session:
            self.session.stop()
            return
        if not self.cfg["key"]:
            self.settings()
            return
        self.start()

    def start(self, text=None):
        s = live.LiveSession(self.cfg, self.events, self.confirm)
        self.session = s
        if text:
            s.send_text(text)

        def run():
            try:
                s.run_blocking()
            except Exception as e:
                self.events.put(("failed", (s, str(e)[:160])))
            self.events.put(("stopped", s))

        threading.Thread(target=run, daemon=True).start()
        self.btn.config(text="■  وقف")
        self.status.config(text="عم بتصل...")

    def end(self):
        self.session = None
        self.btn.config(text="🎙  اكبس وحكي")
        self.heard.config(text="")

    def send_typed(self, _=None):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        if self.session:
            self.session.send_text(text)
        elif self.cfg["key"]:
            self.start(text)
        else:
            self.settings()

    def settings(self):
        key = simpledialog.askstring("المفتاح", "مفتاح Gemini API:", initialvalue=self.cfg["key"], show="*", parent=self.root)
        if key is None:
            return
        name = simpledialog.askstring("الاسم", "اسم المساعد:", initialvalue=self.cfg["name"], parent=self.root)
        voice = simpledialog.askstring("الصوت", "واحد من: " + " / ".join(VOICES), initialvalue=self.cfg["voice"], parent=self.root)
        self.cfg["key"] = key.strip()
        self.cfg["name"] = (name or self.cfg["name"]).strip()
        if voice and voice.strip() in VOICES:
            self.cfg["voice"] = voice.strip()
        save(self.cfg)
        self.root.title(self.cfg["name"])
        self.status.config(text="انحفظ")


if __name__ == "__main__":
    root = tk.Tk()
    try:
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        root.iconbitmap(os.path.join(base, "icon.ico"))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
