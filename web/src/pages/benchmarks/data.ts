import earlier from '../../../../bench/results_answers_both_1.json'
import answersRaw from '../../data/answers.json'
import benchmarks from '../../data/benchmarks.json'
import perfRaw from '../../data/perf.json'
import versus from '../../data/results.json'
import tokenizersRaw from '../../data/tokenizers.json'

export interface Spread { p50: number; min: number; max: number; runs: number }
export interface Newest {
  id: string; model: string; org: string; usedBy: string[]; open: boolean; released: string | null; url: string; vocab: number
  counts: Record<string, { before: number; after: number } | undefined>
}
interface Newer { updated: string; samples: { id: string; label: string }[]; rows: Newest[]; unavailable: string[] }

export const perf = perfRaw
export const answers = answersRaw
export const squad = benchmarks.squad
export const loghub = benchmarks.loghub
export const newest = tokenizersRaw as unknown as Newer
export { earlier, versus }

export const ours = 'var(--c-ours)', other = 'var(--c-other)', third = 'var(--c-third)', rest = 'var(--c-rest)'

export const logTotal = loghub.reduce((n, l) => ({ before: n.before + l.before, after: n.after + l.after }), { before: 0, after: 0 })

export const day = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
}
export const list = (names: string[]) => new Intl.ListFormat('en-GB', { type: 'conjunction' }).format(names)
/** Milliseconds with as many digits as are useful at that size. */
export const ms = (n: number) => `${n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)} ms`
export const short = (n: number) => n >= 1000 ? `${Math.round(n / 1000)}k` : String(n)

/** 95% Wilson interval in percent, the same formula as interval() in bench/public_bench.py. */
export function wilson(k: number, n: number): [number, number] {
  const p = k / n, z = 1.96, d = 1 + z * z / n
  const mid = (p + z * z / (2 * n)) / d
  const half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
  return [100 * (mid - half), 100 * (mid + half)]
}
