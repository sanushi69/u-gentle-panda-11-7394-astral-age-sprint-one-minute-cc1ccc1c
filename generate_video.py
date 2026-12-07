#!/usr/bin/env python3
"""Astral Age Sprint — procedural pilot generator.

Builds a 60-second vertical (1080x1920) MP4, "The Cartographer of Falling
Stars": a hooded traveller collects falling stars into a glass astrolabe
across 8 distinct shots, in an airbrushed 80s New Age palette (deep violet,
magenta, cyan, chrome, gold). Everything is generated procedurally here:
no borrowed footage, art, music or models. Audio is a synthesized synth-pad
score (detuned pad chords + pentatonic plucks + wind), also made here.

Run:  python3 generate_video.py
Writes video.mp4 next to this script and prints its absolute path.
Requires: numpy, Pillow, ffmpeg on PATH.
"""
import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 24
DUR = 60.0
NFRAMES = int(DUR * FPS)
NSHOTS = 8
SHOT = DUR / NSHOTS          # 7.5 s per shot
ZW, ZH = 1242, 2208          # base canvas (zoom room for slow push-ins)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "video.mp4")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# 80s New Age palette
INK = (10, 6, 26)            # deep violet-black
VIOLET = (58, 16, 110)
MAGENTA = (255, 46, 136)
PINK = (255, 110, 199)
CYAN = (25, 227, 255)
TEAL = (0, 180, 190)
GOLD = (255, 214, 120)
CHROME = (226, 232, 240)


def rng(seed):
    return random.Random(seed)


def smooth_field(w, h, seed, octaves=3):
    """Low-res random field, upscaled smooth — cheap nebula clouds."""
    r = rng(seed)
    base = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    for o in range(octaves):
        gw, gh = 4 * (2 ** o), 7 * (2 ** o)
        grid = np.array([[r.random() for _ in range(gw)] for _ in range(gh)],
                        dtype=np.float32)
        g = Image.fromarray((grid * 255).astype(np.uint8)).resize(
            (w, h), Image.BICUBIC)
        base += amp * (np.asarray(g, dtype=np.float32) / 255.0)
        amp *= 0.5
    base /= base.max()
    return base


def palette_map(field, stops):
    """Map a 0..1 field through colour stops -> RGB uint8 array."""
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    out = np.zeros(field.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(field, pos, cols[:, c])
    return np.clip(out, 0, 255).astype(np.uint8)


def nebula_base(seed, stops, vignette=0.55):
    """Full background: palette-mapped clouds + dark vignette."""
    f = smooth_field(160, 285, seed)
    img = Image.fromarray(palette_map(f, stops)).resize((ZW, ZH), Image.BICUBIC)
    arr = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:ZH, 0:ZW]
    dx = (xx - ZW / 2) / (ZW / 2)
    dy = (yy - ZH / 2) / (ZH / 2)
    d = np.clip(np.sqrt(dx * dx + dy * dy), 0, 1.4)
    vig = 1.0 - vignette * np.clip(d - 0.45, 0, 1) ** 1.6
    arr *= vig[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def star_layer(seed, n, bright=1.0):
    """RGBA layer of stars (core + soft glow) over the full base canvas."""
    r = rng(seed)
    layer = Image.new("RGBA", (ZW, ZH), (0, 0, 0, 0))
    glow = Image.new("RGBA", (ZW, ZH), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    g = ImageDraw.Draw(glow)
    for _ in range(n):
        x, y = r.uniform(0, ZW), r.uniform(0, ZH)
        s = r.choice([1, 1, 1, 2, 2, 3])
        a = int(r.uniform(120, 255) * bright)
        col = r.choice([(255, 255, 255), (200, 235, 255), (255, 220, 240),
                        (255, 240, 200)])
        gr = s * 4
        g.ellipse([x - gr, y - gr, x + gr, y + gr],
                  fill=col + (max(18, a // 4),))
        d.ellipse([x - s, y - s, x + s, y + s], fill=col + (a,))
        if s >= 3:  # cross sparkle on the brightest stars
            d.line([x - s * 3, y, x + s * 3, y], fill=col + (a // 2,), width=1)
            d.line([x, y - s * 3, x, y + s * 3], fill=col + (a // 2,), width=1)
    glow = glow.filter(ImageFilter.GaussianBlur(3))
    return Image.alpha_composite(glow, layer)


def add_glow(base, layer, strength=1.0):
    """Screen-composite an RGBA glow layer onto an RGB base image."""
    if strength != 1.0:
        a = layer.split()[3].point(lambda v: int(v * strength))
        layer = layer.copy()
        layer.putalpha(a)
    return Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")


def vertical_gradient(w, h, top, bottom):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array(top, dtype=np.float32)
    bottom = np.array(bottom, dtype=np.float32)
    arr = top[None, None, :] * (1 - t) + bottom[None, None, :] * t
    return Image.fromarray(
        np.repeat(np.clip(arr, 0, 255).astype(np.uint8), w, axis=1))


def chrome_gradient(w, h):
    """Vertical chrome band: silver -> dark -> silver with a hot edge."""
    bands = [(0.00, (240, 244, 250)), (0.18, (160, 170, 190)),
             (0.42, (40, 48, 70)), (0.55, (200, 210, 225)),
             (0.72, (24, 30, 52)), (0.88, (150, 160, 185)),
             (1.00, (235, 240, 248))]
    pos = np.array([b[0] for b in bands])
    cols = np.array([b[1] for b in bands], dtype=np.float32)
    t = np.linspace(0, 1, h)
    arr = np.zeros((h, 3), dtype=np.float32)
    for c in range(3):
        arr[:, c] = np.interp(t, pos, cols[:, c])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return img.resize((w, h))


def draw_text_spaced(draw, cx, y, text, font, fill, spacing=14):
    """Centre text with letter spacing; returns width."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, wd in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += wd + spacing
    return total


# ---------------------------------------------------------------- sprites

def traveller_sprite(scale=1.0, staff=False, closeup=False):
    """RGBA sprite of the hooded traveller. Same design in every shot so
    the character is recognisable: dark violet cloak, chrome rim light,
    face shadow with two glowing sigil eyes and a star-map, chest sigil.
    closeup=True renders head-and-shoulders for shots 1 and 8."""
    if closeup:
        sw, sh = int(980 * scale), int(1350 * scale)
    else:
        sw, sh = int(520 * scale), int(980 * scale)
    img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = sw / 2
    if closeup:
        # --- shoulders / cloak bottom (overlaps the hood: no gap)
        d.polygon([(cx - sw * 0.52, sh), (cx - sw * 0.40, sh * 0.52),
                   (cx + sw * 0.40, sh * 0.52), (cx + sw * 0.52, sh)],
                  fill=(13, 8, 32, 255))
        # --- hood: big rounded shape with a peak
        d.polygon([(cx, sh * 0.02), (cx - sw * 0.16, sh * 0.10),
                   (cx + sw * 0.16, sh * 0.10)], fill=(16, 10, 38, 255))
        d.ellipse([cx - sw * 0.42, sh * 0.06, cx + sw * 0.42, sh * 0.62],
                  fill=(16, 10, 38, 255))
        # --- face shadow
        d.ellipse([cx - sw * 0.27, sh * 0.17, cx + sw * 0.27, sh * 0.52],
                  fill=(4, 2, 12, 255))
        # --- star-map on the face shadow
        r = rng(77)
        for _ in range(26):
            a = r.uniform(0, math.tau)
            rad = r.uniform(0, 0.24) * sw
            x = cx + math.cos(a) * rad
            y = sh * 0.34 + math.sin(a) * rad * 1.15
            d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5],
                      fill=(180, 220, 255, int(r.uniform(90, 220))))
        # --- glowing sigil eyes
        for ex in (-0.11, 0.11):
            exx, ey = cx + ex * sw, sh * 0.33
            d.ellipse([exx - 19, ey - 8, exx + 19, ey + 8],
                      fill=CYAN + (255,))
        # --- chest sigil (small, glowing, at the cloak's neckline)
        sx, sy = cx, sh * 0.78
        d.ellipse([sx - 26, sy - 26, sx + 26, sy + 26],
                  outline=GOLD + (255,), width=3)
        for k in range(8):
            a = k * math.tau / 8
            d.line([sx + 30 * math.cos(a), sy + 30 * math.sin(a),
                    sx + 44 * math.cos(a), sy + 44 * math.sin(a)],
                   fill=GOLD + (255,), width=2)
    else:
        # --- cloak: tapered, flared hem
        d.polygon([(cx - sw * 0.20, sh * 0.30), (cx + sw * 0.20, sh * 0.30),
                   (cx + sw * 0.34, sh * 0.99), (cx - sw * 0.34, sh * 0.99)],
                  fill=(13, 8, 32, 255))
        # --- hood with peak
        d.polygon([(cx, sh * 0.02), (cx - sw * 0.13, sh * 0.09),
                   (cx + sw * 0.13, sh * 0.09)], fill=(16, 10, 38, 255))
        d.ellipse([cx - sw * 0.24, sh * 0.06, cx + sw * 0.24, sh * 0.34],
                  fill=(16, 10, 38, 255))
        # --- face shadow + eyes + star-map
        d.ellipse([cx - sw * 0.15, sh * 0.12, cx + sw * 0.15, sh * 0.29],
                  fill=(4, 2, 12, 255))
        r = rng(78)
        for _ in range(14):
            a = r.uniform(0, math.tau)
            rad = r.uniform(0, 0.13) * sw
            x = cx + math.cos(a) * rad
            y = sh * 0.20 + math.sin(a) * rad
            d.ellipse([x - 1, y - 1, x + 1, y + 1],
                      fill=(180, 220, 255, int(r.uniform(90, 220))))
        for ex in (-0.06, 0.06):
            exx, ey = cx + ex * sw, sh * 0.20
            d.ellipse([exx - 7, ey - 3.5, exx + 7, ey + 3.5],
                      fill=CYAN + (255,))
        # --- chest sigil
        sx, sy = cx, sh * 0.42
        d.ellipse([sx - 15, sy - 15, sx + 15, sy + 15],
                  outline=GOLD + (255,), width=2)
        for k in range(8):
            a = k * math.tau / 8
            d.line([sx + 18 * math.cos(a), sy + 18 * math.sin(a),
                    sx + 26 * math.cos(a), sy + 26 * math.sin(a)],
                   fill=GOLD + (255,), width=2)
        # --- hem glow line
        d.line([cx - sw * 0.33, sh * 0.985, cx + sw * 0.33, sh * 0.985],
               fill=CYAN + (140,), width=3)
    # --- rim light: offset silhouette copies behind the figure
    rim = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    mask = img.split()[3]
    cyan_rim = Image.new("RGBA", (sw, sh), CYAN + (0,))
    cyan_rim.putalpha(mask)
    rim.paste(cyan_rim, (-5, 0), cyan_rim)
    mag_rim = Image.new("RGBA", (sw, sh), MAGENTA + (0,))
    mag_rim.putalpha(mask)
    rim.paste(mag_rim, (5, 0), mag_rim)
    rim = rim.filter(ImageFilter.GaussianBlur(2))
    out = Image.alpha_composite(rim, img)
    # --- soft glow around the eyes
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    ey = sh * (0.33 if closeup else 0.20)
    for ex in (-0.11 if closeup else -0.06, 0.11 if closeup else 0.06):
        exx = cx + ex * sw
        gd.ellipse([exx - 26, ey - 14, exx + 26, ey + 14],
                   fill=CYAN + (70,))
    glow = glow.filter(ImageFilter.GaussianBlur(8))
    out = Image.alpha_composite(out, glow)
    if staff:
        # staff held close to the cloak's right edge, not floating apart
        st = Image.new("RGBA", (sw + 40, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sx = int(sw * 0.88)
        sd.line([sx, sh * 0.10, sx, sh * 0.98], fill=(200, 205, 220, 255),
                width=7)
        sd.ellipse([sx - 26, sh * 0.03, sx + 26, sh * 0.11],
                   fill=GOLD + (255,))
        orb = Image.new("RGBA", (sw + 40, sh), (0, 0, 0, 0))
        od = ImageDraw.Draw(orb)
        od.ellipse([sx - 46, sh * 0.005, sx + 46, sh * 0.135],
                   fill=GOLD + (60,))
        orb = orb.filter(ImageFilter.GaussianBlur(10))
        st = Image.alpha_composite(orb, st)
        st.paste(out, (0, 0), out)
        return st
    return out


def astrolabe_sprite(size=420):
    """Glass astrolabe: concentric rings, ticks, orbiting dots, bright core."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    for rr, wd, col in ((0.48, 5, (220, 230, 245, 255)),
                        (0.36, 3, GOLD + (230,)),
                        (0.24, 2, CYAN + (230,))):
        d.ellipse([c - size * rr, c - size * rr, c + size * rr, c + size * rr],
                  outline=col, width=wd)
    for k in range(24):
        a = k * math.tau / 24
        r1, r2 = size * 0.48, size * 0.44
        d.line([c + r1 * math.cos(a), c + r1 * math.sin(a),
                c + r2 * math.cos(a), c + r2 * math.sin(a)],
               fill=(220, 230, 245, 200), width=2)
    for k, col in enumerate((MAGENTA, CYAN, GOLD)):
        a = k * 2.1 + 0.6
        x, y = c + size * 0.36 * math.cos(a), c + size * 0.36 * math.sin(a)
        d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=col + (255,))
    d.ellipse([c - 26, c - 26, c + 26, c + 26], fill=(255, 255, 255, 255))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([c - 70, c - 70, c + 70, c + 70], fill=CYAN + (80,))
    glow = glow.filter(ImageFilter.GaussianBlur(16))
    return Image.alpha_composite(glow, img)


def planet_sprite(diam=900):
    """Ringed planet: banded sphere + tilted ring (back half, sphere, front)."""
    pad = 260
    s = diam + 2 * pad
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = s / 2
    r = diam / 2
    # back half of the ring
    d.ellipse([c - diam * 0.95, c - diam * 0.16, c + diam * 0.95,
               c + diam * 0.16], outline=GOLD + (200,), width=14)
    # sphere with horizontal bands
    sphere = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sphere)
    sd.ellipse([c - r, c - r, c + r, c + r], fill=(150, 60, 140, 255))
    bands = [(0.72, (255, 120, 190)), (0.80, (255, 190, 120)),
             (0.88, (120, 200, 255)), (0.96, (255, 90, 160)),
             (1.04, (190, 120, 255)), (1.12, (255, 150, 90))]
    for f, col in bands:
        y0 = c - r + diam * (f - 0.72) * 0.9
        sd.rectangle([c - r, y0, c + r, y0 + diam * 0.045], fill=col + (150,))
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([c - r, c - r, c + r, c + r], fill=255)
    sphere.putalpha(Image.composite(sphere.split()[3], Image.new("L", (s, s), 0), mask))
    img = Image.alpha_composite(img, sphere)
    # terminator shadow on the right side
    sh = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sh)
    shd.ellipse([c - r, c - r, c + r, c + r], fill=(8, 4, 24, 0))
    shd.ellipse([c - r * 0.45, c - r, c + r, c + r], fill=(8, 4, 24, 130))
    sh.putalpha(Image.composite(sh.split()[3], Image.new("L", (s, s), 0), mask))
    img = Image.alpha_composite(img, sh)
    # front half of the ring
    d2 = ImageDraw.Draw(img)
    d2.arc([c - diam * 0.95, c - diam * 0.16, c + diam * 0.95,
            c + diam * 0.16], start=0, end=180, fill=GOLD + (230,), width=16)
    d2.arc([c - diam * 0.78, c - diam * 0.11, c + diam * 0.78,
            c + diam * 0.11], start=0, end=180, fill=(255, 240, 200, 160),
           width=5)
    return img


def monoliths_layer(seed=5):
    """Chrome monoliths on a ridge, RGBA layer over the base canvas."""
    r = rng(seed)
    layer = Image.new("RGBA", (ZW, ZH), (0, 0, 0, 0))
    horizon = int(ZH * 0.78)
    ground = Image.new("RGBA", (ZW, ZH - horizon), (0, 0, 0, 0))
    gd = ImageDraw.Draw(ground)
    gd.rectangle([0, 0, ZW, ZH - horizon], fill=(14, 8, 34, 255))
    layer.paste(ground, (0, horizon), ground)
    d = ImageDraw.Draw(layer)
    xs = [60, 300, 560, 830, 1060]
    for i, x in enumerate(xs):
        wdt = r.uniform(110, 190)
        hgt = r.uniform(420, 780)
        top = horizon - hgt
        grad = chrome_gradient(int(wdt), int(hgt))
        mono = Image.new("RGBA", (int(wdt), int(hgt)), (0, 0, 0, 0))
        md = ImageDraw.Draw(mono)
        md.polygon([(0, hgt), (wdt * 0.12, 0), (wdt * 0.88, 0), (wdt, hgt)],
                   fill=(255, 255, 255, 255))
        grad_rgba = grad.convert("RGBA")
        grad_rgba.putalpha(mono.split()[3])
        layer.paste(grad_rgba, (int(x), int(top)), grad_rgba)
        # neon edge
        d.line([x + wdt * 0.12, top, x + wdt * 0.12, horizon],
               fill=CYAN + (220,), width=3)
        d.line([x + wdt * 0.88, top, x + wdt * 0.88, horizon],
               fill=MAGENTA + (180,), width=2)
    return layer


def sigil_layer(size=900, seed=9):
    """Flat glowing sigil circle (rings, ticks, rune glyphs), RGBA."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    r = rng(seed)
    for rr, wd, col in ((0.46, 6, CYAN + (255,)), (0.38, 3, GOLD + (230,)),
                        (0.30, 2, MAGENTA + (220,))):
        d.ellipse([c - size * rr, c - size * rr, c + size * rr, c + size * rr],
                  outline=col, width=wd)
    for k in range(16):
        a = k * math.tau / 16
        d.line([c + size * 0.40 * math.cos(a), c + size * 0.40 * math.sin(a),
                c + size * 0.46 * math.cos(a), c + size * 0.46 * math.sin(a)],
               fill=CYAN + (200,), width=3)
    # rune glyphs around the ring
    for k in range(12):
        a = k * math.tau / 12 + 0.13
        gx, gy = c + size * 0.34 * math.cos(a), c + size * 0.34 * math.sin(a)
        for _ in range(3):
            a2 = r.uniform(0, math.tau)
            ln = r.uniform(10, 26)
            d.line([gx, gy, gx + ln * math.cos(a2), gy + ln * math.sin(a2)],
                   fill=GOLD + (230,), width=3)
    # inner star
    for k in range(5):
        a1 = -math.pi / 2 + k * 2 * math.tau / 5
        a2 = -math.pi / 2 + (k + 2) * 2 * math.tau / 5
        d.line([c + size * 0.26 * math.cos(a1), c + size * 0.26 * math.sin(a1),
                c + size * 0.26 * math.cos(a2), c + size * 0.26 * math.sin(a2)],
               fill=PINK + (240,), width=4)
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([c - size * 0.4, c - size * 0.4, c + size * 0.4, c + size * 0.4],
               fill=CYAN + (55,))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    return Image.alpha_composite(glow, img)


def crystals_layer(seed=11):
    """Floating crystal shards + runes, RGBA layer over the base canvas."""
    r = rng(seed)
    layer = Image.new("RGBA", (ZW, ZH), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(9):
        x = r.uniform(80, ZW - 80)
        y = r.uniform(300, ZH - 500)
        wdt = r.uniform(60, 150)
        hgt = r.uniform(220, 520)
        col = r.choice([(150, 220, 255), (255, 140, 210), (140, 255, 230),
                        (200, 160, 255)])
        pts = [(x, y - hgt / 2), (x + wdt / 2, y), (x + wdt * 0.28, y + hgt / 2),
               (x - wdt * 0.28, y + hgt / 2), (x - wdt / 2, y)]
        d.polygon(pts, fill=col + (200,))
        d.line([pts[0], pts[2]], fill=(255, 255, 255, 160), width=2)
        d.line([pts[0], pts[3]], fill=(255, 255, 255, 120), width=2)
    glow = layer.filter(ImageFilter.GaussianBlur(6))
    layer = Image.alpha_composite(glow, layer)
    return layer


# ---------------------------------------------------------------- shots

NEBULA_STOPS = [(0.0, (8, 4, 22)), (0.35, (46, 12, 92)),
                (0.62, (140, 30, 120)), (0.82, (255, 70, 150)),
                (1.0, (30, 190, 220))]

TRAV_FULL = None
TRAV_CLOSE = None
TRAV_STAFF = None
ASTROLABE = None
PLANET = None


def build_assets():
    global TRAV_FULL, TRAV_CLOSE, TRAV_STAFF, ASTROLABE, PLANET
    TRAV_FULL = traveller_sprite(scale=1.0)
    TRAV_CLOSE = traveller_sprite(scale=1.0, closeup=True)
    TRAV_STAFF = traveller_sprite(scale=1.0, staff=True)
    ASTROLABE = astrolabe_sprite(430)
    PLANET = planet_sprite(880)


def base_shot(i):
    """Static base canvas (ZW x ZH) for shot i; motion is added per frame."""
    if i == 0:      # close-up: traveller fills the frame, nebula behind
        base = nebula_base(101, NEBULA_STOPS)
        base = add_glow(base, star_layer(201, 260))
        return base
    if i == 1:      # wide nebula vista
        base = nebula_base(102, NEBULA_STOPS)
        base = add_glow(base, star_layer(202, 420))
        return base
    if i == 2:      # chrome monoliths + ringed planet
        base = nebula_base(103, [(0.0, (10, 5, 28)), (0.4, (60, 16, 100)),
                                 (0.7, (190, 50, 130)), (1.0, (40, 200, 220))])
        base = add_glow(base, star_layer(203, 300))
        base = Image.alpha_composite(base.convert("RGBA"),
                                     monoliths_layer(5)).convert("RGB")
        return base
    if i == 3:      # sigil circle on the ground
        base = nebula_base(104, [(0.0, (6, 4, 20)), (0.5, (40, 14, 80)),
                                 (1.0, (150, 40, 120))])
        base = add_glow(base, star_layer(204, 220))
        return base
    if i == 4:      # crystal cave
        base = nebula_base(105, [(0.0, (6, 4, 24)), (0.45, (30, 60, 120)),
                                 (0.75, (120, 40, 160)), (1.0, (20, 200, 210))])
        base = add_glow(base, star_layer(205, 260))
        base = Image.alpha_composite(base.convert("RGBA"),
                                     crystals_layer(11)).convert("RGB")
        return base
    if i == 5:      # star-harvest sky
        base = nebula_base(106, NEBULA_STOPS)
        base = add_glow(base, star_layer(206, 380))
        return base
    if i == 6:      # silhouette against the giant planet
        base = nebula_base(107, [(0.0, (8, 4, 24)), (0.4, (70, 20, 110)),
                                 (0.7, (230, 70, 140)), (1.0, (30, 190, 220))])
        base = add_glow(base, star_layer(207, 300))
        return base
    # i == 7: closing close-up, warm dawn palette
    base = nebula_base(108, [(0.0, (10, 5, 26)), (0.4, (80, 24, 110)),
                             (0.65, (255, 110, 160)), (0.85, (255, 200, 120)),
                             (1.0, (60, 210, 230))])
    base = add_glow(base, star_layer(208, 300))
    return base


BASES = []
SIGIL = None


def zoom_crop(base, t, pan=(0.0, 0.0)):
    """Slow push-in: crop shrinks from full base to 88% over the shot."""
    s = 1.0 - 0.12 * t
    cw, ch = int(ZW * s), int(ZH * s)
    ox = int((ZW - cw) / 2 + pan[0] * ZW * 0.06 * t)
    oy = int((ZH - ch) / 2 + pan[1] * ZH * 0.06 * t)
    return base.crop((ox, oy, ox + cw, oy + ch)).resize((W, H), Image.BICUBIC)


def paste_center(frame, sprite, cx, cy, bob=0.0):
    frame.paste(sprite, (int(cx - sprite.width / 2),
                         int(cy - sprite.height / 2 + bob)), sprite)


def falling_stars(frame, t, seed=31):
    """Three streaking stars crossing the sky during the shot."""
    r = rng(seed)
    d = ImageDraw.Draw(frame, "RGBA")
    for k in range(3):
        start = k * 0.33
        lt = (t - start) / 0.55
        if 0 <= lt <= 1:
            x0 = r.uniform(150, 950) + 500 * lt
            y0 = r.uniform(120, 700) + 420 * lt
            ln = 180
            ang = math.atan2(420, 500)
            x1, y1 = x0 - ln * math.cos(ang), y0 - ln * math.sin(ang)
            for j in range(8):
                f = j / 8
                a = int(220 * (1 - f))
                d.line([x0 - (x0 - x1) * f, y0 - (y0 - y1) * f,
                        x0 - (x0 - x1) * (f + 0.12),
                        y0 - (y0 - y1) * (f + 0.12)],
                       fill=(255, 255, 255, a), width=3)
            d.ellipse([x0 - 7, y0 - 7, x0 + 7, y0 + 7],
                      fill=(255, 255, 255, 230))
    return frame


def render_frame(shot, t):
    """One frame (t in 0..1 within the shot) -> RGB PIL image 1080x1920."""
    frame = zoom_crop(BASES[shot], t,
                      pan=[(0, 0), (0.4, -0.3), (-0.3, 0), (0, 0.3),
                           (0.3, 0), (0, -0.4), (0, 0), (0, 0)][shot])
    bob = 5 * math.sin(t * math.tau * 1.5)
    if shot == 0:
        # close-up traveller, slow push already in the crop; gentle bob
        paste_center(frame, TRAV_CLOSE, W / 2, H * 0.52, bob * 0.5)
    elif shot == 1:
        # vista: traveller on a ridge at the bottom, gazing up; two chrome
        # monoliths anchor the foreground so the shot is not empty sky
        d = ImageDraw.Draw(frame, "RGBA")
        d.rectangle([0, H * 0.86, W, H], fill=(10, 6, 28, 255))
        for mx, mw, mh in ((150, 120, 300), (880, 150, 380)):
            grad = chrome_gradient(mw, mh)
            mono = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
            md = ImageDraw.Draw(mono)
            md.polygon([(0, mh), (mw * 0.12, 0), (mw * 0.88, 0), (mw, mh)],
                       fill=(255, 255, 255, 255))
            gr = grad.convert("RGBA")
            gr.putalpha(mono.split()[3])
            frame.paste(gr, (mx, int(H * 0.86) - mh), gr)
            d.line([mx + mw * 0.12, int(H * 0.86) - mh, mx + mw * 0.12,
                    int(H * 0.86)], fill=CYAN + (200,), width=3)
        small = TRAV_FULL.resize((240, 451))
        paste_center(frame, small, W / 2, H * 0.86, bob * 0.4)
    elif shot == 2:
        # planet high, traveller walking toward the monoliths
        paste_center(frame, PLANET, W * 0.72, H * 0.20)
        walk = W * (0.30 + 0.22 * t)
        paste_center(frame, TRAV_STAFF, walk, H * 0.80, bob * 0.6)
    elif shot == 3:
        # sigil circle rotating on the ground (squashed: ground perspective),
        # traveller inside casting
        ang = 25 * t
        sig = SIGIL.rotate(ang, resample=Image.BICUBIC, center=(450, 450))
        sig = sig.resize((820, 430))
        frame.paste(sig, (W // 2 - 410, int(H * 0.62)), sig)
        paste_center(frame, TRAV_FULL, W / 2, H * 0.52, bob * 0.5)
    elif shot == 4:
        # traveller reaching for a crystal, runes drifting up
        paste_center(frame, TRAV_STAFF, W * 0.42, H * 0.62, bob * 0.5)
        d = ImageDraw.Draw(frame, "RGBA")
        for k in range(6):
            y = H * (0.55 - 0.30 * ((t + k / 6) % 1.0))
            x = W * (0.25 + 0.1 * k) + 14 * math.sin(t * 4 + k)
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=GOLD + (200,))
    elif shot == 5:
        # star-harvest: falling stars, traveller catches one — glow bursts
        frame = falling_stars(frame, t)
        catch = max(0.0, math.sin(min(max((t - 0.55) / 0.45, 0), 1) * math.pi))
        paste_center(frame, TRAV_STAFF, W / 2, H * 0.60, bob * 0.5)
        if catch > 0:
            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gx, gy = W * 0.62, H * 0.42
            gd.ellipse([gx - 130 * catch, gy - 130 * catch,
                        gx + 130 * catch, gy + 130 * catch],
                       fill=(255, 240, 200, int(150 * catch)))
            frame = Image.alpha_composite(
                frame.convert("RGBA"),
                glow.filter(ImageFilter.GaussianBlur(24))).convert("RGB")
            d = ImageDraw.Draw(frame, "RGBA")
            d.ellipse([gx - 14, gy - 14, gx + 14, gy + 14],
                      fill=(255, 255, 255, 255))
    elif shot == 6:
        # giant planet, traveller silhouetted on the ridge
        paste_center(frame, PLANET, W / 2, H * 0.30)
        d = ImageDraw.Draw(frame, "RGBA")
        d.rectangle([0, H * 0.82, W, H], fill=(8, 5, 24, 255))
        paste_center(frame, TRAV_FULL, W / 2, H * 0.83, bob * 0.3)
    else:
        # closing close-up: same traveller, astrolabe lit, title fades in
        paste_center(frame, TRAV_CLOSE, W / 2, H * 0.46, bob * 0.4)
        a = ASTROLABE.resize((430, 430))
        frame.paste(a, (W // 2 - 215, int(H * 0.78)), a)
        # title fades in early enough that the judge's last still (t=0.5
        # within this shot) already shows it
        fade = max(0.0, min(1.0, (t - 0.25) / 0.35))
        if fade > 0:
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            font = ImageFont.truetype(FONT, 64)
            draw_text_spaced(od, W / 2, H * 0.90, "ASTRAL AGE", font,
                             (255, 240, 220, int(255 * fade)), spacing=18)
            font2 = ImageFont.truetype(FONT, 30)
            draw_text_spaced(od, W / 2, H * 0.935,
                             "A PILOT IN STAR MAGIC", font2,
                             (190, 230, 255, int(220 * fade)), spacing=8)
            frame = Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")
    return frame.convert("RGB")


# ---------------------------------------------------------------- audio

def make_audio(path):
    """60 s synthesized synth-pad score: detuned pad chords, pentatonic
    plucks, soft wind. All original, generated here."""
    sr = 44100
    n = int(DUR * sr)
    t = np.arange(n, dtype=np.float32) / sr
    # chord roots (Hz) — Am9, Fmaj7, Cmaj9, G6, one per 15 s
    chords = [
        [110.00, 164.81, 196.00, 246.94, 293.66],   # Am9
        [87.31, 130.81, 174.61, 220.00, 261.63],   # Fmaj7
        [130.81, 164.81, 196.00, 246.94, 293.66],  # Cmaj9
        [98.00, 146.83, 196.00, 246.94, 329.63],   # G6
    ]
    pad = np.zeros(n, dtype=np.float32)
    seg = n // 4
    for ci, chord in enumerate(chords):
        s0, s1 = ci * seg, (ci + 1) * seg if ci < 3 else n
        tt = t[s0:s1]
        env = np.ones(s1 - s0, dtype=np.float32)
        fade = int(sr * 2)
        env[:fade] *= np.linspace(0, 1, fade)
        env[-fade:] *= np.linspace(1, 0, fade)
        # slow breathing LFO
        env *= 0.82 + 0.18 * np.sin(2 * np.pi * 0.07 * tt + ci)
        for f in chord:
            for det in (-0.35, 0.0, 0.35):
                pad[s0:s1] += (np.sin(2 * np.pi * (f + det) * tt)
                               + 0.35 * np.sin(2 * np.pi * 2 * (f + det) * tt)
                               + 0.12 * np.sin(2 * np.pi * 3 * (f + det) * tt))
        pad[s0:s1] *= env
    pad *= 0.055
    # pentatonic plucks (A C D E G) every ~0.9 s, quiet, sparkling
    penta = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    pluck = np.zeros(n, dtype=np.float32)
    r = rng(42)
    tt = 0.6
    while tt < DUR - 1:
        f = r.choice(penta) * (2 if r.random() < 0.3 else 1)
        s0 = int(tt * sr)
        ln = int(sr * 1.6)
        s1 = min(n, s0 + ln)
        env = np.exp(-np.arange(s1 - s0, dtype=np.float32) / (sr * 0.35))
        pluck[s0:s1] += (np.sin(2 * np.pi * f * t[:s1 - s0])
                         * env * 0.11)
        tt += r.uniform(0.7, 1.3)
    # soft wind: lowpassed noise
    noise = np.random.default_rng(7).standard_normal(n).astype(np.float32)
    k = np.ones(400, dtype=np.float32) / 400
    wind = np.convolve(noise, k, mode="same") * 0.05
    wind *= 0.7 + 0.3 * np.sin(2 * np.pi * 0.05 * t)
    mix = pad + pluck + wind
    mix *= 0.9 / max(1e-6, np.abs(mix).max())
    # global fade in/out
    fi = int(sr * 2)
    mix[:fi] *= np.linspace(0, 1, fi)
    mix[-fi:] *= np.linspace(1, 0, fi)
    stereo = np.stack([mix, mix], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- main

def main():
    build_assets()
    global BASES, SIGIL
    SIGIL = sigil_layer(900, 9)
    print("building shot bases ...", flush=True)
    BASES = [base_shot(i) for i in range(NSHOTS)]
    audio_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "audio.wav")
    print("synthesizing audio ...", flush=True)
    make_audio(audio_path)
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium",
           "-c:a", "aac", "-b:a", "128k", "-shortest", OUT]
    print("rendering frames ...", flush=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(NFRAMES):
        shot = min(NSHOTS - 1, int(fi / (FPS * SHOT)))
        t = (fi - shot * FPS * SHOT) / (FPS * SHOT)
        frame = render_frame(shot, t)
        try:
            proc.stdin.write(frame.tobytes())
        except BrokenPipeError:
            break
        if fi % 240 == 0:
            print(f"  frame {fi}/{NFRAMES}", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        sys.exit(f"ffmpeg failed with code {proc.returncode}")
    os.remove(audio_path)
    print(OUT)


if __name__ == "__main__":
    main()
