"""Animated effects. Every picture depends only on time, seed and options, so nothing drifts or leaks."""
import math

import numpy as np

from .base import (BRIGHTNESS, COUNT, H, KX, KY, PX, PY, ROWS, TAU, W, Engine, Option, bump, chance, gather, hypot2,
                   light, linear, noise, palette_options, pick, ramp, smooth, speed_option)


class Aurora(Engine):
    id, name = "aurora", "Aurora"
    description = "Curtains of light that fold and drift across a dark sky."
    options = [*palette_options("aurora"),
               Option("activity", "Activity", "range", 6, min=1, max=10), speed_option(), BRIGHTNESS]

    def render(self, t):
        t, s = self.clock(t), self.seed
        act = self.values["activity"] / 10
        total = 0.0
        for i in range(2):                      # a near and a far curtain
            drift = t * (0.22 if i else -0.15)
            fold = PX + 2.6 * (noise(s + i, PX * 0.22 + drift, t * 0.13) - 0.5) + 0.35 * PY * (1 if i else -1)
            rays = 0.5 + 0.5 * noise(s + 10 + i, fold * 0.95 + drift * 2, t * 0.35)
            where = smooth(0.62 - 0.5 * act, 0.95 - 0.3 * act, noise(s + 20 + i, fold * 0.2 - drift, t * 0.1))
            edge = H * (0.62 + 0.38 * noise(s + 30 + i, PX * 0.2 + drift, t * 0.12) - 0.16 * i)
            up = edge - PY                      # height above the lower edge
            body = smooth(-0.9, 0.35, up) * np.exp(-np.maximum(up, 0) / (2.2 + 2.6 * act))
            total = total + (light(1.35 * body * rays * where) * (1 - 0.35 * i))[:, None] * pick(
                self.lut(), np.clip(up / H * 1.15 + 0.25 * i, 0, 1))
        sky = pick(self.lut(), 0.85) * 0.012
        return gather(total + sky)


FLAMES = {
    "natural": ("Natural", [(0, 0, 0), (90, 4, 0), (190, 25, 0), (255, 80, 0), (255, 150, 10), (255, 215, 90)]),
    "gas": ("Blue gas", [(0, 0, 0), (0, 10, 90), (0, 50, 220), (0, 130, 255), (80, 210, 255), (210, 245, 255)]),
    "toxic": ("Green", [(0, 0, 0), (0, 60, 10), (0, 150, 20), (50, 235, 20), (160, 255, 40), (230, 255, 150)]),
    "arcane": ("Violet", [(0, 0, 0), (50, 0, 90), (130, 0, 200), (215, 20, 240), (255, 90, 200), (255, 190, 230)]),
}


class Fire(Engine):
    id, name = "fire", "Fire"
    description = "Flames that lick up from the bottom row."
    options = [Option("flame", "Flame", "choice", "natural", tuple((k, v[0]) for k, v in FLAMES.items())),
               Option("height", "Flame height", "range", 6, min=1, max=10), speed_option(), BRIGHTNESS]

    def render(self, t):
        t, s = self.clock(t), self.seed
        up = 1 - PY / H                                     # 0 at the bottom, 1 at the top
        sway = 0.9 * (noise(s, PX * 0.3, PY * 0.35 + t * 0.7) - 0.5) * (0.4 + up)
        body = noise(s + 1, (PX + sway) * 0.62, PY * 0.5 + t * 1.15, t * 0.3)
        lick = noise(s + 2, (PX + sway) * 1.15, PY * 0.8 + t * 1.8, t * 0.4)
        reach = (0.35 + 0.11 * self.values["height"]) * (0.62 + 0.75 * noise(s + 3, PX * 0.42, t * 0.55))
        heat = 1.12 - up / reach + 0.95 * (0.65 * body + 0.35 * lick - 0.5)
        return gather(pick(self.lut(colors=FLAMES[self.values["flame"]][1]), heat * 0.95))


class Plasma(Engine):
    id, name = "plasma", "Plasma"
    description = "Soft colours that swirl into each other."
    options = [*palette_options("neon"), Option("scale", "Pattern size", "range", 5, min=1, max=10),
               speed_option(4), BRIGHTNESS]

    def render(self, t):
        t = self.clock(t) + self.seed * 7.31
        k = 1.5 / (0.8 + self.values["scale"] / 5)
        x, y = (PX - W / 2) * k, (PY - H / 2) * k
        cx, cy = 3.2 * math.sin(t * 0.31), 1.6 * math.cos(t * 0.43)
        v = (np.sin(x * 0.75 + t * 0.7) + np.sin((x * 0.5 * math.sin(t * 0.17) + y * 0.9 * math.cos(t * 0.23)) + t * 0.5)
             + np.sin(hypot2(x - cx, y - cy) * 0.95 - t * 0.9) + np.sin(hypot2(x + cx, y + cy) * 0.6 + t * 0.4))
        rgb = pick(self.lut(), 1 - np.abs((v * 0.17 + t * 0.04) % 2 - 1))      # there and back
        shade = 0.72 + 0.28 * np.sin(v * 2.1 + 1.0)         # darker valleys keep it from looking flat
        return gather(rgb * light(shade)[:, None])


class Rain(Engine):
    id, name = "rain", "Rain"
    description = "Drops fall with fading trails and splash on the bottom row."
    options = [Option("color", "Drops", "color", (70, 190, 255)),
               Option("back", "Night sky", "color", (0, 25, 110)),
               Option("amount", "Amount", "range", 5, min=1, max=10),
               Option("splash", "Splashes", "toggle", True), speed_option(), BRIGHTNESS]

    def render(self, t):
        t = self.clock(t)
        lane = np.arange(int(W * 1.5))
        v = 5.0 + 3.5 * chance(self.seed, lane, 1)          # keys a second
        cycle = (H + 3.5 + 5 * chance(self.seed, lane, 2)) / v
        at = t / cycle + chance(self.seed, lane, 3)
        turn = np.floor(at)
        age = (at - turn) * cycle
        here = chance(self.seed, lane, turn, 4) < 0.08 + 0.085 * self.values["amount"]
        x = (lane + chance(self.seed, lane, turn, 5)) / len(lane) * W
        power = (0.75 + 0.35 * chance(self.seed, lane, turn, 6)) * here
        head = age * v - 0.5
        gap = head - PY[:, None]                            # how far the drop is below this key
        dx = PX[:, None] - x
        trail = np.where(gap > 0, np.exp(-gap / 1.7), bump(gap, 0.55)) * bump(dx, 0.62) * power
        body = light(trail)
        drop = linear(self.values["color"])
        rgb = body.max(1)[:, None] * drop
        rgb = rgb + (light(np.clip(1.2 * trail - 0.72, 0, 1) * 1.6).max(1) * 0.5)[:, None]     # bright tip
        if self.values["splash"]:
            since = age - (H - 0.2) / v
            fade = np.clip(1 - since / 0.45, 0, 1) * (since > 0)
            ring = bump(np.abs(dx) - since * 4.5, 0.55) * smooth(H - 1.7, H - 0.9, PY)[:, None] * fade * power
            rgb = rgb + (light(0.75 * ring).max(1))[:, None] * drop
        sky = linear(self.values["back"]) * light(0.3 + 0.3 * PY / H)[:, None]
        return gather(rgb + sky)


STAR_TINTS = ramp([(255, 170, 90), (255, 235, 200), (225, 235, 255), (110, 160, 255)])


class Starfield(Engine):
    id, name = "starfield", "Starfield"
    description = "A night sky that twinkles, or a flight through the stars."
    options = [Option("motion", "Motion", "choice", "twinkle", (("twinkle", "Twinkle"), ("fly", "Fly through"))),
               Option("amount", "Stars", "range", 5, min=1, max=10),
               Option("tint", "Star colour", "choice", "natural", (("natural", "Natural"), ("one", "One colour"))),
               Option("color", "Colour", "color", (150, 200, 255), when=("tint", ("one",))),
               Option("back", "Sky", "color", (18, 0, 90)), speed_option(), BRIGHTNESS]

    def _tint(self, r):
        return pick(STAR_TINTS, r) if self.values["tint"] == "natural" else np.broadcast_to(
            linear(self.values["color"]), r.shape + (3,))

    def render(self, t):
        t, amount = self.clock(t), self.values["amount"]
        haze = noise(self.seed + 5, PX * 0.22 + t * 0.05, PY * 0.35, t * 0.04)
        sky = linear(self.values["back"]) * light(0.2 + 0.8 * haze)[:, None]
        return self._fly(t, amount, gather(sky)) if self.values["motion"] == "fly" else self._twinkle(t, amount, sky)

    def _twinkle(self, t, amount, sky):
        key = np.arange(COUNT)
        period = 2.4 + 3.6 * chance(self.seed, key, 1)
        at = t / period + chance(self.seed, key, 2)
        turn = np.floor(at)
        p = at - turn
        on = chance(self.seed, key, turn, 3) < 0.05 + 0.045 * amount
        size = 0.45 + 0.55 * chance(self.seed, key, turn, 4) ** 2
        glow = smooth(0, 0.22, p) * (1 - smooth(0.3, 1, p)) * size * on
        rgb = gather(sky) + light(glow)[:, None] * self._tint(chance(self.seed, key, turn, 5))
        # now and then a shooting star
        n = math.floor(t / 7)
        age = t - n * 7 - 3 * chance(self.seed, n, 6)
        if 0 < age < 1.6:
            y0, x0 = chance(self.seed, n, 7) * H * 0.5, chance(self.seed, n, 8) * W * 0.5
            hx, hy = x0 + age * 13, y0 + age * 2.6
            along = (hx - KX) * 0.98 + (hy - KY) * 0.196
            off = (hx - KX) * -0.196 + (hy - KY) * 0.98
            tail = np.where(along > 0, np.exp(-along / 2.0), bump(along, 0.6)) * bump(off, 0.55)
            rgb = rgb + light(tail)[:, None]
        return rgb

    def _fly(self, t, amount, sky):
        star = np.arange(6 + 3 * int(amount))
        life = 1.8 + 1.6 * chance(self.seed, star, 1)
        at = t / life + chance(self.seed, star, 2)
        turn = np.floor(at)
        p = at - turn
        angle = TAU * chance(self.seed, star, turn, 3)
        c, s = np.cos(angle), np.sin(angle) * 0.62
        far = 0.9 + 11 * p ** 2.2
        near = 0.9 + 11 * np.maximum(p - 0.07, 0) ** 2.2    # where it was a moment ago
        dx, dy = KX[:, None] - W / 2, KY[:, None] - H / 2
        n = c * c + s * s
        along = np.clip((dx * c + dy * s) / n, near, far)
        d = hypot2(dx - along * c, dy - along * s)
        glow = light(bump(d, 0.5) * smooth(0, 0.5, p) * (0.75 + 0.3 * chance(self.seed, star, turn, 4)))
        return sky + np.clip((glow[:, :, None] * self._tint(chance(self.seed, star, turn, 5))).sum(1), 0, 1)


class Lava(Engine):
    id, name = "lava", "Lava lamp"
    description = "Warm blobs that rise, merge and sink."
    options = [*palette_options("ember", (255, 0, 80), (255, 170, 0)),
               Option("size", "Blob size", "range", 5, min=1, max=10), speed_option(), BRIGHTNESS]

    def render(self, t):
        t = self.clock(t) * 0.55
        b = np.arange(7)
        r1, r2, r3, r4 = (chance(self.seed, b, i) for i in (1, 2, 3, 4))
        x = (b + 0.5) / 7 * W + 1.7 * np.sin(t * (0.25 + 0.3 * r1) + TAU * r2)
        y = H / 2 + (H / 2 + 0.7) * np.sin(t * (0.45 + 0.4 * r3) + TAU * r4)
        r = (0.55 + 0.13 * self.values["size"]) * (0.8 + 0.6 * r2)
        d2 = (PX[:, None] - x) ** 2 + ((PY[:, None] - y) * 1.1) ** 2
        field = (r * r / (d2 + 0.25 * r * r)).sum(1)
        blob = smooth(0.55, 1.15, field)
        core = smooth(0.8, 3.6, field)
        lut = self.lut()
        rgb = pick(lut, 0.22 + 0.78 * core) * light(0.35 + 0.65 * smooth(0.6, 2.2, field))[:, None] * blob[:, None]
        liquid = pick(lut, np.full(len(PX), 0.0)) * light(0.24 + 0.16 * PY / H)[:, None]
        return gather(rgb + liquid * (1 - blob)[:, None])


class Comet(Engine):
    id, name = "comet", "Comet"
    description = "Bright heads that race over the keys and leave a glowing tail."
    options = [Option("path", "Path", "choice", "wander",
                      (("wander", "Wander"), ("orbit", "Around the edge"), ("sweep", "Row by row"))),
               *palette_options("neon"), Option("count", "Comets", "range", 2, min=1, max=4),
               Option("tail", "Tail length", "range", 5, min=1, max=10), speed_option(), BRIGHTNESS]

    def _at(self, s, i, n):
        """Position after s keys of travel."""
        path = self.values["path"]
        if path == "orbit":
            w, h = W - 1, H - 1
            d = (s + i * 2 * (w + h) / n) % (2 * (w + h))
            x = np.interp(d, [0, w, w + h, 2 * w + h, 2 * (w + h)], [0, w, w, 0, 0]) + 0.5
            return x, np.interp(d, [0, w, w + h, 2 * w + h, 2 * (w + h)], [0, 0, h, h, 0]) + 0.5
        if path == "sweep":                                 # a snake: left to right, then back one row lower
            span, rows = W + 3, 6
            d = (s + i * span * rows / n) % (span * rows)
            row = np.floor(d / span)
            a = d - row * span - 1.5
            y = ROWS[row.astype(int)]
            return np.where(row % 2 == 0, a, W - a), y
        a = s * 0.13 + i * TAU / n + self.seed
        return (W / 2 + (W / 2 - 0.6) * np.sin(a + 0.5 * np.sin(a * 0.31)),
                H / 2 + (H / 2 - 0.5) * np.sin(a * 1.618 + i * 1.3))

    def render(self, t):
        s = self.clock(t) * 9
        n = int(self.values["count"])
        length = 1.5 + 1.1 * self.values["tail"]
        back = np.linspace(0, length, 40)
        fade = 1 - back / length
        lut, rgb = self.lut(), 0.0
        for i in range(n):
            x, y = self._at(s - back, i, n)
            d = hypot2(PX[:, None] - x, PY[:, None] - y)
            v = bump(d, 0.42 + 0.38 * fade) * fade ** 0.85
            best = v.argmax(1)
            glow = v[np.arange(len(PX)), best]
            hue = (back[best] / length * 0.8 + i / n * 0.6) % 1.0
            head = light(bump(d[:, 0], 0.62)) * 0.55
            rgb = rgb + light(glow)[:, None] * pick(lut, hue) + head[:, None]
        return gather(np.clip(rgb, 0, 1) + pick(lut, 0.5) * 0.008)


class Gradient(Engine):
    id, name = "gradient", "Gradient sweep"
    description = "Your own colours flowing across the board."
    options = [Option("color1", "First colour", "color", (255, 40, 0)),
               Option("color2", "Second colour", "color", (200, 0, 255)),
               Option("third", "Use a third colour", "toggle", True),
               Option("color3", "Third colour", "color", (0, 120, 255), when=("third", (True,))),
               Option("angle", "Direction", "range", 20, min=0, max=345, step=5, unit="°"),
               Option("width", "Width", "range", 6, min=1, max=10),
               Option("shine", "Highlight", "toggle", True), speed_option(4), BRIGHTNESS]

    def render(self, t):
        t, v = self.clock(t), self.values
        colors = [v["color1"], v["color2"]] + ([v["color3"]] if v["third"] else [])
        a = math.radians(v["angle"])
        along = (PX - W / 2) * math.cos(a) - (PY - H / 2) * math.sin(a)
        period = 5 + 3.2 * v["width"]
        rgb = pick(self.lut(closed=True, colors=colors), (along / period - t * 0.16) % 1)
        if v["shine"]:                                      # a soft bright band that crosses now and then
            span = W + 14
            d = along - ((t * 5.5) % (span * 1.6) - span / 2)
            band = bump(d, 1.7)
            rgb = rgb * (0.52 + 0.48 * band)[:, None] + 0.22 * light(band)[:, None]
        return gather(rgb)
