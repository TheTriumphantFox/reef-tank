#!/usr/bin/env python3
"""Cut the reef out of an H3 reef panorama, so fish drawn before it pass behind the coral.

Water in these panoramas is smooth and strongly blue; coral and sand are warmer (red close to
blue) and textured. Distant hazy reef is in between and fades out softly, which reads as far
away. Thresholds are tuned by eye on wide_s4: WARM, TEX, TOP.

  python3 reef_matte.py PANORAMA.png OUT_PREFIX
Writes OUT_PREFIX_layer.png (RGBA, same size) and OUT_PREFIX_mask.jpg (preview: reef white).
"""
import sys

import numpy as np
from PIL import Image
from scipy import ndimage


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


src, prefix = sys.argv[1], sys.argv[2]
img = np.asarray(Image.open(src).convert("RGB")).astype(np.float32) / 255
H, W = img.shape[:2]
r, g, b = img[..., 0], img[..., 1], img[..., 2]
lum = 0.3 * r + 0.59 * g + 0.11 * b
warm = r - b                                      # water about -0.4 or lower, coral and sand near 0
mean = ndimage.gaussian_filter(lum, 2)
tex = np.sqrt(np.maximum(ndimage.gaussian_filter(lum * lum, 2) - mean * mean, 0))

WARM = (-0.34, -0.16)                             # blue-to-warm ramp
TEX = (0.015, 0.05)                               # smooth-to-textured ramp
TOP = (0.06, 0.14)                                # never cut the surface ripples at the very top
reef = np.maximum(smooth(*WARM, warm), 0.6 * smooth(*TEX, tex) * smooth(-0.42, -0.25, warm))
reef *= smooth(TOP[0], TOP[1], np.arange(H, dtype=np.float32) / H)[:, None]
# tidy: fill pinholes inside coral, drop specks floating in open water, soften the edge a touch
solid = ndimage.binary_closing(reef > 0.5, iterations=2)
solid = ndimage.binary_opening(solid, iterations=1)
lab, n = ndimage.label(solid)
if n:
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    small = np.isin(lab, 1 + np.where(sizes < 60)[0])
    solid &= ~small
reef = np.maximum(reef * ndimage.binary_dilation(solid, iterations=2), solid.astype(np.float32))
reef = ndimage.gaussian_filter(reef, 0.7)
Image.fromarray((np.dstack([img, reef]) * 255).astype(np.uint8), "RGBA").save(f"{prefix}_layer.png")
Image.fromarray((reef * 255).astype(np.uint8)).save(f"{prefix}_mask.jpg", quality=90)
print(f"reef covers {reef.mean() * 100:.1f}% of the image")
# Tried 2026-11-25: splitting near towers from the distant reef by warmth. On wide_s4 the distant
# reef is not hazy enough (63.9% -> 60.6%), so the whole reef stays one layer and far fish keep
# to the open water above the distant reef line instead.
