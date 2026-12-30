"""Draws SkyHand's pointer, speech bubble and app icon with Pillow (the phone app's glass look).
No Windows code here, so it can be checked on any machine."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

import theme

VIEW, PAD = 72, 10          # canvas size and margin, in the phone drawing's units
SHADE, WHITE = (2, 6, 23), (255, 255, 255, 255)
INK = (248, 250, 252, 255)
ICE, CYAN, INDIGO, VIOLET = (186, 230, 253), (56, 189, 248), (99, 102, 241), (139, 92, 246)
SS = 4                      # supersampling


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(len(a)))


def _rounded(points, r, steps=10):
    if r <= 0:
        return list(points)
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


ARROW = _rounded([(8, 6), (43.5, 21), (28.5, 27.5), (22.5, 43)], 3)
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


CLASSIC = [(8, 6), (8, 39), (16, 32), (21, 43), (28, 40), (23, 29.5), (34, 29)]
WING = [(8, 6), (27, 11), (44, 22), (33, 24), (29, 29), (25, 34), (21, 44), (13, 28)]
SOFT = [(8, 6), (39, 17), (38, 27), (27, 38), (17, 39)]
# pointer styles from 10 up, in theme.POINTERS order: points, fill, edge (same numbers as the phone app)
EXTRA = [
    ([(8, 6), (31, 14), (44, 44), (14, 31)], CYAN, (255, 255, 255)),                                  # diamond
    ([(8, 6), (45, 22), (22, 45)], (11, 11, 15), (255, 255, 255)),                                    # triangle
    ([(8, 6), (45, 23), (26, 26), (23, 45)], INDIGO, (255, 255, 255)),                                # dart
    ([(8, 6), (34, 9), (43, 28), (28, 43), (9, 34)], (16, 185, 129), (255, 255, 255)),                # shield
    ([(8, 6), (31, 17), (25, 22), (45, 45), (16, 28), (23, 24)], (245, 158, 11), (255, 255, 255)),    # bolt
    ([(8, 6), (20.7, 11.3), (31.2, 2.3), (30.2, 16.1), (41.9, 23.3), (28.5, 26.5), (25.3, 39.9), (18.1, 28.2),
      (4.3, 29.2), (13.3, 18.7)], (250, 204, 21), (15, 23, 42)),                                      # star
]


def _ramp(size, stops):
    """A diagonal gradient through the given colours."""
    line = Image.new("RGBA", (256, 1))
    for x in range(256):
        k = x / 255 * (len(stops) - 1)
        i = min(int(k), len(stops) - 2)
        line.putpixel((x, 0), _mix(stops[i] + (255,), stops[i + 1] + (255,), k - i))
    big = line.resize((size * 2, size * 2)).rotate(-45, Image.BILINEAR)
    return big.crop((size // 2, size // 2, size // 2 + size, size // 2 + size))


@lru_cache(maxsize=64)
def _body(size, style, asleep, roundness=30):
    """The pointer itself, one of theme.POINTERS by index. Its tip is always at TIP."""
    s = size * SS
    u = s / VIEW
    im = Image.new("RGBA", (s, s))
    P = lambda p: ((p[0] + PAD) * u, (p[1] + PAD) * u)
    d = ImageDraw.Draw(im)

    def shape(points, fill, edge, width=1.6):
        pts = [P(p) for p in points]
        shadow = Image.new("L", (s, s))
        ImageDraw.Draw(shadow).polygon([(x + 1.5 * u, y + 2.5 * u) for x, y in pts], fill=130)
        im.paste(SHADE + (255,), (0, 0), shadow.filter(ImageFilter.GaussianBlur(2 * u)))
        mask = Image.new("L", (s, s))
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        layer = _ramp(int(44 * u), fill) if isinstance(fill, list) else Image.new("RGBA", (int(44 * u),) * 2, fill + (255,))
        full = Image.new("RGBA", (s, s), (fill[-1] if isinstance(fill, list) else fill) + (255,))
        full.paste(layer, (int((PAD + 6) * u), int((PAD + 4) * u)))
        im.paste(full, (0, 0), mask)
        ImageDraw.Draw(im).line(pts + pts[:2], fill=edge + (255,), width=max(1, int(width * u)), joint="curve")

    white, dark = (255, 255, 255), (15, 23, 42)
    if style == 1:                                  # precise laser
        shape(_rounded([(8, 6), (31, 20), (24, 25), (19, 32)], roundness * 0.05), [white, CYAN], dark, 1.4)
        d = ImageDraw.Draw(im)
        d.ellipse((*P((-0.5, -2.5)), *P((17.5, 15.5))), outline=CYAN + (235,), width=int(1.5 * u))
    elif style == 2:
        shape(_rounded(WING, roundness * 0.1), [white, CYAN, (168, 85, 247)], white)
    elif style == 3:
        shape(_rounded(CLASSIC, roundness * 0.08), white, dark, 2.2)
    elif style == 4:
        shape(_rounded(CLASSIC, roundness * 0.08), (11, 11, 15), white, 2.2)
    elif style == 5:
        shape(_rounded(CLASSIC, roundness * 0.08), CYAN, white, 2.2)
    elif style == 6:                                # comet
        d.line((*P((8, 6)), *P((28, 28))), fill=ICE + (255,), width=int(5 * u))
        d.ellipse((*P((21, 21)), *P((39, 39))), fill=CYAN + (255,), outline=white, width=int(1.4 * u))
        d.ellipse((*P((24.5, 24.5)), *P((31.5, 31.5))), fill=WHITE)
    elif style == 7:
        shape(_rounded(SOFT, roundness * 0.3), VIOLET, white, 2.2)
    elif style == 8:                                # black, with a face
        shape(_rounded([(8, 6), (45, 21), (29, 29), (22, 45)], roundness * 0.18), (11, 11, 15), white, 2.2)
        d = ImageDraw.Draw(im)
        for ex, ey in ((19, 18), (27, 21)):
            d.ellipse((*P((ex - 3.4, ey - 3.4)), *P((ex + 3.4, ey + 3.4))), fill=WHITE)
            d.ellipse((*P((ex - 1, ey - 1)), *P((ex + 2.2, ey + 2.2))), fill=(11, 11, 15, 255))
        d.arc((*P((17, 20)), *P((26, 29))), 40, 140, fill=WHITE, width=int(1.6 * u))
    elif style == 9:                                # black and small, tip in the same place
        shape([((x - 8) * 0.65 + 8, (y - 6) * 0.65 + 6) for x, y in _rounded(CLASSIC, roundness * 0.08)], (11, 11, 15), white, 1.6)
    elif style >= 10:
        points, fill, edge = EXTRA[style - 10]
        shape(_rounded(points, roundness * 0.09), fill, edge, 2.2)
    else:                                           # crystal
        body = [P(p) for p in _rounded([(8, 6), (43.5, 21), (28.5, 27.5), (22.5, 43)], roundness * 0.09)]
        shape(_rounded([(8, 6), (43.5, 21), (28.5, 27.5), (22.5, 43)], roundness * 0.09), [white, ICE, INDIGO], white)
        facet = Image.new("RGBA", (s, s))
        ImageDraw.Draw(facet).polygon([P((8, 6)), P((28.5, 27.5)), P((22.5, 43))], fill=(49, 46, 129, 70))
        inside = Image.new("L", (s, s))
        ImageDraw.Draw(inside).polygon(body, fill=255)
        im.paste(Image.alpha_composite(im, facet), (0, 0), inside)
        d = ImageDraw.Draw(im)
        d.line((*P((10.5, 8.5)), *P((27.5, 26.8))), fill=(255, 255, 255, 225), width=int(1.1 * u))
        x, y = P((37.5, 13.5))
        r = 4 * u
        d.polygon([(x, y - r), (x + r / 4, y - r / 4), (x + r, y), (x + r / 4, y + r / 4),
                   (x, y + r), (x - r / 4, y + r / 4), (x - r, y), (x - r / 4, y - r / 4)], fill=ICE + (255,))
    if asleep:
        grey = im.convert("LA").convert("RGBA")
        im = Image.blend(im, grey, 0.75)
    return _down(im, size)


def trail(points, scale, color="أزرق"):
    """The fading light behind the pointer. points: (x, y, strength 0..1), oldest first.
    Returns (image, left, top) in screen pixels."""
    pad = int(14 * scale)
    left, top = (int(min(p[i] for p in points)) - pad for i in (0, 1))
    w, h = (int(max(p[i] for p in points)) + pad - o for i, o in ((0, left), (1, top)))
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    for rgb, width, alpha in ((CYAN, 18, 90), (ICE, 6, 235)):
        layer = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(layer)
        for a, b in zip(points, points[1:]):
            k = b[2]
            line = max(1, int(width * scale * k))
            d.line((a[0] - left, a[1] - top, b[0] - left, b[1] - top), fill=rgb + (int(alpha * k),), width=line)
            d.ellipse((b[0] - left - line / 2, b[1] - top - line / 2, b[0] - left + line / 2, b[1] - top + line / 2),
                      fill=rgb + (int(alpha * k),))
        im.alpha_composite(layer)
    return tint(im, color), left, top


@lru_cache(maxsize=4)
def app_icon(size):
    """Dark tile with the crystal pointer: window icon, tray icon and .ico file."""
    s = size * SS
    mask = Image.new("L", (s, s))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=255)
    im = Image.new("RGBA", (s, s))
    im.paste(_ramp(s, [(24, 44, 92), (6, 18, 36), (30, 16, 62)]), (0, 0), mask)
    big = _body(int(s * 1.15), 0, False)
    im.alpha_composite(big, (int(-s * 0.03), int(-s * 0.02)))
    return _down(im, size)


@lru_cache(maxsize=8)
def _badge(size, kind):
    s = size * SS
    u = s / VIEW
    im = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(im)
    c = (40 + PAD) * u
    d.ellipse((c - 9 * u, c - 9 * u, c + 9 * u, c + 9 * u), fill=(10, 21, 41, 240), outline=ICE + (255,), width=int(1.3 * u))
    if kind == "stop":
        d.rounded_rectangle((c - 3.4 * u, c - 3.4 * u, c + 3.4 * u, c + 3.4 * u), radius=u, fill=INK)
    else:  # muted microphone
        d.rounded_rectangle((c - 2 * u, c - 5 * u, c + 2 * u, c + 1.5 * u), radius=2 * u, fill=INK)
        d.line((c, c + 1.5 * u, c, c + 5 * u), fill=INK, width=int(1.3 * u))
        d.line((c - 5 * u, c - 5 * u, c + 5 * u, c + 5 * u), fill=(226, 74, 74, 255), width=int(1.8 * u))
    return _down(im, size)


def cursor_frame(size, t, state="off", level=0.0, ripple=None, style=0, color="أزرق", halo=True, roundness=30):
    """One animation frame. state: off, connecting, listening, speaking, working, muted.
    ripple: 0..1 progress of a click ripple at the tip."""
    u = size / VIEW
    out = Image.new("RGBA", (size, size))
    loud = min(max(level, 0.0), 10.0) / 10.0

    if state != "off" and halo:
        beat = math.sin(t * (7 if state == "working" else 2.5))
        strength = int(round(2 + 1.5 * beat + (6 * loud if state == "listening" else 0)
                             + (2 + 2 * math.sin(t * 11) if state == "speaking" else 0)))
        out.alpha_composite(_glow(size, max(0, min(strength, 10))))

    sweep = {"working": 110, "connecting": 90, "off": 40}.get(state, 60)
    speed = {"working": 420, "connecting": 300, "off": 0, "muted": 30}.get(state, 120)
    ring = _ring(size, sweep, state == "off")
    turn = (t * speed) % 360
    c = (26 + PAD) * u * 2
    if halo or state in ("working", "connecting"):
        out.alpha_composite(ring.rotate(-turn, Image.BICUBIC, center=(c, c))
                        .resize((size, size), Image.BILINEAR).convert("RGBA"))
    if state in ("working", "connecting"):     # the orbiting dots only mean "busy"
        d = ImageDraw.Draw(out)
        for i in range(3):
            a = -t * (8 if state == "working" else 3) + i * 2.094
            x, y = (26 + PAD + math.cos(a) * 22) * u, (26 + PAD + math.sin(a) * 22) * u
            for r, fill in ((2.7, SHADE + (170,)), (1.8, WHITE)):
                d.ellipse((x - r * u, y - r * u, x + r * u, y + r * u), fill=fill)

    out.alpha_composite(_body(size, style, state == "off", roundness))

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
    return tint(out, color)


def tint(image, color):
    """Turns the whole drawing to the chosen theme colour."""
    if color not in theme.COLORS[1:]:
        return image
    turned = image.convert("RGB").convert("RGB", theme.matrix(color)).convert("RGBA")
    turned.putalpha(image.getchannel("A"))
    return turned


def bubble(text_mask, label_mask, scale, tail="right", accent=ICE):
    """A dark glass speech bubble around already-rendered text. Masks are 'L' images."""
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
    border = Image.new("RGBA", (W, H), (96, 150, 200, 255))
    border.putalpha(mask)
    im.alpha_composite(border)
    card = Image.new("RGBA", (W, H), (11, 22, 44, 0))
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
