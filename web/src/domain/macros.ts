// Porta do ultimate2/macros.py. O registro guarda nome, botão, repetições e quantos passos; os passos em si ficam na
// flash, fora do registro, 10 bytes cada (record_content_t, docs/PROTOCOL.md).
import { MACRO_AREA } from './packet'
import { COMBO_KEYS, KEYCODES } from './record'
import type { ConfigDoc, MacroRecord } from './types'
import { InvariantError, profileLabel } from './values'
import type { ProfileIndex } from './values'

export const STEP_SIZE = 10
// o app nunca grava mais q isso
export const MAX_STEPS = 200
const LOOP = 0xffffffff
const XINPUT = 3

export type Point = readonly [x: number, y: number]

export interface MacroStep {
  ms: number
  // LT e RT entram como botão (apertado até o fim), como o app grava
  buttons: string[]
  // 0 a 255, 127 é o centro
  ls: Point
  rs: Point
  // o app deixa 0; o q vier diferente volta igual
  trigger: number
}

export interface Macro {
  name: string
  trigger: string
  cycles: number | 'loop'
  interval_ms: number
  steps: MacroStep[]
}

// [perfil][macro], null = vazia
export type MacroSet = (Macro | null)[][]

export interface MacroJob {
  slot: ProfileIndex
  index: number
  steps: Uint8Array
  before: Macro | null
  after: Macro | null
}

// os 16 bits do campo de botões do passo são os mesmos códigos q dá pra combinar
export const STEP_BUTTONS = Object.keys(COMBO_KEYS)
export const TRIGGERS = ['P1', 'P2', 'P3', 'P4', 'P5', 'A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT', 'L3', 'R3', 'Select', 'Start',
  'Menu', 'Up', 'Down', 'Left', 'Right']
const CODES = new Map(Object.entries(KEYCODES).map(([code, name]) => [name, Number(code)]))

export const newStep = (): MacroStep => ({ ms: 100, buttons: [], ls: [127, 127], rs: [127, 127], trigger: 0 })

// Bluetooth (Android) ignora perfil custom e guarda o pareamento na área de macro; no Switch a escrita corrompe a do XInput
export const macrosSupported = (doc: ConfigDoc) => doc.gamepad_mode === XINPUT

export function decodeSteps(data: Uint8Array): MacroStep[] {
  const v = new DataView(data.buffer, data.byteOffset, data.byteLength)
  return Array.from({ length: Math.floor(data.length / STEP_SIZE) }, (_, i) => {
    const o = i * STEP_SIZE
    const keys = v.getUint16(o + 2, true)
    return {
      ms: v.getUint16(o, true),
      buttons: STEP_BUTTONS.filter((b) => keys & (COMBO_KEYS[b] as number)),
      ls: [v.getUint8(o + 6), v.getUint8(o + 7)],
      rs: [v.getUint8(o + 8), v.getUint8(o + 9)],
      trigger: v.getUint16(o + 4, true),
    }
  })
}

export function encodeSteps(steps: MacroStep[]): Uint8Array {
  const out = new Uint8Array(steps.length * STEP_SIZE)
  const v = new DataView(out.buffer)
  steps.forEach((s, i) => {
    const o = i * STEP_SIZE
    v.setUint16(o, s.ms, true)
    v.setUint16(o + 2, s.buttons.reduce((a, b) => a | (COMBO_KEYS[b] as number), 0), true)
    v.setUint16(o + 4, s.trigger, true)
    out.set([...s.ls, ...s.rs], o + 6)
  })
  return out
}

const triggerOf = (r: MacroRecord) => KEYCODES[Number(r.key_map)] ?? ''
const live = (r: MacroRecord) => TRIGGERS.includes(triggerOf(r)) && r.max_steps > 0

// macros q o registro declara, como o readMacro do app: ligadas no perfil, com botão e com passos
export function declaredMacros(doc: ConfigDoc): { slot: number; index: number; steps: number; macro: Macro }[] {
  return doc.slots.flatMap(({ macros }, slot) => (macros.flag !== 'enabled' ? [] : macros.records.flatMap((r, index) => (live(r)
    ? [{
        slot, index, steps: Math.min(r.max_steps, Math.floor(MACRO_AREA / STEP_SIZE)),
        macro: { name: r.name, trigger: triggerOf(r), cycles: r.cycles_num === LOOP ? 'loop' as const : r.cycles_num, interval_ms: r.interval_ms, steps: [] },
      }]
    : []))))
}

export const emptyMacros = (): MacroSet => Array.from({ length: 3 }, () => Array<Macro | null>(4).fill(null))

const int = (v: number, min: number, max: number) => Number.isInteger(v) && v >= min && v <= max

function problem(m: Macro): string | null {
  if (!TRIGGERS.includes(m.trigger)) return 'botão inválido'
  if (m.name.length > 16) return 'o nome vai até 16 caracteres'
  if (m.cycles !== 'loop' && !int(m.cycles, 1, LOOP - 1)) return 'repetições a partir de 1'
  if (!int(m.interval_ms, 0, 0xffff)) return 'o intervalo vai de 0 a 65535 ms'
  if (!int(m.steps.length, 1, MAX_STEPS)) return `de 1 a ${MAX_STEPS} passos`
  const bad = m.steps.findIndex((s) => !int(s.ms, 0, 0xffff))
  return bad < 0 ? null : `a duração do passo ${bad + 1} vai de 0 a 65535 ms`
}

// Põe em doc (cópia) os registros das macros q mudaram e devolve os passos a gravar. Estoura no q o controle não toca.
export function planMacros(doc: ConfigDoc, before: MacroSet, after: MacroSet): { doc: ConfigDoc; jobs: MacroJob[] } {
  const out = structuredClone(doc)
  const jobs: MacroJob[] = []
  out.slots.forEach((slot, n) => {
    const s = n as ProfileIndex
    const first = jobs.length
    slot.macros.records.forEach((r, i) => {
      const was = before[s]?.[i] ?? null
      const m = after[s]?.[i] ?? null
      if (JSON.stringify(was) === JSON.stringify(m)) return
      const bad = m && problem(m)
      if (bad) throw new InvariantError(`${profileLabel(s)}, macro ${i + 1}: ${bad}`)
      Object.assign(r, {
        gamepad_mode: doc.gamepad_mode, special_flag: 0, name: m?.name ?? '', max_steps: m?.steps.length ?? 0, offset: m ? i * MACRO_AREA : 0,
        key_map: '0x' + (CODES.get(m?.trigger ?? 'None') as number).toString(16).padStart(8, '0'),
        cycles_num: m?.cycles === 'loop' ? LOOP : m?.cycles ?? 0, interval_ms: m?.interval_ms ?? 0,
      })
      jobs.push({ slot: s, index: i, steps: encodeSteps(m?.steps ?? []), before: was, after: m })
    })
    if (jobs.length === first) return
    if (!macrosSupported(doc)) throw new InvariantError('Macros só dá pra gravar com o controle em XInput.')
    if (slot.flag !== 'enabled') throw new InvariantError(`${profileLabel(s)}: crie o perfil antes de gravar macros nele`)
    slot.macros.flag = 'enabled'
    const used = slot.macros.records.flatMap((r, i) => (live(r) ? [{ i, key: r.key_map }] : []))
    if (new Set(used.map((u) => u.key)).size !== used.length) throw new InvariantError(`${profileLabel(s)}: duas macros no mesmo botão, escolha outro pra uma delas`)
    // o firmware só toca as macros 0 a total_cnt - 1
    slot.macros.total_cnt = (used.at(-1)?.i ?? -1) + 1
  })
  return { doc: out, jobs }
}

export function macroSummary(m: Macro | null, display: (key: string) => string = (k) => k): string {
  if (!m) return 'vazia'
  const steps = m.steps.map((s) => s.buttons.join(' + ') || 'pausa')
  const what = steps.slice(0, 6).join(' · ') + (steps.length > 6 ? ' · …' : '')
  return `${display(m.trigger)}: ${what} (${m.cycles === 'loop' ? 'repete até apertar de novo' : `${m.cycles}×`})`
}
