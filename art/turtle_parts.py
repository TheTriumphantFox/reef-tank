#!/usr/bin/env python3
"""Split the turtle render (art/photo_src/turtle.png, facing left) into a puppet: body, near front
flipper and far front flipper, for the live stroke on the Roku (v3 step 1, 2026-11-27).

Hand masks: the outlines below were traced on gridded close-ups of the 1344x768 render, in its own
pixels. Where a flipper lies against the white background the outline is loose on purpose (the
cut-out's own alpha makes the edge); where it lies over the shell or head it follows the edge.

  python3 art/turtle_parts.py            writes art/photo_src/turtle_parts/ (masks, parts.json, check.png)

The shell under the near flipper is filled afterwards (art/turtle_inpaint.py) into body_filled.png.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "art", "photo_src", "turtle.png")
OUT = os.path.join(ROOT, "art", "photo_src", "turtle_parts")

# Near front flipper (in front of everything): from the root cut at the shoulder, up the leading
# edge to the tip, back down the trailing edge over the shell.
NEAR = [(652, 448), (650, 410), (660, 380), (680, 353), (703, 340), (730, 327), (760, 313), (787, 300),
        (820, 287), (837, 280), (870, 257), (900, 242), (930, 222), (960, 200), (1000, 180), (1040, 165),
        (1080, 152), (1120, 146), (1160, 150), (1175, 172), (1160, 188), (1130, 196), (1115, 202),
        (1080, 216), (1050, 228), (1020, 243), (995, 257), (970, 271), (945, 285), (925, 296), (910, 307),
        (887, 327), (860, 342), (833, 355), (807, 367), (787, 377), (767, 388), (753, 398), (747, 410),
        (743, 423), (742, 448)]
# Where it turns: the middle of the root, a little above the cut, so the root stays over the body.
NEAR_PIVOT = (698, 410)

# Far front flipper (behind the head): everything of it above the top of the head. The bottom edge
# follows the head's outline; the rest is loose around the white background.
FAR = [(215, 85), (335, 85), (400, 190), (430, 262), (393, 275), (373, 277), (347, 278), (320, 283),
       (300, 290), (292, 303), (266, 300), (215, 200)]
FAR_PIVOT = (345, 302)
# Its root continues behind the head; a soft dark stub there keeps a gap from opening under the
# head's edge when it turns. Centre and radii in source pixels, colour sampled from the flipper base.
FAR_STUB = dict(c=(345, 300), r=(52, 24))


def poly_mask(pts, size, grow=1, soft=1.2):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    a = np.asarray(m) > 127
    if grow:
        a = ndimage.binary_dilation(a, iterations=grow)
    return ndimage.gaussian_filter(a.astype(np.float32), soft)


def main():
    os.makedirs(OUT, exist_ok=True)
    img = Image.open(SRC).convert("RGB")
    W, H = img.size
    near = poly_mask(NEAR, (W, H))
    far = poly_mask(FAR, (W, H))
    Image.fromarray((near * 255).astype(np.uint8)).save(os.path.join(OUT, "near_mask.png"))
    Image.fromarray((far * 255).astype(np.uint8)).save(os.path.join(OUT, "far_mask.png"))

    # the far flipper's stub colour: the darker half of the flipper just above the head
    arr = np.asarray(img).astype(np.float32)
    band = arr[255:280, 310:390].reshape(-1, 3)
    lum = band.mean(axis=1)
    stub = band[lum < np.median(lum)].mean(axis=0)
    json.dump(dict(size=[W, H], near_pivot=NEAR_PIVOT, far_pivot=FAR_PIVOT, far_stub=FAR_STUB,
                   far_stub_rgb=[round(float(v)) for v in stub]),
              open(os.path.join(OUT, "parts.json"), "w"), indent=1)

    # check picture: near flipper tinted red, far tinted blue, pivots as dots
    ov = arr.copy()
    ov = ov * (1 - 0.45 * near[..., None]) + np.array([255, 40, 40]) * 0.45 * near[..., None]
    ov = ov * (1 - 0.45 * far[..., None]) + np.array([40, 80, 255]) * 0.45 * far[..., None]
    chk = Image.fromarray(ov.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(chk)
    for (x, y) in (NEAR_PIVOT, FAR_PIVOT):
        d.ellipse((x - 5, y - 5, x + 5, y + 5), outline=(255, 255, 0), width=2)
    c, r = FAR_STUB["c"], FAR_STUB["r"]
    d.ellipse((c[0] - r[0], c[1] - r[1], c[0] + r[0], c[1] + r[1]), outline=(0, 200, 255))
    chk.save(os.path.join(OUT, "check.png"))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
