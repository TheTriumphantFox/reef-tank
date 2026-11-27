#!/usr/bin/env python3
"""Take the six swaying pieces and the old clownfish anemone out of the reef panorama (v3 step 3,
2026-11-27), so the plate behind each moving piece is reef and water, not a frozen copy of it.

Reads art/photo_src/reef_panorama.png (2560x720) and the hole mask from art/coral_parts.py (drawn on
the 3925x1104 plate, scaled down here). Each hole is filled with LaMa (big-lama.pt through spandrel)
in its own crop with plenty of reef around it; only the hole changes, blended over 2 px.

Run with ComfyUI's python (torch, spandrel) on GPU 0, with the nop2p preload as ComfyUI uses:
  CUDA_VISIBLE_DEVICES=0 LD_PRELOAD=~/AI/ComfyUI/tools/nop2p/libnop2p.so \
      ~/AI/ComfyUI/.venv-cu126/bin/python art/reef_inpaint.py
writes art/photo_src/reef_parts/reef_clean.png (and before_after.jpg, to look at)
"""
import os

import numpy as np
import torch
from PIL import Image
from scipy import ndimage
from spandrel import ModelLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = os.path.join(ROOT, "art", "photo_src", "reef_parts")
LAMA = os.path.expanduser("~/AI/ComfyUI/models/inpaint/big-lama.pt")

src = Image.open(os.path.join(ROOT, "art", "photo_src", "reef_panorama.png")).convert("RGB")
W, H = src.size
img = np.asarray(src).astype(np.float32) / 255
hole_plate = Image.open(os.path.join(PARTS, "hole_plate.png"))
hole = np.asarray(hole_plate.resize((W, H), Image.BILINEAR)) > 20
hole = ndimage.binary_dilation(hole, iterations=3)      # no halo of the old piece left round the fill

dev = "cuda" if torch.cuda.is_available() else "cpu"
model = ModelLoader().load_from_file(LAMA).model.eval().to(dev)
out = img.copy()
lab, n = ndimage.label(hole)
for i, sl in enumerate(ndimage.find_objects(lab), 1):
    y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
    # context: the hole's own size again on every side, at least 96 px, in multiples of 8
    m = max(96, y1 - y0, x1 - x0)
    cy0, cy1 = max(0, y0 - m), min(H, y1 + m)
    cx0, cx1 = max(0, x0 - m), min(W, x1 + m)
    cy1 = cy0 + (cy1 - cy0) // 8 * 8
    cx1 = cx0 + (cx1 - cx0) // 8 * 8
    crop = img[cy0:cy1, cx0:cx1]
    hm = (lab[cy0:cy1, cx0:cx1] == i).astype(np.float32)
    with torch.no_grad():
        t = torch.from_numpy(crop).permute(2, 0, 1)[None].to(dev)
        mk = torch.from_numpy(hm)[None, None].to(dev)
        fill = model(t * (1 - mk), mk)[0].permute(1, 2, 0).clamp(0, 1).cpu().numpy()
    fill = fill[:cy1 - cy0, :cx1 - cx0]
    blend = ndimage.gaussian_filter(hm, 1.0)[..., None]
    out[cy0:cy1, cx0:cx1] = out[cy0:cy1, cx0:cx1] * (1 - blend) + fill * blend
    print(f"hole {i}: x {x0}..{x1}, y {y0}..{y1}, crop {cx1 - cx0}x{cy1 - cy0}")

Image.fromarray((out * 255).round().astype(np.uint8)).save(os.path.join(PARTS, "reef_clean.png"))

# before / after, each hole with its context, before above after
tiles = []
for sl in ndimage.find_objects(lab):
    y0, y1 = max(0, sl[0].start - 40), min(H, sl[0].stop + 40)
    x0, x1 = max(0, sl[1].start - 40), min(W, sl[1].stop + 40)
    a = Image.fromarray((img[y0:y1, x0:x1] * 255).astype(np.uint8))
    b = Image.fromarray((out[y0:y1, x0:x1] * 255).astype(np.uint8))
    z = 260 / a.height
    sz = (round(a.width * z), 260)
    t = Image.new("RGB", (sz[0], 524), (20, 20, 20))
    t.paste(a.resize(sz, Image.LANCZOS), (0, 0))
    t.paste(b.resize(sz, Image.LANCZOS), (0, 264))
    tiles.append(t)
sheet = Image.new("RGB", (sum(t.width + 8 for t in tiles), 524), (20, 20, 20))
x = 0
for t in tiles:
    sheet.paste(t, (x, 0))
    x += t.width + 8
sheet.save(os.path.join(PARTS, "before_after.jpg"), quality=90)
print("LaMa on", dev, "->", os.path.join(PARTS, "reef_clean.png"))
