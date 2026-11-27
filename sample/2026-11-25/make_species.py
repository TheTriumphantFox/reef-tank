#!/usr/bin/env python3
"""Cut out the photo-real Reef Tank cast and bend each one into a swim cycle (2026-11-25).

  python3 make_species.py NAME=RENDER.png:STYLE [...]      STYLE: tail, tail_short, wave, glide

Writes into ./out/species/: NAME_cut.png, NAME_swim.png (all frames on water blue), and
cast.jpg (every cut-out at its tank size, side by side, for checking by eye).
Tank sizes are the nearest-fish widths on the 1920 screen, from the drawn tank's proportions.
"""
import os
import sys

from PIL import Image

from fishkit import cut_white, frame_sheet, to_img, swim_frames

WIDTH = {"bluetang": 300, "yellowtang": 260, "clown": 190, "gramma": 150, "butterfly": 250,
         "chromis": 120, "turtle": 620, "eel": 760}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "species")
os.makedirs(OUT, exist_ok=True)

cast = []
for arg in sys.argv[1:]:
    name, rest = arg.split("=", 1)
    path, style = rest.rsplit(":", 1)
    cut = cut_white(path)
    w = WIDTH.get(name, 250)
    cut = cut.resize((w, max(8, round(cut.height * w / cut.width))), Image.LANCZOS)
    cut.save(os.path.join(OUT, f"{name}_cut.png"))
    frames = swim_frames(cut, 16, style)
    frame_sheet(frames).save(os.path.join(OUT, f"{name}_swim.png"))
    cast.append((name, to_img(frames[0])))
    print(f"{name}: {cut.width}x{cut.height}, style {style}")

if cast:
    gap = 30
    W = sum(im.width for _, im in cast) + gap * (len(cast) + 1)
    H = max(im.height for _, im in cast) + 2 * gap
    sheet = Image.new("RGBA", (W, H), (40, 90, 140, 255))
    x = gap
    for _, im in cast:
        sheet.alpha_composite(im, (x, (H - im.height) // 2))
        x += im.width + gap
    sheet.convert("RGB").save(os.path.join(OUT, "cast.jpg"), quality=90)
