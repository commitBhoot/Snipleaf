import { useMemo, useState } from 'react'
import { num, saved } from '../../format'
import { Section } from '../../ui/Parts'
import { day, list, newest, other, ours, perf, rest, third } from './data'
import type { Newest } from './data'
import { Long, Panel, SortTable, Switch } from './parts'

type Row = (typeof perf.tokenizers)[number]
const FEW = 7
const speed = (n: number) => `${n.toFixed(1)} MB/s`
const views = [
  { id: 'encode', name: 'Encode', value: (r: Row) => r.encodeMbPerSecond, text: (r: Row) => speed(r.encodeMbPerSecond) },
  { id: 'decode', name: 'Decode', value: (r: Row) => r.decodeMbPerSecond, text: (r: Row) => speed(r.decodeMbPerSecond) },
  { id: 'tokens', name: 'Tokens', value: (r: Row) => r.tokens, text: (r: Row) => num(r.tokens) },
  { id: 'vocab', name: 'Vocabulary', value: (r: Row) => r.vocab, text: (r: Row) => num(r.vocab) },
] as const
const { libraries } = perf.machine
const text = perf.tokenizerText
const exact = perf.tokenizers.filter(r => r.exactRoundTrip).length
const viaTiktoken = perf.tokenizers.find(r => r.name === 'o200k_base')!
const viaTokenizers = perf.tokenizers.find(r => r.name === 'gpt-oss-20b')!

function Fast() {
  const [on, setOn] = useState<(typeof views)[number]['id']>('encode')
  const view = views.find(v => v.id === on)!
  const rows = [...perf.tokenizers].sort((a, b) => (view.value(b) - view.value(a)) * (on === 'tokens' ? -1 : 1))
  return (
    <Panel span={6} title={`${perf.tokenizers.length} tokenizers, same text`} controls={<Switch label="Measure" options={views} value={on} onChange={setOn} />}
      legend={[{ name: `tokenizers ${libraries.tokenizers}`, color: other }, { name: `tiktoken ${libraries.tiktoken}`, color: third }]}
      about={<>
        <p>{text.runs} runs of {num(text.charactersPerRun)} characters each: {list(text.parts.map(p => p === 'Python code' ? p : p.toLowerCase()))}. {exact} of {perf.tokenizers.length} gave back exactly the same text. "Tokens" lists the fewest first. A model's tokenizer is fixed, so you cannot swap in a faster one.</p>
        <p><b>Why some are slower.</b> Partly the library: {viaTiktoken.name} and {viaTokenizers.name} have the same vocabulary size and made the same number of tokens, at {speed(viaTiktoken.encodeMbPerSecond)} in tiktoken and {speed(viaTokenizers.encodeMbPerSecond)} in tokenizers. We did not investigate why those of Gemma, Cohere, Mistral and Qwen are slower.</p>
        <p>Left out: {list(perf.skipped.map(s => `${s.name} (${s.why})`))}.</p>
      </>}
      table={<SortTable caption="Speed in megabytes of text a second" rows={rows} columns={[
        { name: 'Tokenizer of', value: r => r.name }, { name: 'Encode', value: r => r.encodeMbPerSecond, text: r => r.encodeMbPerSecond.toFixed(1) }, { name: 'Decode', value: r => r.decodeMbPerSecond, text: r => r.decodeMbPerSecond.toFixed(1) },
        { name: 'Tokens', value: r => r.tokens, text: r => num(r.tokens) }, { name: 'Vocabulary', value: r => r.vocab, text: r => num(r.vocab) },
        { name: 'Maker', value: r => r.org }, { name: 'Library', value: r => r.library }, { name: 'Exact round trip', value: r => r.exactRoundTrip ? 'yes' : 'no' },
      ]} />}>
      <Long few={FEW + 1} label="All tokenizers" names={190} room={84} rows={rows.map(r => ({ id: r.name, name: r.name, sub: r.org, bars: [{ series: view.name, value: view.value(r), text: view.text(r), color: r.library === 'tiktoken' ? third : other }] }))} />
    </Panel>
  )
}

const ALL = '*'
const samples = [{ id: ALL, name: 'All three' }, ...newest.samples.map(s => ({ id: s.id, name: s.label }))]
/** Counts for one sample, or the sum of all. Null when any part is missing, so a partial sum is never shown. */
function total(row: Newest, sample: string) {
  let before = 0, after = 0
  for (const id of sample === ALL ? newest.samples.map(s => s.id) : [sample]) {
    const n = row.counts[id]
    if (!n) return null
    before += n.before
    after += n.after
  }
  return { before, after }
}

function Models() {
  const [sample, setSample] = useState(ALL)
  const rows = useMemo(() => newest.rows.flatMap(row => { const n = total(row, sample); return n ? [{ row, ...n }] : [] }).sort((a, b) => a.before - b.before), [sample])
  return (
    <Panel span={6} title="Tokens saved in the newest models" controls={<Switch label="Sample" options={samples} value={sample} onChange={setSample} />}
      legend={[{ name: 'Before', color: rest }, { name: 'After', color: ours }]}
      about={<>
        <p>Our three samples, shortened once to at most 1,500 tokens each, then counted by each model's own tokenizer. Fewest tokens first. Updated {day(newest.updated)}.</p>
        <p>Fewer tokens does not mean a cheaper model, because prices per token differ.</p>
        {newest.unavailable.length > 0 && <p>Could not be read this time: {list(newest.unavailable)}.</p>}
      </>}
      table={<SortTable caption={`Tokens, ${samples.find(s => s.id === sample)!.name.toLowerCase()}`} rows={rows} columns={[
        { name: 'Model or tokenizer', value: r => r.row.model, text: r => /^https:\/\//.test(r.row.url) ? <a href={r.row.url} target="_blank" rel="noopener noreferrer">{r.row.model}</a> : r.row.model },
        { name: 'Before', value: r => r.before, text: r => num(r.before) }, { name: 'After', value: r => r.after, text: r => num(r.after) },
        { name: 'Fewer', value: r => 1 - r.after / r.before, text: r => saved(r.before, r.after) },
        { name: 'Maker', value: r => r.row.org }, { name: 'Released', value: r => r.row.released ?? '', text: r => r.row.released ? day(r.row.released) : 'not listed' },
      ]} />}>
      <Long few={FEW} label="All models" names={190} room={126} rows={rows.map(r => ({
        id: r.row.id, name: r.row.model, sub: r.row.org, bars: [{ series: 'Before', value: r.before, text: num(r.before), color: rest }, { series: 'After', value: r.after, text: `${num(r.after)}, ${saved(r.before, r.after)} less`, color: ours }],
      }))} />
    </Panel>
  )
}

export const Tokenizers = () => <Section id="tokenizers" title="How fast are the tokenizers?" lead="Other people's work, timed by us on one computer."><div className="bench-grid"><Fast /><Models /></div></Section>
