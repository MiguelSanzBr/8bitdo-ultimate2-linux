import { describe, expect, it } from 'vitest'
import { MAX_STEPS, declaredMacros, decodeSteps, emptyMacros, encodeSteps, macroSummary, newStep, planMacros } from './macros'
import type { Macro, MacroSet } from './macros'
import { decode, encode } from './record'
import { InvariantError } from './values'
import { demoRecord } from '../adapters/demo'
import { DEFAULT_SLOT0_HEX, hex } from '../test/fixtures'

// bytes gerados pelo Python: macros.plan + config.encode sobre default_slot(blank, 0, "Demo")
const STEPS = '2800002100007f7f7f7fffff01c0010200ff7f01'
const SECTION = '1109202002ffffff' + 'ff'.repeat(32) + '030000000000ffff000000000000000000000000' +
  '004800610064006f0075' + '00'.repeat(22) + '030002000010ffff00000002ffffffff2c010000' +
  ('ff'.repeat(32) + '030000000000ffff000000000000000000000000').repeat(2)

const hadou = (): Macro => ({
  name: 'Hadou', trigger: 'P1', cycles: 'loop', interval_ms: 300,
  steps: [
    { ms: 40, buttons: ['A', 'Down'], ls: [127, 127], rs: [127, 127], trigger: 0 },
    { ms: 65535, buttons: ['LT', 'RT', 'Start'], ls: [0, 255], rs: [127, 1], trigger: 513 },
  ],
})
const one = (over: Partial<Macro> = {}): Macro => ({ name: '', trigger: 'P1', cycles: 1, interval_ms: 0, steps: [newStep()], ...over })
const set = (entries: [number, number, Macro][]): MacroSet => {
  const m = emptyMacros()
  for (const [s, i, x] of entries) (m[s] as (Macro | null)[])[i] = x
  return m
}
const doc = () => decode(demoRecord())

describe('passos', () => {
  it('mesmos bytes do Python, ida e volta', () => {
    expect(encodeSteps(hadou().steps)).toEqual(hex(STEPS))
    expect(decodeSteps(hex(STEPS))).toEqual(hadou().steps)
  })
})

describe('planMacros', () => {
  it('registro igual byte a byte ao do Python', () => {
    const base = hex(DEFAULT_SLOT0_HEX)
    const p = planMacros(decode(base), emptyMacros(), set([[0, 1, hadou()]]))
    const rec = encode(p.doc, base).record
    expect(rec.slice(500, 716)).toEqual(hex(SECTION))
    expect(rec.slice(12, 16)).toEqual(hex('24450000'))
    expect(p.jobs).toEqual([{ slot: 0, index: 1, steps: hex(STEPS), before: null, after: hadou() }])
    expect(declaredMacros(p.doc)).toEqual([{ slot: 0, index: 1, steps: 2, macro: { ...hadou(), steps: [] } }])
  })

  it('apagar zera o registro e a contagem', () => {
    const on = set([[0, 1, hadou()]])
    const p = planMacros(planMacros(doc(), emptyMacros(), on).doc, on, emptyMacros())
    expect(p.doc.slots[0].macros).toMatchObject({ flag: 'enabled', total_cnt: 0 })
    expect(p.doc.slots[0].macros.records[1]).toMatchObject({ name: '', max_steps: 0, offset: 0, key_map: '0x00000000', cycles_num: 0 })
    expect(p.jobs[0]?.steps).toHaveLength(0)
  })

  it('sem diferença não gera nada', () => {
    const m = set([[0, 0, one()]])
    expect(planMacros(doc(), m, structuredClone(m))).toEqual({ doc: doc(), jobs: [] })
    expect(planMacros(doc(), [], []).jobs).toEqual([])
  })

  it.each([
    [{ trigger: 'Home' }, /botão inválido/], [{ name: 'x'.repeat(17) }, /16/], [{ cycles: 0 }, /repetições/], [{ interval_ms: 70000 }, /intervalo/],
    [{ steps: [] }, /passos/], [{ steps: Array(MAX_STEPS + 1).fill(newStep()) }, /passos/], [{ steps: [newStep(), { ...newStep(), ms: -1 }] }, /passo 2/],
  ] as [Partial<Macro>, RegExp][])('recusa %#', (over, msg) => {
    expect(() => planMacros(doc(), emptyMacros(), set([[0, 0, one(over)]]))).toThrow(msg)
  })

  it('duas no mesmo botão, perfil vazio e outro modo são barrados', () => {
    expect(() => planMacros(doc(), emptyMacros(), set([[0, 0, one()], [0, 1, one()]]))).toThrow(/mesmo botão/)
    expect(() => planMacros(doc(), emptyMacros(), set([[1, 0, one()]]))).toThrow(/Perfil 2: crie/)
    expect(() => planMacros({ ...doc(), gamepad_mode: 0 }, emptyMacros(), set([[0, 0, one()]]))).toThrow(InvariantError)
  })
})

describe('declaredMacros', () => {
  it('ignora seção desligada, botão desconhecido e limita ao q cabe na flash', () => {
    const d = planMacros(doc(), emptyMacros(), set([[0, 0, one({ cycles: 3 })], [0, 1, one({ trigger: 'A' })]])).doc
    const [a, b] = d.slots[0].macros.records as unknown as [{ max_steps: number }, { key_map: string }]
    a.max_steps = 9999
    b.key_map = '0x00077777'
    expect(declaredMacros(d)).toMatchObject([{ index: 0, steps: 409, macro: { cycles: 3 } }])
    d.slots[0].macros.flag = 'disabled'
    expect(declaredMacros(d)).toEqual([])
  })
})

describe('macroSummary', () => {
  it('resume botão, passos e repetições', () => {
    expect(macroSummary(null)).toBe('vazia')
    expect(macroSummary(hadou())).toBe('P1: A + Down · LT + RT + Start (repete até apertar de novo)')
    expect(macroSummary(one({ steps: Array(7).fill(newStep()) }), () => 'PR')).toBe(`PR: ${Array(6).fill('pausa').join(' · ')} · … (1×)`)
  })
})
