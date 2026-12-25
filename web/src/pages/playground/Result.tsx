import { memo, useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import type { Original, Run } from '../../format'
import { label, num, saved } from '../../format'
import { engine } from '../../engine'
import type { TokenizerInfo } from '../../engine/types'
import { Empty, Problem } from '../../ui/Parts'
import { Tabs } from '../../ui/Tabs'
import { saveCard } from './card'
import { Compare } from './Compare'
import { CopyButton } from './CopyButton'
import { Cost, example } from './Cost'
import { Kept } from './Kept'
import type { View } from './Tokens'
import { Tokens } from './Tokens'

/** What was done to the text, and whether anything is missing from it. */
function verdict({ out }: Run): { title: string; text: string } {
  switch (out.method) {
    case 'full': return { title: 'Nothing was lost.', text: 'It already fits the budget, so it is sent unchanged.' }
    case 'packed-log': return { title: 'Packed, nothing was lost.', text: 'Each repeated line pattern is written once. The original can be rebuilt exactly.' }
    case 'packed-json': return { title: 'Packed, nothing was lost.', text: 'Repeated structure is written once and every value stays. The order of keys may change.' }
    case 'json-outline': return { title: 'Outline only, most values are missing.', text: 'It is over the budget even when packed. Raise the budget to send all of it.' }
    case 'no-match': return { title: 'Outline only, nothing matched.', text: 'Use words that appear in the text, or raise the budget.' }
    case 'selected': {
      const log = /^(Whole log: |Kinds of warning and error)/.test(out.text)
      const lines = /^(?:##.*|\.\.\.) L\d+/m.test(out.text) // how the engine labels a part it copied
      return {
        title: 'An excerpt, the rest was cut.',
        text: !log ? 'It holds the parts that match your question best. Something you need may be missing.'
          : lines ? 'A summary of the log comes first, then the lines that match your question best.'
          : 'No line matched your question, so it holds a summary and an outline of the log.',
      }
    }
  }
}

const headline = engine.tokenizers.find(t => t.id === 'o200k_base') ?? engine.tokenizers[0]

const Sent = memo(function Sent({ run, stale, working, tokenizer }: { run: Run | null; stale: boolean; working: boolean; tokenizer: TokenizerInfo }) {
  const [note, setNote] = useState('')
  useEffect(() => setNote(''), [run])
  const before = run?.original.counts[tokenizer.id] ?? null
  const after = run?.counts[tokenizer.id] ?? null
  const save = async () => {
    try {
      await saveCard(before!, after!, run!.out.kept, tokenizer.name)
      setNote('Saved. The image holds numbers only, none of your text.')
    } catch {
      setNote('The image could not be made in this browser.')
    }
  }
  if (!run) return <Empty>{working ? 'The text to send appears here when the engine is done.' : 'Nothing to send yet.'}</Empty>
  return (
    <div className="play-sent">
      <div className="play-bar">
        <CopyButton main disabled={stale} make={() => run.out.text}>Copy text</CopyButton>
        <button type="button" onClick={save} disabled={stale || before === null || after === null}>Save image</button>
        <p className="hint" role="status">{note}</p>
      </div>
      <pre className={`play-fade${stale ? ' play-old' : ''}`} tabIndex={0} role="region" aria-label="Text that would be sent">{run.out.text}</pre>
    </div>
  )
})

interface Props {
  original: Original | null
  run: Run | null
  busy: boolean
  progress: string
  problem: { text: string; retry: boolean } | null
  onRetry(): void
}

export const Result = memo(function Result({ original: fresh, run, busy, progress, problem, onRetry }: Props) {
  const [id, setId] = useState(headline.id)
  const [view, setView] = useState<View>({ of: 'original', as: 'text' })
  const [prices, setPrices] = useState(example)
  const tokenizer = engine.tokenizers.find(t => t.id === id) ?? headline
  const working = busy && !problem

  // While the next result is on its way the last one stays on screen, dimmed.
  const last = useRef<Run | null>(null)
  if (run) last.current = run
  else if (!working) last.current = null
  const held = run ?? last.current
  const stale = working
  const original = fresh ?? held?.original ?? null
  const same = held?.original === original ? held : null

  const before = original?.counts[id] ?? null
  const after = same?.counts[id] ?? null
  const both = before !== null && after !== null
  const top = Math.max(before ?? 0, after ?? 0, 1)
  const figure = (n: number | null, ready: boolean) => n !== null ? num(n) : ready ? 'n/a' : working ? '…' : '–'
  const said = held && verdict(held)

  const status = problem ? '' : working ? progress : both ? `${num(before)} tokens before, ${num(after)} sent, ${saved(before, after)} saved.` : ''

  return (
    <section className="play-out" aria-labelledby="play-result" aria-busy={working}>
      <div className="play-head">
        <h2 id="play-result">Result</h2>
        <label>Count with
          <select value={id} onChange={e => setId(e.target.value)}>
            {engine.tokenizers.map(t => <option key={t.id} value={t.id}>{t.name === t.models ? t.name : label(t)}</option>)}
          </select>
        </label>
      </div>
      <p className="sr-only" role="status">{status}</p>

      <div className={`play-sum play-fade${stale ? ' play-old' : ''}`}>
        <dl className="play-figures">
          <div className="play-size"><dt>Before</dt><dd><i style={{ '--v': (before ?? 0) / top, '--c': 'var(--c-other)' } as CSSProperties} /><span>{figure(before, !!original)}</span></dd></div>
          <div className="play-size"><dt>Sent</dt><dd><i style={{ '--v': (after ?? 0) / top, '--c': 'var(--c-ours)' } as CSSProperties} /><span>{figure(after, !!same)}</span></dd></div>
          <div className="play-saved"><dt>Saved</dt><dd>{both ? saved(before, after) : figure(null, !!same)}</dd></div>
        </dl>
        <Kept run={held} />
      </div>

      {problem ? (problem.retry ? <Problem onRetry={onRetry}>{problem.text}</Problem> : <p className="play-verdict" role="status">{problem.text}</p>) : (
        <p className="play-verdict">
          {working ? <><span className="typing" aria-hidden="true"><i /><i /><i /></span>{progress}</> : held && said && (
            <span>
              <b className={held.out.lossless ? 'play-whole' : 'play-part'}>{said.title}</b>{' '}
              {both && after >= before ? after === before ? 'This text does not get any smaller.' : 'The result is larger than the original, so send the original instead.' : said.text}
            </span>
          )}
        </p>
      )}

      <Tabs label="Views of the result" tabs={[
        { id: 'sent', name: 'Sent text', body: <Sent run={held} stale={stale} working={working} tokenizer={tokenizer} /> },
        { id: 'tokens', name: 'Tokens', body: <Tokens original={original} run={held} stale={stale} working={working} tokenizer={tokenizer} view={view} onView={setView} /> },
        { id: 'compare', name: 'Compare', body: <Compare original={original} run={same} working={working} /> },
        { id: 'cost', name: 'Cost', body: <Cost before={before} after={after} working={working} tokenizer={tokenizer} prices={prices} onPrices={setPrices} /> },
      ]} />
    </section>
  )
})
