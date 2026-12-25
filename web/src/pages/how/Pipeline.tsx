import { useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { num } from '../../format'
import { calm } from '../../motion'
import { BarList, Chart, Table } from '../../ui/Chart'
import { More } from '../../ui/Parts'
import type { Sample } from './data'
import { data, ms, perf, samples, speed } from './data'
import type { Edge } from './Flow'
import { Flow, at } from './Flow'

type StepId = 'input' | 'detect' | 'pack' | 'fits' | 'outline' | 'totals' | 'select' | 'output'
interface Step {
  id: StepId; name: string; box: Parameters<typeof at>[0]; stages: string[]
  short(s: Sample): string
  takes: string; gives: string; keeps: string; source: string; calls: string
  here(s: Sample): ReactNode
}

const tokens = (n: number) => `${num(n)} tokens`
const list = (names: string[]) => names.join(', ')

const steps: Step[] = [
  {
    id: 'input', name: 'Text and question', box: { wide: [0, 60, 14, 92], narrow: [0, 0, 74, 84] }, stages: ['Count tokens'],
    short: s => tokens(s.before),
    takes: 'The whole text, a question, a token budget and a file name.', gives: 'The size of the text in tokens.', keeps: 'The text is not cleaned or changed on the way in.',
    source: 'router.py', calls: 'compress, count',
    here: s => <>{num(s.lines)} lines, {tokens(s.before)}. The time covers all counting in the call.</>,
  },
  {
    id: 'detect', name: 'Detect type', box: { wide: [18.5, 60, 13, 92], narrow: [0, 112, 74, 84] }, stages: ['Detect type'],
    short: s => ({ log: 'log', json: 'JSON', text: 'code or prose' })[s.kind]!,
    takes: 'The text and its file name.', gives: 'One of three kinds: log, JSON, or text.', keeps: 'It says JSON only when the text parses.',
    source: 'router.py', calls: 'detect',
    here: s => s.kind === 'log' ? <>The ending <code>.log</code> decides. Without one, it looks for repeating line shapes.</> : s.kind === 'json' ? <>The text starts with a bracket and parses.</> : <>The ending <code>.py</code> decides.</>,
  },
  {
    id: 'pack', name: 'Pack and verify', box: { wide: [36, 60, 13, 92], narrow: [0, 224, 74, 84] }, stages: ['Pack and verify'],
    short: s => tokens(s.packed!),
    takes: 'A log or JSON.', gives: 'The same content with repeats stored once.', keeps: 'It is unpacked and compared first. If it differs, or saves nothing, the original goes on.',
    source: 'pack.py', calls: 'pack_log, pack_json, _checked',
    here: s => s.packed === null ? <>Not used: code and prose have no repeating records to store once.</> : <>{num(s.before)} tokens become {num(s.packed)}, with nothing lost.</>,
  },
  {
    id: 'fits', name: 'Fits the budget?', box: { wide: [53.5, 60, 12, 92], narrow: [0, 336, 74, 84] }, stages: [],
    short: s => `${num(s.size)} ${s.fits ? '≤' : '>'} ${num(data.budget)}`,
    takes: 'The packed text, or the original if it was not packed.', gives: 'Yes or no.', keeps: 'On yes, everything is sent. Only a no can lose anything.',
    source: 'router.py', calls: 'compress',
    here: s => s.fits ? <>Yes. {tokens(s.size)} is within {num(data.budget)}.</> : <>No. {tokens(s.size)} is over {num(data.budget)}, so parts must go.</>,
  },
  {
    id: 'outline', name: 'Outline', box: { wide: [68, 184, 15, 88], narrow: [12, 474, 68, 84] }, stages: [],
    short: () => '',
    takes: 'JSON that is too big even when packed.', gives: 'The number of records, every field name and two samples.', keeps: 'Never over the budget. If it is no smaller than the packed text, selection runs instead.',
    source: 'pack.py', calls: 'describe_json, _fit',
    here: () => <>None of the three samples needs it here. With a budget of {data.outline.budget}, {data.outline.file} ends as an outline of {tokens(data.outline.after)}.</>,
  },
  {
    id: 'totals', name: 'Totals and alerts', box: { wide: [68, 290, 15, 88], narrow: [12, 612, 68, 84] }, stages: ['Count log levels', 'Collect alerts'],
    short: s => tokens(s.digest!),
    takes: 'The original log.', gives: 'Lines per level, and each kind of warning or error once.', keeps: 'Alerts take at most two fifths of the budget. The rarest kinds go first.',
    source: 'router.py', calls: 'totals, alerts',
    here: s => s.totals ? <>{s.totals}. {s.kinds} kinds of alert.</> : <>Only logs pass through here.</>,
  },
  {
    id: 'select', name: 'Select', box: { wide: [68, 396, 15, 88], narrow: [12, 750, 68, 84] }, stages: ['Rank and select'],
    short: s => tokens(s.selected!),
    takes: 'The original text, the question and what is left of the budget.', gives: 'The passages that match, with line numbers.', keeps: 'Every passage is an exact copy, and together they stay within the budget.',
    source: 'select.py', calls: 'select',
    here: s => s.selected ? <>{num(s.keptLines!)} of {num(s.lines)} lines kept.</> : <>Not used: the packed text fits.</>,
  },
  {
    id: 'output', name: 'Text for the model', box: { wide: [87, 60, 13, 92], narrow: [0, 888, 100, 84] }, stages: [],
    short: s => tokens(s.after),
    takes: 'The result of the path that was taken.', gives: list(['text', 'method', 'before', 'after', 'lossless']) + '.', keeps: 'lossless is true only when everything was sent.',
    source: 'router.py', calls: 'Result',
    here: s => <>{num(s.before)} tokens became {num(s.after)}. Method <code>{s.method}</code>, lossless <code>{s.lossless ? 'True' : 'False'}</code>.</>,
  },
]

const edges: (Edge & { from: StepId; to: StepId })[] = [
  { id: 'a', from: 'input', to: 'detect', wide: [[14, 106], [18.5, 106]], narrow: [[37, 84], [37, 112]] },
  { id: 'b', from: 'detect', to: 'pack', wide: [[31.5, 106], [36, 106]], narrow: [[37, 196], [37, 224]] },
  { id: 'c', from: 'pack', to: 'fits', wide: [[49, 106], [53.5, 106]], narrow: [[37, 308], [37, 336]] },
  { id: 'd', from: 'detect', to: 'fits', label: 'Code and prose', labelAt: { wide: [36, 4], narrow: [82, 236] }, wide: [[25, 60], [25, 28], [59.5, 28], [59.5, 60]], narrow: [[74, 154], [79, 154], [79, 362], [74, 362]] },
  { id: 'e', from: 'fits', to: 'output', label: 'Yes', labelAt: { wide: [67, 82], narrow: [77, 372] }, wide: [[65.5, 106], [87, 106]], narrow: [[74, 396], [96, 396], [96, 888]] },
  { id: 'f', from: 'fits', to: 'outline', label: 'No, JSON', labelAt: { wide: [60.4, 205], narrow: [12, 450] }, wide: [[59.5, 152], [59.5, 228], [68, 228]], narrow: [[5, 420], [5, 516], [12, 516]] },
  { id: 'g', from: 'fits', to: 'totals', label: 'No, log', labelAt: { wide: [60.4, 311], narrow: [12, 588] }, wide: [[59.5, 152], [59.5, 334], [68, 334]], narrow: [[5, 420], [5, 654], [12, 654]] },
  { id: 'h', from: 'fits', to: 'select', label: 'No, text', labelAt: { wide: [60.4, 417], narrow: [12, 726] }, wide: [[59.5, 152], [59.5, 440], [68, 440]], narrow: [[5, 420], [5, 792], [12, 792]] },
  { id: 'i', from: 'totals', to: 'select', wide: [[75.5, 378], [75.5, 396]], narrow: [[56, 696], [56, 750]] },
  { id: 'j', from: 'outline', to: 'output', wide: [[83, 228], [93.5, 228], [93.5, 152]], narrow: [[80, 516], [96, 516], [96, 888]] },
  { id: 'k', from: 'select', to: 'output', wide: [[83, 440], [93.5, 440], [93.5, 152]], narrow: [[80, 792], [96, 792], [96, 888]] },
]

/** The steps one sample passes through, in the order router.compress takes them. */
const path = (s: Sample): StepId[] => [
  'input', 'detect', ...(s.packed === null ? [] : ['pack' as const]), 'fits',
  ...(s.fits ? [] : s.kind === 'log' ? ['totals' as const, 'select' as const] : ['select' as const]), 'output',
]
const same = (a: StepId[], b: StepId[]) => { let n = 0; while (n < a.length && a[n] === b[n]) n++; return n }

export function Pipeline() {
  const [now, setNow] = useState({ sample: samples[0], from: 0 })
  const [open, setOpen] = useState<StepId>('pack')
  const panel = useRef<HTMLDivElement>(null)
  const s = now.sample
  const way = path(s)
  const timing = speed(s.id)
  const stage = (names: string[]) => timing.stages.filter(x => names.includes(x.stage)).reduce((sum, x) => sum + x.ms, 0)
  const order = (i: number) => Math.max(0, i - now.from)
  const step = steps.find(x => x.id === open)!
  const place = way.indexOf(open)

  /** Below the wide layout the explanation sits under the diagram, so a tap brings it into view. */
  const tap = (id: StepId) => {
    setOpen(id)
    if (matchMedia('(max-width: 1079px)').matches) requestAnimationFrame(() => panel.current?.scrollIntoView({ block: 'center', behavior: calm() ? 'auto' : 'smooth' }))
  }

  const choose = (next: Sample) => {
    setNow({ sample: next, from: Math.max(0, same(way, path(next)) - 1) })
    if (!path(next).includes(open)) setOpen('fits')
  }

  return (
    <>
      <div className="arch-pick">
        <div className="buttons" role="group" aria-label="Sample file">
          {samples.map(x => <button key={x.id} type="button" aria-pressed={x === s} onClick={() => choose(x)}>{x.id}</button>)}
        </div>
        <p className="soft">“{s.question}” <span className="hint">Budget {num(data.budget)} tokens</span></p>
      </div>

      <Flow height={{ wide: 484, narrow: 972 }} summary={`The path of ${s.id}: ${way.map(id => steps.find(x => x.id === id)!.name).join(', then ')}`}
        edges={edges.map(e => { const i = way.indexOf(e.from); return { ...e, lit: i >= 0 && way[i + 1] === e.to, order: order(i) } })}>
        {steps.map(x => {
          const i = way.indexOf(x.id)
          const time = stage(x.stages)
          return (
            <button key={x.id} type="button" className={i < 0 ? 'arch-step' : 'arch-step lit'} aria-pressed={open === x.id} aria-controls="arch-explain" style={{ ...at(x.box), '--wait': `${order(i) * 200}ms` } as CSSProperties}
              onFocus={() => setOpen(x.id)} onClick={() => tap(x.id)}>
              <b>{x.name}</b>
              <span>{i < 0 ? 'Not used here' : x.short(s)}</span>
              {i >= 0 && time > 0 && <small>{ms(time)}</small>}
            </button>
          )
        })}
        <div className="arch-explain" id="arch-explain" ref={panel}>
          <div className="arch-explain-head">
            <h3>{step.name}</h3>
            <div>
              <button type="button" className="plain" disabled={place <= 0} onClick={() => setOpen(way[place - 1])}>Back</button>
              <button type="button" className="plain" disabled={place === way.length - 1} onClick={() => setOpen(way[place < 0 ? way.indexOf('fits') : place + 1])}>Next</button>
            </div>
          </div>
          <div aria-live="polite" className="arch-explain-body" key={open}>
            <p className="arch-here">{step.here(s)}</p>
            <p className="soft">{step.keeps}</p>
          </div>
          <More title="In, out and code">
            <dl className="arch-dl">
              <div><dt>Takes</dt><dd>{step.takes}</dd></div>
              <div><dt>Gives</dt><dd>{step.gives}</dd></div>
              <div><dt>Code</dt><dd><code>{step.source}</code> {step.calls}</dd></div>
            </dl>
          </More>
        </div>
      </Flow>

      <div className="arch-grid arch-charts">
        <Chart title={`From original to sent, ${s.id}`} note="Packing alone is lossless."
          table={<Table head={['Text', 'Tokens']} rows={sizes(s).map(r => [r.name, num(r.value)])} />}>
          <BarList names={110} room={70} rows={sizes(s).map(r => ({ id: r.name, name: r.name, bars: [{ series: 'Tokens', value: r.value, text: num(r.value), color: r.color }] }))} />
        </Chart>
        <Chart title={`Where ${ms(timing.latency.p50)} goes`} note={`Median of ${timing.latency.runs} calls on one laptop`}
          table={<Table caption={perf.machine.cpu.replace(/\(.*?\)/g, "")} head={["Step", "Time"]} rows={timing.stages.map(r => [r.stage, ms(r.ms)])} />}>
          <BarList names={140} room={76} rows={timing.stages.filter(r => r.stage !== 'Other').map(r => ({ id: r.stage, name: r.stage, bars: [{ series: 'Time', value: r.ms, text: ms(r.ms), color: 'var(--c-ours)' }] }))} />
        </Chart>
      </div>
    </>
  )
}

const sizes = (s: Sample) => [
  { name: 'Original', value: s.before, color: 'var(--c-other)' },
  ...(s.packed === null ? [] : [{ name: 'Packed', value: s.packed, color: 'var(--c-ours)' }]),
  { name: 'Budget', value: data.budget, color: 'var(--c-rest)' },
  { name: 'Sent', value: s.after, color: 'var(--c-ours)' },
]
