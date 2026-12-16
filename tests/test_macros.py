"""Ultimate 2 macro steps: their codec, which macros a record declares, and reading them from the fake firmware."""
import json
import struct

import pytest

from ultimate2 import cli, config, macros
from ultimate2.device import Device
from ultimate2.protocol import CFG_SIZE, CMD_MACRO_READ, PID_BT_CONFIG
from fake_device import FakeController

# the app's MacroStep encodings: ms, buttons, trigger field (0 from the app), sticks Y << 8 | X (0x7F7F = centred)
STEPS = struct.pack("<5H", 120, 0x2000 | 0x400 | 0x4000, 0, 0x007F, 0x7F7F) + struct.pack("<5H", 50, 0, 0x00FF, 0x7F00, 0xFFFF)


def test_decode_steps():
    assert macros.decode_steps(STEPS) == [
        {"ms": 120, "buttons": ["LB", "A", "LT"], "ls": [127, 0], "rs": [127, 127]},           # LS up
        {"ms": 50, "buttons": [], "ls": [0, 127], "rs": [255, 255], "trigger_value": 255}]     # LS left; kept raw
    assert len(macros.BUTTONS) == 16 and macros.MAX_STEPS == 409


def record(doc, slot, index, key="0x00002000", steps=2, name="Combo"):
    doc["slots"][slot]["macros"]["records"][index].update(name=name, key_map=key, max_steps=steps, cycles_num=3,
                                                          interval_ms=40, offset=index * 4096)


@pytest.fixture
def doc():
    """A decoded record (gamepad_mode 3) with custom profiles in slots 0 and 1 (macros on, none bound yet)."""
    base = bytearray(b"\xff" * CFG_SIZE)
    struct.pack_into("<H", base, 16, 3)
    d = config.decode(bytes(base))
    for s in (0, 1):
        d = config.default_slot(d, s, f"P{s}")
    return d


def test_present_follows_the_app(doc):
    record(doc, 0, 1)
    record(doc, 0, 2, key="0x00020000")                 # Home: the app binds no macro to it
    record(doc, 0, 3, steps=0)                          # no steps
    record(doc, 1, 0, key="0x00000000")                 # not bound
    record(doc, 1, 3, key="0x40000000", steps=1)        # P4 (R4)
    doc["slots"][2]["macros"]["flag"] = "disabled"
    assert [(s, i) for s, i, _r in macros.present(doc)] == [(0, 1), (1, 3)]


def test_read_macro_in_32_byte_chunks(fake):
    steps = bytes(range(70))
    fake.macros(3, 1)[4096 * 2:4096 * 2 + 70] = steps
    d = Device()
    try:
        assert d.read_macro(3, 1, 2, 70) == steps
    finally:
        d.close()
    assert [e for e in fake.log if e[0] == CMD_MACRO_READ] == [
        (CMD_MACRO_READ, 0x0301, 32, 8192), (CMD_MACRO_READ, 0x0301, 32, 8224), (CMD_MACRO_READ, 0x0301, 6, 8256)]


def test_read_macro_exhausted(fake):
    d = Device()
    d.send, d.recv = (lambda *a, **k: None), (lambda cmd, timeout=0.5: None)
    try:
        with pytest.raises(IOError, match="read failed at offset 4096"):
            d.read_macro(3, 0, 1, 10)
    finally:
        d.close()


def seed(fake, doc):
    fake.cfg[:] = fake.pending[:] = config.encode(doc, bytes(fake.cfg))[0]


def test_cli_macros(fake, doc, capsys, tmp_path):
    record(doc, 0, 1)
    record(doc, 1, 3, key="0x40000000", steps=1, name="")
    seed(fake, doc)
    fake.macros(3, 0)[4096:4096 + 20] = STEPS
    fake.macros(3, 1)[3 * 4096:3 * 4096 + 10] = STEPS[10:]
    cli.main(["macros"])
    got = json.loads(capsys.readouterr().out)
    assert got == [{"slot": 0, "macro": 1, "name": "Combo", "trigger": "A", "cycles": 3, "interval_ms": 40,
                    "steps": macros.decode_steps(STEPS)},
                   {"slot": 1, "macro": 3, "name": "", "trigger": "P4", "cycles": 3, "interval_ms": 40,
                    "steps": macros.decode_steps(STEPS[10:])}]
    cli.main(["macros", "-o", str(tmp_path / "m.json")])
    assert json.loads((tmp_path / "m.json").read_text()) == got


def test_cli_macros_caps_the_steps_at_the_flash_area(fake, doc, capsys):
    record(doc, 0, 0, steps=1000)                       # a damaged count: never read past the macro's 4 KB
    seed(fake, doc)
    cli.main(["macros"])
    assert len(json.loads(capsys.readouterr().out)[0]["steps"]) == macros.MAX_STEPS


def test_cli_macros_needs_steps_apart(monkeypatch):
    f = FakeController(cfg=b"\xff" * 1652, report_pid=PID_BT_CONFIG, usb_pid=PID_BT_CONFIG).install(monkeypatch)
    try:
        with pytest.raises(SystemExit, match="keeps its macros in the config record"):
            cli.main(["macros"])
    finally:
        f.close()


# ------------------------------------------------------------ writing
def test_encode_steps_round_trip_and_defaults():
    assert macros.encode_steps(macros.decode_steps(STEPS)) == STEPS
    assert macros.encode_steps([{"ms": 10}]) == struct.pack("<5H", 10, 0, 0, 0x7F7F, 0x7F7F)   # released, centred
    assert macros.encode_steps([{"ms": 1, "buttons": ["A", "A", "RT"]}])[2:4] == struct.pack("<H", 0x2000 | 0x8000)


@pytest.mark.parametrize("step, error", [
    ("A", "step 0: expected an object"),
    ({}, "step 0: ms must be a number 0-65535"),
    ({"ms": 70000}, "step 0: ms must be a number 0-65535"),
    ({"ms": 1, "buttons": ["Home"]}, "step 0: buttons must be a list of Start, L3"),
    ({"ms": 1, "buttons": "A"}, "step 0: buttons must be a list"),
    ({"ms": 1, "buttons": [["A"]]}, "step 0: buttons must be a list"),
    ({"ms": 1, "trigger_value": 65536}, "step 0: trigger_value must be a number 0-65535"),
    ({"ms": 1, "trigger_value": [255, 0]}, "step 0: trigger_value must be a number"),
    ({"ms": 1, "ls": [1]}, "step 0: ls must be two numbers 0-255"),
    ({"ms": 1, "ls": [0, 256]}, "step 0: ls must be two numbers 0-255"),
    ({"ms": 1, "rs": "centre"}, "step 0: rs must be two numbers 0-255"),
])
def test_encode_steps_rejects(step, error):
    with pytest.raises(ValueError, match=error):
        macros.encode_steps([step])


def entry(**kw):
    return dict({"slot": 0, "macro": 1, "name": "Combo", "trigger": "A", "cycles": 3, "interval_ms": 40,
                 "steps": macros.decode_steps(STEPS)}, **kw)


def test_plan_sets_the_records(doc):
    record(doc, 1, 2)                                   # an older macro, deleted below
    jobs = macros.plan(doc, [entry(), entry(slot=1, macro=2, steps=[]),
                             entry(slot=1, macro=0, trigger="P5", cycles="loop", name="Turbo", interval_ms=0)])
    assert jobs == [(0, 1, STEPS), (1, 2, b""), (1, 0, STEPS)]
    assert doc["slots"][0]["macros"]["records"][1] == dict(name="Combo", gamepad_mode=3, special_flag=0, max_steps=2,
                                                           offset=4096, key_map="0x00002000", cycles_num=3,
                                                           interval_ms=40)
    assert doc["slots"][0]["macros"]["total_cnt"] == 2                   # macros 0 and 1 played: macro 1 is used
    assert doc["slots"][1]["macros"]["total_cnt"] == 1                   # macro 2 deleted: only macro 0 is left
    macros.plan(doc, [entry(macro=1, steps=[])])
    assert doc["slots"][0]["macros"]["total_cnt"] == 0
    assert doc["slots"][1]["macros"]["records"][2]["key_map"] == "0x00000000"
    assert doc["slots"][1]["macros"]["records"][0]["cycles_num"] == macros.LOOP
    assert macros.plan(doc, [entry(cycles=None, steps=[{"ms": 5}])][:0]) == []


@pytest.mark.parametrize("entries, error", [
    ({"slot": 0}, "expected a list of macros"),
    (["x"], "expected a list of macros"),
    ([entry(slot=3)], "slot 3 macro 1: slots are 0-2 and macros 0-3"),
    ([entry(macro=-1)], "slot 0 macro -1: slots are 0-2"),
    ([entry(slot=2)], r"slot 2 macro 1: slot 2 is not a custom profile \(create it with u2ctl new-slot 2\)"),
    ([entry(steps=None)], "steps must be a list of at most 200"),
    ([entry(steps=[{"ms": 1}] * 201)], "steps must be a list of at most 200"),
    ([entry(steps=[{"ms": -1}])], "slot 0 macro 1, step 0: ms must be"),
    ([entry(trigger="Home")], "slot 0 macro 1: trigger must be one of A, B"),
    ([entry(cycles=0)], 'cycles must be a number from 1, or "loop"'),
    ([entry(cycles="twice")], "cycles must be a number"),
    ([entry(interval_ms=65536)], "interval_ms must be a number 0-65535"),
    ([entry(name="x" * 17)], "name must be text of at most 16 characters"),
    ([entry(name="🎮" * 9)], "name must be text"),          # 18 UTF-16 units: more than the record holds
    ([entry(name=5)], "name must be text"),
    ([entry(), entry(macro=2)], "slot 0: two macros on the same trigger"),
    ([entry(slot=True)], "slots are 0-2 and macros 0-3"),         # JSON true would be slot 1
    ([entry(), entry(trigger="B")], "slot 0 macro 1: listed twice"),
])
def test_plan_rejects(doc, entries, error):
    with pytest.raises(ValueError, match=error):
        macros.plan(doc, entries)


@pytest.fixture
def fast_query(monkeypatch):
    """The erase answer is awaited for 3 s, like the app: a quick failure path."""
    orig = Device.query
    monkeypatch.setattr(Device, "query", lambda self, raw, want=None, timeout=0.5: orig(self, raw, want, 0.1))


def test_write_macro_erases_writes_32_byte_chunks_and_saves(fake):
    fake.macros(3, 2)[4096:4096 + 4] = b"\0\0\0\0"      # old steps: written flash only goes back to 0xFF by erasing
    steps = bytes(range(1, 51))
    d = Device()
    try:
        d.write_macro(3, 2, 1, steps)
    finally:
        d.close()
    assert fake.macros(3, 2)[4096:4096 + 64] == steps + b"\xff" * 14
    log = [e for e in fake.log if e[0] in (0x102, 0x103, 0x104, 6)]
    assert log == [(0x104, 0x0302, 4096, 4096), (0x103, 0x0302, 32, 4096), (0x103, 0x0302, 32, 4128), (6, 0x123, 0, 0)]


def test_write_macro_needs_the_erase(fake, fast_query):
    fake.silent = {0x104}
    d = Device()
    try:
        with pytest.raises(IOError, match="controller did not confirm erasing the macro"):
            d.write_macro(3, 0, 0, b"\0" * 10)
    finally:
        d.close()


def test_write_macro_exhausted(fake):
    d = Device()
    d.query = lambda *a, **k: b"\x02\x04"
    d.send, d.recv = (lambda *a, **k: None), (lambda cmd, timeout=0.5: None)
    try:
        with pytest.raises(IOError, match="write failed at offset 8192"):
            d.write_macro(3, 0, 2, b"\0" * 10)
    finally:
        d.close()


def test_cli_apply_macros(fake, doc, capsys, tmp_path):
    seed(fake, doc)
    f = tmp_path / "m.json"
    f.write_text(json.dumps([entry(), entry(slot=1, macro=3, trigger="P4", cycles="loop", steps=[{"ms": 16}])]))
    cli.main(["apply-macros", "-n", str(f)])
    out = capsys.readouterr().out
    assert "  slot 0 macro 1: 2 steps" in out and "slots/0/macros/records/1/max_steps" in out
    assert fake.macros(3, 0)[4096:4096 + 20] == b"\xff" * 20                    # dry run: nothing written
    cli.main(["apply-macros", str(f)])
    assert capsys.readouterr().out.endswith("saved and verified\n")
    cli.main(["macros"])
    one = macros.decode_steps(macros.encode_steps([{"ms": 16}]))                  # read back with the defaults
    assert json.loads(capsys.readouterr().out) == [entry(), entry(slot=1, macro=3, trigger="P4", cycles="loop",
                                                                  steps=one)]
    cli.main(["apply-macros", str(f)])                  # the same again: the steps are rewritten, the record is not
    assert "changed:\n  slot 0 macro 1: 2 steps\n  slot 1 macro 3: 1 steps\nsaved" in capsys.readouterr().out


def test_cli_apply_macros_bad_file(fake, doc, tmp_path):
    seed(fake, doc)
    f = tmp_path / "m.json"
    f.write_text("{not json")
    with pytest.raises(SystemExit, match="m.json: Expecting property name"):
        cli.main(["apply-macros", str(f)])
    f.write_text(json.dumps([entry(trigger="Home")]))
    with pytest.raises(SystemExit, match="m.json: slot 0 macro 1: trigger must be one of"):
        cli.main(["apply-macros", str(f)])


def test_cli_apply_macros_verify_failures(fake, doc, monkeypatch, tmp_path):
    seed(fake, doc)
    f = tmp_path / "m.json"
    f.write_text(json.dumps([entry()]))
    with monkeypatch.context() as m:                    # not monkeypatch.undo(): it would drop the fake controller too
        m.setattr(Device, "read_macro", lambda self, *a: b"")
        with pytest.raises(SystemExit, match="the steps of slot 0 macro 1 differ from what was written"):
            cli.main(["apply-macros", str(f)])
    monkeypatch.setattr(config, "same", lambda *a, **k: False)
    with pytest.raises(SystemExit, match="controller config differs from what was written"):
        cli.main(["apply-macros", str(f)])


def test_cli_apply_macros_hides_the_old_record_first(fake, doc, monkeypatch, tmp_path):
    record(doc, 0, 1, steps=5)                          # an older, longer macro in the slot being rewritten
    seed(fake, doc)
    f = tmp_path / "m.json"
    f.write_text(json.dumps([entry()]))
    with monkeypatch.context() as m:
        m.setattr(Device, "read_macro", lambda self, *a: b"")            # the step write is cut off
        with pytest.raises(SystemExit, match="the steps of slot 0 macro 1 differ"):
            cli.main(["apply-macros", str(f)])
    assert config.decode(bytes(fake.cfg))["slots"][0]["macros"]["records"][1]["max_steps"] == 0   # plays nothing
    monkeypatch.setattr(config, "same", lambda *a, **k: False)
    seed(fake, doc)
    area = fake.macros(3, 0)
    area[:] = b"\xff" * len(area)
    with pytest.raises(SystemExit, match="controller config differs from what was written"):
        cli.main(["apply-macros", str(f)])
    assert fake.macros(3, 0)[4096:4096 + 20] == b"\xff" * 20                    # stopped before the steps


def test_cli_apply_macros_deleting_an_empty_macro_leaves_the_config(fake, doc, capsys, monkeypatch, tmp_path):
    seed(fake, doc)
    f = tmp_path / "m.json"
    f.write_text(json.dumps([entry(steps=[])]))
    monkeypatch.setattr(Device, "write_config", lambda *a: pytest.fail("config written"))
    cli.main(["apply-macros", str(f)])
    assert capsys.readouterr().out.endswith("saved and verified\n")


@pytest.mark.parametrize("cmd", [["macros"], ["apply-macros", "m.json"]])
def test_cli_macros_only_in_xinput(fake, doc, cmd, monkeypatch, tmp_path):
    doc["gamepad_mode"] = 0                             # Switch: its steps were never checked on hardware
    seed(fake, doc)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="only work in XInput mode"):
        cli.main(cmd)
