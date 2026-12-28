"""Battery of an 8BitDo pad: an Ultimate 2.4G over Bluetooth, an Ultimate 2 Wireless through its 2.4G dongle.

Over Bluetooth the Ultimate 2.4G's gamepad report carries the HID "Battery Strength" usage (``05 06 09 20``,
0..100), and the kernel turns it into ``/sys/class/power_supply/hid-<mac>-battery`` (what UPower and the desktop's
battery applet show). Its 2.4G receiver's descriptor has no such field and answers no battery query, so there is no
battery reading on X; on the cable the pad is charging.

The Ultimate 2 Wireless is the other way round: its dongle answers a query about the controller in XInput, and in DInput
the level comes in the gamepad reports.
"""
import glob
import os
import select
import sys
import time

from . import device, discovery, models, protocol


def bluetooth():
    """``{"capacity": %, "status": "Discharging"…, "name": …}`` of the first Ultimate 2.4G on Bluetooth, or ``None``."""
    want = [f"0005:{protocol.VID:04X}:{pid:04X}." for pid in protocol.PIDS_24G]    # not another 8BitDo pad's
    for p in sorted(glob.glob(discovery.SYS + "/class/power_supply/hid-*-battery")):
        if not any(w in os.path.realpath(p + "/device").upper() for w in want):
            continue
        info = dict(l.split("=", 1) for l in discovery._read(p + "/uevent").decode(errors="replace").splitlines()
                    if "=" in l)
        try:
            capacity = int(info.get("POWER_SUPPLY_CAPACITY", ""))
        except ValueError:
            continue                                   # no report yet: the kernel learns it from the first one
        return {"capacity": capacity, "status": info.get("POWER_SUPPLY_STATUS", "Unknown"),
                "name": info.get("POWER_SUPPLY_MODEL_NAME", "8BitDo")}
    return None


def dongle():
    """Battery % of an Ultimate 2 Wireless behind its 2.4G dongle, in XInput or DInput, or ``None``."""
    node = discovery.find_dinput_wireless()
    if node:
        return _dinput(node)
    path = next((path for path, pid, _usb in discovery.find_devices() if models.for_pid(pid).pad_status), None)
    if not path:
        return None
    dev = device.Device(path)
    try:
        pad = dev.pad_status()
    finally:
        dev.close()
    return pad and pad["battery"]


def _dinput(node, timeout=1):
    """Battery % in the next DInput report that has it (short ones do not); only reads, as the pad sends them itself."""
    try:
        fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
    except PermissionError:
        sys.exit(f"permission denied on {node}: install udev/70-8bitdo-u2.rules (see README)")
    try:
        end = time.time() + timeout
        while (left := end - time.time()) > 0 and select.select([fd], [], [], left)[0]:
            state = protocol.parse_dinput(os.read(fd, 64))
            if state and state[3] is not None:
                return state[3]
    finally:
        os.close(fd)
    return None
