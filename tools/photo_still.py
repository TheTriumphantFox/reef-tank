#!/usr/bin/env python3
"""Stills of the photo-real Reef Tank, stacked from channel/data/tank.json and channel/images/ the
way channel/components/AquariumScene.brs stacks them: each layer shifted by the pan times its
parallax factor. Fish are put at random spots on their routes (frame 0), the eel half out, the
clownfish in their box. Motion is checked on the Roku itself; this shows placement and layering.

  python3 tools/photo_still.py [--level 0..1]      writes build/photo_still_{0,50,100}.jpg
                                                  and build/turtle_stroke.jpg (the turtle at 8 points
                                                  of one stroke, both ways, posed as the Roku poses it)
                                                  and build/sway_check.jpg (each swaying piece: the photo,
                                                  then leaning its furthest each way, 2x)
                                                  and build/jelly_pulse.jpg (a moon jelly through one pulse)
"""
import argparse
import json
import math
import os
import random

import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "art"))
from photokit import jelly_pose, stroke_pose, sway_pose  # noqa: E402
CH = os.path.join(ROOT, "channel")
ap = argparse.ArgumentParser()
ap.add_argument("--level", type=float, default=0.0, help="0 = day, 1 = full night")
a = ap.parse_args()
cfg = json.load(open(os.path.join(CH, "data", "tank.json")))
SW, SH = cfg["screen"]
_cache = {}


def load(uri):
    if uri not in _cache:
        _cache[uri] = Image.open(os.path.join(CH, uri.replace("pkg:/", ""))).convert("RGBA")
    return _cache[uri]


def paste(canvas, uri, x, y, w=None, h=None, opacity=1.0):
    im = load(uri)
    if w and h and (w, h) != im.size:
        im = im.resize((round(w), round(h)))
    if opacity < 1:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: round(v * opacity)))
    canvas.alpha_composite(im, (round(x), round(y))) if 0 <= x and 0 <= y else canvas.paste(
        Image.alpha_composite(canvas.crop((round(x), round(y), round(x) + im.width, round(y) + im.height)), im),
        (round(x), round(y)))


def posed_turtle(f, u, d):
    """The turtle puppet at place u of its stroke, facing d ("l" or "r"), the way planPuppet poses
    it on the Roku. Returns (image, x, y): where the frame's top-left lands in the image."""
    st, M = f["stroke"], 200
    pose = stroke_pose(u, st)
    sign = 1 if d == "l" else -1
    W, H = f["w"] + 2 * M, f["h"] + 2 * M
    out = Image.new("RGBA", (W, H))
    for p in f["parts"]:
        q = p[d]
        layer = Image.new("RGBA", (W, H))
        drop = pose["drop"] if p["part"] == "far" else 0
        layer.alpha_composite(load(q["uri"]), (M + q["x"], M + q["y"] + round(drop)))
        ang = {"near": pose["near"], "far": pose["far"]}.get(p["part"], 0) * sign
        if ang:
            layer = layer.rotate(math.degrees(ang), resample=Image.BICUBIC,
                                 center=(M + q["x"] + q["cx"], M + q["y"] + q["cy"] + drop))
        out.alpha_composite(layer)
    pcx = f["pitch_c"][0] if d == "l" else f["w"] - f["pitch_c"][0]
    out = out.rotate(math.degrees(pose["pitch"] * sign), resample=Image.BICUBIC, center=(M + pcx, M + f["pitch_c"][1]))
    return out, M, M - pose["lift"]


def xform(im, cx, cy, ang, sx=1.0, sy=1.0):
    """Turn (counterclockwise on screen, as the Roku does for positive radians) and scale an image
    about (cx, cy), keeping its size."""
    co, si = math.cos(ang), math.sin(ang)
    a_, b_, d_, e_ = co / sx, -si / sx, si / sy, co / sy
    return im.transform(im.size, Image.AFFINE, (a_, b_, cx - a_ * cx - b_ * cy, d_, e_, cy - d_ * cx - e_ * cy),
                        resample=Image.BICUBIC)


def posed_sway(it, u, M=40):
    """A swaying piece at place u of its loop, the way addSway poses it on the Roku. Returns the
    image; its top-left lands at (it.x - M, it.y - M)."""
    base, crown, sc = sway_pose(u, it)
    out = Image.new("RGBA", (it["w"] + 2 * M, it["h"] + 2 * M))
    out.alpha_composite(load(it["uri"]), (M, M))
    cr = it.get("crown")
    if cr:
        lay = Image.new("RGBA", out.size)
        lay.alpha_composite(load(cr["uri"]), (M + cr["x"], M + cr["y"]))
        out.alpha_composite(xform(lay, M + cr["x"] + cr["cx"], M + cr["y"] + cr["cy"], crown))
    return xform(out, M + it["cx"], M + it["cy"], base, sc[0], sc[1])


def posed_jelly(f, u, th=0.0, size=1.0, M=60):
    """A moon jelly at place u of a pulse, heading th, the way planJelly poses it on the Roku.
    Returns (image, ax, ay): where its apex would be at size 1 (the Roku sizes and turns it about
    the bell's middle, as here)."""
    bell_s, arms_s, _ = jelly_pose(u, f["pulse"])
    bp, ap = f["parts"]["bell"], f["parts"]["arms"]
    W = int(max(bp["w"], ap["w"]) + 2 * M)
    H = int(f["h"] + 2 * M + 60)
    cx, cy = W / 2, M
    arms = Image.new("RGBA", (W, H))
    arms.alpha_composite(load(ap["uri"]), (round(cx + ap["x"]), round(cy + f["rim"] + ap["y"])))
    out = xform(arms, cx, cy + f["rim"], 0.0, arms_s[0], arms_s[1])
    out.alpha_composite(load(bp["uri"]), (round(cx + bp["x"]), round(cy + bp["y"])))
    out = xform(out, cx, cy, 0.0, bell_s[0], bell_s[1])
    return xform(out, cx, cy + bp["h"] * 0.5, th, size, size), cx, cy


def fish_img(species, d):
    """Frame 0 of a fish facing d: the pictures face left; the Roku mirrors them to face right."""
    im = load(f"pkg:/images/fish_{species}_l0.png")
    return im.transpose(Image.FLIP_LEFT_RIGHT) if d == "r" else im


def paste_img(canvas, im, x, y):
    """alpha_composite that allows the image to hang off the top or left edge."""
    x, y = round(x), round(y)
    cx, cy = max(-x, 0), max(-y, 0)
    cx1, cy1 = min(im.width, canvas.width - x), min(im.height, canvas.height - y)
    if cx1 <= cx or cy1 <= cy:
        return                                       # wholly off the canvas
    canvas.alpha_composite(im.crop((cx, cy, cx1, cy1)), (x + cx, y + cy))


rng = random.Random(3)
os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
for frac in (0.0, 0.5, 1.0):
    off = cfg["pan"]["dist"] * frac
    canvas = Image.new("RGBA", (SW, SH), (6, 36, 72, 255))
    for L in cfg["layers"]:
        dx = -off * L.get("pf", 0)
        if L["type"] == "image":
            for it in L["items"]:
                paste(canvas, it["uri"], it["x"] + dx, it["y"], it["w"], it["h"])
        elif L["type"] == "sway":
            for it in L["items"]:
                paste_img(canvas, posed_sway(it, 0.0), it["x"] - 40 + dx, it["y"] - 40)
        elif L["type"] == "slide":
            for i in range(L["count"]):
                paste(canvas, L["uri"], L["x0"] + i * L["w"] + dx, L["y"], L["w"], L["h"], L["opacity"])
        elif L["type"] == "rays":
            for it in L["items"]:
                o = (it["min"] + it["max"]) / 2 * (1 - cfg["dimming"]["rays_off"] * a.level)
                paste(canvas, it["uri"], it["x"] + dx, it["y"], it["w"], it["h"], o)
        elif L["type"] == "snow":
            for _ in range(L["count"] // 2):
                s = rng.uniform(*L["size"])
                paste(canvas, L["uri"], rng.uniform(*L["x"]) + dx, rng.uniform(0, SH), s, s, L["opacity"])
        elif L["type"] == "fish":
            for f in cfg["fish"]:
                if f["group"] != L["group"]:
                    continue
                for _ in range(f["count"]):
                    d = rng.choice("lr")
                    if f["mode"] == "swarm":
                        im, ax, ay = posed_jelly(f, rng.random(), rng.uniform(-0.3, 0.3), rng.uniform(*f["size"]))
                        a_ = im.getchannel("A").point(lambda v, o=rng.uniform(*f["fade"]): round(v * o))
                        im.putalpha(a_)
                        x = rng.uniform(off * L["pf"], off * L["pf"] + SW)
                        paste_img(canvas, im, x + dx - ax, rng.uniform(*f["y"]) - ay)
                        continue
                    if f["mode"] == "puppet":
                        im, mx, my = posed_turtle(f, rng.random(), d)
                        x = rng.uniform(off * L["pf"], off * L["pf"] + SW - f["w"])
                        y = rng.uniform(*f["y"])
                        canvas.alpha_composite(im, (round(x + dx - mx), round(y - my))) if x + dx - mx >= 0 \
                            and y - my >= 0 else paste_img(canvas, im, x + dx - mx, y - my)
                        continue
                    if f["mode"] == "school":
                        if _ > 0:
                            continue                                    # the whole school at once
                        cx = rng.uniform(off * L["pf"] + 200, off * L["pf"] + SW - 200)
                        cy = rng.uniform(*f["y"])
                        for k in range(f["count"]):
                            a_, r_ = rng.uniform(0, 6.2832), math.sqrt(rng.random())
                            fx = cx + f["formation"][0] * r_ * math.cos(a_)
                            fy = cy + f["formation"][1] * r_ * math.sin(a_)
                            paste_img(canvas, fish_img(f["species"], d), fx + dx, fy)
                        continue
                    if f["mode"] == "cross":
                        x = rng.uniform(off * L["pf"], off * L["pf"] + SW)    # somewhere on screen
                        y = rng.uniform(*f["y"])
                    elif f["mode"] == "host":
                        b = f["box"]
                        x, y = rng.uniform(b[0], b[2]), rng.uniform(b[1], b[3])
                    else:                                                       # peek: half out
                        x, y, d = f["hidden"][0] + f["reach"][1] * 0.8, f["hidden"][1], "r"
                    paste_img(canvas, fish_img(f["species"], d), x + dx, y)
    if a.level > 0:
        night = Image.new("RGBA", (SW, SH), (2, 8, 26, round(255 * cfg["dimming"]["overlay"] * a.level)))
        canvas.alpha_composite(night)
    out = os.path.join(ROOT, "build", f"photo_still_{round(frac * 100)}.jpg")
    canvas.convert("RGB").save(out, quality=90)
    print("wrote", out)

# the turtle's stroke: 8 points of one stroke, facing left (top row) and right (bottom row), each in
# its unrotated frame (thin box); the dashed line in each cell is where the screen top would be
# with the path at its highest and the tank drifted fully up.
for f in cfg["fish"]:
    if f["mode"] != "puppet":
        continue
    cw, chh = f["w"] + 200, f["h"] + 200
    sheet = Image.new("RGBA", (cw * 4, chh * 4), (16, 64, 112, 255))
    from PIL import ImageDraw
    dr = ImageDraw.Draw(sheet)
    top_gap = f["y"][0] - f["bob"][1] + min(p[1] for p in cfg["drift"]["points"])   # frame top below screen top
    for row, d in enumerate(("l", "r")):
        for k in range(8):
            im, mx, my = posed_turtle(f, k / 8, d)
            cx0, cy0 = (k % 4) * cw, (row * 2 + k // 4) * chh
            ox, oy = cx0 + 100, cy0 + 100
            sheet.alpha_composite(im.crop((mx - 100, mx - 100, mx - 100 + cw, mx - 100 + chh)), (cx0, cy0 - round(my - mx)))
            dr.rectangle((ox, oy, ox + f["w"], oy + f["h"]), outline=(255, 255, 255, 90))
            sy = oy - top_gap
            if sy > cy0:
                for xx in range(cx0, cx0 + cw, 12):
                    dr.line((xx, sy, xx + 6, sy), fill=(255, 80, 80, 255))
            dr.text((cx0 + 6, cy0 + 6), f"{d} u={k / 8:.3f}", fill=(255, 255, 255, 255))
    out = os.path.join(ROOT, "build", "turtle_stroke.jpg")
    sheet.convert("RGB").save(out, quality=90)
    print("wrote", out)

# the swaying pieces: each row is one piece, 2x; first the photo (the original panorama), then the
# tank at the moments the piece leans furthest each way (base plus crown). Only the reef, the pieces
# and what stands in front of them are drawn: no fish, light or ripples.
sway_layers = [L for L in cfg["layers"] if L["type"] == "sway"]
if sway_layers:
    from PIL import ImageDraw
    tw, th = cfg["pan"]["dist"] + cfg["tank"][0], cfg["tank"][1]
    world = Image.new("RGBA", (tw + 1, th), (6, 36, 72, 255))
    seen = 0
    for L in cfg["layers"]:
        if L["type"] == "image" and seen < 2:            # the plate and the reef cut-out
            for it in L["items"]:
                paste(world, it["uri"], it["x"], it["y"], it["w"], it["h"])
            seen += 1
    rest = [L for L in cfg["layers"] if L["type"] in ("sway", "image") and L["pf"] == 1.0][2:]   # pieces, front patches, front tentacles

    def world_at(u):
        w = world.copy()
        for L in rest:
            for it in L["items"]:
                if L["type"] == "sway":
                    paste_img(w, posed_sway(it, u), it["x"] - 40, it["y"] - 40)
                else:
                    paste(w, it["uri"], it["x"], it["y"], it["w"], it["h"])
        return w

    orig = Image.open(os.path.join(ROOT, "art", "photo_src", "reef_panorama.png")).convert("RGBA").resize((tw + 1, th), Image.LANCZOS)
    us = [k / 48 for k in range(48)]
    frames = {}
    rows = []
    for it in sway_layers[0]["items"]:
        tip = [sway_pose(u, it)[0] + sway_pose(u, it)[1] for u in us]
        u_lo, u_hi = us[tip.index(min(tip))], us[tip.index(max(tip))]
        box = (it["x"] - 30, it["y"] - 30, it["x"] + it["w"] + 30, it["y"] + it["h"] + 30)
        cells = [orig.crop(box)]
        for u in (u_lo, u_hi):
            if u not in frames:
                frames[u] = world_at(u)
            cells.append(frames[u].crop(box))
        cw, chh = cells[0].width * 2, cells[0].height * 2
        row = Image.new("RGB", (cw * 3 + 20, chh), (20, 20, 20))
        for k, c in enumerate(cells):
            row.paste(c.convert("RGB").resize((cw, chh), Image.LANCZOS), (k * (cw + 10), 0))
        ImageDraw.Draw(row).text((6, 6), f"{it['name']}  photo | u={u_lo:.2f} | u={u_hi:.2f}", fill=(255, 255, 0))
        rows.append(row)
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 10 for r in rows)), (20, 20, 20))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 10
    out = os.path.join(ROOT, "build", "sway_check.jpg")
    sheet.save(out, quality=88)
    print("wrote", out, sheet.size)

# a moon jelly through one pulse: 8 points of it, size 1, over plain water; the thin line is where
# the apex starts, the dots how far it has glided (as a share of one push)
for f in cfg["fish"]:
    if f["mode"] != "swarm":
        continue
    from PIL import ImageDraw
    cells = []
    for k in range(8):
        u = k / 8
        im, ax, ay = posed_jelly(f, u)
        cell = Image.new("RGBA", im.size, (16, 64, 112, 255))
        cell.alpha_composite(im)
        dr = ImageDraw.Draw(cell)
        dr.line((0, ay, cell.width, ay), fill=(255, 255, 255, 90))
        g = jelly_pose(u, f["pulse"])[2]
        dr.ellipse((ax - 4, ay - g * f["pulse"]["push"] - 4, ax + 4, ay - g * f["pulse"]["push"] + 4), fill=(255, 220, 0, 255))
        dr.text((6, 6), f"u={u:.3f}", fill=(255, 255, 255, 255))
        cells.append(cell)
    sheet = Image.new("RGB", (sum(c.width for c in cells), cells[0].height), (0, 0, 0))
    x = 0
    for c in cells:
        sheet.paste(c.convert("RGB"), (x, 0))
        x += c.width
    out = os.path.join(ROOT, "build", "jelly_pulse.jpg")
    sheet.save(out, quality=90)
    print("wrote", out)
    break
