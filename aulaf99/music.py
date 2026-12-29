"""Sound-reactive lighting: ten effects drawn on the PC and streamed to the keyboard.

Capture (parec on the default output's monitor) -> Analyzer -> Renderer -> paint -> send_frame.
"""
import math
import os
import subprocess
import threading
import time

import numpy as np

from .core import KEYS

SLOTS = 126
RATE = 24000            # mono s16
WINDOW = 2048           # samples analysed per frame (85 ms)
BANDS = 20
FRAME = 0.052           # seconds between frames; above 20 a second the keyboard drops key presses
KEEPALIVE = 1.0         # the keyboard leaves music mode about 2 s after the last frame
SINK_POLL = 3.0
IDLE = 0.07             # idle brightness

EFFECTS = ["Audio dance", "Dazzling", "Rising clouds and flying snow", "Shifting light field", "Babbling stream",
           "Blooming", "Pearls on a jade plate", "Clouds chasing the moon", "Mountains and flowing water",
           "Silken rain"]

_SLOT = np.array([k.slot for k in KEYS])
X = np.array([k.x + k.w / 2 for k in KEYS])
Y = np.array([k.y + k.h / 2 for k in KEYS])
W = max(k.x + k.w for k in KEYS)
H = max(k.y + k.h for k in KEYS)
COL = np.minimum((X / W * BANDS).astype(int), BANDS - 1)


# ---------------------------------------------------------------- capture
def default_sink():
    r = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=2)
    name = r.stdout.strip()
    if r.returncode or not name:
        raise RuntimeError("no default audio output" + (f" ({r.stderr.strip()})" if r.stderr.strip() else ""))
    return name


class Capture:
    """parec child on the monitor of the default output; never an input device."""

    def __init__(self):
        self.proc = None
        self.failures = 0
        self._open(default_sink())

    def _open(self, sink):
        self.close()
        self.sink = sink
        self.next_poll = time.monotonic() + SINK_POLL
        # stream.capture.sink keeps PipeWire from ever falling back to a microphone if the output vanishes
        self.proc = subprocess.Popen(
            ["parec", f"--device={sink}.monitor", "--format=s16le", f"--rate={RATE}", "--channels=1", "--raw",
             "--latency-msec=30", "--client-name=AULA F99", "--stream-name=Music lighting",
             "--property=stream.capture.sink=true"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        os.set_blocking(self.proc.stdout.fileno(), False)

    def read(self):
        """All bytes waiting right now (maybe none), never blocking."""
        now = time.monotonic()
        if now >= self.next_poll:
            self.next_poll = now + SINK_POLL
            try:
                sink = default_sink()
            except (RuntimeError, subprocess.TimeoutExpired):
                sink = self.sink
            if sink != self.sink:
                self._open(sink)
        out = []
        for _ in range(16):
            try:
                data = os.read(self.proc.stdout.fileno(), 65536)
            except BlockingIOError:
                break
            if not data:
                self._died()
                break
            out.append(data)
            self.failures = 0
        return b"".join(out)

    def _died(self):
        self.failures += 1
        if self.failures > 3:
            try:
                self.proc.wait(1)
                why = self.proc.stderr.read(300).decode(errors="replace").strip()
            except subprocess.TimeoutExpired:
                why = ""
            raise RuntimeError("parec stopped" + (f": {why}" if why else ""))
        time.sleep(0.3)
        self._open(default_sink())

    def close(self):
        p, self.proc = self.proc, None
        if p:
            p.terminate()
            try:
                p.wait(1)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()
            p.stderr.close()


# ---------------------------------------------------------------- analysis
class Analyzer:
    """Latest samples -> smoothed features in 0..1: bands, level, bass, treble, centre, beat, silent."""

    def __init__(self):
        self.win = np.hanning(WINDOW)
        self.scale = 2 / self.win.sum()
        edges = np.geomspace(45, 10000, BANDS + 1) * WINDOW / RATE
        self.lo = np.round(edges[:-1]).astype(int)
        self.hi = np.maximum(np.round(edges[1:]).astype(int), self.lo + 1)
        self.tilt = np.linspace(0, 10, BANDS)       # dB; music has less energy in the treble
        self.bands = np.zeros(BANDS)
        self.level = self.bass = self.treble = 0.0
        self.centre = 0.5
        self.beat = False
        self.silent = True
        self._avg = 0.0
        self._since = 9.0

    def update(self, samples, gain=1.0, smooth=4, dt=FRAME):
        rms = math.sqrt(float(np.mean(samples * samples))) if len(samples) else 0.0
        self.silent = rms < 5e-4                    # -66 dBFS
        if self.silent:
            raw, level = np.zeros(BANDS), 0.0
        else:
            boost = 20 * math.log10(gain)
            p = np.abs(np.fft.rfft(samples * self.win) * self.scale) ** 2 / 1.5
            c = np.concatenate(([0.0], np.cumsum(p)))
            db = 10 * np.log10(c[self.hi] - c[self.lo] + 1e-12) + self.tilt + boost
            raw = np.clip((db + 55) / 45, 0, 1) ** 1.6
            level = min(max((20 * math.log10(rms) + boost + 50) / 42, 0), 1) ** 1.6
        s = min(max(smooth, 0), 10) / 10
        t = dt / 0.05
        up, down = 1 - (0.75 * s) ** t, 1 - (0.94 * s ** 0.5) ** t
        self.bands += (raw - self.bands) * np.where(raw > self.bands, up, down)
        self.level += (level - self.level) * (up if level > self.level else down)
        self.bass, self.treble = float(self.bands[:5].mean()), float(self.bands[13:].mean())
        total = raw.sum()
        if total > 0.05:
            c = float((raw * np.arange(BANDS)).sum() / total / (BANDS - 1))
            self.centre += (c - self.centre) * up * 0.5
        # a beat is a jump of the unsmoothed low end (or of everything) over its recent average
        punch = 0.7 * float(raw[:5].max()) + 0.3 * float(raw.mean())
        self._since += dt
        self.beat = punch > self._avg * 1.25 + 0.06 and self._since > 0.18
        if self.beat:
            self._since = 0.0
        self._avg += (punch - self._avg) * min(dt / 0.35, 1)
        return self


# ---------------------------------------------------------------- effects
def _bump(d, width):
    return np.exp(-(d / width) ** 2)


class Renderer:
    """Each effect returns (brightness 0..1, hue 0..1) per key; colour is applied by paint()."""

    def __init__(self, effect, seed=None):
        self.fn = (self.dance, self.dazzle, self.snow, self.field, self.stream, self.bloom, self.pearls, self.moon,
                   self.mountains, self.rain)[effect]
        self.rng = np.random.default_rng(seed)
        self.t = self.phase = 0.0
        self.since = 9.0
        self.glow = np.zeros(len(X))
        self.hues = X / W
        self.items = []
        self.peaks = np.zeros(BANDS)
        self.history = np.zeros(80)
        self.fall = self.rng.uniform(0, 9, BANDS)
        self.speed = self.rng.uniform(0.7, 1.3, BANDS)
        self.pos = 0.5

    def render(self, a, dt=FRAME):
        self.t += dt
        self.since += dt
        v, h = self.fn(a, dt)
        return np.clip(v, 0, 1), h

    def _pulse(self, a, every):
        """True on a beat, and now and then while beatless sound goes on."""
        if (a.beat and a.level > 0.02) or (a.level > 0.1 and self.since > every):
            self.since = 0.0
            return True
        return False

    def _across(self, values):
        return np.interp(X / W * (BANDS - 1), np.arange(BANDS), values)

    def dance(self, a, dt):
        """Spectrum bars from the bottom row, with peaks that sink slowly."""
        self.peaks = np.maximum(a.bands, self.peaks - 0.5 * dt)
        up = (H - Y) / H
        bar = np.clip((a.bands[COL] * 1.1 - up) * H + 0.5, 0, 1) * (a.bands[COL] > 0.02)
        peak = 0.8 * _bump((self.peaks[COL] - up) * H, 0.6) * (self.peaks[COL] > 0.05)
        return np.maximum(bar, peak), X / W * 0.83

    def dazzle(self, a, dt):
        """Random keys flash in random colours, a whole burst on each beat."""
        self.glow *= math.exp(-dt / 0.16)
        chance = a.level * 0.10 + a.treble * 0.08 + (0.45 * min(a.level + 0.3, 1) if self._pulse(a, 0.5) else 0)
        hit = self.rng.random(len(X)) < chance
        self.glow[hit] = 0.5 + 0.5 * self.rng.random(int(hit.sum()))
        self.hues = np.where(hit, self.rng.random(len(X)), self.hues)
        return self.glow, self.hues

    def snow(self, a, dt):
        """Soft clouds swell up from below with the bass while flakes blow across the top."""
        self.phase += dt * (0.5 + 2 * a.level)
        top = H * (1 - 0.75 * a.bass - 0.2 * a.level) + 0.7 * np.sin(X * 0.9 + self.phase) + 0.5 * np.sin(X * 0.37 - self.phase * 1.3)
        cloud = 0.55 * np.clip((Y - top) / 2, 0, 1) * min(a.level * 4, 1)
        if self.rng.random() < a.level * 0.6 + a.treble * 0.5 and len(self.items) < 14:
            self.items.append([-0.5, self.rng.uniform(0, H * 0.7), self.rng.uniform(7, 13)])
        flakes = np.zeros(len(X))
        for f in self.items:
            f[0] += f[2] * dt
            f[1] += 0.9 * dt
            flakes = np.maximum(flakes, _bump(X - f[0], 0.6) * _bump(Y - f[1], 0.5))
        self.items = [f for f in self.items if f[0] < W + 1]
        return np.maximum(cloud, flakes), np.where(flakes > cloud, 0.5, 0.62 + 0.2 * Y / H)

    def field(self, a, dt):
        """One wide beam that leans left for low sounds and right for high ones."""
        self.pos += (min(max((a.centre - 0.15) * 1.5, 0), 1) - self.pos) * min(dt * 5, 1)
        v = _bump(X - self.pos * W + (Y - H / 2) * 0.6, 1.5 + 4 * a.level) * min(a.level * 2.2, 1)
        return v, (self.pos * 0.8 + 0.02 * (X - self.pos * W)) % 1

    def stream(self, a, dt):
        """Loudness enters at the left and runs to the right along a winding river."""
        self.phase += dt * 24                       # history cells per second; 2 cells = 1 key
        while self.phase >= 1:
            self.phase -= 1
            self.history = np.concatenate(([a.level], self.history[:-1]))
        lag = X * 2 + self.phase
        amp = np.interp(lag, np.arange(80), self.history)
        bed = H / 2 + 1.5 * np.sin(X * 0.55 - self.t * 1.5)
        ripple = 0.7 + 0.3 * np.sin(X * 2.2 - self.t * 12)
        return _bump(Y - bed, 0.6 + 2.2 * amp) * np.minimum(amp * 2, 1) * ripple, (0.45 + 0.25 * amp + X / W * 0.15) % 1

    def bloom(self, a, dt):
        """Rings open from the centre on each beat."""
        if self._pulse(a, 0.6):
            self.items.append([0.0, 0.5 + 0.5 * a.level, self.rng.random()])
        d = np.hypot(X - W / 2, (Y - H / 2) * 1.3)
        v = _bump(d, 0.8 + 2 * a.bass) * min(a.bass * 1.5, 1)
        h = np.full(len(X), (self.t * 0.05) % 1)
        for r in self.items:
            r[0] += dt * 11
            ring = _bump(d - r[0], 1.1) * r[1] * max(1 - r[0] / 13, 0)
            h = np.where(ring > v, r[2], h)
            v = np.maximum(v, ring)
        self.items = [r for r in self.items if r[0] < 13]
        return v, h

    def pearls(self, a, dt):
        """Single pearls drop, bounce on the bottom row and splash sideways."""
        n = (3 if self._pulse(a, 0.35) else 0) + (self.rng.random() < a.treble * 0.5)
        for _ in range(n if len(self.items) < 16 else 0):   # x, y, speed, bounces, hue, time since splash
            self.items.append([self.rng.uniform(0.5, W - 0.5), -0.5, 3.0, 0, self.rng.random(), 9.0])
        v, h = np.zeros(len(X)), self.hues
        floor = H - 0.5
        for p in self.items:
            p[2] += 45 * dt
            p[1] += p[2] * dt
            p[5] += dt
            if p[1] > floor and p[2] > 0:
                p[1], p[2], p[3], p[5] = floor, -p[2] * 0.55, p[3] + 1, 0.0
            s = _bump(X - p[0], 0.55) * _bump(Y - p[1], 0.6)
            splash = 0.6 / p[3] * _bump(np.abs(X - p[0]) - p[5] * 14, 0.7) * (Y > H - 1.3) * max(1 - p[5] / 0.25, 0) if p[3] else 0
            s = np.maximum(s, splash)
            h = np.where(s > v, p[4], h)
            v = np.maximum(v, s)
        self.items = [p for p in self.items if p[3] < 3]
        return v, h

    def moon(self, a, dt):
        """A moon that swells with the bass crosses the sky; bands of cloud drift after it."""
        self.phase += dt * (0.4 + 2.5 * a.level)
        mx = (self.phase * 1.2 + W * 0.3) % (W + 6) - 3
        d = np.hypot(X - mx, Y - H * 0.38)
        on = min(a.level * 3, 1)
        moon = np.clip(1.6 + 1.5 * a.bass - d, 0, 1) * on
        wisps = 0.5 + 0.5 * np.sin(X * 0.8 - self.phase * 2.2 + 1.7 * np.sin(Y * 1.1)) * np.sin(Y * 1.6 + self.phase * 0.4)
        cloud = 0.45 * wisps ** 2 * min(a.level * 1.5, 1) * np.clip(d / 3 - 0.6, 0, 1)
        return np.maximum(moon, cloud), np.where(moon > cloud, 0.14, 0.58 + 0.2 * wisps)

    def mountains(self, a, dt):
        """The spectrum as one mirrored, glowing ridge line above two rows of rippling water."""
        half = np.convolve(np.pad(a.bands, 2, mode="edge"), np.ones(5) / 5, "valid")
        ridge = np.interp(np.abs(X - W / 2) / (W / 2) * (BANDS - 1), np.arange(BANDS), half)
        on = min(a.level * 3, 1)
        shore = H - 2.2
        top = shore * (1 - ridge)
        rock = np.where(Y > top, 0.18, 0) + 0.9 * _bump(Y - top, 0.75)
        self.phase += dt * (2 + 8 * a.level)
        water = (0.5 + 0.5 * np.sin(X * 1.3 - self.phase + Y * 2)) ** 2 * (0.25 + 0.6 * a.level)
        wet = Y > shore
        return np.where(wet, water, rock) * on, np.where(wet, 0.55 + 0.05 * np.sin(X), 0.33 - 0.25 * ridge)

    def rain(self, a, dt):
        """Fine threads fall in every column, each as bright as its part of the spectrum."""
        self.fall += dt * self.speed * (3 + 11 * a.level)
        gap = (self.fall[COL] - Y) % 7
        amp = np.minimum(a.bands * 1.1 + 0.35 * a.level, 1)[COL]
        return np.exp(-gap / 2) * amp, (0.5 + X / W * 0.35 + gap * 0.02) % 1


def paint(v, h, colorful, color):
    """-> 126 (r, g, b) int tuples."""
    if colorful:
        rgb = np.clip(np.abs((h[:, None] * 6 + np.array([0, 4, 2])) % 6 - 3) - 1, 0, 1) * 255
    else:
        rgb = np.clip(np.array(color, float), 0, 255)[None, :]
    out = np.zeros((SLOTS, 3), int)
    out[_SLOT] = np.rint(v[:, None] * rgb)
    return [tuple(c) for c in out.tolist()]


# ---------------------------------------------------------------- engine
class MusicEngine:
    def __init__(self, send_frame, on_error=None):
        self.send_frame, self.on_error = send_frame, on_error
        self.effect, self.colorful, self.color = 0, True, (0, 160, 255)
        self.gain, self.smooth = 1.0, 4
        self.level = 0.0
        self._open_capture = Capture        # tests replace this
        self._thread = self._quit = None
        self._lock = threading.Lock()

    @property
    def running(self):
        t = self._thread
        return bool(t and t.is_alive() and not self._quit.is_set())

    def start(self):
        with self._lock:
            if self.running:
                return
            self._quit = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._quit,), name="music-lighting", daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            t, q = self._thread, self._quit
            if q:
                q.set()
        if t and t is not threading.current_thread():
            t.join()

    def _run(self, quit_):
        cap = error = None
        try:
            cap = self._open_capture()
            self._loop(cap, quit_)
        except Exception as e:
            error = str(e) or type(e).__name__
        finally:
            if cap:
                cap.close()
            self.level = 0.0
        stopped = quit_.is_set()
        quit_.set()
        if error and not stopped and self.on_error:
            self.on_error(error)

    def _loop(self, cap, quit_):
        analyzer, renderer, effect = Analyzer(), None, None
        buf, heard = b"", time.monotonic()
        idle = 1.0                                  # 0 = effect, 1 = idle picture
        last, last_sent, due, before = None, -9.0, 0.0, time.monotonic() - FRAME
        while not quit_.wait(max(due - time.monotonic(), 0)):
            now = time.monotonic()
            due = now + FRAME
            dt, before = min(now - before, 0.15), now
            data = cap.read()
            if data:
                heard = now
                buf += data
                # keep only the newest window; whole samples are dropped, so a split one stays aligned
                extra = len(buf) - 2 * WINDOW
                if extra > 0:
                    buf = buf[extra + extra % 2:]
            elif now - heard > 0.25:
                buf = b""                           # source went to sleep
            n = len(buf) // 2
            samples = np.zeros(WINDOW)
            if n:
                samples[-n:] = np.frombuffer(buf, "<i2", n) / 32768
            a = analyzer.update(samples, min(max(float(self.gain), 0.1), 5.0), self.smooth, dt)
            self.level = float(a.level)
            want = int(self.effect) % len(EFFECTS)
            if want != effect:
                effect, renderer = want, Renderer(want)
            idle = min(idle + dt / 1.5, 1) if a.silent else max(idle - dt / 0.15, 0)
            v, h = np.full(len(X), IDLE), X / W * 0.83
            if idle < 1:
                ev, eh = renderer.render(a, dt)
                v = ev * (1 - idle) + IDLE * idle
                h = eh if idle < 0.5 else h
            frame = paint(v, h, self.colorful, self.color)
            now = time.monotonic()
            if frame != last or now - last_sent >= KEEPALIVE:
                # measured from the send itself, so a slow analysis can never bunch two frames together
                if now - last_sent < 0.05 and quit_.wait(0.05 - (now - last_sent)):
                    break
                last_sent = time.monotonic()
                self.send_frame(frame)
                last = frame
                due = max(last_sent + FRAME, time.monotonic() + 0.015)
