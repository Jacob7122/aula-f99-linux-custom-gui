import os,sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json,glob
from aulaf99.core import *
from aulaf99.ui.fake import FakeBackend, FakeKeyboard, default_blocks
own=glob.glob(str(DATA/"backups/original-*"))
b,_=blocks_from_json(json.load(open(own[0]))) if own else (default_blocks(),[])
ms=[Macro("Hi",[Event.key(0xE1,True,30),Event.key(0x0B,True,20),Event.key(0x0B,False,5),Event.key(0xE1,False,70000)]),Macro("wheel "*4,[Event(WHEEL,-3,True,1)]*20),Macro("c",[Event(BUTTON,1,True,9)])]
assert [m.to_json() for m in decode_macros(encode_macros(ms))]==[m.to_json() for m in ms]
assert encode_macros([Macro("A",[Event.key(4,True,20),Event.key(4,False,20)])])[:15].hex()=="04000b0002410000001404"+"80001404"
assert blocks_from_json(json.loads(json.dumps(blocks_to_json(b,ms))))[1]==ms
for n in range(2): print(n, factory_layer(n)==b[f"layer{n}"])
print({describe(k.fn) for k in KEYS if describe(k.fn).startswith("Unknown")}, effect_state(b["config"],b["palette"],11))


# ---- the session, the worker and the start-up, against a pretend keyboard
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import shutil, subprocess, tempfile, time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from aulaf99 import core, device
from aulaf99.ui import app as A, common, page_more, session as S

P = Path(__file__).resolve().parent.parent
q = QApplication([])
tmp = tempfile.TemporaryDirectory()
T = Path(tmp.name)
A_KEY = KEY["F1"].slot
one = lambda name, hid=4: Macro(name, [Event.key(hid, True), Event.key(hid, False)])


def until(cond, t=8):
    end = time.monotonic() + t
    while not cond():
        q.processEvents()
        time.sleep(.003)
        assert time.monotonic() < end, "timed out"


def start(name, kb=None):
    win = A.make(FakeBackend(kb or FakeKeyboard()), T / name, True, T / name / "autostart.desktop")
    win.msgs = []
    win.s.message.connect(lambda t, bad: win.msgs.append((t, bad)))
    win.s.worker.start()
    until(lambda: win.s.status != "searching")
    return win, win.s, win.s.worker.backend.kb


def rests(s):
    until(lambda: not s.busy)
    q.processEvents()
    until(lambda: not s.busy)


def replug(s, kb, change):
    kb.plugged = False
    until(lambda: s.status == "unplugged")
    change()
    kb.plugged = True
    until(lambda: s.status == "ready")


def refused(d, why=""):
    try:
        S.profile_from_json(d)
    except ValueError as e:
        assert why in str(e), e
    else:
        raise AssertionError("accepted: " + why)


def test_profile_after_apply():
    """A profile saved after new macros were applied holds those macros."""
    win, s, kb = start("a")
    s.set_macros([one("Mine")])
    s.set_binding(0, A_KEY, macro_binding(0))
    s.apply(); rests(s)
    assert s.changes() == []
    s.save_profile("P")
    blocks, macros = S.profile_from_json(S.read_json(s.profile_path("P")))
    assert [m.name for m in macros] == ["Mine"] and blocks["macros"] == kb.blocks["macros"]
    win.shut_down()


def test_long_emoji_name():
    win, s, kb = start("b")
    s.folders = ["F"]
    s.set_macros([Macro("x" + "\U0001f600" * 25, one("").events, "F")])
    s.apply(); rests(s)
    assert s.changes() == [] and s.macros[0].folder == "F" and not list(s.data.glob("macros-replaced*"))
    assert "\ufffd" not in decode_macros(kb.blocks["macros"])[0].name
    long, face = "\U0001f600" * 16, "\U0001f600"
    assert stored_name(long) == face * 15 == decode_macros(encode_macros([Macro(long)]))[0].name
    s.set_macros([Macro(long, one("").events, "F")])
    assert s.unique_name(long) == face * 13 + " 2"
    s.apply(); rests(s)
    assert s.changes() == []
    win.shut_down()
    win, s, _ = start("b", kb)        # the library finds the same macro again
    assert s.changes() == [] and [m.folder for m in s.macros] == ["F"]
    win.shut_down()


def test_import_checks():
    good = blocks_to_json({**default_blocks(), "macros": encode_macros([one("M")]).ljust(4096, b"\0")}, [one("M")])
    S.profile_from_json(good)
    def config(**at):
        c = bytearray.fromhex(good["config"])
        for o, v in at.items():
            c[int(o[1:])] = v
        return {**good, "config": c.hex()}
    refused(config(_60=200), "settings")          # brightness of effect 2
    refused(config(_61=0x97), "settings")         # its speed
    refused(config(_61=0x3F), "settings")         # its colour
    S.profile_from_json(config(_60=9, _24=3))     # both exist on real keyboards
    refused({**good, "layer0": set_binding(factory_layer(0), 0, A_KEY, KEY["Escape"].fn).hex()}, "factory reset")
    junk = S.profile_from_json({**good, "macros": "ff" * 4096, "macro_list": []})[0]
    assert not any(junk["macros"])
    n = "x" * 59 + " y"
    assert S.clean_filename(S.clean_filename(n)) == S.clean_filename(n)


def test_palette_marker_stays():
    kb = FakeKeyboard()
    kb.blocks["palette"] = kb.blocks["palette"][:504] + b"\3\0\0\0\0\xa4\1\x5a"
    kb.apply({**kb.blocks, "palette": bytes(512)})
    assert kb.blocks["palette"] == bytes(504) + b"\3\0\0\0\0\xa4\1\x5a"


def test_backup_per_keyboard():
    """The backup of one model is not taken for the original settings of another."""
    pro = default_blocks()
    pro["layer0"] = set_binding(pro["layer0"], 0, A_KEY, DISABLED)
    win, s, _ = start("c", FakeKeyboard(pro, bytes.fromhex("030000000158")))
    first = s.backups()
    assert s.status == "readonly" and len(first) == 1
    win.shut_down()
    win, s, kb = start("c")
    assert len(s.backups()) == 1 and s.backups() != first and first[0].exists()
    try:
        s.restore_backup(first[0])
    except ValueError:
        pass
    else:
        raise AssertionError("restored another keyboard's backup")
    win.shut_down()
    win, s, kb = start("c")
    assert len(list((T / "c/backups").iterdir())) == 2
    win.shut_down()


def test_dropped_edits_are_told():
    win, s, kb = start("d")
    s.set_macros([one("Mine")])
    s.set_binding(0, A_KEY, DISABLED)
    replug(s, kb, lambda: kb.blocks.update(layer1=set_binding(kb.blocks["layer1"], 1, A_KEY, DISABLED)))
    assert "dropped" in win.msgs[-1][0] and list(s.data.glob("macros-replaced*"))
    n = len(win.msgs)
    s.set_effect(4)
    replug(s, kb, lambda: None)
    assert len(win.msgs) == n and s.effect == 4
    win.shut_down()


def test_half_written_profile():
    win, s, kb = start("e")
    shown = []
    win.tray = type("Tray", (), {"showMessage": lambda _, *a: shown.append(a[1]), "setIcon": lambda *a: 0})()
    win.tray_live, win.tray_music = win.live.switch, win.music.switch
    s.set_effect(4)
    s.set_binding(0, A_KEY, DISABLED)
    s.set_binding(1, A_KEY, DISABLED)
    s.save_profile("P")
    s.revert()
    write = kb.write
    def fails(cmd, arg, *a, **k):
        if (cmd, arg) == (3, 1):
            raise device.DeviceError("No.")
        write(cmd, arg, *a, **k)
    kb.write = fails
    s.apply_profile("P"); rests(s)
    assert "only a part" in win.msgs[-1][0] and shown == [win.msgs[-1][0]]
    assert s.binding(0, A_KEY) == DISABLED and s.changes() == []     # shows what the keyboard holds now
    win.tray = None
    win.shut_down()


def test_junk_layer():
    win, s, kb = start("f")
    s.set_binding(0, A_KEY, DISABLED)
    read = kb.read_stable
    kb.read_stable = lambda cmd, arg, n: bytes(n) if cmd == 0x83 else read(cmd, arg, n)
    s.apply(); rests(s)
    assert not kb.log and win.msgs[-1][1] and "layer0" in s.changes()
    win.shut_down()


def test_odd_macro_from_the_keyboard():
    """A macro another program stored in an unusual form must not cost the user the library."""
    kb = FakeKeyboard()
    kb.blocks["macros"] = encode_macros([Macro("Odd", [Event(MODEV, 4)])]).ljust(4096, b"\0")
    win, s, _ = start("g", kb)
    s.macros[0].events[0].label()
    s.set_macros(s.macros + [one("Mine")])
    win.shut_down()
    win, s, _ = start("g", kb)
    assert [m.name for m in s.macros] == ["Odd", "Mine"] and not list(s.data.glob("*.damaged*"))
    win.shut_down()
    for text in ("{first", "{second"):
        (T / "g/macros.json").write_text(text)
        S.Session(win.s.worker, T / "g")
    assert sorted(p.read_text() for p in (T / "g").glob("*.damaged*")) == ["{first", "{second"]


def test_one_copy():
    code = ("import sys, time; from PySide6.QtCore import QCoreApplication; from aulaf99.ui import app\n"
            "q = QCoreApplication([]); time.sleep(max(0, float(sys.argv[1]) - time.time())); s = app.only_copy(b'show')\n"
            "print('first' if s else 'second', flush=True); time.sleep(2 if s else 0)")
    env = {**os.environ, "PYTHONPATH": str(P), "XDG_DATA_HOME": str(T / "one copy")}
    at = str(time.time() + 1.5)
    ps = [subprocess.Popen([sys.executable, "-c", code, at], env=env, stdout=subprocess.PIPE, text=True) for _ in range(6)]
    assert sorted(p.communicate(timeout=30)[0].strip() for p in ps) == ["first"] + ["second"] * 5


def test_install():
    """Into a home with awkward characters; a failed check must leave the installed copy alone."""
    home = T / "a b&c|$d'e"
    home.mkdir()
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("XDG_")}, "HOME": str(home)}
    run = lambda *a, **k: subprocess.run([str(P / "install.sh"), *a], env={**env, **k}, capture_output=True, text=True)
    r = run()
    assert r.returncode == 0, r.stderr
    exe, menu = home / ".local/bin/aula-f99", home / ".local/share/applications/aula-f99.desktop"
    r = subprocess.run([str(exe), "--help"], env=env, capture_output=True, text=True, cwd=home)
    assert r.returncode == 0 and "--demo" in r.stdout, r.stderr
    line = next(x for x in menu.read_text().splitlines() if x.startswith("Exec="))
    assert line == "Exec=" + page_more.desktop_quote(exe)
    try:
        from gi.repository import Gio, GLib
        f = GLib.KeyFile()
        f.load_from_file(str(menu), 0)
        assert GLib.shell_parse_argv(f.get_string("Desktop Entry", "Exec"))[1] == [str(exe)]
    except ImportError:
        pass
    fake = T / "bin"
    fake.mkdir()
    (fake / "python3").write_text("#!/bin/sh\nexit 1\n")
    (fake / "python3").chmod(0o755)
    assert run(PATH=f"{fake}:{os.environ['PATH']}").returncode == 1 and exe.exists() and menu.exists()
    auto = home / ".config/autostart/aula-f99.desktop"
    auto.parent.mkdir(parents=True)
    auto.write_text("x")
    keep = home / ".local/share/aula-f99/profiles/x.json"
    keep.parent.mkdir(parents=True)
    keep.write_text("{}")
    assert run("--remove").returncode == 0
    assert not exe.exists() and not auto.exists() and not (home / ".local/lib/aula-f99/packaging").exists() and keep.exists()


bad = 0
for name, fn in list(globals().items()):
    if name.startswith("test_"):
        try:
            fn()
            print("ok  ", name)
        except Exception:
            import traceback
            bad += 1
            print("FAIL", name)
            traceback.print_exc()
sys.stdout.flush()
tmp.cleanup()
os._exit(bool(bad))
