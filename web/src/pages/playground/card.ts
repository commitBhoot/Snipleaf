import { num, saved } from '../../format'

/** Draws only numbers, the kept picture and the tokenizer's name, in the look the page has now. Takes no visitor text, so none can end up in the image. */
export async function saveCard(before: number, after: number, kept: number[], tokenizer: string) {
  const css = getComputedStyle(document.documentElement)
  const value = (name: string) => css.getPropertyValue(name).trim()
  const [display, sans] = [value('--display'), value('--sans')]
  await Promise.all([document.fonts.load(`italic 700 38px ${display}`), document.fonts.load(`400 28px ${sans}`), document.fonts.load(`800 92px ${sans}`)])
  const canvas = document.createElement('canvas')
  canvas.width = 1200
  canvas.height = 630
  const c = canvas.getContext('2d')
  if (!c) throw new Error('no canvas')
  const write = (text: string, x: number, y: number, font: string, ink = '--text') => {
    c.font = font
    c.fillStyle = value(ink)
    c.fillText(text, x, y)
  }
  const box = (x: number, y: number, w: number, h: number, color: string) => { c.fillStyle = value(color); c.fillRect(x, y, w, h) }
  box(0, 0, 1200, 630, '--desk')
  write('Snipleaf', 64, 92, `italic 700 38px ${display}`)
  write(after < before ? `${saved(before, after)} fewer tokens` : 'No tokens saved', 60, 214, `800 92px ${sans}`)

  const top = Math.max(before, after, 1)
  const bar = (name: string, n: number, y: number, color: string) => {
    write(name, 64, y + 25, `400 28px ${sans}`, '--soft')
    const w = Math.max(4, n / top * 740)
    box(180, y, w, 34, color)
    write(num(n), 180 + w + 16, y + 26, `600 30px ${sans}`)
  }
  bar('Before', before, 276, '--c-other')
  bar('Sent', after, 326, '--c-ours')

  const step = 1072 / kept.length
  kept.forEach((k, i) => {
    box(64 + i * step, 412, step - 2, 96, '--cut-side')
    const h = k > 0 ? Math.max(k, 0.08) * 96 : 0
    box(64 + i * step, 508 - h, step - 2, h, '--c-ours')
  })
  write(`Orange is the part of the text that is sent. Counted with ${tokenizer}.`, 64, 562, `400 28px ${sans}`, '--soft')

  const blob = await new Promise<Blob | null>(done => canvas.toBlob(done, 'image/png'))
  if (!blob) throw new Error('no image')
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'token-savings.png'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
