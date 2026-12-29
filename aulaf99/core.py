"""Keyboard data model: keys, effects, bindings, macros, profiles. No I/O to the device."""
import json, os
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "aula-f99"
MARK = b"\x5a\xa5"


@dataclass(frozen=True)
class Key:
    id: str; label: str; x: float; y: float; w: float; h: float; slot: int; base: bytes; fn: bytes


KEYS = [Key(**{**k, "base": bytes.fromhex(k["base"]), "fn": bytes.fromhex(k["fn"])})
        for k in json.loads((Path(__file__).parent / "keys.json").read_text())]
KEY = {k.id: k for k in KEYS}
FN_SLOT, ESC_SLOT = 59, 0

# id: (name, has speed, has colour)
EFFECTS = {0: ("Off", 0, 0), 1: ("Fixed on", 0, 1), 2: ("Breathing", 1, 1), 3: ("Rainbow", 1, 0),
           4: ("Flash away", 1, 1), 5: ("Raindrops", 1, 1), 7: ("Ripples", 1, 1), 8: ("Twinkling stars", 1, 1),
           10: ("Retro snake", 1, 1), 11: ("Neon stream", 1, 1), 12: ("Reaction", 1, 1), 13: ("Sine wave", 1, 1),
           15: ("Rotating windmill", 1, 0), 16: ("Colorful waterfall", 1, 0), 17: ("Blossoming", 1, 0),
           21: ("Custom (per key)", 0, 0)}
PER_KEY = 21
SLEEP = {0: "Never", 1: "30 seconds", 2: "1 minute", 4: "2 minutes", 6: "3 minutes", 10: "5 minutes",
         20: "10 minutes", 30: "15 minutes", 40: "20 minutes"}
STRIP_MODES = {0: "Off", 1: "Wave", 2: "Colour cycle", 3: "Steady", 4: "Breathing"}
STRIP_COLORS = ["Red", "Green", "Blue", "Yellow", "Magenta", "Cyan", "White"]
OS_MODES = {0: "Windows", 1: "Android", 2: "Mac", 3: "iOS"}
# simple one-byte settings in the config block
CFG = {"debounce": 0x03, "perkey_on": 0x09, "effect": 0x0A, "winlock": 0x0F, "tap_time": 0x16, "sleep": 0x18,
       "os_mode": 0x1B, "strip_mode": 0x1C, "strip_color": 0x1D, "strip_brightness": 0x1E, "strip_speed": 0x1F,
       "perkey_brightness": 0x75}


@dataclass
class EffectState:
    brightness: int; speed: int; colorful: bool; rgb: tuple


def effect_state(config, palette, e):
    """Stored brightness/speed/colour of effect e (1..20)."""
    sc = config[0x39 + 2 * e]
    slot = sc & 15
    p = 21 * e + 3 * (slot if slot < 7 else 0)
    return EffectState(min(config[0x38 + 2 * e], 4), min(sc >> 4, 4), slot >= 7, tuple(palette[p:p + 3]))


def effect_changes(palette, e, st):
    """-> (config changes, new palette) that select effect e with state st."""
    ch = {CFG["perkey_on"]: int(e == PER_KEY), CFG["effect"]: e}
    if e not in (0, PER_KEY):
        ch[0x38 + 2 * e] = st.brightness
        ch[0x39 + 2 * e] = st.speed << 4 | (7 if st.colorful else 0)
        if not st.colorful:
            palette = bytearray(palette)
            palette[21 * e:21 * e + 3] = bytes(st.rgb)
    return ch, bytes(palette)


def perkey_get(block):
    """-> {slot: (r,g,b)} for all 99 keys."""
    return {k.slot: (block[k.slot], block[126 + k.slot], block[252 + k.slot]) for k in KEYS}


def perkey_block(colors):
    b = bytearray(384)
    for s, rgb in colors.items():
        b[s], b[126 + s], b[252 + s] = rgb
    return bytes(b)


# ---------------------------------------------------------------- bindings
MODS = [(1, "Ctrl"), (2, "Shift"), (4, "Alt"), (8, "Win"), (16, "Right Ctrl"), (32, "Right Shift"),
        (64, "Right Alt"), (128, "Right Win")]
HID = {**{4 + i: chr(65 + i) for i in range(26)}, **{0x1E + i: "1234567890"[i] for i in range(10)},
       0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space", 0x2D: "-", 0x2E: "=", 0x2F: "[",
       0x30: "]", 0x31: "\\", 0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/", 0x39: "Caps Lock",
       **{0x3A + i: f"F{i + 1}" for i in range(12)}, 0x46: "Print Screen", 0x47: "Scroll Lock", 0x48: "Pause",
       0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End", 0x4E: "Page Down", 0x4F: "Right",
       0x50: "Left", 0x51: "Down", 0x52: "Up", 0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -",
       0x57: "Num +", 0x58: "Num Enter", **{0x59 + i: f"Num {i + 1}" for i in range(9)}, 0x62: "Num 0",
       0x63: "Num .", 0x64: "ISO \\", 0x65: "Menu", **{0x68 + i: f"F{i + 13}" for i in range(12)}}


def _t(d):
    return {n: bytes.fromhex(c) for n, c in d.items()}


CATEGORIES = {
    "Keyboard": {**{n: bytes((0, 0, 0, c)) for c, n in HID.items()},
                 **{("Left " + n if m < 16 else n): bytes((0, m, 0, 0)) for m, n in MODS},
                 "Fn": b"\x0d\0\0\0", "Fn2": b"\x0d\1\0\0"},
    "Mouse": _t({"Left click": "01010100", "Right click": "01020100", "Middle click": "01030100",
                 "Mouse forward": "01040100", "Mouse back": "01050100", "Double click": "01010200",
                 "Wheel up": "01080000", "Wheel down": "01090000"}),
    "Multimedia": _t({"Play / pause": "020000cd", "Stop": "020000b7", "Previous track": "020000b6",
                      "Next track": "020000b5", "Volume up": "020000e9", "Volume down": "020000ea",
                      "Mute": "020000e2", "Screen brighter": "0200006f", "Screen dimmer": "02000070",
                      "Media player": "02000183", "Email": "0200018a", "Calculator": "02000192",
                      "File manager": "02000194", "Search": "02000221", "Browser home": "02000223",
                      "Browser back": "02000224", "Browser forward": "02000225", "Browser refresh": "02000227",
                      "Favourites": "0200022a"}),
    "Commands": _t({"Undo": "0001001d", "Save": "00010016", "Close window": "0004003d", "Switch window": "0004002b",
                    "Lock computer": "0008000f", "Run": "00080015", "Show desktop": "00080007",
                    "Zoom in": "0001002e", "Zoom out": "0001002d", "Task manager": "00030029",
                    "Lock Win key": "07000001", "Lock keyboard": "07000002"}),
    "Keyboard & lighting": _t({"Next effect": "08000000", "Next colour": "08020000", "Brightness up": "08030100",
                               "Brightness down": "08030200", "Speed up": "08040100", "Speed down": "08040200",
                               "Light bar effect": "08000002", "Light bar colour": "08020002",
                               "Light bar brightness": "08030002", "Light bar speed": "08040002",
                               "Bluetooth 1": "07000005", "Bluetooth 2": "07000006", "Bluetooth 3": "07000007",
                               "2.4 GHz": "07000008", "Show battery": "0700000c", "Windows mode": "07000018",
                               "Android mode": "07000019", "Mac mode": "0700001a", "iOS mode": "0700001b"}),
}
DISABLED = bytes(4)
_NAMES = {c: n for cat in CATEGORIES.values() for n, c in cat.items()}
# 2 and 4 confirmed on a real F99: 4 stops on release, 2 keeps going
REPEAT = {1: "Repeat a number of times", 4: "Repeat while held", 2: "Repeat until another key is pressed"}


def combo(mods, hid=0):
    return bytes((0, mods, 0, hid))


def macro_binding(index, mode=1, count=1):
    return bytes((3, mode, count, index))


def describe(code, macros=()):
    code = bytes(code)
    if code == DISABLED:
        return "Disabled"
    if code == b"\x07\0\0\x04":
        return "Factory reset (hold)"
    if code in _NAMES:
        return _NAMES[code]
    if code[0] == 0:
        return " + ".join([n for m, n in MODS if code[1] & m] + [HID.get(c, f"key {c:#x}") for c in code[2:] if c])
    if code[0] == 3:
        return "Macro: " + (macros[code[3]].name if code[3] < len(macros) else f"#{code[3] + 1} (missing)")
    return "Unknown " + code.hex(" ")


def protected(layer, slot):
    return (layer == 0 and slot == FN_SLOT) or (layer == 1 and slot == ESC_SLOT)


def get_binding(layer_block, slot):
    return bytes(layer_block[4 * slot:4 * slot + 4])


def set_binding(layer_block, layer, slot, code):
    if protected(layer, slot):
        raise ValueError("This key is kept as is, so that Fn+Esc can always reset the keyboard.")
    b = bytearray(layer_block)
    b[4 * slot:4 * slot + 4] = code
    return bytes(b)


def factory_layer(n):
    b = bytearray(512)
    b[510:] = MARK
    if n < 2:
        for k in KEYS:
            b[4 * k.slot:4 * k.slot + 4] = k.fn if n else k.base
    if n == 0:  # slots for ISO/JIS keys the ANSI F99 lacks, as shipped
        for slot, hid in ((70, 0x87), (75, 0x31), (76, 0x64)):
            b[4 * slot + 3] = hid
    return bytes(b)


# ---------------------------------------------------------------- macros
KEYEV, MODEV, BUTTON, MOVE_X, MOVE_Y, WHEEL = range(6)
BUTTONS = {1: "Left button", 2: "Right button", 4: "Middle button"}
MAX_DELAY = 0xFFFFF


@dataclass
class Event:
    kind: int           # KEYEV..WHEEL
    code: int           # HID usage (modifiers E0..E7), button mask, or signed amount
    press: bool = True
    delay: int = 10     # ms, after this event

    @staticmethod
    def key(hid, press, delay=10):
        return Event(MODEV if 0xE0 <= hid <= 0xE7 else KEYEV, hid, press, delay)

    def label(self):
        if self.kind == KEYEV: n = HID.get(self.code, hex(self.code))
        elif self.kind == MODEV: n = MODS[self.code - 0xE0][1] if 0xE0 <= self.code <= 0xE7 else hex(self.code)
        elif self.kind == BUTTON: n = BUTTONS.get(self.code, f"Button {self.code}")
        else: return f"{('Move X', 'Move Y', 'Wheel')[self.kind - 3]} {self.code:+d}"
        return n + (" down" if self.press else " up")


@dataclass
class Macro:
    name: str
    events: list = field(default_factory=list)
    folder: str = ""

    def to_json(self):
        return {"name": self.name, "folder": self.folder,
                "events": [[e.kind, e.code, int(e.press), e.delay] for e in self.events]}

    @staticmethod
    def from_json(d):
        ev = [Event(int(k), int(c), bool(p), int(t)) for k, c, p, t in d["events"]]
        for e in ev:
            if not (0 <= e.kind <= 5 and -128 <= e.code <= 255 and 0 <= e.delay <= MAX_DELAY):
                raise ValueError("Invalid macro event")
        return Macro(str(d["name"]), ev, str(d.get("folder", "")))


STORE_MAX = 512   # bytes; larger stores are unproven on the F99


def stored_name(name, units=30):
    """The part of a macro name that the keyboard keeps: 30 UTF-16 units, never half a character."""
    return name.encode("utf-16-le", "replace")[:2 * units].decode("utf-16-le", "ignore")


def encode_macros(macros):
    """Macro store block, zero padded to STORE_MAX. Records never cover bytes 126-127."""
    if not macros:
        return bytes(STORE_MAX)
    out = bytearray(4 * len(macros))
    if len(out) > 124:
        raise ValueError("Too many macros (31 at most).")
    for i, m in enumerate(macros):
        name = stored_name(m.name).encode("utf-16-le")
        rec = bytearray([len(name)]) + name
        for e in m.events:
            rec += bytes(((0 if e.press else 128) | e.kind << 4 | e.delay >> 16 & 15, e.delay >> 8 & 255,
                          e.delay & 255, e.code & 255))
        if len(out) < 128 and len(out) + len(rec) > 126:
            out += bytes(128 - len(out))
        out[4 * i:4 * i + 4] = len(out).to_bytes(2, "little") + len(rec).to_bytes(2, "little")
        out += rec
    if len(out) > STORE_MAX:
        raise ValueError(f"Macros need {len(out)} bytes; the keyboard holds {STORE_MAX}. Shorten or remove some.")
    return bytes(out) + bytes(STORE_MAX - len(out))


def decode_macros(store):
    first = int.from_bytes(store[:2], "little")
    out = []
    if first % 4 or not 0 < first <= 400:
        return out
    for i in range(first // 4):
        o, n = (int.from_bytes(store[4 * i + j:4 * i + j + 2], "little") for j in (0, 2))
        rec = store[o:o + n]
        if len(rec) != n or n < 1:
            return []
        ev = []
        for p in range(1 + rec[0], n - 3, 4):
            a, b, c, code = rec[p:p + 4]
            kind = a >> 4 & 7
            ev.append(Event(kind, code - 256 if kind > 2 and code > 127 else code, not a & 128,
                            (a & 15) << 16 | b << 8 | c))
        out.append(Macro(rec[1:1 + rec[0]].decode("utf-16-le", "replace"), ev))
    return out


# ---------------------------------------------------------------- profiles
BLOCKS = {"config": 128, "palette": 512, "perkey": 384, "layer0": 512, "layer1": 512, "layer2": 512, "layer3": 512,
          "macros": 4096}


def check_blocks(b):
    for n, size in BLOCKS.items():
        if len(b[n]) != size:
            raise ValueError(f"Profile block '{n}' has the wrong size.")
    if b["config"][126:] != MARK or any(b[f"layer{i}"][510:] != MARK for i in range(4)):
        raise ValueError("Profile is damaged.")
    if get_binding(b["layer0"], FN_SLOT) != KEY["Fn"].base or get_binding(b["layer1"], ESC_SLOT) != KEY["Escape"].fn:
        raise ValueError("Profile would remove Fn or Fn+Esc; refusing it.")
    return b


def blocks_to_json(blocks, macros=()):
    return {"format": "aula-f99-profile", "version": 1, "macro_list": [m.to_json() for m in macros],
            **{n: bytes(blocks[n]).hex() for n in BLOCKS}}


def blocks_from_json(d):
    """-> (blocks, macros). Raises ValueError on anything unsafe to write."""
    try:
        b = check_blocks({n: bytes.fromhex(d[n]) for n in BLOCKS})
        ms = [Macro.from_json(m) for m in d.get("macro_list", [])] or decode_macros(b["macros"])
    except (KeyError, TypeError) as e:
        raise ValueError(f"Not a valid profile file ({e}).") from e
    return b, ms


# config bytes a profile may restore; everything else stays as the keyboard has it
CFG_RESTORE = sorted({*CFG.values(), *range(0x3A, 0x62)})
