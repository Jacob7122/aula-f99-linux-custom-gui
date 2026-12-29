"""Wired AULA F99 transport (hidraw feature report 6). Standard library only.

Only the opcodes in READS/WRITES can ever be sent. Report 5 (bootloader door)
and 0x77 (flash write) are deliberately unreachable.
"""
import errno, fcntl, glob, os, threading, time

SIZE = 520
SFEATURE = 0xC0004806 | SIZE << 16
GFEATURE = 0xC0004807 | SIZE << 16
READS = {0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x8A}
WRITES = {0x03, 0x04, 0x05, 0x06, 0x08, 0x0A}
MODELS = {bytes.fromhex("0300000000a4"): "AULA F99",
          bytes.fromhex("03000000009a"): "AULA F99 Wired"}
MARK = b"\x5a\xa5"


class DeviceError(Exception):
    pass


def find():
    """hidraw path of the keyboard's configuration interface, or None."""
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            ue = open(h + "/device/uevent").read().upper()
            desc = open(h + "/device/report_descriptor", "rb").read()
        except OSError:
            continue
        if "0003:0000258A:0000010C" in ue and b"\x85\x06" in desc and b"\x96\x07\x02\xb1\x02" in desc:
            return "/dev/" + os.path.basename(h)
    return None


class Keyboard:
    def __init__(self, path=None):
        self.path = path or find()
        if not self.path:
            raise DeviceError("No AULA F99 found. Connect it with the USB cable.")
        self.lock = threading.RLock()
        self.last = 0.0
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CLOEXEC)
        except PermissionError:
            raise DeviceError(f"No permission to open {self.path}. Install the udev rule.")
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self.fd)
            raise DeviceError("Another program is already configuring the keyboard.")
        try:
            self.identity = self.read(0x82, 1, 6)
        except Exception:
            self.close()
            raise
        self.model = MODELS.get(self.identity)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def _set(self, cmd, arg, chunks, idx, length, payload=b""):
        if self.fd is None:
            raise DeviceError("Keyboard is disconnected.")
        if cmd not in READS and cmd not in WRITES:
            raise DeviceError(f"Refusing unknown command {cmd:#x}")
        buf = bytearray(SIZE)
        buf[:8] = bytes((6, cmd, arg, 0, chunks, idx, length & 255, length >> 8))
        buf[8:8 + len(payload)] = payload
        assert len(buf) == SIZE
        for attempt in range(3):
            try:
                fcntl.ioctl(self.fd, SFEATURE, buf)
                return
            except OSError as e:
                if e.errno in (errno.ENODEV, errno.EBADF):
                    raise DeviceError("Keyboard was unplugged.") from e
                if attempt == 2:
                    raise DeviceError(f"Keyboard did not accept command {cmd:#x}: {e}") from e
                time.sleep(.07)

    def _chunk(self, cmd, arg, chunks, idx, length):
        for _ in range(5):
            time.sleep(max(0, self.last + .02 - time.monotonic()))
            self._set(cmd, arg, chunks, idx, length)
            time.sleep(.035)
            buf = bytearray(SIZE)
            buf[0] = 6
            try:
                n = fcntl.ioctl(self.fd, GFEATURE, buf)
            except OSError as e:
                if e.errno == errno.ENODEV:
                    raise DeviceError("Keyboard was unplugged.") from e
                n = 0
            self.last = time.monotonic()
            if n >= 8 + length and buf[1] == cmd and buf[2] == arg and buf[5] == idx:
                return bytes(buf[8:8 + length])
            time.sleep(.075)
        raise DeviceError(f"No valid reply to read {cmd:#x}")

    def read(self, cmd, arg, length):
        with self.lock:
            chunks = (length + 511) // 512
            return b"".join(self._chunk(cmd, arg, chunks, i, min(512, length - 512 * i)) for i in range(chunks))

    def read_stable(self, cmd, arg, length):
        """Two identical consecutive reads; a busy keyboard can return junk."""
        with self.lock:
            prev = self.read(cmd, arg, length)
            for _ in range(4):
                cur = self.read(cmd, arg, length)
                if cur == prev:
                    return cur
                prev = cur
        raise DeviceError(f"Unstable replies to read {cmd:#x}")

    def snapshot(self):
        with self.lock:
            s = {"identity": self.identity, "config": self.read_stable(0x84, 0, 128),
                 "palette": self.read_stable(0x8A, 0, 512), "perkey": self.read_stable(0x86, 0, 384)}
            for n in range(4):
                s[f"layer{n}"] = self.read_stable(0x83, n, 512)
            s["macros"] = self.read_stable(0x85, 0, 4096)
        if s["config"][126:] != MARK:
            raise DeviceError("Config block is incomplete.")
        return s

    # ---- writes -------------------------------------------------------
    def _guard(self):
        if not self.model:
            raise DeviceError(f"Unknown model {self.identity.hex()}; refusing to write.")

    def write(self, cmd, arg, data, settle=.4):
        """Write a stored block, then verify it by reading it back."""
        self._guard()
        with self.lock:
            time.sleep(max(0, self.last + .1 - time.monotonic()))
            chunks = (len(data) + 511) // 512
            for i in range(chunks):
                part = data[512 * i:512 * i + 512]
                self._set(cmd, arg, chunks, i, len(part), part)
                time.sleep(.06)
            time.sleep(settle)
            self.last = time.monotonic()
            for _ in range(3):
                n = 378 if cmd == 6 else len(data)  # per-key bytes 378+ are padding
                if self.read(cmd | 0x80, arg, len(data))[:n] == data[:n]:
                    return
                time.sleep(.2)
        raise DeviceError(f"The keyboard did not store block {cmd:#x} as sent.")

    def patch_config(self, changes):
        """Change only the given {offset: value} bytes of the live config."""
        with self.lock:
            old = self.read_stable(0x84, 0, 128)
            if old[126:] != MARK:
                raise DeviceError("Config block is incomplete; nothing was written.")
            new = bytearray(old)
            for o, v in changes.items():
                new[o] = v
            new = bytes(new)
            if new != old:
                try:
                    self.write(0x04, 0, new, .2)
                except DeviceError:
                    try:
                        self.write(0x04, 0, old, .2)
                    except DeviceError:
                        pass
                    raise
            return new

    def frame(self, rgb):
        """Show one live picture: 126 (r,g,b) tuples. Not stored."""
        self._guard()
        with self.lock:
            self._set(0x08, 0, 1, 0, 0x17A, bytes(c for px in rgb for c in px))
            self.last = time.monotonic()

    def apply(self, blocks):
        """Write a full profile, changing only blocks that differ."""
        from . import core
        core.check_blocks(blocks)
        with self.lock:
            cur = self.snapshot()
            # macros first, so that no key ever points at a missing macro
            if blocks["macros"] != cur["macros"]:
                self.write(0x05, 0, blocks["macros"][:core.STORE_MAX])
            for n in range(4):
                if blocks[f"layer{n}"] != cur[f"layer{n}"]:
                    self.write(0x03, n, blocks[f"layer{n}"])
            palette = blocks["palette"][:504] + cur["palette"][504:]  # behind the colours: the keyboard's own marker
            if palette != cur["palette"]:
                self.write(0x0A, 0, palette)
            if blocks["perkey"][:378] != cur["perkey"][:378]:
                self.write(0x06, 0, blocks["perkey"])
            self.patch_config({o: blocks["config"][o] for o in core.CFG_RESTORE})
