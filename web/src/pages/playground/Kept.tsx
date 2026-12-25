import { memo } from 'react'
import type { CSSProperties, PointerEvent } from 'react'
import type { Run } from '../../format'
import { num } from '../../format'
import { useTip } from '../../ui/Chart'

const SLICES = 120

function caption(run: Run) {
  const { kept, lossless, method } = run.out
  if (method === 'json-outline' || method === 'no-match') return 'None, only an outline'
  if (lossless) return 'All of them'
  const share = Math.round(kept.reduce((a, b) => a + b, 0) / kept.length * 100)
  return `${share > 0 ? `About ${share}%` : 'Under 1%'} of them`
}

/** The document from start to end as 120 slices. Orange is the share of a slice's lines that is sent. */
export const Kept = memo(function Kept({ run }: { run: Run | null }) {
  const { over, tip } = useTip()
  const lines = run?.original.lines ?? 0
  const end = lines > 1 && run?.original.text.endsWith('\n') ? lines - 1 : lines // the engine also counts the empty line after a final line break
  const point = (e: PointerEvent<HTMLElement>) => {
    if (!run) return
    const box = e.currentTarget.getBoundingClientRect()
    const i = Math.min(SLICES - 1, Math.max(0, Math.floor((e.clientX - box.left) / box.width * SLICES)))
    const from = Math.min(end, Math.floor(i * lines / SLICES) + 1)
    const to = Math.min(end, Math.max(from, Math.floor((i + 1) * lines / SLICES)))
    over(<><b>{from === to ? `Line ${num(from)}` : `Lines ${num(from)} to ${num(to)}`}</b>{Math.round((run.out.kept[i] ?? 0) * 100)}% sent</>).onPointerMove(e)
  }
  const { onPointerLeave, onPointerCancel } = over(null)
  const text = run ? caption(run) : 'No result yet'
  return (
    <figure className="play-kept">
      <figcaption><span>Lines sent</span><span>{text}</span></figcaption>
      <div className="play-slices" role="img" aria-label={`Lines of your text that are sent, from start to end: ${text}.`} onPointerMove={point} onPointerDown={point} onPointerLeave={onPointerLeave} onPointerCancel={onPointerCancel}>
        {Array.from({ length: SLICES }, (_, i) => {
          const k = run?.out.kept[i] ?? 0
          return <i key={i} style={{ '--k': k > 0 ? Math.max(k, .08) : 0, '--i': i } as CSSProperties} />
        })}
      </div>
      <div className="play-ends" aria-hidden="true"><span>Line 1</span><span>{run ? num(end) : ''}</span></div>
      {tip}
    </figure>
  )
})
