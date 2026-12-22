// Casos de uso da sessão de config, o fluxo do `u2ctl apply`: liga o dreno, lê primeiro, planeja,
// só grava plano confirmado e validado, manda commit pra flash e relê pra conferir.
import { ConfigRecord } from '../domain/config-record'
import type { ControllerInfo } from '../domain/packet'
import { STEP_SIZE, declaredMacros, decodeSteps, emptyMacros, macrosSupported, planMacros } from '../domain/macros'
import type { MacroJob, MacroSet } from '../domain/macros'
import type { ConfigDoc } from '../domain/types'
import { InvariantError, ledTheme } from '../domain/values'
import { ControllerLink, NoAnswerError } from './link'
import type { LinkOpts } from './link'
import type { InputDrain, ReportChannel } from './ports'
import type { LiveInput } from '../domain/live-input'

export class VerifyError extends Error {
  name = 'VerifyError'
}

export interface Snapshot {
  info: ControllerInfo
  record: ConfigRecord
  theme: number | null
}

export interface Plan {
  base: ConfigRecord
  next: ConfigRecord
  changed: string[]
  // null = tema não muda
  theme: number | null
  // passos a gravar; os campos delas no registro já estão no next, fora do changed
  macros: MacroJob[]
}

declare const confirmedBrand: unique symbol
export type ConfirmedPlan = Plan & { readonly [confirmedBrand]: true }

export class ConfigSession {
  private readonly link: ControllerLink
  // plano só vale uma vez e só se passou pelo confirm()
  private readonly confirmed = new WeakSet<Plan>()

  constructor(private readonly channel: ReportChannel, private readonly drain: InputDrain, opts: Partial<LinkOpts> = {}) {
    this.link = new ControllerLink(channel, opts)
  }

  async connect(): Promise<Snapshot> {
    // dreno antes do primeiro pedido: sem ele o firmware não atende o canal de config
    this.drain.start()
    try {
      await this.channel.open()
      return await this.readConfig()
    } catch (e) {
      await this.disconnect()
      throw e
    }
  }

  async disconnect(): Promise<void> {
    this.drain.stop()
    await this.channel.close()
  }

  onInput(cb: (input: LiveInput) => void): () => void {
    return this.drain.onInput(cb)
  }

  async readConfig(): Promise<Snapshot> {
    const info = await this.link.info()
    if (!info) throw new NoAnswerError('o controle não respondeu ao pedido de info')
    const record = ConfigRecord.fromBytes(await this.link.readConfig())
    return { info, record, theme: await this.link.getTheme() }
  }

  // cada macro q o registro declara, com os passos lidos da flash
  async readMacros(record: ConfigRecord): Promise<MacroSet> {
    const doc = record.toDoc()
    if (!macrosSupported(doc)) throw new InvariantError('Macros só dá pra ler com o controle em XInput.')
    const out = emptyMacros()
    for (const { slot, index, steps, macro } of declaredMacros(doc)) {
      const data = await this.link.readMacro(doc.gamepad_mode, slot, index, steps * STEP_SIZE)
      ;(out[slot] as MacroSet[number])[index] = { ...macro, steps: decodeSteps(data) }
    }
    return out
  }

  planChanges(base: ConfigRecord, doc: ConfigDoc, theme: number | null, nextTheme: number | null, macros?: { before: MacroSet; after: MacroSet } | null): Plan {
    const { next: plain, changed } = base.withChanges(doc)
    const m = macros ? planMacros(doc, macros.before, macros.after) : { doc, jobs: [] }
    const next = m.jobs.length ? base.withChanges(m.doc).next : plain
    const t = nextTheme === theme ? null : nextTheme
    return { base, next, changed, theme: t === null ? null : ledTheme(t), macros: m.jobs }
  }

  // chamado só pelo botão de confirmação da tela, depois de listar as mudanças
  confirm(plan: Plan): ConfirmedPlan {
    this.confirmed.add(plan)
    return plan as ConfirmedPlan
  }

  async applyChanges(plan: ConfirmedPlan): Promise<{ record: ConfigRecord; theme: number | null }> {
    if (!this.confirmed.delete(plan)) throw new Error('plano sem confirmação, nada foi gravado')
    let record = plan.base
    if (plan.changed.length || plan.macros.length) {
      plan.next.assertWritableOver(plan.base)
      await this.writeMacros(plan)
      record = await this.writeRecord(plan.next)
    }
    const theme = plan.theme === null ? await this.link.getTheme() : await this.setTheme(plan.theme)
    return { record, theme }
  }

  private async writeRecord(next: ConfigRecord): Promise<ConfigRecord> {
    await this.link.writeConfig(next.toBytes())
    const record = ConfigRecord.fromBytes(await this.link.readConfig())
    if (!record.equals(next)) throw new VerifyError('Conferência falhou: o controle devolveu outra configuração. O tema não foi mexido.')
    return record
  }

  private async writeMacros({ base, macros }: Plan): Promise<void> {
    if (!macros.length) return
    // se a gravação parar no meio, um registro antigo tocaria flash apagada (0xFF = todos os botões): esconde antes
    const doc = base.toDoc()
    for (const { slot, index } of macros) (doc.slots[slot].macros.records[index] as { max_steps: number }).max_steps = 0
    const hidden = base.withChanges(doc)
    if (hidden.changed.length) await this.writeRecord(hidden.next)
    for (const { slot, index, steps } of macros) {
      await this.link.writeMacro(doc.gamepad_mode, slot, index, steps)
      const back = await this.link.readMacro(doc.gamepad_mode, slot, index, steps.length)
      if (!back.every((b, i) => b === steps[i])) throw new VerifyError(`Conferência falhou: os passos da macro ${index + 1} voltaram diferentes. Ela fica desligada até gravar de novo.`)
    }
  }

  async setTheme(theme: number): Promise<number | null> {
    await this.link.setTheme(ledTheme(theme))
    return this.link.getTheme()
  }
}
