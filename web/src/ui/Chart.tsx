import { useState } from 'react'
import type { CSSProperties, PointerEvent, ReactNode } from 'react'

/** Every chart: a title that says what it shows, the picture, a legend when there are two or more series, and the same data as a table. */
export function Chart({ title, note, legend, table, children }: { title: string; note?: ReactNode; legend?: { name: string; color: string }[]; table: ReactNode; children: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <figure className="chart">
      <figcaption><h3>{title}</h3>{note && <p className="hint">{note}</p>}</figcaption>
      {asTable ? table : children}
      <div className="chart-foot">
        <div className="legend">{!asTable && legend?.map(l => <span key={l.name}><i style={{ '--c': l.color } as CSSProperties} />{l.name}</span>)}</div>
        <button type="button" className="plain" onClick={() => setAsTable(!asTable)}>{asTable ? 'Show chart' : 'Show table'}</button>
      </div>
    </figure>
  )
}

export function Table({ caption, head, rows }: { caption?: string; head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="table" tabIndex={0} role="region" aria-label={caption ?? head.join(', ')}>
      <table>
        {caption && <caption>{caption}</caption>}
        <thead><tr>{head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => j ? <td key={j}>{c}</td> : <th key={j} scope="row">{c}</th>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

/** A tooltip that follows the pointer. Spread `over(content)` on a mark and render `tip` once. It repeats what labels or the table say. */
export function useTip() {
  const [at, setAt] = useState<{ x: number; y: number; body: ReactNode } | null>(null)
  const move = (body: ReactNode) => (e: PointerEvent) => setAt({ x: e.clientX, y: e.clientY, body })
  const over = (body: ReactNode) => ({ onPointerEnter: move(body), onPointerMove: move(body), onPointerLeave: () => setAt(null), onPointerCancel: () => setAt(null) })
  const tip = at && <div className="tip" aria-hidden="true" style={{ left: Math.max(8, Math.min(at.x + 14, innerWidth - 296)), top: at.y > innerHeight - 130 ? at.y - 80 : at.y + 16 }}>{at.body}</div>
  return { over, tip }
}

export interface BarRow { id: string; name: string; sub?: string; bars: { series: string; value: number | null; text: string; color: string }[] }
/** Horizontal bars from zero on one shared scale. */
export function BarList({ rows, max, names, room }: { rows: BarRow[]; max?: number; names?: number; room?: number }) {
  const { over, tip } = useTip()
  const top = max ?? Math.max(...rows.flatMap(r => r.bars.map(b => b.value ?? 0)), 1e-9)
  return (
    <div className="bars" style={{ ...(names && { '--names': `${names}px` }), ...(room && { '--room': `${room}px` }) } as CSSProperties}>
      {rows.map(r => (
        <div key={r.id} className="bar-row" {...over(<><b>{r.name}</b>{r.bars.map(b => <span key={b.series} style={{ display: 'block' }}>{b.series}: {b.text}</span>)}</>)}>
          <div className="name">{r.name}{r.sub && <small>{r.sub}</small>}</div>
          <div className="set">
            {r.bars.map(b => <div key={b.series} className="bar"><i style={{ '--v': Math.min(1, (b.value ?? 0) / top), '--c': b.color } as CSSProperties} /><span><span className="sr-only">{b.series}: </span>{b.text}</span></div>)}
          </div>
        </div>
      ))}
      {tip}
    </div>
  )
}
