import answers from '../../data/answers.json'
import { num, saved } from '../../format'
import { to } from '../../router'
import { BarList, Chart, Table } from '../../ui/Chart'

const { rows } = answers
const names: Record<string, string> = { 'Server logs, packed': 'Server logs', 'JSON records, packed': 'JSON records', 'Wikipedia articles, 500-token excerpt': 'Wikipedia articles' }
const order = [...rows].sort((a, b) => Number(a.short === 'Excerpt') - Number(b.short === 'Excerpt'))
const full = { series: 'Full text', color: 'var(--c-other)' }
const ours = { series: 'Snipleaf', color: 'var(--c-ours)' }
const excerpt = rows.find(r => r.short === 'Excerpt')!
const asked = rows.reduce((n, r) => n + r.questions, 0)

const most = Math.max(...rows.map(r => r.fullTokens))

/** One column for each kind of text: what was saved, the tokens sent, then the score. All three share one scale. */
export function Results() {
  return (
    <div className="home-results">
      <Chart title="Tokens sent, and questions answered right" legend={[{ name: full.series, color: full.color }, { name: ours.series, color: ours.color }]}
        note={`GPT-6 Luna, ${asked} questions, each asked with both versions.`}
        table={<Table head={['Text', 'Questions', 'Tokens, full', 'Tokens, Snipleaf', 'Right, full', 'Right, Snipleaf']} rows={order.map(r => [r.kind, r.questions, num(r.fullTokens), num(r.shortTokens), r.fullRight, r.shortRight])} />}>
        <div className="proof">
          {order.map(r => {
            const name = names[r.kind] ?? r.kind
            return (
              <div key={r.kind}>
                <h4>{name}<small>{r.short === 'Excerpt' ? 'cut to an excerpt' : 'packed, nothing lost'}</small></h4>
                <p className="proof-less"><b>{saved(r.fullTokens, r.shortTokens)}</b> fewer tokens</p>
                <BarList names={0} room={76} max={most} rows={[{ id: r.kind, name: `${name}, tokens`, bars: [
                  { ...full, value: r.fullTokens, text: num(r.fullTokens) }, { ...ours, value: r.shortTokens, text: num(r.shortTokens) }] }]} />
                <p className="proof-right">Right answers <span><i className="was"><span className="sr-only">Full text: </span>{r.fullRight}</i> <b><span className="sr-only">Snipleaf: </span>{r.shortRight}</b> of {r.questions}</span></p>
              </div>
            )
          })}
        </div>
      </Chart>
      <p className="home-trade">Excerpts cost some accuracy: {excerpt.shortRight} right instead of {excerpt.fullRight}. <a href={to('benchmarks')}>All benchmarks</a></p>
    </div>
  )
}
