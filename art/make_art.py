#!/usr/bin/env python3
"""Draw every image for the Reef Tank screensaver and write channel/data/tank.json.

Run from anywhere:  python3 art/make_art.py

Everything is drawn from code with fixed seeds, so a run always gives the same tank.
Colors, sizes and placements were tuned by eye against the preview renders.
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_DIR = os.path.join(ROOT, "channel", "images")
DATA_DIR = os.path.join(ROOT, "channel", "data")

SCREEN_W, SCREEN_H = 1920, 1080
DRIFT_X, DRIFT_Y = 48, 24                  # burn-in guard: the whole tank wanders this far
TW, TH = SCREEN_W + DRIFT_X, SCREEN_H + DRIFT_Y


# ---------------------------------------------------------------- helpers

def fbm(w, h, cell, octaves=4, seed=0):
    """Smooth value noise scaled to 0..1, about `cell` px per bump at the first octave."""
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        c = cell / (2 ** o)
        gw, gh = max(2, int(w / c) + 2), max(2, int(h / c) + 2)
        grid = Image.fromarray(r.random((gh, gw)).astype(np.float32))
        out += amp * np.asarray(grid.resize((w, h), Image.BICUBIC), np.float32)
        total += amp
        amp *= 0.5
    out /= total
    lo, hi = out.min(), out.max()
    return (out - lo) / (hi - lo + 1e-6)


def to_img(rgb, a):
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(a, 0, 1) * 255]).astype(np.uint8)
    return Image.fromarray(out)


def arr(c):
    return np.array(c, np.float32)


def mix(a, b, t):
    t = np.asarray(t, np.float32)
    if t.ndim:
        t = t[..., None]
    return a * (1 - t) + arr(b) * t if not isinstance(b, np.ndarray) else a * (1 - t) + b * t


def inside(d, r, soft):
    """1 where d < r, fading to 0 over `soft`."""
    return np.clip((r - d) / soft + 0.5, 0, 1)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def paste(canvas, img, x, y):
    """alpha_composite that tolerates sprites hanging off the canvas edge."""
    x, y = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x), max(0, -y)
    ex, ey = min(img.width, canvas.width - x), min(img.height, canvas.height - y)
    if ex <= sx0 or ey <= sy0:
        return
    canvas.alpha_composite(img.crop((sx0, sy0, ex, ey)), dest=(x + sx0, y + sy0))


def mask_ops(mask, px, grow):
    k = max(3, int(round(px)) * 2 + 1)
    img = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8))
    f = ImageFilter.MaxFilter(k) if grow else ImageFilter.MinFilter(k)
    return np.asarray(img.filter(f), np.float32) / 255


def poly_mask(w, h, pts):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).polygon([(float(x), float(y)) for x, y in pts], fill=255)
    return np.asarray(m, np.float32) / 255


def bez(p0, p1, p2, n=20):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2 = arr(p0), arr(p1), arr(p2)
    return list(map(tuple, (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2))


def save(img, name, **kw):
    path = os.path.join(IMG_DIR, name)
    if name.endswith(".jpg"):
        img.convert("RGB").save(path, quality=90, optimize=True, progressive=False)
    else:
        img.save(path, optimize=True, **kw)
    return path


def crop_alpha(img, pad=2):
    x0, y0, x1, y1 = img.getchannel("A").getbbox()
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(img.width, x1 + pad), min(img.height, y1 + pad)
    return img.crop((x0, y0, x1, y1)), x0, y0


# ---------------------------------------------------------------- water

WATER_STOPS = [(0.0, (92, 204, 224)), (0.33, (32, 132, 182)), (0.72, (12, 66, 118)), (1.0, (6, 38, 78))]


def water_rgb(t):
    t = np.clip(t, 0, 1)
    out = np.zeros(t.shape + (3,), np.float32)
    for (t0, c0), (t1, c1) in zip(WATER_STOPS, WATER_STOPS[1:]):
        m = (t >= t0) & (t <= t1)
        k = ((t - t0) / (t1 - t0))[m][:, None]
        out[m] = arr(c0) * (1 - k) + arr(c1) * k
    return out


def silhouette(base, seed):
    r = np.random.default_rng(seed)
    img = Image.new("L", (TW, TH), 0)
    d = ImageDraw.Draw(img)
    xs = np.arange(0, TW + 8, 8, dtype=np.float32)
    y = np.full(xs.shape, float(base))
    for amp, wl in [(70, 900), (40, 380), (18, 150)]:
        y -= amp * (0.5 + 0.5 * np.sin(xs / wl * 2 * np.pi + r.random() * 6.3))
    d.polygon(list(zip(xs.tolist(), y.tolist())) + [(TW, TH), (0, TH)], fill=255)
    for _ in range(70):                       # coral heads along the ridge
        x = r.uniform(0, TW)
        rr = r.uniform(12, 46)
        yy = y[min(len(y) - 1, int(x / 8))]
        d.ellipse([x - rr, yy - rr * 0.8, x + rr, yy + rr * 0.8], fill=255)
    for _ in range(30):                       # distant branching tufts
        x = r.uniform(0, TW)
        yy = y[min(len(y) - 1, int(x / 8))]
        for _k in range(5):
            a = math.pi / 2 + r.uniform(-0.7, 0.7)
            ln = r.uniform(25, 60)
            d.line([x, yy, x + math.cos(a) * ln, yy - math.sin(a) * ln], fill=255, width=int(r.uniform(4, 8)))
    img = img.filter(ImageFilter.GaussianBlur(1.6))
    return np.asarray(img, np.float32) / 255


def make_bg_far():
    ys = (np.arange(TH, dtype=np.float32) / TH)[:, None]
    rgb = water_rgb(np.broadcast_to(ys, (TH, TW)).copy())
    n = fbm(TW, TH, 260, 3, seed=1)
    rgb *= (0.94 + 0.12 * n)[..., None]
    xs = np.arange(TW, dtype=np.float32)[None, :]
    surface = np.exp(-ys / 0.05) * (0.75 + 0.25 * np.sin(xs / 41.0 + 4 * n[:1]))
    rgb += (surface * 34)[..., None]
    for base, k, seed, col in [(770, 0.17, 11, (72, 98, 134)), (860, 0.32, 12, (58, 80, 112))]:
        m = silhouette(base, seed)
        tex = fbm(TW, TH, 40, 3, seed + 100)
        reef = arr(col) * (0.8 + 0.4 * tex[..., None])
        rgb = rgb * (1 - m[..., None]) + (rgb * (1 - k) + reef * k) * m[..., None]
    return to_img(rgb, np.ones((TH, TW)))


# ---------------------------------------------------------------- sand and rock

SAND_TOP = 985


def make_sand():
    xs = np.arange(TW, dtype=np.float32)[None, :]
    ys = np.arange(TH, dtype=np.float32)[:, None]
    top = SAND_TOP + 10 * np.sin(xs / 210.0) + 6 * np.sin(xs / 67.0 + 1.3)
    a = np.clip((ys - top) / 6.0, 0, 1)
    n = fbm(TW, TH, 30, 4, seed=3)
    ripple = np.sin(xs * 0.05 + n * 9 + ys * 0.03)
    depth = np.clip((ys - top) / (TH - top + 1), 0, 1)
    rgb = arr((214, 196, 150)) * (0.80 + 0.08 * ripple[..., None] + 0.16 * n[..., None])
    k = (0.5 * (1 - depth))[..., None]
    rgb = rgb * (1 - k) + arr((40, 100, 140)) * k
    img = to_img(rgb, a)
    d = ImageDraw.Draw(img)
    r = np.random.default_rng(31)
    for _ in range(260):                      # pebbles and shell bits
        x = r.uniform(0, TW)
        y = r.uniform(SAND_TOP + 20, TH)
        s = r.uniform(1.5, 4.5)
        c = tuple(int(v) for v in r.choice([(236, 226, 200), (150, 140, 120), (200, 170, 150)])) + (200,)
        d.ellipse([x - s, y - s * 0.6, x + s, y + s * 0.6], fill=c)
    return img


def rock(x0, x1, top, bottom, seed):
    """A live-rock mound. Returns (RGBA image the size of the tank, mask array)."""
    r = np.random.default_rng(seed)
    m = Image.new("L", (TW, TH), 0)
    d = ImageDraw.Draw(m)
    xs = np.linspace(x0, x1, 120)
    c, half = (x0 + x1) / 2, (x1 - x0) / 2
    bump = fbm(120, 1, 18, 3, seed)[0]
    prof = np.clip(1 - ((xs - c) / half) ** 2, 0, 1) ** 0.6 * (0.82 + 0.36 * bump)
    ys = bottom - (bottom - top) * prof
    d.polygon(list(zip(xs.tolist(), ys.tolist())) + [(x1, TH), (x0, TH)], fill=255)
    for _ in range(26):                       # lumps on the outline
        i = int(r.integers(5, 115))
        rr = r.uniform(18, 52)
        d.ellipse([xs[i] - rr, ys[i] - rr * 0.7, xs[i] + rr, ys[i] + rr * 0.9], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(1.2))
    mask = np.asarray(m, np.float32) / 255

    tex = fbm(TW, TH, 14, 4, seed + 1)
    t2 = fbm(TW, TH, 34, 3, seed + 2)
    t3 = fbm(TW, TH, 45, 3, seed + 3)
    rgb = arr((112, 94, 106)) * (0.72 + 0.6 * tex[..., None])
    rgb = mix(rgb, (198, 98, 152), smooth(0.64, 0.76, t2) * 0.7)     # coralline algae
    rgb = mix(rgb, (84, 124, 88), smooth(0.66, 0.8, t3) * 0.8)        # green turf
    rgb = mix(rgb, (30, 24, 34), smooth(0.3, 0.12, tex) * 0.7)        # crevices
    b = np.asarray(m.filter(ImageFilter.GaussianBlur(16)), np.float32) / 255
    gy, gx = np.gradient(b)
    light = 1.0 + np.clip(-gy * 14 - gx * 5, -0.35, 0.45)
    yy = np.arange(TH, dtype=np.float32)[:, None]
    ao = 1 - 0.42 * np.clip((yy - top) / (bottom - top), 0, 1)
    rgb *= (light * ao)[..., None]
    # sit it in the sand: depth haze toward the water color
    rgb = mix(rgb, (24, 84, 128), 0.12)
    return to_img(rgb, mask), mask


# ---------------------------------------------------------------- corals

def grow(segs, x, y, ang, length, width, depth, r, spread, shrink, kids, wob=0.12, level=0):
    n = 4
    for i in range(n):
        ang += r.normal(0, wob)
        nx = x + math.cos(ang) * length / n
        ny = y - math.sin(ang) * length / n
        segs.append((x, y, nx, ny, width * (1 - 0.22 * i / n), level))
        x, y = nx, ny
    if depth == 0:
        return
    for _ in range(int(r.integers(kids[0], kids[1] + 1))):
        grow(segs, x, y, ang + r.uniform(-spread, spread), length * r.uniform(shrink - 0.1, shrink + 0.05),
             width * 0.72, depth - 1, r, spread, shrink, kids, wob, level + 1)


def render_segs(segs, base, tip, S=2, alpha=255, shadow=0.55, tips=True):
    lv = max(s[5] for s in segs) or 1
    xs = [v for s in segs for v in (s[0], s[2])]
    ys = [v for s in segs for v in (s[1], s[3])]
    pad = max(s[4] for s in segs) + 6
    ox, oy = min(xs) - pad, min(ys) - pad
    w, h = int(max(xs) + pad - ox) + 1, int(max(ys) + pad - oy) + 1
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cols = []
    for s in segs:
        t = s[5] / lv
        cols.append(tuple(int(base[i] * (1 - t) + tip[i] * t) for i in range(3)))
    for pass_ in ("shadow", "body", "hi"):
        for s, c in zip(segs, cols):
            x0, y0, x1, y1, wd, _ = s
            P = [(x0 - ox) * S, (y0 - oy) * S, (x1 - ox) * S, (y1 - oy) * S]
            if pass_ == "shadow":
                cc, ww, off = tuple(int(v * shadow) for v in c), wd + 1.6, (0.6, 0.8)
            elif pass_ == "body":
                cc, ww, off = c, wd, (0, 0)
            else:
                cc, ww, off = tuple(min(255, int(v * 1.25 + 25)) for v in c), wd * 0.33, (-wd * 0.18, -wd * 0.2)
            P = [P[0] + off[0] * S, P[1] + off[1] * S, P[2] + off[0] * S, P[3] + off[1] * S]
            rad = ww * S / 2
            d.line(P, fill=cc + (alpha,), width=max(1, int(ww * S)))
            d.ellipse([P[2] - rad, P[3] - rad, P[2] + rad, P[3] + rad], fill=cc + (alpha,))
            d.ellipse([P[0] - rad, P[1] - rad, P[0] + rad, P[1] + rad], fill=cc + (alpha,))
    if tips:
        lit = tuple(min(255, int(v * 1.1 + 40)) for v in tip)
        for s in segs:
            if s[5] == lv:
                rad = s[4] * S * 0.45
                d.ellipse([(s[2] - ox) * S - rad, (s[3] - oy) * S - rad, (s[2] - ox) * S + rad, (s[3] - oy) * S + rad],
                          fill=lit + (alpha,))
    return img.resize((w, h), Image.LANCZOS), ox, oy


def branching(canvas, x, y, seed, base, tip, trunks=5, length=80, width=13, depth=3, spread=0.6, shrink=0.74,
              kids=(1, 3), fan=1.1, wob=0.12, alpha=255, shadow=0.55):
    r = np.random.default_rng(seed)
    segs = []
    for a in np.linspace(math.pi / 2 - fan, math.pi / 2 + fan, trunks):
        grow(segs, x + r.uniform(-8, 8), y, a + r.uniform(-0.15, 0.15), length * r.uniform(0.8, 1.15), width, depth,
             r, spread, shrink, kids, wob)
    img, ox, oy = render_segs(segs, base, tip, alpha=alpha, shadow=shadow)
    paste(canvas, img, ox, oy)


def sea_fan(canvas, x, y, seed, col, height=240, alpha=235):
    r = np.random.default_rng(seed)
    segs = []
    for a in np.linspace(math.pi / 2 - 0.55, math.pi / 2 + 0.55, 4):
        grow(segs, x, y, a, height * 0.28, 6.5, 6, r, 0.42, 0.8, (2, 2), wob=0.08)
    dark = tuple(int(v * 0.7) for v in col)
    img, ox, oy = render_segs(segs, dark, col, alpha=alpha, shadow=0.6, tips=False)
    paste(canvas, img, ox, oy)


def brain_coral(canvas, cx, base, rx, ry, seed, col=(178, 166, 94), groove=(96, 84, 46)):
    w, h = int(rx * 2) + 4, int(ry) + 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / rx
    ny = (h - 2 - yy) / ry
    rr = nx ** 2 + ny ** 2
    field = fbm(w, h, 34, 2, seed)
    g = np.abs(np.sin(field * 30))
    tone = smooth(0.12, 0.38, g)
    nz = np.sqrt(np.clip(1 - rr, 0, 1))
    shade = 0.55 + 0.55 * np.clip(-0.25 * nx + 0.75 * ny + 0.6 * nz, 0, 1)
    rgb = (arr(groove) * (1 - tone[..., None]) + arr(col) * tone[..., None]) * shade[..., None]
    a = inside(np.sqrt(rr), 1.0, 0.04) * (ny > -0.02)
    paste(canvas, to_img(rgb, a), cx - w / 2, base - h)


def tube_sponges(canvas, x, base, seed, col=(246, 178, 40)):
    r = np.random.default_rng(seed)
    for i in range(5):
        tw = r.uniform(34, 52)
        th = r.uniform(110, 210)
        tx = x + (i - 2) * 38 + r.uniform(-8, 8)
        lean = r.uniform(-0.15, 0.15)
        w, h = int(tw + abs(lean) * th + 10), int(th + 14)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cxl = w / 2 + lean * (yy - h)
        u = (xx - cxl) / (tw / 2)
        shade = 0.55 + 0.6 * np.sqrt(np.clip(1 - u ** 2, 0, 1)) - 0.12 * u
        tex = fbm(w, h, 8, 2, seed + i)
        rgb = arr(col) * (shade * (0.85 + 0.25 * tex))[..., None]
        a = inside(np.abs(u), 1.0, 0.08) * (yy > 8)
        img = to_img(rgb, a)
        d = ImageDraw.Draw(img)
        topx = w / 2 + lean * (8 - h)
        d.ellipse([topx - tw / 2, 2, topx + tw / 2, 18], fill=tuple(int(v * 0.95) for v in col) + (255,))
        d.ellipse([topx - tw / 2 + 6, 5, topx + tw / 2 - 6, 15], fill=(70, 34, 10, 255))
        paste(canvas, img, tx - w / 2, base - h)


def table_coral(canvas, cx, y, seed, col=(146, 162, 108)):
    r = np.random.default_rng(seed)
    for k, (rx, ry, dy) in enumerate([(130, 26, 0), (100, 20, -34), (66, 15, -62)]):
        w, h = int(rx * 2) + 6, int(ry * 2 + 30)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx, ny = (xx - w / 2) / rx, (yy - ry - 4) / ry
        rr = nx ** 2 + ny ** 2
        ridges = 0.85 + 0.15 * np.sin(np.arctan2(ny, nx) * 40 + fbm(w, h, 20, 2, seed + k) * 6)
        shade = (0.75 + 0.35 * np.clip(-ny, -1, 1)) * ridges
        rgb = arr(col) * shade[..., None]
        a = inside(np.sqrt(rr), 1, 0.05)
        stalk = (np.abs(xx - w / 2) < 14) & (yy > ry + 4)
        rgb[stalk] = arr(col) * 0.55
        a = np.maximum(a, stalk.astype(np.float32))
        paste(canvas, to_img(rgb, a), cx - w / 2 + r.uniform(-10, 10), y + dy - ry - 4)


def zoanthids(canvas, mask, seed, n=14, region=None):
    r = np.random.default_rng(seed)
    d = ImageDraw.Draw(canvas)
    ys, xs = np.nonzero(mask > 0.9)
    if region:
        keep = (xs >= region[0]) & (xs <= region[2]) & (ys >= region[1]) & (ys <= region[3])
        ys, xs = ys[keep], xs[keep]
    palette = [((70, 214, 118), (210, 255, 120)), ((50, 196, 226), (200, 250, 255)), ((246, 136, 56), (255, 230, 120)),
               ((210, 80, 200), (255, 190, 250))]
    for _ in range(n):
        i = int(r.integers(len(xs)))
        cx, cy = xs[i], ys[i]
        ring, mid = palette[int(r.integers(len(palette)))]
        for _k in range(int(r.integers(8, 20))):
            x = cx + r.normal(0, 14)
            y = cy + r.normal(0, 7)
            if mask[int(np.clip(y, 0, TH - 1)), int(np.clip(x, 0, TW - 1))] < 0.9:
                continue
            s = r.uniform(3.5, 6.5)
            d.ellipse([x - s, y - s * 0.8, x + s, y + s * 0.8], fill=ring + (255,))
            d.ellipse([x - s * 0.45, y - s * 0.35, x + s * 0.45, y + s * 0.35], fill=mid + (255,))


# ---------------------------------------------------------------- sway sprites

def anemone(seed):
    S, w, h = 3, 300, 220
    r = np.random.default_rng(seed)
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, by = w * S / 2, h * S
    d.ellipse([cx - 44 * S, by - 40 * S, cx + 44 * S, by + 14 * S], fill=(110, 64, 76, 255))
    tent = []
    for _ in range(130):
        a = r.uniform(-1.4, 1.4)
        rad = r.uniform(0, 58) * S
        sx, sy = cx + math.sin(a) * rad * 0.8, by - 34 * S - r.uniform(-8, 8) * S
        ln = r.uniform(70, 125) * S
        ex = sx + math.sin(a) * ln * 0.9 + r.uniform(-20, 20) * S
        ey = sy - math.cos(a) * ln * 0.75 - r.uniform(0, 25) * S
        ctl = ((sx + ex) / 2 + r.uniform(-30, 30) * S, (sy + ey) / 2 - r.uniform(0, 30) * S)
        tent.append((r.uniform(0, 1), (sx, sy), ctl, (ex, ey)))
    tent.sort(key=lambda t: t[0])
    for depth, p0, p1, p2 in tent:
        k = 0.62 + 0.38 * depth
        body = (int(214 * k), int(108 * k), int(158 * k))
        tipc = (int(min(255, 255 * k + 20)), int(196 * k + 20), int(222 * k + 20))
        pts = bez(p0, p1, p2, 26)
        for i, (x, y) in enumerate(pts):
            t = i / (len(pts) - 1)
            rr = (6.2 - 2.6 * t) * S
            c = tuple(int(body[j] * (1 - t * 0.5) + tipc[j] * t * 0.5) for j in range(3))
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=c + (255,))
        x, y = pts[-1]
        rr = 5.6 * S
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=tipc + (255,))
    return img.resize((w, h), Image.LANCZOS)


def sea_whips(seed):
    S, w, h = 3, 220, 440
    r = np.random.default_rng(seed)
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bx, by = w * S / 2, h * S - 4 * S
    for i in range(8):
        lean = (i - 3.5) * 0.11 + r.uniform(-0.06, 0.06)
        ln = r.uniform(250, 420) * S
        p2 = (bx + math.sin(lean) * ln, by - math.cos(lean) * ln)
        p1 = (bx + math.sin(lean) * ln * 0.3 + r.uniform(-30, 30) * S, by - ln * 0.55)
        pts = bez((bx + r.uniform(-10, 10) * S, by), p1, p2, 60)
        k = r.uniform(0.75, 1.05)
        col = (int(250 * k), int(158 * k), int(44 * k))
        for j, (x, y) in enumerate(pts):
            t = j / (len(pts) - 1)
            rr = (7.5 - 3.5 * t) * S
            d.ellipse([x - rr - S, y - rr, x + rr - S, y + rr], fill=tuple(int(v * 0.6) for v in col) + (255,))
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col + (255,))
        for j in range(0, len(pts), 3):                  # polyps
            x, y = pts[j]
            d.ellipse([x - 2 * S, y - 2 * S, x + 2 * S, y + 2 * S], fill=(255, 236, 170, 255))
    return img.resize((w, h), Image.LANCZOS)


def toadstool(seed):
    S, w, h = 3, 250, 170
    r = np.random.default_rng(seed)
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, by = w * S / 2, h * S
    d.polygon([(cx - 34 * S, by), (cx + 34 * S, by), (cx + 22 * S, by - 80 * S), (cx - 26 * S, by - 80 * S)],
              fill=(206, 196, 160, 255))
    d.ellipse([cx - 118 * S, by - 130 * S, cx + 118 * S, by - 62 * S], fill=(128, 136, 88, 255))
    d.ellipse([cx - 112 * S, by - 140 * S, cx + 112 * S, by - 74 * S], fill=(176, 182, 120, 255))
    for _ in range(900):                                 # polyp fuzz on the cap
        a = r.uniform(0, 2 * math.pi)
        rr = math.sqrt(r.uniform(0, 1))
        x = cx + math.cos(a) * rr * 108 * S
        y = by - 107 * S + math.sin(a) * rr * 30 * S
        ln = r.uniform(4, 10) * S
        c = (int(r.uniform(200, 240)), int(r.uniform(214, 250)), int(r.uniform(160, 200)), 255)
        d.line([x, y, x + r.uniform(-2, 2) * S, y - ln], fill=c, width=int(1.6 * S))
    return img.resize((w, h), Image.LANCZOS)


# ---------------------------------------------------------------- fish

def draw_fish(sp, frame):
    S = 4
    w, h = sp["w"] * S, sp["h"] * S
    xp, xn = sp["ped"] * w, 0.985 * w
    yc = 0.5 * h
    ped = sp["pedh"] * h
    dt, db = sp["dt"] * h, sp["db"] * h
    a, b = sp["shape"]
    U = np.linspace(0, 1, 240)
    f = U ** a * (1 - U) ** b
    f /= f.max()
    taper = ped * (1 - U) ** 1.2
    top = taper * (1 - f) + dt * f
    bot = taper * (1 - f) + db * f
    X = xp + U * (xn - xp)
    body = [(x, yc - t) for x, t in zip(X, top)] + [(x, yc + t) for x, t in zip(X[::-1], bot[::-1])]

    # tail; frame 1 is the tail turned partly away (shorter) and tilted, which reads as a flick
    tl = (xp - 0.012 * w) * (1.0 if frame == 0 else 0.7)
    th = sp["tailh"] * h
    rx = xp + 0.05 * w
    tip_t, tip_b = (xp - tl, yc - th), (xp - tl, yc + th)
    if sp["fork"] >= 0:
        notch = (xp - tl * (1 - sp["fork"]), yc)
        tail = (bez((rx, yc - ped * 0.9), (xp - tl * 0.45, yc - th * 0.45), tip_t)
                + bez(tip_t, (notch[0] - tl * 0.08, yc - th * 0.4), notch)
                + bez(notch, (notch[0] - tl * 0.08, yc + th * 0.4), tip_b)
                + bez(tip_b, (xp - tl * 0.45, yc + th * 0.45), (rx, yc + ped * 0.9)))
    else:
        tail = [(rx, yc - ped * 0.9)]
        for g in np.linspace(-1, 1, 30):
            tail.append((xp - tl * (0.72 + 0.28 * math.cos(g * 1.3)), yc + th * g))
        tail.append((rx, yc + ped * 0.9))
    ang = math.radians(-9 if frame == 1 else 4)
    ca, sa = math.cos(ang), math.sin(ang)
    tail = [(xp + (x - xp) * ca - (y - yc) * sa, yc + (x - xp) * sa + (y - yc) * ca) for x, y in tail]

    def fin(u0, u1, height, side, shape, sweep):
        v = np.linspace(0, 1, 60)
        u = u0 + (u1 - u0) * v
        x = np.interp(u, U, X)
        edge = np.interp(u, U, top if side < 0 else bot)
        g = v ** shape[0] * (1 - v) ** shape[1]
        g /= g.max()
        outer = [(xx - sweep * height * gg, yc + side * (e + height * gg)) for xx, e, gg in zip(x, edge, g)]
        base = [(xx, yc + side * (e - 2 * S)) for xx, e in zip(x[::-1], edge[::-1])]
        return outer + base

    d0, d1, dh = sp["dorsal"]
    a0, a1, ah = sp["anal"]
    m_body = poly_mask(w, h, body)
    m_tail = poly_mask(w, h, tail)
    m_dors = poly_mask(w, h, fin(d0, d1, dh * h, -1, sp.get("dshape", (1.0, 0.7)), 0.4))
    m_anal = poly_mask(w, h, fin(a0, a1, ah * h, 1, sp.get("ashape", (1.0, 0.6)), 0.4))
    pu = 0.66
    pcx, pcy = np.interp(pu, U, X), yc + 0.2 * db
    pts = []
    for t in np.linspace(0, 2 * math.pi, 40):
        ex, ey = 0.11 * w * math.cos(t), 0.045 * h * math.sin(t)
        r_ = math.radians(28)
        pts.append((pcx - 0.08 * w + ex * math.cos(r_) - ey * math.sin(r_), pcy + ex * math.sin(r_) + ey * math.cos(r_)))
    m_pect = poly_mask(w, h, pts)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    Uu = (xx - xp) / (xn - xp)
    Vn = np.where(yy < yc, (yy - yc) / dt, (yy - yc) / db)
    body_rgb = sp["body"](Uu, Vn)
    fin_rgb = sp.get("fin", sp["body"])(Uu, Vn)
    tail_rgb = sp.get("tail", sp.get("fin", sp["body"]))(Uu, Vn)

    light = 1.12 - 0.28 * np.clip((Vn + 1) / 2, 0, 1)
    light += 0.16 * np.exp(-(((Uu - 0.68) / 0.18) ** 2 + ((Vn + 0.5) / 0.3) ** 2))
    gill = inside(np.abs(Uu - (0.79 + 0.05 * Vn ** 2)), 0.007, 0.006) * (np.abs(Vn) < 0.8) * 0.22
    body_rgb = body_rgb * light[..., None] * (1 - gill[..., None])

    C = np.zeros((h, w, 3), np.float32)
    A = np.zeros((h, w), np.float32)

    def over(rgb, a):
        nonlocal C, A
        C = rgb * a[..., None] + C * (1 - a[..., None])
        A = a + A * (1 - a)

    fa = sp.get("fin_alpha", 0.92)
    for m, rgb, edge in [(m_tail, tail_rgb, sp.get("tail_edge", sp.get("fin_edge"))),
                         (m_dors, fin_rgb, sp.get("fin_edge")), (m_anal, fin_rgb, sp.get("fin_edge"))]:
        rgb = rgb * 0.92
        if edge:
            band = np.clip(m - mask_ops(m, edge[1] * S, False), 0, 1)
            rgb = mix(rgb, edge[0], band)
        over(rgb, m * fa)
    over(body_rgb, m_body)
    ring_b = np.clip(m_body - mask_ops(m_body, 0.7 * S, False), 0, 1)
    over(body_rgb * 0.55, ring_b * 0.5)
    over(fin_rgb * 1.05, m_pect * 0.55)
    m_all = np.maximum.reduce([m_body, m_tail, m_dors, m_anal])
    ring = np.clip(m_all - mask_ops(m_all, 0.9 * S, False), 0, 1)
    over(mix(C / np.maximum(A, 1e-3)[..., None], sp.get("line", (30, 24, 30)), 0.6), ring * A)

    out = np.where(A[..., None] > 1e-3, C / np.maximum(A, 1e-3)[..., None], 0)
    img = to_img(out, A)
    d = ImageDraw.Draw(img)
    eu, edy = sp["eye"]
    ex, ey = np.interp(eu, U, X), yc + edy * dt
    er = sp["eyer"] * h
    d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=tuple(sp.get("iris", (230, 200, 120))) + (255,))
    pr = er * 0.62
    d.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=(10, 10, 14, 255))
    hr = er * 0.24
    d.ellipse([ex - er * 0.3 - hr, ey - er * 0.32 - hr, ex - er * 0.3 + hr, ey - er * 0.32 + hr], fill=(255, 255, 255, 230))
    return img.resize((sp["w"], sp["h"]), Image.LANCZOS)


def full(shape, c):
    return np.broadcast_to(arr(c), shape + (3,)).copy()


def clown_body(U, V):
    rgb = full(U.shape, (250, 112, 18))
    Uc = U + 0.04 * V ** 2
    for c, wd in [(0.79, 0.07), (0.47, 0.085), (0.04, 0.05)]:
        dd = np.abs(Uc - c)
        rgb = mix(rgb, (22, 16, 14), inside(dd, wd + 0.02, 0.008))
        rgb = mix(rgb, (250, 248, 240), inside(dd, wd, 0.008))
    return rgb


def clown_fin(U, V):
    return full(U.shape, (250, 120, 24))


def bluetang_body(U, V):
    rgb = full(U.shape, (30, 86, 218))
    rgb = mix(rgb, (70, 150, 240), smooth(0.2, 1.0, V) * 0.35)
    e = ((U - 0.48) / 0.37) ** 2 + ((V + 0.1) / 0.62) ** 2
    ring = inside(np.abs(e - 0.8), 0.2, 0.06)
    arm = inside(np.abs(V - (-0.62 + 0.25 * U)), 0.15, 0.06) * inside(np.abs(U - 0.6), 0.28, 0.05)
    blk = np.maximum(ring, arm) * smooth(0.06, 0.12, U)
    rgb = mix(rgb, (16, 18, 34), blk)
    rgb = mix(rgb, (255, 212, 20), inside(U, 0.07, 0.02) * inside(np.abs(V), 0.55, 0.1))
    return rgb


def bluetang_fin(U, V):
    return full(U.shape, (36, 96, 220))


def bluetang_tail(U, V):
    return full(U.shape, (255, 210, 24))


def yellowtang_body(U, V):
    rgb = full(U.shape, (255, 214, 26))
    rgb = mix(rgb, (240, 190, 10), 0.18 * (0.5 + 0.5 * np.sin(V * 22)))
    rgb = mix(rgb, (255, 255, 250), inside(np.hypot((U - 0.035) * 3.0, V * 0.6), 0.09, 0.03))
    return rgb


def yellowtang_fin(U, V):
    return full(U.shape, (255, 220, 40))


def gramma_body(U, V):
    t = smooth(0.38, 0.54, U)
    rgb = mix(full(U.shape, (255, 202, 12)), (176, 52, 214), t)
    stripe = inside(np.abs(V - (-0.2 + (U - 0.9) * 1.6)), 0.07, 0.04) * smooth(0.78, 0.85, U)
    return mix(rgb, (60, 10, 80), stripe)


def gramma_fin(U, V):
    rgb = gramma_body(U, V)
    return mix(rgb, (12, 8, 16), inside(np.hypot((U - 0.78) * 4, V + 1.25), 0.22, 0.06))


def butterfly_body(U, V):
    rgb = full(U.shape, (240, 238, 228))
    Uc = U + 0.03 * V ** 2
    for c in (0.86, 0.63, 0.41, 0.17):
        dd = np.abs(Uc - c)
        rgb = mix(rgb, (40, 30, 26), inside(dd, 0.062, 0.006))
        rgb = mix(rgb, (234, 128, 40), inside(dd, 0.052, 0.006))
    return rgb


def butterfly_fin(U, V):
    rgb = butterfly_body(U, V)
    r_ = np.hypot((U - 0.2) * 3.2, (V + 0.95) * 0.9)     # false eyespot, rear of the dorsal fin
    rgb = mix(rgb, (250, 250, 250), inside(r_, 0.17, 0.03))
    return mix(rgb, (14, 12, 14), inside(r_, 0.12, 0.03))


def butterfly_tail(U, V):
    rgb = full(U.shape, (232, 236, 230))
    return mix(rgb, (30, 26, 26), inside(np.abs(U + 0.04), 0.012, 0.006))


def chromis_body(U, V):
    rgb = mix(full(U.shape, (40, 132, 178)), (150, 226, 226), np.clip((V + 1) / 2, 0, 1))
    return mix(rgb, (30, 128, 176), 0.2)                 # far fish: baked depth haze


SPECIES = {
    "clown": dict(w=124, h=74, ped=0.2, pedh=0.1, dt=0.33, db=0.3, shape=(0.55, 0.45), tailh=0.27, fork=-1,
                  dorsal=(0.22, 0.8, 0.14), anal=(0.22, 0.5, 0.12), dshape=(0.8, 0.5),
                  eye=(0.9, -0.28), eyer=0.085, iris=(250, 150, 60), body=clown_body, fin=clown_fin,
                  fin_edge=((20, 14, 12), 2.0), line=(40, 20, 10)),
    "bluetang": dict(w=194, h=120, ped=0.2, pedh=0.07, dt=0.4, db=0.38, shape=(0.8, 0.7), tailh=0.3, fork=0.28,
                     dorsal=(0.14, 0.86, 0.07), anal=(0.18, 0.74, 0.07), eye=(0.88, -0.24), eyer=0.07,
                     iris=(60, 40, 30), body=bluetang_body, fin=bluetang_fin, tail=bluetang_tail,
                     fin_edge=((14, 16, 30), 2.2), line=(10, 20, 60)),
    "yellowtang": dict(w=146, h=138, ped=0.22, pedh=0.07, dt=0.27, db=0.26, shape=(0.9, 1.3), tailh=0.2,
                       fork=0.1, dorsal=(0.14, 0.82, 0.19), anal=(0.14, 0.7, 0.18), dshape=(1.0, 0.55),
                       ashape=(1.0, 0.55), eye=(0.78, -0.32), eyer=0.06, iris=(90, 70, 20), body=yellowtang_body,
                       fin=yellowtang_fin, fin_alpha=0.95, line=(140, 100, 0)),
    "gramma": dict(w=100, h=42, ped=0.18, pedh=0.11, dt=0.32, db=0.29, shape=(0.5, 0.4), tailh=0.3, fork=-1,
                   dorsal=(0.2, 0.86, 0.14), anal=(0.2, 0.5, 0.12), eye=(0.88, -0.2), eyer=0.1,
                   iris=(240, 210, 80), body=gramma_body, fin=gramma_fin, line=(60, 20, 60)),
    "butterfly": dict(w=144, h=130, ped=0.22, pedh=0.08, dt=0.3, db=0.28, shape=(0.8, 1.7), tailh=0.2, fork=-1,
                      dorsal=(0.18, 0.76, 0.16), anal=(0.18, 0.6, 0.15), dshape=(1.0, 0.5), ashape=(1.0, 0.5),
                      eye=(0.84, -0.22), eyer=0.06, iris=(40, 30, 20), body=butterfly_body, fin=butterfly_fin,
                      tail=butterfly_tail, line=(60, 50, 40)),
    "chromis": dict(w=58, h=32, ped=0.2, pedh=0.09, dt=0.3, db=0.27, shape=(0.55, 0.5), tailh=0.33, fork=0.5,
                    dorsal=(0.25, 0.76, 0.13), anal=(0.25, 0.5, 0.11), eye=(0.86, -0.22), eyer=0.1,
                    iris=(200, 220, 230), body=chromis_body, fin_alpha=0.85, line=(20, 60, 90)),
}


# ---------------------------------------------------------------- cameos

def worley(w, h, cell, seed):
    """Distances to the nearest and second-nearest jittered grid point (cell-like pattern)."""
    r = np.random.default_rng(seed)
    gw, gh = w // cell + 4, h // cell + 4
    jit = r.random((gh, gw, 2)).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (xx // cell).astype(int), (yy // cell).astype(int)
    ds = []
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            gx, gy = cx + ox + 1, cy + oy + 1
            px = (cx + ox + jit[gy, gx, 0]) * cell
            py = (cy + oy + jit[gy, gx, 1]) * cell
            ds.append(np.hypot(xx - px, yy - py))
    d = np.sort(np.stack(ds), axis=0)
    return d[0], d[1]


def blade(base, ang, length, width, bend, n=30):
    """A flipper: from `base` along angle `ang` (radians, 0 = right, up is positive), tapering."""
    dx, dy = math.cos(ang), -math.sin(ang)
    nx, ny = -dy, dx
    lead, trail = [], []
    for i in range(n + 1):
        s = i / n
        cxp = base[0] + dx * length * s + nx * bend * math.sin(math.pi * s)
        cyp = base[1] + dy * length * s + ny * bend * math.sin(math.pi * s)
        wd = width * (1 - s) ** 0.7 + 1.5
        lead.append((cxp + nx * wd * 0.8, cyp + ny * wd * 0.8))
        trail.append((cxp - nx * wd * 0.5, cyp - ny * wd * 0.5))
    return lead + trail[::-1]


TURTLE_W, TURTLE_H, TURTLE_FRAMES = 300, 190, 4


def draw_turtle(frame):
    """Green sea turtle facing right. Frames 0..3 take the front flipper from raised to lowered."""
    S = 3
    w, h = TURTLE_W * S, TURTLE_H * S
    t = frame / (TURTLE_FRAMES - 1)
    sc = lambda pts: [(x * S, y * S) for x, y in pts]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    f1, f2 = worley(w, h, 9 * S, 5)
    skin = arr((104, 112, 66)) * (0.85 + 0.3 * (f1 / (9 * S)))[..., None]
    skin = mix(skin, (222, 214, 168), inside(f2 - f1, 1.1 * S, 0.8 * S))
    s1, s2 = worley(w, h, 34 * S, 6)
    tex = fbm(w, h, 8 * S, 3, 7)
    cx, cy, rx, ryt, ryb = 140, 92, 100, 62, 22
    nx_, ny_ = (xx / S - cx) / rx, (yy / S - cy) / ryt
    nz = np.sqrt(np.clip(1 - nx_ ** 2 - ny_ ** 2, 0, 1))
    shell = arr((122, 98, 52)) * (0.75 + 0.35 * tex[..., None])
    shell = mix(shell, (150, 120, 60), smooth(0.4, 0.9, 1 - s1 / (34 * S)) * 0.5)
    shell = shell * (0.62 + 0.5 * nz)[..., None]
    shell = mix(shell, (64, 48, 26), inside(s2 - s1, 1.6 * S, 1.0 * S))

    C = np.zeros((h, w, 3), np.float32)
    A = np.zeros((h, w), np.float32)

    def over(rgb, a):
        nonlocal C, A
        C = rgb * a[..., None] + C * (1 - a[..., None])
        A = a + A * (1 - a)

    def flipper_ang(tt):
        return math.radians(152 + (218 - 152) * tt)

    far = poly_mask(w, h, sc(blade((196, 100), flipper_ang(1 - t), 112, 17, 10)))
    over(skin * 0.55, far)
    over(skin * 0.8, poly_mask(w, h, sc(blade((58, 112), math.radians(195), 48, 13, 5))))
    over(skin * 0.6, poly_mask(w, h, sc(blade((70, 104), math.radians(170), 40, 11, 4))))
    over(skin * 0.8, poly_mask(w, h, sc([(46, 100), (22, 106), (46, 110)])))
    head = np.maximum(poly_mask(w, h, sc([(212 + 30 * math.cos(a), 104 + 21 * math.sin(a)) for a in np.linspace(0, 6.283, 40)])),
                      poly_mask(w, h, sc([(266 + 30 * math.cos(a), 98 + 23 * math.sin(a)) for a in np.linspace(0, 6.283, 40)])))
    over(skin, head)
    plas = poly_mask(w, h, sc([(cx + 94 * math.cos(a), 104 + 16 * math.sin(a)) for a in np.linspace(0, 6.283, 50)]))
    over(full((h, w), (222, 206, 146)) * (0.85 + 0.15 * tex[..., None]), plas)
    top = [(cx - rx * math.cos(a), cy - ryt * math.sin(a)) for a in np.linspace(0, math.pi, 60)]
    bot = [(cx + rx * math.cos(a), cy + ryb * math.sin(a)) for a in np.linspace(0, math.pi, 30)]
    over(shell, poly_mask(w, h, sc(top + bot)))
    near = poly_mask(w, h, sc(blade((206, 110), flipper_ang(t), 126, 19, 12)))
    over(skin * 1.05, near)
    edge = np.clip(near - mask_ops(near, 1.2 * S, False), 0, 1)
    over(full((h, w), (226, 218, 176)), edge * 0.8)
    ring = np.clip(A - mask_ops(A, 1.0 * S, False), 0, 1)
    over(full((h, w), (34, 30, 18)), ring * 0.7)

    out = np.where(A[..., None] > 1e-3, C / np.maximum(A, 1e-3)[..., None], 0)
    img = to_img(out, A)
    d = ImageDraw.Draw(img)
    ex, ey, er = 276 * S, 90 * S, 5 * S
    d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(18, 14, 10, 255))
    d.ellipse([ex - er * 0.55, ey - er * 0.6, ex - er * 0.05, ey - er * 0.1], fill=(255, 255, 255, 220))
    d.line([(280 * S, 106 * S), (295 * S, 103 * S)], fill=(40, 34, 20, 255), width=int(1.6 * S))
    return img.resize((TURTLE_W, TURTLE_H), Image.LANCZOS)


EEL_W, EEL_H, EEL_FRAMES = 330, 110, 3
EEL_TIP = 320           # x of the snout tip inside the sprite


def draw_eel(frame):
    """Spotted moray, head to the right. Frames 0..2 open the jaw (morays breathe through the mouth)."""
    S = 3
    w, h = EEL_W * S, EEL_H * S
    cy = 56
    X = np.linspace(0, EEL_TIP, 200)
    top, bot = [], []
    for x in X:
        if x < 225:
            wave = 4 * math.sin(x / 60) * min(1, max(0, (210 - x) / 60))
            top.append(cy + wave - 25)
            bot.append(cy + wave + 25)
        else:
            t = (x - 225) / (EEL_TIP - 225)
            # deepest just behind the eyes, then a rounded snout (sqrt gives the round tip)
            top.append(cy - (25 + 8 * math.sin(math.pi * min(1, t / 0.7))) * math.sqrt(max(0, 1 - t ** 4)))
            bot.append(cy + (25 + 3 * math.sin(math.pi * min(1, t / 0.7))) * math.sqrt(max(0, 1 - t ** 3)))
    body = [(x * S, y * S) for x, y in zip(X, top)] + [(x * S, y * S) for x, y in zip(X[::-1], bot[::-1])]
    fin = [(x * S, (y - 6 * min(1, x / 40)) * S) for x, y in zip(X, top) if x < 238] + \
          [(x * S, (y + 1) * S) for x, y in zip(X[::-1], top[::-1]) if x < 238]
    mbody, mfin = poly_mask(w, h, body), poly_mask(w, h, fin)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = np.clip((yy / S - (cy - 25)) / 50, 0, 1)
    rgb = mix(full((h, w), (232, 212, 132)), (196, 170, 92), v) * (1.08 - 0.25 * v)[..., None]
    spots = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(spots)
    r = np.random.default_rng(91)
    for _ in range(420):
        x, y, rr_ = r.uniform(0, w), r.uniform(0, h), r.uniform(2.2, 5.5) * S
        sd.ellipse([x - rr_, y - rr_ * 0.8, x + rr_, y + rr_ * 0.8], fill=255)
    sp = np.asarray(spots, np.float32) / 255
    rgb = mix(rgb, (70, 48, 28), sp * 0.92)
    A = np.maximum(mbody, mfin * 0.9)
    ring = np.clip(mbody - mask_ops(mbody, 1.0 * S, False), 0, 1)
    rgb = mix(rgb, (60, 44, 24), ring * 0.7)
    tex = to_img(rgb, A)

    hinge = (248 * S, (cy + 7) * S)
    mouth = (EEL_TIP * S, (cy + 1) * S)
    jaw_pts = [hinge, mouth] + [(x * S, y * S) for x, y in zip(X[::-1], bot[::-1]) if x >= 248]
    jaw_mask = Image.fromarray((poly_mask(w, h, jaw_pts) * 255).astype(np.uint8))
    ang = [0, 12, 24][frame]
    if ang:
        upper = tex.copy()
        ua = np.asarray(upper.getchannel("A"), np.float32) * (1 - np.asarray(jaw_mask, np.float32) / 255)
        upper.putalpha(Image.fromarray(ua.astype(np.uint8)))
        jaw = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        jaw.paste(tex, (0, 0), jaw_mask)
        jaw = jaw.rotate(-ang, Image.BICUBIC, center=hinge)
        a = math.radians(ang)
        drop = (hinge[0] + (mouth[0] - hinge[0]) * math.cos(a), hinge[1] + (mouth[0] - hinge[0]) * math.sin(a))
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(img)
        dd.polygon([hinge, mouth, drop], fill=(70, 22, 30, 255))
        for k in range(1, 7):                            # teeth on the upper and lower jaw
            fx = k / 7
            ux, uy = hinge[0] + (mouth[0] - hinge[0]) * fx, hinge[1] + (mouth[1] - hinge[1]) * fx
            dd.polygon([(ux - 2 * S, uy), (ux + 2 * S, uy), (ux, uy + 4 * S)], fill=(245, 240, 225, 255))
            lx, ly = hinge[0] + (drop[0] - hinge[0]) * fx, hinge[1] + (drop[1] - hinge[1]) * fx
            dd.polygon([(lx - 2 * S, ly), (lx + 2 * S, ly), (lx, ly - 4 * S)], fill=(245, 240, 225, 255))
        img.alpha_composite(upper)
        img.alpha_composite(jaw)
    else:
        img = tex
        ImageDraw.Draw(img).line([hinge, mouth], fill=(60, 40, 24, 255), width=int(1.4 * S))
    d = ImageDraw.Draw(img)
    ex, ey, er = 290 * S, (cy - 14) * S, 4.8 * S
    d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(238, 206, 60, 255))
    d.ellipse([ex - er * 0.5, ey - er * 0.5, ex + er * 0.5, ey + er * 0.5], fill=(12, 10, 8, 255))
    d.ellipse([ex - er * 0.45, ey - er * 0.55, ex - er * 0.05, ey - er * 0.15], fill=(255, 255, 255, 220))
    d.line([(311 * S, (cy - 9) * S), (317 * S, (cy - 14) * S)], fill=(200, 170, 90, 255), width=int(2 * S))
    return img.resize((EEL_W, EEL_H), Image.LANCZOS)


# ---------------------------------------------------------------- light

def rays(seed):
    w, h = TW // 2, TH // 2
    r = np.random.default_rng(seed)
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    for _ in range(6):
        x = r.uniform(0, w)
        w0, w1 = r.uniform(10, 30), r.uniform(50, 120)
        slant = r.uniform(40, 120)
        d.polygon([(x - w0, 0), (x + w0, 0), (x + slant + w1, h), (x + slant - w1, h)], fill=int(r.uniform(120, 255)))
    a = np.asarray(img.filter(ImageFilter.GaussianBlur(18)), np.float32) / 255
    fade = np.clip(1 - np.arange(h, dtype=np.float32) / (h * 0.85), 0, 1)[:, None] ** 1.4
    rgb = full((h, w), (225, 250, 255))
    return to_img(rgb, a * fade * 0.42)


def bubble():
    S, n = 4, 28
    img = Image.new("RGBA", (n * S, n * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([2 * S, 2 * S, (n - 2) * S, (n - 2) * S], fill=(210, 245, 255, 60), outline=(235, 252, 255, 220),
              width=int(2 * S))
    d.ellipse([7 * S, 6 * S, 12 * S, 11 * S], fill=(255, 255, 255, 230))
    return img.resize((n, n), Image.LANCZOS)


# ---------------------------------------------------------------- build

def main():
    os.makedirs(IMG_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    bg = make_bg_far()
    save(bg, "bg_far.jpg")

    reef = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    reef.alpha_composite(make_sand())
    rock_masks = []
    for x0, x1, top, bottom, seed in [(30, 780, 700, 1110, 41), (1230, 1950, 650, 1110, 42), (820, 1160, 900, 1110, 43)]:
        img, m = rock(x0, x1, top, bottom, seed)
        reef.alpha_composite(img)
        rock_masks.append(m)
    allrock = np.maximum.reduce(rock_masks)

    branching(reef, 150, 770, 51, (130, 80, 190), (214, 176, 255), trunks=5, length=70, width=12, depth=3)
    brain_coral(reef, 330, 790, 92, 62, 52)
    branching(reef, 560, 735, 53, (226, 128, 60), (255, 218, 170), trunks=6, length=80, width=13, depth=3)
    sea_fan(reef, 1640, 680, 55, (196, 52, 112), height=270)
    tube_sponges(reef, 1830, 790, 56)
    brain_coral(reef, 1060, 935, 60, 40, 57, col=(120, 170, 120), groove=(50, 90, 60))
    branching(reef, 1240, 860, 58, (60, 150, 170), (170, 240, 240), trunks=4, length=55, width=10, depth=2)
    zoanthids(reef, allrock, 59, n=18)

    # eel hideout: the right edge of the left rock, at a height where the rock hides the whole
    # eel band (sprite rows, jaw open included) for the full sprite length behind the edge
    eel_cy = 925
    band = rock_masks[0][eel_cy - EEL_H // 2 + 8: eel_cy + EEL_H // 2 - 8] > 0.95
    covered = band.all(axis=0)
    edge = None
    for x in range(TW - 1, EEL_W + 20, -1):
        if covered[x - EEL_W - 20: x + 1].all():
            edge = x
            break
    assert edge, "no rock edge tall enough to hide the eel"
    eel_hidden = [edge - EEL_TIP - 6, eel_cy - EEL_H // 2]
    cave = Image.new("L", (TW, TH), 0)
    ImageDraw.Draw(cave).ellipse([edge - 70, eel_cy - 38, edge + 20, eel_cy + 34], fill=255)
    cave = np.asarray(cave.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255 * rock_masks[0]
    shade = to_img(full((TH, TW), (14, 10, 16)), cave * 0.85)
    keep = reef.getchannel("A")
    reef.alpha_composite(shade)
    reef.putalpha(keep)
    print(f"eel: rock edge x={edge} at y={eel_cy}, hidden sprite at {eel_hidden}")

    reef_c, rx, ry = crop_alpha(reef)
    save(reef_c, "reef.png")

    fl = Image.new("RGBA", (560, 400), (0, 0, 0, 0))
    branching(fl, 200, 420, 61, (200, 90, 130), (255, 196, 214), trunks=7, length=110, width=17, depth=3,
              spread=0.55, fan=1.0)
    branching(fl, 420, 430, 62, (230, 180, 60), (255, 240, 170), trunks=4, length=70, width=12, depth=2)
    fl_c, flx, fly = crop_alpha(fl)
    save(fl_c, "front_left.png")
    fr = Image.new("RGBA", (520, 440), (0, 0, 0, 0))
    sea_fan(fr, 300, 450, 63, (214, 44, 64), height=380, alpha=245)
    branching(fr, 120, 450, 64, (120, 70, 180), (220, 190, 255), trunks=4, length=70, width=12, depth=2)
    fr_c, frx, fry = crop_alpha(fr)
    save(fr_c, "front_right.png")

    sprites = {"anemone": anemone(71), "whips": sea_whips(72), "toadstool": toadstool(73)}
    for k, v in sprites.items():
        save(v, f"sway_{k}.png")

    for name, sp in SPECIES.items():
        for frame in (0, 1):
            img = draw_fish(sp, frame)
            save(img, f"fish_{name}_r{frame}.png")
            save(ImageOps.mirror(img), f"fish_{name}_l{frame}.png")
    for name, fn, nfr in [("turtle", draw_turtle, TURTLE_FRAMES), ("eel", draw_eel, EEL_FRAMES)]:
        for frame in range(nfr):
            img = fn(frame)
            save(img, f"fish_{name}_r{frame}.png")
            save(ImageOps.mirror(img), f"fish_{name}_l{frame}.png")

    save(rays(81), "rays_a.png")
    save(rays(82), "rays_b.png")
    save(bubble(), "bubble.png")

    def sway(name, base_x, base_y, amp, period, phase):
        im = sprites[name]
        return {"type": "sway", "uri": f"pkg:/images/sway_{name}.png", "x": base_x - im.width // 2,
                "y": base_y - im.height, "w": im.width, "h": im.height, "cx": im.width // 2, "cy": im.height - 4,
                "amp": amp, "period": period, "phase": phase}

    layers = [
        {"type": "image", "uri": "pkg:/images/bg_far.jpg", "x": 0, "y": 0, "w": TW, "h": TH},
        {"type": "fish", "group": "far"},
        {"type": "bubbles", "uri": "pkg:/images/bubble.png", "x": 1785, "y0": 820, "y1": -40, "count": 14,
         "rise": 7.0, "size": [10, 26], "wobble": 9},
        {"type": "fish", "group": "lurk"},
        {"type": "image", "uri": "pkg:/images/reef.png", "x": rx, "y": ry, "w": reef_c.width, "h": reef_c.height},
        sway("toadstool", 1430, 800, 0.03, 9.0, 0.0),
        {"type": "fish", "group": "near"},
        sway("anemone", 990, 925, 0.045, 5.5, 1.0),
        sway("whips", 540, 1098, 0.035, 7.0, 2.0),
        {"type": "image", "uri": "pkg:/images/front_left.png", "x": flx - 40, "y": TH - 400 + fly,
         "w": fl_c.width, "h": fl_c.height},
        {"type": "image", "uri": "pkg:/images/front_right.png", "x": TW - 520 + frx + 30, "y": TH - 440 + fry,
         "w": fr_c.width, "h": fr_c.height},
        {"type": "rays", "items": [
            {"uri": "pkg:/images/rays_a.png", "x": 0, "y": 0, "w": TW, "h": TH, "min": 0.35, "max": 1.0,
             "period": 11.0, "phase": 0.0},
            {"uri": "pkg:/images/rays_b.png", "x": 0, "y": 0, "w": TW, "h": TH, "min": 0.2, "max": 0.9,
             "period": 14.0, "phase": 2.2}]},
    ]

    sizes = {k: (v["w"], v["h"], 2) for k, v in SPECIES.items()}
    sizes["turtle"] = (TURTLE_W, TURTLE_H, TURTLE_FRAMES)
    sizes["eel"] = (EEL_W, EEL_H, EEL_FRAMES)

    def fish(species, count, group, mode, scale=1.0, opacity=1.0, **kw):
        w, h, nfr = sizes[species]
        return dict(species=species, count=count, group=group, mode=mode, w=round(w * scale),
                    h=round(h * scale), frames=nfr, opacity=opacity, **kw)

    fishes = [
        fish("chromis", 5, "far", "cross", 0.85, 0.85, speed=[45, 75], y=[220, 700], bob=[6, 18], cycles=[1, 3],
             pause=[2, 10], flap=0.24),
        fish("bluetang", 1, "near", "cross", speed=[70, 110], y=[180, 520], bob=[10, 30], cycles=[1, 2],
             pause=[6, 16], flap=0.36),
        fish("yellowtang", 2, "near", "cross", speed=[50, 85], y=[150, 600], bob=[8, 24], cycles=[1, 2],
             pause=[4, 14], flap=0.36),
        fish("gramma", 1, "near", "cross", speed=[55, 80], y=[520, 740], bob=[4, 12], cycles=[1, 3],
             pause=[5, 15], flap=0.24),
        fish("butterfly", 1, "near", "cross", speed=[40, 65], y=[250, 620], bob=[8, 20], cycles=[1, 2],
             pause=[8, 20], flap=0.48),
        fish("clown", 2, "near", "host", box=[860, 680, 1040, 790], speed=[35, 70], bob=[2, 6],
             pause=[0.2, 1.5], flap=0.24),
        # cameos. Turtle: one slow pass every few minutes, flipper strokes ping-pong over 4 frames.
        fish("turtle", 1, "near", "cross", speed=[38, 52], y=[140, 460], bob=[10, 26], cycles=[0.5, 1.0],
             pause=[150, 360], first_delay=[25, 70], flap=0.22),
        # Eel: slides out of the rock, breathes, slides back. Morays are night hunters, so at night
        # it waits less (pause x (1 - 0.6 x night)) and stays out longer (hold x (1 + night)).
        fish("eel", 1, "lurk", "peek", hidden=eel_hidden, reach=[120, 175], slide=[2.5, 4.0], hold=[8, 20],
             pause=[60, 180], first_delay=[10, 40], night_active=True, flap=0.42),
    ]

    cfg = {
        "screen": [SCREEN_W, SCREEN_H],
        "tank": [TW, TH],
        "drift": {"period": 900.0, "points": [[0, 0], [-48, -10], [-30, -24], [-8, -14], [0, 0]]},
        "flap_tick": 0.12,
        "cameo_soon": False,        # true: turtle and eel make their first visit within 1 to 3 seconds
        "dimming": {"dawn": [7.0, 8.0], "dusk": [21.0, 22.0], "overlay": 0.62, "rays_off": 0.9, "slow": 0.45,
                    "force": -1},
        "layers": layers,
        "fish": fishes,
    }
    with open(os.path.join(DATA_DIR, "tank.json"), "w") as fh:
        json.dump(cfg, fh, indent=1)

    # channel icons: a still of the tank with two fish in it
    still = bg.convert("RGBA")
    still.alpha_composite(reef_c, dest=(rx, ry))
    paste(still, sprites["anemone"], 990 - 150, 925 - 220)
    paste(still, draw_fish(SPECIES["clown"], 0), 900, 720)
    paste(still, draw_fish(SPECIES["bluetang"], 0), 700, 420)
    paste(still, draw_fish(SPECIES["yellowtang"], 0), 1150, 520)
    crop = still.crop((560, 340, 560 + 870, 340 + 654)).convert("RGB")
    crop.resize((290, 218), Image.LANCZOS).save(os.path.join(IMG_DIR, "icon_focus_hd.png"))
    crop.resize((214, 144), Image.LANCZOS).save(os.path.join(IMG_DIR, "icon_focus_sd.png"))

    total = sum(os.path.getsize(os.path.join(IMG_DIR, f)) for f in os.listdir(IMG_DIR))
    print(f"images: {len(os.listdir(IMG_DIR))} files, {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
