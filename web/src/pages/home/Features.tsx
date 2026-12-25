import type { CSSProperties, ReactNode } from 'react'
import { num, saved } from '../../format'
import { loghub, logTotal, perf, squad } from '../benchmarks/data'
import { hero } from './hero'

const { packing, commands, secrets } = hero
const log = hero.docs[0]
const cause = log.rows.find(r => r.sent)!.line
const kept = log.kept ?? []
const most = Math.max(...kept, .01)
const tools: [string, string][] = [
  ['read_relevant', 'The parts of a file that answer a question'],
  ['shrink_json', 'Only the fields you name'],
  ['run_filtered', 'Runs an allowed command, returns failures and summary'],
  ['get_original', 'Anything that was cut'],
  ['savings_report', 'Tokens saved so far'],
]
const at500 = squad.rows.find(r => r.budget === 500)!.ours.kept
const speed = perf.compress[0]
const logs = [...loghub].sort((a, b) => b.before / b.after - a.before / a.after)
const at = (i: number) => ({ '--i': i } as CSSProperties)
/** Real log lines, split into the part that repeats and the parts that change. */
const lines = packing.original.map(l => {
  const [, time, same, value] = l.match(/T([\d:]+)Z (.*?)(\d+)$/)!
  return { time, same, value }
})

function Card({ kind, title, before, after, children }: { kind: string; title: string; before?: number; after?: number; children: ReactNode }) {
  return (
    <li className={`does does-${kind}`}>
      <div className="does-top"><h3>{title}</h3>{before && after && <p className="does-less" title={`${num(before)} tokens became ${num(after)}`}>{saved(before, after)} <span>less</span></p>}</div>
      <div className="does-show">{children}</div>
      {before && after && <div className="does-bar" aria-hidden="true"><i style={{ '--v': after / before } as CSSProperties} /></div>}
      {before && after && <p className="does-count num">{num(before)} <span aria-label="became">→</span> <b>{num(after)}</b> tokens</p>}
    </li>
  )
}

/** One measured result, large, with a picture of it below. */
function Won({ kind, value, name, on, children }: { kind: string; value: string; name: string; on: string; children: ReactNode }) {
  return (
    <li className={`does won won-${kind}`}>
      <h3><b>{value}</b> {name}</h3>
      <div className="does-show">{children}</div>
      <p className="does-count">{on}</p>
    </li>
  )
}

/** Three results first, then five moving pictures, each drawn from real numbers. */
export function Features() {
  return (
    <ul className="does-grid">
      <Won kind="saved" value={saved(logTotal.before, logTotal.after)} name="fewer tokens" on={`${logs.length} public logs, nothing lost. One bar is one log.`}>
        <div className="won-logs" role="img" aria-label={`Tokens left in each log, from ${saved(logs[0].before, logs[0].after)} less to ${saved(logs.at(-1)!.before, logs.at(-1)!.after)} less.`}>
          {logs.map((l, i) => <i key={l.name} title={`${l.name}: ${saved(l.before, l.after)} less`} style={{ ...at(i), '--v': l.after / l.before } as CSSProperties} />)}
        </div>
      </Won>
      <Won kind="kept" value={`${at500.toFixed(1)}%`} name="of answers kept" on={`${num(squad.full)}-token articles, cut to 500`}>
        <div className="does-bar" aria-hidden="true"><i style={{ '--v': at500 / 100 } as CSSProperties} /></div>
      </Won>
      <Won kind="fast" value={`${speed.latency.p50.toFixed(0)} ms`} name="to shorten a log" on={`${num(speed.before)} tokens, on one laptop`}>
        <div aria-hidden="true"><div className="does-bar"><i style={{ '--v': speed.latency.p50 / 1000 } as CSSProperties} /></div><p className="won-scale"><span>0</span><span>1 second</span></p></div>
      </Won>
      <Card kind="pack" title="Writes repeats once" before={packing.before} after={packing.after}>
        <div className="does-lines">{lines.map((l, i) => (
          <p key={i} style={at(i)}><span>{l.time}</span><span className={i ? 'same again' : 'same'}><em>{l.same}</em></span><span className="new">{l.value}</span></p>
        ))}</div>
      </Card>
      <Card kind="find" title="Finds the answer" before={log.before} after={log.after}>
        <div className="does-slices" role="img" aria-label={`The log from first to last line. The parts that are sent are near the end, among them line ${num(cause)}.`}>
          {kept.map((k, i) => <i key={i} className={k ? 'on' : ''} style={{ ...at(i), '--v': k / most } as CSSProperties} />)}
        </div>
      </Card>
      <Card kind="run" title="Keeps the failure" before={commands.before} after={commands.after}>
        <div className="does-tests" role="img" aria-label={`${commands.tests} tests ran. Only the one that failed is sent.`}>
          {Array.from({ length: commands.tests }, (_, i) => <i key={i} style={at(i)} className={i === commands.tests - 1 ? 'bad' : ''} />)}
        </div>
      </Card>
      <Card kind="hide" title="Hides secrets">
        <dl className="does-secrets">{secrets.masked.map((l, i) => {
          const [name, value] = l.split('=')
          return <div key={l} style={at(i)}><dt>{name}</dt><dd>{value.startsWith('[') ? <mark aria-label="masked">••••••••</mark> : value}</dd></div>
        })}</dl>
      </Card>
      <Card kind="mcp" title="Plugs into your agent">
        <ul className="does-tools">{tools.map(([name, does], i) => <li key={name} title={does} style={at(i)}>{name}</li>)}</ul>
      </Card>
    </ul>
  )
}
