import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { calm } from '../../motion'
import { to } from '../../router'
import { BarList, useTip } from '../../ui/Chart'
import type { BarRow } from '../../ui/Chart'

type View = 'chart' | 'table' | 'about'
/** A card with one chart. Its table and its notes open in the place of the chart, so the grid never moves. */
export function Panel({ title, note, about, controls, legend, table, span, stack = false, last = false, children }: {
  title: string; note?: ReactNode; about: ReactNode; controls?: ReactNode; legend?: { name: string; color: string }[]; table: ReactNode
  span: 4 | 5 | 6 | 7; /** Names above their bars. */ stack?: boolean; /** Fills the row alone when only two cards fit beside each other. */ last?: boolean; children: ReactNode
}) {
  const [view, setView] = useState<View>('chart')
  const flip = (to: View, name: string) => <button type="button" className="plain" onClick={() => setView(view === to ? 'chart' : to)}>{view === to ? 'Chart' : name}<span className="sr-only">: {title}</span></button>
  return (
    <figure className={`chart bench-panel s${span}${stack ? ' stack' : ''}${last ? ' last' : ''}`}>
      <figcaption><h3>{title}</h3>{note && <p className="hint">{note}</p>}</figcaption>
      {controls && <div className="bench-controls">{controls}</div>}
      <div className="bench-body">
        <div className="bench-chart" inert={view !== 'chart'}>{children}</div>
        {view === 'table' && <div className="bench-over">{table}</div>}
        {view === 'about' && <div className="bench-over bench-about" tabIndex={0} role="region" aria-label={`About: ${title}`}>{about}</div>}
      </div>
      <div className="chart-foot">
        <div className="legend">{legend?.map(l => <span key={l.name}><i style={{ '--c': l.color } as CSSProperties} />{l.name}</span>)}</div>
        <div className="bench-flip">{flip('about', 'About')}{flip('table', 'Table')}</div>
      </div>
    </figure>
  )
}

export function Switch<const T extends string>({ label, options, value, onChange }: { label: string; options: readonly { id: NoInfer<T>; name: string }[]; value: T; onChange: (id: NoInfer<T>) => void }) {
  return (
    <div className="bench-switch" role="group" aria-label={label}>
      {options.map(o => <button key={o.id} type="button" aria-pressed={o.id === value} onClick={() => onChange(o.id)}>{o.name}</button>)}
    </div>
  )
}

export function Pick<const T extends string>({ label, options, value, onChange }: { label: string; options: readonly { id: NoInfer<T>; name: string }[]; value: T; onChange: (id: NoInfer<T>) => void }) {
  return (
    <label className="bench-pick">{label}
      <select value={value} onChange={e => onChange(e.target.value as T)}>{options.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
    </label>
  )
}

/** The first rows of a long bar list. "Show all" keeps the card's height on a wide screen and lets the list scroll. */
export function Long({ rows, few, columns = false, label, max, ...size }: { rows: BarRow[]; few: number; columns?: boolean; label: string; max?: number; names?: number; room?: number }) {
  const [all, setAll] = useState(false)
  const [height, setHeight] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  const shown = all ? rows : rows.slice(0, few)
  const top = max ?? Math.max(...rows.flatMap(r => r.bars.map(b => b.value ?? 0)))
  const press = () => { if (!all) setHeight(box.current!.offsetHeight); setAll(!all) }
  return (
    <>
      <div ref={box} className={`bench-long${columns ? ' columns' : ''}${all ? ' all' : ''}`} style={{ '--h': `${height}px`, '--rows': Math.ceil(shown.length / 2) } as CSSProperties} {...(all && { tabIndex: 0, role: 'region', 'aria-label': label })}>
        <Sliding><BarList rows={shown} max={top} {...size} /></Sliding>
      </div>
      {rows.length > few && <button type="button" className="plain bench-all" aria-expanded={all} onClick={press}>{all ? 'Show fewer' : `Show all ${rows.length}`}</button>}
    </>
  )
}

/** Rows of a bar list slide to their new place when their order changes. */
function Sliding({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const was = useRef(new Map<HTMLElement, { x: number; y: number }>())
  useLayoutEffect(() => {
    const now = new Map([...box.current!.querySelectorAll<HTMLElement>('.bar-row')].map(r => [r, { x: r.offsetLeft, y: r.offsetTop }]))
    if (!calm()) {
      for (const [el, at] of now) {
        const old = was.current.get(el)
        if (old && (old.x !== at.x || old.y !== at.y)) el.animate([{ transform: `translate(${old.x - at.x}px, ${old.y - at.y}px)` }, { transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.2, .8, .2, 1)' })
        else if (!old && was.current.size) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300 })
      }
    }
    was.current = now
  })
  return <div ref={box}>{children}</div>
}

export interface Column<T> { name: string; value(row: T): number | string; text?(row: T): ReactNode }
/** Every column sorts. Numbers start with the largest, words with A. */
export function SortTable<T>({ caption, columns, rows }: { caption: string; columns: Column<T>[]; rows: T[] }) {
  const [by, setBy] = useState<{ at: number; up: boolean } | null>(null)
  const sorted = by ? [...rows].sort((a, b) => {
    const x = columns[by.at].value(a), y = columns[by.at].value(b)
    return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * (by.up ? 1 : -1)
  }) : rows
  const press = (at: number) => setBy(by?.at === at ? { at, up: !by.up } : { at, up: typeof columns[at].value(rows[0]) === 'string' })
  return (
    <div className="table bench-table" tabIndex={0} role="region" aria-label={caption}>
      <table>
        <caption>{caption}</caption>
        <thead><tr>{columns.map((c, i) => <th key={c.name} scope="col" aria-sort={by?.at === i ? (by.up ? 'ascending' : 'descending') : undefined}><button type="button" className="sort" onClick={() => press(i)}>{c.name}</button></th>)}</tr></thead>
        <tbody>{sorted.map((r, i) => <tr key={i}>{columns.map((c, j) => {
          const cell = c.text ? c.text(r) : c.value(r)
          return j ? <td key={j}>{cell}</td> : <th key={j} scope="row">{cell}</th>
        })}</tr>)}</tbody>
      </table>
    </div>
  )
}

export interface RangeRow { id: string; name: string; sub?: string; marks: { series: string; value: number; lo: number; hi: number; text: string; more?: string; range: string; color: string }[] }
/** A dot for the value and a line from the lowest to the highest, on one shared axis. */
export function Ranges({ rows, min, max, ticks, unit, room, names }: { rows: RangeRow[]; min: number; max: number; ticks: number[]; unit(n: number): string; room?: number; names?: number }) {
  const { over, tip } = useTip()
  const at = (n: number) => `${(n - min) / (max - min) * 100}%`
  return (
    <div className="bench-ranges" style={{ ...(names && { '--names': `${names}px` }), ...(room && { '--room': `${room}px` }) } as CSSProperties}>
      {rows.map(r => (
        <div key={r.id} className="bench-range-row">
          <div className="name">{r.name}{r.sub && <small>{r.sub}</small>}</div>
          <div className="marks">
            {r.marks.map(m => (
              <div key={m.series} className="mark" {...over(<><b>{r.name}</b>{m.series}: {m.text}<br />{m.range}</>)}>
                <div className="track" aria-hidden="true">
                  {ticks.map(t => <u key={t} style={{ left: at(t) }} />)}
                  <i style={{ left: at(m.lo), width: `${(m.hi - m.lo) / (max - min) * 100}%`, '--c': m.color } as CSSProperties} />
                  <b style={{ left: at(m.value), '--c': m.color } as CSSProperties} />
                </div>
                <span className="value"><span className="sr-only">{m.series}: </span>{m.text}<span className="sr-only">, {m.range}</span>{m.more && <small>{m.more}</small>}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
      <div className="bench-range-row axis" aria-hidden="true"><div className="name" /><div className="marks"><div className="mark"><div className="track">{ticks.map(t => <span key={t} style={{ left: at(t) }}>{unit(t)}</span>)}</div><span className="value" /></div></div></div>
      {tip}
    </div>
  )
}

export interface Line { id: string; name: string; end: string; color: string; points: { x: number; y: number; lo: number; hi: number; tip: ReactNode }[] }
const TOP = 14, BOTTOM = 52, LEFT = 54
/** Lines with a dot and a lowest-to-highest stroke at every measured point. `log` spaces the x axis by powers of ten. */
export function Lines({ label, lines, xTicks, xText, xName, from, upTo, log = false, yMax, yTicks, yText }: {
  label: string; lines: Line[]; xTicks: number[]; xText(n: number): string; xName: string; from: number; upTo: number; log?: boolean; yMax: number; yTicks: number[]; yText(n: number): string
}) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const { over, tip } = useTip()
  useLayoutEffect(() => {
    const el = box.current!
    setWidth(Math.max(240, el.clientWidth))
    const size = new ResizeObserver(([e]) => setWidth(Math.max(240, e.contentRect.width)))
    size.observe(el)
    return () => size.disconnect()
  }, [])
  const named = width > 520
  const right = named ? 164 : 14, height = named ? 300 : 250
  const f = log ? Math.log10 : (n: number) => n
  const x = (n: number) => LEFT + (f(n) - f(from)) / (f(upTo) - f(from)) * (width - LEFT - right)
  const y = (n: number) => TOP + (1 - n / yMax) * (height - TOP - BOTTOM)
  const ends = lines.map(l => ({ id: l.id, name: l.name, end: l.end, x: x(l.points.at(-1)!.x), y: y(l.points.at(-1)!.y) })).sort((a, b) => a.y - b.y)
  ends.forEach((e, i) => { if (i) e.y = Math.max(e.y, ends[i - 1].y + 18) })
  return (
    <div ref={box} className="bench-lines">
      <svg width={width} height={height} role="img" aria-label={`${label}. The table has every value.`}>
        {yTicks.map(t => <g key={t}><line className="grid" x1={LEFT} x2={width - right} y1={y(t)} y2={y(t)} /><text x={LEFT - 10} y={y(t) + 4} textAnchor="end">{yText(t)}</text></g>)}
        {xTicks.map(t => <g key={t}><line className="tick" x1={x(t)} x2={x(t)} y1={y(0)} y2={y(0) + 5} /><text x={x(t)} y={y(0) + 21} textAnchor="middle">{xText(t)}</text></g>)}
        <text x={LEFT + (width - LEFT - right) / 2} y={height - 6} textAnchor="middle">{xName}</text>
        <g className="draw" style={{ transformOrigin: `0 ${y(0)}px` }}>
          {[...lines].reverse().map(l => (
            <g key={l.id} style={{ '--c': l.color } as CSSProperties}>
              {l.points.map(p => <path key={p.x} className="span" d={`M${x(p.x)} ${y(p.lo)}V${y(p.hi)}M${x(p.x) - 6} ${y(p.lo)}h12M${x(p.x) - 6} ${y(p.hi)}h12`} />)}
              <polyline points={l.points.map(p => `${x(p.x)},${y(p.y)}`).join(' ')} />
              {l.points.map(p => <circle key={p.x} className="dot" cx={x(p.x)} cy={y(p.y)} r={4} />)}
            </g>
          ))}
        </g>
        {named && ends.map(e => <text key={e.id} className="end" x={e.x + 12} y={e.y + 4}>{e.name} <tspan>{e.end}</tspan></text>)}
        {lines.flatMap(l => l.points.map(p => <circle key={`${l.id}${p.x}`} className="hit" cx={x(p.x)} cy={y(p.y)} r={14} {...over(p.tip)} />))}
      </svg>
      {tip}
    </div>
  )
}

const parts = [{ id: 'quality', name: 'Quality' }, { id: 'savings', name: 'Savings' }, { id: 'speed', name: 'Speed' }, { id: 'memory', name: 'Memory' }, { id: 'tokenizers', name: 'Tokenizers' }, { id: 'method', name: 'Method' }]
/** Links to the six sections. The one being read is marked. */
export function SectionNav() {
  const box = useRef<HTMLUListElement>(null)
  const [on, setOn] = useState('')
  const [stuck, setStuck] = useState(false)
  useEffect(() => {
    let frame = 0
    const look = () => {
      frame = 0
      setStuck(box.current!.getBoundingClientRect().top < 72)
      const tops = parts.map(p => ({ id: p.id, top: document.getElementById(p.id)?.getBoundingClientRect().top ?? Infinity }))
      setOn(tops.filter(p => p.top <= 180).at(-1)?.id ?? '')
    }
    const soon = () => { frame ||= requestAnimationFrame(look) }
    look()
    addEventListener('scroll', soon, { passive: true })
    addEventListener('resize', soon)
    return () => { cancelAnimationFrame(frame); removeEventListener('scroll', soon); removeEventListener('resize', soon) }
  }, [])
  useEffect(() => { // keep the marked link in sight on a phone, without moving the page
    const ul = box.current!, a = ul.querySelector<HTMLElement>('[aria-current]')
    if (a) ul.scrollTo({ left: a.offsetLeft - (ul.clientWidth - a.offsetWidth) / 2, behavior: calm() ? 'instant' : 'smooth' })
  }, [on])
  return (
    <nav className={`bench-nav${stuck ? ' stuck' : ''}`} aria-label="Benchmark sections">
      <ul ref={box} className="wrap">{parts.map(p => <li key={p.id}><a href={to('benchmarks', p.id)} aria-current={on === p.id || undefined}>{p.name}</a></li>)}</ul>
    </nav>
  )
}
