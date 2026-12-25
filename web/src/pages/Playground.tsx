import '../css/pages/playground.css'
import { memo, useCallback, useRef, useState } from 'react'
import type { CSSProperties, DragEvent, RefObject } from 'react'
import { num } from '../format'
import { samples } from '../data/samples'
import { PageHead } from '../ui/Parts'
import { LIMIT, useRun } from '../ui/useRun'
import { Result } from './playground/Result'

/** Uncontrolled and never drawn again, so typing in a very long text stays quick. */
const Area = memo(function Area({ area, text, onInput }: { area: RefObject<HTMLTextAreaElement | null>; text: string; onInput(): void }) {
  return <textarea ref={area} defaultValue={text} wrap="off" spellCheck={false} autoComplete="off" autoCapitalize="off" aria-labelledby="play-text" aria-describedby="play-private" onInput={onInput} />
})

export default function Playground() {
  const r = useRun()
  const [over, setOver] = useState(false)
  const typed = useRef(r.typed)
  typed.current = r.typed
  const onInput = useCallback(() => typed.current(), [])

  const files = (e: DragEvent) => e.dataTransfer.types.includes('Files')
  const drop = {
    onDragOver: (e: DragEvent) => { if (files(e)) { e.preventDefault(); setOver(true) } },
    onDragLeave: (e: DragEvent) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false) },
    onDrop: (e: DragEvent) => { if (files(e)) { e.preventDefault(); setOver(false); void r.open(e.dataTransfer.files[0]) } },
  }

  return (
    <div className="play">
      <PageHead title="Playground">The real engine, running in this browser.</PageHead>
      <div className="play-app" data-over={over} {...drop}>
        <section className="play-in" aria-labelledby="play-text">
          <div className="play-head">
            <h2 id="play-text">Your text</h2>
            <label className="button play-file">Open a file
              <input className="sr-only" type="file" onChange={e => { void r.open(e.target.files?.[0]); e.target.value = '' }} />
            </label>
          </div>
          <div className="play-choice play-samples" role="group" aria-label="Samples">
            {samples.map(s => <button key={s.id} type="button" aria-pressed={r.sample === s.id} onClick={() => r.pick(s)}>{s.label}</button>)}
          </div>
          <div className="play-area">
            <Area area={r.area} text={r.firstText} onInput={onInput} />
            <p className="play-drop" aria-hidden="true">Drop the file to open it</p>
          </div>
          <p className="hint num">{r.original ? `${num(r.original.text.length)} of ${num(LIMIT)} characters` : `Up to ${num(LIMIT)} characters`}</p>
          <p className="play-note" role="alert">{r.fileNote}</p>
          <div className="play-field">
            <label htmlFor="play-question">Your question about it</label>
            <input id="play-question" type="text" value={r.question} maxLength={1000} spellCheck={false} autoComplete="off" placeholder="What do you want to find out?" onChange={e => r.setQuestion(e.target.value)} />
          </div>
          <div className="play-field">
            <label htmlFor="play-budget">Send at most <b className="num">{num(r.budget)}</b> tokens (o200k_base)</label>
            <input id="play-budget" type="range" min={200} max={8000} step={100} value={r.budget} style={{ '--v': (r.budget - 200) / 7800 } as CSSProperties} aria-valuetext={`${num(r.budget)} tokens`} onChange={e => r.setBudget(Number(e.target.value))} />
          </div>
        </section>
        <Result original={r.original} run={r.run} busy={r.busy} progress={r.progress} problem={r.problem} onRetry={r.rerun} />
      </div>
      <p className="hint play-foot" id="play-private">Runs as you type. Your text stays in this browser.</p>
    </div>
  )
}
