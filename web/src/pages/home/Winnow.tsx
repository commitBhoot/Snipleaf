import { useLayoutEffect, useRef } from 'react'
import { num, saved } from '../../format'
import { calm } from '../../motion'
import { hero } from './hero'

const { scene } = hero
const log = hero.docs[0]
const LOOP = 11.5
/** The moment shown when nothing moves: the answer has arrived. */
const STILL = 8

interface Piece { text: string; w: number; x: number; y: number; row: number; keep: boolean; roll: number; tx: number; ty: number; order: number; inside: boolean }
interface Landed { text: string; w: number; x: number; y: number; at: number }
interface Plan { pieces: Piece[]; landed: Landed[]; left: DOMRect; right: DOMRect; width: number; height: number }

const clamp = (n: number) => Math.max(0, Math.min(1, n))
const ease = (n: number) => 1 - (1 - clamp(n)) ** 3
const glide = (n: number) => { const k = clamp(n); return k < .5 ? 4 * k ** 3 : 1 - (2 - 2 * k) ** 3 / 2 }
/** The date is the same on every line, so the picture leaves it out. */
const dateless = (t: string[]) => { const i = t.findIndex((x, n) => x.trim() === '202' && t[n + 6] === 'T'); return i < 0 ? t : [...t.slice(0, i), ...t.slice(i + 7)] }

/** Real tokens of the log on one sheet, and the real start of what is sent on the other. */
function plan(card: HTMLElement, from: HTMLElement, into: HTMLElement, c: CanvasRenderingContext2D): Plan {
  const box = card.getBoundingClientRect()
  const inside = (el: HTMLElement) => { const r = el.getBoundingClientRect(); return new DOMRect(r.x - box.x, r.y - box.y, r.width, r.height) }
  const left = inside(from), right = inside(into), step = 25
  let seed = 11
  const roll = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
  const width = (t: string) => c.measureText(t).width + 9
  const lines = Math.floor((left.height + 4) / step), answerAt = scene.rows.findIndex(r => r.sent)
  const start = Math.max(0, Math.min(scene.rows.length - lines, answerAt - Math.floor(lines / 2)))
  const pieces: Piece[] = []
  scene.rows.slice(start, start + lines).forEach((r, row) => {
    let x = left.x
    for (const raw of dateless(r.tokens)) {
      const text = raw.trim()
      if (!text) continue
      const w = width(text)
      pieces.push({ text, w, x: Math.min(x, left.right - 20), y: left.y + row * step + step / 2, row, keep: r.sent, roll: roll(), tx: 0, ty: 0, order: 0, inside: x + w <= left.right })
      x += w + 3
    }
  })
  const landed: Landed[] = [], flying = pieces.filter(p => p.keep)
  let x = right.x, y = right.y + step / 2, n = 0
  scene.sent.some((tokens, line) => {
    if (left.height < 200 && line < scene.answer) return false // a phone has room for the answer only
    const words = dateless(tokens).filter(w => w.trim())
    for (const [i, raw] of words.entries()) {
      const text = raw.trim(), w = width(text)
      if (x + w > right.right) { x = right.x + 14; y += step }
      if (y > right.bottom) return true
      const goal = line === scene.answer ? flying[i - (words.length - flying.length)] : undefined
      if (goal) { goal.tx = x; goal.ty = y; goal.order = ++n } else landed.push({ text, w, x, y, at: 4 + line * .13 + landed.length * .004 })
      x += w + 3
    }
    x = right.x; y += step + 5
    return false
  })
  return { pieces: pieces.filter(p => p.keep ? p.order : p.inside), landed, left, right, width: box.width, height: box.height }
}

interface Ink { text: string; soft: string; chaff: string; paper: string; edge: string; ours: string; ink: string; wind: string }
const inks = (el: HTMLElement): Ink => {
  const s = getComputedStyle(el), v = (n: string) => s.getPropertyValue(n).trim()
  return { text: v('--text'), soft: v('--soft'), chaff: v('--raise'), paper: v('--desk'), edge: v('--line-strong'), ours: v('--act'), ink: v('--ink'), wind: v('--c-other') }
}

/** Each token is painted once per look and then moved as a picture: far cheaper than writing hundreds of words in every frame. */
type Stamps = Map<string, HTMLCanvasElement>
function stamp(stamps: Stamps, font: string, w: number, text: string, fill: string, color: string, edge: string) {
  const key = `${text}|${w}|${fill}|${color}|${edge}`
  let art = stamps.get(key)
  if (art) return art
  art = document.createElement('canvas')
  art.width = Math.ceil((w + 4) * 2)
  art.height = 48
  const c = art.getContext('2d')!
  c.scale(2, 2)
  c.beginPath(); c.roundRect(2, 2, w, 20, 5); c.fillStyle = fill; c.fill()
  if (edge) { c.strokeStyle = edge; c.lineWidth = 1; c.stroke() }
  if (text) { c.font = font; c.textBaseline = 'middle'; c.fillStyle = color; c.fillText(text, 6.5, 12.5) }
  stamps.set(key, art)
  return art
}

function draw(c: CanvasRenderingContext2D, p: Plan, t: number, ink: Ink, stamps: Stamps) {
  c.clearRect(0, 0, p.width, p.height)
  const fade = 1 - clamp((t - (LOOP - .8)) / .6)
  const pill = (x: number, y: number, w: number, text: string, fill: string, color: string, alpha: number, turn = 0, size = 1, edge = '') => {
    if (alpha <= .01) return
    const art = stamp(stamps, c.font, w, text, fill, color, edge)
    c.globalAlpha = Math.min(1, alpha) * fade
    if (!turn && size === 1) { c.drawImage(art, x - 2, y - 12, art.width / 2, 24); c.globalAlpha = 1; return }
    c.save()
    c.translate(x + w / 2, y); c.rotate(turn); c.scale(size, size)
    c.drawImage(art, -w / 2 - 2, -12, art.width / 2, 24)
    c.restore()
    c.globalAlpha = 1
  }
  // The wind
  const blow = clamp((t - 1.9) / .3) * (1 - clamp((t - 4) / .6))
  if (blow) for (let i = 0; i < 9; i++) {
    const y = p.height * (.2 + i * .075), x = ((t * (520 + i * 43) + i * 331) % (p.width + 500)) - 380, long = 150 + (i % 3) * 70
    c.save(); c.globalAlpha = blow * .3; c.strokeStyle = ink.wind; c.lineWidth = 1.6; c.lineCap = 'round'
    c.beginPath(); c.moveTo(x, y); c.bezierCurveTo(x + long * .3, y - 16, x + long * .7, y + 16, x + long, y - 5); c.stroke(); c.restore()
  }
  for (const l of p.landed) {
    const k = ease((t - l.at) / .7)
    pill(l.x - (1 - k) * 90, l.y, l.w, l.text, ink.paper, ink.soft, k, 0, 1, ink.edge)
  }
  for (const q of p.pieces) {
    const come = ease((t - q.row * .06) / .55), y = q.y + (1 - come) * 34
    if (q.keep) {
      const k = glide((t - 3 - q.order * .035) / 1.1), hot = clamp((t - 1.3 - q.order * .015) / .3)
      if (q.inside) pill(q.x, y, q.w, '', ink.chaff, '', come * clamp(k * 3) * .6)
      const x = q.x + (q.tx - q.x) * k, up = y + (q.ty - y) * k - Math.sin(Math.PI * k) * 46
      pill(x, up, q.w, q.text, hot > .5 ? ink.ours : ink.chaff, hot > .5 ? ink.ink : ink.soft, q.inside ? come : clamp(k * 4), Math.sin(Math.PI * k) * (q.roll - .5) * .5, 1 + Math.sin(Math.PI * hot) * .09)
      continue
    }
    const u = t - 2 - (q.x - p.left.x) / p.left.width * .9 - q.roll * .55
    if (u <= 0) { pill(q.x, y, q.w, q.text, ink.chaff, ink.soft, come); continue }
    pill(q.x, y, q.w, '', ink.chaff, '', clamp(u * 2) * .45)
    pill(q.x + 60 * u + 210 * u * u, y - 40 * u + (q.roll - .5) * 190 * u + Math.sin(u * 5 + q.roll * 7) * 14 * u, q.w, q.text, ink.chaff, ink.soft, 1 - u / 1.35, (q.roll - .5) * 3.4 * u, 1 - u * .25)
  }
}

/** Shows the whole idea without words: a long log, a wind that takes away what the question does not need, and the few tokens that arrive. */
export function Winnow() {
  const card = useRef<HTMLDivElement>(null), from = useRef<HTMLDivElement>(null), into = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null), bar = useRef<HTMLElement>(null), count = useRef<HTMLElement>(null)

  useLayoutEffect(() => {
    const el = card.current!, c = canvas.current!.getContext('2d')!
    const stamps: Stamps = new Map()
    let p: Plan | null = null, ink = inks(el), frame = 0, last = 0, t = calm() ? STILL : 0, seen = false, gone = false, tick = 0
    const show = () => {
      if (!p) return
      draw(c, p, t, ink, stamps)
      const k = t > LOOP - .5 ? 0 : glide((t - 2.1) / 2.4), now = log.before + (log.after - log.before) * k
      bar.current!.style.transform = `scaleX(${now / log.before})`
      count.current!.textContent = num(Math.round(now))
      el.dataset.step = t > 4.6 && t < LOOP - .8 ? 'done' : t > 1.2 ? 'blow' : 'start'
    }
    const fit = () => {
      if (gone) return
      const box = el.getBoundingClientRect(), sharp = Math.min(2, devicePixelRatio || 1)
      canvas.current!.width = Math.round(box.width * sharp)
      canvas.current!.height = Math.round(box.height * sharp)
      c.setTransform(sharp, 0, 0, sharp, 0, 0)
      c.font = `500 12px ${getComputedStyle(from.current!).fontFamily}`
      c.textBaseline = 'middle'
      stamps.clear()
      p = plan(el, from.current!, into.current!, c)
      show()
    }
    const step = (now: number) => {
      const dt = Math.min(.05, (now - last) / 1000)
      last = now
      t = (t + dt) % LOOP
      if (tick++ % 20 === 0) ink = inks(el)
      show()
      frame = seen ? requestAnimationFrame(step) : 0
    }
    const size = new ResizeObserver(fit)
    size.observe(el)
    document.fonts.ready.then(fit)
    const look = new MutationObserver(() => { ink = inks(el); show() })
    look.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    const near = new IntersectionObserver(([e]) => {
      seen = e.isIntersecting
      if (seen && !frame && !calm()) { last = performance.now(); frame = requestAnimationFrame(step) }
    }, { threshold: .1 })
    near.observe(el)
    return () => { gone = true; cancelAnimationFrame(frame); size.disconnect(); look.disconnect(); near.disconnect() }
  }, [])

  return (
    <div ref={card} className="winnow" data-step="start">
      <p className="sr-only">{log.question} The log has {num(log.before)} tokens. Snipleaf removes the lines the question does not need. The model gets {num(log.after)} tokens, among them the line that answers: {scene.rows.find(r => r.sent)!.tokens.join('').trim()}</p>
      <p className="winnow-ask" aria-hidden="true">{log.question}</p>
      <div className="winnow-sheets" aria-hidden="true">
        <div className="winnow-sheet"><p>Your log</p><div ref={from} /></div>
        <div className="winnow-sheet winnow-out"><p>What the model reads <span>Answer kept</span></p><div ref={into} /></div>
      </div>
      <div className="winnow-foot" aria-hidden="true">
        <p className="num"><b ref={count}>{num(log.before)}</b> tokens</p>
        <div className="winnow-bar"><i ref={bar} /></div>
        <p className="winnow-less">{saved(log.before, log.after)} less</p>
      </div>
      <canvas ref={canvas} aria-hidden="true" />
    </div>
  )
}
