#!/usr/bin/env python3
"""Render preview stills and a clip of the Reef Tank on this computer.

Reads channel/data/tank.json and channel/images/, and moves things by the same rules as
channel/components/AquariumScene.brs (trips, hovering, tail flicks, sway, bubbles, rays,
drift, dimming). The random draws differ from the Roku's, so the fish take different
paths, but they follow the same rules.

  python3 tools/preview.py                 # stills (day, dusk, night) + 20 s day clip
  python3 tools/preview.py --clip 30 --level 1   # 30 s clip at full night
"""
import argparse
import json
import math
import os
import random
import subprocess

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, "channel")
TAU = 6.2832


def rr(rng, a):
    return a[0] + rng.random() * (a[1] - a[0])


def interp(keys, vals, f):
    """Piecewise-linear lookup, like a SceneGraph FieldInterpolator."""
    if f <= keys[0]:
        return vals[0]
    for i in range(1, len(keys)):
        if f <= keys[i]:
            t = (f - keys[i - 1]) / (keys[i] - keys[i - 1])
            a, b = vals[i - 1], vals[i]
            if isinstance(a, (list, tuple)):
                return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
            return a + (b - a) * t
    return vals[-1]


def loop_anim(t, duration, delay, keys, vals):
    """A repeat=true Animation: waits `delay`, then loops."""
    if t < delay:
        return None
    return interp(keys, vals, ((t - delay) % duration) / duration)


class Fish:
    def __init__(self, spec, idx, cfg, rng, level):
        self.s, self.idx, self.cfg, self.rng, self.level = spec, idx, cfg, rng, level
        self.dir = 1
        self.flap_ticks = max(1, int(spec["flap"] / cfg["flap_tick"] + 0.5))
        if spec["mode"] == "host":
            b = spec["box"]
            self.pos = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]
        self.plan(0.0, first=True)

    def speed_mult(self):
        return 1 - self.cfg["dimming"]["slow"] * self.level

    def pause_mult(self):
        return 1 + 2 * self.level

    def first_delay(self):
        if self.cfg.get("cameo_soon"):
            return rr(self.rng, [1, 3])
        return rr(self.rng, self.s["first_delay"])

    def plan(self, now, first=False):
        s, rng = self.s, self.rng
        if s["mode"] == "peek":
            night = self.level if s.get("night_active") else 0.0
            x0, y0 = s["hidden"]
            reach, so, si = rr(rng, s["reach"]), rr(rng, s["slide"]), rr(rng, s["slide"])
            hold = rr(rng, s["hold"]) * (1 + night)
            total = so + hold + si
            ease = lambda x: x * x * (3 - 2 * x)
            self.keys, self.vals = [], []
            for i in range(7):
                self.keys.append(so * i / 6 / total)
                self.vals.append([x0 + reach * ease(i / 6), y0])
            for i in range(7):
                self.keys.append((so + hold + si * i / 6) / total)
                self.vals.append([x0 + reach * (1 - ease(i / 6)), y0])
            self.dur = total
            self.delay = self.first_delay() if first else rr(rng, s["pause"]) * (1 - 0.6 * night)
            self.dir = 1
        elif s["mode"] == "host":
            b = s["box"]
            shrink = 0.5 * self.level
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            hw, hh = (b[2] - b[0]) / 2 * (1 - shrink), (b[3] - b[1]) / 2 * (1 - shrink)
            tx, ty = cx - hw + rng.random() * 2 * hw, cy - hh + rng.random() * 2 * hh
            dx, dy = tx - self.pos[0], ty - self.pos[1]
            if dx > 3:
                self.dir = 1
            elif dx < -3:
                self.dir = -1
            speed = rr(rng, s["speed"]) * self.speed_mult()
            dur = max(0.6, math.hypot(dx, dy) / speed)
            amp = rr(rng, s["bob"])
            n = 8
            self.keys = [k / n for k in range(n + 1)]
            self.vals = [[self.pos[0] + dx * k / n, self.pos[1] + dy * k / n + amp * math.sin(TAU * k / n)]
                         for k in range(n + 1)]
            self.dur = dur
            self.delay = rr(rng, s["pause"]) * self.pause_mult()
            self.pos = [tx, ty]
        else:
            tw = self.cfg["tank"][0]
            speed = rr(rng, s["speed"]) * self.speed_mult()
            self.dir = 1 if rng.random() < 0.5 else -1
            x0, x1 = -s["w"] - 60, tw + 60
            if self.dir < 0:
                x0, x1 = x1, x0
            cameo = "first_delay" in s
            if first and not cameo:
                x0 = x0 + (x1 - x0) * rng.random() * 0.8
            y, amp, cyc, ph = rr(rng, s["y"]), rr(rng, s["bob"]), rr(rng, s["cycles"]), rng.random() * TAU
            n = 16
            self.keys = [k / n for k in range(n + 1)]
            self.vals = [[x0 + (x1 - x0) * k / n, y + amp * math.sin(ph + TAU * cyc * k / n)] for k in range(n + 1)]
            self.dur = abs(x1 - x0) / speed
            if first:
                self.delay = self.first_delay() if cameo else 0.0
            else:
                self.delay = rr(rng, s["pause"]) * self.pause_mult()
        self.start = now

    def at(self, t):
        while t >= self.start + self.delay + self.dur:
            self.plan(self.start + self.delay + self.dur)
        f = max(0.0, (t - self.start - self.delay) / self.dur)
        return interp(self.keys, self.vals, f)

    def frame(self, t):
        tick = int(t / self.cfg["flap_tick"])
        n = self.flap_ticks
        flips = (tick + self.idx) // n - self.idx // n
        frames = self.s["frames"]
        if frames < 2:
            return 0
        k = flips % (2 * frames - 2)          # ping-pong: 0,1,..,n-1,..,1
        return k if k < frames else 2 * frames - 2 - k


def level_at(cfg, hour):
    d = cfg["dimming"]

    def sm(x):
        x = min(1, max(0, x))
        return x * x * (3 - 2 * x)

    if d["dawn"][0] <= hour < d["dawn"][1]:
        return 1 - sm((hour - d["dawn"][0]) / (d["dawn"][1] - d["dawn"][0]))
    if d["dawn"][1] <= hour < d["dusk"][0]:
        return 0.0
    if d["dusk"][0] <= hour < d["dusk"][1]:
        return sm((hour - d["dusk"][0]) / (d["dusk"][1] - d["dusk"][0]))
    return 1.0


class Tank:
    def __init__(self, scale, level, seed=1, cameo_soon=False):
        with open(os.path.join(CH, "data", "tank.json")) as fh:
            self.cfg = json.load(fh)
        if cameo_soon:
            self.cfg["cameo_soon"] = True
        self.k = scale
        self.level = level
        rng = random.Random(seed)
        self.cache = {}
        self.items = []          # draw list
        self.fish = []
        for L in self.cfg["layers"]:
            t = L["type"]
            if t == "image":
                self.items.append(("img", self.img(L["uri"], L["w"], L["h"]), L["x"], L["y"]))
            elif t == "fish":
                grp = []
                for spec in self.cfg["fish"]:
                    if spec["group"] == L["group"]:
                        for _ in range(spec["count"]):
                            f = Fish(spec, len(self.fish), self.cfg, rng, level)
                            self.fish.append(f)
                            grp.append(f)
                self.items.append(("fish", grp))
            elif t == "sway":
                n = 16
                keys = [i / n for i in range(n + 1)]
                vals = [L["amp"] * math.sin(L["phase"] + TAU * i / n) for i in range(n + 1)]
                self.items.append(("sway", L, self.img(L["uri"], L["w"], L["h"]), keys, vals))
            elif t == "bubbles":
                bs = []
                for i in range(L["count"]):
                    sz = rr(rng, L["size"])
                    dur = L["rise"] * (0.85 + rng.random() * 0.3)
                    ph = rng.random() * TAU
                    n = 8
                    keys = [j / n for j in range(n + 1)]
                    vals = [[L["x"] + L["wobble"] * math.sin(ph + TAU * 2 * j / n), L["y0"] + (L["y1"] - L["y0"]) * j / n]
                            for j in range(n + 1)]
                    bs.append((self.img(L["uri"], sz, sz), dur, i * L["rise"] / L["count"], keys, vals))
                self.items.append(("bubbles", bs))
            elif t == "rays":
                rs = []
                for R in L["items"]:
                    n = 16
                    keys = [i / n for i in range(n + 1)]
                    vals = [R["min"] + (R["max"] - R["min"]) * (0.5 + 0.5 * math.sin(R["phase"] + TAU * i / n))
                            for i in range(n + 1)]
                    rs.append((self.img(R["uri"], R["w"], R["h"]), R, keys, vals))
                self.items.append(("rays", rs))

    def img(self, uri, w, h):
        key = (uri, round(w), round(h))
        if key not in self.cache:
            im = Image.open(os.path.join(CH, uri.replace("pkg:/", ""))).convert("RGBA")
            self.cache[key] = im.resize((max(1, round(w * self.k)), max(1, round(h * self.k))), Image.LANCZOS)
        return self.cache[key]

    def put(self, canvas, im, x, y, alpha=1.0):
        if alpha < 1.0:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        x, y = round(x * self.k), round(y * self.k)
        sx0, sy0 = max(0, -x), max(0, -y)
        ex, ey = min(im.width, canvas.width - x), min(im.height, canvas.height - y)
        if ex > sx0 and ey > sy0:
            canvas.alpha_composite(im.crop((sx0, sy0, ex, ey)), dest=(x + sx0, y + sy0))

    def render(self, t):
        cfg, k = self.cfg, self.k
        tw, th = cfg["tank"]
        canvas = Image.new("RGBA", (round(tw * k), round(th * k)), (6, 36, 72, 255))
        rays_alpha = 1 - cfg["dimming"]["rays_off"] * self.level
        for it in self.items:
            kind = it[0]
            if kind == "img":
                self.put(canvas, it[1], it[2], it[3])
            elif kind == "fish":
                for f in it[1]:
                    x, y = f.at(t)
                    s = f.s
                    uri = f"pkg:/images/fish_{s['species']}_{'r' if f.dir > 0 else 'l'}{f.frame(t)}.png"
                    self.put(canvas, self.img(uri, s["w"], s["h"]), x, y, s["opacity"])
            elif kind == "sway":
                L, im, keys, vals = it[1:]
                rot = math.degrees(loop_anim(t, L["period"], 0, keys, vals))
                pad = round(40 * k)
                big = Image.new("RGBA", (im.width + 2 * pad, im.height + pad), (0, 0, 0, 0))
                big.alpha_composite(im, (pad, pad))
                big = big.rotate(rot, Image.BICUBIC, center=(pad + L["cx"] * k, pad + L["cy"] * k))
                self.put(canvas, big, L["x"] - pad / k, L["y"] - pad / k)
            elif kind == "bubbles":
                for im, dur, delay, keys, vals in it[1]:
                    if t < delay:
                        continue
                    f = ((t - delay) % dur) / dur
                    x, y = interp(keys, vals, f)
                    op = interp([0, 0.08, 0.85, 1], [0, 0.9, 0.9, 0], f)
                    self.put(canvas, im, x, y, op)
            elif kind == "rays":
                for im, R, keys, vals in it[1]:
                    op = loop_anim(t, R["period"], 0, keys, vals) * rays_alpha
                    self.put(canvas, im, R["x"], R["y"], op)
        d = cfg["drift"]
        n = len(d["points"]) - 1
        tx, ty = interp([i / n for i in range(n + 1)], d["points"], (t % d["period"]) / d["period"])
        sw, sh = cfg["screen"]
        x0, y0 = round(-tx * k), round(-ty * k)
        frame = canvas.crop((x0, y0, x0 + round(sw * k), y0 + round(sh * k)))
        if self.level > 0:
            night = Image.new("RGBA", frame.size, (2, 8, 26, round(255 * cfg["dimming"]["overlay"] * self.level)))
            frame.alpha_composite(night)
        return frame.convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "preview"))
    ap.add_argument("--clip", type=float, default=20.0, help="clip length in seconds (0 = no clip)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--scale", type=float, default=0.5, help="clip size relative to 1920x1080")
    ap.add_argument("--level", type=float, default=0.0, help="night level for the clip, 0 day .. 1 night")
    ap.add_argument("--no-stills", action="store_true")
    ap.add_argument("--cameo", action="store_true", help="turtle and eel show up within 1 to 3 seconds")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    if not a.no_stills:
        cfg = Tank(1.0, 0).cfg
        for name, hour in [("day", 14.0), ("dusk-9.30pm", 21.5), ("night", 1.0)]:
            lv = level_at(cfg, hour)
            Tank(1.0, lv).render(14.0).save(os.path.join(a.out, f"still-{name}.png"))
            print(f"still-{name}.png  (night level {lv:.2f})")

    if a.clip > 0:
        tank = Tank(a.scale, a.level, cameo_soon=a.cameo)
        w, h = round(1920 * a.scale), round(1080 * a.scale)
        name = f"clip-{'day' if a.level == 0 else f'level{a.level:g}'}{'-cameos' if a.cameo else ''}.mp4"
        path = os.path.join(a.out, name)
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                               "-s", f"{w}x{h}", "-r", str(a.fps), "-i", "-", "-c:v", "libx264", "-pix_fmt",
                               "yuv420p", "-crf", "20", "-preset", "medium", path], stdin=subprocess.PIPE)
        for i in range(int(a.clip * a.fps)):
            ff.stdin.write(tank.render(i / a.fps).tobytes())
        ff.stdin.close()
        ff.wait()
        print(f"{name}  ({a.clip:g} s, {w}x{h})")


if __name__ == "__main__":
    main()
