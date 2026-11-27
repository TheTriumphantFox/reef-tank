#!/usr/bin/env python3
"""The six swaying pieces of the reef (v3 step 3, 2026-11-27): where they are on the reef plate,
where each one turns, and what stands in front of it.

All coordinates are reef-plate pixels (the 3925x1104 plate make_photo.py builds from the 2560x720
panorama), traced by eye on gridded 2-5x close-ups. Outlines are loose on purpose: they bound the
piece and the LaMa hole; the piece's own edge comes from the matte in make_photo.py.

  hole   the outline: what LaMa fills (art/reef_inpaint.py) and the most the piece can cover
  pivot  where the piece turns (its holdfast or foot)
  joint  for the tall fans: the height of the bend; the crown above it turns about this point on top
         of the base's turn, a little later, so the top trails like something in a current
  front  outlines of what stands in front of the piece in the photo (rock, algae); drawn again over
         the moving piece so it stays behind them
  key    which colour the piece is, so rock inside the outline is never cut out with it
  shape  (pale fan only) a tight outline that is the piece, where colour can't tell it from the reef

  python3 art/coral_parts.py       writes art/photo_src/reef_parts/ (parts.json, hole masks, check.png)
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "art", "photo_src", "reef_parts")
PLATE = (3925, 1104)     # make_photo.py's plate size; checked against the panorama below

PIECES = [
    dict(name="anem_small", what="small pink anemone", key="pink",
         hole=[(333, 852), (362, 846), (398, 858), (418, 884), (414, 916), (398, 936), (366, 942),
               (340, 937), (329, 906)],
         pivot=(362, 934)),
    dict(name="fan_pale", what="pale sea fan", key="pale",
         hole=[(570, 438), (598, 424), (640, 424), (668, 442), (676, 500), (668, 560), (652, 600),
               (615, 606), (588, 592), (574, 542), (566, 484)],
         # the matte can't tell this grey fan from the grey reef behind it, so it is this tight outline
         shape=[(586, 440), (615, 430), (645, 436), (660, 458), (662, 490), (650, 505), (642, 525), (645, 550),
                (640, 575), (628, 598), (618, 598), (612, 575), (592, 556), (578, 520), (575, 480)],
         pivot=(624, 600), joint=(624, 515),
         front=[[(662, 470), (720, 440), (722, 625), (652, 625), (660, 560)],      # the tower's left edge
                [(570, 590), (680, 585), (690, 625), (565, 625)]]),                 # reef over its foot
    dict(name="fan_red", what="red sea fan", key="red",
         hole=[(1298, 700), (1330, 678), (1390, 672), (1422, 680), (1456, 703), (1480, 735), (1476, 772),
               (1456, 802), (1400, 808), (1330, 802), (1298, 772)],
         pivot=(1396, 800),
         front=[[(1290, 792), (1360, 786), (1420, 790), (1484, 782), (1492, 835), (1288, 835)]]),
    dict(name="fan_purple_a", what="purple sea fan above the clowns", key="purple",
         hole=[(2293, 330), (2330, 314), (2390, 310), (2470, 308), (2532, 316), (2582, 330), (2604, 360),
               (2628, 420), (2622, 482), (2602, 532), (2562, 562), (2500, 578), (2440, 572), (2400, 545),
               (2348, 522), (2306, 492), (2292, 430)],
         pivot=(2405, 520), joint=(2440, 430),
         front=[[(2262, 282), (2482, 282), (2470, 386), (2442, 372), (2402, 346), (2352, 336), (2302, 346),
                 (2262, 362)],                                                       # rock overhang, top left
                [(2330, 502), (2380, 490), (2422, 505), (2482, 540), (2492, 602), (2330, 602)]]),   # algae
    dict(name="fan_purple_b", what="purple sea fan at the right end", key="purple",
         hole=[(3333, 450), (3360, 424), (3400, 416), (3450, 420), (3492, 438), (3534, 466), (3528, 560),
               (3502, 612), (3462, 642), (3420, 652), (3374, 632), (3344, 582), (3328, 520)],
         pivot=(3430, 645), joint=(3430, 540),
         front=[[(3328, 562), (3360, 546), (3402, 554), (3422, 600), (3428, 668), (3298, 668), (3298, 572)],  # boulder
                [(3298, 448), (3330, 458), (3342, 520), (3336, 562), (3298, 562)]]),                        # rock edge
]

# The clownfish's anemone is not cut: it goes, and a new H3 one takes its place (make_photo.py).
OLD_ANEMONE = [(2526, 690), (2560, 678), (2620, 680), (2692, 688), (2708, 720), (2702, 762), (2662, 782),
               (2658, 818), (2608, 818), (2602, 788), (2540, 788), (2526, 760)]
ANEMONE_FOOT = (2635, 812)      # where the new anemone's foot stands


def poly_mask(pts, size, grow=0, soft=0.0):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in pts], fill=255)
    a = np.asarray(m) > 127
    if grow:
        a = ndimage.binary_dilation(a, iterations=grow)
    a = a.astype(np.float32)
    return ndimage.gaussian_filter(a, soft) if soft else a


def main():
    os.makedirs(OUT, exist_ok=True)
    pano = Image.open(os.path.join(ROOT, "art", "photo_src", "reef_panorama.png")).convert("RGB")
    plate = pano.resize((round(pano.width * PLATE[1] / pano.height), PLATE[1]), Image.LANCZOS)   # as make_photo.py
    assert plate.size == PLATE, plate.size
    hole = np.zeros(PLATE[::-1], np.float32)
    for p in PIECES:
        hole = np.maximum(hole, poly_mask(p["hole"], PLATE))
    hole = np.maximum(hole, poly_mask(OLD_ANEMONE, PLATE))
    Image.fromarray((hole * 255).astype(np.uint8)).save(os.path.join(OUT, "hole_plate.png"))
    json.dump(dict(plate=PLATE, pieces=PIECES, old_anemone=OLD_ANEMONE, anemone_foot=ANEMONE_FOOT),
              open(os.path.join(OUT, "parts.json"), "w"), indent=1)

    # check picture: holes tinted yellow, fronts tinted blue, pivots red, joints green
    arr = np.asarray(plate).astype(np.float32)
    front = np.zeros_like(hole)
    for p in PIECES:
        for f in p.get("front", []):
            front = np.maximum(front, poly_mask(f, PLATE))
    ov = arr * (1 - 0.35 * hole[..., None]) + np.array([255, 230, 0]) * 0.35 * hole[..., None]
    ov = ov * (1 - 0.35 * front[..., None]) + np.array([40, 90, 255]) * 0.35 * front[..., None]
    chk = Image.fromarray(ov.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(chk)
    for p in PIECES:
        d.line([tuple(q) for q in p["hole"]] + [tuple(p["hole"][0])], fill=(255, 230, 0), width=2)
        x, y = p["pivot"]
        d.ellipse((x - 7, y - 7, x + 7, y + 7), outline=(255, 40, 40), width=3)
        if "joint" in p:
            x, y = p["joint"]
            d.ellipse((x - 7, y - 7, x + 7, y + 7), outline=(40, 255, 80), width=3)
    x, y = ANEMONE_FOOT
    d.ellipse((x - 7, y - 7, x + 7, y + 7), outline=(255, 40, 255), width=3)
    tiles = []
    for p in PIECES + [dict(hole=OLD_ANEMONE)]:
        xs = [q[0] for q in p["hole"]]
        ys = [q[1] for q in p["hole"]]
        x0, y0, x1, y1 = min(xs) - 50, min(ys) - 50, max(xs) + 50, max(ys) + 50
        t = chk.crop((x0, y0, x1, y1))
        z = 300 / t.height
        tiles.append(t.resize((round(t.width * z), 300), Image.LANCZOS))
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + 10 * len(tiles), 300), (20, 20, 20))
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 10
    sheet.save(os.path.join(OUT, "check.png"))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
