import { useState } from 'react'
import { num, saved } from '../../format'
import { BarList } from '../../ui/Chart'
import { Section } from '../../ui/Parts'
import { loghub, logTotal, ms, other, ours, perf, rest, versus } from './data'
import { Long, Panel, Pick, SortTable, Switch } from './parts'

const logs = loghub.map(l => ({ ...l, ...perf.logs.find(p => p.name === l.name)!, before: l.before, after: l.after }))
type Log = (typeof logs)[number]
const share = (r: Log) => r.after / r.before
const times = logs.map(l => l.pack.p50 / l.unpack.p50)
const views = [{ id: 'tokens', name: 'Tokens' }, { id: 'time', name: 'Packing time' }] as const

function Logs() {
  const [view, setView] = useState<(typeof views)[number]['id']>('tokens')
  const [order, setOrder] = useState<'top' | 'size' | 'name'>('top')
  const tokens = view === 'tokens'
  const rows = [...logs].sort((a, b) => order === 'name' ? a.name.localeCompare(b.name) : order === 'size' ? b.bytes - a.bytes : tokens ? share(a) - share(b) : b.pack.p50 - a.pack.p50)
  return (
    <Panel span={5} title={`${logs.length} public logs, nothing lost`}
      controls={<><Switch label="Show" options={views} value={view} onChange={setView} />
        <Pick label="Sort by" options={[{ id: 'top', name: tokens ? 'Most saved' : 'Slowest' }, { id: 'size', name: 'Largest' }, { id: 'name', name: 'Name' }]} value={order} onChange={setOrder} /></>}
      legend={tokens ? [{ name: 'Before', color: rest }, { name: 'After', color: ours }] : [{ name: 'Pack', color: ours }, { name: 'Unpack', color: other }]}
      about={<>
        <p>LogHub samples of 2,000 lines. Together {num(logTotal.before)} tokens became {num(logTotal.after)}. Each was unpacked and matched the original exactly.</p>
        <p><b>Why some shrink more.</b> Each kind of line is written once, then only the values that change. A log with few kinds of line shrinks most.</p>
        <p><b>Why packing is slower.</b> It takes {Math.round(Math.min(...times))} to {Math.round(Math.max(...times))} times as long: it builds two versions, counts both, then unpacks the smaller one to check it. Times are the median of {logs[0].pack.runs} runs.</p>
      </>}
      table={<SortTable caption="Tokens, and milliseconds to pack and unpack" rows={rows} columns={[
        { name: 'Log', value: r => r.name }, { name: 'Before', value: r => r.before, text: r => num(r.before) },
        { name: 'After', value: r => r.after, text: r => num(r.after) }, { name: 'Fewer', value: r => 1 - share(r), text: r => saved(r.before, r.after) },
        { name: 'Pack', value: r => r.pack.p50, text: r => ms(r.pack.p50) }, { name: 'Unpack', value: r => r.unpack.p50, text: r => ms(r.unpack.p50) },
      ]} />}>
      <Long few={6} label="All logs" names={88} room={tokens ? 130 : 66} rows={rows.map(r => ({
        id: r.name, name: r.name, bars: tokens
          ? [{ series: 'Before', value: r.before, text: num(r.before), color: rest }, { series: 'After', value: r.after, text: `${num(r.after)}, ${saved(r.before, r.after)} less`, color: ours }]
          : [{ series: 'Pack', value: r.pack.p50, text: ms(r.pack.p50), color: ours }, { series: 'Unpack', value: r.unpack.p50, text: ms(r.unpack.p50), color: other }],
      }))} />
    </Panel>
  )
}

const file = (name: string) => versus.rows.find(r => r.file === name)!
const hdfs = file('HDFS log'), ssh = file('SSH log'), client = file('Python: http/client.py')
const kept = (what: string) => what === 'all of it' ? 'all kept' : what === 'not measured' ? 'kept: not measured' : what
function Headroom() {
  return (
    <Panel span={7} title="Against Headroom 0.46.0" note="Headroom sends less on two logs, by leaving out most lines."
      legend={[{ name: 'Headroom', color: other }, { name: 'Ours', color: ours }]}
      about={<>
        <p>Bars show the tokens sent as a share of the full text. The label says what was kept.</p>
        <p><b>Where Headroom does better.</b> HDFS: {num(hdfs.headroom)} tokens against our {num(hdfs.ours)}. SSH: {num(ssh.headroom)} against {num(ssh.ours)}. If an overview is enough, that is the smaller result. On http/client.py it kept {client.headroomKept} and we kept {client.oursKept}, because it sent the file unchanged.</p>
        <p>{versus.note}</p>
      </>}
      table={<SortTable caption="Tokens sent and what was kept" rows={versus.rows} columns={[
        { name: 'File', value: r => r.file }, { name: 'Full text', value: r => r.full, text: r => num(r.full) },
        { name: 'Headroom', value: r => r.headroom, text: r => num(r.headroom) }, { name: 'Headroom kept', value: r => r.headroomKept },
        { name: 'Ours', value: r => r.ours, text: r => num(r.ours) }, { name: 'Ours kept', value: r => r.oursKept },
      ]} />}>
      <div className="bench-versus"><BarList max={1} names={160} room={196} rows={versus.rows.map(r => ({
        id: r.file, name: r.file.replace('Python: ', ''), bars: [
          { series: 'Headroom', value: r.headroom / r.full, text: `${num(r.headroom)}, ${kept(r.headroomKept)}`, color: other },
          { series: 'Ours', value: r.ours / r.full, text: `${num(r.ours)}, ${kept(r.oursKept)}`, color: ours },
        ],
      }))} /></div>
    </Panel>
  )
}

export const Savings = () => <Section id="savings" title="How many tokens are saved?"><div className="bench-grid"><Logs /><Headroom /></div></Section>
