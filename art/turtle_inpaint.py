#!/usr/bin/env python3
"""Fill the turtle's body where the front flippers were cut away (v3 step 1, 2026-11-27).

Reads art/photo_src/turtle.png and the masks from art/turtle_parts.py. The near flipper's area is
filled with LaMa (big-lama.pt, through spandrel); the far flipper's area is plain white background
in the render, so it simply becomes white. Only the masked area changes; the rest is the render.

Run with ComfyUI's python (it has torch and spandrel), on GPU 0:
  CUDA_VISIBLE_DEVICES=0 ~/AI/ComfyUI/.venv-cu126/bin/python art/turtle_inpaint.py
writes art/photo_src/turtle_parts/body_lama.png
"""
import os

import numpy as np
import torch
from PIL import Image
from scipy import ndimage
from spandrel import ModelLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = os.path.join(ROOT, "art", "photo_src", "turtle_parts")
LAMA = os.path.expanduser("~/AI/ComfyUI/models/inpaint/big-lama.pt")

img = np.asarray(Image.open(os.path.join(ROOT, "art", "photo_src", "turtle.png")).convert("RGB")).astype(np.float32) / 255
near = np.asarray(Image.open(os.path.join(PARTS, "near_mask.png"))).astype(np.float32) / 255
far = np.asarray(Image.open(os.path.join(PARTS, "far_mask.png"))).astype(np.float32) / 255

# the hole: the flipper plus a few pixels, so none of its edge halo is left on the shell
hole = ndimage.binary_dilation(near > 0.1, iterations=5)
H, W = hole.shape
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = ModelLoader().load_from_file(LAMA).model.eval().to(dev)
with torch.no_grad():
    t = torch.from_numpy(img).permute(2, 0, 1)[None].to(dev)
    m = torch.from_numpy(hole.astype(np.float32))[None, None].to(dev)
    out = model(t * (1 - m), m)[0].permute(1, 2, 0).clamp(0, 1).cpu().numpy()
out = out[:H, :W]

# tidy what LaMa made outside the shell: where the flipper crossed the white background it leaves
# a faint grey ghost (up to 8% off white), and a sliver of flipper edge sticks up over the shell's top
# line near x 840-875. The shell's top edge there runs from (800, 256) to (940, 317) in the render,
# traced by eye; above it, inside the hole, is background.
ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
above = np.clip((256 + 0.436 * (xs - 800) - 2 - ys) / 3, 0, 1) * ((xs > 780) & (xs < 960))
pale = np.clip((0.16 - (1 - out).max(axis=2)) / 0.06, 0, 1)       # 1 = within 10% of white
clear = np.maximum(above, pale) * hole
out = out * (1 - clear[..., None]) + clear[..., None]

blend = ndimage.gaussian_filter(hole.astype(np.float32), 1.5)[..., None]
body = img * (1 - blend) + out * blend
body = body * (1 - far[..., None]) + far[..., None]          # far flipper -> white background
Image.fromarray((body * 255).round().astype(np.uint8)).save(os.path.join(PARTS, "body_lama.png"))
print("LaMa on", dev, "->", os.path.join(PARTS, "body_lama.png"))
