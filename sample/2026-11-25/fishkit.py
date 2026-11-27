"""Shared pieces for the photo-real Reef Tank samples (2026-11-25): cutting H3 renders out of their
white background, and bending a side-view fish into a swim cycle. Used by make_sample.py and
make_species.py."""
import math

import numpy as np
from PIL import Image
from scipy import ndimage

TAU = 2 * math.pi


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def to_img(f):
    """Premultiplied float RGBA -> PIL RGBA."""
    al = np.maximum(f[..., 3:4], 1e-3)
    return Image.fromarray((np.dstack([f[..., :3] / al, f[..., 3]]) * 255).clip(0, 255).astype(np.uint8), "RGBA")


def cut_white(path, max_hole=None):
    """Cut a subject out of a plain white background: soft edge, white removed from edge pixels.
    Enclosed pale areas are made solid (right for a fish's pale spots). With max_hole, only holes
    up to that many pixels are filled, so the white gaps between coral branches stay see-through."""
    src = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255
    alpha = smooth(0.04, 0.22, (1 - src).max(axis=2))   # how far from pure white
    lab, n = ndimage.label(alpha > 0.5)
    if n > 1:                                      # keep the biggest blob and its soft edge
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        keep = lab == (1 + int(np.argmax(sizes)))
        alpha = alpha * ndimage.binary_dilation(keep, iterations=12)
    body = alpha > 0.5
    solid = ndimage.binary_fill_holes(body)            # pale spots inside stay opaque
    if max_hole is not None:
        holes, nh = ndimage.label(solid & ~body)
        if nh:
            hsz = ndimage.sum(np.ones_like(holes), holes, range(1, nh + 1))
            solid = body | np.isin(holes, 1 + np.where(hsz <= max_hole)[0])
    alpha = np.maximum(alpha, solid.astype(np.float32))
    a3 = np.maximum(alpha[..., None], 1e-3)
    rgb = np.clip((src - (1 - a3)) / a3, 0, 1)
    ys, xs = np.where(alpha > 0.02)
    pad = 6
    y0, y1 = max(ys.min() - pad, 0), ys.max() + pad
    x0, x1 = max(xs.min() - pad, 0), xs.max() + pad
    return Image.fromarray((np.dstack([rgb[y0:y1, x0:x1], alpha[y0:y1, x0:x1]]) * 255).astype(np.uint8), "RGBA")


# Swim styles, all tuned by eye. A fish facing left has its tail at the right.
#  tail:  a tail beat seen from the side turns the tail toward and away from the viewer, so it
#         looks shorter (cos of the turn angle) and its lit side changes; the wave runs from
#         mid-body (u0) to the tail tip.
#  wave:  a long body (the eel) drifting in a slow up-and-down wave along its whole length.
#  glide: no body bend (the turtle): a gentle bob and tilt, so the shell rocks as it strokes.
STYLES = {
    "tail": dict(u0=0.42, amp=math.radians(38), wave=2.2, shade=0.16, lift=0.025),
    "tail_short": dict(u0=0.55, amp=math.radians(32), wave=2.0, shade=0.14, lift=0.02),   # disc-shaped fish
    "wave": dict(u0=0.0, amp=0.0, wave=TAU * 1.2, shade=0.0, lift=0.06),
    "glide": dict(u0=1.0, amp=0.0, wave=0.0, shade=0.0, lift=0.0, tilt=math.radians(3)),
}


def swim_frames(cut, n=16, style="tail"):
    """Bend a left-facing cut-out (PIL RGBA) into n frames of one swim cycle.
    Returns premultiplied float RGBA arrays, all the size of the cut-out."""
    p = STYLES[style]
    w, h = cut.size
    pm = np.asarray(cut).astype(np.float32) / 255
    pm[..., :3] *= pm[..., 3:4]                    # premultiplied, so resampling keeps clean edges
    u = np.arange(w) / (w - 1)
    s = np.clip((u - p["u0"]) / max(1 - p["u0"], 1e-6), 0, 1) if p["u0"] < 1 else np.zeros(w)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    out_x = np.arange(w, dtype=np.float32)
    frames = []
    for k in range(n):
        ph = TAU * k / n
        theta = p["amp"] * s ** 1.5 * np.sin(ph - p["wave"] * s)
        # where each source column lands: the body length up to it, each step shortened by cos(theta)
        xpos = np.concatenate([[0], np.cumsum(np.cos(theta[1:]))])
        src_x = np.interp(out_x, xpos, np.arange(w), right=w + 5)   # past the shortened tail: empty
        if style == "wave":                        # whole body, gentle at the head, fuller at the tail
            lift = p["lift"] * h * (0.3 + 0.7 * u) * np.sin(ph - p["wave"] * u)
        else:
            lift = np.interp(out_x, xpos, p["lift"] * h * s ** 2 * np.sin(ph - p["wave"] * s))
        shade = 1 - p["shade"] * np.interp(out_x, xpos, np.sin(theta))
        sx = np.broadcast_to(src_x, (h, w)).copy()
        sy = yy - lift[None, :]
        if style == "glide":                       # rock the whole animal about its centre
            a = p["tilt"] * math.sin(ph)
            cx, cy = w / 2, h / 2
            dx, dy = xx - cx, yy - cy
            sx = cx + dx * math.cos(a) - dy * math.sin(a)
            sy = cy + dx * math.sin(a) + dy * math.cos(a) - 0.02 * h * math.sin(ph + 1.0)
        f = np.dstack([ndimage.map_coordinates(pm[..., c], [sy, sx], order=1, cval=0) for c in range(4)])
        f[..., :3] *= shade[None, :, None]
        frames.append(f)
    return frames


def frame_sheet(frames, cols=4, bg=(40, 90, 140, 255)):
    """All frames of a cycle in a grid on a water-blue background, for checking by eye."""
    h, w = frames[0].shape[:2]
    sheet = Image.new("RGBA", (w * cols, h * ((len(frames) + cols - 1) // cols)), bg)
    for k, f in enumerate(frames):
        sheet.alpha_composite(to_img(f), ((k % cols) * w, (k // cols) * h))
    return sheet
