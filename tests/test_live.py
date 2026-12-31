"""The live effects, without a keyboard. Run: python3 tests/test_live.py"""
import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from aulaf99.core import KEYS
from aulaf99.live import ENGINES, Player, to_screen

SLOTS = {k.slot for k in KEYS}


def variants():
    for cls in ENGINES.values():
        yield cls(seed=3)
        for o in cls.options:
            for value in [c[0] for c in o.choices] or ([o.min, o.max] if o.kind == "range" else []):
                yield cls(seed=3, **{o.id: value})


slow = 0
for e in variants():
    what, seen, lit = (e.id, e.values), set(), set()
    for i in range(0, 160, 2):
        t = time.perf_counter()
        f = e.frame(i / 16)
        slow = max(slow, time.perf_counter() - t)
        assert len(f) == 126 and all(len(c) == 3 and all(type(v) is int and 0 <= v <= 255 for v in c) for c in f), what
        assert not any(any(f[s]) for s in range(126) if s not in SLOTS), what
        assert set(to_screen(f)) == SLOTS
        seen.add(tuple(f))
        lit |= {s for s in SLOTS if any(f[s])}
    assert len(seen) > 10, ("does not move", what)
    assert len(lit) > 40 or e.values["brightness"] == 10, ("mostly dark", len(lit), what)
print(f"ok   every effect and option; slowest frame {slow * 1000:.1f} ms")

times = []
p = Player(ENGINES["plasma"](), lambda f: times.append(time.monotonic()))
p.start(); time.sleep(1.5); p.stop()
n = len(times)
assert 20 <= n <= 25 and not p.running, n
time.sleep(.15)
assert len(times) == n
print("ok   player keeps 16 pictures a second and stops")
