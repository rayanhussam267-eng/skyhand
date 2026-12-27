"""Draws SkyHand's pointer and speech bubble with Pillow (same character as the phone app).
No Windows code here, so it can be checked on any machine."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

VIEW, PAD = 72, 10          # canvas size and margin, in the phone drawing's units
INK = (11, 26, 43, 255)
STOPS = [(138, 124, 255), (79, 216, 255), (255, 154, 198), (138, 124, 255)]
SS = 4                      # supersampling


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(len(a)))


def _sweep(k):
    k = (k % 1.0) * (len(STOPS) - 1)
    i = min(int(k), len(STOPS) - 2)
    return _mix(STOPS[i], STOPS[i + 1], k - i)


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
    big = Image.new("RGBA", (size, size))
    u = size / VIEW
    c = (26 + PAD) * u
    d = ImageDraw.Draw(big)
    rmax = 30 * u * (0.82 + 0.03 * strength)
    for i in range(24, 0, -1):
        k = i / 24
        r = rmax * k
        color = _mix((138, 124, 255), (79, 216, 255), k)
        alpha = int(150 * (1 - k) ** 0.8) + 2
        d.ellipse((c - r, c - r, c + r, c + r), fill=color + (alpha,))
    return big.filter(ImageFilter.GaussianBlur(u * 1.5))


@lru_cache(maxsize=8)
def _ring(size, sweep, dim):
    """Two arcs and three dots, drawn at double size so rotation stays smooth."""
    s = size * 2 * 2
    u = s / VIEW
    c = (26 + PAD) * u
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    box = (c - 23 * u, c - 23 * u, c + 23 * u, c + 23 * u)
    for start in (0, 180):
        for a in range(0, sweep, 3):
            color = _sweep((start + a) / 360)
            d.arc(box, start + a, start + a + 4, fill=color + (90 if dim else 255,), width=int(2 * u))
        for end in (start, start + sweep):   # round caps
            x, y = c + math.cos(math.radians(end)) * 22 * u, c + math.sin(math.radians(end)) * 22 * u
            d.ellipse((x - u, y - u, x + u, y + u), fill=_sweep(end / 360) + (90 if dim else 255,))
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
    ImageDraw.Draw(shadow).polygon([(x + 1.5 * u, y + 2.5 * u) for x, y in pts], fill=110)
    im.paste((0, 0, 0, 255), (0, 0), shadow.filter(ImageFilter.GaussianBlur(2 * u)))

    top, bottom = ((255, 255, 255), (184, 169, 255)) if face != "sleep" else ((236, 238, 246), (158, 162, 184))
    ramp = Image.linear_gradient("L").rotate(45, expand=False).resize((int(52 * u), int(52 * u)))
    grad = Image.new("L", (s, s), 255)
    grad.paste(0, (0, 0, int(30 * u), int(30 * u)))
    grad.paste(ramp, (int(PAD * u), int(PAD * u)))
    fill = Image.composite(Image.new("RGBA", (s, s), bottom + (255,)), Image.new("RGBA", (s, s), top + (255,)), grad)
    mask = Image.new("L", (s, s))
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    im.paste(fill, (0, 0), mask)
    d = ImageDraw.Draw(im)
    d.line(pts + pts[:2], fill=INK, width=int(2.1 * u), joint="curve")

    for x, y in ((19, 18), (28, 21.5)):
        if face == "open":
            d.ellipse(B(x - 2.6, y - 3.2, x + 2.6, y + 3.2), fill=INK)
            d.ellipse(B(x - 0.3, y - 2.3, x + 1.9, y - 0.1), fill=(255, 255, 255, 255))
        else:
            d.arc(B(x - 2.6, y - 2.6, x + 2.6, y + 1.6), 20, 160, fill=INK, width=int(1.5 * u))
    cheek = Image.new("RGBA", (s, s))
    cd = ImageDraw.Draw(cheek)
    for x, y in ((16, 24), (28.5, 27.5)):
        cd.ellipse(B(x - 2.3, y - 1.8, x + 2.3, y + 1.8), fill=(255, 126, 182, 170))
    im.alpha_composite(cheek)
    d = ImageDraw.Draw(im)
    if mouth:
        d.ellipse(B(20.5, 24, 24.5, 25.6 + mouth * 1.0), fill=INK)
    else:
        d.arc(B(19, 21, 26, 27.5), 35, 145, fill=INK, width=int(1.6 * u))
    return _down(im, size)


@lru_cache(maxsize=8)
def _badge(size, kind):
    s = size * SS
    u = s / VIEW
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    c = (40 + PAD) * u
    ring = (255, 107, 107, 255) if kind == "mute" else (79, 216, 255, 255)
    d.ellipse((c - 9 * u, c - 9 * u, c + 9 * u, c + 9 * u), fill=(7, 13, 24, 255), outline=ring, width=int(1.4 * u))
    if kind == "stop":
        d.rounded_rectangle((c - 3.4 * u, c - 3.4 * u, c + 3.4 * u, c + 3.4 * u), radius=u, fill=(191, 227, 255, 255))
    else:  # muted microphone
        d.rounded_rectangle((c - 2 * u, c - 5 * u, c + 2 * u, c + 1.5 * u), radius=2 * u, fill=(255, 255, 255, 255))
        d.line((c, c + 1.5 * u, c, c + 5 * u), fill=(255, 255, 255, 255), width=int(1.3 * u))
        d.line((c - 5 * u, c - 5 * u, c + 5 * u, c + 5 * u), fill=(255, 107, 107, 255), width=int(1.8 * u))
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

    sweep = {"working": 110, "connecting": 90, "off": 40}.get(state, 57)
    speed = {"working": 420, "connecting": 300, "off": 0, "muted": 30}.get(state, 120)
    ring = _ring(size, sweep, state == "off")
    turn = (t * speed) % 360
    c = (26 + PAD) * u * 2
    out.alpha_composite(ring.rotate(-turn, Image.BICUBIC, center=(c, c))
                        .resize((size, size), Image.BILINEAR).convert("RGBA"))
    if state != "off":
        d = ImageDraw.Draw(out)
        for i in range(3):
            a = -t * (8 if state == "working" else 3) + i * 2.094
            x, y = (26 + PAD + math.cos(a) * 22) * u, (26 + PAD + math.sin(a) * 22) * u
            d.ellipse((x - 1.7 * u, y - 1.7 * u, x + 1.7 * u, y + 1.7 * u), fill=_sweep(i / 3) + (255,))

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
                d.ellipse((x - r, y - r, x + r, y + r), outline=(79, 216, 255, int(255 * (1 - k))),
                          width=max(1, int(1.6 * u)))
        out.alpha_composite(layer)
    return out


def bubble(text_mask, label_mask, scale, tail="right", accent=(79, 216, 255)):
    """A glass speech bubble around already-rendered text. Masks are 'L' images."""
    pad, gap, margin, tw = int(16 * scale), int(5 * scale), int(14 * scale), int(11 * scale)
    inner = max(text_mask.width, label_mask.width)
    w, h = inner + 2 * pad, label_mask.height + gap + text_mask.height + int(1.6 * pad)
    W, H = w + 2 * margin + tw, h + 2 * margin
    x0 = margin if tail == "right" else margin + tw
    y0 = margin

    def shape(k):
        m = Image.new("L", (W * k, H * k))
        d = ImageDraw.Draw(m)
        d.rounded_rectangle((x0 * k, y0 * k, (x0 + w) * k, (y0 + h) * k), radius=int(18 * scale) * k, fill=255)
        cy = (y0 + min(h / 2, 30 * scale)) * k
        edge = (x0 + w - 1 if tail == "right" else x0 + 1) * k
        out = edge + (tw if tail == "right" else -tw) * k
        d.polygon([(edge, cy - 9 * scale * k), (out, cy), (edge, cy + 9 * scale * k)], fill=255)
        return m

    mask = shape(SS).resize((W, H), Image.LANCZOS)
    im = Image.new("RGBA", (W, H))
    shadow = mask.filter(ImageFilter.GaussianBlur(6 * scale)).point(lambda a: a * 0.45)
    im.paste((0, 0, 0, 255), (0, int(3 * scale)), shadow)

    ramp = Image.new("RGB", (W, 1))
    for x in range(W):
        ramp.putpixel((x, 0), _sweep(x / W * 0.66))
    border = ramp.resize((W, H)).convert("RGBA")
    border.putalpha(mask)
    im.alpha_composite(border)
    inside = mask.filter(ImageFilter.MinFilter(max(3, int(1.5 * scale) * 2 + 1)))
    glass = Image.new("RGBA", (W, H), (11, 17, 31, 0))
    glass.putalpha(inside.point(lambda a: a * 248 // 255))
    im.alpha_composite(glass)

    right = x0 + w - pad
    top = y0 + int(0.7 * pad)
    for m, color, y in ((label_mask, accent, top), (text_mask, (240, 246, 255), top + label_mask.height + gap)):
        layer = Image.new("RGBA", m.size, color + (255,))
        layer.putalpha(m)
        im.alpha_composite(layer, (right - m.width, y))
    return im
