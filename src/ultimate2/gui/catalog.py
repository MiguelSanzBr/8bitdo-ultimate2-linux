"""Vocabulary of the interface: sections, remap targets, gyro keys, LED colour targets, display names."""
from .. import config

SECTIONS = [("Botões", "buttons"), ("Analógicos", "sticks"), ("Gatilhos", "triggers"), ("Vibração", "rumble"),
            ("Giroscópio", "gyro"), ("LEDs", "leds"), ("Macros", "macros"), ("Perfil", "profile")]

# functions a button can be remapped to, in display order
KEY_NAMES = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start", "Home", "Menu", "Screenshot",
             "Up", "Down", "Left", "Right", "P1", "P2", "P3", "P4", "P5", "TurboSingle", "TurboAuto",
             "LS_Up", "LS_Down", "LS_Left", "LS_Right", "RS_Up", "RS_Down", "RS_Left", "RS_Right", "None"]
assert set(KEY_NAMES) == set(config.KEYCODES.values())

# names printed on the controller (the app's mapping images): P1/P2 are the back paddles PR (right) and PL (left),
# P3/P4 the small shoulder buttons L4 and R4 beside LB/RB. In XInput mode they have no code of their own: they report
# the function they are mapped to (none by default)
DISPLAY = {"P1": "PR", "P2": "PL", "P3": "L4", "P4": "R4"}

# gyro activation buttons (same codes as the remap table)
GYRO_KEYS = {"LT": 0x4000, "RT": 0x8000, "LB": 0x400, "RB": 0x800, "L3": 0x2, "R3": 0x4}

# what the colour picker can edit: key, label, LED theme that shows it
LED_TARGETS = [("dyn_color", "Dinâmico · cor", 2), ("dyn_bg", "Dinâmico · fundo", 2),
               ("hot_color", "Roda · cor", 3), ("hot_bg", "Roda · fundo", 3), ("single_all", "Personalizado · todos", 4)]



def sections(model):
    """The pages ``model`` (:mod:`ultimate2.models`) has: no gyro, LED or macro page where it lacks them."""
    return [x for x in SECTIONS if (model.gyro or x[1] != "gyro") and (model.leds or x[1] != "leds")
            and (model.macro_steps or x[1] != "macros")]


# names printed on each controller where they differ from the internal ones (the Ultimate Bluetooth prints P1/P2)
DISPLAY_FOR = {"ultimate2": DISPLAY, "ultimate_bt": {}, "ultimate_24g": {}}
# functions each controller can assign, in display order (the Ultimate 2.4G has no P3-P5 or stick directions)
KEY_NAMES_FOR = {"ultimate2": KEY_NAMES, "ultimate_bt": KEY_NAMES,
                 "ultimate_24g": [k for k in KEY_NAMES if k in config.KEYCODES_24G.values()]}
# models with ``live_by_query``: key-code bits of the polled live state -> physical button (Nintendo labels)
LIVE_BITS = {"ultimate_bt": {0x2000: "A", 0x1000: "B", 0x10: "X", 0x20: "Y", 0x400: "LB", 0x800: "RB", 0x4000: "LT", 0x8000: "RT",
           0x8: "Select", 0x1: "Start", 0x20000: "Home", 0x10000: "Star", 0x2: "L3", 0x4: "R3",
           0x200: "Up", 0x100: "Down", 0x80: "Left", 0x40: "Right", 0x4000000: "P1", 0x2000000: "P2"}}


# buttons the interface lets combine several functions, per model (empty: that model has no combo option)
COMBO_BUTTONS = {"ultimate2": ("P1", "P2", "P3", "P4")}


def is_combo(model_key, value):
    """A stored combo ("A+B") of a model whose record uses the Ultimate 2 key codes: kept as it is."""
    parts = str(value).split("+")
    return model_key != "ultimate_24g" and len(parts) > 1 and all(x in config.COMBO_KEYS for x in parts)
