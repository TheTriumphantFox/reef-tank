#!/usr/bin/env python3
"""Build every image for the photo-real Reef Tank and write channel/data/tank.json.

Sources are the H3-Image renders picked on 2026-11-25, kept in art/photo_src/ (see
sample/2026-11-25/ for how they were made and chosen). Layers, back to front, each with its own
parallax factor (pf) for the slow pan across the double-wide reef:

  reef photo (pf 1) > far fish (0.9) > the eel's hiding place (1) > reef cut-out (1) >
  swaying corals and the anemone (1) > rock in front of them (1) > light ripples (1) >
  clownfish (1) > the anemone's front tentacles (1) > reef fish (1) > near fish (1.2) > sunbeams (1) >
  close-up front corals (1.35) > drifting specks (1.3)

The Roku scene (channel/components/AquariumScene.brs) moves everything; this script only decides
what is where. Run with cachy's system python3 (numpy, scipy, Pillow):  python3 art/make_photo.py
"""
import json
import math
import os
import random

import numpy as np
from PIL import Image
from scipy import ndimage

from coral_parts import poly_mask
from photokit import (black_matte, caustic_tile, cut_white, in_water, piece_matte, reef_alpha, rot_screen, smooth,
                      soft_dot, stroke_pose, sunbeam, swim_frames, to_img, white_matte)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "art", "photo_src")
IMG = os.path.join(ROOT, "channel", "images")
DATA = os.path.join(ROOT, "channel", "data")
TANK_W, TANK_H = 1968, 1104          # the screen plus room for the burn-in drift, as in the drawn tank
PAN_PERIOD = 180.0                   # one pan there and back (hm 2026-11-25: half the 90 s speed)
DRIFT = [[0, 0], [-48, -10], [-30, -24], [-8, -14], [0, 0]]   # burn-in drift of the whole tank, px
rng = random.Random(25)

os.makedirs(IMG, exist_ok=True)
os.makedirs(DATA, exist_ok=True)
for f in os.listdir(IMG):
    os.remove(os.path.join(IMG, f))
tex_bytes = 0                        # decoded size of every texture, to compare with the Roku's memory


def save(img, name, **kw):
    global tex_bytes
    img.save(os.path.join(IMG, name), **kw)
    tex_bytes += img.width * img.height * 4
    return "pkg:/images/" + name


def rr(a, b):
    return a + rng.random() * (b - a)


# ---- the reef photo, as wide as it comes at tank height --------------------------------------
# Since v2.3 the plate is the panorama with the swaying pieces taken out and the reef behind them
# filled in by LaMa (art/reef_inpaint.py); the pieces are cut from the original and drawn on top.
pano = Image.open(os.path.join(SRC, "reef_panorama.png")).convert("RGB")
RP = os.path.join(SRC, "reef_parts")
pano_clean = Image.open(os.path.join(RP, "reef_clean.png")).convert("RGB")
WW = round(pano.width * TANK_H / pano.height)
PAN = WW - TANK_W                    # how far the view travels across the reef
plate = pano_clean.resize((WW, TANK_H), Image.LANCZOS)
parr = np.asarray(plate).astype(np.float32) / 255
oarr = np.asarray(pano.resize((WW, TANK_H), Image.LANCZOS)).astype(np.float32) / 255   # the original
water = oarr[int(TANK_H * 0.25):int(TANK_H * 0.45)].reshape(-1, 3).mean(axis=0)   # open-water colour


def tiles(img, name, ext, y=0, **kw):
    """Split a world-wide image into two side-by-side tiles (each about one screen wide)."""
    half = math.ceil(img.width / 2)
    items = []
    for i in range(2):
        x0, x1 = i * half, min(img.width, (i + 1) * half)
        items.append(dict(uri=save(img.crop((x0, 0, x1, img.height)), f"{name}_{i}.{ext}", **kw),
                          x=x0, y=y, w=x1 - x0, h=img.height))
    return items


layers = [dict(type="image", pf=1.0, items=tiles(plate, "reef_plate", "jpg", quality=90))]

# ---- the reef cut out of its own photo, so fish behind it pass behind the coral ---------------
ra = reef_alpha(pano_clean)
ra_big = np.asarray(Image.fromarray((ra * 255).astype(np.uint8)).resize((WW, TANK_H), Image.BILINEAR)).astype(np.float32) / 255
top = max(0, int(np.argmax(ra_big.max(axis=1) > 0.05)) - 2)          # first row with any reef in it
reef_rgba = Image.fromarray((np.dstack([parr, ra_big])[top:] * 255).astype(np.uint8), "RGBA")
reef_items = tiles(reef_rgba, "reef_cut", "png", y=top, optimize=True)

# ---- swaying pieces (v3 step 3, 2026-11-27) --------------------------------------------------
# Five pieces cut from the reef photo, and a new, fuller clownfish anemone in place of the old one,
# each swaying in the current on the Roku (AquariumScene.brs, addSway). Outlines, feet, bends and
# what stands in front of them: art/coral_parts.py. Numbers by eye; photokit.sway_pose is the math.
cp = json.load(open(os.path.join(RP, "parts.json")))
SWAY = dict(keys=24,       # animation keys per loop
            harm=0.25,     # second harmonic, so the sway doesn't tick like a metronome
            wave=1600.0,   # px of reef per full turn of phase: neighbours lean together, as in one current
            lag=0.7)       # radians of the loop the crown trails the base by
SWAY_PIECES = {            # period s, base and crown turn (radians, the sine's amplitude), squash [wider, shorter]
    "anem_small": dict(period=5.4, amp=0.045, squash=[0.03, 0.025]),
    "fan_pale": dict(period=7.2, amp=0.020, crown=0.026),
    "fan_red": dict(period=6.0, amp=0.030),
    "fan_purple_a": dict(period=7.8, amp=0.021, crown=0.026),
    "anemone": dict(period=6.6, amp=0.035, squash=[0.025, 0.02]),
    "fan_purple_b": dict(period=5.8, amp=0.021, crown=0.026),
}
SWAY_PAD = 24              # px of empty margin round each piece's poster, so turning never clips it
sway_tex = 0


def sway_numbers(name, pivot_x):
    sp = SWAY_PIECES[name]
    d = dict(period=sp["period"], amp=sp["amp"], harm=SWAY["harm"],
             phase=round(math.tau * pivot_x / SWAY["wave"] % math.tau, 4))
    if "squash" in sp:
        d["squash"] = sp["squash"]
    return d


def piece_poster(rgb, al, name, ox, oy):
    """Save one piece (float RGB and alpha of a crop whose top-left is ox, oy on the plate), cropped
    to its pixels plus SWAY_PAD. Fully clear pixels take the colour of the nearest solid one, so
    the Roku's smoothing never pulls a dark rim in round the edge as the piece turns."""
    global sway_tex
    ys, xs = np.where(al > 0.004)
    bx0, by0 = int(xs.min()) - SWAY_PAD, int(ys.min()) - SWAY_PAD
    bx1, by1 = int(xs.max()) + 1 + SWAY_PAD, int(ys.max()) + 1 + SWAY_PAD
    assert bx0 >= 0 and by0 >= 0 and bx1 <= al.shape[1] and by1 <= al.shape[0], name
    idx = ndimage.distance_transform_edt(al < 0.3, return_distances=False, return_indices=True)
    rgb = np.where((al < 0.3)[..., None], rgb[idx[0], idx[1]], rgb)
    im = Image.fromarray((np.dstack([rgb, al])[by0:by1, bx0:bx1] * 255).round().clip(0, 255).astype(np.uint8), "RGBA")
    sway_tex += im.width * im.height * 4
    return dict(uri=save(im, f"sway_{name}.png", optimize=True), x=ox + bx0, y=oy + by0, w=im.width, h=im.height)


rest = parr.copy()                                   # the plate with every piece at rest
covered = np.zeros(parr.shape[:2], np.float32)       # how much of each pixel the pieces cover at rest
sway_items = []
for p in cp["pieces"]:
    hx = [q[0] for q in p["hole"]]
    hy = [q[1] for q in p["hole"]]
    x0, y0, x1, y1 = min(hx) - 40, min(hy) - 40, max(hx) + 40, max(hy) + 40
    loc = [(x - x0, y - y0) for x, y in p["hole"]]
    o, c = oarr[y0:y1, x0:x1], parr[y0:y1, x0:x1]
    poly = poly_mask(loc, (x1 - x0, y1 - y0), soft=1.5)
    shape = poly_mask([(x - x0, y - y0) for x, y in p["shape"]], (x1 - x0, y1 - y0), soft=2.0) if "shape" in p else None
    al = piece_matte(o, c, poly, p["key"], shape)
    rgb = np.clip(c + (o - c) / np.maximum(al[..., None], 0.05), 0, 1)   # over the fill at rest, the photo again
    rest[y0:y1, x0:x1] = rest[y0:y1, x0:x1] * (1 - al[..., None]) + rgb * al[..., None]
    covered[y0:y1, x0:x1] = np.maximum(covered[y0:y1, x0:x1], al)
    px, py = p["pivot"]
    it = dict(name=p["name"], **sway_numbers(p["name"], px))
    if "joint" in p:
        # Crown: everything above the bend. Base: everything below it, plus a strip under the crown
        # as tall as the most the crown's lower edge can lift at its far side, so no gap opens.
        jx, jy = p["joint"][0] - x0, p["joint"][1] - y0
        cols = np.where(al.max(axis=0) > 0.1)[0]
        reach = max(jx - cols.min(), cols.max() - jx)
        under = math.ceil(reach * SWAY_PIECES[p["name"]]["crown"] * (1 + SWAY["harm"]) * 1.5) + 2
        yy = np.arange(al.shape[0], dtype=np.float32)[:, None]
        base = piece_poster(rgb, al * (yy >= jy - under), p["name"] + "_base", x0, y0)
        crown = piece_poster(rgb, al * (yy < jy), p["name"] + "_crown", x0, y0)
        it.update(base)
        it["crown"] = dict(uri=crown["uri"], x=crown["x"] - base["x"], y=crown["y"] - base["y"], w=crown["w"],
                           h=crown["h"], cx=p["joint"][0] - crown["x"], cy=p["joint"][1] - crown["y"],
                           amp=SWAY_PIECES[p["name"]]["crown"], lag=SWAY["lag"])
    else:
        it.update(piece_poster(rgb, al, p["name"], x0, y0))
    it.update(cx=px - it["x"], cy=py - it["y"])
    sway_items.append(it)

# what stands in front of a piece in the photo (rock, algae), drawn again over the moving pieces
front_patches = []
for p in cp["pieces"]:
    for k, f in enumerate(p.get("front", [])):
        fx = [q[0] for q in f]
        fy = [q[1] for q in f]
        x0, y0, x1, y1 = min(fx) - 4, min(fy) - 4, max(fx) + 5, max(fy) + 5
        al = poly_mask([(x - x0, y - y0) for x, y in f], (x1 - x0, y1 - y0), soft=1.5) * (1 - covered[y0:y1, x0:x1])
        rest[y0:y1, x0:x1] = rest[y0:y1, x0:x1] * (1 - al[..., None]) + oarr[y0:y1, x0:x1] * al[..., None]
        im = Image.fromarray((np.dstack([oarr[y0:y1, x0:x1], al]) * 255).round().astype(np.uint8), "RGBA")
        sway_tex += im.width * im.height * 4
        front_patches.append(dict(uri=save(im, f"sway_front_{p['name']}_{k}.png", optimize=True), x=x0, y=y0,
                                  w=im.width, h=im.height))

# The clownfish's new anemone (H3, art/photo_src/anemone.png, 2026-11-27): its foot where the old
# one stood. It is drawn twice, the whole anemone behind the clownfish and its lower front
# tentacles again in front of them, so the clownfish can nestle down into it; both sway as one.
A_W = 270                  # px wide on the plate (the old one was about 165)
A_CUT = 0.55               # the front tentacles start this far down the crown
A_BURY = 26                # px of the foot that fade into the reef, on an uneven edge
# The column is pale pink, close enough to white that the usual key leaves it half see-through;
# below the crown (where the cut-out is less than half its widest) a lower threshold keys it solid.
src_ = np.asarray(Image.open(os.path.join(SRC, "anemone.png")).convert("RGB")).astype(np.float32) / 255
rgb_, a_ = white_matte(os.path.join(SRC, "anemone.png"))
wid = (a_ > 0.5).sum(axis=1)
below = np.arange(a_.shape[0]) > np.where(wid > 0.5 * wid.max())[0].max()
col = ndimage.binary_fill_holes(ndimage.binary_closing(a_ > 0.1, iterations=4)) & below[:, None]
a_ = np.maximum(a_, smooth(0.03, 0.08, (1 - src_).max(axis=2)) * ndimage.gaussian_filter(col.astype(np.float32), 1))
rgb_ = np.clip((src_ - (1 - a_[..., None])) / np.maximum(a_[..., None], 1e-3), 0, 1)
ys_, xs_ = np.where(a_ > 0.02)
an = Image.fromarray((np.dstack([rgb_, a_]) * 255).round().astype(np.uint8), "RGBA").crop(
    (int(xs_.min()) - SWAY_PAD, int(ys_.min()) - SWAY_PAD, int(xs_.max()) + 1 + SWAY_PAD, int(ys_.max()) + 1 + SWAY_PAD))
an = an.resize((A_W + 2 * SWAY_PAD, round(an.height * (A_W + 2 * SWAY_PAD) / an.width)), Image.LANCZOS)
aa = np.asarray(an).astype(np.float32) / 255
# The render is studio-lit candy pink; give it the old anemone's colours as the reef photo shows
# them: each channel's mean and spread over the anemone made to match the old one's pink pixels.
ho = poly_mask(cp["old_anemone"], (WW, TANK_H)) > 0.5
r_, g_, b_ = oarr[..., 0], oarr[..., 1], oarr[..., 2]
old_px = oarr[ho & (r_ > 0.6) & (b_ > 0.5) & (r_ - g_ > 0.25)]
new_px = aa[..., :3][aa[..., 3] > 0.9]
aa[..., :3] = np.clip((aa[..., :3] - new_px.mean(0)) / new_px.std(0) * old_px.std(0) + old_px.mean(0), 0, 1)
# its foot sinks into the reef: darker toward the bottom (in the shade of the rubble round it), and
# its last A_BURY px fade out along a ragged line, as if rubble hid it
fb = float(np.where(aa[..., 3] > 0.5)[0].max())
ys_ = np.arange(aa.shape[0], dtype=np.float32)[:, None]
rag = ndimage.gaussian_filter(np.random.default_rng(27).normal(0, 1, aa.shape[1]), 4) * 30   # px, smooth noise
aa[..., 3] *= 1 - smooth(fb - A_BURY, fb - A_BURY + 14, ys_ + rag[None, :])
aa[..., :3] *= (1 - 0.45 * smooth(fb - A_BURY - 50, fb - A_BURY + 10, ys_))[..., None]
an = in_water(Image.fromarray((aa * 255).round().astype(np.uint8), "RGBA"), water, 0.06, sat=1.0, top=1.04, bottom=0.82)
aa = np.asarray(an).astype(np.float32) / 255
ays, axs = np.where(aa[..., 3] > 0.5)
a_foot = (float(axs[ays >= ays.max() - 6].mean()), fb)          # fb: the foot's bottom before it faded
widths = (aa[..., 3] > 0.5).sum(axis=1)
crown_bot = int(np.where(widths > 0.5 * widths.max())[0].max())    # below this the narrow column
a_top = int(ays.min())
a_cut = round(a_top + A_CUT * (crown_bot - a_top))
ax0 = round(cp["anemone_foot"][0] - a_foot[0])
ay0 = round(cp["anemone_foot"][1] - a_foot[1] + A_BURY)
yy = np.arange(an.height, dtype=np.float32)[:, None]
a_front = aa[..., 3] * smooth(a_cut - 10, a_cut + 10, yy) * (1 - smooth(crown_bot - 10, crown_bot + 10, yy))   # tentacles only
anem_n = sway_numbers("anemone", cp["anemone_foot"][0])
anem_back = dict(name="anemone", uri=save(an, "sway_anemone.png", optimize=True), x=ax0, y=ay0, w=an.width,
                 h=an.height, cx=round(a_foot[0], 1), cy=round(a_foot[1], 1), sync="anemone", **anem_n)
im = Image.fromarray((np.dstack([aa[..., :3], a_front]) * 255).round().astype(np.uint8), "RGBA")
anem_front = dict(anem_back, name="anemone_front", uri=save(im, "sway_anemone_front.png", optimize=True))
sway_tex += 2 * an.width * an.height * 4
ANEMONE = (ax0 + a_foot[0], ay0 + a_top)                                 # centre x, top y, on the plate
A_DIP = ay0 + a_cut                                                       # where the front tentacles start
print(f"anemone {an.width}x{an.height} at x {ax0}, y {ay0}; crown top {ANEMONE[1]:.0f}, front tentacles from y {A_DIP}")
print(f"swaying pieces: {len(sway_items)} + anemone, {len(front_patches)} front patches, "
      f"{sway_tex / 2**20:.1f} MB as textures")
rest_img = Image.fromarray((rest * 255).round().clip(0, 255).astype(np.uint8)).convert("RGBA")
rest_img.alpha_composite(an, (ax0, ay0))                                  # the reef at rest, for the icon

# ---- fish: each species at each depth gets its own frames, baked with that depth's haze ------
SETS = {  # name: source, swim style, width px, haze, frames, blur
    "far_chromis": ("chromis", "tail", 80, 0.34, 16, 0.8),
    "far_bluetang": ("bluetang", "tail", 150, 0.34, 16, 0.8),
    "bluetang": ("bluetang", "tail", 230, 0.18, 16, 0.0),
    "yellowtang": ("yellowtang", "tail_short", 210, 0.18, 16, 0.0),
    "gramma": ("gramma", "tail", 110, 0.18, 16, 0.0),
    "butterfly": ("butterfly", "tail_short", 190, 0.18, 16, 0.0),
    "clown": ("clown", "tail", 130, 0.16, 16, 0.0),
    "eel": ("eel", "wave", 360, 0.20, 16, 0.0),
    "near_bluetang": ("bluetang", "tail", 300, 0.10, 16, 0.0),
    "near_yellowtang": ("yellowtang", "tail_short", 270, 0.10, 16, 0.0),
    "school_chromis": ("chromis", "tail", 95, 0.18, 16, 0.0),
}
cuts, size = {}, {}
for name, (src, style, width, haze, nfr, blur) in SETS.items():
    if src not in cuts:
        cuts[src] = cut_white(os.path.join(SRC, src + ".png"))
    c = cuts[src]
    c = c.resize((width, max(8, round(c.height * width / c.width))), Image.LANCZOS)
    for k, f in enumerate(swim_frames(c, nfr, style)):
        im = in_water(to_img(f), water, haze, blur=blur)
        save(im, f"fish_{name}_l{k}.png", optimize=True)    # the sources face left
        if name not in ("clown", "eel"):
            # Francis draws a fish that is both mirrored (scale x < 0) and tilted as the left-facing
            # picture turned upside down (hm saw it, 2026-11-27), so fish that tilt as they swim have
            # their own right-facing pictures; the clownfish and the eel never tilt, and mirror fine
            save(im.transpose(Image.FLIP_LEFT_RIGHT), f"fish_{name}_r{k}.png", optimize=True)
    size[name] = c.size

# ---- menu icons: the reef at the anemone, with a clownfish and a blue tang -------------------
crop_w = 760
crop_h = round(crop_w * 218 / 290)
ix0 = int(min(max(ANEMONE[0] - crop_w * 0.6, 0), WW - crop_w))
iy0 = int(min(max(ANEMONE[1] - crop_h * 0.55, 0), TANK_H - crop_h))
icon = rest_img.crop((ix0, iy0, ix0 + crop_w, iy0 + crop_h))
tang = Image.open(os.path.join(IMG, "fish_bluetang_l0.png"))
clown = Image.open(os.path.join(IMG, "fish_clown_l0.png")).transpose(Image.FLIP_LEFT_RIGHT)
icon.alpha_composite(tang, (round(crop_w * 0.12), round(crop_h * 0.18)))
icon.alpha_composite(clown, (round(ANEMONE[0] - ix0 - clown.width * 0.6), round(ANEMONE[1] - iy0 - clown.height * 1.1)))
for nm, sz in (("icon_focus_hd.png", (290, 218)), ("icon_focus_sd.png", (214, 144))):
    save(icon.convert("RGB").resize(sz, Image.LANCZOS), nm, optimize=True)

PF = {"far": 0.9, "behind": 1.0, "host": 1.0, "mid": 1.0, "near": 1.2}


def span(group, name):
    """Where a crossing starts and ends: just off both ends of the stretch the view ever shows."""
    w = size[name][0]
    return [-w - 60, round(TANK_W + PAN * PF[group] + 60)]


# How the crossing fish swim (v3 step 2, 2026-11-27; every number tuned by eye). Each pass is a
# smooth curve through a few random waypoints in the species' height band, at a steady speed along
# the curve. A slow "depth" wave along the path makes the fish up to `depth` bigger and faster when
# nearer, smaller and slower when farther; the fish pitches with the slope of its path, at most
# `pitch` radians. The Roku (AquariumScene.brs, planPath) builds the keys.
SWIM = dict(depth=0.15, pitch=0.21, wave=[1500, 2600], gap=[500, 900], sub=12)
# Turn-backs, for mid-depth fish: partway across, a fish slows into a small curl, narrows to
# edge-on (scale x down to `edge`), flips and widens, and swims back out the way it came.
TURN = dict(chance=0.3, time=1.2, drift=30, curl=[15, 35], edge=0.12, at=[0.25, 0.75])


def cross(name, group, count, speed, y, pause, flap=0.05, turn=None, **extra):
    w, h = size[name]
    d = dict(species=name, group=group, count=count, mode="cross", w=w, h=h, frames=SETS[name][4],
             loop=True, flap=flap, opacity=1.0, speed=list(speed), y=[y[0] * TANK_H, y[1] * TANK_H],
             pause=list(pause), span=span(group, name), **extra)
    if turn:
        d["turn"] = turn
    return d


# Far fish keep to the open water above the distant reef line (about 0.44 of the height), so the
# reef cut-out hides them only behind the towers.
fish = [
    cross("far_chromis", "far", 6, (32, 50), (0.20, 0.36), (0, 12), flap=0.06),
    cross("far_bluetang", "far", 1, (38, 55), (0.18, 0.30), (10, 40), flap=0.06),
    cross("bluetang", "mid", 1, (60, 90), (0.30, 0.50), (6, 25), turn=TURN),
    cross("yellowtang", "mid", 2, (55, 85), (0.32, 0.56), (4, 20), turn=TURN),
    cross("gramma", "mid", 2, (40, 60), (0.56, 0.72), (6, 30), turn=TURN),
    cross("butterfly", "mid", 2, (35, 55), (0.44, 0.64), (8, 30), turn=TURN),
    cross("near_bluetang", "near", 1, (85, 120), (0.44, 0.60), (15, 50)),
    cross("near_yellowtang", "near", 1, (80, 110), (0.50, 0.62), (20, 60)),
]

# the chromis school: members share one leader path (curves, depth, turn-backs) and each keeps its
# own place in a loose oval around the leader (`formation`: half-widths in px), with a little
# wobble of its own; at a turn their flips are spread over `stagger` seconds, so it ripples.
school = cross("school_chromis", "mid", 10, (40, 58), (0.24, 0.42), (20, 70), turn=dict(TURN, chance=0.35))
school.update(mode="school", formation=[130, 45], wobble=8, stagger=0.3)
school["span"] = [school["span"][0] - 130, school["span"][1] + 130]   # room for the whole oval offscreen
fish.append(school)

# clownfish: dart about the anemone, from just above its crown down into its tentacles; they have
# their own layer between the anemone and its front tentacles, so the lower ones are half hidden
cw, ch = size["clown"]
fish.append(dict(species="clown", group="host", count=2, mode="host", w=cw, h=ch, frames=16, loop=True, flap=0.05,
                 opacity=1.0, speed=[40, 70], pause=[0.4, 2.5], bob=[3, 7],
                 box=[round(ANEMONE[0] - 0.3 * A_W - cw / 2), round(ANEMONE[1] - 0.7 * ch),
                      round(ANEMONE[0] + 0.3 * A_W - cw / 2), round(A_DIP - 0.35 * ch)]))

# ---- the turtle: a puppet of body + near and far front flippers, stroked live on the Roku ------
# Parts from art/turtle_parts.py (hand masks, pivots) and art/turtle_inpaint.py (the body with the
# shell filled in under the near flipper). All three are cut from one frame the size of the render,
# so they line up exactly, and the water light runs top to bottom over the whole animal.
TP = os.path.join(SRC, "turtle_parts")
tcfg = json.load(open(os.path.join(TP, "parts.json")))
T_W = 520            # the whole animal's width on screen (as v2)
T_HAZE = 0.18
T_PAD = 40           # render px of empty margin round each part, so soft edges survive rotation
STROKE = dict(       # all tuned by eye on the simulator and stills, 2026-11-27
    period=3.6,      # seconds per stroke at full lights (slower at night with the speed)
    down=0.42,       # share of the stroke that is the power stroke
    near=[0.12, -1.05],   # near flipper angle, up (about the render's pose) to down
    far=[0.10, -0.55],    # far flipper angle; it also sinks behind the head (drop)
    drop=0.0,             # set below: px the far flipper sinks at the bottom of the stroke
    lift=7.0,             # px the body rises over the power stroke
    pitch=0.03,           # radians of nose-up/down, about the body's middle
    surge=0.45,           # speed swings +-45% about the average, fastest mid power stroke
    keys=12)              # animation keys per stroke on the Roku
rgb0, a0 = white_matte(os.path.join(SRC, "turtle.png"))
rgbB, aB = white_matte(os.path.join(TP, "body_lama.png"))
near_m = np.asarray(Image.open(os.path.join(TP, "near_mask.png"))).astype(np.float32) / 255
far_m = np.asarray(Image.open(os.path.join(TP, "far_mask.png"))).astype(np.float32) / 255
Hs, Ws = a0.shape
yy_, xx_ = np.mgrid[0:Hs, 0:Ws].astype(np.float32)
# the near flipper's root fades out over its last 30 px, onto the skin of the filled-in body below it
root_fade = 1 - smooth(418, 448, yy_) * (xx_ < 770)
a_near = a0 * near_m * root_fade
a_far = a0 * far_m
st = tcfg["far_stub"]                  # a soft dark stub carries the far flipper's root on behind the head
ell = ((xx_ - st["c"][0]) / st["r"][0]) ** 2 + ((yy_ - st["c"][1]) / st["r"][1]) ** 2
stub_a = smooth(1.0, 0.55, ell) * (1 - far_m)
stub_rgb = np.array(tcfg["far_stub_rgb"], np.float32) / 255
far_alpha = a_far + stub_a * (1 - a_far)
far_rgb = (rgb0 * a_far[..., None] + stub_rgb * (stub_a * (1 - a_far))[..., None]) / np.maximum(far_alpha, 1e-3)[..., None]
union = np.maximum(aB, np.maximum(a_near, a_far)) > 0.02
uxs = np.where(union.any(axis=0))[0]
t_scale = T_W / (uxs[-1] - uxs[0] + 12)       # 12: v2's 6 px pad each side, so the size matches v2
tparts, boxes = {}, {}
for pname, rgb_, al_ in (("far", far_rgb, far_alpha), ("body", rgbB, aB), ("near", rgb0, a_near)):
    im = Image.fromarray((np.dstack([rgb_, al_]) * 255).clip(0, 255).astype(np.uint8), "RGBA")
    im = in_water(im, water, T_HAZE)
    im = im.resize((round(Ws * t_scale), round(Hs * t_scale)), Image.LANCZOS)
    ys_, xs_ = np.where(np.asarray(im)[..., 3] > 5)
    pad = round(T_PAD * t_scale)
    box = tuple(int(v) for v in (xs_.min() - pad, ys_.min() - pad, xs_.max() + 1 + pad, ys_.max() + 1 + pad))   # crop pads past the edge
    canvas = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    canvas.paste(im.crop(box), (0, 0))
    tparts[pname], boxes[pname] = canvas, box
ox = min(b[0] for b in boxes.values())
oy = min(b[1] for b in boxes.values())
FW = max(b[2] for b in boxes.values()) - ox     # the puppet frame: every part, unrotated
FH = max(b[3] for b in boxes.values()) - oy
pivots = {"near": tcfg["near_pivot"], "far": tcfg["far_pivot"]}
fb = boxes["far"]
STROKE["drop"] = round(0.35 * (fb[3] - fb[1]), 1)     # sinks about a third of its height
puppet = []
for pname in ("far", "body", "near"):          # back to front
    b, im = boxes[pname], tparts[pname]
    x, y = b[0] - ox, b[1] - oy
    if pname in pivots:
        px, py = pivots[pname][0] * t_scale - b[0], pivots[pname][1] * t_scale - b[1]
    else:
        px, py = im.width / 2, im.height / 2
    d = dict(part=pname, w=im.width, h=im.height,
             l=dict(uri=save(im, f"turtle_{pname}_l.png", optimize=True), x=x, y=y, cx=round(px, 1), cy=round(py, 1)),
             r=dict(uri=save(im.transpose(Image.FLIP_LEFT_RIGHT), f"turtle_{pname}_r.png", optimize=True),
                    x=FW - x - im.width, y=y, cx=round(im.width - px, 1), cy=round(py, 1)))
    puppet.append(d)
bodyp = next(p for p in puppet if p["part"] == "body")["l"]
pitch_c = (bodyp["x"] + bodyp["cx"], bodyp["y"] + bodyp["cy"])       # pitch turns about the body's middle

# How far the moving turtle reaches beyond its frame over a whole stroke, from the parts' own opaque
# pixels posed the way the Roku poses them; used for the crossing span and the height limit.
reach = [math.inf, math.inf, -math.inf, -math.inf]   # min x, min y, max x, max y in frame px
for u in np.linspace(0, 1, 97):
    pose = stroke_pose(u, STROKE)
    for p in puppet:
        q = p["l"]
        a_ = np.asarray(tparts[p["part"]])[::3, ::3, 3]
        ys_, xs_ = np.where(a_ > 40)
        dx, dy = xs_ * 3.0 - q["cx"], ys_ * 3.0 - q["cy"]
        ang = pose["near"] if p["part"] == "near" else pose["far"] if p["part"] == "far" else 0.0
        dx, dy = rot_screen(dx, dy, ang)
        fx = q["x"] + q["cx"] + dx
        fy = q["y"] + q["cy"] + dy + (pose["drop"] if p["part"] == "far" else 0)
        fx, fy = rot_screen(fx - pitch_c[0], fy - pitch_c[1], pose["pitch"])
        fx, fy = fx + pitch_c[0], fy + pitch_c[1] + pose["lift"]
        reach = [min(reach[0], float(fx.min())), min(reach[1], float(fy.min())), max(reach[2], float(fx.max())),
                 max(reach[3], float(fy.max()))]
T_BOB = (8, 14)
# Height: the highest flipper tip, with the bob at its top and the tank drifted fully up, stays
# T_MARGIN px below the top of the screen.
T_MARGIN = 16
drift_up = -min(p[1] for p in DRIFT)
t_ymin = max(0.12 * TANK_H, drift_up + T_MARGIN - reach[1] + T_BOB[1])
t_ymax = max(0.24 * TANK_H, t_ymin + 60)
fish.append(dict(species="turtle", group="mid", count=1, mode="puppet", w=FW, h=FH, frames=1, loop=True,
                 flap=1.0, opacity=1.0, speed=[40, 55], y=[round(t_ymin, 1), round(t_ymax, 1)], bob=list(T_BOB),
                 cycles=[1, 2], pause=[150, 360], first_delay=[25, 70],
                 span=[round(-reach[2] - 60), round(TANK_W + PAN * PF["mid"] - reach[0] + 60)],
                 parts=puppet, pitch_c=[round(pitch_c[0], 1), round(pitch_c[1], 1)], stroke=STROKE))
print(f"turtle puppet {FW}x{FH} (scale {t_scale:.3f}); stroke reaches x {reach[0]:.0f}..{reach[2]:.0f}, "
      f"y {reach[1]:.0f}..{reach[3]:.0f}; path y {t_ymin:.0f}..{t_ymax:.0f}")

# the moray: hides inside a tower wide enough to cover it, and slides its head out into open water
# to the right. Search the reef cut-out for such a spot high on a tower. Cover is judged on
# average: glimpses of the eel through gaps between branches look natural (every-pixel cover
# found no tower on 2026-11-25). The search reads the original reef, sea fans and all, so the eel
# keeps its v2.2 spot: the purple fan now sways over the tower's edge where it comes out, as before.
ew, eh = size["eel"]
reach = round(ew * 0.45)
ra_big = np.asarray(Image.fromarray((reef_alpha(pano) * 255).astype(np.uint8)).resize((WW, TANK_H), Image.BILINEAR)
                    ).astype(np.float32) / 255
best = None
for yc in range(int(TANK_H * 0.26), int(TANK_H * 0.46), 6):
    rows = slice(int(yc - eh / 2), int(yc + eh / 2))
    solid = ra_big[rows].mean(axis=0) > 0.9                             # columns mostly reef over the eel's height
    edges = np.flatnonzero(np.diff(solid.astype(np.int8)) == -1)        # right ends of solid runs
    for e in edges:
        x_hide = e - ew - 10
        if x_hide < 0:
            continue
        cover = ra_big[rows, x_hide:e - 10].mean()
        open_ = ra_big[rows, e + 8:e + 8 + reach].mean() if e + 8 + reach < WW else 1
        score = cover - open_
        if cover > 0.92 and open_ < 0.25 and (best is None or score > best[0]):
            best = (score, x_hide, yc - eh / 2, e)
if best:
    print(f"eel hides at x {best[1]:.0f}..{best[3]:.0f}, y {best[2]:.0f}, reach {reach}")
    fish.append(dict(species="eel", group="behind", count=1, mode="peek", w=ew, h=eh, frames=16, loop=True,
                     flap=0.12, opacity=1.0, hidden=[float(best[1]), float(best[2])], reach=[reach * 0.7, reach],
                     slide=[2.5, 4.0], hold=[6, 14], pause=[60, 180], first_delay=[20, 60], night_active=True))
else:
    print("no tower wide enough to hide the eel; leaving it out")

# ---- moon jellies (v3 step 4, 2026-11-27): a swarm drifts through every few minutes ----------
# One H3 render on black (art/photo_src/jelly.png), keyed by brightness so the bell is see-through,
# cut at the bell's rim into the bell and the arms below it; every jelly shares the two pictures
# and is sized by scale. Six small hazy ones swim behind the reef cut-out, three larger ones in
# mid-water; they are one swarm on one current. Pulse and glide: AquariumScene.brs planJelly, the
# pulse also photokit.jelly_pose. Every number by eye.
JELLY = dict(
    bell_w=170,            # px across the bell at size 1
    haze=0.12,
    pulse=dict(period=[1.8, 2.6],      # s per pulse (slower at night with everything else)
               contract=0.3,           # share of the pulse the bell contracts over
               squeeze=0.16, stretch=0.07,   # the bell at full contraction: this much narrower, longer
               lag=0.1, trail=0.12,    # the arms stretch this much, this share of a pulse later
               glide=0.65,             # share of the pulse it glides over, still at both ends
               push=24.0,              # px it glides along its heading per pulse, at size 1
               sink=9.0,               # px/s it sinks, at size 1 (it pulses harder low, softer high)
               turn=0.12, tilt=0.35,   # radians its heading may change per pulse, and at most
               per_anim=6,             # pulses per Animation
               keys=[0, 0.1, 0.2, 0.3, 0.45, 0.65, 0.85]))   # keys within a pulse
jr, ja = black_matte(os.path.join(SRC, "jelly.png"))
jys, jxs = np.where(ja > 0.25)
wid = (ja > 0.25).sum(axis=1).astype(np.float32)
upper = np.arange(len(wid)) < jys.min() + 0.6 * (jys.max() - jys.min())
rim_r = int(np.argmax(np.where(upper, wid, 0)))                 # the bell is widest at its rim
rim_cols = np.where(ja[rim_r] > 0.25)[0]
j_scale = JELLY["bell_w"] / (rim_cols.max() - rim_cols.min() + 1)
apex_r = int(jys.min())
apex_c = float(rim_cols.mean())
yy = np.arange(ja.shape[0], dtype=np.float32)[:, None]
J_OVER = 14                                                       # render px the two parts overlap at the rim
jparts = {}
for nm, w_ in (("bell", 1 - smooth(rim_r, rim_r + J_OVER, yy)), ("arms", smooth(rim_r - J_OVER, rim_r, yy))):
    im = Image.fromarray((np.dstack([jr, ja * w_]) * 255).round().clip(0, 255).astype(np.uint8), "RGBA")
    im = in_water(im, water, JELLY["haze"], sat=0.95, top=1.0, bottom=0.9)
    im = im.resize((round(im.width * j_scale), round(im.height * j_scale)), Image.LANCZOS)
    a_ = np.asarray(im)[..., 3]
    ys_, xs_ = np.where(a_ > 3)
    bx0, by0 = int(xs_.min()) - 8, int(ys_.min()) - 8
    bx1, by1 = int(xs_.max()) + 9, int(ys_.max()) + 9
    canvas = Image.new("RGBA", (bx1 - bx0, by1 - by0))
    canvas.paste(im.crop((bx0, by0, bx1, by1)), (0, 0))
    jparts[nm] = dict(img=canvas, x0=bx0, y0=by0)
ax_, ay_, rim_y = apex_c * j_scale, apex_r * j_scale, rim_r * j_scale
bell_p, arms_p = jparts["bell"], jparts["arms"]
parts = dict(bell=dict(uri=save(bell_p["img"], "jelly_bell.png", optimize=True), w=bell_p["img"].width,
                       h=bell_p["img"].height, x=round(bell_p["x0"] - ax_, 1), y=round(bell_p["y0"] - ay_, 1)),
             arms=dict(uri=save(arms_p["img"], "jelly_arms.png", optimize=True), w=arms_p["img"].width,
                       h=arms_p["img"].height, x=round(arms_p["x0"] - ax_, 1), y=round(arms_p["y0"] - rim_y, 1)))
j_rim = round(rim_y - ay_, 1)
j_len = arms_p["y0"] + arms_p["img"].height - ay_                  # apex to the arms' tips, px at size 1
print(f"jelly: bell {parts['bell']['w']}x{parts['bell']['h']}, arms {parts['arms']['w']}x{parts['arms']['h']}, "
      f"rim {j_rim} px below the apex, {j_len:.0f} px long")


def swarm(group, count, size, fade, y, cloud, stagger):
    reach = JELLY["bell_w"] * size[1]
    return dict(species="jelly", group=group, mode="swarm", swarm="moon", count=count, frames=1, loop=True,
                flap=1.0, opacity=1.0, w=JELLY["bell_w"], h=round(j_len), parts=parts, rim=j_rim,
                pulse=JELLY["pulse"], size=size, fade=fade, y=[round(y[0] * TANK_H), round(y[1] * TANK_H)],
                cloud=cloud, stagger=stagger, speed=[22, 34], pause=[150, 360], first_delay=[40, 120],
                span=[round(-reach - 60), round(TANK_W + PAN * PF[group] + reach + 60)])


# the far ones keep to open water above the distant reef line (about 0.44 of the height)
fish.append(swarm("far", 6, [0.40, 0.65], [0.45, 0.70], (0.12, 0.34), 700, 6))
fish.append(swarm("mid", 3, [0.80, 1.05], [0.80, 0.92], (0.16, 0.42), 900, 8))

# ---- light ripples: two tiling sheets sliding opposite ways along the bottom -----------------
CT_W, CT_H = 960, TANK_H // 2
ripple_layers = []
for i, (dx, period) in enumerate([(CT_W, 38.0), (-CT_W, 47.0)]):
    uri = save(caustic_tile(CT_W, CT_H, seed=i + 1), f"ripples_{i}.png", optimize=True)
    ripple_layers.append(dict(type="slide", pf=1.0, uri=uri, w=CT_W, h=CT_H, y=TANK_H - CT_H, x0=-CT_W,
                              count=math.ceil((WW + 2 * CT_W) / CT_W) + 1, dx=dx, period=period,
                              opacity=0.3))   # 0.55 read as a white net over the reef on Francis (2026-11-25)

# ---- sunbeams: drawn over the reef fish, so a fish passing through a beam is lit by it --------
beam_uris = [save(sunbeam(480, TANK_H, seed=s), f"beam_{s}.png", optimize=True) for s in range(3)]
rays = []
x = -260.0
while x < WW:
    rays.append(dict(uri=beam_uris[len(rays) % 3], x=round(x), y=0, w=480, h=TANK_H, period=rr(9, 17),
                     min=0.12, max=rr(0.5, 0.75), phase=rr(0, 6.28)))
    x += rr(380, 620)

# ---- close-up corals at the front, sharp, sliding past faster than the reef -------------------
FRONT_PF = 1.35
front_items = []
fronts = ["front_tall_a", "front_low_a", "front_tall_b", "front_low_b"]
reach_f = TANK_W + PAN * FRONT_PF
for k, nm in enumerate(fronts):
    im = cut_white(os.path.join(SRC, nm + ".png"), max_hole=60)        # branch gaps stay see-through
    wide = im.width / im.height > 1.4                                  # low clusters stay low
    hgt = round(TANK_H * (rr(0.22, 0.28) if wide else rr(0.36, 0.46)))
    im = im.resize((round(im.width * hgt / im.height), hgt), Image.LANCZOS)
    if k % 2:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    im = in_water(im, water, 0.10, sat=0.9, top=0.92, bottom=0.62)
    cx = (k + 0.5) / len(fronts) * reach_f + rr(-0.12, 0.12) * reach_f / len(fronts)
    front_items.append(dict(uri=save(im, f"front_{k}.png", optimize=True), x=round(cx - im.width / 2),
                            y=TANK_H - hgt + round(hgt * 0.10), w=im.width, h=im.height))

# ---- the layer list, back to front ----------------------------------------------------------
layers += [
    dict(type="fish", pf=PF["far"], group="far"),
    dict(type="fish", pf=PF["behind"], group="behind"),
    dict(type="image", pf=1.0, items=reef_items),
    dict(type="sway", pf=1.0, items=sway_items + [anem_back]),
    dict(type="image", pf=1.0, items=front_patches),
    *ripple_layers,
    dict(type="fish", pf=PF["host"], group="host"),
    dict(type="sway", pf=1.0, items=[anem_front]),
    dict(type="fish", pf=PF["mid"], group="mid"),
    dict(type="fish", pf=PF["near"], group="near"),
    dict(type="rays", pf=1.0, items=rays),
    dict(type="image", pf=FRONT_PF, items=front_items),
    dict(type="snow", pf=1.3, uri=save(soft_dot(16), "speck.png"), count=50, x=[0, round(TANK_W + PAN * 1.3)],
         y0=-20, y1=TANK_H + 20, fall=[70, 110], size=[3, 9], wobble=14, opacity=0.55),
]

tank = dict(
    screen=[1920, 1080], tank=[TANK_W, TANK_H],
    pan=dict(period=PAN_PERIOD, dist=PAN, keys=48),
    drift=dict(period=900.0, points=DRIFT),
    flap_tick=0.05, cameo_soon=False, swim=SWIM, sway_keys=SWAY["keys"],
    dimming=dict(dawn=[7.0, 8.0], dusk=[21.0, 22.0], overlay=0.62, rays_off=0.9, slow=0.45, force=-1),
    layers=layers, fish=fish)
with open(os.path.join(DATA, "tank.json"), "w") as fh:
    json.dump(tank, fh, separators=(",", ":"))

pkg = sum(os.path.getsize(os.path.join(IMG, f)) for f in os.listdir(IMG))
posters = sum(f["count"] * (2 if f["mode"] == "swarm" else len(f["parts"]) * 2 if "parts" in f else f["frames"])
              for f in fish)
print(f"reef {WW}x{TANK_H}, pan {PAN}px over {PAN_PERIOD:.0f}s; {len(os.listdir(IMG))} images, "
      f"{pkg / 2**20:.1f} MB on disk, {tex_bytes / 2**20:.0f} MB as textures; "
      f"{sum(f['count'] for f in fish)} animals, {posters} fish posters")
