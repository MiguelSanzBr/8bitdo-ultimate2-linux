"""``u2ctl`` — command line interface: inspect, back up, edit and restore the controller config."""
import argparse
import json
import struct
import sys

from . import battery, config, device, discovery, keepalive, macros, models
from .mensagens import tr
from .protocol import PID_BT_XINPUT, PIDS, THEMES, VID

BT_CONFLICT = ("warning: the controller is also connected over Bluetooth, which uses the D-mode configuration: "
               "changes made here (X mode) do not apply there")


def parser():
    argparse._ = tr                    # argparse's own words (usage, options, errors) in the user's language too
    ap = argparse.ArgumentParser(prog="u2ctl", description=tr("Configure the 8BitDo Ultimate 2 Wireless (and the "
                                 "1st-gen Ultimate Bluetooth, on a USB cable, and the Ultimate 2.4G) on Linux."))
    ap.add_argument("-d", "--device", help=tr("hidraw node (default: auto-detect)"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help=tr("list detected devices"))
    sub.add_parser("info", help=tr("firmware version and active slot"))
    p = sub.add_parser("dump", help=tr("read config as JSON"))
    p.add_argument("-o", "--output")
    p = sub.add_parser("macros", help=tr("read the macros and their steps as JSON (Ultimate 2)"))
    p.add_argument("-o", "--output")
    p = sub.add_parser("apply-macros", help=tr("write the macros of a JSON file, as macros reads them (Ultimate 2)"))
    p.add_argument("file")
    p.add_argument("-n", "--dry-run", action="store_true")
    p = sub.add_parser("apply", help=tr("write edited JSON back"))
    p.add_argument("file")
    p.add_argument("-n", "--dry-run", action="store_true")
    p = sub.add_parser("new-slot", help=tr("turn slot 0-2 into a custom profile with app defaults"))
    p.add_argument("slot", type=int, choices=range(3))
    p.add_argument("--name", default="Linux")
    p.add_argument("-n", "--dry-run", action="store_true")
    p = sub.add_parser("theme", help=tr("show or set the active LED theme"))
    p.add_argument("name", nargs="?", choices=list(THEMES.values()))
    sub.add_parser("battery", help=tr("battery of the controller over Bluetooth (Ultimate 2.4G)"))
    sub.add_parser("keepalive", help=tr("keep Ultimate 2.4G pads on X read so they stay connected (systemd user service)"))
    p = sub.add_parser("backup", help=tr("save raw config record"))
    p.add_argument("file")
    p = sub.add_parser("restore", help=tr("write raw config record"))
    p.add_argument("file")
    return ap


def out(text):
    print(tr(text))


def fail(text):
    sys.exit(tr(text))


def main(argv=None):
    """Run one command; device errors (their ``SystemExit`` and ``IOError`` texts) are shown translated too."""
    try:
        _main(argv)
    except SystemExit as e:
        if isinstance(e.code, str):
            sys.exit(tr(e.code))
        raise
    except OSError as e:
        if e.errno is not None:                 # a real file or system error: let Python report it
            raise
        sys.exit(tr(str(e)))


def _main(argv=None):
    a = parser().parse_args(argv)

    if a.cmd == "list":
        for path, pid, usb in discovery.find_devices():
            out(f"{path}  {VID:04x}:{pid:04x}  {PIDS.get(pid, '?')}  poll={discovery.find_input_node(usb)}")
        dinput = discovery.find_dinput_wireless()
        if dinput:
            out(f"{dinput}  2dc8:6012  Ultimate 2 Wireless (DInput gamepad)")
        bt = discovery.find_bt_xinput()
        if bt:
            out(f"{bt}  {VID:04x}:{PID_BT_XINPUT:04x}  {PIDS[PID_BT_XINPUT]}  (switched to config mode on use)")
        u24 = discovery.find_24g_xinput()
        if u24:
            out(f"{u24}  {VID:04x}:{PID_BT_XINPUT:04x}  Ultimate 2.4G (XInput)  (switched to config mode on use)")
        if discovery.bluetooth_24g():
            out("Ultimate 2.4G over Bluetooth: no configuration channel there (use the cable or the receiver)")
            b = battery.bluetooth()
            if b:
                out(f"battery     {b['capacity']}% ({b['status'].lower()})")
        return

    if a.cmd == "battery":
        b = battery.bluetooth() or fail("no 8BitDo controller reporting its battery: it is only known over "
                                        "Bluetooth (the 2.4G receiver does not report it)")
        out(f"{b['name']}: {b['capacity']}% ({b['status'].lower()})")
        return

    if a.cmd == "keepalive":
        keepalive.run()
        return

    dev = device.Device(a.device, knock=True)
    try:
        _run(a, dev)
    finally:
        dev.close()


def _run(a, dev):
    layout = dev.model.layout or None
    if a.cmd == "info":
        i = dev.info() or fail("no answer from controller")
        cfg = dev.read_config()
        mode, slot = struct.unpack_from("<HH", cfg, 16)
        out(f"device      {dev.path} ({VID:04x}:{dev.pid:04x} {PIDS.get(dev.pid, '?')})")
        out(f"firmware    {i['firmware'] / 100:.2f}" + (f" beta {i['beta']}" if i["beta"] else ""))
        out(f"report pid  0x{i['device_pid']:04x} ({PIDS.get(i['device_pid'], '?')})")
        out(f"mode/slot   gamepad_mode={mode} cur_slot={slot}")
        if dev.model is models.ULTIMATE_24G and mode == 3 and discovery.bluetooth_24g():
            out(BT_CONFLICT)
        pad = dev.pad_status() if dev.model.pad_status else None
        if pad:                                    # 2.4G: the controller behind the dongle
            out(f"controller  firmware {pad['firmware'] / 100:.2f}, battery {pad['battery']}%, colorway {pad['edition']}")
    elif a.cmd == "dump":
        _emit(config.decode(dev.read_config(), layout), a.output)
    elif a.cmd in ("macros", "apply-macros"):
        if not dev.model.macro_steps:
            fail("this controller keeps its macros in the config record: see u2ctl dump")
        if a.cmd == "macros":
            doc = config.decode(dev.read_config(), layout)
            _xinput_only(doc)
            _emit(macros.read_all(dev, doc), a.output)
        else:
            _apply_macros(a, dev)
    elif a.cmd in ("apply", "new-slot"):
        cur = dev.read_config()
        if a.cmd == "apply":
            with open(a.file) as f:
                doc = json.load(f)
        else:
            doc = config.default_slot(config.decode(cur, layout), a.slot, a.name, layout)
        new, changed = config.encode(doc, cur, layout)
        out("changed:")
        for line in changed or [tr("(nothing)")]:
            print("  " + line)
        if changed and not a.dry_run:
            dev.write_config(new)
            if not config.same(new, dev.read_config(), layout):
                fail("verify failed: controller config differs from what was written")
            out("saved and verified")
    elif a.cmd == "theme":
        if not dev.model.leds:
            fail("this controller has no LED themes")
        if a.name:
            dev.set_theme(next(k for k, v in THEMES.items() if v == a.name))
        t = dev.get_theme()
        out(THEMES.get(t, f"unknown ({t})"))
    elif a.cmd == "backup":
        data = dev.read_config()        # a failed read must not truncate an existing backup
        with open(a.file, "wb") as f:
            f.write(data)
        out(f"saved {dev.model.cfg_size} bytes to {a.file}")
    elif a.cmd == "restore":
        with open(a.file, "rb") as f:
            data = f.read()
        if len(data) != dev.model.cfg_size:
            fail(f"{a.file}: expected {dev.model.cfg_size} bytes, got {len(data)}")
        dev.write_config(data)
        if not config.same(data, dev.read_config(), layout):
            fail("verify failed: controller config differs from the backup")
        out("restored")


def _emit(doc, path):
    """``doc`` as JSON (not translated) on stdout, or in the file ``path``."""
    text = json.dumps(doc, indent=2, ensure_ascii=False)
    if path:
        with open(path, "w") as f:
            f.write(text + "\n")
    else:
        print(text)


def _xinput_only(doc):
    # shortcut: steps are kept per gamepad_mode and only XInput was checked on hardware; lift once Switch/Android are
    if doc["gamepad_mode"] != 3:
        fail("macros only work in XInput mode for now: switch the controller to XInput")


def _apply_macros(a, dev):
    """Write the macros of ``a.file`` (steps, then their records in the config) and read both back."""
    cur = dev.read_config()
    doc = config.decode(cur)
    _xinput_only(doc)
    try:
        with open(a.file) as f:
            jobs = macros.plan(doc, json.load(f))
    except ValueError as e:                       # also a file that is not JSON
        fail(f"{a.file}: {e}")
    new, changed = config.encode(doc, cur)
    out("changed:")
    for s, i, steps in jobs:
        out(f"  slot {s} macro {i}: {len(steps) // macros.STEP.size} steps")
    for line in changed:
        print("  " + line)
    if a.dry_run:
        return
    # An old record left over a cut-off write would play erased flash (0xFF: every button held): hide it first.
    off = config.decode(cur)
    for s, i, _steps in jobs:
        off["slots"][s]["macros"]["records"][i]["max_steps"] = 0
    off, hidden = config.encode(off, cur)
    if hidden:
        dev.write_config(off)
        if not config.same(off, dev.read_config()):
            fail("verify failed: controller config differs from what was written")
    mode = doc["gamepad_mode"]
    for s, i, steps in jobs:
        dev.write_macro(mode, s, i, steps)
        if dev.read_macro(mode, s, i, len(steps)) != steps:
            fail(f"verify failed: the steps of slot {s} macro {i} differ from what was written")
    if changed or hidden:
        dev.write_config(new)
        if not config.same(new, dev.read_config()):
            fail("verify failed: controller config differs from what was written")
    out("saved and verified")
