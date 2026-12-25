import { useEffect, useRef } from 'react'
import { calm } from '../../motion'
import data from '../../data/tokenizers.json'
import { step } from './pit'
import type { Ball, Pit } from './pit'

const makers = new Map<string, string[]>()
for (const r of data.rows) {
  const maker = r.org.replace(/ \(.*/, '')
  makers.set(maker, [...makers.get(maker) ?? [], ...r.usedBy.length ? r.usedBy : [r.model]])
}
const names = [...makers]
const share = data.rows.map(r => {
  const c = Object.values(r.counts)
  return Math.round((1 - c.reduce((n, x) => n + x.after, 0) / c.reduce((n, x) => n + x.before, 0)) * 100)
})
const [low, high] = [Math.min(...share), Math.max(...share)]
/** Saving over the three samples, lowest and highest model. */
export const range = low === high ? `${low}%` : `${low} to ${high}%`

/** Bright enough for the dark name on top, in both looks. */
const COLORS = ['#ff9a6b', '#ffd45c', '#b9a4ff', '#8fd98a', '#8bbcff', '#ff9db0', '#7fdcd0']
const INK = '#161513'
const CORNER = 40

interface Line { text: string; bold: boolean }
interface Label { r: number; size: number; lines: Line[] }
const TALL = { bold: 1.5, plain: 1.24 }
/** A model's name as people say it: without its size, its training suffix or the maker's own name. The exact name is in the tooltip. */
const spoken = (model: string, maker: string) => {
  if (/^gpt-/.test(model)) return model.toUpperCase()
  const own = maker.toLowerCase().split(' ')
  const words = model.split(/[-_ ]/).filter((w, i) => !/^(a?\d+(\.\d+)?[bt]|\d+gb|it|instruct|rl|reasoning|next)$/i.test(w) && !(i === 0 && own.includes(w.toLowerCase()))).join(' ')
  return words ? words[0].toUpperCase() + words.slice(1) : model
}

const face = (bold: boolean, size: number, fonts: [string, string]) => bold ? `italic 700 ${size * 1.34}px ${fonts[0]}` : `600 ${size * .94}px ${fonts[1]}`
/** Where the middle of each line sits, measured from the middle of the ball. */
const rows = (lines: Line[], size: number) => {
  const tall = lines.map(l => size * (l.bold ? TALL.bold : TALL.plain))
  let y = -tall.reduce((n, h) => n + h, 0) / 2
  return tall.map(h => (y += h) - h / 2)
}
/** The smallest ball the name and its models fit into. */
function label(c: CanvasRenderingContext2D, fonts: [string, string], maker: string, models: string[], size: number): Label {
  const font = (bold: boolean) => face(bold, size, fonts)
  const known = models.filter(m => /^gpt-(5|oss)/.test(m)), few = known.length > 1 ? known.slice(0, 2) : models.slice(0, 2)
  const shown = models.length > 3 ? [...few.map(m => spoken(m, maker)), `+${models.length - 2} more`] : models.map(m => spoken(m, maker))
  for (let r = size * 2.9; ; r += 2) {
    const lines: Line[] = []
    const wrap = (words: string[], bold: boolean) => {
      c.font = font(bold)
      let line = ''
      for (const w of words) {
        if (line && c.measureText((line + w).trim()).width > r * 1.56) { lines.push({ text: line.trim(), bold }); line = '' }
        line += w
      }
      lines.push({ text: line.trim(), bold })
    }
    wrap(maker.split(/(?<= )/), true)
    for (const m of shown) wrap(m.split(/(?<= )/), false)
    const at = rows(lines, size)
    const fits = lines.every((l, i) => {
      c.font = font(l.bold)
      const y = Math.abs(at[i]) + size * (l.bold ? .55 : .4)
      return y < r * .9 && c.measureText(l.text).width / 2 < Math.sqrt(r * r * .81 - y * y)
    })
    if (fits || r > size * 9) return { r, size, lines }
  }
}

const sheet = (w: number, sharp: number) => {
  const el = document.createElement('canvas')
  el.width = el.height = Math.ceil(w * sharp)
  const c = el.getContext('2d')!
  c.scale(sharp, sharp)
  c.translate(w / 2, w / 2)
  return [el, c] as const
}
/** One shaded ball, lit from the top left. The light stays where it is while the name turns. */
function shade(r: number, color: string, sharp: number) {
  const [el, c] = sheet(r * 2 + 2, sharp)
  const spot = (x: number, y: number, from: number, to: number, stops: [number, string][]) => {
    const g = c.createRadialGradient(x * r, y * r, from * r, x * r, y * r, to * r)
    for (const [at, ink] of stops) g.addColorStop(at, ink)
    c.fillStyle = g
    c.fill()
  }
  c.beginPath(); c.arc(0, 0, r, 0, Math.PI * 2)
  c.fillStyle = color; c.fill()
  spot(-.3, -.38, .1, 1.42, [[0, 'rgb(255 255 255 / .5)'], [.45, 'rgb(255 255 255 / 0)'], [.68, 'rgb(40 20 60 / 0)'], [1, 'rgb(40 20 60 / .42)']])
  spot(.2, .55, .3, .9, [[0, 'rgb(255 255 255 / .16)'], [1, 'rgb(255 255 255 / 0)']])
  c.save(); c.translate(-.42 * r, -.62 * r); c.rotate(-.6); c.scale(1, .48)
  c.beginPath(); c.arc(0, 0, r * .24, 0, Math.PI * 2)
  const g = c.createRadialGradient(0, 0, 0, 0, 0, r * .24)
  g.addColorStop(0, 'rgb(255 255 255 / .9)'); g.addColorStop(1, 'rgb(255 255 255 / 0)')
  c.fillStyle = g; c.fill(); c.restore()
  return el
}
function write(l: Label, fonts: [string, string], sharp: number) {
  const [el, c] = sheet(l.r * 2 + 2, sharp)
  c.textAlign = 'center'; c.textBaseline = 'middle'
  const at = rows(l.lines, l.size)
  l.lines.forEach((line, i) => {
    c.font = face(line.bold, l.size, fonts)
    // A light edge just below makes the letters look pressed into the ball
    c.fillStyle = 'rgb(255 255 255 / .55)'; c.fillText(line.text, 0, at[i] + 1.2)
    c.fillStyle = line.bold ? INK : 'rgb(22 21 19 / .82)'; c.fillText(line.text, 0, at[i])
  })
  return el
}

interface Toy extends Ball { art: HTMLCanvasElement; name?: HTMLCanvasElement; title?: string }
interface Toys extends Pit { balls: Toy[] }

function fill(width: number, height: number, sharp: number, box: HTMLElement): Toys {
  let seed = 7
  const roll = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
  const style = getComputedStyle(box), fonts: [string, string] = [style.getPropertyValue('--display'), style.getPropertyValue('--sans')]
  const c = document.createElement('canvas').getContext('2d')!
  const size = width < 560 ? 11.5 : width < 960 ? 13 : 15, small = width < 560 ? 11 : 17
  const art = new Map<string, HTMLCanvasElement>(), balls: Toy[] = []
  const add = (r: number, color: string, row: 0 | 1, wait: number, extra: Partial<Toy> = {}) => {
    const key = `${r}${color}`
    if (!art.has(key)) art.set(key, shade(r, color, sharp))
    balls.push({ x: r + roll() * (width - 2 * r), y: -r * 1.5, vx: (roll() - .5) * 500, vy: 250, r, mass: r * r / 400, a: 0, w: (roll() - .5) * 8, named: false, row, soft: 0, toward: 0, wait, art: art.get(key)!, ...extra })
  }
  const color = (i: number) => COLORS[i % COLORS.length]
  names.forEach(([maker, models], i) => {
    const l = label(c, fonts, maker, models, size)
    add(l.r, color(i), 1, .25 + i * .13, { named: true, name: write(l, fonts, sharp), title: `${maker}: ${models.join(', ')}` })
  })
  const extra = Math.round(width / (width < 560 ? 17 : 24)), back = Math.round(width * height / (width < 560 ? 3300 : 5200))
  for (let i = 0; i < extra; i++) add(small + Math.floor(roll() * 3) * 4, color(Math.floor(roll() * 7)), 1, i * .05)
  for (let i = 0; i < back; i++) add(small * 1.35 + Math.floor(roll() * 3) * 5, color(Math.floor(roll() * 7)), 0, i * .018)
  return { width, height, corner: CORNER, balls }
}

function paint(c: CanvasRenderingContext2D, pit: Toys) {
  c.clearRect(0, 0, pit.width, pit.height)
  for (const row of [0, 1]) {
    c.globalAlpha = row ? 1 : .34
    // Soft shadows first, so none falls on a neighbour's name
    if (row) for (const b of pit.balls) if (b.row && b.wait <= 0) {
      c.fillStyle = 'rgb(20 16 40 / .13)'
      c.beginPath(); c.ellipse(b.x + b.r * .1, b.y + b.r * .16, b.r * 1.03, b.r * 1.01, 0, 0, Math.PI * 2); c.fill()
    }
    for (const b of pit.balls) {
      if (b.row !== row || b.wait > 0 || b.y < -b.r * 1.3) continue
      const w = b.r + 1
      c.save()
      c.translate(b.x, b.y)
      if (b.soft > .004) { c.rotate(b.toward); c.scale(1 - b.soft, 1 + b.soft * .7); c.rotate(-b.toward) }
      c.drawImage(b.art, -w, -w, w * 2, w * 2)
      if (b.name) { c.rotate(b.a); c.drawImage(b.name, -w, -w, w * 2, w * 2) }
      c.restore()
    }
  }
}

/** Every maker is a ball with real physics. Grab one and throw it, click to kick it, or shake them all. */
export function Models() {
  const box = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null), shake = useRef(() => {})
  useEffect(() => {
    const el = box.current!, view = canvas.current!, c = view.getContext('2d')!, still = calm()
    let pit: ReturnType<typeof fill> | null = null, frame = 0, last = 0, seen = false, quiet = 0, wait = 0, gone = false
    const run = (now: number) => {
      const dt = Math.min(1 / 40, (now - last) / 1000)
      last = now
      const speed = step(pit!, dt)
      quiet = pit!.held ? 0 : speed < 26 ? quiet + dt : Math.max(0, quiet - dt * 3)
      paint(c, pit!)
      // Everything lies still, so there is nothing left to work out
      frame = seen && quiet < 1.2 ? requestAnimationFrame(run) : 0
    }
    const wake = () => {
      quiet = 0
      if (!frame && seen && pit && !still) { last = performance.now(); frame = requestAnimationFrame(run) }
    }
    const build = () => {
      if (gone) return
      const w = el.clientWidth, h = el.clientHeight, sharp = Math.min(2, devicePixelRatio || 1), again = !!pit
      if (!w || pit && pit.width === w && pit.height === h) return
      view.width = w * sharp; view.height = h * sharp
      c.setTransform(sharp, 0, 0, sharp, 0, 0)
      pit = fill(w, h, sharp, el)
      // Without motion, or after the window changed size, show them already lying in the pit
      if (still || again) for (let i = 0; i < 520; i++) step(pit, 1 / 60)
      paint(c, pit)
      wake()
    }
    const size = new ResizeObserver(() => { clearTimeout(wait); wait = window.setTimeout(build, pit ? 160 : 0) })
    const type = getComputedStyle(el)
    Promise.all(['--display', '--sans'].map(f => document.fonts.load(`${f === '--display' ? 'italic 700' : '600'} 16px ${type.getPropertyValue(f)}`))).catch(() => {}).then(() => { if (!gone) size.observe(el) })
    const near = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake() }, { threshold: .15 })
    near.observe(el)

    const spot = (e: PointerEvent) => { const r = view.getBoundingClientRect(); return { x: e.clientX - r.x, y: e.clientY - r.y } }
    const under = (x: number, y: number) => pit?.balls.find(b => b.row === 1 && b.wait <= 0 && Math.hypot(b.x - x, b.y - y) < b.r)
    let from = { x: 0, y: 0, t: 0 }, mouse = { x: 0, y: 0, t: 0 }
    const down = (e: PointerEvent) => {
      const p = spot(e), ball = under(p.x, p.y)
      if (!ball || !pit) return
      from = { ...p, t: e.timeStamp }
      pit.held = { ball, ...p }
      view.setPointerCapture(e.pointerId)
      view.style.cursor = 'grabbing'
      wake()
    }
    const move = (e: PointerEvent) => {
      if (!pit) return
      const p = spot(e), dt = Math.max(8, e.timeStamp - mouse.t) / 1000, vx = (p.x - mouse.x) / dt, vy = (p.y - mouse.y) / dt, fresh = e.timeStamp - mouse.t < 100
      mouse = { ...p, t: e.timeStamp }
      if (pit.held) {
        const r = pit.held.ball.r
        pit.held.x = Math.max(r, Math.min(pit.width - r, p.x)); pit.held.y = Math.min(pit.height - r, p.y)
        return wake()
      }
      const on = under(p.x, p.y)
      view.style.cursor = on ? 'grab' : ''
      view.title = on?.title ?? ''
      // A quick sweep of the mouse pushes the balls it passes
      const speed = Math.min(1500, Math.hypot(vx, vy))
      if (e.pointerType !== 'mouse' || !fresh || speed < 500) return
      for (const b of pit.balls) {
        const dx = b.x - p.x, dy = b.y - p.y, d = Math.hypot(dx, dy) || 1
        if (d < b.r + 26) { b.vx += (dx / d * .16 + vx / speed * .1) * speed; b.vy += (dy / d * .16 + vy / speed * .1) * speed - 40 }
      }
      wake()
    }
    const up = (e: PointerEvent) => {
      if (!pit?.held) return
      const { ball } = pit.held, p = spot(e)
      pit.held = undefined
      view.style.cursor = ''
      if (e.type === 'pointerup' && Math.hypot(p.x - from.x, p.y - from.y) < 7 && e.timeStamp - from.t < 300) {
        ball.vy = -1150; ball.vx = (ball.x - p.x) * 9; ball.w += (ball.x - p.x) * .3
      }
      wake()
    }
    shake.current = () => {
      for (const b of pit?.balls ?? []) { b.vx += (Math.random() - .5) * 1300; b.vy -= 650 + Math.random() * 900; b.w += (Math.random() - .5) * 16 }
      wake()
    }
    if (!still) {
      view.addEventListener('pointerdown', down); view.addEventListener('pointermove', move)
      view.addEventListener('pointerup', up); view.addEventListener('pointercancel', up)
    }
    return () => {
      gone = true
      cancelAnimationFrame(frame); clearTimeout(wait); size.disconnect(); near.disconnect()
      view.removeEventListener('pointerdown', down); view.removeEventListener('pointermove', move)
      view.removeEventListener('pointerup', up); view.removeEventListener('pointercancel', up)
    }
  }, [])
  return (
    <>
      <ul className="sr-only">{names.map(([maker, models]) => <li key={maker}>{maker}: {models.join(', ')}</li>)}</ul>
      <div ref={box} className="pit"><canvas ref={canvas} aria-hidden="true" /></div>
      {!calm() && <div className="pit-foot"><p>Grab a ball and throw it.</p><button type="button" onClick={() => shake.current()}>Shake the pit</button></div>}
    </>
  )
}
