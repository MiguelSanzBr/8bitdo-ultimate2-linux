"""Mixin: live input from the controller (pressed buttons, triggers, sticks, d-pad)."""
import array
import fcntl
import os
import select
import struct
import time

from .. import device, discovery, models, protocol
from .catalog import LIVE_BITS

LIVE_POLL = 0.05         # live-state polling interval for live_by_query models (the Ultimate Bluetooth app asks ~20/s)
JS_BUTTONS = ["A", "B", "X", "Y", "LB", "RB", "Select", "Start", "Home", "L3", "R3"]   # xpad js button order
# controllers whose js node is not xpad's: model key -> (js axis -> drawing axis, js button -> name), used instead
# of js_maps(). The Ultimate 2.4G's config mode is a generic HID pad: 16 buttons (Star and the paddles send none of
# their own) and axes LX LY RX RY RT LT hat-X hat-Y
JS_MAPS = {"ultimate_24g": ({0: 0, 1: 1, 2: 3, 3: 4, 4: 5, 5: 2, 6: 6, 7: 7},
                            {0: "A", 1: "B", 3: "X", 4: "Y", 6: "LB", 7: "RB", 8: "LT", 9: "RT", 10: "Select",
                             11: "Start", 12: "Home", 13: "L3", 14: "R3"})}
JS_EVENT = "<IhBB"       # struct js_event: u32 time, s16 value, u8 type, u8 number
JS_BUTTON, JS_AXIS, JS_INIT = 1, 2, 0x80
JSIOCGAXMAP = 0x80406A32    # _IOR('j', 0x32, __u8[ABS_CNT]): js axis -> ABS_* code
JSIOCGBTNMAP = 0x84006A34   # _IOR('j', 0x34, __u16[KEY_MAX - BTN_MISC + 1]): js button -> BTN_* code
ABS_AXES = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 16: 6, 17: 7}   # ABS_X..ABS_RZ, ABS_HAT0X/Y -> drawing axis
BTN_NAMES = dict(zip((0x130, 0x131, 0x133, 0x134, 0x136, 0x137, 0x13A, 0x13B, 0x13C, 0x13D, 0x13E), JS_BUTTONS))


def js_maps(fd):
    """(axes, buttons): js number -> drawing axis / button name, honouring a ``jscal`` remap; xpad order if unreadable."""
    try:
        ax, bt = bytearray(64), array.array("H", bytes(1024))
        fcntl.ioctl(fd, JSIOCGAXMAP, ax)
        fcntl.ioctl(fd, JSIOCGBTNMAP, bt)
    except OSError:              # event* node, or no joydev ioctls
        return PadInput.js_axes, PadInput.js_buttons
    return ({n: ABS_AXES[c] for n, c in enumerate(ax) if c in ABS_AXES},
            {n: BTN_NAMES[c] for n, c in enumerate(bt) if c in BTN_NAMES})


def decode_dinput(report):
    """Return ``(buttons, drawing_axes, battery_percent)`` for a 6012 state report, else ``None``."""
    state = protocol.parse_dinput(report)
    if state is None:
        return None
    buttons, (lx, ly, rx, ry, rt, lt), (hx, hy), battery = state
    # Center is 0x7f, not 0x80. Keep the drawing's symmetric axis range.
    stick = lambda v: round((v - 127) * 32767 / (127 if v < 127 else 128))
    trigger = lambda v: max(-32767, v * 257 - 32768)
    axes = {0: stick(lx), 1: stick(ly), 2: trigger(lt), 3: stick(rx), 4: stick(ry), 5: trigger(rt), 6: hx, 7: hy}
    for name, pressed in (("Left", hx < 0), ("Right", hx > 0), ("Up", hy < 0), ("Down", hy > 0),
                          ("LT", axes[2] > 0), ("RT", axes[5] > 0)):
        if pressed:
            buttons.add(name)
    return buttons, axes, battery


class PadInput:
    js_axes = {n: n for n in range(8)}         # js axis number -> drawing axis (see pad_event)
    js_buttons = dict(enumerate(JS_BUTTONS))   # js button number -> button name
    dinput_battery = None                     # only set while reading an enhanced DInput report

    def _read_pad(self):
        """Background thread: follow the real controller's buttons/axes; reconnects every second."""
        while not self._closing:
            # only in preview: another 8BitDo pad being configured keeps its own live view
            raw_node = self.preview_only and discovery.find_dinput_wireless()
            if raw_node:
                self._read_dinput(raw_node)
                time.sleep(1)
                continue
            if self.model.live_by_query:
                self._poll_live()
                continue
            node = None
            try:
                dev = next(discovery.find_devices(), None)
                # a live_by_query controller sends no js events: wait for the read to set self.model
                node = dev and not models.for_pid(dev[1]).live_by_query and discovery.find_input_node(dev[2])
                if not dev and self.model is models.ULTIMATE_24G:     # only on Bluetooth: no config channel there
                    node = discovery.bluetooth_24g_input()
            except OSError:
                pass
            fd = None
            if node:
                try:
                    fd = os.open(node, os.O_RDONLY)
                except OSError:
                    fd = None
            if fd is None:
                time.sleep(1)
                continue
            self.js_axes, self.js_buttons = js_maps(fd)
            try:
                while not self._closing:
                    ev = os.read(fd, 8)
                    if len(ev) < 8:
                        break
                    self.pad_event(*struct.unpack(JS_EVENT, ev)[1:])
            except OSError:
                pass
            finally:
                os.close(fd)
            self.pad_down.clear()
            self.pad_axes.clear()
            time.sleep(1)

    def _read_dinput(self, node):
        """Read one hidraw subscription; its queue is independent of Steam's, with no grab or reports sent."""
        try:
            fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return
        initial = True
        try:
            while self.preview_only and not self._closing:
                if not select.select([fd], [], [], 0.25)[0]:
                    continue
                try:
                    report = os.read(fd, 64)
                except BlockingIOError:
                    continue
                if not report:
                    break
                state = decode_dinput(report)
                if state is None:
                    continue
                buttons, axes, self.dinput_battery = state
                self.pad_axes.update(axes)
                for name in self.pad_down ^ buttons:
                    self._pad_set(name, name in buttons, initial)
                initial = False
        except OSError:
            pass
        finally:
            os.close(fd)
            self.pad_down.clear()
            self.pad_axes.clear()
            self.dinput_battery = None

    def _poll_live(self):
        """Controllers without gamepad reports in config mode (``live_by_query``): ask for the live state between jobs."""
        try:
            dev = device.Device()
        except SystemExit:
            time.sleep(1)
            return
        try:
            while self.model.live_by_query and not self._closing:
                if not self.busy:
                    state = dev.live()
                    if state is None:
                        break
                    self.live_state(*state)
                time.sleep(LIVE_POLL)
        except OSError:
            pass
        finally:
            dev.close()
        self.pad_down.clear()
        self.pad_axes.clear()
        time.sleep(1)

    def live_state(self, bits, axes):
        """One polled live state, mapped onto the js axes and button names the drawing uses."""
        lx, ly, rx, ry, rt, lt = axes
        stick = lambda v: max(-32767, min(32767, (v - 128) * 256))
        trig = lambda v: round(v / 255 * 65534) - 32767
        self.pad_axes.update({0: stick(lx), 1: stick(ly), 2: trig(lt), 3: stick(rx), 4: stick(ry), 5: trig(rt)})
        for bit, name in LIVE_BITS[self.model.key].items():
            self._pad_set(name, bool(bits & bit), False)

    def pad_event(self, value, kind, number):
        """One js_event: kind 1 = button, 2 = axis; bit 0x80 marks the initial-state burst (no ripple).

        Drawing axes: 0/1 left stick, 2 LT, 3/4 right stick, 5 RT, 6/7 d-pad; js numbers go through :data:`JS_MAPS`
        for nodes that are not xpad's, else through :attr:`js_axes` / :attr:`js_buttons`, so a ``jscal`` remap is undone.
        """
        init = kind & JS_INIT
        kind &= ~JS_INIT & 0xFF
        axes, buttons = JS_MAPS.get(self.model.key) or (self.js_axes, self.js_buttons)   # model may change after open
        if kind == JS_BUTTON and number in buttons:
            self._pad_set(buttons[number], value != 0, init)
        elif kind == JS_AXIS and number in axes:
            number = axes[number]
            self.pad_axes[number] = value
            if number == 6:
                self._pad_set("Left", value < 0, init)
                self._pad_set("Right", value > 0, init)
            elif number == 7:
                self._pad_set("Up", value < 0, init)
                self._pad_set("Down", value > 0, init)
            elif number in (2, 5):
                self._pad_set("LT" if number == 2 else "RT", value > 0, init)

    def _pad_set(self, name, down, init):
        if not init and down != (name in self.pad_down):
            now = time.time()
            if down:
                self.press_t[name] = now
            self.pad_log.append((now, name, down))      # for spotting a macro by its timing
        (self.pad_down.add if down else self.pad_down.discard)(name)
