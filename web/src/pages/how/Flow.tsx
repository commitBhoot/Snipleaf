import type { CSSProperties, ReactNode } from 'react'

/** A point or box: across in percent of the width, down in pixels. */
type Point = [x: number, y: number]
type Box = [x: number, y: number, width: number, height: number]
interface Both<T> { wide: T; narrow: T }

export interface Edge extends Both<Point[]> { id: string; label?: ReactNode; labelAt?: Both<Point>; lit?: boolean; order?: number }

/** Places a box in both layouts; the style sheet picks one by screen width. */
export const at = ({ wide: w, narrow: n }: Both<Box>) => ({
  '--wx': `${w[0]}%`, '--wy': `${w[1]}px`, '--ww': `${w[2]}%`, '--wh': `${w[3]}px`,
  '--nx': `${n[0]}%`, '--ny': `${n[1]}px`, '--nw': `${n[2]}%`, '--nh': `${n[3]}px`,
}) as CSSProperties

const STEP = 200 // ms from one box to the next

function Line({ points, order }: { points: Point[]; order: number }) {
  const parts = points.slice(1).map((b, i) => {
    const a = points[i]
    const across = a[1] === b[1]
    const time = STEP / (points.length - 1)
    return { across, back: across ? b[0] < a[0] : b[1] < a[1], x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), long: across ? Math.abs(a[0] - b[0]) : Math.abs(a[1] - b[1]), time, wait: order * STEP + i * time }
  })
  const last = parts[parts.length - 1]
  const [x, y] = points[points.length - 1]
  const turn = last.across ? (last.back ? 180 : 0) : last.back ? -90 : 90
  return (
    <>
      {parts.map((p, i) => (
        <i key={i} className={`arch-seg ${p.across ? 'across' : 'down'}${p.back ? ' back' : ''}`}
          style={{ left: `${p.x}%`, top: p.y, [p.across ? 'width' : 'height']: p.across ? `${p.long}%` : p.long, '--time': `${p.time}ms`, '--wait': `${p.wait}ms` } as CSSProperties} />
      ))}
      <i className="arch-head" style={{ left: `${x}%`, top: y, rotate: `${turn}deg`, '--wait': `${order * STEP + STEP - 60}ms` } as CSSProperties} />
    </>
  )
}

/** Boxes are ordinary HTML and lines are thin blocks, so nothing is squeezed or blurred at any width. The lines are hidden from screen readers: `summary` says the same. */
export function Flow({ height, edges, summary, children }: { height: Both<number>; edges: Edge[]; summary: string; children: ReactNode }) {
  return (
    <div className="arch-flow" role="group" aria-label={summary} style={{ '--w-height': `${height.wide}px`, '--n-height': `${height.narrow}px` } as CSSProperties}>
      {(['wide', 'narrow'] as const).map(size => (
        <div key={size} className={`arch-lines ${size}`} aria-hidden="true">
          {edges.map(e => (
            <div key={e.id} className={e.lit ? 'arch-edge lit' : 'arch-edge'}>
              <Line points={e[size]} order={e.order ?? 0} />
              {e.label && e.labelAt && <span className="arch-edge-label" style={{ left: `${e.labelAt[size][0]}%`, top: e.labelAt[size][1], maxWidth: `${100 - e.labelAt[size][0]}%` }}>{e.label}</span>}
            </div>
          ))}
        </div>
      ))}
      {children}
    </div>
  )
}
