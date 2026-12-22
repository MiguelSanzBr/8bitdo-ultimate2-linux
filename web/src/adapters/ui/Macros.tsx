// As quatro macros do perfil: botão q dispara, repetições e passos. Staged como o resto; a gravação sai na mesma revisão.
import { useState } from 'react'
import type { Dispatch } from 'react'
import { MAX_STEPS, STEP_BUTTONS, TRIGGERS, macroSummary, macrosSupported, newStep } from '../../domain/macros'
import type { Macro, MacroSet, MacroStep } from '../../domain/macros'
import type { ConfigDoc } from '../../domain/types'
import { Chips, Slider, mark, printed } from './fields'
import type { Action, State } from './state'

const CYCLES = [1, 2, 3, 4, 5, 10, 20]
const centred = (s: MacroStep) => [...s.ls, ...s.rs].every((v) => v === 127)

interface Props {
  state: State
  dispatch: Dispatch<Action>
  onRead: () => void
}

export function Macros({ state, dispatch, onRead }: Props) {
  const [index, setIndex] = useState(0)
  const [picked, setPicked] = useState(0)
  if (!macrosSupported(state.doc as ConfigDoc)) {
    return <p className="hint">As macros só podem ser editadas no modo XInput: desligue o controle e ligue só com Home.</p>
  }
  if (!state.macros) {
    return (
      <div className="empty">
        <p>As macros ainda não foram lidas do controle.</p>
        <button type="button" className="primary" disabled={state.phase === 'busy'} onClick={onRead}>Ler macros</button>
      </div>
    )
  }
  const list = state.macros[state.profile] as (Macro | null)[]
  const read = (state.macrosRead as MacroSet)[state.profile] as (Macro | null)[]
  const macro = list[index] ?? null
  const set = (m: Macro | null) => dispatch({ type: 'macro', index, macro: m })
  const go = (i: number) => {
    setIndex(i)
    setPicked(0)
  }
  const create = () => {
    const used = list.map((m) => m?.trigger)
    set({ name: '', trigger: TRIGGERS.find((t) => !used.includes(t)) as string, cycles: 1, interval_ms: 0, steps: [newStep()] })
    setPicked(0)
  }

  return (
    <>
      <div className="macro-tabs" role="group" aria-label="Macros do perfil">
        {list.map((m, i) => (
          <button key={i} type="button" aria-pressed={i === index} onClick={() => go(i)}>
            <span {...mark(JSON.stringify(m) !== JSON.stringify(read[i]))}>{`Macro ${i + 1}`}</span>{' '}
            <small>{m ? m.name || printed(m.trigger) : 'vazia'}</small>
          </button>
        ))}
      </div>
      {macro ? <Form key={index} macro={macro} set={set} step={Math.min(picked, macro.steps.length - 1)} pick={setPicked} /> : (
        <div className="empty">
          <p>Esta macro está vazia.</p>
          <button type="button" className="primary" onClick={create}>Criar macro</button>
        </div>
      )}
      <p className="hint">A macro toca quando o perfil está ativo no controle e você aperta o botão escolhido.</p>
    </>
  )
}

function Form({ macro, set, step, pick }: { macro: Macro; set: (m: Macro | null) => void; step: number; pick: (n: number) => void }) {
  const { steps } = macro
  const cur = steps[step] as MacroStep
  const full = steps.length >= MAX_STEPS
  const patch = (p: Partial<Macro>) => set({ ...macro, ...p })
  const edit = (p: Partial<MacroStep>) => patch({ steps: steps.with(step, { ...cur, ...p }) })
  const insert = (s: MacroStep) => {
    patch({ steps: steps.toSpliced(step + 1, 0, s) })
    pick(step + 1)
  }
  const move = (d: number) => {
    patch({ steps: steps.with(step, steps[step + d] as MacroStep).with(step + d, cur) })
    pick(step + d)
  }
  const cycles = macro.cycles === 'loop' || CYCLES.includes(macro.cycles) ? CYCLES : [...CYCLES, macro.cycles]
  return (
    <div className="cards">
      <section className="card" aria-labelledby="macro-title">
        <h3 id="macro-title">Macro</h3>
        <p className="macro-summary" translate="no">{macroSummary(macro, printed)}</p>
        <label htmlFor="macro-name">Nome</label>
        <input id="macro-name" className="text" autoComplete="off" spellCheck={false} maxLength={16} value={macro.name} onChange={(e) => patch({ name: e.target.value })} />
        <label htmlFor="macro-trigger">Disparar com o botão</label>
        <select id="macro-trigger" translate="no" value={macro.trigger} onChange={(e) => patch({ trigger: e.target.value })}>
          {TRIGGERS.map((t) => <option key={t} value={t}>{printed(t)}</option>)}
        </select>
        <label htmlFor="macro-cycles">Repetições</label>
        <select id="macro-cycles" value={macro.cycles} onChange={(e) => patch({ cycles: e.target.value === 'loop' ? 'loop' : Number(e.target.value) })}>
          {cycles.map((n) => <option key={n} value={n}>{`${n}×`}</option>)}
          <option value="loop">Até apertar de novo</option>
        </select>
        <Slider id="macro-interval" label="Intervalo entre repetições (ms)" max={1000} value={macro.interval_ms} onChange={(v) => patch({ interval_ms: v })} />
        <button type="button" onClick={() => set(null)}>Apagar macro</button>
      </section>
      <section className="card" aria-labelledby="steps-title">
        <h3 id="steps-title">Passos</h3>
        <ol className="steps">
          {steps.map((s, i) => (
            <li key={i}>
              <button type="button" aria-pressed={i === step} onClick={() => pick(i)}>
                <span>{`${i + 1}. ${s.buttons.join(' + ') || 'pausa'}`}</span>{' '}<small>{`${s.ms} ms`}</small>
              </button>
            </li>
          ))}
        </ol>
        <div className="step-actions">
          <button type="button" disabled={full} onClick={() => insert(newStep())}>+ Passo</button>
          <button type="button" disabled={full} onClick={() => insert(cur)}>Duplicar</button>
          <button type="button" disabled={steps.length === 1} onClick={() => patch({ steps: steps.toSpliced(step, 1) })}>Remover</button>
          <button type="button" aria-label="Subir passo" disabled={step === 0} onClick={() => move(-1)}>↑</button>
          <button type="button" aria-label="Descer passo" disabled={step === steps.length - 1} onClick={() => move(1)}>↓</button>
        </div>
        <Slider id="step-ms" label="Duração do passo (ms)" max={2000} value={cur.ms} onChange={(ms) => edit({ ms })} />
        <p className="hint">Botões apertados neste passo:</p>
        <Chips label="Botões do passo" options={STEP_BUTTONS} value={cur.buttons} onChange={(buttons) => edit({ buttons })} />
        {!centred(cur) && <p className="hint">Este passo também mexe os analógicos; isso fica como está.</p>}
      </section>
    </div>
  )
}
