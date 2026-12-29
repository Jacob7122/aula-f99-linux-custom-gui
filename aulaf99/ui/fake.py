"""A keyboard that exists only in memory, for --demo and the tests."""
import json, threading, time

from .. import core, device

READ_NAMES = {(0x84, 0): "config", (0x8A, 0): "palette", (0x86, 0): "perkey", (0x85, 0): "macros",
              **{(0x83, n): f"layer{n}" for n in range(4)}}


def default_blocks():
    cfg = bytearray(128)
    for name, v in {"debounce": 2, "effect": 1, "sleep": 10, "strip_mode": 2, "strip_brightness": 3, "strip_speed": 1,
                    "perkey_brightness": 4}.items():
        cfg[core.CFG[name]] = v
    for e in range(1, 21):
        cfg[0x38 + 2 * e], cfg[0x39 + 2 * e] = 4, 0x37
    cfg[126:] = core.MARK
    row = bytes.fromhex("ff000000ff000000ffffff00ff00ff00ffffffffff")
    return {"config": bytes(cfg), "palette": (row * 24).ljust(512, b"\0"), "perkey": bytes(384),
            **{f"layer{n}": core.factory_layer(n) for n in range(4)}, "macros": bytes(4096)}


class FakeKeyboard:
    path = "demo"

    def __init__(self, blocks=None, identity=bytes.fromhex("0300000000a4"), delay=0.0):
        self.blocks = dict(blocks or default_blocks())
        self.identity = identity
        self.model = device.MODELS.get(identity)
        self.lock = threading.RLock()
        self.delay = delay
        self.plugged = True
        self.fail_next = None       # text of an error to raise at the next write
        self.log = []               # (cmd, arg, data) of every write
        self.frames = []            # the last live pictures
        self.threads = set()

    @classmethod
    def from_backup(cls, path, **kw):
        d = json.loads(open(path).read())
        return cls({n: bytes.fromhex(d[n]) for n in core.BLOCKS}, bytes.fromhex(d["identity"]), **kw)

    def _io(self):
        self.threads.add(threading.current_thread().name)
        if not self.plugged:
            raise device.DeviceError("Keyboard was unplugged.")
        time.sleep(self.delay)

    _guard = device.Keyboard._guard
    patch_config = device.Keyboard.patch_config
    apply = device.Keyboard.apply

    def close(self):
        pass

    def read_stable(self, cmd, arg, length):
        self._io()
        return self.blocks[READ_NAMES[cmd, arg]][:length]

    def snapshot(self):
        self._io()
        return {"identity": self.identity, **self.blocks}

    def write(self, cmd, arg, data, settle=0):
        self._guard()
        self._io()
        assert cmd in device.WRITES
        if self.fail_next:
            msg, self.fail_next = self.fail_next, None
            raise device.DeviceError(msg)
        name = READ_NAMES[cmd | 0x80, arg]
        if name == "macros":
            assert len(data) <= core.STORE_MAX
        self.log.append((cmd, arg, bytes(data)))
        self.blocks[name] = bytes(data) + self.blocks[name][len(data):]

    def frame(self, rgb):
        self._guard()
        self._io()
        assert len(rgb) == 126 and all(len(p) == 3 and all(0 <= c <= 255 for c in p) for p in rgb)
        self.frames = self.frames[-50:] + [(time.monotonic(), list(rgb))]


class FakeBackend:
    def __init__(self, kb):
        self.kb = kb
        self.error = None           # ("noperm" | "busy" | "error", text)

    def open(self):
        if self.error:
            raise BackendError(*self.error)
        if not self.kb.plugged:
            raise BackendError("none", "")
        return self.kb

    def present(self, kb):
        return kb.plugged


class BackendError(Exception):
    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind
