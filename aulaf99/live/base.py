"""Shared parts of the live engines: options, key geometry, colour and noise.

Colour: options hold ordinary screen (sRGB-like) colours. Engines mix in linear light, and because an
LED's output is proportional to the value it is sent, the finished frame is linear too. A preview on a
screen must therefore go through to_screen() to look like the keyboard does.
"""
import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core import KEYS

GAMMA = 2.2
FPS = 16


class LiveError(Exception):
    """An engine cannot run. str() is a plain sentence for the user."""


# ---------------------------------------------------------------- options
@dataclass(frozen=True)
class Option:
    id: str
    label: str
    kind: str                                   # "choice" | "range" | "color" | "toggle"
    default: Any
    choices: tuple[tuple[str, str], ...] = ()   # (value, label)
    min: int = 0
    max: int = 100
    step: int = 1
    unit: str = ""
    when: tuple[str, tuple] | None = None       # show only while option [0] has one of the values [1]

    def check(self, value):
        """-> the value in its proper type, or ValueError."""
        if self.kind == "choice":
            if value in [c[0] for c in self.choices]:
                return value
        elif self.kind == "toggle":
            if isinstance(value, (bool, np.bool_)):
                return bool(value)
        elif self.kind == "range":
            if isinstance(value, (int, float)) and not isinstance(value, bool) and self.min <= value <= self.max:
                return value
        elif self.kind == "color":
            try:
                rgb = tuple(int(c) for c in value)
            except (TypeError, ValueError):
                rgb = ()
            if len(rgb) == 3 and all(0 <= c <= 255 for c in rgb):
                return rgb
        raise ValueError(f"{self.label}: {value!r} is not allowed")


BRIGHTNESS = Option("brightness", "Brightness", "range", 100, min=10, max=100, step=5, unit="%")


def speed_option(default=5):
    return Option("speed", "Speed", "range", default, min=1, max=10)


# ---------------------------------------------------------------- geometry
# Positions are in key widths from the top left, so round shapes look round on the desk.
SLOTS = 126
SLOT = np.array([k.slot for k in KEYS])
COUNT = len(KEYS)
KX = np.array([k.x + k.w / 2 for k in KEYS])
KY = np.array([k.y + k.h / 2 for k in KEYS])
W = max(k.x + k.w for k in KEYS)
H = max(k.y + k.h for k in KEYS)
ROWS = np.array([0.5, 1.85, 2.85, 3.85, 4.9, 5.9])      # middle of each row


def _points():
    """Wide keys are sampled at several points and averaged, so the space bar is not one odd dot."""
    xs, ys, owner = [], [], []
    for i, k in enumerate(KEYS):
        nx, ny = max(1, round(k.w * 1.2)), max(1, round(k.h * 1.2))
        for a in range(nx):
            for b in range(ny):
                xs.append(k.x + k.w * (a + 0.5) / nx)
                ys.append(k.y + k.h * (b + 0.5) / ny)
                owner.append(i)
    return np.array(xs), np.array(ys), np.array(owner)


PX, PY, _OWNER = _points()
_FIRST = np.flatnonzero(np.diff(_OWNER, prepend=-1))
_SHARE = np.diff(np.append(_FIRST, len(_OWNER)))[:, None]


def gather(rgb):
    """Point colours (n, 3) in linear light -> key colours (keys, 3)."""
    return np.add.reduceat(rgb, _FIRST, axis=0) / _SHARE


# ---------------------------------------------------------------- colour
def linear(rgb):
    """Screen colour 0..255 -> linear light 0..1."""
    return (np.asarray(rgb, float) / 255) ** GAMMA


def light(v):
    """How bright it should look, 0..1 -> linear light."""
    return np.clip(v, 0, 1) ** GAMMA


def to_screen(frame):
    """LED frame -> {slot: colour} as a screen must show it to look the same."""
    return {s: tuple(round(255 * (c / 255) ** (1 / GAMMA)) for c in frame[s]) for s in SLOT.tolist()}


_M1 = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566],
                [.0883024619, .2817188376, .6299787005]])
_M2 = np.array([[.2104542553, .7936177850, -.0040720468], [1.9779984951, -2.4285922050, .4505937099],
                [.0259040371, .7827717662, -.8086757660]])
_M1I, _M2I = np.linalg.inv(_M1), np.linalg.inv(_M2)


def ramp(colors, n=256, closed=False):
    """Smooth gradient through screen colours -> (n, 3) linear light.

    Mixed in OKLab, with the strength of the colour kept up so far-apart colours do not meet in grey."""
    lin = linear(colors)
    if closed:
        lin = np.vstack([lin, lin[:1]])
    lab = np.cbrt(lin @ _M1.T) @ _M2.T
    at = np.linspace(0, len(lab) - 1, n)
    mix = np.stack([np.interp(at, np.arange(len(lab)), lab[:, c]) for c in range(3)], 1)
    want = np.interp(at, np.arange(len(lab)), np.hypot(lab[:, 1], lab[:, 2]))
    have = np.hypot(mix[:, 1], mix[:, 2])
    mix[:, 1:] *= np.clip(want / np.maximum(have, 1e-6), 1, 4)[:, None]
    return np.clip((mix @ _M2I.T) ** 3 @ _M1I.T, 0, 1)


def pick(lut, v):
    """Colour at 0..1 along a ramp."""
    p = np.clip(v, 0, 1) * (len(lut) - 1)
    i = np.minimum(p.astype(int), len(lut) - 2)
    f = (p - i)[..., None]
    return lut[i] * (1 - f) + lut[i + 1] * f


PALETTES = {
    "aurora": ("Northern lights", [(0, 255, 110), (0, 230, 200), (60, 90, 255), (190, 40, 255)]),
    "sunset": ("Sunset", [(255, 190, 30), (255, 90, 20), (255, 20, 90), (130, 20, 220)]),
    "ocean": ("Ocean", [(0, 40, 200), (0, 140, 255), (0, 240, 220), (120, 255, 220)]),
    "neon": ("Neon", [(255, 0, 140), (150, 0, 255), (0, 110, 255), (0, 255, 230)]),
    "forest": ("Forest", [(0, 110, 50), (40, 220, 40), (190, 255, 20), (255, 200, 20)]),
    "ember": ("Ember", [(150, 0, 0), (255, 40, 0), (255, 130, 0), (255, 220, 60)]),
    "ice": ("Ice", [(20, 60, 255), (40, 170, 255), (150, 230, 255), (235, 250, 255)]),
    "rainbow": ("Rainbow", [(255, 0, 0), (255, 170, 0), (60, 255, 0), (0, 255, 190), (0, 90, 255), (190, 0, 255)]),
}
CUSTOM = ("custom", "My colours")


def palette_options(default, first=(0, 200, 255), second=(255, 0, 160)):
    return [Option("palette", "Colours", "choice", default,
                   tuple((k, v[0]) for k, v in PALETTES.items()) + (CUSTOM,)),
            Option("color1", "First colour", "color", first, when=("palette", ("custom",))),
            Option("color2", "Second colour", "color", second, when=("palette", ("custom",)))]


# ---------------------------------------------------------------- noise
def chance(seed, *ints):
    """Repeatable random numbers 0..1 for whole-number inputs of any shape."""
    h = np.uint32((int(seed) * 0x9E3779B1 + 0x7F4A7C15) & 0xFFFFFFFF)
    with np.errstate(over="ignore"):
        for v in ints:
            h = (h ^ np.asarray(v, np.int64).astype(np.uint32)) * np.uint32(0x85EBCA6B)
            h = (h ^ (h >> np.uint32(13))) * np.uint32(0xC2B2AE35)
            h = h ^ (h >> np.uint32(16))
    return h / 4294967296.0


def noise(seed, x, y, z=0.0):
    """Smooth value noise, 0..1, about one bump per unit."""
    x, y, z = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float), np.asarray(z, float))
    ix, iy, iz = np.floor(x), np.floor(y), np.floor(z)
    fx, fy, fz = x - ix, y - iy, z - iz
    fx, fy, fz = (f * f * (3 - 2 * f) for f in (fx, fy, fz))
    out = 0.0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                w = (fx if a else 1 - fx) * (fy if b else 1 - fy) * (fz if c else 1 - fz)
                out = out + w * chance(seed, ix + a, iy + b, iz + c)
    return out


def bump(d, width):
    return np.exp(-(d / width) ** 2)


def smooth(lo, hi, v):
    s = np.clip((v - lo) / (hi - lo), 0, 1)
    return s * s * (3 - 2 * s)


# ---------------------------------------------------------------- engine
class Engine:
    """start(), then frame(t) -> 126 (r, g, b) tuples, one per slot, about fps times a second with t in seconds, then stop().

    set() may be called at any time, also while running. start() and frame() raise LiveError with a plain
    sentence when the engine cannot go on; everything it held is released by then. `message` holds a
    note that is not an error, such as "Nothing is playing.", or "".
    """
    id = ""
    name = ""
    description = ""
    fps = FPS
    options: list[Option] = []

    def __init__(self, seed=0, **values):
        self.seed = seed
        self.message = ""
        self.running = False
        self.values = {o.id: o.default for o in self.options}
        self._offset = self._last = 0.0
        self._ramps = {}
        for k, v in values.items():
            self.set(k, v)

    def set(self, option, value):
        for o in self.options:
            if o.id == option:
                value = o.check(value)
                if option == "speed":           # keep the picture where it is when the speed changes
                    self._offset += self._last * (self._rate(self.values["speed"]) - self._rate(value))
                self.values[option] = value
                return
        raise ValueError(f"{self.name} has no option {option!r}")

    @staticmethod
    def _rate(speed):
        return 2 ** ((speed - 5) / 2.5)         # 1..10 -> 0.33..4 times

    def clock(self, t):
        """Animation time: t scaled by the speed option."""
        self._last = t
        return t * self._rate(self.values["speed"]) + self._offset

    def lut(self, closed=False, colors=None):
        """Ramp for the palette options, or for the given screen colours."""
        if colors is None:
            p = self.values["palette"]
            colors = [self.values["color1"], self.values["color2"]] if p == "custom" else PALETTES[p][1]
        key = (tuple(map(tuple, colors)), closed)
        if key not in self._ramps:
            if len(self._ramps) > 32:           # someone is dragging a colour picker
                self._ramps.clear()
            self._ramps[key] = ramp(colors, closed=closed)
        return self._ramps[key]

    # subclasses fill these in
    def open(self):
        pass

    def render(self, t):
        """-> (keys, 3) linear light 0..1"""
        raise NotImplementedError

    def close(self):
        pass

    def start(self):
        self.stop()
        self.message = ""
        self._offset = self._last = 0.0
        try:
            self.open()
        except BaseException:
            self.close()
            raise
        self.running = True

    def frame(self, t):
        if not self.running:
            self.start()
        try:
            rgb = self.render(float(t))
        except BaseException:
            self.stop()
            raise
        level = 1.0
        if "brightness" in self.values:
            level = (self.values["brightness"] / 100) ** GAMMA
        rgb = np.rint(np.clip(np.nan_to_num(rgb), 0, 1) * level * 255).astype(int)
        out = np.zeros((SLOTS, 3), int)
        out[SLOT] = rgb
        return [tuple(c) for c in out.tolist()]

    def stop(self):
        self.running = False
        self.close()


def hypot2(dx, dy):
    return np.sqrt(dx * dx + dy * dy)


TAU = 2 * math.pi
