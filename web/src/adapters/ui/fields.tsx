// Controles de formulário q mais de um painel usa.
import type { CSSProperties } from 'react'

// nome impresso no controle: P1/P2 são as borboletas de trás, P3/P4 os botões pequenos do lado do LB/RB (docs/PROTOCOL.md)
const PRINTED: Readonly<Record<string, string>> = { P1: 'PR', P2: 'PL', P3: 'L4', P4: 'R4' }
export const printed = (key: string) => PRINTED[key] ?? key

export const mark = (on: boolean) => (on ? { 'data-changed': '' } : {})

interface SliderProps {
  id: string
  label: string
  max: number
  value: number
  changed?: boolean
  onChange: (v: number) => void
}

export function Slider({ id, label, max, value, changed = false, onChange }: SliderProps) {
  const set = (e: { target: { value: string } }) => onChange(Number(e.target.value))
  return (
    <div className="slider" {...mark(changed)}>
      <label htmlFor={id}>{label}</label>
      <input id={id} type="range" min={0} max={max} value={value} onChange={set} style={{ '--p': `${(Math.min(value, max) / max) * 100}%` } as CSSProperties} />
      <input type="number" aria-label={`${label} (valor)`} min={0} max={max} value={value} onChange={set} />
    </div>
  )
}

export function Switch({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="switch">
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  )
}

// vários ligados ao mesmo tempo; devolve sempre na ordem de options
export function Chips({ label, options, value, onChange }: { label: string; options: readonly string[]; value: readonly string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="chips" role="group" aria-label={label} translate="no">
      {options.map((o) => (
        <button key={o} type="button" aria-pressed={value.includes(o)}
          onClick={() => onChange(options.filter((x) => value.includes(x) !== (x === o)))}>{o}</button>
      ))}
    </div>
  )
}
