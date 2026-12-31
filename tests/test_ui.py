"""Drives every page against FakeKeyboard. Run: python3 tests/test_ui.py  (AULA_SHOTS=dir also saves pictures)"""
import json, math, os, struct, sys, tempfile, time, traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from aulaf99 import core, music
from aulaf99.ui import app as A, common, session as S, theme
from aulaf99.ui.fake import FakeBackend, FakeKeyboard, default_blocks
from aulaf99.ui.keymap import EVDEV

SHOTS = os.environ.get("AULA_SHOTS")
app = QApplication([])
theme.install(app)
asked = []
common.ask = lambda _, title, text, ok: (asked.append(text), True)[1]
L, C = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier
tmp = tempfile.TemporaryDirectory()
count = 0


def until(cond, what="condition", t=8):
    end = time.monotonic() + t
    while not cond():
        app.processEvents()
        time.sleep(.005)
        assert time.monotonic() < end, f"timed out: {what}"


def idle(ms=60):
    end = time.monotonic() + ms / 1000   # not QTest.qWait: it keeps the GIL, which stalls the I/O thread
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.003)


def make(kb=None, folder=None, start=True, error=None):
    global count
    count += 1
    data = folder or Path(tmp.name) / f"d{count}"
    be = FakeBackend(kb or FakeKeyboard())
    be.error = error
    win = A.make(be, data, True, data / "autostart.desktop")
    win.resize(1100, 700)
    win.show()
    if start:
        win.s.worker.start()
        until(lambda: win.s.status not in ("searching",), "connection")
    return win, be.kb


def close(win):
    win.shut_down()
    win.quitting = True
    win.close()
    win.deleteLater()


def shot(win, name):
    if SHOTS:
        idle(80)
        win.grab().save(f"{SHOTS}/{name}.png")


def click(b):
    assert b.isEnabled() and b.isVisible(), b.text()
    QTest.mouseClick(b, L)
    app.processEvents()


def click_key(board, kid, mods=Qt.KeyboardModifier.NoModifier):
    QTest.mouseClick(board, L, mods, board.key_rect(core.KEY[kid]).center().toPoint())


def choose(lst, text):
    it = lst.findItems(text, Qt.MatchFlag.MatchExactly)[0]
    lst.scrollToItem(it)
    app.processEvents()
    QTest.mouseClick(lst.viewport(), L, pos=lst.visualItemRect(it).center())


def save(win):
    click(win.apply)
    until(lambda: not win.s.busy, "apply")
    assert win.s.changes() == [], win.s.changes()


def press(w, evdev, down):
    kind = QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease
    app.sendEvent(w, QKeyEvent(kind, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier, evdev + 8, 0, 0, ""))


# ----------------------------------------------------------------
def test_lighting():
    win, kb = make()
    p, before = win.pages["Lighting"], dict(kb.blocks)
    assert len(list((win.s.data / "backups").glob("original-*.json"))) == 1
    assert not win.apply.isEnabled()
    choose(p.list, "Rainbow")
    assert p.speed.isEnabled() and not p.panel.isEnabled() and not p.colorful.isEnabled()
    choose(p.list, "Fixed on")
    assert not p.speed.isEnabled() and p.panel.isEnabled()
    choose(p.list, "Off")
    assert not p.bright.isEnabled() and not p.panel.isEnabled()
    choose(p.list, "Breathing")
    p.bright.slider.setValue(2)
    p.speed.slider.setValue(1)
    p.panel.hex.setText("#1280ff")
    QTest.keyClick(p.panel.hex, Qt.Key.Key_Return)
    click(p.panel.add)
    assert win.s.settings["swatches"] == [[0x12, 0x80, 0xFF]]
    p.strip_mode.activated.emit(3)
    p.strip_speed.slider.setValue(2)
    win.resize(1700, 1000)
    shot(win, "1-lighting-large")
    win.resize(1100, 700)
    idle()
    assert kb.log == [], "nothing may be written before Apply"
    shot(win, "1-lighting")
    save(win)
    c = kb.blocks["config"]
    assert c[core.CFG["effect"]] == 2 and c[core.CFG["perkey_on"]] == 0 and c[core.CFG["strip_mode"]] == 3
    assert core.effect_state(c, kb.blocks["palette"], 2) == core.EffectState(2, 1, False, (0x12, 0x80, 0xFF))
    assert {cmd for cmd, *_ in kb.log} == {0x04, 0x0A}
    assert all(kb.blocks[n] == before[n] for n in before if n not in ("config", "palette"))
    assert kb.threads == {"keyboard-io"}
    p.bright.slider.setValue(0)
    click(win.revert)
    assert win.s.effect_state(2).brightness == 2 and p.bright.slider.value() == 2
    # Fn shortcuts used meanwhile survive an unrelated Apply
    b = bytearray(kb.blocks["config"]); b[core.CFG["strip_color"]] = 5
    kb.blocks["config"] = bytes(b)
    p.speed.slider.setValue(3)
    save(win)
    assert kb.blocks["config"][core.CFG["strip_color"]] == 5 and win.s.cfg("strip_color") == 5
    close(win)


def test_light_bar():
    win, kb = make()
    p, cfg = win.pages["Lighting"], lambda n: kb.blocks["config"][core.CFG[n]]
    assert cfg("strip_mode") == 2 and not any(w.chosen for w in p.strip_colors)
    fits(win, p.strip_bright); fits(win, p.strip_speed); fits(win, p.strip_hint)
    for w, after in zip(p.strip_colors, p.strip_colors[1:]):
        assert w.width() == 26 and w.geometry().right() < after.geometry().left()
    assert p.strip_colors[-1].geometry().right() < p.strip_colors[-1].parentWidget().width() - 10
    click(p.strip_colors[4])                # magenta, while the bar cycles: becomes steady
    assert [w.chosen for w in p.strip_colors].index(True) == 4
    shot(win, "1-light-bar")
    save(win)
    assert (cfg("strip_mode"), cfg("strip_color")) == (3, 4)
    p.strip_mode.activated.emit(4)
    click(p.strip_colors[2])                # breathing stays breathing
    save(win)
    assert (cfg("strip_mode"), cfg("strip_color")) == (4, 2)
    p.strip_mode.activated.emit(0)
    win.s.set_cfg(strip_brightness=0)
    click(p.strip_colors[0])
    assert win.s.cfg("strip_brightness") == 4
    assert (win.s.cfg("strip_mode"), win.s.cfg("strip_color")) == (3, 0)
    win.s.revert()
    close(win)


def test_colors():
    win, kb = make()
    win.go("Custom colours")
    p, b = win.pages["Custom colours"], win.pages["Custom colours"].board
    click_key(b, "KeyA")
    click_key(b, "KeyS", C)
    assert b.selected == {core.KEY["KeyA"].slot, core.KEY["KeyS"].slot}
    click_key(b, "KeyS", C)
    assert b.selected == {core.KEY["KeyA"].slot}
    a, z = (b.key_rect(core.KEY[k]).center().toPoint() for k in ("KeyQ", "KeyE"))
    QTest.mousePress(b, L, pos=a)
    QTest.mouseMove(b, z)
    QTest.mouseRelease(b, L, pos=z)
    assert b.selected == {core.KEY[k].slot for k in ("KeyQ", "KeyW", "KeyE")}, b.selected
    p.panel._pick((10, 200, 30))
    click(p.paint)
    p.bright.slider.setValue(3)
    for i, k in enumerate(core.KEYS):
        if k.y > 3:
            win.s.set_colors({k.slot: (int(k.x * 12), 90, 255 - int(k.x * 12))})
    shot(win, "2-colours")
    save(win)
    got = core.perkey_get(kb.blocks["perkey"])
    assert got[core.KEY["KeyW"].slot] == (10, 200, 30) and got[core.KEY["Digit1"].slot] == (0, 0, 0)
    c = kb.blocks["config"]
    assert c[core.CFG["effect"]] == 21 and c[core.CFG["perkey_on"]] == 1 and c[core.CFG["perkey_brightness"]] == 3
    p.live.setChecked(True)
    idle(1100)
    n = len(kb.frames)
    assert 3 <= n <= 20 and kb.frames[-1][1][core.KEY["KeyW"].slot] == (7, 150, 22), n
    win.go("Lighting")
    idle(150)
    n = len(kb.frames)
    idle(300)
    assert len(kb.frames) == n, "preview must stop with the page"
    win.go("Custom colours")
    p.live.setChecked(False)
    click(p.fill)
    assert set(win.s.colors().values()) == {(10, 200, 30)}
    click(p.clear)
    assert set(win.s.colors().values()) == {(0, 0, 0)}
    b.setFocus()
    QTest.keyClick(b, Qt.Key.Key_A, C)
    assert len(b.selected) == 99
    close(win)


def test_keys():
    win, kb = make()
    win.go("Keys")
    p, b = win.pages["Keys"], win.pages["Keys"].board
    slot = lambda k: core.KEY[k].slot
    assert not p.picker.isEnabled()
    click_key(b, "CapsLock")
    p.tabs.setCurrentIndex(2)
    app.processEvents()
    choose(p.picks["Multimedia"], "Mute")
    assert win.s.binding(0, slot("CapsLock")) == bytes.fromhex("020000e2") and slot("CapsLock") in b.marked
    click_key(b, "Fn")
    assert not p.picker.isEnabled() and not p.off.isEnabled() and not p.reset.isEnabled()
    p.assign(core.DISABLED)
    assert win.s.binding(0, core.FN_SLOT) == core.KEY["Fn"].base
    click_key(b, "F9")
    click(p.off)
    click_key(b, "F10")
    p.tabs.setCurrentIndex(5)
    app.processEvents()
    QTest.mouseClick(p.catch, L)
    press(p.catch, 29, True); press(p.catch, 54, True); press(p.catch, 46, True)
    shot(win, "3-keys-combo")
    click(p.use_combo)
    assert win.s.binding(0, slot("F10")) == bytes((0, 33, 0, 6))
    win.s.set_macros([core.Macro("Hello", [core.Event.key(11, True), core.Event.key(11, False)])])
    p.tabs.setCurrentIndex(6)
    app.processEvents()
    click_key(b, "F11")
    p.times.setValue(7)
    click(p.use_macro)
    assert win.s.binding(0, slot("F11")) == bytes((3, 1, 7, 0))
    p.mode.setCurrentIndex(1)
    assert not p.times.isEnabled()
    shot(win, "3-keys-macro")
    p.tabs.setCurrentIndex(0)
    click(p.group.button(1))
    click_key(b, "Escape")
    assert not p.picker.isEnabled()
    shot(win, "3-keys-fn")
    click(p.group.button(2))
    assert "Fn2" in p.warn.text() and p.warn.isVisible()
    click(p.group.button(3))
    p.tap.setChecked(True)
    p.time.setValue(300)
    click_key(b, "KeyJ")
    choose(p.picks["Keyboard"], "K")
    win.s.set_cfg(os_mode=2)
    shot(win, "3-keys-tap")
    assert "Mac" in p.warn.text()
    win.s.set_cfg(os_mode=0)
    save(win)
    assert kb.blocks["config"][core.CFG["tap_time"]] == 15
    assert core.get_binding(kb.blocks["layer3"], slot("KeyJ")) == bytes((0, 0, 0, 14))
    assert core.get_binding(kb.blocks["layer0"], slot("F9")) == core.DISABLED
    assert [m.name for m in core.decode_macros(kb.blocks["macros"])] == ["Hello"]
    order = [cmd for cmd, *_ in kb.log]
    assert order.index(0x05) < order.index(0x03), "macros go first"
    p.tap.setChecked(False)
    assert win.s.cfg("tap_time") == 0
    click(p.group.button(0))
    click_key(b, "F9")
    click(p.reset)
    assert win.s.binding(0, slot("F9")) == core.KEY["F9"].base
    click(p.reset_all)
    assert win.s.staged["layer0"] == core.factory_layer(0)
    win.go("Keys")
    b.setFocus()
    QTest.keyClick(b, Qt.Key.Key_Right)
    assert b.selected == {slot("F10")}
    close(win)


def test_macros():
    win, kb = make()
    win.go("Macros")
    p, s = win.pages["Macros"], win.s
    click(p.rec)
    assert p.recorder.on and p.rec.text() == "Stop"
    press(p.recorder, 42, True); idle(60); press(p.recorder, 35, True); press(p.recorder, 35, False)
    press(p.recorder, 54, True); press(p.recorder, 79, True); press(p.recorder, 15, True)
    QTest.mouseClick(p.recorder, Qt.MouseButton.RightButton)
    click(p.rec)
    ev = s.macros[0].events
    assert (ev[0].kind, ev[0].code) == (core.MODEV, 0xE1) and 45 <= ev[0].delay <= 400, ev[0]
    assert [e.code for e in ev[1:6]] == [11, 11, 0xE5, 0x59, 0x2B] and ev[6].kind == core.BUTTON and ev[6].code == 2
    assert sorted(e.code for e in ev if e.press) == sorted(e.code for e in ev if not e.press), "all released"
    p.new_macro(); p.new_macro()
    assert [m.name for m in s.macros] == ["Macro 1", "Macro 1 2", "Macro 1 3"]
    common.prompt = lambda *a: "Bye"
    p.rename()
    s.update_macro(1, core.Macro("Work", s.macros[1].events, "Games/Shooter"))
    p.select(1)
    p.kind.setCurrentIndex(p.kind.findData(core.KEYEV)); p.code.setCurrentIndex(p.code.findData(4))
    p.action.setCurrentIndex(0); p.delay.setValue(25)
    click(p.insert)
    p.kind.setCurrentIndex(p.kind.findData(core.WHEEL)); p.amount.setValue(-1)
    click(p.insert)
    assert [e.label() for e in s.macros[1].events] == ["A down", "A up", "Wheel -1"]
    p.table.clearSelection(); p.table.selectRow(2)
    click(p.ev_up)
    assert [e.label() for e in s.macros[1].events] == ["A down", "Wheel -1", "A up"]
    p.table.item(0, 1).setText("77")
    assert s.macros[1].events[0].delay == 77
    p.table.clearSelection(); p.table.selectRow(2)
    click(p.ev_del)
    assert p.warn.isVisible() and "A" in p.warn.text()
    p.table.clearSelection(); p.table.selectRow(1)
    p.kind.setCurrentIndex(p.kind.findData(core.KEYEV)); p.code.setCurrentIndex(p.code.findData(4))
    p.action.setCurrentIndex(2)
    click(p.replace)
    assert [e.label() for e in s.macros[1].events] == ["A down", "A up"]
    # bindings follow their macro
    f = [core.KEY[k].slot for k in ("F1", "F2", "F3")]
    for i in range(3):
        s.set_binding(i, f[i], core.macro_binding(i, 1, 2))
    p.select(0)
    p.move(1)                       # macro 0 <-> 2, the next one in the same (empty) folder
    assert [m.name for m in s.macros] == ["Bye", "Work", "Macro 1"]
    assert [s.binding(i, f[i])[3] for i in range(3)] == [2, 1, 0]
    shot(win, "4-macros")
    save(win)
    p.select(1)
    p.delete()
    assert "1 key uses it" in asked[-1]
    assert s.binding(0, f[0])[3] == 1 and s.binding(2, f[2])[3] == 0
    assert s.binding(1, f[1]) == core.KEY["F2"].fn
    save(win)
    assert [m.name for m in core.decode_macros(kb.blocks["macros"])] == ["Bye", "Macro 1"]
    out = Path(tmp.name) / "macros-export.json"
    p.export(True, str(out))
    p.import_(str(out))
    assert len(s.macros) == 4 and len({m.name for m in s.macros}) == 4
    n = len(s.macros)
    for bad in ("[]", "nope", '{"format":"aula-f99-macros","macros":[{"name":"x","events":[[1,5,1,1]]}]}',
                '{"format":"aula-f99-macros","macros":[{"name":"x","events":[[0,4,1,1e999]]}]}',
                '{"format":"aula-f99-macros","macros":[7]}'):
        out.write_text(bad)
        p.import_(str(out))
        assert len(s.macros) == n and win.toast.property("role") == "bad", bad
    s.set_macros(s.macros + [core.Macro("Big", [core.Event.key(4, True)] * 200)])
    log = len(kb.log)
    assert "bytes" in p.used.text() and p.used.property("role") == "bad"
    click(win.apply)
    idle()
    assert len(kb.log) == log and "Macros need" in win.toast.text()
    # the list is in the file, and the keyboard's own order wins on the next start
    folder = s.data
    close(win)
    win, _ = make(kb, folder)
    assert [m.name for m in win.s.macros][:2] == ["Bye", "Macro 1"] and len(win.s.macros) == n + 1
    click(win.revert)
    assert [m.name for m in win.s.macros] == ["Bye", "Macro 1"] and list(folder.glob("macros-replaced-*"))
    close(win)


def test_music():
    class Sine:
        t = 0
        def read(self):
            Sine.t += 1600
            return b"".join(struct.pack("<h", int(12000 * math.sin(i * .08))) for i in range(1600))
        def close(self):
            pass
    music.Capture = Sine
    win, kb = make()
    win.go("Music")
    p = win.pages["Music"]
    assert p.list.count() == 10
    p.list.setCurrentRow(3)
    p.gain.slider.setValue(25)
    click(p.switch)
    until(lambda: len(kb.frames) > 5, "frames")
    assert p.engine.effect == 3 and p.engine.gain == 2.5
    idle(300)
    shot(win, "5-music")
    # Apply while playing: no picture is sent between the writes
    kb.delay = .05
    win.s.set_effect(2)
    click(win.apply)
    until(lambda: not win.s.busy)
    assert win.s.changes() == []
    kb.delay, a = 0, time.monotonic()
    until(lambda: kb.frames[-1][0] > a, "music goes on")
    gap = max(y[0] - x[0] for x, y in zip(kb.frames, kb.frames[1:]))
    assert gap > .15, gap
    assert kb.threads == {"keyboard-io"}
    click(p.switch)
    assert not p.on
    p._failed("No sound source")
    assert p.error.isVisible()
    p.module = None
    p.refresh()
    assert not p.switch.isEnabled()
    close(win)


def test_live():
    win, kb = make()
    win.go("Live")
    p = win.live
    assert p.list.count() == 8
    idle(200)
    assert p.board.colors and not kb.frames, "a preview must stay on the screen"
    for i in range(8):                      # every effect with every choice fits
        p.list.setCurrentRow(i)
        for o, _ in list(p.rows):
            for value, _ in o.choices:
                p._set(o.id, value)
                for q, w in p.rows:
                    if not w.isHidden():
                        fits(win, w) if w.children() else None
        shot(win, f"5-live-{p.key}")
    choose(p.list, "Starfield")
    click(p.switch)
    until(lambda: len(kb.frames) > 5 and any(map(any, kb.frames[-1][1])), "frames")
    assert p.on and win.streaming() and "On the keyboard" in p.note.text()
    p._set("motion", "fly")
    assert p.player.engine.values["motion"] == "fly"
    old = p.player
    choose(p.list, "Fire")
    assert p.on and not old.running and p.player.engine.id == "fire"
    # Apply while playing: no picture is sent between the writes
    kb.delay = .05
    win.s.set_effect(2)
    click(win.apply)
    until(lambda: not win.s.busy)
    kb.delay, a = 0, time.monotonic()
    until(lambda: kb.frames[-1][0] > a, "it goes on")
    assert kb.threads == {"keyboard-io"}
    # one at a time
    class Quiet:
        def read(self): return b""
        def close(self): pass
    music.Capture = Quiet
    win.music.start()
    assert win.music.on and not p.on
    p.start()
    assert p.on and not win.music.on
    # an effect that breaks says so and stops
    p.player.engine.render = lambda t: 1 / 0
    until(lambda: not p.on and p.problem, "error")
    assert "division" in p.note.text() and p.switch.text() == "Start"
    p.start()
    p._set("height", 9)
    folder = win.s.data
    close(win)
    n = len(kb.frames)
    idle(150)
    assert len(kb.frames) == n
    d = json.loads((folder / "settings.json").read_text())
    assert d["live"] == "fire" and d["live_options"]["fire"]["height"] == 9
    d["live_options"] = {"fire": {"height": 999, "speed": "x"}, "rain": 3}
    (folder / "settings.json").write_text(json.dumps(d))
    win, _ = make(folder=folder)
    assert win.live.key == "fire" and win.live.values()["height"] == 6
    close(win)


def test_profiles():
    win, kb = make()
    win.go("Profiles")
    p, s = win.pages["Profiles"], win.s
    original = {n: kb.blocks[n] for n in core.BLOCKS}
    s.set_macros([core.Macro("Greet", [core.Event.key(11, True), core.Event.key(11, False)], "Chat")])
    s.set_binding(0, 6, core.macro_binding(0))
    s.set_effect(7)
    common.prompt = lambda *a: "Gam/ing"
    click(p.save)
    assert s.profiles() == ["Gaming"] and p.name() == "Gaming"
    click(win.revert)
    assert s.macros == []
    p._buttons()
    click(p.apply)
    until(lambda: not s.busy)
    assert s.effect == 7 and s.macros[0].folder == "Chat" and s.changes() == [] and kb.blocks["layer0"][27] == 0
    assert core.get_binding(kb.blocks["layer0"], 6) == core.macro_binding(0)
    click(p.dup)
    assert s.profiles() == ["Gaming", "Gaming 2"] and p.name() == "Gaming 2"
    common.prompt = lambda *a: "Work"
    click(p.ren)
    assert s.profiles() == ["Gaming", "Work"]
    out = Path(tmp.name) / "profile.json"
    p.export(str(out))
    p.import_(str(out))
    assert "profile" in s.profiles()
    shot(win, "6-profiles")
    good = json.loads(out.read_text())
    def bad(**kw):
        out.write_text(json.dumps({**good, **kw}))
        n = s.profiles()
        p.import_(str(out))
        assert s.profiles() == n and win.toast.property("role") == "bad", kw.keys()
    cfg = bytearray.fromhex(good["config"]); cfg[core.CFG["effect"]] = 99
    bad(config=cfg.hex())
    bad(layer0="00" * 512)
    bad(layer1=5)
    bad(macros="00" * 4096, macro_list=[])
    bad(palette="zz")
    out.write_text("x" * 3_000_000)
    p.import_(str(out))
    assert "too large" in win.toast.text()
    p._pick("profile")
    click(p.rem)
    assert "profile" not in s.profiles()
    click(p.restore)
    until(lambda: not s.busy)
    assert all(kb.blocks[n] == original[n] for n in original if n != "macros") and not any(kb.blocks["macros"])
    close(win)


def test_settings():
    win, kb = make()
    win.go("Settings")
    p, s = win.pages["Settings"], win.s
    p.sleep.setCurrentIndex(p.sleep.findData(30)); p.sleep.activated.emit(0)
    p.debounce.setCurrentIndex(4); p.debounce.activated.emit(4)
    p.os.setCurrentIndex(2); p.os.activated.emit(2)
    click(p.win)
    shot(win, "7-settings")
    save(win)
    c = kb.blocks["config"]
    assert [c[core.CFG[n]] for n in ("sleep", "debounce", "os_mode", "winlock")] == [30, 4, 2, 1]
    p.auto.click()
    t = win.autostart_file.read_text()
    assert "--tray" in t and "Exec=" in t and p.auto.isChecked()
    p.auto.click()
    assert not win.autostart_file.exists()
    s.set_binding(0, 6, core.DISABLED)
    s.set_effect(2, core.EffectState(4, 4, False, (1, 2, 3)))
    save(win)
    kb.log.clear()
    click(p.reset)
    until(lambda: not s.busy)
    assert kb.blocks["layer0"] == core.factory_layer(0) and kb.blocks["palette"] == default_blocks()["palette"]
    assert {c for c, *_ in kb.log} == {0x03, 0x0A} and kb.blocks["config"][core.CFG["sleep"]] == 30
    close(win)


def test_states():
    win, kb = make(error=("none", ""))
    assert "No keyboard found" in win.banner_text.text() and not win.pages["Lighting"].isEnabled()
    shot(win, "8-none")
    win.go("Macros")
    click(win.pages["Macros"].new)                 # works offline
    win.s.worker.backend.error = ("noperm", "x")
    until(lambda: win.s.status == "noperm")
    assert "70-aula-f99.rules" in win.banner_text.text() and win.copy_rule.isVisible()
    rule = [r for r in (Path(A.__file__).parents[2] / "packaging/70-aula-f99.rules").read_text().splitlines() if r[0] != "#"]
    assert rule == [A.RULE] and A.RULE in A.RULE_COMMAND
    shot(win, "8-noperm")
    win.s.worker.backend.error = None
    until(lambda: win.s.status == "ready")
    assert win.s.changes() == ["macros"] and not win.banner.isVisible() and not win.copy_rule.isVisible()
    # unplug with staged edits, come back, apply
    win.go("Lighting")
    win.s.set_effect(5)
    kb.plugged = False
    until(lambda: win.s.status == "unplugged")
    assert "unplugged" in win.banner_text.text() and not win.apply.isEnabled()
    shot(win, "8-unplugged")
    kb.plugged = True
    until(lambda: win.s.status == "ready")
    assert win.s.effect == 5 and "config" in win.s.changes()
    # a failed write says so and keeps the edits
    kb.fail_next = "The keyboard did not store block 0x5 as sent."
    click(win.apply)
    until(lambda: not win.s.busy)
    idle(100)
    until(lambda: not win.s.busy)
    assert "did not store" in win.toast.text() and win.s.effect == 5 and win.apply.isEnabled()
    save(win)
    assert kb.blocks["config"][core.CFG["effect"]] == 5
    # unplugged in the middle of a write
    win.s.set_effect(4)
    kb.delay = .05
    click(win.apply)
    kb.plugged = False
    until(lambda: win.s.status == "unplugged")
    kb.plugged, kb.delay = True, 0
    until(lambda: win.s.status == "ready" and not win.s.busy)
    assert win.s.effect == 4
    save(win)
    close(win)
    # unknown model: look, do not touch
    win, kb = make(FakeKeyboard(identity=bytes.fromhex("0300000000ff")))
    assert win.s.status == "readonly" and "unknown model" in win.banner_text.text()
    assert not win.pages["Lighting"].isEnabled()
    win.s.set_effect(3)
    assert not win.apply.isEnabled()
    win.s.apply(); win.s.apply_blocks(default_blocks(), [], "")
    win.go("Music")
    win.music.start()
    idle(200)
    assert kb.log == [] and kb.frames == [] and not win.music.on
    close(win)


def key_event(w, evdev, kind=QEvent.Type.KeyPress, key=Qt.Key.Key_A, mods=Qt.KeyboardModifier.NoModifier, auto=False):
    e = QKeyEvent(kind, key, mods, evdev + 8, 0, 0, "", auto)
    e.ignore()
    app.sendEvent(w, e)
    return e.isAccepted()


def fits(win, w):
    """Shown in full and inside the window."""
    idle()
    need = w.heightForWidth(w.width()) if w.hasHeightForWidth() else w.sizeHint().height()
    assert (win.width(), win.height()) == (1100, 700)
    assert w.isVisible() and w.height() >= need and win.rect().contains(w.mapTo(win, w.rect().bottomRight())), w.text()


def test_unconfirmed_notes():
    win, kb = make()
    win.go("Keys")
    p = win.pages["Keys"]
    win.s.set_macros([core.Macro("Hello", [core.Event.key(11, True), core.Event.key(11, False)])])
    click_key(p.board, "F1")
    p.tabs.setCurrentIndex(1)
    fits(win, p.mouse_note)
    assert "not confirmed" in p.mouse_note.text() and p.picks["Mouse"].isVisible()
    shot(win, "9-note-mouse")
    p.tabs.setCurrentIndex(6)
    idle()
    assert not p.mode_note.isVisible() and not p.warn.isVisible()
    p.mode.setCurrentIndex(p.mode.findData(4))
    assert not p.mode_note.isVisible()
    p.mode.setCurrentIndex(p.mode.findData(2))
    for os_mode in (0, 2):              # the warning about the mode takes a line more
        win.s.set_cfg(os_mode=os_mode)
        p.set_layer(0)
        fits(win, p.mode_note)
        fits(win, p.use_macro)
        shot(win, f"9-note-repeat-{os_mode}")
        p.set_layer(3)
        fits(win, p.warn)
        fits(win, p.mode_note)
        fits(win, p.use_macro)
        assert "tap or on a hold" in p.warn.text() and "not confirmed" in p.warn.text()
        shot(win, f"9-note-tap-{os_mode}")
    assert all(x in p.mode_note.text() for x in ("not confirmed", "unplug", "reopen", "change that key"))
    close(win)


def test_keys_show_what_is_stored():
    win, kb = make()
    win.go("Keys")
    p, s = win.pages["Keys"], win.s
    slot = lambda k: core.KEY[k].slot
    s.set_macros([core.Macro(n, [core.Event.key(11, True), core.Event.key(11, False)]) for n in ("One", "Two")])
    s.set_binding(0, slot("F1"), core.macro_binding(1, 1, 7))
    s.set_binding(0, slot("F2"), core.macro_binding(1, 4))
    click_key(p.board, "F1")
    assert (p.macro.currentIndex(), p.mode.currentData(), p.times.value()) == (1, 1, 7)
    click_key(p.board, "F2")
    assert (p.macro.currentIndex(), p.mode.currentData()) == (1, 4)
    p.set_layer(3)
    p.tap.setChecked(True)
    p.time.setValue(310)
    p.time.editingFinished.emit()
    assert p.time.value() == s.cfg("tap_time") * 20
    # a caught Ctrl+S that is still held must not reach the Apply shortcut
    p.set_layer(0)
    p.tabs.setCurrentIndex(5)
    app.processEvents()
    QTest.mouseClick(p.catch, L)
    key_event(p.catch, 29); key_event(p.catch, 31, key=Qt.Key.Key_S, mods=C)
    assert not p.catch.on and p.key.currentData() == 0x16
    over = QEvent.Type.ShortcutOverride
    assert key_event(p.catch, 31, over, Qt.Key.Key_S, C, True) and key_event(p.catch, 31, key=Qt.Key.Key_S, mods=C, auto=True)
    key_event(p.catch, 31, QEvent.Type.KeyRelease, Qt.Key.Key_S, C)
    assert not key_event(p.catch, 31, over, Qt.Key.Key_S, C)
    close(win)


def test_recorder():
    win, kb = make()
    win.go("Macros")
    p, s = win.pages["Macros"], win.s
    click(p.rec)
    r = p.recorder
    press(r, 30, True); press(r, 30, False)
    idle(80)
    press(r, 28, False)                 # Enter went down before recording: must not eat the pause
    press(r, 48, True)
    for _ in range(8):
        app.sendEvent(r, QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, 15), Qt.MouseButton.NoButton,
                                     Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    idle(80)
    p.name.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    p.name.setFocus()                   # focus loss ends it, with B still down
    assert not r.on and p.rec.text() == "Record"
    ev = s.macros[0].events
    assert [e.label() for e in ev] == ["A down", "A up", "B down", "Wheel +1", "B up"], ev
    assert ev[1].delay >= 75 and ev[3].delay >= 75, ev
    close(win)


def test_macro_editor():
    win, kb = make()
    win.go("Macros")
    p, s = win.pages["Macros"], win.s
    p.new_macro()
    p.action.setCurrentIndex(0)
    for hid in (4, 5):
        p.code.setCurrentIndex(p.code.findData(hid))
        click(p.insert)
    labels = lambda i=0: [e.label() for e in s.macros[i].events]
    assert labels() == ["A down", "A up", "B down", "B up"]
    p.table.clearSelection(); p.table.selectRow(0)
    p.new_macro()
    assert not p._rows()
    # an event that the lists do not know can still be changed
    s.update_macro(1, core.Macro("Odd", [core.Event(core.BUTTON, 8, True), core.Event(core.KEYEV, 0x87, True)]))
    for r, code in ((0, 8), (1, 0x87)):
        p.table.clearSelection(); p.table.selectRow(r)
        assert p.code.currentData() == code
        p.delay.setValue(33)
        click(p.replace)
        assert (s.macros[1].events[r].code, s.macros[1].events[r].delay) == (code, 33)
    # a new macro goes to the folder that is shown
    s.update_macro(1, core.Macro("Odd", [], "Games"))
    p.select(1)
    p.delete()
    p.new_macro()
    assert [m.folder for m in s.macros] == ["", ""]
    # the byte count is the end of the last record
    s.set_macros([core.Macro("é😀" * 3, [core.Event.key(4, True)] * n) for n in (3, 20, 40)])
    b = core.encode_macros(s.macros)
    assert s.macro_bytes()[0] == len(b.rstrip(b"\0")) and s.macro_bytes()[0] > 128
    # exporting to a name without its ending asks before it replaces a file
    old = Path(tmp.name) / "taken.json"
    old.write_text("mine")
    real, said = common.QFileDialog.getSaveFileName, common.ask
    common.QFileDialog.getSaveFileName = lambda *a: (str(old.with_suffix("")), "")
    common.ask = lambda *a: False
    p.export(True)
    assert old.read_text() == "mine"
    common.ask = said
    p.export(True)
    assert old.read_text() != "mine"
    common.QFileDialog.getSaveFileName = real
    close(win)


def test_small_things():
    win, kb = make()
    win.go("Custom colours")
    p, b = win.pages["Custom colours"], win.pages["Custom colours"].board
    for w in (p.paint, p.erase, p.fill, p.clear, p.all, p.pick, p.use, p.state, p.live):
        fits(win, w)
    shot(win, "9-colours-other")
    click_key(b, "KeyA"); click_key(b, "KeyS", C)
    at = b.key_rect(core.KEY["KeyS"]).center().toPoint()
    QTest.mousePress(b, L, C, at)
    QTest.mouseMove(b, at + QPoint(3, 3))
    QTest.mouseRelease(b, L, C, at + QPoint(3, 3))
    assert b.selected == {core.KEY["KeyA"].slot}, "a small slip must not undo the Ctrl-click"
    # a typed colour counts without Enter
    win.go("Lighting")
    p = win.pages["Lighting"]
    p.panel.hex.setFocus(); p.panel.hex.selectAll()
    QTest.keyClicks(p.panel.hex, "#0a141e")
    assert win.s.effect_state(win.s.effect).rgb == (10, 20, 30)
    click(p.panel.add)
    assert p.panel.own[0].accessibleName() == "Saved colour #0A141E"
    # a music setting changed just before quitting is kept
    win.go("Music")
    p = win.pages["Music"]
    p._failed("parec stopped: " + "connection refused " * 9)
    fits(win, p.error)
    fits(win, p.panel)
    assert not p.panel.geometry().intersects(p.error.geometry())
    shot(win, "9-music-error")
    p.smooth.slider.setValue(9)
    folder = win.s.data
    close(win)
    assert json.loads((folder / "settings.json").read_text())["music"]["smooth"] == 9


def test_window():
    win, kb = make()
    assert len(EVDEV) == 121 or len(EVDEV) > 110
    assert all(v in core.HID or 0xE0 <= v <= 0xE7 for v in EVDEV.values()), [hex(v) for v in EVDEV.values() if v not in core.HID]
    for (code, hid) in {30: 4, 28: 0x28, 96: 0x58, 97: 0xE4, 100: 0xE6, 125: 0xE3, 111: 0x4C, 82: 0x62, 83: 0x63, 74: 0x56,
                        78: 0x57, 87: 0x44, 88: 0x45, 99: 0x46, 119: 0x48, 43: 0x31, 41: 0x35, 57: 0x2C, 58: 0x39,
                        104: 0x4B, 109: 0x4E, 102: 0x4A, 107: 0x4D, 110: 0x49, 103: 0x52, 108: 0x51, 127: 0x65}.items():
        assert EVDEV[code] == hid, code
    # tray, as far as it goes without a desktop
    win.s.save_profile("A & B")
    win.has_tray = True
    win._make_tray()
    assert [a.text() for a in win.tray_menu.actions() if a.text()] == ["Show", "Live effect", "Music mode", "Profiles", "Quit"]
    win.tray_profiles.actions()[0].trigger()
    until(lambda: not win.s.busy)
    win.close()
    assert not win.isVisible() and not win.quitting and win.s.settings["tray_hint"] is False
    win.show_up()
    win.s.settings["close_to_tray"] = False
    win.s.set_effect(3)
    asked.clear()
    win.close()
    assert asked and "not on the keyboard" in asked[0] and win.quitting
    close(win)
    folder = Path(tmp.name) / "damaged"
    folder.mkdir()
    (folder / "macros.json").write_text("{oops")
    (folder / "settings.json").write_text('{"music": {"gain": "x", "effect": 77}, "swatches": [[1,2,900],[1,2,3]]}')
    win, _ = make(folder=folder)
    assert (folder / "macros.damaged").exists() and win.s.settings["swatches"] == [[1, 2, 3]]
    assert win.s.settings["music"]["effect"] == 0
    close(win)


if __name__ == "__main__":
    bad = 0
    hook = []
    sys.excepthook = lambda *a: (hook.append(a), traceback.print_exception(*a))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or name in sys.argv[1:]):
            hook.clear()
            try:
                fn()
                assert not hook, "an error was raised inside a Qt slot"
                print("ok  ", name)
            except Exception:
                bad += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.stdout.flush()
    os._exit(bool(bad))
