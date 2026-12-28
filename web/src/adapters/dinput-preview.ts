// Ultimate 2 em DInput sem fio (ligado com B + Home): não tem canal de config, só os reports de gamepad. Nada é enviado,
// a tela só mostra o q tá apertado, inclusive PL/PR/L4/R4.
import { IDLE, parseDinput } from '../domain/live-input'
import type { DinputState } from '../domain/live-input'
import type { InputDrain } from '../application/ports'
import { WebHidTransport } from './webhid'

export class DinputPreview implements Pick<InputDrain, 'onInput'> {
  private readonly channel: WebHidTransport
  private last: DinputState = { input: IDLE, battery: null }
  private readonly listeners = new Set<(s: DinputState) => void>()

  constructor(private readonly device: HIDDevice, private readonly hid: HID) {
    this.channel = new WebHidTransport(device)
    this.channel.onReport((r) => {
      const s = parseDinput(r)
      // report repetido não redesenha
      if (!s || JSON.stringify(s) === JSON.stringify(this.last)) return
      this.last = s
      this.listeners.forEach((cb) => cb(s))
    })
  }

  open = () => this.channel.open()
  close = () => this.channel.close()

  onState(cb: (s: DinputState) => void): () => void {
    this.listeners.add(cb)
    cb(this.last)
    return () => this.listeners.delete(cb)
  }

  onInput: InputDrain['onInput'] = (cb) => this.onState((s) => cb(s.input))

  // desligar o controle ou voltar pro XInput tira esse dispositivo do ar
  onLost(cb: () => void): () => void {
    const gone = (e: HIDConnectionEvent) => {
      if (e.device === this.device) cb()
    }
    this.hid.addEventListener('disconnect', gone)
    return () => this.hid.removeEventListener('disconnect', gone)
  }
}
