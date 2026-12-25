import { num, saved } from '../../format'
import { BarList } from '../../ui/Chart'
import { Section } from '../../ui/Parts'
import { answers, earlier, other, ours, rest, squad, third, wilson } from './data'
import { Lines, Panel, Ranges, SortTable } from './parts'

const cases = ['Wikipedia articles', 'Server logs', 'JSON records']
const how = ['500-token excerpt', 'packed', 'packed']
const rows = answers.rows.map((r, i) => ({ ...r, name: cases[i], how: how[i], full: wilson(r.fullRight, r.questions), ours: wilson(r.shortRight, r.questions) }))
const span = ([lo, hi]: [number, number]) => `95% range ${lo.toFixed(0)} to ${hi.toFixed(0)}`
const [wiki, log] = rows
const both = [{ name: 'Full text', color: other }, { name: 'Ours', color: ours }]

const methods = [
  { id: 'ours', name: 'Ours', color: ours },
  { id: 'sentences', name: 'Sentence search', color: other },
  { id: 'chunks', name: 'Chunk search', color: third },
  { id: 'start', name: 'First part only', color: rest },
] as const

export function Quality() {
  return (
    <Section id="quality" title="Does the model still answer correctly?">
      <div className="bench-grid">
        <Panel span={4} stack title={`Right answers out of ${wiki.questions}`} note="Lines show the 95% range. The axis starts at 70." legend={both}
          about={<>
            <p>{answers.model} answered the same questions twice: with the full text, and with ours. One run each.</p>
            <p>An excerpt leaves text out. {earlier.article.onlyFull} Wikipedia questions were right only with the full article, {earlier.article.onlyShort} only with the excerpt. Packing keeps every value.</p>
            <p>The log score is a second run. An earlier format scored {earlier.log.short} against {earlier.log.full}: the model misread times written as "same as above". They are now written out, and we asked {log.questions} new questions.</p>
          </>}
          table={<SortTable caption="Right answers" rows={rows} columns={[
            { name: 'Text', value: r => r.name },
            { name: 'Full text', value: r => r.fullRight }, { name: '95% range', value: r => r.full[0], text: r => `${r.full[0].toFixed(1)} to ${r.full[1].toFixed(1)}` },
            { name: 'Ours', value: r => r.shortRight }, { name: '95% range, ours', value: r => r.ours[0], text: r => `${r.ours[0].toFixed(1)} to ${r.ours[1].toFixed(1)}` },
          ]} />}>
          <Ranges min={70} max={100} ticks={[70, 80, 90, 100]} unit={String} room={24} rows={rows.map(r => ({
            id: r.name, name: r.name, sub: r.how, marks: [
              { series: 'Full text', value: r.fullRight, lo: r.full[0], hi: r.full[1], text: String(r.fullRight), range: span(r.full), color: other },
              { series: 'Ours', value: r.shortRight, lo: r.ours[0], hi: r.ours[1], text: String(r.shortRight), range: span(r.ours), color: ours },
            ],
          }))} />
        </Panel>
        <Panel span={4} stack title="Tokens sent to get them" legend={both}
          about={<p>Input tokens the API counted for all {wiki.questions} questions of each kind, with the instructions included.</p>}
          table={<SortTable caption="Input tokens" rows={rows} columns={[
            { name: 'Text', value: r => r.name }, { name: 'Full text', value: r => r.fullTokens, text: r => num(r.fullTokens) },
            { name: 'Ours', value: r => r.shortTokens, text: r => num(r.shortTokens) }, { name: 'Fewer', value: r => 1 - r.shortTokens / r.fullTokens, text: r => saved(r.fullTokens, r.shortTokens) },
          ]} />}>
          <BarList room={136} rows={rows.map(r => ({
            id: r.name, name: r.name, sub: r.how, bars: [
              { series: 'Full text', value: r.fullTokens, text: num(r.fullTokens), color: other },
              { series: 'Ours', value: r.shortTokens, text: `${num(r.shortTokens)}, ${saved(r.fullTokens, r.shortTokens)} less`, color: ours },
            ],
          }))} />
        </Panel>
        <Panel span={4} last title="Answers still in the excerpt" legend={methods.map(m => ({ name: m.name, color: m.color }))}
          about={<>
            <p>{num(squad.questions)} SQuAD questions about {squad.articles} Wikipedia articles of {num(squad.full)} tokens on average. A question counts when the whole sentence with the answer is kept. Strokes show the 95% range.</p>
            <p>The people who wrote the questions could see the article, which helps every method that searches by words. Sentence and chunk search are our own plain BM25 versions.</p>
          </>}
          table={<SortTable caption="Answers kept, with 95% range, by token budget" rows={[...methods]} columns={[
            { name: 'Method', value: m => m.name },
            ...squad.rows.map(b => ({ name: `${num(b.budget)} tokens`, value: (m: (typeof methods)[number]) => b[m.id].kept, text: (m: (typeof methods)[number]) => `${b[m.id].kept.toFixed(1)}% (${b[m.id].range.map(n => n.toFixed(1)).join(' to ')})` })),
          ]} />}>
          <Lines label="Share of answers kept against the token budget, four methods" from={150} upTo={1000} xTicks={squad.rows.map(b => b.budget)} xText={num} xName="Tokens sent"
            yMax={100} yTicks={[0, 25, 50, 75, 100]} yText={n => `${n}%`}
            lines={methods.map(m => ({
              id: m.id, name: m.name, end: `${squad.rows.at(-1)![m.id].kept.toFixed(1)}%`, color: m.color, points: squad.rows.map(b => ({
                x: b.budget, y: b[m.id].kept, lo: b[m.id].range[0], hi: b[m.id].range[1],
                tip: <><b>{m.name}, {num(b.budget)} tokens</b>{b[m.id].kept.toFixed(1)}% kept<br />95% range {b[m.id].range[0]} to {b[m.id].range[1]}<br />{num(b[m.id].sent)} tokens sent on average</>,
              })),
            }))} />
        </Panel>
      </div>
    </Section>
  )
}
