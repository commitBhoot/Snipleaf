import type { Compressed, TokenizerInfo } from './engine/types'

export type Counts = Record<string, number | null>
export interface Original { text: string; lines: number; counts: Counts }
export interface Run { original: Original; out: Compressed; counts: Counts; budget: number }

const whole = new Intl.NumberFormat('en-US')
export const num = (n: number) => whole.format(n)

/** Percent saved, never rounded up to a claim of 100% or down to 0% when there is a saving. */
export function saved(before: number, after: number): string {
  if (after >= before) return '0%'
  const p = (1 - after / before) * 100
  if (p < 1) return 'under 1%'
  if (p > 99 && after > 0) return `${Math.floor(p * 10) / 10}%`
  return `${Math.round(p)}%`
}

export const label = (t: TokenizerInfo) => `${t.name}: ${t.models}`

/** Set by the publishing workflow. Without it the page leaves out links to the code. */
const url: string = import.meta.env.VITE_REPO_URL ?? ''
export const repo = /^https:\/\/[\w./-]+$/.test(url) ? url : ''

/** Ways to reach the maker, shown in the footer. */
export const contact: [string, string][] = [['GitHub', 'https://github.com/commitBhoot'], ['LinkedIn', 'https://www.linkedin.com/in/praharsh-bhoot-58a2a3334'], ['Email', 'mailto:bhootpraharsh04@gmail.com']]
