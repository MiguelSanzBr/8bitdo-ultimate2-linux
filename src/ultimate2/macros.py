"""Ultimate 2 macro steps, kept in the controller's flash apart from the config record.

A slot's ``macros`` section of the record (see :func:`ultimate2.config.decode`) holds four macro records: name,
trigger key, cycles, interval and how many steps. The steps themselves are read and written with
:meth:`ultimate2.device.Device.read_macro` and :meth:`~ultimate2.device.Device.write_macro`; each is the app's
``record_content_t`` (see docs/PROTOCOL.md).
"""
import struct

from . import config
from .config import KEYCODES
from .protocol import MACRO_AREA

STEP = struct.Struct("<5H")          # ms, buttons (key-code bits), trigger field, left stick, right stick (Y << 8 | X)
MAX_STEPS = MACRO_AREA // STEP.size  # what fits in a macro's flash, read back whatever wrote it
APP_MAX_STEPS = 200                  # the app never writes more: neither does this tool
LOOP = 0xFFFFFFFF                    # cycles of a macro that repeats until its button is pressed again (loop mode)
BUTTONS = {bit: name for bit, name in KEYCODES.items() if 0 < bit <= 0x8000}   # names every bit of a step's u16
# keys a macro can be bound to (the app's MacroStep.hasTypeKeys): the app reads no other macro
TRIGGERS = {"A", "B", "X", "Y", "Up", "Down", "Left", "Right", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
            "Menu", "P1", "P2", "P3", "P4", "P5"}
CODES = {name: code for code, name in KEYCODES.items()}


def decode_steps(data):
    """The steps in ``data``: ``{"ms", "buttons", "ls": [x, y], "rs": [x, y]}`` each, sticks 0-255 (127 is the
    centre, 0 left/up). LT and RT are buttons (fully pressed), as the app writes them. The step's analog trigger
    field, which the app leaves at 0, shows up as ``trigger_value`` only when it is not."""
    steps = []
    for ms, keys, trig, ls, rs in STEP.iter_unpack(data):
        s = {"ms": ms, "buttons": [n for bit, n in BUTTONS.items() if keys & bit], "ls": [ls & 0xFF, ls >> 8],
             "rs": [rs & 0xFF, rs >> 8]}
        if trig:
            s["trigger_value"] = trig
        steps.append(s)
    return steps


def _pair(step, key, n):
    v = step.get(key, [127, 127])
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and 0 <= x <= 255 for x in v)):
        raise ValueError(f"step {n}: {key} must be two numbers 0-255")
    return v


def encode_steps(steps):
    """Bytes of ``steps``, as :func:`decode_steps` gives them; the sticks may be left out (centred). Raises
    ``ValueError`` on a step the controller could not play."""
    out = bytearray()
    for n, s in enumerate(steps):
        if not isinstance(s, dict):
            raise ValueError(f"step {n}: expected an object")
        ms, names = s.get("ms"), s.get("buttons", [])
        if not isinstance(ms, int) or not 0 <= ms <= 0xFFFF:
            raise ValueError(f"step {n}: ms must be a number 0-65535")
        if not isinstance(names, list) or not all(isinstance(b, str) and CODES.get(b) in BUTTONS for b in names):
            raise ValueError(f"step {n}: buttons must be a list of {', '.join(BUTTONS.values())}")
        trig = s.get("trigger_value", 0)
        if not isinstance(trig, int) or not 0 <= trig <= 0xFFFF:
            raise ValueError(f"step {n}: trigger_value must be a number 0-65535")
        lx, ly = _pair(s, "ls", n)
        rx, ry = _pair(s, "rs", n)
        out += STEP.pack(ms, sum(CODES[b] for b in set(names)), trig, ly << 8 | lx, ry << 8 | rx)
    return bytes(out)


def present(doc):
    """``[(slot, index, record)]`` of the macros a decoded Ultimate 2 record declares: macros on in their slot, bound
    to a key and with steps (the app's ``readMacro``)."""
    return [(s, i, r) for s, slot in enumerate(doc["slots"]) if slot["macros"]["flag"] == "enabled"
            for i, r in enumerate(slot["macros"]["records"])
            if KEYCODES.get(int(r["key_map"], 16)) in TRIGGERS and r["max_steps"]]


def read_all(dev, doc):
    """Every macro ``doc`` (the record just read from ``dev``) declares, with its steps read from the controller."""
    return [{"slot": s, "macro": i, "name": r["name"], "trigger": KEYCODES[int(r["key_map"], 16)],
             "cycles": "loop" if r["cycles_num"] == LOOP else r["cycles_num"], "interval_ms": r["interval_ms"],
             "steps": decode_steps(dev.read_macro(doc["gamepad_mode"], s, i,
                                                  min(r["max_steps"], MAX_STEPS) * STEP.size))}
            for s, i, r in present(doc)]


def _record(e, i, n, where):
    """The record fields of the macro ``e`` (``n`` steps, at index ``i``), once checked."""
    trigger, cycles, interval, name = e.get("trigger"), e.get("cycles", 1), e.get("interval_ms", 0), e.get("name", "")
    if trigger not in TRIGGERS:
        raise ValueError(f"{where}: trigger must be one of {', '.join(sorted(TRIGGERS))}")
    cycles = LOOP if cycles == "loop" else cycles
    if not isinstance(cycles, int) or not 1 <= cycles <= LOOP:
        raise ValueError(f'{where}: cycles must be a number from 1, or "loop"')
    if not isinstance(interval, int) or not 0 <= interval <= 0xFFFF:
        raise ValueError(f"{where}: interval_ms must be a number 0-65535")
    if not isinstance(name, str) or len(name.encode("utf-16-be")) > 32:
        raise ValueError(f"{where}: name must be text of at most 16 characters")
    return dict(name=name, key_map=f"0x{CODES[trigger]:08x}", max_steps=n, offset=i * MACRO_AREA, cycles_num=cycles,
                interval_ms=interval)


def plan(doc, entries):
    """Set in ``doc`` (a decoded Ultimate 2 record) the records of the macros ``entries`` lists, as :func:`read_all`
    gives them (empty ``steps`` delete a macro), and return ``[(slot, index, step bytes)]`` to write. Raises
    ``ValueError`` on anything the controller could not play."""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("expected a list of macros, as u2ctl macros writes them")
    jobs = []
    for e in entries:
        s, i, steps = e.get("slot"), e.get("macro"), e.get("steps")
        where = f"slot {s} macro {i}"
        if type(s) is not int or type(i) is not int or s not in (0, 1, 2) or i not in (0, 1, 2, 3):   # JSON true == 1
            raise ValueError(f"{where}: slots are 0-2 and macros 0-3")
        if any(s == js and i == ji for js, ji, _d in jobs):
            raise ValueError(f"{where}: listed twice")
        if doc["slots"][s]["flag"] != "enabled":
            raise ValueError(f"{where}: slot {s} is not a custom profile (create it with u2ctl new-slot {s})")
        if not isinstance(steps, list) or len(steps) > APP_MAX_STEPS:
            raise ValueError(f"{where}: steps must be a list of at most {APP_MAX_STEPS}")
        try:
            data = encode_steps(steps)
        except ValueError as err:
            raise ValueError(f"{where}, {err}") from None
        rec = _record(e, i, len(steps), where) if steps else dict(name="", key_map="0x00000000", max_steps=0,
                                                                     offset=0, cycles_num=0, interval_ms=0)
        m = doc["slots"][s]["macros"]
        m["records"][i].update(rec, gamepad_mode=doc["gamepad_mode"], special_flag=0)
        m["flag"] = "enabled"
        jobs.append((s, i, data))
    for s in {s for s, _i, _d in jobs}:
        used = [(i, r["key_map"]) for slot, i, r in present(doc) if slot == s]
        if len({k for _i, k in used}) != len(used):
            raise ValueError(f"slot {s}: two macros on the same trigger")
        # the firmware only plays macros 0 to total_cnt - 1 (macro 3 under a count of 2 never played)
        doc["slots"][s]["macros"]["total_cnt"] = max((i + 1 for i, _k in used), default=0)
    return jobs


def write(dev, cur, doc, jobs):
    """Write to ``dev`` the steps of ``jobs`` (:func:`plan` on ``doc``, which was decoded from ``cur``, the record the
    controller holds), then ``doc`` itself, reading each back. Returns the record written; raises ``IOError`` when a
    read-back differs."""
    # An old record left over a cut-off write would play erased flash (0xFF: every button held): hide it first.
    off = config.decode(cur)
    for s, i, _steps in jobs:
        off["slots"][s]["macros"]["records"][i]["max_steps"] = 0
    off, hidden = config.encode(off, cur)
    if hidden:
        dev.write_config(off)
        if not config.same(off, dev.read_config()):
            raise IOError("verify failed: controller config differs from what was written")
    mode = doc["gamepad_mode"]
    for s, i, steps in jobs:
        dev.write_macro(mode, s, i, steps)
        if dev.read_macro(mode, s, i, len(steps)) != steps:
            raise IOError(f"verify failed: the steps of slot {s} macro {i} differ from what was written")
    new, changed = config.encode(doc, cur)
    if changed or hidden:
        dev.write_config(new)
        if not config.same(new, dev.read_config()):
            raise IOError("verify failed: controller config differs from what was written")
    return new
