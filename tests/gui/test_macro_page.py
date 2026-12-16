"""Macros page: reading the macros of each profile, editing them and their steps, and writing them to the flash."""
import time
import types

import pytest

from ultimate2 import config, macros, models
from ultimate2.gui import macro_page, theme

from .conftest import BACKUP, cfg_with, click, pump

STEP = dict(ms=150, buttons=["A"], ls=[127, 127], rs=[127, 127])


@pytest.fixture(autouse=True)
def no_pulse(shared_app, monkeypatch):
    """The waiting border animates on timers forever while waiting: tested on its own below."""
    monkeypatch.setattr(shared_app, "pulse_while", lambda *a, **k: None)


def with_macro(slot=0, index=1, trigger="0x00002000", steps=1, name="Combo"):
    """Config bytes whose ``slot`` holds one macro record (its steps go in the fake's flash separately)."""
    def edit(s):
        s["macros"]["records"][index].update(name=name, key_map=trigger, max_steps=steps, cycles_num=2,
                                             interval_ms=40, offset=index * 4096)
    return cfg_with(slot, edit)


def opened(mk, fake, cfg=BACKUP):
    a = mk(cfg)
    a.show("macros")
    pump(a)
    return a


def tab_texts(a):
    return [b.text for b in a.macro_tabs]


def test_opening_the_page_reads_the_macros(mk, fake):
    fake.macros(3, 0)[4096:4106] = macros.encode_steps([STEP])
    a = opened(mk, fake, with_macro())
    assert a.macro_data[(0, 1)] == dict(name="Combo", trigger="A", cycles=2, interval_ms=40, steps=[STEP])
    assert tab_texts(a) == ["Macro 1", "Macro 2 · Combo", "Macro 3", "Macro 4"]
    assert "vazia" in a.macro_note.cget("text")                      # macro 1 has nothing
    a.select_macro(1)
    assert a.mv["name"].get() == "Combo" and a.mv["trigger"].get() == "A" and a.mv["cycles"].get() == "2"
    assert a.step_list.get(0).split() == ["1.", "150", "ms", "A"] and a.mv["buttons"].get() == "A"
    assert not a.macro_save.enabled and a.status.cget("text") == "Macros lidas do controle."
    a.show("home")
    a.show("macros")                                     # already read: no second read
    assert not a.busy


def test_create_edit_and_write_a_macro(mk, fake, fast):
    a = opened(mk, fake)
    assert a.doc["slots"][0]["flag"] != "enabled"
    a.add_step()                                         # an empty macro: its first step, bound to a free extra
    assert a.macro_data[(0, 0)]["steps"] == [dict(ms=100, buttons=[])] and a.mv["trigger"].get() == "P1"
    a.toggle_step_button("B")
    a.toggle_step_button("A")
    a.mv["ms"].set(150)
    a.add_step()
    a.toggle_step_button("X")
    a.mv["name"].set("Pulo")
    a.mv["cycles"].set("loop")
    a.mv["interval_ms"].set(80)
    a.changed()                                          # a pending profile save goes out with the macros
    assert a._save_job
    assert tab_texts(a)[0] == "Macro 1 · Pulo *" and "não gravadas" in a.macro_note.cget("text")
    assert a.macro_save.enabled
    a.save_macros()
    pump(a)
    assert a._save_job is None and not a.macro_dirty and a.status.cget("text").startswith("✓ Macros gravadas")
    rec = config.decode(bytes(fake.cfg))["slots"][0]
    assert rec["flag"] == "enabled"                      # the macro made the profile a custom one
    assert rec["macros"]["records"][0]["name"] == "Pulo" and rec["macros"]["total_cnt"] == 1
    got = macros.decode_steps(fake.macros(3, 0)[:20])
    assert [(st["ms"], set(st["buttons"])) for st in got] == [(150, {"A", "B"}), (100, {"X"})]
    assert a.base == bytes(fake.cfg)
    a.save_macros()                                      # nothing changed: nothing to write
    assert not a.busy


def test_delete_a_macro(mk, fake):
    fake.macros(3, 0)[4096:4106] = macros.encode_steps([STEP])
    a = opened(mk, fake, with_macro())
    a.select_macro(0)
    a.delete_macro()                                     # nothing there: no change
    assert not a.macro_dirty
    a.select_macro(1)
    a.delete_macro()
    assert a.macro_data[(0, 1)]["steps"] == [] and tab_texts(a)[1] == "Macro 2 *"
    a.save_macros()
    pump(a)
    assert a.macro_data[(0, 1)] is None
    assert config.decode(bytes(fake.cfg))["slots"][0]["macros"]["records"][1]["max_steps"] == 0


def test_step_editing(mk, fake, monkeypatch):
    a = opened(mk, fake)
    a.add_step()
    a.toggle_step_button("A")
    a.dup_step()
    a.toggle_step_button("A")
    a.toggle_step_button("Y")
    steps = a.macro_data[(0, 0)]["steps"]
    assert [s["buttons"] for s in steps] == [["A"], ["Y"]] and a.step_idx == 1
    a.move_step(1)                                       # already last
    a.move_step(-1)
    assert [s["buttons"] for s in steps] == [["Y"], ["A"]] and a.step_idx == 0
    a.move_step(-1)                                      # already first
    a.step_list.selection_clear(0, "end")
    a.step_list.selection_set(1)
    click(a, a.step_list, "<<ListboxSelect>>")
    assert a.step_idx == 1 and a.mv["buttons"].get() == "A"
    a.del_step()
    a.del_step()                                         # the last step: the macro keeps an empty one
    assert steps == [dict(ms=100, buttons=[])] and a.step_idx == 0
    monkeypatch.setattr(macros, "APP_MAX_STEPS", 1)
    a.add_step()
    a.dup_step()
    assert len(steps) == 1


def test_changes_while_nothing_is_read_are_ignored(mk, fake):
    a = mk(BACKUP)
    assert a.macro_data is None
    a.mv["name"].set("x")
    a.mv["ms"].set(300)
    a.add_step()
    a.delete_macro()
    assert a.macro_data is None and not a.macro_dirty
    assert "Lendo as macros" in a.macro_note.cget("text")


def test_two_macros_on_one_button_are_refused(mk, fake, dlg):
    a = opened(mk, fake)
    a.add_step()
    a.select_macro(1)
    a.add_step()
    a.mv["trigger"].set("P1")
    a.save_macros()
    assert "usam o mesmo botão" in dlg.errors[-1][1] and not a.busy


def test_a_macro_the_controller_cannot_play_is_refused(mk, fake, dlg):
    a = opened(mk, fake)
    a.add_step()
    a.mv["name"].set("😀" * 16)                          # 16 characters, 64 bytes of UTF-16: too long
    a.save_macros()
    assert "name must be text" in dlg.errors[-1][1] and not a.busy


def test_only_in_xinput_and_on_the_ultimate_2(mk, fake, monkeypatch):
    a = opened(mk, fake, cfg_with(0, mode=0))
    assert a.macro_data is None and "modo XInput" in a.macro_note.cget("text")
    a.save_macros()
    assert not a.busy
    monkeypatch.setattr(a, "model", models.ULTIMATE_BT)
    a.refresh_macros()
    assert a.macro_note.cget("text") == "Este controle não tem macros editáveis aqui."


def test_a_reread_keeps_unwritten_edits_and_a_restore_drops_them(mk, fake, dlg, tmp_path):
    a = opened(mk, fake)
    a.add_step()
    a.read_device()                                      # a controller back from sleep
    pump(a)
    assert a.macro_dirty and a.macro_data[(0, 0)]["steps"]
    path = tmp_path / "b.bin"
    path.write_bytes(BACKUP)
    dlg.open = str(path)
    a.restore()
    pump(a)
    pump(a, lambda: not a.busy and a.macro_data is not None)        # the re-read queued behind the restore
    assert not a.macro_dirty and a.macro_data[(0, 0)] is None


def test_trigger_and_button_lists_cover_the_firmware():
    assert set(macro_page.TRIGGER_ORDER) == macros.TRIGGERS
    assert set(macro_page.STEP_BUTTONS) == set(macros.BUTTONS.values())


def test_summary_says_what_the_macro_does(mk, fake):
    a = opened(mk, fake)
    a.add_step()
    a.toggle_step_button("A")
    a.add_step()
    a.add_step()
    a.toggle_step_button("B")
    a.toggle_step_button("RB")
    assert a.macro_summary.cget("text") == "PR  →  A · pausa · B + RB   (1×)"
    a.mv["cycles"].set("loop")
    for _n in range(5):
        a.add_step()
    assert a.macro_summary.cget("text").endswith("· …   (repete até apertar de novo)")
    a.select_macro(1)
    assert a.macro_summary.cget("text") == ""


def test_press_a_button_to_pick_the_trigger(mk, fake, monkeypatch):
    a = mk(BACKUP)
    a.capture_trigger()                                  # nothing read yet: ignored
    assert a.capture_btn.text == "Pressionar botão"
    a.show("macros")
    pump(a)
    a.add_step()
    polls = []
    monkeypatch.setattr(a, "after", lambda ms, f: polls.append(f))
    a.capture_trigger()
    assert a.capture_btn.text == "Aperte no controle…"
    a.press_t["Home"] = a.press_t["Up"] = a._capture_t - 1          # before the click, and not a trigger
    polls.pop()()
    a.press_t["Home"] = a._capture_t + 1
    a.press_t["RB"] = a._capture_t + 2
    polls.pop()()
    assert a.mv["trigger"].get() == "RB" and a.macro_data[(0, 0)]["trigger"] == "RB"
    assert a.capture_btn.text == "✓ RB" and a.capture_btn.fill == theme.ACCENT       # "it took", then fades
    while polls:
        polls.pop(0)()
    assert a.capture_btn.text == "Pressionar botão" and a.capture_btn.fill == theme.TILE_HI
    assert a.trigger_select.text == "PR  ▾".replace("PR", "RB") and a.trigger_select.fill == theme.TILE_HI


def test_pressing_nothing_explains_the_paddles(mk, fake, monkeypatch):
    a = opened(mk, fake)
    monkeypatch.setattr(a, "after", lambda ms, f: f())
    a.capture_trigger()
    assert a.capture_btn.text == "Pressionar botão" and "escolha-os na lista" in a.status.cget("text")


def test_dinput_hint_on_the_home_page(app, monkeypatch):
    assert app.dinput_hint.winfo_manager() == "pack" and "B + Home" in app.dinput_hint.cget("text")
    app.set_preview_only(True)                           # already in DInput
    assert not app.dinput_hint.winfo_manager()
    app.set_preview_only(False)
    with monkeypatch.context() as m:                    # not monkeypatch.undo(): it would drop the fake controller
        m.setattr(app, "model", models.ULTIMATE_BT)
        app.show_dinput_hint()
        assert not app.dinput_hint.winfo_manager()
    app.show_dinput_hint()


def mapping(fake, slot=0):
    s = config.decode(bytes(fake.cfg))["slots"][slot]
    return {b: s["mapping"][b] for b in ("P1", "P2", "P3", "P4")}, s["macros"]["flag"]


def probing(mk, fake, pending=True):
    """Macros page of a controller whose profile 1 is a custom one and active, "Press a button" clicked."""
    a = opened(mk, fake, cfg_with(0))
    a.active_slot = 0
    a.add_step()
    if pending:
        a.changed()                                      # a pending profile save: goes back with the mapping
    a.capture_trigger()
    pump(a)
    return a


def test_the_extras_are_recognised_through_probe_combos(mk, fake, monkeypatch):
    a = probing(mk, fake)
    assert a._save_job is None and a._probe
    assert mapping(fake) == ({"P1": "L3+Select", "P2": "R3+Select", "P3": "L3+Start", "P4": "R3+Start"}, "disabled")
    a.capture_trigger()                                  # already waiting: ignored
    with monkeypatch.context() as m:
        polls = []
        m.setattr(a, "after", lambda ms, f: polls.append(f))
        a.press_t["Start"] = a._capture_t + 1            # half of the L4 combo: wait for the other half
        a._capture_poll(50)
        a.press_t["L3"] = a._capture_t + 1.01
        polls.pop()()
    assert a.mv["trigger"].get() == "P3" and a.macro_data[(0, 0)]["trigger"] == "P3"
    pump(a, lambda: not a.busy and not a._probe)
    assert mapping(fake) == ({"P1": "None", "P2": "None", "P3": "None", "P4": "None"}, "enabled")


def test_a_lone_half_of_a_combo_is_that_button(mk, fake, monkeypatch):
    a = probing(mk, fake)
    with monkeypatch.context() as m:
        polls = []
        m.setattr(a, "after", lambda ms, f: polls.append(f))
        a.press_t["Select"] = a._capture_t + 1
        a._capture_poll(50)
        polls.pop()()                                    # still alone after the wait: Select itself
    assert a.mv["trigger"].get() == "Select"
    pump(a, lambda: not a.busy and not a._probe)


def test_nothing_pressed_while_probing(mk, fake, monkeypatch):
    a = probing(mk, fake)
    with monkeypatch.context() as m:
        m.setattr(a, "after", lambda ms, f: f() if ms == 100 else None)
        a._capture_poll(1)
    assert a.status.cget("text") == "Nenhum botão apertado."
    pump(a, lambda: not a.busy and not a._probe)
    assert mapping(fake)[1] == "enabled"


def test_putting_the_mapping_back_waits_for_a_running_job(mk, fake, monkeypatch):
    a = probing(mk, fake)
    with monkeypatch.context() as m:
        later = []
        m.setattr(a, "after", lambda ms, f: later.append(f))
        a.busy = True
        a.end_probe()
        a.busy = False
    assert later and a._probe
    later.pop()()
    pump(a, lambda: not a.busy and not a._probe)


def test_closing_the_window_while_probing_puts_the_mapping_back(mk, fake, monkeypatch):
    a = probing(mk, fake, pending=False)
    a.end_probe_now()
    assert mapping(fake)[1] == "enabled"
    monkeypatch.setattr(macro_page.device, "Device", lambda **k: (_ for _ in ()).throw(SystemExit("gone")))
    a.end_probe_now()                                    # the controller is gone: nothing to do about it
    a._probe = None
    a.end_probe_now()
    a.end_probe()


def test_write_span_verifies(fake, monkeypatch):
    dev = macro_page.device.Device()
    try:
        cur = dev.read_config()
        macro_page.write_span(dev, cur, cur)             # nothing differs: nothing written
        new = cfg_with(0)
        monkeypatch.setattr(config, "same", lambda *a, **k: False)
        try:
            macro_page.write_span(dev, cur, new)
            raise AssertionError("no error")
        except IOError as e:
            assert "verificação falhou" in str(e)
    finally:
        dev.close()


def test_signature_is_the_first_pressing_step():
    st = lambda ms, *b: dict(ms=ms, buttons=list(b))
    assert macro_page.signature(dict(steps=[st(50), st(100, "A", "B"), st(80)])) == (.05, {"A": .1, "B": .1})
    assert macro_page.signature(dict(steps=[st(50, "A"), st(60, "A", "B"), st(70, "X")])) == (0, {"A": .11})
    assert macro_page.signature(dict(steps=[st(50)])) is None
    assert macro_page.signature(dict(steps=[st(50, "A"), st(50, "A")])) == (0, {"A": .1})    # held to the end


def test_a_playing_macro_lights_its_button_on_the_home_page(app):
    m = dict(name="", trigger="P1", cycles=2, interval_ms=0, steps=[dict(ms=150, buttons=["A"]), dict(ms=100, buttons=["B"])])
    app.watch_macros(100.0)                              # nothing read: nothing to spot
    app.macro_data = {(s, i): None for s in range(3) for i in range(4)}
    app.macro_data[(0, 0)] = m
    app.macro_data[(1, 0)] = dict(m, trigger="P2")       # not the active profile
    app.macro_data[(0, 1)] = dict(m, trigger="P3", steps=[dict(ms=100, buttons=[])])    # only a pause
    app.active_slot = None
    app.watch_macros(100.0)
    app.active_slot = 0
    app.pad_log.clear()
    app.watch_macros(99.0)                               # nothing pressed yet
    app.pad_log.extend([(100.0, "A", True), (100.3, "A", False)])     # held too long: a hand, not the macro
    app.watch_macros(100.4)
    assert "P1" not in app.lit_until and app.macro_live.cget("text") == ""
    app.pad_log.extend([(101.0, "A", True), (101.151, "A", False)])
    app.watch_macros(101.2)
    assert app.lit_until["P1"] == 101.5 and app.press_t["P1"] == 101.2
    assert app.macro_live.cget("text") == "▶ Macro 1 · PR  (PR)"
    app.lit_until.clear()
    app.watch_macros(101.3)                              # the same press is not spotted twice
    assert not app.lit_until
    app.macro_data[(0, 0)] = dict(m, name="Pulo", cycles="loop")
    app.pad_log.extend([(102.0, "A", True), (102.15, "A", False)])
    app.watch_macros(102.2)
    assert app.lit_until["P1"] == 102.25 and app.macro_live.cget("text") == "▶ Macro 1 · Pulo  (PR)"
    app.watch_macros(104.0)                              # a second after it ended: the line goes
    assert app.macro_live.cget("text") == "" and app.macro_live_until == 0
    app.macro_data = None
    app.active_slot = None


def test_press_buttons_fills_the_step(mk, fake, monkeypatch):
    a = mk(BACKUP)
    a.capture_step()                                     # nothing read yet: ignored
    assert a._step_cap is None
    a.show("macros")
    pump(a)
    a.add_step()
    polls = []
    monkeypatch.setattr(a, "after", lambda ms, f: polls.append(f))
    a.capture_step()
    a.capture_step()                                     # already waiting: ignored
    assert a.step_cap_btn.text == "Aperte no controle…" and len(polls) == 1
    t = a._step_cap["t"]
    a.press_t["A"] = t + .5
    a.pad_down = {"A", "Home"}                           # A held, B on its way: keep waiting
    polls.pop()()
    a.pad_down = {"A", "B"}
    polls.pop()()
    a.pad_down = set()                                   # all let go: the step is A + B
    polls.pop()()
    assert a._step_cap is None and a.step_cap_btn.text == "✓ A+B"
    while polls:
        polls.pop(0)()
    assert a.step_cap_btn.text == "Pressionar botões"
    assert a.macro_data[(0, 0)]["steps"][0]["buttons"] == ["A", "B"]


def test_press_buttons_with_nothing_pressed(mk, fake, monkeypatch):
    a = opened(mk, fake)
    a.add_step()
    monkeypatch.setattr(a, "after", lambda ms, f: f())
    a.capture_step()
    assert a.status.cget("text") == "Nenhum botão apertado." and a.mv["buttons"].get() == ""


def test_each_press_adds_a_step_unless_a_row_was_picked(mk, fake, monkeypatch):
    a = opened(mk, fake)
    a.add_step()
    buttons = lambda: [s["buttons"] for s in a.macro_data[(0, 0)]["steps"]]
    a.record_step(["A"])                                 # a fresh macro: its empty step
    a.record_step(["B"])                                 # then one step per press, the new one selected
    a.record_step(["X", "Y"])
    assert buttons() == [["A"], ["B"], ["X", "Y"]] and a.step_idx == 2
    a.select_step(0)                                     # a row picked: that step changes
    a.record_step(["RB"])
    assert buttons() == [["RB"], ["B"], ["X", "Y"]] and a.step_idx == 0
    a.record_step(["LB"])                                # the pick is used up: back to adding
    assert buttons() == [["RB"], ["LB"], ["B"], ["X", "Y"]] and a.step_idx == 1
    monkeypatch.setattr(macros, "APP_MAX_STEPS", 4)
    a.record_step(["Up"])                                # full: the selected step changes instead
    assert buttons() == [["RB"], ["Up"], ["B"], ["X", "Y"]]


def test_a_border_pulses_while_waiting(app, monkeypatch):
    frames, waiting = [], [True]
    monkeypatch.setattr(app, "after", lambda ms, f: frames.append(f))
    pill = app.capture_btn
    monkeypatch.setattr(app, "pulse_while", types.MethodType(macro_page.MacroPage.pulse_while, app))
    app.pulse_while(pill, lambda: waiting[0])
    assert pill.ring == 1                                # flares on the click
    for _n in range(11):
        frames.pop()()
    assert 0 < pill.ring < .1                            # faded…
    frames.pop()()
    assert pill.ring == 1                                # …and flares again while it waits
    waiting[0] = False
    frames.pop()()
    assert pill.ring == 0 and not frames


def test_sequence_of_presses_records_steps(mk, fake, monkeypatch):
    """The user's flow: each "Press buttons" with one button is the next step; two held together are one step."""
    a = opened(mk, fake)
    a.add_step()
    a.select_step(0)
    polls = []
    monkeypatch.setattr(a, "after", lambda ms, f: polls.append(f) if ms == 100 else None)

    def press(*names):
        a.capture_step()
        for n in names:
            a.press_t[n] = time.time()
        a.pad_down = set(names)
        polls.pop()()
        a.pad_down = set()
        polls.pop()()
    press("A")
    press("B")
    press("A", "B")
    assert [s["buttons"] for s in a.macro_data[(0, 0)]["steps"]] == [["A"], ["B"], ["A", "B"]]
    assert a.step_idx == 2
