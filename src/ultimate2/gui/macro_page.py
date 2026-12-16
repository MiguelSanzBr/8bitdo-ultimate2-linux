"""Mixin: the Macros page (Ultimate 2): the four macros of each profile, their steps, and writing them to the flash."""
import copy
import time
import tkinter as tk
from tkinter import messagebox

from .. import config, macros
from . import theme
from .catalog import DISPLAY
from .i18n import _
from .theme import BG, FG, LINE, MUTED, TILE, TILE_HI
from .widgets import Select, field

# keys a macro can be bound to, in the order the picker shows them (the back and shoulder extras first)
TRIGGER_ORDER = ["P1", "P2", "P3", "P4", "P5", "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
                 "Menu", "Up", "Down", "Left", "Right"]
assert set(TRIGGER_ORDER) == macros.TRIGGERS
STEP_BUTTONS = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start", "Up", "Down", "Left", "Right"]
assert set(STEP_BUTTONS) == set(macros.BUTTONS.values())
XINPUT = 3          # the only gamepad_mode whose macro steps were checked on hardware


class MacroPage:
    """State: ``self.macro_data`` maps ``(slot, macro)`` to a macro as :func:`ultimate2.macros.read_all` gives it
    (``None``: none there; empty ``steps``: deleted, not written yet), or is ``None`` until read from the controller.
    ``self.macro_dirty`` holds the ``(slot, macro)`` changed since."""

    def _p_macros(self, p):
        s = self.s
        self.macro_data, self.macro_dirty, self.macro_idx, self.step_idx = None, set(), 0, 0
        self._mloading = False
        top = tk.Frame(p, bg=BG)
        top.pack(fill="x")
        self.macro_tabs = []
        for i in range(4):
            b = self.button(top, _("Macro {}").format(4) + " · " + "x" * 8 + " *", lambda i=i: self.select_macro(i))
            b.pack(side="left", padx=(0, int(6 * s)))
            self.macro_tabs.append(b)
        self.macro_save = self.button(top, _("Gravar no controle"), self.save_macros, primary=True)
        self.macro_save.pack(side="right")
        self.button(top, _("Ler do controle"), self.read_macros).pack(side="right", padx=int(6 * s))
        self.macro_note = tk.Label(p, bg=BG, fg=MUTED, font=theme.font(9), justify="left", anchor="w",
                                   wraplength=int(900 * s))
        self.macro_note.pack(fill="x", pady=(int(6 * s), 0))
        cols = self.row(p)
        c = self.card(cols, _("Macro"), side="left")
        self.mv = {"name": tk.StringVar(), "trigger": tk.StringVar(value="P1"), "cycles": tk.StringVar(value="1"),
                   "interval_ms": tk.IntVar(), "ms": tk.IntVar(value=100), "buttons": tk.StringVar()}
        r = self.row(c)
        tk.Label(r, text=_("Nome"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left", padx=(0, int(10 * s)))
        field(r, self.mv["name"], 16, theme.font(10), s).master.pack(side="left")
        r = self.row(c)
        tk.Label(r, text=_("Disparar com o botão"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left")
        Select(r, self.mv["trigger"], [(k, DISPLAY.get(k, k)) for k in TRIGGER_ORDER], s,
               fill=TILE_HI).pack(side="right", pady=int(4 * s))
        self.capture_btn = self.button(r, _("Aperte no controle…"), self.capture_trigger)
        self.capture_btn.pack(side="right", padx=int(6 * s))
        self.capture_btn.set(text=_("Pressionar botão"))
        self.macro_summary = tk.Label(c, bg=TILE, fg=theme.ACCENT, font=theme.font(11, "bold"), anchor="w",
                                      justify="left", wraplength=int(440 * s))
        self.macro_summary.pack(fill="x", pady=(int(6 * s), int(4 * s)))
        r = self.row(c)
        tk.Label(r, text=_("Repetições"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left")
        Select(r, self.mv["cycles"], [(str(n), f"{n}×") for n in (1, 2, 3, 4, 5, 10, 20)] +
               [("loop", _("Até apertar de novo"))], s, fill=TILE_HI).pack(side="right", pady=int(4 * s))
        self.slider(c, _("Intervalo entre repetições"), self.mv["interval_ms"], 0, 1000, lambda v: f"{v} ms")
        self.button(c, _("Apagar esta macro"), self.delete_macro).pack(anchor="w", pady=(int(10 * s), 0))
        c = self.card(cols, _("Passos"), side="left")
        self.step_list = tk.Listbox(c, height=8, bg=TILE_HI, fg=FG, selectbackground=LINE, selectforeground=theme.ACCENT,
                                    relief="flat", highlightthickness=0, borderwidth=0, activestyle="none",
                                    font=(theme.FAMILY, 10), exportselection=False)
        self.step_list.pack(fill="x")
        self.step_list.bind("<<ListboxSelect>>", lambda e: self.step_list.curselection() and
                            self.select_step(self.step_list.curselection()[0]))
        r = self.row(c)
        for text, cmd in ((_("+ Passo"), self.add_step), (_("Duplicar"), self.dup_step), (_("Remover"), self.del_step),
                          ("↑", lambda: self.move_step(-1)), ("↓", lambda: self.move_step(1))):
            self.button(r, text, cmd).pack(side="left", padx=(0, int(4 * s)), pady=int(6 * s))
        self.slider(c, _("Duração do passo"), self.mv["ms"], 10, 2000, lambda v: f"{v} ms")
        tk.Label(c, text=_("Botões apertados neste passo"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(anchor="w")
        self.chips(c, self.mv["buttons"], [(b, b) for b in STEP_BUTTONS], 8, pick=self.toggle_step_button,
                   selected=lambda current, value: value in current.split("+"))
        for k in ("name", "trigger", "cycles", "interval_ms"):
            self.mv[k].trace_add("write", lambda *_a: self.macro_field_changed())
        for k in ("ms", "buttons"):
            self.mv[k].trace_add("write", lambda *_a: self.step_changed())

    # ------------------------------------------------------------ reading and writing
    def macros_supported(self):
        return bool(self.model.macro_steps and self.doc and self.doc["gamepad_mode"] == XINPUT)

    def read_macros(self):
        """Read every macro with its steps from the controller (drops what was not written)."""
        if not self.macros_supported():
            return self.refresh_macros()
        if self.busy:                               # another job owns the controller: right after it
            self.after(300, self.read_macros)
            return

        def done(found):
            self.macro_data = {(s, i): None for s in range(3) for i in range(4)}
            for m in found:
                self.macro_data[(m["slot"], m["macro"])] = {k: v for k, v in m.items() if k not in ("slot", "macro")}
            self.macro_dirty = set()
            self.step_idx = 0
            self.refresh_macros()
            self.set_status(_("Macros lidas do controle."))
        self.run(_("Lendo as macros…"), lambda dev: macros.read_all(dev, config.decode(dev.read_config())), done)

    def save_macros(self):
        """Write the changed macros (steps to the flash, records to the config), with the profile edits pending."""
        if not self.macros_supported() or not self.macro_dirty:
            return
        for s in range(3):
            live = [m["trigger"] for (ms, _i), m in self.macro_data.items() if ms == s and m and m["steps"]]
            if len(set(live)) != len(live):
                return messagebox.showerror(_("Erro"), _("Duas macros do Perfil {} usam o mesmo botão: escolha outro "
                                                         "botão para uma delas.").format(s + 1), parent=self)
        if self.doc["slots"][self.slot]["flag"] != "enabled":
            self.v["enabled"].set(True)             # a macro lives in a custom profile: this creates it
        self.gather()
        if self._save_job:                          # the profile edits go out with the macros
            self.after_cancel(self._save_job)
            self._save_job = None
        doc = copy.deepcopy(self.doc)
        entries = [dict(slot=s, macro=i, **self.macro_data[(s, i)]) for s, i in sorted(self.macro_dirty)]
        try:
            jobs = macros.plan(doc, entries)
        except ValueError as e:
            return messagebox.showerror(_("Erro"), str(e), parent=self)

        def done(new):
            self.base, self.doc = new, config.decode(new)
            for key in self.macro_dirty:
                if not self.macro_data[key]["steps"]:
                    self.macro_data[key] = None
            self.macro_dirty = set()
            self.load()
            self.refresh_macros()
            self.set_status(_("✓ Macros gravadas no controle e verificadas."))
        self.run(_("Gravando as macros…"), lambda dev: macros.write(dev, dev.read_config(), doc, jobs), done)

    # ------------------------------------------------------------ the page
    def current_macro(self):
        return self.macro_data and self.macro_data[(self.slot, self.macro_idx)]

    def refresh_macros(self):
        """Show the macros of the selected profile (called on a read, a profile switch and every edit)."""
        ok = self.macros_supported()
        if not ok:
            note = (_("As macros só podem ser editadas no modo XInput: desligue o controle e ligue-o só com Home.")
                    if self.doc and self.model.macro_steps else _("Este controle não tem macros editáveis aqui."))
        elif self.macro_data is None:
            note = _("Lendo as macros do controle…")
        else:
            note = _("As macros tocam quando o perfil está ativo no controle e você aperta o botão escolhido.")
            if not self.current_macro() or not self.current_macro()["steps"]:
                note += " " + _("Esta macro está vazia: clique em + Passo para começar.")
            if self.macro_dirty:
                note += " " + _("Há mudanças não gravadas.")
        self.macro_note.configure(text=note)
        for i, b in enumerate(self.macro_tabs):
            m = self.macro_data and self.macro_data[(self.slot, i)]
            label = _("Macro {}").format(i + 1)
            if m and m["steps"]:
                label += f" · {(m['name'] or DISPLAY.get(m['trigger'], m['trigger']))[:8]}"
            on = i == self.macro_idx
            b.set(text=label + (" *" if (self.slot, i) in self.macro_dirty else ""),
                  fill=LINE if on else TILE_HI, fg=theme.ACCENT if on else FG)
        self.macro_save.set_enabled(ok and bool(self.macro_dirty))
        m = self.current_macro()
        steps = m["steps"] if m else []
        self.macro_summary.configure(text=self.summary(m) if steps else "")
        self._mloading = True
        try:
            self.mv["name"].set(m["name"] if m else "")
            self.mv["trigger"].set(m["trigger"] if m else "P1")
            self.mv["cycles"].set(str(m["cycles"]) if m else "1")
            self.mv["interval_ms"].set(min(m["interval_ms"], 1000) if m else 0)
            self.step_list.delete(0, "end")
            for n, st in enumerate(steps):
                self.step_list.insert("end", f"{n + 1:>3}.  {st['ms']:>5} ms   {' + '.join(st['buttons']) or '—'}")
            self.step_idx = min(self.step_idx, max(len(steps) - 1, 0))
            if steps:
                self.step_list.selection_clear(0, "end")
                self.step_list.selection_set(self.step_idx)
                self.step_list.see(self.step_idx)
                st = steps[self.step_idx]
                self.mv["ms"].set(min(max(st["ms"], 10), 2000))
                self.mv["buttons"].set("+".join(st["buttons"]))
            else:
                self.mv["buttons"].set("")
        finally:
            self._mloading = False

    @staticmethod
    def summary(m):
        """What the macro does, as action → result: "PR → A · pausa · B (2×)"."""
        parts = [" + ".join(st["buttons"]) or _("pausa") for st in m["steps"]]
        what = " · ".join(parts[:6]) + (" · …" if len(parts) > 6 else "")
        times = _("repete até apertar de novo") if m["cycles"] == "loop" else f"{m['cycles']}×"
        return f"{DISPLAY.get(m['trigger'], m['trigger'])}  →  {what}   ({times})"

    def capture_trigger(self):
        """Wait up to 5 s for a button pressed on the controller and bind the macro to it."""
        if self.macro_data is None:
            return
        self._capture_t = time.time()
        self.capture_btn.set(text=_("Aperte no controle…"))
        self._capture_poll(50)

    def _capture_poll(self, left):
        hits = [n for n, t in list(self.press_t.items()) if t > self._capture_t and n in macros.TRIGGERS]
        if hits or left <= 0:
            self.capture_btn.set(text=_("Pressionar botão"))
        if hits:
            self.mv["trigger"].set(max(hits, key=self.press_t.get))
            self.set_status("")
        elif left <= 0:
            self.set_status(_("Nenhum botão apertado. PR, PL, L4 e R4 sem função não aparecem no modo XInput: "
                              "escolha-os na lista."), True)
        else:
            self.after(100, lambda: self._capture_poll(left - 1))

    def select_macro(self, i):
        self.macro_idx, self.step_idx = i, 0
        self.refresh_macros()

    def select_step(self, n):
        self.step_idx = n
        self.refresh_macros()

    def edit_macro(self):
        """The macro being edited, created (bound to the first free extra button) if the slot had none; marked
        changed."""
        key = (self.slot, self.macro_idx)
        m = self.macro_data[key]
        if not m or not m["steps"]:
            used = {x["trigger"] for (s, _i), x in self.macro_data.items() if s == self.slot and x and x["steps"]}
            m = self.macro_data[key] = dict(name="", trigger=next((t for t in TRIGGER_ORDER if t not in used), "P1"),
                                            cycles=1, interval_ms=0, steps=[dict(ms=100, buttons=[])])
            self.step_idx = 0
        self.macro_dirty.add(key)
        return m

    def macro_field_changed(self):
        if self._mloading or self.macro_data is None:
            return
        m = self.edit_macro()
        cycles = self.mv["cycles"].get()
        m.update(name=self.mv["name"].get()[:16], trigger=self.mv["trigger"].get(),
                 cycles=cycles if cycles == "loop" else int(cycles), interval_ms=self.mv["interval_ms"].get())
        self.refresh_macros()

    def step_changed(self):
        if self._mloading or self.macro_data is None:
            return
        st = self.edit_macro()["steps"][self.step_idx]
        st.update(ms=self.mv["ms"].get(), buttons=[b for b in STEP_BUTTONS if b in self.mv["buttons"].get().split("+")])
        self.refresh_macros()

    def toggle_step_button(self, name):
        parts = {b for b in self.mv["buttons"].get().split("+") if b} ^ {name}
        self.mv["buttons"].set("+".join(b for b in STEP_BUTTONS if b in parts))

    def _steps_edit(self, change):
        """Apply ``change(steps)`` to the macro being edited (it returns the step to select)."""
        if self.macro_data is None:
            return
        steps = self.edit_macro()["steps"]
        j = change(steps)
        if not steps:
            steps.append(dict(ms=100, buttons=[]))        # a macro keeps one step: "Apagar" deletes it
        self.step_idx = min(max(j, 0), len(steps) - 1)
        self.refresh_macros()

    def add_step(self):
        m = self.current_macro()
        if not m or not m["steps"]:
            return self._steps_edit(lambda steps: 0)         # creating the macro gives it its first step
        def add(steps):
            if len(steps) >= macros.APP_MAX_STEPS:
                return self.step_idx
            steps.insert(self.step_idx + 1, dict(ms=100, buttons=[]))
            return self.step_idx + 1
        self._steps_edit(add)

    def dup_step(self):
        def dup(steps):
            if len(steps) >= macros.APP_MAX_STEPS:
                return self.step_idx
            steps.insert(self.step_idx + 1, copy.deepcopy(steps[self.step_idx]))
            return self.step_idx + 1
        self._steps_edit(dup)

    def del_step(self):
        self._steps_edit(lambda steps: (steps.pop(self.step_idx), self.step_idx - 1)[1])

    def move_step(self, d):
        def move(steps):
            j = self.step_idx + d
            if not 0 <= j < len(steps):
                return self.step_idx
            steps[self.step_idx], steps[j] = steps[j], steps[self.step_idx]
            return j
        self._steps_edit(move)

    def delete_macro(self):
        key = (self.slot, self.macro_idx)
        if self.macro_data is None or not self.macro_data[key]:
            return
        self.macro_data[key] = dict(self.macro_data[key], steps=[])
        self.macro_dirty.add(key)
        self.step_idx = 0
        self.refresh_macros()
