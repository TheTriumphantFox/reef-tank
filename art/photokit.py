"""Image tools for the photo-real Reef Tank (art/make_photo.py), grown out of the 2026-11-25 look
tests in sample/2026-11-25/: cutting H3 renders out of a white background, bending a side-view
animal into a swim cycle, cutting the reef out of the panorama, and drawing the light textures."""
import math

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

TAU = 2 * math.pi


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def to_img(f):
    """Premultiplied float RGBA -> PIL RGBA."""
    al = np.maximum(f[..., 3:4], 1e-3)
    return Image.fromarray((np.dstack([f[..., :3] / al, f[..., 3]]) * 255).clip(0, 255).astype(np.uint8), "RGBA")


def cut_white(path, max_hole=None, pad=6):
    """Cut a subject out of a plain white background: soft edge, white removed from edge pixels.
    Enclosed pale areas are made solid (right for a fish's pale spots). With max_hole, only holes
    up to that many pixels are filled, so the white gaps between coral branches stay see-through.
    pad is the empty margin kept around the subject; anything that later moves or tilts the cut-out
    needs room for it. `path` may also be an RGB PIL image."""
    rgb, alpha = white_matte(path, max_hole)
    ys, xs = np.where(alpha > 0.02)
    out = np.dstack([rgb, alpha])
    out[alpha <= 0.02] = 0
    out = np.pad(out, ((pad, pad), (pad, pad), (0, 0)))      # a real margin, even at the image's own edge
    y0, y1 = ys.min(), ys.max() + 1 + 2 * pad
    x0, x1 = xs.min(), xs.max() + 1 + 2 * pad
    return Image.fromarray((out[y0:y1, x0:x1] * 255).astype(np.uint8), "RGBA")


def white_matte(path, max_hole=None):
    """cut_white without the crop: (rgb, alpha) float arrays the size of the render."""
    img = path if isinstance(path, Image.Image) else Image.open(path)
    src = np.asarray(img.convert("RGB")).astype(np.float32) / 255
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
    return rgb, alpha


# Swim styles, all tuned by eye. A fish facing left has its tail at the right.
#  tail:  a tail beat seen from the side turns the tail toward and away from the viewer, so it
#         looks shorter (cos of the turn angle) and its lit side changes; the wave runs from
#         mid-body (u0) to the tail tip.
#  tail_short: the same for disc-shaped fish, which bend less of the body.
#  wave:  a long body (the eel) with a slow up-and-down wave along its whole length.
#  glide: no body bend (the turtle): a gentle bob and tilt, as if between strokes.
STYLES = {
    "tail": dict(u0=0.42, amp=math.radians(38), wave=2.2, shade=0.16, lift=0.025),
    "tail_short": dict(u0=0.55, amp=math.radians(32), wave=2.0, shade=0.14, lift=0.02),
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


def in_water(im, water, haze, sat=0.85, top=1.06, bottom=0.80, blur=0.0):
    """Sit a studio-lit cut-out (PIL RGBA, straight alpha) in the tank: optional blur, calmer
    colour, light from above (top brighter, bottom darker), water haze. Tuned by eye in the
    2026-11-25 samples. Returns PIL RGBA."""
    if blur > 0.2:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    x = np.asarray(im).astype(np.float32) / 255
    rgb = x[..., :3]
    grey = rgb.mean(axis=2, keepdims=True)
    light = np.linspace(top, bottom, x.shape[0], dtype=np.float32)[:, None, None]
    rgb = (grey + (rgb - grey) * sat) * light
    rgb = np.clip(rgb * (1 - haze) + np.asarray(water, np.float32) * haze, 0, 1)
    return Image.fromarray((np.dstack([rgb, x[..., 3]]) * 255).astype(np.uint8), "RGBA")


def reef_alpha(img):
    """How much each pixel of a reef panorama is reef rather than open water (0..1).
    Water in the H3 panoramas is smooth and strongly blue; coral and sand are warmer (red close
    to blue) and textured. The very top (surface ripples) is never reef. Thresholds tuned by eye
    on the 2026-11-25 panorama (sample/2026-11-25/reef_matte.py)."""
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255
    H = a.shape[0]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    warm = r - b
    mean = ndimage.gaussian_filter(lum, 2)
    tex = np.sqrt(np.maximum(ndimage.gaussian_filter(lum * lum, 2) - mean * mean, 0))
    reef = np.maximum(smooth(-0.34, -0.16, warm), 0.6 * smooth(0.015, 0.05, tex) * smooth(-0.42, -0.25, warm))
    reef *= smooth(0.06, 0.14, np.arange(H, dtype=np.float32) / H)[:, None]
    solid = ndimage.binary_closing(reef > 0.5, iterations=2)
    solid = ndimage.binary_opening(solid, iterations=1)
    lab, n = ndimage.label(solid)
    if n:                                          # drop specks floating in open water
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        solid &= ~np.isin(lab, 1 + np.where(sizes < 60)[0])
    reef = np.maximum(reef * ndimage.binary_dilation(solid, iterations=2), solid.astype(np.float32))
    return ndimage.gaussian_filter(reef, 0.7)


def caustic_tile(w, h, seed=0):
    """Rippling surface light, as white lines with alpha, that tiles left-right and top-bottom
    (every wave has a whole number of cycles across the tile). Fades out toward the top, so a
    tile laid along the bottom of the tank lights the reef and sand, not the open water."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w * TAU, yy / h * TAU
    warp_u = 0.35 * np.sin(2 * v + rng.uniform(0, TAU)) + 0.25 * np.cos(3 * u + rng.uniform(0, TAU))
    warp_v = 0.35 * np.cos(2 * u + rng.uniform(0, TAU)) + 0.25 * np.sin(3 * v + rng.uniform(0, TAU))
    val = 0
    for nx, ny in [(5, 3), (-4, 5), (3, -4)]:
        val = val + np.cos(nx * (u + warp_u) + ny * (v + warp_v) + rng.uniform(0, TAU))
    c = (1 - np.abs(val) / 3) ** 14               # higher power, thinner lines (10 looked like rope)
    fade = smooth(0.0, 0.55, yy / h)
    alpha = np.clip(c * fade * 0.55, 0, 1)
    rgb = np.broadcast_to(np.array([0.88, 1.0, 1.0], np.float32), (h, w, 3))
    return Image.fromarray((np.dstack([rgb, alpha]) * 255).astype(np.uint8), "RGBA")


def sunbeam(w, h, slant_deg=14, seed=0):
    """One soft shaft of sunlight from the surface, slanting down to the right, fading with depth."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    centre = w * 0.25 + yy * math.tan(math.radians(slant_deg))
    width = w * rng.uniform(0.10, 0.16) * (1 + 0.6 * yy / h)      # widens as it goes down
    d = (xx - centre) / width
    core = np.exp(-d * d)
    streak = 0.75 + 0.25 * np.cos(xx * 0.09 + yy * 0.01 + rng.uniform(0, TAU))   # faint inner streaks
    alpha = core * streak * (1 - smooth(0.0, 1.0, yy / h) * 0.85) * 0.42
    rgb = np.broadcast_to(np.array([0.86, 0.95, 1.0], np.float32), (h, w, 3))
    return Image.fromarray((np.dstack([rgb, np.clip(alpha, 0, 1)]) * 255).astype(np.uint8), "RGBA")


def soft_dot(size=16):
    """A soft round speck for the drifting particles."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = (size - 1) / 2
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / c
    alpha = np.clip(1 - r, 0, 1) ** 1.6
    rgb = np.broadcast_to(np.array([0.85, 0.93, 1.0], np.float32), (size, size, 3))
    return Image.fromarray((np.dstack([rgb, alpha]) * 255).astype(np.uint8), "RGBA")


# ---- the turtle's stroke (v3 step 1, 2026-11-27) ----------------------------------------------
# The Roku (AquariumScene.brs, planPuppet) computes the same pose; keep the two in step.
# u is the place in one stroke, 0..1. The flippers go down over the first `down` of it (the power
# stroke) and come back up over the rest; p is how far down they are, 0 (up, the render's own pose)
# to 1 (down), eased at both ends. Angles are radians, counterclockwise on screen as on the Roku,
# for the left-facing turtle; the right-facing one uses the same numbers with the signs flipped.
def stroke_p(u, down):
    u = u % 1.0
    if u < down:
        t = u / down
        return t * t * (3 - 2 * t)
    t = (u - down) / (1 - down)
    return 1 - t * t * (3 - 2 * t)


def stroke_pose(u, st):
    """Pose of the turtle at place u of a stroke: flipper angles, far flipper's drop (px),
    body lift (px, up is negative) and pitch (radians)."""
    p = stroke_p(u, st["down"])
    return dict(near=st["near"][0] + (st["near"][1] - st["near"][0]) * p,
                far=st["far"][0] + (st["far"][1] - st["far"][0]) * p,
                drop=st["drop"] * p, lift=-st["lift"] * p, pitch=st["pitch"] * (p - 0.5))


def stroke_surge(u, st):
    """Extra distance (in multiples of base speed x stroke period) at unwrapped place u: speed is
    base * (1 + surge * cos(2 pi (u - down / 2))), fastest mid power stroke, averaging base."""
    c = st["down"] / 2
    return st["surge"] / TAU * (math.sin(TAU * (u - c)) - math.sin(-TAU * c))


def rot_screen(dx, dy, a):
    """Rotate offsets counterclockwise on screen (y down) by a radians, as the Roku does."""
    ca, sa = np.cos(a), np.sin(a)
    return dx * ca + dy * sa, -dx * sa + dy * ca


# ---- the swaying pieces of the reef (v3 step 3, 2026-11-27) -----------------------------------
# The Roku (AquariumScene.brs, addSway) builds its keys from the same math; keep the two in step.
# u is the place in one loop, 0..1. A sine plus a smaller second harmonic (`harm`), so the sway
# doesn't tick like a metronome; both close at u = 1, so the loop is seamless.
def sway_wave(u, phase, harm):
    return math.sin(TAU * u + phase) + harm * math.sin(2 * TAU * u + 2 * phase + 0.9)


def sway_pose(u, it):
    """A swaying piece at place u: (base rotation, crown rotation, base scale [x, y]). Radians,
    counterclockwise on screen as on the Roku. The crown trails the base by `lag` radians of the
    loop. Anemones squash a little as they lean (`squash`: how much wider and shorter at most),
    a quarter loop behind the lean."""
    base = it["amp"] * sway_wave(u, it["phase"], it["harm"])
    cr = it.get("crown")
    crown = cr["amp"] * sway_wave(u, it["phase"] - cr["lag"], it["harm"]) if cr else 0.0
    sq = it.get("squash") or [0.0, 0.0]
    c = math.sin(TAU * u + it["phase"] - TAU / 4)
    return base, crown, [1 + sq[0] * c, 1 - sq[1] * c]


def piece_matte(o, c, poly, key, shape=None):
    """How much of each pixel is the piece (0..1), from the plate with the piece (o) and without
    it (c, the LaMa fill), inside its outline (poly, 0..1). Float RGB arrays of one crop.
      purple, pink: the pixel moves from the fill toward the piece's own colour (its median where
                    it is plainly that colour), only where the pixel is that colour at all, so rock
                    inside the outline stays behind; a fan's lace over water keeps its gaps
      red:          dense, so solid wherever it is red
      pale:         grey on grey reef, too close for either; solid inside its tight `shape`, minus
                    the blue water seen through it
    Thresholds tuned by eye on the 2026-11-27 close-ups."""
    r, g, b = o[..., 0], o[..., 1], o[..., 2]
    if key == "pale":
        return shape * smooth(0.20, 0.08, ndimage.gaussian_filter(b - r, 1.5))
    if key == "red":
        al = smooth(-0.01, 0.05, ndimage.gaussian_filter(r - (g + b) / 2, 1.2)) * poly
        keep_frac = 0.05
    else:
        lo, hi = {"purple": (0.0, 0.05), "pink": (0.02, 0.08)}[key]
        gate = smooth(lo, hi, ndimage.gaussian_filter((r + b) / 2 - g, 0.8))
        f = np.median(o[(gate > 0.9) & (poly > 0.9)], axis=0)
        d, fc = o - c, f - c
        proj = (d * fc).sum(axis=2) / np.maximum((fc * fc).sum(axis=2), 0.004)
        al = smooth(0.08, 0.75, np.clip(proj, 0, 1) * gate * poly)
        keep_frac = 0.02
    lab, n = ndimage.label(al > 0.3)                   # drop specks that aren't part of the piece
    if n > 1:
        s = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        al = al * ndimage.binary_dilation(np.isin(lab, 1 + np.where(s >= keep_frac * s.max())[0]), iterations=3)
    return al


# ---- the moon jellies' pulse (v3 step 4, 2026-11-27) ------------------------------------------
# The Roku (AquariumScene.brs, jellyP and planJelly) computes the same; keep the two in step.
# u is the place in one pulse, 0..1. The bell contracts over the first `contract` of it (narrower
# and a little longer, about its apex), then relaxes over the rest; p is how far contracted, 0..1,
# eased at both ends. The arms follow the rim (they hang inside the bell's group) and stretch a
# little more, `lag` of a pulse later, as the push of water reaches them. The jelly glides along
# its heading over the first `glide` of the pulse: still at both ends of it, so a pulse can begin
# or end anywhere without a jolt.
def jelly_p(u, contract):
    u = u % 1.0
    if u < contract:
        t = u / contract
        return t * t * (3 - 2 * t)
    t = (u - contract) / (1 - contract)
    return 1 - t * t * (3 - 2 * t)


def jelly_pose(u, J):
    """(bell scale [x, y], arms scale [x, y], distance glided as a share of the pulse's push)."""
    p = jelly_p(u, J["contract"])
    q = jelly_p(u - J["lag"], J["contract"])
    g = min(u / J["glide"], 1.0)
    return ([1 - J["squeeze"] * p, 1 + J["stretch"] * p], [1.0, 1 + J["trail"] * q], g * g * (3 - 2 * g))


def black_matte(path, full=0.55):
    """Key a glowing, see-through subject (a jelly) out of a plain black background: how bright a
    pixel is says how much of it is the animal (full brightness `full` and up counts as solid),
    and its colour is what it adds over the black. Keeps the biggest blob and its soft edge.
    Returns (rgb, alpha) float arrays the size of the render."""
    src = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255
    alpha = np.clip(src.max(axis=2) / full, 0, 1)
    alpha = alpha * smooth(0.02, 0.06, src.max(axis=2))          # the black itself, and its noise, go
    lab, n = ndimage.label(alpha > 0.08)
    if n > 1:
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        keep = lab == (1 + int(np.argmax(sizes)))
        alpha = alpha * ndimage.gaussian_filter(ndimage.binary_dilation(keep, iterations=10).astype(np.float32), 2)
    rgb = np.clip(src / np.maximum(alpha[..., None], 1e-3), 0, 1)
    return rgb, alpha
