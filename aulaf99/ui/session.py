"""State shared by the pages: what the keyboard holds, the staged edits, and the files in core.DATA."""
import copy, json, re, time

from PySide6.QtCore import QObject, Signal

from .. import core, device
from .fake import default_blocks
from .worker import backup_fits, merge, write_atomic

MAX_FILE = 2_000_000
LAYERS = [f"layer{n}" for n in range(4)]
LIMITS = {"debounce": 4, "perkey_on": 1, "effect": 21, "winlock": 1, "tap_time": 255, "sleep": 40, "os_mode": 3,
          "strip_mode": 4, "strip_color": 6, "strip_brightness": 4, "strip_speed": 2, "perkey_brightness": 4}
DEFAULTS = {"swatches": [], "close_to_tray": True, "tray_hint": True,
            "music": {"effect": 0, "colorful": True, "color": [0, 170, 255], "gain": 1.0, "smooth": 4},
            "live": "aurora", "live_options": {}}


# ---------------------------------------------------------------- checks on files
def read_json(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError("The file is too large.")
        d = json.loads(raw.decode("utf-8-sig"))
    except OSError as e:
        raise ValueError(f"Cannot read the file: {e.strerror}") from e
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        raise ValueError("This is not a JSON file.") from e
    if not isinstance(d, dict):
        raise ValueError("The file does not hold what was expected.")
    return d


def check_macro(m):
    m.name = re.sub(r"[\x00-\x1f\ud800-\udfff]", "", m.name).strip()
    m.name = core.stored_name(m.name) or "Macro"
    m.folder = re.sub(r"[\x00-\x1f\ud800-\udfff]", "", m.folder).strip("/ ")[:120]
    for e in m.events:
        lo, hi = {core.KEYEV: (1, 0xDF), core.MODEV: (0xE0, 0xE7), core.BUTTON: (1, 255)}.get(e.kind, (-128, 127))
        if not lo <= e.code <= hi:
            raise ValueError("Invalid macro event")
    return m


def macros_from_json(d):
    if d.get("format") != "aula-f99-macros" or not isinstance(d.get("macros"), list):
        raise ValueError("Not a macro file.")
    try:
        return [check_macro(core.Macro.from_json(m)) for m in d["macros"][:500]]
    except (KeyError, TypeError, AttributeError, OverflowError) as e:
        raise ValueError("The macro file is damaged.") from e
    except ValueError as e:
        raise ValueError(f"The macro file is damaged ({e}).") from e


def macros_to_json(macros, folders=()):
    return {"format": "aula-f99-macros", "version": 1, "folders": list(folders),
            "macros": [m.to_json() for m in macros]}


def content(macros):
    """What the keyboard keeps of the macros, for comparing."""
    return [(core.stored_name(m.name), m.events) for m in macros]


def profile_from_json(d, strict=True):
    """-> (blocks, macros), or ValueError."""
    try:
        blocks, macros = core.blocks_from_json(d)
        macros = [check_macro(m) for m in macros]
    except (AttributeError, OverflowError, IndexError) as e:
        raise ValueError("The profile is damaged.") from e
    store = blocks["macros"]
    held = core.decode_macros(store)
    if any(int.from_bytes(store[4 * i:4 * i + 2], "little") + int.from_bytes(store[4 * i + 2:4 * i + 4], "little")
           > core.STORE_MAX for i in range(len(held))):
        raise ValueError(f"Its macros need more than {core.STORE_MAX} bytes.")
    if content(macros) != content(held):
        macros = held
    if strict:
        cfg = blocks["config"]
        bad = [n for n, top in LIMITS.items() if cfg[core.CFG[n]] > top]
        # 90 s and 4 min: not offered here, but the official app sets them. Effects: brightness, speed and colour.
        if bad or cfg[core.CFG["effect"]] not in core.EFFECTS or cfg[core.CFG["sleep"]] not in {*core.SLEEP, 3, 8} or \
                any(cfg[o] > 9 or cfg[o + 1] >> 4 > 4 or cfg[o + 1] & 15 > 7 for o in range(0x3A, 0x62, 2)):
            raise ValueError("The profile holds settings this keyboard does not have.")
        # written afresh, so that no malformed store reaches the keyboard
        macros = [check_macro(m) for m in macros]
        blocks["macros"] = core.encode_macros(macros).ljust(4096, b"\0")
        for i, n in enumerate(LAYERS):
            for slot in range(127):
                code = core.get_binding(blocks[n], slot)
                if code == core.KEY["Escape"].fn and (i, slot) != (1, core.ESC_SLOT):
                    raise ValueError("The profile puts the factory reset on another key.")
                if code[0] == 3 and (code[3] >= len(macros) or code[1] not in core.REPEAT):
                    raise ValueError("The profile assigns a macro that it does not contain.")
    return blocks, macros


def clean_filename(name):
    name = re.sub(r"[\x00-\x1f/\\:*?\"<>|\ud800-\udfff]", "", name).strip(" .")[:60].rstrip(" .")
    if not name:
        raise ValueError("Give it a name.")
    return name


# ---------------------------------------------------------------- session
class Session(QObject):
    changed = Signal()            # staged or live data changed
    status_changed = Signal()
    message = Signal(str, bool)   # text, is an error

    def __init__(self, worker, data):
        super().__init__()
        self.worker, self.data = worker, data
        self.status, self.detail = "searching", ""
        self.identity, self.model, self.backup_error = None, None, None
        self.live, self.staged = None, default_blocks()
        self.busy, self.hush = "", False    # hush: do not cover the last message
        self.settings = {**DEFAULTS, "music": dict(DEFAULTS["music"]), "live_options": {}}
        self._load_settings()
        self.macros, self.folders = [], []
        try:
            d = read_json(self.library)
            self.macros = macros_from_json(d)
            self.folders = [str(f) for f in d.get("folders", []) if isinstance(f, str)]
        except ValueError:
            if self.library.exists():   # keep a damaged file for the user instead of overwriting it
                n, aside = 1, self.library.with_suffix(".damaged")
                while aside.exists():
                    n += 1
                    aside = self.library.with_suffix(f".damaged{n}")
                self.library.replace(aside)
        worker.connected.connect(self._connected)
        worker.lost.connect(self._lost)

    @property
    def library(self):
        return self.data / "macros.json"

    # ---- app settings
    def _load_settings(self):
        try:
            d = read_json(self.data / "settings.json")
        except ValueError:
            return
        rgb = lambda c: isinstance(c, list) and len(c) == 3 and all(type(v) is int and 0 <= v <= 255 for v in c)
        if isinstance(d.get("swatches"), list):
            self.settings["swatches"] = [c for c in d["swatches"] if rgb(c)][:10]
        for k in ("close_to_tray", "tray_hint"):
            if isinstance(d.get(k), bool):
                self.settings[k] = d[k]
        if isinstance(d.get("live"), str):          # the Live page checks these against its effects
            self.settings["live"] = d["live"]
        if isinstance(d.get("live_options"), dict):
            self.settings["live_options"] = {k: v for k, v in d["live_options"].items() if isinstance(v, dict)}
        m, out = d.get("music"), self.settings["music"]
        if isinstance(m, dict):
            for k, ok in (("effect", lambda v: type(v) is int and 0 <= v < 10), ("colorful", lambda v: type(v) is bool),
                          ("color", rgb), ("gain", lambda v: type(v) in (int, float) and .1 <= v <= 5),
                          ("smooth", lambda v: type(v) is int and 0 <= v <= 10)):
                if k in m and ok(m[k]):
                    out[k] = m[k]

    def save_settings(self):
        self._save(self.data / "settings.json", self.settings)

    def _save(self, path, obj):
        try:
            write_atomic(path, json.dumps(obj, indent=1))
            return True
        except OSError as e:
            self.message.emit(f"Could not save {path.name}: {e.strerror}", True)
            return False

    # ---- connection
    @property
    def can_write(self):
        return self.status == "ready" and not self.busy

    def _connected(self, info):
        self.identity, self.model, self.backup_error = info["identity"], info["model"], info["backup_error"]
        self.status = "ready" if self.model and not self.backup_error else "readonly"
        self.detail = ""
        dropped = self._load(info["blocks"])
        self.status_changed.emit()
        if dropped:
            self.message.emit(dropped, True)

    def _lost(self, kind, text):
        self.status, self.detail = kind, text
        self.status_changed.emit()

    def _load(self, new):
        """Take over what the keyboard holds now and keep edits that were not applied.
        -> a text for the user if some could not be kept."""
        dropped = ""
        new = {n: new[n] for n in core.BLOCKS}
        old, mine = self.live, self.staged
        held = core.decode_macros(new["macros"])
        if old is None:
            self.staged = dict(new)
            self.macros = self._reconcile(held)
        else:
            self.staged = {n: merge(old[n], mine[n], new[n]) for n in ("config", "palette", "perkey")}
            same = all(new[n] in (old[n], mine[n]) for n in LAYERS) and \
                content(held) in (content(core.decode_macros(old["macros"])), content(self.macros))
            for n in LAYERS:
                self.staged[n] = mine[n] if same else new[n]
            self.staged["macros"] = new["macros"]    # macro edits are in self.macros
            if not same:
                if any(mine[n] not in (old[n], new[n]) for n in LAYERS) or \
                        content(self.macros) not in (content(core.decode_macros(old["macros"])), content(held)):
                    dropped = ("The keys or macros in the keyboard were changed elsewhere, so your unsaved changes to them "
                               f"were dropped. Your macros were saved in {self.data}.")
                self._keep_library()
                self.macros = self._with_folders(held)
        self.live = new
        self.save_library()
        self.changed.emit()
        return dropped

    def _with_folders(self, held):
        for m in held:
            m.folder = next((x.folder for x in self.macros if core.stored_name(x.name) == m.name), "")
        return held

    def _reconcile(self, held):
        """The keyboard decides the order, the library the content; library-only macros go to the end."""
        rest, out = list(self.macros), []
        for m in held:
            mine = next((x for x in rest if core.stored_name(x.name) == m.name), None)
            if mine:
                rest.remove(mine)
            out.append(mine or m)
        return out + rest

    # ---- edits
    def changes(self):
        """Names of the parts that differ from the keyboard."""
        if self.live is None:
            return []
        a, b = self.staged, self.live
        out = [n for n in ("palette", *LAYERS) if a[n] != b[n]]
        if a["perkey"][:378] != b["perkey"][:378]:
            out.append("perkey")
        if self.config_changes():
            out.append("config")
        if content(self.macros) != content(core.decode_macros(b["macros"])):
            out.append("macros")
        return out

    def config_changes(self):
        a, b = self.staged["config"], self.live["config"]
        return {o: a[o] for o in core.CFG_RESTORE if a[o] != b[o]}

    def cfg(self, name):
        return self.staged["config"][core.CFG[name]]

    def _patch(self, changes):
        c = bytearray(self.staged["config"])
        for o, v in changes.items():
            c[o] = v
        self.staged["config"] = bytes(c)

    def set_cfg(self, **values):
        self._patch({core.CFG[n]: v for n, v in values.items()})
        self.changed.emit()

    @property
    def effect(self):
        return core.PER_KEY if self.cfg("perkey_on") else self.cfg("effect")

    def effect_state(self, e):
        return core.effect_state(self.staged["config"], self.staged["palette"], e)

    def set_effect(self, e, st=None):
        if st is None and e not in (0, core.PER_KEY):
            st = self.effect_state(e)
        ch, self.staged["palette"] = core.effect_changes(self.staged["palette"], e, st)
        self._patch(ch)
        self.changed.emit()

    def colors(self):
        return core.perkey_get(self.staged["perkey"])

    def set_colors(self, colors):
        """Paint {slot: rgb} and select the custom effect."""
        b = self.staged["perkey"]
        full = {s: (b[s], b[126 + s], b[252 + s]) for s in range(126)}
        self.staged["perkey"] = core.perkey_block({**full, **colors})
        self.set_effect(core.PER_KEY)

    def binding(self, layer, slot):
        return core.get_binding(self.staged[f"layer{layer}"], slot)

    def set_binding(self, layer, slot, code):
        n = f"layer{layer}"
        self.staged[n] = core.set_binding(self.staged[n], layer, slot, code)
        self.changed.emit()

    def reset_layer(self, layer):
        self.staged[f"layer{layer}"] = core.factory_layer(layer)
        self.changed.emit()

    def macro_users(self, index):
        """[(layer, key)] of keys that play macro number index."""
        return [(n, k) for n in range(4) for k in core.KEYS
                if (c := self.binding(n, k.slot))[0] == 3 and c[3] == index]

    def set_macros(self, macros, new_index=None):
        """Replace the list. new_index maps old numbers to new ones; None means deleted."""
        if new_index:
            for n, name in enumerate(LAYERS):
                b, factory = bytearray(self.staged[name]), core.factory_layer(n)
                for p in range(0, 504, 4):
                    if b[p] == 3 and b[p + 3] in new_index:
                        to = new_index[b[p + 3]]
                        if to is None:
                            b[p:p + 4] = factory[p:p + 4]
                        else:
                            b[p + 3] = to
                self.staged[name] = bytes(b)
        self.macros = macros
        self.save_library()
        self.changed.emit()

    def reorder_macros(self, order):
        """order = old numbers in their new order; numbers left out are deleted."""
        self.set_macros([self.macros[i] for i in order],
                        {i: order.index(i) if i in order else None for i in range(len(self.macros))})

    def update_macro(self, index, macro):
        self.set_macros([macro if i == index else m for i, m in enumerate(self.macros)])

    def unique_name(self, name, skip=None):
        used = {core.stored_name(m.name) for i, m in enumerate(self.macros) if i != skip}
        name = core.stored_name(name.strip() or "Macro")
        out, n = name, 2
        while out in used:
            out = f"{core.stored_name(name, 26)} {n}"
            n += 1
        return out

    def macro_bytes(self):
        """-> (bytes used, error text or "")"""
        try:
            b = core.encode_macros(self.macros)
        except ValueError as e:
            return core.STORE_MAX, str(e)
        return max((int.from_bytes(b[4 * i:4 * i + 2], "little") + int.from_bytes(b[4 * i + 2:4 * i + 4], "little")
                    for i in range(len(self.macros))), default=0), ""

    def save_library(self):
        def readable(m):     # one that is not would make the whole file unreadable; the keyboard still has it
            try:
                return check_macro(copy.deepcopy(m))
            except ValueError:
                return False
        self._save(self.library, macros_to_json([m for m in self.macros if readable(m)], self.folders))

    def _keep_library(self):
        """Set the current macros aside before other macros replace them."""
        if self.macros:
            self._save(self.data / time.strftime("macros-replaced-%Y%m%d-%H%M%S.json"),
                       macros_to_json(self.macros, self.folders))

    def blocks(self):
        """The staged state as profile blocks. ValueError if the macros do not fit."""
        b = dict(self.staged)
        if "macros" in self.changes() or self.live is None:
            b["macros"] = core.encode_macros(self.macros).ljust(4096, b"\0")
        return core.check_blocks(b)

    # ---- writing
    def revert(self):
        if self.live is None:
            return
        if "macros" in self.changes():
            self._keep_library()
            self.macros = self._with_folders(core.decode_macros(self.live["macros"]))
            self.save_library()
        self.staged = dict(self.live)
        self.changed.emit()

    def _start(self, text, job, done):
        self.busy, self.hush = text, False
        self.status_changed.emit()

        def finish(value, error):
            self.busy = ""
            if error:
                self.message.emit(error, True)
                self.status_changed.emit()
                self.reload(quiet=True)   # part of it may have been written
            else:
                done(value)
                self.status_changed.emit()
        self.worker.submit(job, finish)

    def apply(self):
        if not self.can_write or not (changed := self.changes()):
            return
        try:
            mine = self.blocks()
        except ValueError as e:
            self.message.emit(str(e), True)
            return
        base, patch = self.live, self.config_changes()

        def job(kb):
            # macros first, so that no key ever points at a missing macro
            if "macros" in changed:
                kb.write(0x05, 0, mine["macros"][:core.STORE_MAX])
            for n in range(4):
                if f"layer{n}" in changed:
                    now = kb.read_stable(0x83, n, 512)
                    if now[510:] != core.MARK:
                        raise device.DeviceError("The keyboard sent an incomplete key layer; it was not changed.")
                    kb.write(0x03, n, merge(base[f"layer{n}"], mine[f"layer{n}"], now, 4))
            if "palette" in changed:
                kb.write(0x0A, 0, merge(base["palette"], mine["palette"], kb.read_stable(0x8A, 0, 512)))
            if "perkey" in changed:
                kb.write(0x06, 0, merge(base["perkey"], mine["perkey"], kb.read_stable(0x86, 0, 384)))
            if patch:
                kb.patch_config(patch)
            return kb.snapshot()

        def done(new):
            self._load(new)
            self.message.emit("Saved to the keyboard.", False)
        self._start("Writing to the keyboard…", job, done)

    def apply_blocks(self, blocks, macros, text):
        """Write a whole profile now. Edits that were not applied are dropped."""
        if not self.can_write:
            self.message.emit("The keyboard is not ready.", True)
            return

        def job(kb):
            try:
                kb.apply(blocks)
            except (device.DeviceError, OSError) as e:
                raise device.DeviceError(f"{e} The keyboard may now hold only a part of these settings.") from e
            return kb.snapshot()

        def done(new):
            if content(macros) != content(self.macros):
                self._keep_library()
            self.live = {n: new[n] for n in core.BLOCKS}
            self.staged = dict(self.live)
            self.macros = copy.deepcopy(macros)
            self.folders = sorted({*self.folders, *(m.folder for m in macros if m.folder)})
            self.save_library()
            self.changed.emit()
            self.message.emit(text, False)
        self._start("Writing to the keyboard…", job, done)

    def reload(self, quiet=False):
        if self.status not in ("ready", "readonly") or self.busy:
            return
        self.busy, self.hush = "Reading the keyboard…", quiet
        self.status_changed.emit()

        def finish(new, error):
            self.busy = ""
            dropped = self._load(new) if new else ""
            if not quiet:
                self.message.emit(error or dropped or "Read the keyboard again.", bool(error or dropped))
            self.status_changed.emit()
        self.worker.submit(lambda kb: kb.snapshot(), finish)

    def factory_reset(self):
        """Factory keys and standard effect colours, written as a normal profile."""
        b = dict(self.live)
        for n in range(4):
            b[f"layer{n}"] = core.factory_layer(n)
        p = bytearray(b["palette"])
        p[21:441] = default_blocks()["palette"][21:441]
        b["palette"] = bytes(p)
        self.apply_blocks(b, self._with_folders(core.decode_macros(b["macros"])), "Factory defaults restored.")

    # ---- profiles
    @property
    def profile_dir(self):
        return self.data / "profiles"

    def profiles(self):
        return sorted((p.stem for p in self.profile_dir.glob("*.json")), key=str.casefold)

    def profile_path(self, name):
        return self.profile_dir / (clean_filename(name) + ".json")

    def save_profile(self, name):
        p = self.profile_path(name)
        if self._save(p, core.blocks_to_json(self.blocks(), self.macros)):
            return p.stem

    def import_profile(self, path, name):
        blocks, macros = profile_from_json(read_json(path))
        p = self.profile_path(name)
        if self._save(p, core.blocks_to_json(blocks, macros)):
            return p.stem

    def apply_profile(self, name):
        blocks, macros = profile_from_json(read_json(self.profile_path(name)))
        self.apply_blocks(blocks, macros, f"Profile “{name}” is on the keyboard.")

    def backups(self):
        """Backups of the connected keyboard; another one's settings must not get into it."""
        files = sorted((self.data / "backups").glob("*.json"))
        return files if self.identity is None else [f for f in files if backup_fits(f, self.identity)]

    def restore_backup(self, path):
        if self.identity is not None and not backup_fits(path, self.identity):
            raise ValueError("This backup is damaged or belongs to another keyboard.")
        blocks, macros = profile_from_json(read_json(path), strict=False)
        self.apply_blocks(blocks, macros, "Your original settings are back.")
