"""The one thread that talks to the keyboard."""
import json, os, threading, time
from collections import deque

from PySide6.QtCore import QObject, Signal

from .. import core, device
from .fake import BackendError

POLL = 1.5
FRAME_GAP = .05     # seconds; the keyboard drops key presses above 20 pictures a second


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text)
    os.replace(tmp, path)


def backup_fits(path, identity):
    """Is this a complete backup of a keyboard with this identity?"""
    try:
        d = json.loads(path.read_text())
        return all(n in d for n in core.BLOCKS) and d.get("identity", identity.hex()) == identity.hex()
    except (OSError, ValueError, TypeError, AttributeError):
        return False


class RealBackend:
    def open(self):
        path = device.find()
        if not path:
            raise BackendError("none", "")
        try:
            return device.Keyboard(path)
        except (device.DeviceError, OSError) as e:
            cause = e.__cause__ or e.__context__
            if isinstance(cause, PermissionError):
                raise BackendError("noperm", str(e))
            raise BackendError("busy" if isinstance(cause, BlockingIOError) else "error", str(e))

    def present(self, kb):
        try:  # a replugged keyboard gets a new node, even under the same name
            return kb.fd is not None and os.fstat(kb.fd).st_ino == os.stat(kb.path).st_ino
        except OSError:
            return False


class Worker(QObject):
    connected = Signal(object)       # {"identity", "model", "blocks", "backup_error"}
    lost = Signal(str, str)          # kind, text
    _done = Signal(object, object, object)

    def __init__(self, backend, data):
        super().__init__()
        self.backend, self.data = backend, data
        self.cond = threading.Condition()
        self.jobs, self.picture, self.stopping = deque(), None, False
        self._done.connect(self._call)
        self.thread_ = threading.Thread(target=self._run, name="keyboard-io", daemon=True)

    def start(self):
        self.thread_.start()

    def stop(self):
        with self.cond:
            self.stopping = True
            self.cond.notify()
        if self.thread_.is_alive():
            self.thread_.join(15)    # lets a running write finish

    def submit(self, fn, done):
        """Run fn(keyboard) on the thread, then done(value, error) on the UI thread."""
        with self.cond:
            self.jobs.append((fn, done))
            self.cond.notify()

    def show(self, rgb):
        """Queue a live picture. Only the newest one is kept; dropped while a job runs."""
        with self.cond:
            self.picture = rgb
            self.cond.notify()

    def _call(self, done, value, error):
        done(value, error)

    def _run(self):
        kb, state, check, shown = None, None, 0.0, 0.0
        while True:
            with self.cond:
                if not (self.jobs or self.picture or self.stopping):
                    self.cond.wait(max(.01, check - time.monotonic()))
                job = self.jobs.popleft() if self.jobs else None
                picture, self.picture = (None if job else self.picture), None
                if self.stopping and not job:
                    break
            if job and kb is None:
                self._done.emit(job[1], None, "The keyboard is not connected.")
                continue
            if job:
                try:
                    value, error = job[0](kb), None
                except (device.DeviceError, OSError, ValueError) as e:
                    value, error = None, str(e)
                self._done.emit(job[1], value, error)
                with self.cond:
                    self.picture = None
                if error:
                    check = 0.0
            elif picture and kb is not None:
                time.sleep(max(0, shown + FRAME_GAP - time.monotonic()))
                try:
                    kb.frame(picture)
                except (device.DeviceError, OSError):
                    check = 0.0
                shown = time.monotonic()
            if time.monotonic() < check:
                continue
            check = time.monotonic() + POLL
            if kb is not None:
                if self.backend.present(kb):
                    continue
                kb.close()
                kb = None
                state = ("unplugged", "")
                self.lost.emit(*state)
                continue
            try:
                kb = self.backend.open()
                snap = kb.snapshot()
                self.connected.emit({"identity": kb.identity, "model": kb.model, "blocks": snap,
                                     "backup_error": self._backup(snap)})
                state = None
            except (BackendError, device.DeviceError, OSError) as e:
                if kb is not None:
                    kb.close()
                    kb = None
                new = (getattr(e, "kind", "error"), str(e))
                if new != state and not (state and state[0] == "unplugged" and new[0] == "none"):
                    state = new
                    self.lost.emit(*state)
        if kb is not None:
            kb.close()

    def _backup(self, snap):
        folder = self.data / "backups"
        try:
            if not any(backup_fits(p, snap["identity"]) for p in folder.glob("*.json")):
                stem, n = time.strftime("original-%Y%m%d-%H%M%S"), 1
                path = folder / f"{stem}.json"
                while path.exists():
                    n += 1
                    path = folder / f"{stem}-{n}.json"
                write_atomic(path, json.dumps({n: bytes(v).hex() for n, v in snap.items()}, indent=1))
        except OSError as e:
            return str(e)
        return None


def merge(base, mine, theirs, step=1):
    """Take my edits (mine vs base) over what the keyboard has now."""
    return b"".join(mine[i:i + step] if mine[i:i + step] != base[i:i + step] else theirs[i:i + step]
                    for i in range(0, len(mine), step))
