import { useState } from 'react'
import { num } from '../../format'
import { BarList } from '../../ui/Chart'
import { Section } from '../../ui/Parts'
import { ms, other, ours, perf, short, third } from './data'
import { Lines, Panel, Ranges, SortTable, Switch } from './parts'

const samples = perf.compress
const said: Record<string, string> = { selected: 'relevant parts selected', 'packed-json': 'packed as JSON', 'packed-log': 'packed as a log', full: 'sent unchanged' }
const did = (method: string) => said[method] ?? method

const Latency = () => (
  <Panel span={4} stack title="Time to shorten one text"
    about={<p>Dot: median of {samples[0].latency.runs} runs in native Python. Line: fastest to slowest. The engine inside a web page was not timed.</p>}
    table={<SortTable caption="Milliseconds to shorten one text" rows={samples} columns={[
      { name: 'Sample', value: r => r.kind }, { name: 'Median', value: r => r.latency.p50, text: r => r.latency.p50.toFixed(1) }, { name: 'Fastest', value: r => r.latency.min, text: r => r.latency.min.toFixed(1) }, { name: 'Slowest', value: r => r.latency.max, text: r => r.latency.max.toFixed(1) },
      { name: 'Tokens in', value: r => r.before, text: r => num(r.before) }, { name: 'Tokens out', value: r => r.after, text: r => num(r.after) }, { name: 'Tokens a second', value: r => r.tokensPerSecond, text: r => num(r.tokensPerSecond) },
    ]} />}>
    <Ranges min={0} max={120} ticks={[0, 40, 80, 120]} unit={n => `${n} ms`} room={92} rows={samples.map(r => ({
      id: r.file, name: r.kind, sub: `${num(r.before)} tokens`,
      marks: [{ series: 'Median', value: r.latency.p50, lo: r.latency.min, hi: r.latency.max, text: ms(r.latency.p50), more: `${short(r.tokensPerSecond)} tokens/s`, range: `${ms(r.latency.min)} to ${ms(r.latency.max)}`, color: ours }],
    }))} />
  </Panel>
)

const files = samples.map(s => ({ id: s.file, name: s.kind }))
const stageNames = [...new Set(samples.flatMap(s => s.stages.map(x => x.stage)))]
function Stages() {
  const [file, setFile] = useState(files[0].id)
  const now = samples.find(s => s.file === file)!
  const sum = now.stages.reduce((n, s) => n + s.ms, 0)
  const part = (n: number) => `${(n / sum * 100).toFixed(n / sum < .01 ? 1 : 0)}%`
  return (
    <Panel span={4} title="Where the time goes" controls={<Switch label="Sample" options={files} value={file} onChange={setFile} />}
      about={<p>Median time of each step. Bars show the share of the total. Steps under 0.1% are only in the table.</p>}
      table={<SortTable caption="Milliseconds per step" rows={stageNames} columns={[
        { name: 'Step', value: n => n },
        ...samples.map(s => { const at = (n: string) => s.stages.find(x => x.stage === n)?.ms; return { name: s.kind, value: (n: string) => at(n) ?? -1, text: (n: string) => at(n)?.toFixed(2) ?? 'not used' } }),
      ]} />}>
      <BarList max={1} names={112} room={100} rows={now.stages.filter(s => s.ms / sum >= .001).map(s => ({ id: s.stage, name: s.stage, bars: [{ series: 'Time', value: s.ms / sum, text: `${ms(s.ms)}, ${part(s.ms)}`, color: ours }] }))} />
    </Panel>
  )
}

const kinds = [{ kind: 'Server log', color: ours }, { kind: 'Python code', color: other }, { kind: 'Prose', color: third }].map(k => ({ ...k, rows: perf.scaling.filter(s => s.kind === k.kind) }))
const Growth = () => (
  <Panel span={4} last title="Time by document size" legend={kinds.map(k => ({ name: k.kind, color: k.color }))}
    about={<>
      <p>Median of {perf.scaling[0].latency.runs} runs at a budget of {num(perf.budget)} tokens. Strokes run from fastest to slowest. The token axis is logarithmic, so an even rise bends upward.</p>
      <p><b>Why it grows.</b> A text over the budget is read and scored in full before the best parts are kept. The budget limits what is sent, not what is read.</p>
    </>}
    table={<SortTable caption="Milliseconds by document size" rows={perf.scaling} columns={[
      { name: 'Content', value: r => r.kind }, { name: 'Tokens', value: r => r.tokens, text: r => num(r.tokens) },
      { name: 'Median', value: r => r.latency.p50, text: r => r.latency.p50.toFixed(1) }, { name: 'Fastest', value: r => r.latency.min, text: r => r.latency.min.toFixed(1) }, { name: 'Slowest', value: r => r.latency.max, text: r => r.latency.max.toFixed(1) },
      { name: 'What it did', value: r => did(r.method) },
    ]} />}>
    <Lines label="Median time against document size for server logs, Python code and prose" log from={800} upTo={110000} xTicks={[1000, 3000, 10000, 30000, 100000]} xText={short} xName="Tokens in the document (log scale)"
      yMax={350} yTicks={[0, 100, 200, 300]} yText={n => `${n} ms`}
      lines={kinds.map(k => ({
        id: k.kind, name: k.kind, end: ms(k.rows.at(-1)!.latency.p50), color: k.color, points: k.rows.map(s => ({
          x: s.tokens, y: s.latency.p50, lo: s.latency.min, hi: s.latency.max,
          tip: <><b>{k.kind}, {num(s.tokens)} tokens</b>{ms(s.latency.p50)}, {did(s.method)}<br />{ms(s.latency.min)} to {ms(s.latency.max)}</>,
        })),
      }))} />
  </Panel>
)

export const Speed = () => <Section id="speed" title="How fast is it?"><div className="bench-grid"><Latency /><Stages /><Growth /></div></Section>
