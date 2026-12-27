"""Draws SkyHand's pointer, speech bubble and app icon with Pillow (same character as the phone app).
No Windows code here, so it can be checked on any machine."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

VIEW, PAD = 72, 10          # canvas size and margin, in the phone drawing's units
INK = (28, 19, 17, 255)
SHADE, WHITE = (35, 22, 16), (255, 255, 255, 255)
SS = 4                      # supersampling


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(len(a)))


def _rounded(points, r, steps=10):
    out, n = [], len(points)
    for i, v in enumerate(points):
        ends = []
        for other in (points[i - 1], points[(i + 1) % n]):
            d = math.dist(v, other)
            k = min(r, d / 2) / d
            ends.append((v[0] + (other[0] - v[0]) * k, v[1] + (other[1] - v[1]) * k))
        a, c = ends
        for s in range(steps + 1):
            t = s / steps
            out.append(tuple((1 - t) ** 2 * a[j] + 2 * (1 - t) * t * v[j] + t * t * c[j] for j in (0, 1)))
    return out


ARROW = _rounded([(8, 6), (45, 21), (29, 29), (22, 45)], 6)
TIP = min(ARROW, key=lambda p: p[0] + p[1])
TIP = (TIP[0] + PAD, TIP[1] + PAD)       # the point that lands on a click target


def _down(im, size):
    return im.convert("RGBa").resize((size, size), Image.LANCZOS).convert("RGBA")


@lru_cache(maxsize=64)
def _glow(size, strength):
    """A soft shadow ring, so the white rings show up on white windows too."""
    big = Image.new("RGBA", (size, size))
    u = size / VIEW
    c = (26 + PAD) * u
    d = ImageDraw.Draw(big)
    d.ellipse((c - 23 * u, c - 23 * u, c + 23 * u, c + 23 * u), outline=SHADE + (28 + 5 * strength,),
              width=max(1, int((4 + strength * 0.5) * u)))
    return big.filter(ImageFilter.GaussianBlur(u * 2))


@lru_cache(maxsize=8)
def _ring(size, sweep, dim):
    """Two white arcs with a dark edge, drawn at double size so rotation stays smooth."""
    s = size * 2 * 2
    u = s / VIEW
    c = (26 + PAD) * u
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    for width, color in ((3.8, SHADE + (90 if dim else 150,)), (1.9, (255, 255, 255, 150 if dim else 255))):
        radius = 22 + width / 2
        box = (c - radius * u, c - radius * u, c + radius * u, c + radius * u)
        for start in (0, 180):
            d.arc(box, start, start + sweep, fill=color, width=int(width * u))
            for end in (start, start + sweep):   # round caps
                x, y = c + math.cos(math.radians(end)) * 22 * u, c + math.sin(math.radians(end)) * 22 * u
                r = width * u / 2
                d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    return im.convert("RGBa").resize((size * 2, size * 2), Image.LANCZOS)


@lru_cache(maxsize=64)
def _body(size, face, mouth):
    """Arrow and face. face: open | blink | sleep. mouth: 0 smile, 1..4 open."""
    s = size * SS
    u = s / VIEW
    im = Image.new("RGBA", (s, s))
    P = lambda x, y: ((x + PAD) * u, (y + PAD) * u)
    B = lambda x0, y0, x1, y1: P(x0, y0) + P(x1, y1)
    pts = [P(*p) for p in ARROW]

    shadow = Image.new("L", (s, s))
    ImageDraw.Draw(shadow).polygon([(x + 1.5 * u, y + 2.5 * u) for x, y in pts], fill=120)
    im.paste((0, 0, 0, 255), (0, 0), shadow.filter(ImageFilter.GaussianBlur(2 * u)))

    top, bottom = ((78, 55, 45), (23, 13, 10)) if face != "sleep" else ((128, 112, 104), (78, 66, 60))
    ramp = Image.linear_gradient("L").rotate(45, expand=False).resize((int(52 * u), int(52 * u)))
    grad = Image.new("L", (s, s), 255)
    grad.paste(0, (0, 0, int(30 * u), int(30 * u)))
    grad.paste(ramp, (int(PAD * u), int(PAD * u)))
    fill = Image.composite(Image.new("RGBA", (s, s), bottom + (255,)), Image.new("RGBA", (s, s), top + (255,)), grad)
    mask = Image.new("L", (s, s))
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    im.paste(fill, (0, 0), mask)
    d = ImageDraw.Draw(im)
    d.line(pts + pts[:2], fill=WHITE, width=int(2.0 * u), joint="curve")
    _face(im, u, P, face, mouth)
    return _down(im, size)


def _face(im, u, P, face, mouth):
    B = lambda x0, y0, x1, y1: P(x0, y0) + P(x1, y1)
    d = ImageDraw.Draw(im)
    for x, y in ((19, 18), (28, 21.5)):
        if face == "open":
            d.ellipse(B(x - 2.8, y - 3.3, x + 2.8, y + 3.3), fill=WHITE)
            d.ellipse(B(x - 0.9, y - 0.9, x + 1.9, y + 1.9), fill=INK)
        else:
            d.arc(B(x - 2.6, y - 2.6, x + 2.6, y + 1.6), 20, 160, fill=WHITE, width=int(1.5 * u))
    cheek = Image.new("RGBA", im.size)
    cd = ImageDraw.Draw(cheek)
    for x, y in ((16, 24), (28.5, 27.5)):
        cd.ellipse(B(x - 2.1, y - 1.7, x + 2.1, y + 1.7), fill=(255, 143, 184, 220))
    im.alpha_composite(cheek)
    d = ImageDraw.Draw(im)
    if mouth:
        d.ellipse(B(20.5, 24, 24.5, 25.6 + mouth * 1.0), fill=WHITE)
    else:
        d.arc(B(19, 21, 26, 27.5), 35, 145, fill=WHITE, width=int(1.7 * u))


@lru_cache(maxsize=4)
def app_icon(size):
    """White tile with the black pointer: window icon, tray icon and .ico file."""
    s = size * SS
    u = s / 72
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(16 * u), fill=WHITE, outline=(235, 227, 221, 255), width=max(1, int(u)))
    ring = (5 * u, 5 * u, 67 * u, 67 * u)
    for start, color in ((-78, (255, 122, 89)), (102, (124, 108, 242))):
        d.arc(ring, start, start + 66, fill=color + (255,), width=max(1, int(3.4 * u)))
    for x, y, color in ((57, 55, (61, 187, 234)), (15, 57, (255, 143, 184)), (58, 14, (255, 178, 62))):
        d.ellipse(((x - 3) * u, (y - 3) * u, (x + 3) * u, (y + 3) * u), fill=color + (255,))
    P = lambda x, y: ((8 + x * 1.18) * u, (9 + y * 1.18) * u)
    pts = [P(*p) for p in ARROW]
    d.polygon(pts, fill=INK)
    d.line(pts + pts[:2], fill=INK, width=int(2 * u), joint="curve")
    _face(im, u * 1.18, P, "open", 0)
    return _down(im, size)


@lru_cache(maxsize=8)
def _badge(size, kind):
    s = size * SS
    u = s / VIEW
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    c = (40 + PAD) * u
    d.ellipse((c - 9 * u, c - 9 * u, c + 9 * u, c + 9 * u), fill=WHITE, outline=INK, width=int(1.3 * u))
    if kind == "stop":
        d.rounded_rectangle((c - 3.4 * u, c - 3.4 * u, c + 3.4 * u, c + 3.4 * u), radius=u, fill=INK)
    else:  # muted microphone
        d.rounded_rectangle((c - 2 * u, c - 5 * u, c + 2 * u, c + 1.5 * u), radius=2 * u, fill=INK)
        d.line((c, c + 1.5 * u, c, c + 5 * u), fill=INK, width=int(1.3 * u))
        d.line((c - 5 * u, c - 5 * u, c + 5 * u, c + 5 * u), fill=(226, 74, 74, 255), width=int(1.8 * u))
    return _down(im, size)


def cursor_frame(size, t, state="off", level=0.0, ripple=None):
    """One animation frame. state: off, connecting, listening, speaking, working, muted.
    ripple: 0..1 progress of a click ripple at the tip."""
    u = size / VIEW
    out = Image.new("RGBA", (size, size))
    loud = min(max(level, 0.0), 10.0) / 10.0

    if state != "off":
        beat = math.sin(t * (7 if state == "working" else 2.5))
        strength = int(round(2 + 1.5 * beat + (6 * loud if state == "listening" else 0)
                             + (2 + 2 * math.sin(t * 11) if state == "speaking" else 0)))
        out.alpha_composite(_glow(size, max(0, min(strength, 10))))

    sweep = {"working": 110, "connecting": 90, "off": 40}.get(state, 60)
    speed = {"working": 420, "connecting": 300, "off": 0, "muted": 30}.get(state, 120)
    ring = _ring(size, sweep, state == "off")
    turn = (t * speed) % 360
    c = (26 + PAD) * u * 2
    out.alpha_composite(ring.rotate(-turn, Image.BICUBIC, center=(c, c))
                        .resize((size, size), Image.BILINEAR).convert("RGBA"))
    if state in ("working", "connecting"):     # the orbiting dots only mean "busy"
        d = ImageDraw.Draw(out)
        for i in range(3):
            a = -t * (8 if state == "working" else 3) + i * 2.094
            x, y = (26 + PAD + math.cos(a) * 22) * u, (26 + PAD + math.sin(a) * 22) * u
            for r, color in ((2.7, SHADE + (170,)), (1.8, WHITE)):
                d.ellipse((x - r * u, y - r * u, x + r * u, y + r * u), fill=color)

    face = "sleep" if state == "off" else "blink" if t % 3.0 < 0.12 else "open"
    mouth = 0
    if state == "speaking":
        mouth = 1 + int((math.sin(t * 14) + 1) * 1.4)
    elif state == "working":
        mouth = 1 + int((math.sin(t * 9) + 1) * 0.7)
    out.alpha_composite(_body(size, face, mouth))

    if state in ("working", "muted"):
        out.alpha_composite(_badge(size, "stop" if state == "working" else "mute"))

    if ripple is not None and 0 <= ripple < 1:
        layer = Image.new("RGBA", (size, size))
        d = ImageDraw.Draw(layer)
        x, y = TIP[0] * u, TIP[1] * u
        for lag in (0.0, 0.3):
            k = ripple - lag
            if k > 0:
                r = (3 + 13 * k) * u
                alpha = int(255 * (1 - k))
                d.ellipse((x - r, y - r, x + r, y + r), outline=SHADE + (alpha,), width=max(2, int(3 * u)))
                d.ellipse((x - r + u * 0.7, y - r + u * 0.7, x + r - u * 0.7, y + r - u * 0.7),
                          outline=(255, 255, 255, alpha), width=max(1, int(1.4 * u)))
        out.alpha_composite(layer)
    return out


def bubble(text_mask, label_mask, scale, tail="right", accent=(51, 35, 29)):
    """A white speech bubble around already-rendered text. Masks are 'L' images."""
    pad, gap, margin, tw = int(16 * scale), int(5 * scale), int(14 * scale), int(11 * scale)
    inner = max(text_mask.width, label_mask.width)
    w, h = inner + 2 * pad, label_mask.height + gap + text_mask.height + int(1.6 * pad)
    W, H = w + 2 * margin + tw, h + 2 * margin
    x0 = margin if tail == "right" else margin + tw
    y0 = margin

    m = Image.new("L", (W * SS, H * SS))
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((x0 * SS, y0 * SS, (x0 + w) * SS, (y0 + h) * SS), radius=int(18 * scale) * SS, fill=255)
    cy = (y0 + min(h / 2, 30 * scale)) * SS
    edge = (x0 + w - 1 if tail == "right" else x0 + 1) * SS
    point = edge + (tw if tail == "right" else -tw) * SS
    d.polygon([(edge, cy - 9 * scale * SS), (point, cy), (edge, cy + 9 * scale * SS)], fill=255)
    mask = m.resize((W, H), Image.LANCZOS)

    im = Image.new("RGBA", (W, H))
    shadow = mask.filter(ImageFilter.GaussianBlur(6 * scale)).point(lambda a: a * 0.35)
    im.paste((0, 0, 0, 255), (0, int(3 * scale)), shadow)
    border = Image.new("RGBA", (W, H), (51, 35, 29, 255))
    border.putalpha(mask)
    im.alpha_composite(border)
    card = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    card.putalpha(mask.filter(ImageFilter.MinFilter(max(3, int(1.5 * scale) * 2 + 1))))
    im.alpha_composite(card)

    right = x0 + w - pad
    top = y0 + int(0.7 * pad)
    for layer_mask, color, y in ((label_mask, accent, top), (text_mask, INK[:3], top + label_mask.height + gap)):
        layer = Image.new("RGBA", layer_mask.size, color + (255,))
        layer.putalpha(layer_mask)
        im.alpha_composite(layer, (right - layer_mask.width, y))
    return im


def highlight(w, h, scale):
    """A frame drawn around something on the screen the assistant is pointing out."""
    pad = int(12 * scale)
    W, H = w + 2 * pad, h + 2 * pad
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    radius = int(12 * scale)
    d.rounded_rectangle((pad, pad, pad + w, pad + h), radius=radius, fill=(255, 122, 89, 36))
    for grow, color, width in ((7, (255, 255, 255, 255), 3), (4, (255, 122, 89, 255), 5), (0, (51, 35, 29, 255), 2)):
        g = int(grow * scale)
        d.rounded_rectangle((pad - g, pad - g, pad + w + g, pad + h + g), radius=radius + g, outline=color,
                            width=max(1, int(width * scale)))
    return im
