import recorded from '../../data/architecture.json'
import perf from '../../data/perf.json'

export const data = recorded
export { perf }

export interface Sample {
  id: string; label: string; question: string; lines: number; chars: number; before: number; kind: string
  packed: number | null; size: number; fits: boolean; method: string; lossless: boolean; after: number
  totals?: string; kinds?: number; digest?: number; selected?: number; keptLines?: number
}
export const samples: Sample[] = recorded.samples
export const speed = (id: string) => perf.compress.find(c => c.file === id)!

export const ms = (n: number) => `${n < 0.1 ? n.toFixed(2) : n.toFixed(1)} ms`
