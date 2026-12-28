import { describe, expect, it, vi } from 'vitest'
import { DinputPreview } from './dinput-preview'
import { IDLE } from '../domain/live-input'
import type { LiveInput } from '../domain/live-input'

function setup() {
  const device = Object.assign(new EventTarget(), {
    opened: false, vendorId: 0x2dc8, productId: 0x6012, collections: [{ usagePage: 1, usage: 5 }],
    open: async () => void (device.opened = true), close: async () => void (device.opened = false), sendReport: vi.fn(),
  })
  const hid = new EventTarget()
  const push = (bytes: number[]) => device.dispatchEvent(Object.assign(new Event('inputreport'), { reportId: 1, data: new DataView(Uint8Array.from(bytes).buffer) }))
  const unplug = (d: unknown) => hid.dispatchEvent(Object.assign(new Event('disconnect'), { device: d }))
  return { device, push, unplug, preview: new DinputPreview(device as unknown as HIDDevice, hid as unknown as HID) }
}
const report = (buttons = 0) => [0x0f, 127, 127, 127, 127, 0, 0, buttons, 0, 0, 0]

describe('DinputPreview', () => {
  it('lê os reports sem mandar nada, e só avisa quando muda', async () => {
    const { device, push, preview } = setup()
    const seen: LiveInput[] = []
    await preview.open()
    const off = preview.onInput((i) => seen.push(i))
    push(report(4))
    push(report(4))
    push([1, 2])
    off()
    push(report())
    expect(seen).toEqual([IDLE, { ...IDLE, pressed: ['P1'] }])
    await preview.close()
    expect(device.opened).toBe(false)
    expect(device.sendReport).not.toHaveBeenCalled()
  })

  it('avisa quando esse dispositivo some', () => {
    const { device, unplug, preview } = setup()
    const lost = vi.fn()
    const off = preview.onLost(lost)
    unplug({})
    expect(lost).not.toHaveBeenCalled()
    unplug(device)
    off()
    unplug(device)
    expect(lost).toHaveBeenCalledTimes(1)
  })
})
