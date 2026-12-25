import '../css/pages/benchmarks.css'
import { num, saved } from '../format'
import { PageHead } from '../ui/Parts'
import { answers, loghub, logTotal, perf, squad } from './benchmarks/data'
import { Memory } from './benchmarks/Memory'
import { Method } from './benchmarks/Method'
import { SectionNav } from './benchmarks/parts'
import { Quality } from './benchmarks/Quality'
import { Savings } from './benchmarks/Savings'
import { Speed } from './benchmarks/Speed'
import { Tokenizers } from './benchmarks/Tokenizers'

const at500 = squad.rows.find(r => r.budget === 500)!
const [wiki] = answers.rows
const log = perf.compress[0]
const facts = [
  { value: saved(logTotal.before, logTotal.after), name: 'fewer tokens', on: `${loghub.length} public logs, nothing lost` },
  { value: `${at500.ours.kept.toFixed(1)}%`, name: 'of answers kept', on: `${num(squad.full)}-token articles cut to 500` },
  { value: `${wiki.shortRight} of ${wiki.questions}`, name: 'answered right', on: `from 500 tokens; ${wiki.fullRight} from the full article` },
  { value: `${log.latency.p50.toFixed(0)} ms`, name: 'to shorten a log', on: `${num(log.before)} tokens, one computer` },
]

export default function Benchmarks() {
  return (
    <>
      <PageHead title="Benchmarks" />
      <section className="wrap bench-facts" aria-label="Summary">
        <ul>{facts.map(f => <li key={f.name}><b>{f.value}</b><span>{f.name}</span><small>{f.on}</small></li>)}</ul>
      </section>
      <SectionNav />
      <Quality />
      <Savings />
      <Speed />
      <Memory />
      <Tokenizers />
      <Method />
    </>
  )
}
