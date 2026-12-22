# 8BitDo Ultimate 2 Wireless — configuration protocol

This was reverse-engineered from *8BitDo Ultimate Software V2* (v1.37) for interoperability. The sources were
`8BitDoAdvance.dll` (native, analysed with objdump and Ghidra through REA) and the app's .NET assemblies
(decompiled with ILSpy). Everything below was verified against a real controller, firmware 1.10.

## Devices

| USB ID | What | Config interface |
|---|---|---|
| `2dc8:310b` | controller over USB (XInput mode) | HID interface 2, usage page `0xFF7A` |
| `2dc8:6013` | 2.4G dongle (`Ultimate2RR`) | HID interface 0, usage page `0xFFA0` |
| `0x6012` | PID the controller reports internally (`PID_Ultimate2`) | — |
| `2dc8:6012` | host-visible gamepad on the 2.4G receiver in DInput mode | no known config interface |

### DInput state reports

With the receiver in DInput, a second reader can passively open the gamepad's
hidraw node alongside Steam. On the tested receiver the 34-byte `0x01` report
uses byte 8 bits 2/5 for PR/PL and byte 10 bits 0/1 for L4/R4 (byte 0 is
the report ID). Byte 14's low seven bits give the battery percentage. Cycling
the physical profile lights did not reveal a persistent slot identifier.
See the [DInput evidence and mode comparison](DINPUT_PROTOCOL.md) for report
variants, the profile-cycle test and the limits of the configuration protocol.

The 1st-gen *Ultimate Bluetooth Controller* (charging dock, Nintendo layout) speaks a variant of this protocol:
see [Ultimate Bluetooth](#ultimate-bluetooth-1st-gen) at the end.

The config channel is a vendor HID collection with output report `0x81` and input report `0x02`, 63 bytes
each (64 including the report ID). On Linux it shows up as a `/dev/hidrawN` node.

> **Linux quirk.** The firmware only services the config endpoint while the host keeps draining the controller's
> XInput reports. Windows' XInput driver always does that. On Linux, `xpad` only polls while a program has the
> joystick open, so a tool must keep `/dev/input/jsN` (or `eventN`) of the same device open during config I/O.
> Otherwise writes stall with `ETIMEDOUT` and only a replug recovers the endpoint.

## Frames

All numbers are little endian.

```
request : 81 04 | u16 cmd | u16 sub | u16 len | u16 crc | u32 total | u32 offset | data[len]   (≤ 45 bytes)
answer  : 02 04 | u16 4   | u16 cmd | u16 len | u16 crc | u32 total | u32 offset | data[len]
```

* `crc` is CRC-16/MODBUS (reflected polynomial `0xA001`, init `0xFFFF`) of `data`. Header-only commands send `0`.
* Reads send `len` = the requested chunk size with zero-filled data.
* There are also fixed short queries (`81 05 …`) whose answers start with `02 05` or `02 22`.

## Commands

| cmd | sub | Meaning | Answer |
|---|---|---|---|
| `0x0001` (bytes `00 01`) | — | device info | data: `u16 firmware×100`, `u8 beta`, `…`, `u16 pid` at data offset 4 |
| `2` | 0 | read `len` bytes of the config record at `offset` (`total` = 1592) | the bytes |
| `1` | 0 | write `data` at `offset` | header echo; `len` = accepted bytes |
| `6` | `0x123` | commit the record to flash | header echo, within ~3 s |
| `7` | 0/1 | input reports off/on (the app wraps writes with it) | header echo |
| `0x40` | theme | set active LED theme: 2 dynamic, 3 hotwheel, 4 custom, 5 off | header echo |
| `0x41` | — | get active LED theme | data[0] = theme |
| `0x102` | `mode << 8 \| slot` | read macro steps: `len` (≤ 32) bytes at `offset` of the slot's macro flash; `total` = the bytes wanted | the bytes |
| `0x103` | `mode << 8 \| slot` | write macro steps (≤ 32 bytes, with CRC); `total` = where the write ends | header echo; `len` = accepted bytes |
| `0x104` | `mode << 8 \| slot` | erase macro flash: its size (4096) as a u32 where `len` and `crc` go, from `offset` | header echo, within ~3 s |
| `0x0120` (dongle) | — | is a controller connected? | data[0] = 1 if yes |
| `81 05 00 21 01` | fixed query | version and edition | `02 22`, `u16 fw`, `u8 beta`, …, byte 6 = **edition** (`m_ControllerColor`) |
| `81 04 21 01 00 00 06` | fixed query | the controller behind the 2.4G dongle | `02 04 04 00 21 01`, byte 18 = **battery %**, 19-20 = controller firmware ×100, 21 = beta, 23 = edition. The app sends it when the dongle reports PID `0x6013` and reads firmware and edition from it (byte 18 is not used by the app; it falls as the battery drains). No answer when wired or switched off. |

The active profile ("current slot") is `cur_slot` in the record header. The app reads it with a 20-byte read at
offset 0.

The app writes one setting by sending only that setting's bytes (for example `writeUltimate2dynamic` writes 12
bytes at `0x4b8 + 12·slot`) followed by a commit. It never refreshes `crc_value` on those partial writes, so the
firmware does not validate it.

## Config record (1592 bytes)

`custom_config_record_t_u2`, MSVC natural alignment, three profile slots (`s` = 0..2):

| Offset | Size | Field |
|---|---|---|
| `0 + 4s` | 4 | slot flag: `0x20200911` enabled, `0x20190000` disabled, `0` deleted, `0xffffffff` erased |
| 12 | 4 | `crc_value` (CRC-16/MODBUS of the record) |
| 16 | 2 | `gamepad_mode`: 0 Switch, 1 Android, 3 Windows/XInput |
| 18 | 2 | `cur_slot`: active profile (3 = default, no custom profile) |
| `20 + 32s` | 32 | profile name, UTF-16BE, max 16 chars |
| `116 + 12s` | 12 | rumble: flag, `float left`, `float right` (0..1) |
| `152 + 8s` | 8 | sticks: flag, left start/end, right start/end (0..128) |
| `176 + 8s` | 8 | triggers: flag, LT start/end, RT start/end (0..255) |
| `200 + 8s` | 8 | special: flag, feature bits |
| `224 + 92s` | 92 | mapping: flag, 22 × u32 key codes |
| `500 + 216s` | 216 | macros: flag, count, 4 × 52-byte records (see [Macros](#macros)) |
| `1148 + 8s` | 8 | trigger rumble range (percent) |
| `1172 + 12s` | 12 | six-axis: flag, activation key, trigger mode, sensitivity, dead compensation, mapping type |
| `1208 + 12s` | 12 | LED dynamic: flag, colour, background (`0x00RRGGBB`) |
| `1244 + 16s` | 16 | LED hotwheel: flag, colour, background, speed (1..15) |
| `1292 + 100s` | 100 | LED custom: flag, 24 colours |

Every section has its own flag; a section is used only when its flag is `0x20200911`.

### Button order of `mapping` (physical buttons)

`A B X Y LB RB LT RT L3 R3 Select Start Star Home Up Down Left Right P1 P2 P3 P4`. On the Ultimate 2 Wireless (names from
the app's mapping images and its `getUltimate2` layout): `P1` = PR and `P2` = PL, the back paddles (right and left);
`P3` = L4 and `P4` = R4, the small shoulder buttons beside LB/RB. A new profile maps all four to `None`. In XInput mode
they have no code of their own: they report the function they are mapped to.

### Key codes (function assigned to a button)

| Code | Fn | Code | Fn | Code | Fn |
|---|---|---|---|---|---|
| `0x1` | Start | `0x200` | Up | `0x100000` | P5 |
| `0x2` | L3 | `0x400` | LB | `0x200000` | P3 |
| `0x4` | R3 | `0x800` | RB | `0x400000` | Screenshot |
| `0x8` | Select | `0x1000` | B | `0x800000` | Turbo (single) |
| `0x10` | X | `0x2000` | A | `0x1000000` | Turbo (auto) |
| `0x20` | Y | `0x4000` | LT | `0x2000000` | P1 |
| `0x40` | Right | `0x8000` | RT | `0x4000000` | P2 |
| `0x80` | Left | `0x10000` | Menu | `0x40000000` | P4 |
| `0x100` | Down | `0x20000` | Home | `0x080000xx` | stick directions |

The face, shoulder, stick-click, Select/Start and d-pad codes are single bits, so this tool writes several outputs
as their OR (`A+B` = `0x3000`). Confirmed on a real Ultimate 2
(firmware 1.08, over the 2.4G receiver): PR set to `A+B` presses both. Other combinations have not been tried.

`0` means disabled. Stick directions: RS Up/Down/Left/Right = `0x08000001/02/04/08`, LS = `0x08000010/20/40/80`.

### Feature bits

`0x1` invert LS X, `0x2` invert LS Y, `0x4` invert RS X, `0x8` invert RS Y, `0x10` swap sticks, `0x80` swap
triggers, `0x100` swap LS/d-pad, `0x8000` trigger rumble. Other bits are not fully understood; tools must preserve them.

## Macros

A slot's `macros` section holds four 52-byte macro records; the steps they play live in flash apart from the record,
one 4 KB area per macro and slot, separate for `gamepad_mode` 1 and 3 (mode 0 is not separate, see
[Switch mode](#macros-in-switch-mode)). From the app's `readMacro` / `writeMacro` and the DLL's `ReadMacro`,
`WriteMacro` and `EraseMacro`.

Macro record `r` (`record_macro_content_t`, at `508 + 216s + 52r`):

| Offset | Size | Field |
|---|---|---|
| 0 | 32 | name, UTF-16BE, max 16 chars |
| 32 | 1 | `gamepad_mode` it was made in |
| 33 | 1 | `special_flag` (0) |
| 34 | 2 | `max_steps`: how many steps play (the app writes at most 200) |
| 36 | 2 | `offset` of its steps: `r × 4096` |
| 40 | 4 | `key_map`: the button that plays it, a key code (`0` = none) |
| 44 | 4 | `cycles_num`: 1 once, n times, `0xffffffff` loop (until its button is pressed again) |
| 48 | 4 | `interval_ms` between cycles |

The section's count (`total_cnt`, a byte after the flag) is how far the firmware looks: it plays macros 0 to count - 1
only (a macro in record 3 under a count of 2 never played). The app writes the number of macros, which it fills from
record 0. The app only reads macros bound to `A B X Y`, the d-pad, `LB RB LT RT L3 R3 Select Start Menu` or
`P1`-`P5`.

Step (`record_content_t`, 10 bytes):

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | how long the step lasts, in ms |
| 2 | 2 | buttons held: the low 16 bits of their key codes (`A` = `0x2000`, …); LT/RT `0x4000`/`0x8000` press them fully, in XInput too |
| 4 | 2 | analog triggers: the app always writes 0 for the Ultimate 2 (its encoder reads the mode of another controller's record, so it takes the LT/RT bits instead). Firmware 1.10 presses RT fully for a non-zero high byte and ignores the low byte |
| 6 | 2 | left stick: X in the low byte, Y in the high one; `0x7f7f` centred, `0x00` left/up, `0xff` right/down |
| 8 | 2 | right stick, the same way |

Reading: `0x102` with `total` = `max_steps × 10`, at most 32 bytes per request, until everything came back. Writing:
erase the macro's 4 KB (`0x104`), write the steps padded to a multiple of 32 bytes in 32-byte chunks (`0x103`), and
commit (`6`, `0x123`); then the macro record, like any other change to the config record. Erased flash reads `0xff`.

Verified on an Ultimate 2 Wireless (firmware 1.10) through its 2.4G receiver (1.06), in XInput, by recording what
`/dev/input/js0` received: a 200-step macro (63 write chunks) read back unchanged and played every state in order, 40
ms each (all buttons, d-pad diagonals, button combinations, the 8 directions of both sticks); 3 cycles 300 ms apart;
LT/RT as bits; looping macros, started and stopped by their button, also after other macros played; profiles 1 and 2
with their own macros, which survived switching the controller off and on. A macro saved by the official app read back
as written here, byte for byte, apart from the count above and the bytes after the last step.

The firmware plays the steps from the area of its current `gamepad_mode`, not from the record's byte: in XInput, a
record whose byte was set to 1 still played the XInput steps, with other steps written in mode 1's area. Over
Bluetooth (Android) the controller does not use custom profiles: the profile button does not switch, and a macro on
Down in profile 1 played nothing (Down went through as itself). Mode 1's area for slot 2, macro 0 holds no macro: it
is the controller's Bluetooth pairing store (the host adapter's address, bytes reversed, then key material; after a
Bluetooth session the firmware appended a new entry), so writing or erasing it would wipe the pairings.

### Macros in Switch mode

Mode 0 has no step area of its own, at least for slot 0 / macro 0: it reads, erases and writes the XInput (mode 3)
one, and **writing with mode 0 corrupts the XInput steps**. Each step below was read back with both modes (Ultimate 2
Wireless, firmware 1.10, receiver 1.06; [#34](https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux/issues/34)):

| Step | Mode 3 reads | Mode 0 reads |
|---|---|---|
| start | erased | erased |
| write A, A with mode 3 | A, A | the same A, A bytes |
| write B, B, B with mode 0 | other bytes, not B, B, B | the same bytes as mode 3 |
| erase with mode 0 only | erased | erased |

Other slots and macros were not tried with mode 0. Do not write or erase with it: use mode 3.

Switch mode itself (power on holding Y, through the receiver, which then shows up as `057e:2009` and has no config
channel) uses the custom profiles and the macros written in XInput: a macro on Down in profile 1, written in XInput,
played the same in both modes.

## Live input

With `xpad`, `/dev/input/jsN` reports 11 buttons (`A B X Y LB RB Select Start Home L3 R3`) and 8 axes (LX, LY, LT, RX,
RY, RT, d-pad X, d-pad Y). Star, L4/R4 and the PL/PR back buttons are not reported as separate inputs.

## Ultimate Bluetooth (1st gen)

Same frames, commands and answers, with these differences (full notes in [ULTIMATE_BT.md](ULTIMATE_BT.md)):

| | Ultimate 2 | Ultimate Bluetooth |
|---|---|---|
| config channel | own HID interface next to XInput | none in XInput (`2dc8:3106`); a rumble "knock" switches the pad to config mode (`2dc8:6007`), `81 05 00 51 02` switches it back |
| request frame | `81 04 <header> <data>` | `81 <n+1> 04 <header> <data>` (length byte, n = 16 + data) |
| record | 1592 bytes | 1652 bytes, 20 buttons (P1/P2, no L4/R4), no gyro/LEDs |
| save | `CMD_COMMIT` sub `0x123` | `CMD_COMMIT` sub `0x15` |
| reports | `CMD_REPORT` 0/1 around writes | `CMD_REPORT` 0 opens the session; once 1, config requests go unanswered |
| version | `CMD_INFO` | `81 05 00 21 01` only (`CMD_INFO` unanswered) |
| live input | XInput / js node | `CMD_LIVE` (`3`, sub `0x15`): u32 button key codes, LX LY RX RY RT LT |

## Ultimate 2.4G

The Ultimate Bluetooth's sibling with an Xbox layout (full notes in [ULTIMATE_24G.md](ULTIMATE_24G.md)):

| | Ultimate Bluetooth | Ultimate 2.4G |
|---|---|---|
| config channel | rumble knock from `3106` → `6007` | on D, a cable is `3012` already; on X (`3106`, cable or receiver) xusb22's connect packets + the knock over usbfs → `3012` / `3013`; `81 05 00 51 02` switches it back |
| request frame | `81 <n+1> 04 <header> <data>` | the same, with no CRC in the header (`u32 len`); answers echo the offset |
| record | 1652 bytes | 1652 bytes, same offsets; names UTF-16LE, its own key codes; the firmware keeps `cur_slot` and stores a save counter in `crc_value` |
| save | `CMD_COMMIT` sub `0x15` | the same |
| reports | `CMD_REPORT` 0 opens the session | no `CMD_REPORT` |
| version | `81 05 00 21 01`, byte 6 = colorway | the same, byte 6 = PID |
| live input | `CMD_LIVE` | generic HID js node, its own numbering |
