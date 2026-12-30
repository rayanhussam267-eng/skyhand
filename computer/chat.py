"""Text chat with Gemini: streams the answer as it is written."""
import json
import re
import time
import urllib.error
import urllib.request

import theme

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:streamGenerateContent?alt=sse"
HARD = re.compile("ليش|كيف|اشرح|احسب|كود|برمج|مشكلة|خربان|عطل|قارن|خطة|ترجم|why|how|code")


def pick_model(mode, text, has_image):
    smart = mode == "ذكي" or (mode != "سريع" and (has_image or len(text) > 60 or bool(HARD.search(text))))
    return theme.SMART if smart else theme.FAST


def persona(cfg):
    return (f"Your name is {cfg['name']}. The developer of this app is Rayan Hussam (ريان حسام): if asked who made you, say ريان حسام. "
            "You are a broad expert on everything in life: cars and mechanics, computers, phones and programming, "
            "science, health, cooking, money, law, history, sport, study and daily problems. Answer directly and "
            "practically. For car or device faults give the likely causes and what to check first. Say when you are "
            "not sure, and when something is dangerous or needs a professional. Lead with the answer, check "
            "calculations before giving them, use short lists for steps, no tables, no markdown headings."
            + theme.reply_style(cfg) + "Today: " + time.strftime("%Y-%m-%d") + ".")


def text_of(line):
    """The new text carried by one line of the server's stream."""
    if not line.startswith("data:"):
        return ""
    found = json.loads(line[5:]).get("candidates") or [{}]
    parts = (found[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def ask(cfg, contents, model, on_text, web=True, retried=False):
    """Returns (ok, answer). on_text gets the whole answer so far each time it grows."""
    body = {"contents": contents, "systemInstruction": {"parts": [{"text": persona(cfg)}]}}
    if web:
        body["tools"] = [{"google_search": {}}]
    request = urllib.request.Request(URL.format(model), json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "x-goog-api-key": cfg["key"]})
    answer = ""
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            for line in response:
                new = text_of(line.decode("utf-8").strip())
                if new:
                    answer += new
                    on_text(answer)
    except urllib.error.HTTPError as e:
        if web:          # search has its own quota and is not on every model
            return ask(cfg, contents, model, on_text, False, retried)
        if e.code in (429, 503):
            if not retried:
                time.sleep(0.8)
                return ask(cfg, contents, theme.FAST if model == theme.SMART else theme.SMART, on_text, False, True)
            return False, "وصلت الحد المجاني مؤقتاً، استنى شوي."
        return False, ("في مشكلة بمفتاح Gemini، افحصه من الإعدادات." if e.code in (400, 403)
                       else f"خطأ من السيرفر ({e.code})")
    except (OSError, ValueError):
        if not answer:
            return False, "ما قدرت أوصل للسيرفر، تأكد من الإنترنت."
        answer += "\n\n(انقطع الاتصال قبل ما يكمل الرد)"
    return (True, answer.strip()) if answer.strip() else (False, "ما وصل نص، جرب كمان مرة.")
