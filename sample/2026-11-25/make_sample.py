#!/usr/bin/env python3
"""Look test for a photo-real Reef Tank (2026-11-25): one H3 fish, cut out, bent into a swim cycle,
swimming through a layered H3 reef with light ripples and drifting particles. Not the Roku code:
this only shows the look, so the motion rules are simpler than channel/components/AquariumScene.brs.

A plate wider than 16:9 (the 2560x720 panoramas) becomes a reef twice the screen's width, and the
view pans slowly to one end and back once per clip. Every motion repeats exactly once per clip
(pan, fish laps, tail beats, ripples, specks), so the clip loops with no visible jump.

Layers, back to front: the reef photo, far fish, the reef cut out again (--reef-layer, from
reef_matte.py) so far fish pass behind the coral, mid and near fish, sharp close-up front corals
(--front, cut from white like the fish) sliding past faster, then particles. Slanted sunbeams
drift over the water, and fish are lit by them and by the surface ripples (far fish less).

  python3 make_sample.py FISH.png PLATE.png [--reef-layer L.png] [--front A.png B.png ...]
                         [--seconds 180] [--name layers]

Writes into ./out/: fish_cut.png, swim_sheet.png (all frames), NAME_still.jpg, NAME.mp4.
"""
import argparse
import math
import os
import random
import subprocess

import numpy as np
from PIL import Image, ImageFilter

from fishkit import TAU, cut_white, frame_sheet, smooth, swim_frames, to_img

ap = argparse.ArgumentParser()
ap.add_argument("fish")
ap.add_argument("plate")
ap.add_argument("--reef-layer", help="RGBA cut-out of the reef, same size as PLATE")
ap.add_argument("--front", nargs="*", default=[], help="close-up coral pieces on white")
ap.add_argument("--seconds", type=float, default=180, help="clip length = one full loop = one pan there and back")
ap.add_argument("--frames", type=int, default=16, help="swim-cycle frames")
ap.add_argument("--fps", type=int, default=30)
ap.add_argument("--fish-width", type=int, default=300, help="nearest fish width in px on the 1920 screen")
ap.add_argument("--name", default="layers")
a = ap.parse_args()
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)
W, H = 1920, 1080
L = a.seconds
WL = TAU / L                                      # one turn per clip; every motion uses whole multiples
rng = random.Random(7)


def turns(rad_per_s):
    """Whole turns per clip closest to a wanted angular speed, so the loop stays seamless."""
    return max(1, round(rad_per_s / WL))


# ---- 1. the fish, cut out and bent into a swim cycle (fishkit.py) ---------------------------
cut = cut_white(a.fish)
fw2 = a.fish_width
fh2 = max(8, round(cut.height * fw2 / cut.width))
cut = cut.resize((fw2, fh2), Image.LANCZOS)
cut.save(os.path.join(OUT, "fish_cut.png"))
frames = swim_frames(cut, a.frames, "tail")
frame_sheet(frames).save(os.path.join(OUT, "swim_sheet.png"))

# ---- 3. the reef plate (and its cut-out layer): height 1080, as wide as it comes out ----------
pl = Image.open(a.plate).convert("RGB")
WP = max(W, round(pl.width * H / pl.height))
plate = np.asarray(pl.resize((WP, H), Image.LANCZOS)).astype(np.float32) / 255
reef = None
if a.reef_layer:
    rl = np.asarray(Image.open(a.reef_layer).convert("RGBA").resize((WP, H), Image.LANCZOS)).astype(np.float32) / 255
    reef = rl[..., :3] * rl[..., 3:4], rl[..., 3:4]              # premultiplied colour, alpha
PAN = WP - W                                       # how far the view travels
water = plate[int(H * 0.25):int(H * 0.45)].reshape(-1, 3).mean(axis=0)   # open-water colour, for haze
lum = plate @ np.array([0.3, 0.59, 0.11], np.float32)
cmask = smooth(0.35, 0.75, np.arange(H, dtype=np.float32) / H)[:, None] * smooth(0.15, 0.6, lum)
ctint = np.array([0.85, 1.0, 1.0], np.float32)


def pan_at(t):
    """View offset into the reef: eases from the left end to the right end and back, once per clip."""
    return PAN * 0.5 * (1 - math.cos(WL * t))


def window(img, off):
    """Columns off .. off+W of a world-wide image, blended between whole pixels so slow pans glide."""
    if img.shape[1] <= W + 1:
        return img[:, :W]
    i = min(int(math.floor(off)), img.shape[1] - W - 1)
    f = off - i
    return img[:, i:i + W] * (1 - f) + img[:, i + 1:i + W + 1] * f


# light ripples (caustics) on a quarter-size grid, fixed to the reef so they pan with it.
# Speeds are whole turns per clip near the wanted rad/s, so they loop too.
cw, ch = W // 4 + 2, H // 4
cy, cx0 = np.mgrid[0:ch, 0:cw].astype(np.float32)
C_WARP = (turns(0.6), turns(0.5))
C_WAVES = [(0.061, 0.043, turns(0.9)), (-0.047, 0.069, turns(1.1)), (0.033, -0.057, turns(0.7))]


def upscale(q, off, cell):
    """Quarter-size map -> full screen, shifted by the part of the pan offset smaller than one cell."""
    big = Image.fromarray((np.clip(q, 0, 1) * 255).astype(np.uint8)).resize((cw * 4, H), Image.BILINEAR)
    j = min(int(round(off - cell * 4)), 4)
    return np.asarray(big).astype(np.float32)[:, j:j + W] / 255


def caustic(t, off):
    cell = math.floor(off / 4)
    cx = cx0 + cell                                 # whole grid cells here, the remainder after upscaling
    v = 0
    for i, (kx, ky, sp) in enumerate(C_WAVES):
        warp = 6 * np.sin(cy * 0.05 + WL * C_WARP[0] * t + i) + 6 * np.cos(cx * 0.04 - WL * C_WARP[1] * t + 2 * i)
        v = v + np.cos((cx + warp) * kx * 2 + (cy + warp) * ky * 2 + WL * sp * t)
    return upscale((1 - np.abs(v) / 3) ** 10, off, cell)


# Sunbeams: soft slanted shafts from the surface that sway slowly and fade with depth. They are
# fixed to the reef (they pan with it), drawn faintly over the water and strongly on the fish.
# Slant and widths match the shafts H3 painted, by eye.
RAY_SLANT = math.tan(math.radians(14))
RAY_WAVES = [(0.090, turns(0.10), 0.0, 0.5), (0.230, turns(0.16), 1.3, 0.3), (0.050, turns(0.07), 2.0, 0.2)]
ray_fade = np.linspace(1.0, 0.25, ch, dtype=np.float32)[:, None]


def sunbeams(t, off):
    cell = math.floor(off / 4)
    u = cx0 + cell + cy * RAY_SLANT
    v = sum(wgt * np.cos(u * k + WL * n * t + p) for k, n, p, wgt in RAY_WAVES)
    return upscale(np.clip(v, 0, 1) ** 2 * ray_fade, off, cell)


# How much light lands on a fish: brighter inside a beam, plus the surface ripple pattern on its
# back, both stronger near the top. Tuned by eye: RAY_ON_FISH, RIPPLE_ON_FISH, RAY_ON_WATER.
RAY_ON_FISH, RIPPLE_ON_FISH, RAY_ON_WATER = 0.45, 0.35, 0.06
top_light = np.linspace(1.0, 0.35, H, dtype=np.float32)[:, None]


# drifting particles ("marine snow"); z near 1 = close, bigger, brighter, more parallax.
# Each sinks exactly one screen height per clip and sways on whole-turn periods.
parts = [dict(x=rng.uniform(0, W), y=rng.uniform(0, H), z=rng.uniform(0.2, 1),
              sw=turns(rng.uniform(0.2, 0.42)), ph=rng.uniform(0, TAU), amp=rng.uniform(4, 12)) for _ in range(150)]
pcol = np.array([0.8, 0.9, 1.0], np.float32)


def in_water(im, haze, sat=0.85, top=1.06, bottom=0.80, blur=0.0):
    """Sit a studio-lit cut-out in the tank: blur, calmer colour, light from above, water haze.
    Tuned by eye; returns premultiplied float RGBA."""
    if blur > 0.2:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    x = np.asarray(im).astype(np.float32) / 255
    rgb = x[..., :3]
    grey = rgb.mean(axis=2, keepdims=True)
    light = np.linspace(top, bottom, x.shape[0], dtype=np.float32)[:, None, None]
    rgb = (grey + (rgb - grey) * sat) * light
    x[..., :3] = np.clip(rgb * (1 - haze) + water * haze, 0, 1) * x[..., 3:4]
    return x


def fish_frames_at(depth):
    """Depth 1 is nearest; depth 0.5 sits at the reef. Farther fish are smaller, hazier, softer."""
    w = round(fw2 * (0.40 + 0.60 * depth))
    h = round(fh2 * w / fw2)
    return [in_water(to_img(f).resize((w, h), Image.LANCZOS), 0.12 + 0.34 * (1 - depth), blur=1.4 * (1 - depth))
            for f in frames]


# Fish live on the reef's width. Parallax: the reef moves 1:1 with the pan (depth 0.5); nearer fish
# a bit more, farther fish a bit less (factor 0.8 + 0.4 * depth, by eye). Speeds are kept from the
# 90 s version: laps per 90 s, scaled to the clip length. Far fish keep to the open water above the
# distant reef line, so the reef cut-out hides them only behind the towers.
MARGIN = 600                                       # off-reef run-up, so parallax never shows an empty edge
SPAN = WP + 2 * fw2 + 2 * MARGIN
FISH = [  # depth, height on screen, direction, laps per 90 s, start, layer
    (0.25, 0.27, 1, 1, 0.40, "far"), (0.32, 0.34, -1, 1, 0.10, "far"), (0.42, 0.30, 1, 1, 0.75, "far"),
    (0.62, 0.42, -1, 2, 0.80, "mid"), (0.82, 0.56, 1, 3, 0.55, "mid"), (1.00, 0.50, -1, 3, 0.05, "mid")]
swimmers = []
for depth, yf, d, laps90, start, layer in FISH:
    laps = max(1, round(laps90 * L / 90))
    speed = laps * SPAN / L
    fr = fish_frames_at(depth)
    swimmers.append(dict(fr=fr, frm=[f[:, ::-1] for f in fr], depth=depth, y=yf * H, dir=d, laps=laps,
                         start=start, layer=layer, pf=0.8 + 0.4 * depth,
                         beats=round((0.9 + speed / 160) * L),      # tail beats per clip, faster when faster
                         bob=rng.uniform(0, TAU), bobk=turns(rng.uniform(0.14, 0.21))))
swimmers.sort(key=lambda sw: sw["depth"])         # far ones drawn first within a layer

# Front corals: close to the glass, so bigger, in shade, in sharp focus, and sliding past
# faster than the reef (parallax FRONT_PF, by eye). Spread along the width they cover in a full pan.
FRONT_PF = 1.35
fronts = []
if a.front:
    reach = W + PAN * FRONT_PF                     # front-layer width the view sweeps over
    n_front = len(a.front)                         # one of each, spaced out, so they don't form a wall
    for k in range(n_front):
        im = cut_white(a.front[k], max_hole=60)    # pinholes only: branch gaps stay open (white showed, 2026-11-25)
        wide = im.width / im.height > 1.4          # low clusters stay low; tall outcrops stand taller
        hgt = round(H * (rng.uniform(0.22, 0.28) if wide else rng.uniform(0.36, 0.46)))
        im = im.resize((round(im.width * hgt / im.height), hgt), Image.LANCZOS)
        if k % 2:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)  # so repeated pieces don't look copied
        x = in_water(im, 0.10, sat=0.9, top=0.92, bottom=0.62)   # sharp: hm 2026-11-25, "not blur the reefs in the foreground"
        cx_ = (k + 0.5) / n_front * reach + rng.uniform(-0.12, 0.12) * reach / n_front
        fronts.append(dict(img=x, x=cx_ - im.width / 2, y=H - hgt + round(hgt * 0.10)))


def put(canvas, img, x, y):
    """Composite premultiplied RGBA img onto canvas at (x, y)."""
    h, w = img.shape[:2]
    x, y = int(round(x)), int(round(y))
    X0, Y0, X1, Y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if X0 >= X1 or Y0 >= Y1:
        return
    sub = img[Y0 - y:Y1 - y, X0 - x:X1 - x]
    canvas[Y0:Y1, X0:X1] = canvas[Y0:Y1, X0:X1] * (1 - sub[..., 3:4]) + sub[..., :3]


def draw_fish(c, t, off, layer, light):
    """Draw one layer of fish onto their own sheet, light the sheet, then lay it over the scene."""
    sheet_ = np.zeros((H, W, 4), np.float32)
    for sw in swimmers:
        if sw["layer"] != layer:
            continue
        u = (sw["start"] + sw["laps"] * t / L) % 1.0
        wx = u * SPAN - fw2 - MARGIN               # world x, moving right
        if sw["dir"] < 0:
            wx = WP - (wx + fw2)                   # mirrored path for left-swimmers
        fr = sw["fr"] if sw["dir"] < 0 else sw["frm"]
        img = fr[int(sw["beats"] * t / L * len(fr)) % len(fr)]
        y = sw["y"] + 14 * sw["depth"] * math.sin(WL * sw["bobk"] * t + sw["bob"])
        x, y = int(round(wx - off * sw["pf"])), int(round(y - img.shape[0] / 2))
        h, w = img.shape[:2]
        X0, Y0, X1, Y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
        if X0 < X1 and Y0 < Y1:
            sub = img[Y0 - y:Y1 - y, X0 - x:X1 - x]
            sheet_[Y0:Y1, X0:X1] = sheet_[Y0:Y1, X0:X1] * (1 - sub[..., 3:4]) + sub
    if not sheet_[..., 3].any():
        return c
    lit = sheet_[..., :3] * light[..., None]
    return c * (1 - sheet_[..., 3:4]) + lit


ff = subprocess.Popen(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                       "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-", "-c:v", "libx264", "-crf", "18",
                       "-preset", "medium", "-pix_fmt", "yuv420p", os.path.join(OUT, f"{a.name}.mp4")],
                      stdin=subprocess.PIPE)
nframes = int(round(L * a.fps))
for i in range(nframes):
    t = i / a.fps
    off = pan_at(t)
    caus, beams = caustic(t, off), sunbeams(t, off)
    light = 1 + RAY_ON_FISH * beams + RIPPLE_ON_FISH * caus * top_light
    c = window(plate, off)
    c = c + RAY_ON_WATER * beams[..., None] * ctint          # the shafts drift over the water
    c = draw_fish(c, t, off, "far", 1 + 0.6 * (light - 1))   # far fish: less light reaches them
    if reef is not None:                           # the reef again, over the far fish
        ra = window(reef[1], off)
        c = c * (1 - ra) + window(reef[0], off)
    c = c + 0.16 * caus[..., None] * window(cmask, off)[..., None] * ctint
    c = draw_fish(c, t, off, "mid", light)
    for fr_ in fronts:
        put(c, fr_["img"], fr_["x"] - off * FRONT_PF, fr_["y"])
    for p in parts:
        px = (p["x"] - off * (0.9 + 0.5 * p["z"]) + p["amp"] * math.sin(WL * p["sw"] * t + p["ph"])) % W
        py = (p["y"] + H * t / L) % H
        r = 0.6 + 1.6 * p["z"]
        ix, iy = int(px), int(py)
        ya, yb, xa, xb = max(iy - 2, 0), min(iy + 3, H), max(ix - 2, 0), min(ix + 3, W)
        gy, gx = np.mgrid[ya:yb, xa:xb]
        g = np.exp(-((gx - px) ** 2 + (gy - py) ** 2) / (2 * r * r / 2.5)) * (0.10 + 0.25 * p["z"])
        c[ya:yb, xa:xb] += g[..., None] * pcol
    frame = (np.clip(c, 0, 1) * 255).astype(np.uint8)
    if i == int(nframes * 0.25):
        Image.fromarray(frame).save(os.path.join(OUT, f"{a.name}_still.jpg"), quality=92)
    ff.stdin.write(frame.tobytes())
ff.stdin.close()
ff.wait()
print("wrote", OUT, f"reef {WP}px wide, pan {PAN}px over {L:.0f} s, {len(fronts)} front pieces, {nframes} frames")
