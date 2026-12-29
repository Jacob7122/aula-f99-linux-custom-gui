"""python3 tests/test_music.py  -- plays no sound, never touches the keyboard."""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from aulaf99 import music
from aulaf99.core import KEYS
from aulaf99.music import EFFECTS, FRAME, RATE, WINDOW, Analyzer, MusicEngine, Renderer, paint

USED = {k.slot for k in KEYS}


def song(seconds, amp=0.5):
    """Synthetic beat: 60 Hz kick twice a second, a moving tone and some noise."""
    t = np.arange(int(seconds * RATE)) / RATE
    kick = np.sin(2 * np.pi * 60 * t) * np.exp(-(t % 0.5) * 9)
    tone = 0.3 * np.sin(2 * np.pi * np.where(t % 2 < 1, 440, 1760) * t)
    noise = np.random.default_rng(1).normal(0, 0.05, len(t))
    return np.clip(amp * (kick + tone + noise), -1, 1)


def tone(hz, amp=0.3):
    return amp * np.sin(2 * np.pi * hz * np.arange(WINDOW) / RATE)


def play(effect, sig, gain=1.0, smooth=4):
    a, r, out = Analyzer(), Renderer(effect, seed=3), []
    step = int(FRAME * RATE)
    for i in range(WINDOW, len(sig), step):
        v, h = r.render(a.update(sig[i - WINDOW:i], gain, smooth))
        out.append((v, h))
    return out


class FakeCapture:
    """Delivers a signal in real time, as parec would."""
    opened = closed = 0

    def __init__(self, sig):
        self.pcm = (sig * 32767).astype("<i2").tobytes()
        self.t0, self.pos = time.monotonic(), 0
        FakeCapture.opened += 1

    def read(self):
        end = int((time.monotonic() - self.t0) * RATE) * 2 + 1      # odd: splits samples on purpose
        data, self.pos = self.pcm[self.pos:end], max(end, self.pos)
        return data

    def close(self):
        FakeCapture.closed += 1


def children():
    return [l for l in subprocess.run(["ps", "--ppid", str(os.getpid()), "-o", "args"], capture_output=True, text=True).stdout.splitlines()
            if "Music lighting" in l]


class Analysis(unittest.TestCase):
    def test_bands_follow_pitch(self):
        peaks = [int(np.argmax(Analyzer().update(tone(hz), smooth=0).bands)) for hz in (60, 250, 1000, 6000)]
        self.assertEqual(peaks, sorted(set(peaks)))
        self.assertLess(peaks[0], 4)
        self.assertGreater(peaks[-1], 15)

    def test_gain_smooth_silence(self):
        def lvl(g, amp=0.1):
            return Analyzer().update(tone(440, amp), g, 0).level
        self.assertLess(lvl(0.1), lvl(1))
        self.assertLess(lvl(1), lvl(5))
        self.assertLessEqual(lvl(5, 1.0), 1)
        left = []
        for s in (0, 5, 10):
            a = Analyzer()
            for _ in range(30):
                a.update(tone(440), smooth=s)
            for _ in range(5):
                a.update(np.zeros(WINDOW), smooth=s)
            left.append(a.level)
            self.assertTrue(a.silent)
        self.assertEqual(left, sorted(left))
        self.assertLess(left[0], 0.01)
        self.assertGreater(left[2], left[1])

    def test_beats(self):
        a, sig, n = Analyzer(), song(8), 0
        for i in range(WINDOW, len(sig), int(FRAME * RATE)):
            n += a.update(sig[i - WINDOW:i]).beat
        self.assertTrue(12 <= n <= 20, n)           # 16 kicks


class Effects(unittest.TestCase):
    def test_names(self):
        self.assertEqual(len(set(EFFECTS)), 10)

    def test_every_effect(self):
        sig = song(6)
        runs = [np.array([v for v, _ in play(e, sig)]) for e in range(10)]
        for e, name in enumerate(EFFECTS):
            with self.subTest(name):
                r = runs[e]
                self.assertTrue(np.isfinite(r).all() and r.min() >= 0 and r.max() <= 1)
                self.assertGreater(r.max(), 0.5)
                self.assertGreater(r.mean(), 0.03)
                self.assertGreater(np.abs(np.diff(r, axis=0)).mean(), 0.005)            # moves
                self.assertTrue((r.max(axis=0) > 0.1).mean() > 0.5)                      # uses the keyboard
                quiet = np.array([v for v, _ in play(e, sig * 0.02)])
                self.assertGreater(r.mean(), 1.5 * quiet.mean())                         # louder = brighter
                self.assertLess(np.array([v for v, _ in play(e, sig * 0)]).max(), 0.05)  # nothing without sound

    def test_all_differ(self):
        """Differ by shape (brightness alone, so also in one colour), not only by random seed."""
        sig = song(6)
        runs = [np.array([v for v, _ in play(e, sig)]) for e in range(10)]
        for i in range(10):
            for j in range(i):
                with self.subTest(a=EFFECTS[i], b=EFFECTS[j]):
                    self.assertGreater(np.abs(runs[i] - runs[j]).mean(), 0.06)
                    self.assertLess(np.corrcoef(runs[i].ravel(), runs[j].ravel())[0, 1], 0.7)

    def test_colour(self):
        for e, name in enumerate(EFFECTS):
            with self.subTest(name):
                frames = play(e, song(4))
                hues = set()
                for v, h in frames:
                    one = paint(v, h, False, (200, 0, 100))
                    self.assertEqual(len(one), 126)
                    for s, c in enumerate(one):
                        self.assertTrue(len(c) == 3 and all(type(x) is int and 0 <= x <= 255 for x in c))
                        self.assertTrue(s in USED or c == (0, 0, 0))
                        self.assertTrue(c[1] == 0 and abs(c[0] - 2 * c[2]) <= 2, c)
                    for c in paint(v, h, True, (200, 0, 100)):
                        self.assertTrue(all(type(x) is int and 0 <= x <= 255 for x in c))
                        if max(c) > 60:
                            hues.add(tuple(round(2 * x / max(c)) for x in c))
                self.assertGreaterEqual(len(hues), 2)


class Engine(unittest.TestCase):
    def engine(self, sig, **kw):
        self.sent, self.errors = [], []
        m = MusicEngine(lambda f: self.sent.append((time.monotonic(), f)), self.errors.append)
        m._open_capture = lambda: FakeCapture(sig)
        for k, v in kw.items():
            setattr(m, k, v)
        self.addCleanup(m.stop)
        return m

    def test_rate_silence_and_restart(self):
        m = self.engine(np.concatenate([song(3), np.zeros(RATE * 6)]), colorful=False, color=(255, 0, 0))
        m.start(); m.start()
        t0, c0 = time.monotonic(), time.process_time()
        levels = []
        for e in range(10):                         # switch effects while running
            m.effect = e
            time.sleep(0.27)
            levels.append(m.level)
        cpu = (time.process_time() - c0) / (time.monotonic() - t0)
        self.assertGreater(max(levels), 0.2)
        time.sleep(5.5)
        self.assertTrue(m.running)
        m.stop(); m.stop()
        self.assertFalse(m.running)
        self.assertEqual(self.errors, [])
        times = [t for t, _ in self.sent]
        self.assertGreaterEqual(min(np.diff(times)), 0.0498)
        busy = sum(t < t0 + 2.7 for t in times) / 2.7
        self.assertTrue(14 < busy <= 20, busy)
        tail = [(t, f) for t, f in self.sent if t > times[-1] - 2.5]
        self.assertTrue(2 <= len(tail) <= 4, len(tail))                    # keepalive only
        self.assertEqual({c[0] for s, c in enumerate(tail[-1][1]) if s in USED}, {18})     # dim idle
        print(f"\n{busy:.1f} frames/s, {cpu:.1%} of one CPU core")
        n = len(self.sent)
        m.start(); time.sleep(0.3); m.stop()
        self.assertGreater(len(self.sent), n)
        self.assertEqual(FakeCapture.opened, FakeCapture.closed)

    def test_slow_keyboard(self):
        """Frames are never queued or bunched up behind a slow send."""
        m = self.engine(song(3))
        m.send_frame = lambda f: (self.sent.append((time.monotonic(), f)), time.sleep(0.12))
        m.start(); time.sleep(1.5); m.stop()
        self.assertGreater(min(np.diff([t for t, _ in self.sent])), 0.12)

    def test_errors(self):
        m = self.engine(song(2))

        def fail(_):
            raise OSError("keyboard gone")
        m.send_frame = fail
        m.on_error = lambda s: (self.errors.append(s), m.stop())           # stop() from the callback is fine
        m.start(); time.sleep(0.4)
        self.assertEqual((self.errors, m.running), (["keyboard gone"], False))

        def nocap():
            raise RuntimeError("no default audio output")
        m._open_capture = nocap
        m.start(); time.sleep(0.2)
        self.assertEqual((self.errors[-1], m.running), ("no default audio output", False))
        m.stop()


class RealCapture(unittest.TestCase):
    def setUp(self):
        try:
            self.sink = music.default_sink()
        except Exception as e:
            self.skipTest(str(e))

    def test_monitor_delivers_and_stops(self):
        cap = music.Capture()
        try:
            self.assertIn(f"--device={self.sink}.monitor", cap.proc.args)
            n, end = 0, time.monotonic() + 3
            while n < RATE and time.monotonic() < end:
                n += len(cap.read())
                time.sleep(0.05)
        finally:
            p = cap.proc
            cap.close()
        self.assertGreaterEqual(n, RATE)
        self.assertIsNotNone(p.returncode)

        sent, errors = [], []
        m = MusicEngine(sent.append, errors.append)
        m.start(); time.sleep(1)
        self.assertEqual(len(children()), 1)
        m.stop()
        self.assertEqual((children(), errors), ([], []))
        self.assertTrue(sent)

    def test_follows_output_and_recovers(self):
        cap = music.Capture()
        self.addCleanup(cap.close)
        first = cap.proc
        cap.sink, cap.next_poll = "some-old-output", 0
        cap.read()
        self.assertIsNot(cap.proc, first)
        self.assertEqual(cap.sink, self.sink)
        second = cap.proc
        second.kill(); second.wait()
        for _ in range(5):
            cap.read()
        self.assertIsNot(cap.proc, second)


if __name__ == "__main__":
    unittest.main()
