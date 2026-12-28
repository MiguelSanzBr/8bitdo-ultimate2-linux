// O q o controle tá apertando agora, pro desenho acender. No XInput vem do Gamepad API no layout "standard" do W3C, q é por
// posição (0 = botão de baixo), igual o desenho, então vale pro XInput e pro Switch sem tabela por gamepad_mode.
import type { BUTTONS } from './record'

export type LivePart = Extract<(typeof BUTTONS)[number], 'A' | 'B' | 'X' | 'Y' | 'LB' | 'RB' | 'Select' | 'Start' | 'L3' | 'R3' | 'Up' | 'Down' | 'Left' | 'Right' | 'Home' | 'P1' | 'P2' | 'P3' | 'P4'>
export type Stick = readonly [x: number, y: number]

export interface LiveInput {
  pressed: readonly LivePart[]
  // 0 a 1
  lt: number
  rt: number
  // -1 a 1, y pra baixo
  left: Stick
  right: Stick
}

// o mesmo formato do Gamepad do navegador, sem depender do DOM
export interface PadReading {
  readonly id: string
  readonly mapping: string
  readonly buttons: readonly { readonly pressed: boolean; readonly value: number }[]
  readonly axes: readonly number[]
}

export const IDLE: LiveInput = { pressed: [], lt: 0, rt: 0, left: [0, 0], right: [0, 0] }

// PL/PR e L4/R4 não aparecem no Gamepad API, só no report do DInput
const STANDARD: readonly (LivePart | null)[] = ['A', 'B', 'X', 'Y', 'LB', 'RB', null, null, 'Select', 'Start', 'L3', 'R3', 'Up', 'Down', 'Left', 'Right', 'Home']
// analógico parado nunca volta pro zero exato
const DEAD = 0.12

const round = (v: number) => Math.round(v * 100) / 100
const axis = (v = 0) => (Math.abs(v) < DEAD ? 0 : round(v))
const trigger = (b?: PadReading['buttons'][number]) => (b ? round(b.value || (b.pressed ? 1 : 0)) : 0)

export function readPad(pad: PadReading | null): LiveInput {
  // sem o standard os índices dependem do driver, melhor não acender nada q acender o botão errado
  if (pad?.mapping !== 'standard') return IDLE
  const { buttons: b, axes: a } = pad
  return {
    pressed: STANDARD.filter((p, i): p is LivePart => p !== null && !!b[i]?.pressed),
    lt: trigger(b[6]),
    rt: trigger(b[7]),
    left: [axis(a[0]), axis(a[1])],
    right: [axis(a[2]), axis(a[3])],
  }
}

export function pickPad(pads: readonly (PadReading | null)[]): PadReading | null {
  const on = pads.filter((p): p is PadReading => p !== null)
  return on.find((p) => /2dc8/i.test(p.id)) ?? on[0] ?? null
}

// Report do 2dc8:6012 em DInput sem fio, com o id na frente (12 ou 34 bytes, layout do SDL_hidapi_8bitdo.c). Só aqui
// PL/PR/L4/R4 aparecem como botões próprios. Porta do protocol.parse_dinput.
const DINPUT: readonly (readonly (LivePart | null)[])[] = [
  ['A', 'B', 'P1', 'X', 'Y', 'P2', 'LB', 'RB'], [null, null, 'Select', 'Start', 'Home', 'L3', 'R3'], ['P3', 'P4']]
const HATS: readonly (readonly LivePart[])[] = [['Up'], ['Up', 'Right'], ['Right'], ['Right', 'Down'], ['Down'], ['Down', 'Left'], ['Left'], ['Left', 'Up']]

export interface DinputState { input: LiveInput; battery: number | null }

export function parseDinput(r: Uint8Array): DinputState | null {
  if ((r.length !== 12 && r.length !== 34) || ![1, 3, 4].includes(r[0] as number)) return null
  const at = (i: number) => r[i] as number
  // o centro é 0x7f, não 0x80
  const stick = (i: number) => axis((at(i) - 127) / (at(i) < 127 ? 127 : 128))
  const battery = r.length === 34 ? at(14) & 0x7f : 101
  return {
    input: {
      pressed: [...DINPUT.flatMap((names, i) => names.filter((n, bit): n is LivePart => n !== null && !!(at(8 + i) & (1 << bit)))), ...(HATS[at(1) & 0xf] ?? [])],
      lt: round(at(7) / 255),
      rt: round(at(6) / 255),
      left: [stick(2), stick(3)],
      right: [stick(4), stick(5)],
    },
    battery: battery <= 100 ? battery : null,
  }
}
