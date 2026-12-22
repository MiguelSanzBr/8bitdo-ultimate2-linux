"""Mixin: the Macros page (Ultimate 2): the four macros of each profile, their steps, and writing them to the flash."""
import copy
import time
import tkinter as tk
from tkinter import messagebox

from .. import config, device, macros
from . import theme
from .catalog import DISPLAY
from .drawing import mix
from .i18n import _
from .theme import BG, FG, LINE, MUTED, TILE, TILE_HI
from .widgets import Select, field

# keys a macro can be bound to, in the order the picker shows them (the back and shoulder extras first)
TRIGGER_ORDER = ["P1", "P2", "P3", "P4", "P5", "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
                 "Menu", "Up", "Down", "Left", "Right"]
assert set(TRIGGER_ORDER) == macros.TRIGGERS
STEP_BUTTONS = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start", "Up", "Down", "Left", "Right"]
assert set(STEP_BUTTONS) == set(macros.BUTTONS.values())
# the only gamepad_mode macros are edited in: Bluetooth (Android) ignores custom profiles, and mode 1's area for slot 2
# macro 0 is the Bluetooth pairing store (docs/PROTOCOL.md, Macros); a write with mode 0 (Switch) corrupts XInput's steps
XINPUT = 3
# what the extra buttons send while "Press a button" waits: combos nobody presses by accident, one per button
PROBE = {"P1": "Select+L3", "P2": "Select+R3", "P3": "Start+L3", "P4": "Start+R3"}


def signature(m):
    """How a playing macro shows up in the live input: ``(offset s, {button: hold s})`` of the buttons its first
    pressing step pushes down (each held through the steps that keep it), or ``None`` (only pauses)."""
    t, steps = 0, m["steps"]
    for n, st in enumerate(steps):
        if st["buttons"]:
            holds = {}
            for b in st["buttons"]:
                held = 0
                for later in steps[n:]:
                    if b not in later["buttons"]:
                        break
                    held += later["ms"]
                holds[b] = held / 1000
            return t / 1000, holds
        t += st["ms"]
    return None


def write_span(dev, old, new):
    """Write the bytes of record ``new`` that differ from ``old`` (what the controller holds) and verify them."""
    span = config.changed_span(old, new)
    if span:
        dev.write_config(new, *span)
        if not config.same(new, dev.read_config(), None, span):
            raise IOError(_("verificação falhou: o controle não guardou o que foi enviado"))


class MacroPage:
    """State: ``self.macro_data`` maps ``(slot, macro)`` to a macro as :func:`ultimate2.macros.read_all` gives it
    (``None``: none there; empty ``steps``: deleted, not written yet), or is ``None`` until read from the controller.
    ``self.macro_dirty`` holds the ``(slot, macro)`` changed since."""

    def _p_macros(self, p):
        s = self.s
        self.macro_data, self.macro_dirty, self.macro_idx, self.step_idx = None, set(), 0, 0
        self._mloading = False
        self._probe = None          # the record written while "Press a button" waits, until the mapping is back
        self._capturing = False     # "Press a button" is waiting for a press
        self._macro_seen, self.macro_live_until = 0, 0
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
        self.macro_note = tk.Label(p, bg=BG, fg=MUTED, font=theme.font(9), justify="left", anchor="nw",
                                   wraplength=int(900 * s), height=2)               # fixed: no layout jumps
        self.macro_note.pack(fill="x", pady=(int(6 * s), 0))
        cols = self.row(p)
        c = self.card(cols, _("Macro"), side="left")
        self.mv = {"name": tk.StringVar(), "trigger": tk.StringVar(value="P1"), "cycles": tk.StringVar(value="1"),
                   "interval_ms": tk.IntVar(), "ms": tk.IntVar(value=100), "buttons": tk.StringVar()}
        r = self.row(c)
        tk.Label(r, text=_("Nome"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left", padx=(0, int(10 * s)))
        field(r, self.mv["name"], 16, theme.font(10), s, placeholder=_("ex.: nome do jogo")).master.pack(side="left")
        r = self.row(c)
        tk.Label(r, text=_("Disparar com o botão"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left")
        self.trigger_select = Select(r, self.mv["trigger"], [(k, DISPLAY.get(k, k)) for k in TRIGGER_ORDER], s,
                                     fill=TILE_HI)
        self.trigger_select.pack(side="right", pady=int(4 * s))
        self.capture_btn = self.button(r, _("Aperte no controle…"), self.capture_trigger)
        self.capture_btn.pack(side="right", padx=int(6 * s))
        self.capture_btn.set(text=_("Pressionar botão"))
        self.macro_summary = tk.Label(c, bg=TILE, fg=theme.ACCENT, font=theme.font(11, "bold"), anchor="nw",
                                      justify="left", wraplength=int(440 * s), height=2)   # fixed: no layout jumps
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
        r = self.row(c)
        tk.Label(r, text=_("Botões apertados neste passo"), bg=TILE, fg=MUTED, font=theme.font(9)).pack(side="left")
        self.step_cap_btn = self.button(r, _("Aperte no controle…"), self.capture_step)
        self.step_cap_btn.pack(side="right")
        self.step_cap_btn.set(text=_("Pressionar botões"))
        self._step_cap = None       # while "Press buttons" waits: {"t": start, "got": buttons seen}
        self._step_picked = False   # a row was clicked: "Press buttons" edits it instead of adding a step
        self.chips(c, self.mv["buttons"], [(b, b) for b in STEP_BUTTONS], 8, pick=self.toggle_step_button,
                   selected=lambda current, value: value in current.split("+"), gap=4, uniform="step")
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
        """Wait up to 5 s for a button pressed on the controller and bind the macro to it. The extra buttons send
        nothing of their own in XInput: while a custom profile is active they get :data:`PROBE` combos meanwhile,
        and the mapping is put back afterwards."""
        if self.macro_data is None or self._probe or self._capturing:
            return
        self._capturing = True
        self.capture_btn.set(text=_("Aperte no controle…"))
        self.pulse_while(self.capture_btn, lambda: self._capturing)
        a = self.active_slot
        if self.busy or a not in (0, 1, 2) or self.doc["slots"][a]["flag"] != "enabled":
            return self._capture_start()
        if self._save_job:                          # the profile edits are written back with the real mapping
            self.after_cancel(self._save_job)
            self._save_job = None
        self.gather()
        doc = copy.deepcopy(self.doc)
        doc["slots"][a]["mapping"].update(PROBE)
        doc["slots"][a]["macros"]["flag"] = "disabled"     # a macro on an extra would play instead of its combo
        probe = config.encode(doc, self.base)[0]

        def done(_r):
            self._probe = probe
            self._capture_start()
        self.run(_("Preparando o controle…"), lambda dev: write_span(dev, self.base, probe), done)

    def _capture_start(self):
        self._capture_t = time.time()
        self._capture_poll(50)

    def _probed(self):
        """The extra button whose probe combo was pressed (both halves within 60 ms), if any."""
        t = lambda n: self.press_t.get(n, 0)
        return next((p for p, combo in PROBE.items() if all(t(n) > self._capture_t for n in combo.split("+"))
                     and abs(t(combo.split("+")[0]) - t(combo.split("+")[1])) < .06), None)

    def _capture_poll(self, left, settle=False):
        probe_keys = {n for c in PROBE.values() for n in c.split("+")} if self._probe else set()
        hits = [n for n, t in list(self.press_t.items()) if t > self._capture_t and n in macros.TRIGGERS]
        hit = self._probed() or (max(hits, key=self.press_t.get) if hits else None)
        if hit in probe_keys and not settle:        # the other half of a combo may still be on its way
            return self.after(100, lambda: self._capture_poll(left, True))
        if hit is None and left > 0:
            return self.after(100, lambda: self._capture_poll(left - 1))
        self._capturing = False
        self.capture_btn.set(text=_("Pressionar botão"))
        probed = bool(self._probe)
        self.end_probe()                            # first: its status line must not hide the result
        if hit:
            self.mv["trigger"].set(hit)
            self.set_status("")
            self.flash_done(self.capture_btn, f"✓ {DISPLAY.get(hit, hit)}", _("Pressionar botão"))
            self.flash_done(self.trigger_select)
        elif probed:
            self.set_status(_("Nenhum botão apertado."), True)
        else:
            self.set_status(_("Nenhum botão apertado. PR, PL, L4 e R4 só são reconhecidos com um perfil custom ativo "
                              "no controle (LED do perfil aceso); ou escolha-os na lista."), True)

    def end_probe(self):
        """Put the real mapping back after a probe (waits for a running job; never skipped)."""
        if not self._probe:
            return
        if self.busy:
            return self.after(200, self.end_probe)
        probe, real = self._probe, config.encode(copy.deepcopy(self.doc), self.base)[0]

        def done(_r):
            self._probe, self.base = None, real
        self.run(_("Restaurando os botões do perfil…"), lambda dev: write_span(dev, probe, real), done)

    def capture_step(self):
        """Wait up to 5 s for buttons held on the controller: once all are let go, they are the step's buttons."""
        if self.macro_data is None or self._step_cap:
            return
        self._step_cap = {"t": time.time(), "got": set()}
        self.step_cap_btn.set(text=_("Aperte no controle…"))
        self.pulse_while(self.step_cap_btn, lambda: self._step_cap is not None)
        self._step_cap_poll(50)

    def _step_cap_poll(self, left):
        cap = self._step_cap
        down = {b for b in list(self.pad_down) if b in STEP_BUTTONS}
        cap["got"] |= down | {n for n, t in list(self.press_t.items()) if t > cap["t"] and n in STEP_BUTTONS}
        if (not cap["got"] or down) and left > 0:
            return self.after(100, lambda: self._step_cap_poll(left - 1))
        self._step_cap = None
        self.step_cap_btn.set(text=_("Pressionar botões"))
        if cap["got"]:
            got = [b for b in STEP_BUTTONS if b in cap["got"]]
            self.record_step(got)
            self.set_status("")
            self.flash_done(self.step_cap_btn, ("✓ " + "+".join(got))[:18], _("Pressionar botões"))
        else:
            self.set_status(_("Nenhum botão apertado."), True)

    def pulse_while(self, pill, waiting, frame=0):
        """An accent border around ``pill`` from the click on, while ``waiting()``: it flares and fades every 720 ms."""
        pill.ring = 1 - (frame % 12) / 12 if waiting() else 0
        pill.draw()
        if pill.ring:
            self.after(60, lambda: self.pulse_while(pill, waiting, frame + 1))

    def flash_done(self, pill, text=None, rest=None, frame=0):
        """A capture took: ``pill`` goes green (showing ``text``), then fades back to normal (and to ``rest``)."""
        hold, fade = 12, 8                                  # frames of 60 ms
        if frame >= hold + fade:
            return pill.set(fill=TILE_HI, fg=FG, text=rest)
        k = max(frame - hold, 0) / fade
        pill.set(fill=mix(theme.ACCENT, TILE_HI, k), fg=BG if k < .5 else FG, text=text if k < .5 else rest)
        self.after(60, lambda: self.flash_done(pill, text, rest, frame + 1))

    def watch_macros(self, now):
        """Spot a macro of the active profile playing (its extra sends nothing of its own): the buttons of its
        :func:`signature` step go down together and up after that step's time. Light its button meanwhile."""
        if self.macro_live_until and now > self.macro_live_until:
            self.macro_live.configure(text="")
            self.macro_live_until = 0
        if not self.macro_data or self.active_slot not in (0, 1, 2):
            return
        log = list(self.pad_log)
        for (s, i), m in self.macro_data.items():
            sig = m and m["steps"] and s == self.active_slot and signature(m)
            if not sig:
                continue
            off, holds = sig
            downs = {n: t for t, n, d in log if d and n in holds}      # the latest press and release of each
            ups = {n: t for t, n, d in log if not d and n in holds}
            if set(downs) != set(holds) or set(ups) != set(holds):
                continue
            t0 = min(downs.values())
            if (t0 <= self._macro_seen or max(downs.values()) - t0 > .03
                    or any(abs(ups[n] - downs[n] - h) > .05 for n, h in holds.items())):
                continue
            self._macro_seen = t0
            once = sum(st["ms"] for st in m["steps"]) / 1000
            end = t0 - off + once * (1 if m["cycles"] == "loop" else m["cycles"])
            self.press_t[m["trigger"]] = now
            self.lit_until[m["trigger"]] = end
            trigger = DISPLAY.get(m["trigger"], m["trigger"])
            self.macro_live.configure(text=f"▶ {_('Macro {}').format(i + 1)} · {m['name'] or trigger}  ({trigger})")
            self.macro_live_until = end + 1

    def end_probe_now(self):
        """Window closing during a probe: put the mapping back right away, on this thread."""
        if not self._probe:
            return
        real = config.encode(copy.deepcopy(self.doc), self.base)[0]
        dev = None
        try:
            dev = device.Device(stay=True)
            write_span(dev, self._probe, real)
        except BaseException:           # shortcut: the extras keep the probe combos until remapped on the Buttons page
            pass
        finally:
            if dev:
                dev.close()

    def select_macro(self, i):
        self.macro_idx, self.step_idx, self._step_picked = i, 0, False
        self.refresh_macros()

    def select_step(self, n):
        """A row clicked in the list: the next "Press buttons" edits that step instead of adding one."""
        self.step_idx, self._step_picked = n, True
        self.refresh_macros()

    def record_step(self, got):
        """Buttons captured from the pad: a new step after the selected one (and selected), so a sequence is
        recorded press after press; the step itself when its row was picked or the macro is a fresh empty one."""
        steps = self.edit_macro()["steps"]
        fresh = len(steps) == 1 and not steps[0]["buttons"]
        if self._step_picked or fresh or len(steps) >= macros.APP_MAX_STEPS:
            steps[self.step_idx]["buttons"] = got
        else:
            self.step_idx += 1
            steps.insert(self.step_idx, dict(ms=100, buttons=got))
        self._step_picked = False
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
