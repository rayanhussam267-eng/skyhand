"""Colours, choices and reply style shared by the pointer, the windows and the chat (same as the phone app)."""
import math

COLORS = ["أزرق", "بنفسجي", "وردي", "أحمر", "ذهبي", "أخضر", "تركواز", "فضي"]
_HUES = [0, 60, 120, 155, 205, 300, 335, 0]
POINTERS = ["كريستالي", "ليزر دقيق", "جناح طيفي", "سهم أبيض", "سهم أسود", "سهم ملوّن", "مذنّب", "مثلث ناعم", "أسود بوجه", "أسود صغير", "ماسة", "مثلث حاد", "سهم حاد", "درع", "برق", "نجمة"]
SIZES = {"وسط": 82, "صغير": 62, "كبير": 104, "ضخم": 132}
OPACITY = {"واضح": 255, "شفاف شوي": 190, "شفاف": 130}
VOICES = ["Sulafat", "Kore", "Puck", "Charon", "Aoede", "Fenrir", "Leda", "Orus", "Zephyr"]
DIALECTS = {"شامي": "Levantine Arabic", "أردني": "Jordanian Arabic", "مصري": "Egyptian Arabic",
            "خليجي": "Gulf Arabic", "فصحى": "Modern Standard Arabic", "English": "English"}
LENGTHS = {"حسب السؤال": "Match the length to the question.", "قصير": "Keep answers very short.",
           "مفصّل": "Give detailed, thorough answers."}
TONES = {"ودود": "warm and friendly", "رسمي": "formal and professional", "مرح": "light and funny",
         "معلّم": "a patient teacher who explains step by step"}
MODES = ["تلقائي", "سريع", "ذكي"]
FAST, SMART = "gemini-3.5-flash-lite", "gemini-3.8-flash"


def matrix(color):
    """12 numbers for Pillow's RGB conversion: a hue turn that keeps white white and dark dark."""
    i = COLORS.index(color) if color in COLORS else 0
    if color == "فضي":
        k = 0.12
        r, g, b = .213 * (1 - k), .715 * (1 - k), .072 * (1 - k)
        return (r + k, g, b, 0, r, g + k, b, 0, r, g, b + k, 0)
    c, s = math.cos(math.radians(_HUES[i])), math.sin(math.radians(_HUES[i]))
    return (.213 + c * .787 - s * .213, .715 - c * .715 - s * .715, .072 - c * .072 + s * .928, 0,
            .213 - c * .213 + s * .143, .715 + c * .285 + s * .140, .072 - c * .072 - s * .283, 0,
            .213 - c * .213 - s * .787, .715 - c * .715 + s * .715, .072 + c * .928 + s * .072, 0)


def shift(rgb, color):
    m = matrix(color)
    return tuple(max(0, min(255, int(m[o] * rgb[0] + m[o + 1] * rgb[1] + m[o + 2] * rgb[2]))) for o in (0, 4, 8))


def hexa(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def reply_style(cfg):
    return (f" Reply in {DIALECTS.get(cfg.get('dialect'), DIALECTS['شامي'])}. "
            f"{LENGTHS.get(cfg.get('length'), LENGTHS['حسب السؤال'])} "
            f"Your tone is {TONES.get(cfg.get('tone'), TONES['ودود'])}. ")
