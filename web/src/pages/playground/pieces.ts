import { engine } from '../../engine'
import type { Inspection, Piece } from '../../engine/types'

/** Keys drawn at once. The counts and both copy buttons always cover the whole text. */
export const DRAWN = 400

const MARKS: Record<string, string> = { ' ': '·', '\n': '↵', '\r': '␍', '\t': '⇥' }
const NAMES: Record<string, string> = { ' ': 'space', '\n': 'line break', '\r': 'carriage return', '\t': 'tab' }
const HIDDEN = /[\p{Cc}\p{Cf}\p{Zs}\p{Zl}\p{Zp}\uFE00-\uFE0F]/gu
const code = (c: string) => c === ' ' ? c : `U+${c.codePointAt(0)!.toString(16).toUpperCase().padStart(4, '0')}`

/** The text of a token with everything invisible made visible. Six or more of the same mark are written once with a count. */
export const mark = (text: string) => text === '' ? '▯' : text
  .replace(/([ \n\r\t])\1{5,}/g, (run, c: string) => `${MARKS[c]}×${run.length}`)
  .replace(/[ \n\r\t]/g, c => MARKS[c])
  .replace(HIDDEN, code)

/** The same for screen readers. */
const spoken = (text: string) => text === '' ? 'part of a character' : text
  .replace(/([ \n\r\t])\1*/g, (run, c: string) => ` ${run.length > 1 ? `${run.length} times ` : ''}${NAMES[c]} `)
  .replace(HIDDEN, code).replace(/ +/g, ' ').trim()

export interface Row extends Piece {
  mark: string
  say: string
  /** place among the tokens, from 1 */
  first: number
  /** place among the characters, from 1 */
  from: number
  chars: number
  bytes: number
}

const utf8 = new TextEncoder()
export const length = (text: string) => { let n = 0; for (const _ of text) n++; return n }

export function rows(pieces: Piece[]): Row[] {
  let first = 1
  let from = 1
  return pieces.map(({ text, ids }) => {
    const chars = length(text)
    const row = { text, ids, mark: mark(text), say: `Token ${first}: ${spoken(text)}, id ${ids.join(' ')}`, first, from, chars, bytes: utf8.encode(text).length }
    first += ids.length
    from += chars
    return row
  })
}

const known = new WeakMap<object, Map<string, Promise<Inspection>>>()
/** Each text is cut once per tokenizer; the answer is kept for as long as the page holds on to `source`. */
function once(source: object, text: string, id: string, limit: number) {
  let kept = known.get(source)
  if (!kept) known.set(source, kept = new Map())
  const key = `${id} ${limit}`
  let answer = kept.get(key)
  if (!answer) {
    kept.set(key, answer = engine.inspect(text, id, limit))
    answer.catch(() => kept.delete(key))
  }
  return answer
}
export const look = (source: object, text: string, id: string) => once(source, text, id, DRAWN)

/** Every token. Asked for only when something is copied, because a long text has over 100,000 of them. */
export async function everything(source: object, text: string, id: string): Promise<Piece[]> {
  const start = await look(source, text, id)
  const got = start.pieces.reduce((n, p) => n + p.ids.length, 0)
  return got >= start.total ? start.pieces : (await once(source, text, id, Infinity)).pieces
}

export const milliseconds = (ms: number) => ms < 0.1 ? 'under 0.1 ms' : `${ms < 10 ? ms.toFixed(1) : Math.round(ms).toLocaleString('en-US')} ms`
