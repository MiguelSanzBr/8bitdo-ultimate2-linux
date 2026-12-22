// Estado da tela. Edição fica só aqui (staged) até a confirmação; o controle só vê o plano confirmado.
import type { Plan, Snapshot } from '../../application/config-session'
import type { ConfigRecord } from '../../domain/config-record'
import { emptyMacros } from '../../domain/macros'
import type { Macro, MacroSet } from '../../domain/macros'
import { defaultSlot } from '../../domain/record'
import type { ConfigDoc } from '../../domain/types'
import { profileLabel } from '../../domain/values'
import type { ProfileIndex } from '../../domain/values'

export interface Status {
  tone: 'info' | 'ok' | 'error'
  text: string
}

export interface State {
  phase: 'idle' | 'busy' | 'ready' | 'review'
  demo: boolean
  snap: Snapshot | null
  doc: ConfigDoc | null
  // como vieram do controle e com as edições; null até ler
  macrosRead: MacroSet | null
  macros: MacroSet | null
  theme: number | null
  profile: ProfileIndex
  plan: Plan | null
  status: Status | null
}

export type Action =
  | { type: 'busy'; text: string }
  | { type: 'loaded'; snap: Snapshot; demo: boolean; text: string }
  | { type: 'failed'; text: string }
  | { type: 'disconnected' }
  | { type: 'profile'; index: ProfileIndex }
  | { type: 'edit'; fn: (doc: ConfigDoc) => void }
  | { type: 'create' }
  | { type: 'macrosLoaded'; macros: MacroSet }
  | { type: 'macro'; index: number; macro: Macro | null }
  | { type: 'preview' }
  | { type: 'theme'; theme: number }
  | { type: 'discard' }
  | { type: 'review'; plan: Plan }
  | { type: 'cancel' }
  | { type: 'written'; record: ConfigRecord; theme: number | null }

export const initial: State = { phase: 'idle', demo: false, snap: null, doc: null, macrosRead: null, macros: null, theme: null, profile: 0, plan: null, status: null }

const NO_MACROS = emptyMacros()

export function reducer(s: State, a: Action): State {
  switch (a.type) {
    case 'busy':
      return { ...s, phase: 'busy', status: { tone: 'info', text: a.text } }
    case 'loaded':
      return { ...s, phase: 'ready', demo: a.demo, snap: a.snap, doc: a.snap.record.toDoc(), macrosRead: null, macros: null, theme: a.snap.theme, plan: null, status: { tone: 'ok', text: a.text } }
    case 'failed':
      return { ...s, phase: s.snap ? 'ready' : 'idle', plan: null, status: { tone: 'error', text: a.text } }
    case 'disconnected':
      return { ...initial, status: { tone: 'info', text: 'Desconectado.' } }
    case 'profile':
      return { ...s, profile: a.index }
    case 'edit': {
      if (!s.doc) return s
      // cópia nova a cada edição: o reducer continua puro (StrictMode roda duas vezes)
      const doc = structuredClone(s.doc)
      a.fn(doc)
      return { ...s, doc }
    }
    case 'create': {
      if (!s.doc) return s
      // os padrões do app zeram as macros do perfil
      return { ...s, doc: defaultSlot(s.doc, s.profile, profileLabel(s.profile)), macros: s.macros && s.macros.with(s.profile, NO_MACROS[s.profile] as (Macro | null)[]) }
    }
    case 'macrosLoaded': {
      const read = s.snap?.record.toDoc()
      // perfil recém-criado na tela já perdeu as macros antigas q ainda estão no controle
      const macros = a.macros.map((m, i) => (s.doc?.slots[i]?.flag === 'enabled' && read?.slots[i]?.flag !== 'enabled' ? NO_MACROS[i] as (Macro | null)[] : m))
      return { ...s, phase: 'ready', macrosRead: a.macros, macros, status: { tone: 'ok', text: 'Macros lidas do controle.' } }
    }
    case 'macro':
      return s.macros ? { ...s, macros: s.macros.with(s.profile, (s.macros[s.profile] as (Macro | null)[]).with(a.index, a.macro)) } : s
    case 'preview':
      return { ...initial, status: { tone: 'ok', text: 'DInput sem fio: só teste de entradas.' } }
    case 'theme':
      return { ...s, theme: a.theme }
    case 'discard':
      return s.snap ? { ...s, doc: s.snap.record.toDoc(), macros: s.macrosRead, theme: s.snap.theme, status: { tone: 'info', text: 'Edições descartadas.' } } : s
    case 'review':
      return { ...s, phase: 'review', plan: a.plan }
    case 'cancel':
      return { ...s, phase: 'ready', plan: null }
    case 'written':
      if (!s.snap) return s
      return {
        ...s, phase: 'ready', plan: null, snap: { ...s.snap, record: a.record, theme: a.theme }, doc: a.record.toDoc(), macrosRead: s.macros, theme: a.theme,
        status: { tone: 'ok', text: 'Gravado na flash e conferido na releitura.' },
      }
  }
}
