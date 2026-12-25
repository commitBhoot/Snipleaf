import { memo } from 'react'
import type { Original, Run } from '../../format'
import { num, saved } from '../../format'
import { engine } from '../../engine'
import { BarList, Chart, Table } from '../../ui/Chart'
import { Empty } from '../../ui/Parts'

const list = engine.tokenizers

function spread(counts: Original['counts']) {
  const known = list.flatMap(t => counts[t.id] ? [{ name: t.name, n: counts[t.id]! }] : []).sort((a, b) => a.n - b.n)
  const [low, high] = [known[0], known[known.length - 1]]
  if (!low || !high || low.n === high.n) return undefined
  return `The original is ${num(low.n)} tokens in ${low.name} and ${num(high.n)} in ${high.name}, ${Math.round((high.n / low.n - 1) * 100)}% more.`
}

export const Compare = memo(function Compare({ original, run, working }: { original: Original | null; run: Run | null; working: boolean }) {
  if (!original) return <Empty>{working ? 'Counting tokens' : 'Nothing to count yet.'}</Empty>
  const data = list.map(t => ({ ...t, before: original.counts[t.id] ?? null, after: run?.counts[t.id] ?? null }))
  const show = (n: number | null, ready: boolean) => n !== null ? num(n) : ready || !working ? 'n/a' : 'counting'
  const less = (b: number | null, a: number | null) => b !== null && a !== null ? saved(b, a) : ''
  return (
    <>
      <Chart
        title="Your text in each tokenizer" note={spread(original.counts)}
        legend={[{ name: 'Before', color: 'var(--c-other)' }, { name: 'Sent', color: 'var(--c-ours)' }]}
        table={<Table head={['Tokenizer', 'Models', 'Before', 'Sent', 'Saved']} rows={data.map(t => [t.name, t.models, show(t.before, true), show(t.after, !!run), less(t.before, t.after)])} />}
      >
        <BarList names={210} room={150} rows={data.map(t => ({
          id: t.id, name: t.name, sub: t.models === t.name ? undefined : t.models,
          bars: [
            { series: 'Before', value: t.before, text: show(t.before, true), color: 'var(--c-other)' },
            { series: 'Sent', value: t.after, text: `${show(t.after, !!run)}${less(t.before, t.after) && `, ${less(t.before, t.after)} saved`}`, color: 'var(--c-ours)' },
          ],
        }))} />
      </Chart>
      <p className="hint">Claude is missing because Anthropic publishes no tokenizer for its current models. An exact count for Claude needs its API, and this page sends nothing.</p>
    </>
  )
})
