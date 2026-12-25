import { num } from '../../format'
import { BarList } from '../../ui/Chart'
import { Section } from '../../ui/Parts'
import { ours, perf } from './data'
import { Long, Panel, SortTable } from './parts'

const mb = (n: number) => `${n.toFixed(2)} MB`
const kb = (n: number) => `${num(Math.round(n / 1000))} KB`
const times = (r: { peakMb: number; bytes: number }) => r.peakMb * 1e6 / r.bytes
const ratio = perf.logs.map(times)
const logs = [...perf.logs].sort((a, b) => b.peakMb - a.peakMb)
const seen = <p>The most Python held at one moment, measured with tracemalloc. It cannot see what the tokenizer library allocates in native code, and the vocabulary was loaded before the test.</p>

export const Memory = () => (
  <Section id="memory" title="How much memory does it need?" lead="Python's own memory, without the tokenizer library.">
    <div className="bench-grid">
      <Panel span={5} title="Peak while shortening a sample"
        about={<>{seen}<p><b>Why the short Python file needs most.</b> It is first read into a syntax tree. We measured that step alone, and it makes nearly all of this peak.</p></>}
        table={<SortTable caption="Peak while shortening" rows={perf.compress} columns={[
          { name: 'Sample', value: r => r.kind }, { name: 'Tokens in', value: r => r.before, text: r => num(r.before) }, { name: 'Peak', value: r => r.peakMb, text: r => mb(r.peakMb) },
        ]} />}>
        <BarList names={110} room={72} rows={perf.compress.map(r => ({ id: r.file, name: r.kind, sub: `${num(r.before)} tokens`, bars: [{ series: 'Peak', value: r.peakMb, text: mb(r.peakMb), color: ours }] }))} />
      </Panel>
      <Panel span={7} title={`Peak while packing a log: ${Math.round(Math.min(...ratio))} to ${Math.round(Math.max(...ratio))} times its size`} about={seen}
        table={<SortTable caption="Peak while packing" rows={logs} columns={[
          { name: 'Log', value: r => r.name }, { name: 'File', value: r => r.bytes, text: r => kb(r.bytes) }, { name: 'Peak', value: r => r.peakMb, text: r => mb(r.peakMb) },
          { name: 'Times file size', value: r => times(r), text: r => times(r).toFixed(1) },
        ]} />}>
        <Long few={6} columns label="All logs" names={92} room={70} rows={logs.map(r => ({ id: r.name, name: r.name, sub: kb(r.bytes), bars: [{ series: 'Peak', value: r.peakMb, text: mb(r.peakMb), color: ours }] }))} />
      </Panel>
    </div>
  </Section>
)
