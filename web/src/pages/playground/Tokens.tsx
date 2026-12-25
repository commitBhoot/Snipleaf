import { Fragment, memo, useEffect, useMemo, useState } from 'react'
import type { KeyboardEvent, SyntheticEvent } from 'react'
import type { Original, Run } from '../../format'
import { num } from '../../format'
import type { Inspection, TokenizerInfo } from '../../engine/types'
import { Empty, Problem } from '../../ui/Parts'
import { CopyButton } from './CopyButton'
import type { Row } from './pieces'
import { everything, length, look, milliseconds, rows } from './pieces'

export interface View { of: 'original' | 'sent'; as: 'text' | 'ids' }

export function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: [T, string][]; value: T; onChange(v: T): void }) {
  return (
    <div className="play-choice" role="group" aria-label={label}>
      {options.map(([id, name]) => <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{name}</button>)}
    </div>
  )
}

const Token = memo(function Token({ row, i, ids, on }: { row: Row; i: number; ids: boolean; on: boolean }) {
  return (
    <span role="option" aria-selected={on} tabIndex={on ? 0 : -1} aria-label={row.say} data-i={i} data-n={row.ids.length > 1 ? row.ids.length : undefined} className="play-token">
      {ids ? row.ids.join(' ') : row.mark}
    </span>
  )
})

/** The key straight above or below: the nearest one on the closest line in that direction. */
function beside(from: HTMLElement, down: boolean) {
  let best: HTMLElement | null = null
  let line = 0
  let gap = 0
  const middle = (el: HTMLElement) => el.offsetLeft + el.offsetWidth / 2
  for (let el = from as Element | null; el; el = down ? el.nextElementSibling : el.previousElementSibling) {
    if (!(el instanceof HTMLElement) || el.dataset.i === undefined || el.offsetTop === from.offsetTop) continue
    if (best && el.offsetTop !== line) break
    const d = Math.abs(middle(el) - middle(from))
    if (!best || d < gap) [best, line, gap] = [el, el.offsetTop, d]
  }
  return best
}

const Keys = memo(function Keys({ list, ids, label }: { list: Row[]; ids: boolean; label: string }) {
  const [picked, setAt] = useState(0)
  const at = Math.min(picked, list.length - 1)
  const row = list[at]
  const pick = (e: SyntheticEvent) => {
    const el = (e.target as Element).closest<HTMLElement>('[data-i]')
    if (el) setAt(Number(el.dataset.i))
  }
  const keys = (e: KeyboardEvent<HTMLElement>) => {
    const from = (e.target as Element).closest<HTMLElement>('[data-i]')
    if (!from) return
    const i = Number(from.dataset.i)
    const box = e.currentTarget
    const place = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: list.length - 1 }[e.key]
    const to = e.key === 'ArrowDown' || e.key === 'ArrowUp' ? beside(from, e.key === 'ArrowDown')
      : place === undefined ? undefined : box.querySelector<HTMLElement>(`[data-i="${place}"]`)
    if (to === undefined) return
    e.preventDefault()
    to?.focus()
  }
  const split = row.ids.length > 1
  return (
    <div className="play-inspect">
      <div className="play-keys" role="listbox" aria-label={label} onPointerOver={pick} onFocus={pick} onKeyDown={keys}>
        {list.map((r, i) => <Fragment key={i}><Token row={r} i={i} ids={ids} on={i === at} />{r.text.includes('\n') && <br />}</Fragment>)}
      </div>
      <dl className="play-detail">
        <div className="play-wide"><dt>Token {num(row.first)}{split && ` to ${num(row.first + row.ids.length - 1)}`}</dt><dd><code>{row.mark}</code></dd></div>
        <div><dt>{split ? 'Ids' : 'Id'}</dt><dd>{row.ids.join(', ')}</dd></div>
        <div><dt>{row.chars === 1 ? 'Character' : 'Characters'}</dt><dd>{num(row.from)}{row.chars > 1 && ` to ${num(row.from + row.chars - 1)}`}</dd></div>
        <div><dt>Length</dt><dd>{num(row.bytes)} {row.bytes === 1 ? 'byte' : 'bytes'}</dd></div>
      </dl>
    </div>
  )
})

export const Tokens = memo(function Tokens({ original, run, stale, working, tokenizer, view, onView }: {
  original: Original | null; run: Run | null; stale: boolean; working: boolean; tokenizer: TokenizerInfo; view: View; onView(v: View): void
}) {
  const [got, setGot] = useState<{ source: object; id: string; data: Inspection | null } | null>(null)
  const [tries, setTries] = useState(0)
  const source = view.of === 'sent' ? run : original
  const text = view.of === 'sent' ? run?.out.text : original?.text
  const { id } = tokenizer

  useEffect(() => {
    if (!source || text === undefined) return
    let live = true
    look(source, text, id).then(
      data => live && setGot({ source, id, data }),
      () => live && setGot({ source, id, data: null }),
    )
    return () => { live = false }
  }, [source, text, id, tries])

  const now = got && got.source === source && got.id === id ? got : null
  const failed = now && !now.data
  // Until the new keys arrive the old ones stay, dimmed, so the pane does not blink.
  const data = source && !failed ? got?.data ?? null : null
  const old = stale || !now
  const list = useMemo(() => data && rows(data.pieces), [data])
  const total = useMemo(() => text === undefined ? 0 : length(text), [text])
  const drawn = list?.length ? list[list.length - 1].first + list[list.length - 1].ids.length - 1 : 0
  const split = list?.some(r => r.ids.length > 1)
  const all = (make: (pieces: Inspection['pieces']) => unknown) => async () => JSON.stringify(make(await everything(source!, text!, id)))

  return (
    <div className="play-tokens">
      <div className="play-bar">
        <Choice label="Which text" value={view.of} options={[['original', 'Original'], ['sent', 'Sent']]} onChange={of => onView({ ...view, of })} />
        <Choice label="Show tokens as" value={view.as} options={[['text', 'Text'], ['ids', 'Ids']]} onChange={as => onView({ ...view, as })} />
        <span className="play-gap" />
        <CopyButton disabled={old || !data} make={all(pieces => pieces.flatMap(p => p.ids))}>Copy ids</CopyButton>
        <CopyButton disabled={old || !data} make={all(pieces => pieces.map(p => p.text))}>Copy pieces</CopyButton>
      </div>
      {failed ? <Problem onRetry={() => { setGot(null); setTries(n => n + 1) }}>This tokenizer could not be loaded.</Problem>
        : !source || !list || !data ? <Empty>{working || source ? 'Cutting the text into tokens' : 'Nothing to cut yet.'}</Empty>
        : !list.length ? <Empty>There are no tokens in this text.</Empty> : (
        <div className={`play-fade${old ? ' play-old' : ''}`} aria-busy={old}>
          <dl className="play-facts">
            <div><dt>Tokens</dt><dd>{num(data.total)}</dd></div>
            <div><dt>Characters per token</dt><dd>{now ? (total / data.total).toFixed(2) : '…'}</dd></div>
            <div><dt>Vocabulary</dt><dd>{num(tokenizer.vocab)}</dd></div>
            <div><dt>Encoded on this device in</dt><dd>{milliseconds(data.ms)}</dd></div>
          </dl>
          <Keys key={`${got!.id} ${view.of} ${view.as} ${data.total}`} list={list} ids={view.as === 'ids'} label={`${drawn < data.total ? `First ${num(drawn)}` : `All ${num(drawn)}`} tokens`} />
          <p className="hint">
            {drawn < data.total ? `Showing the first ${num(drawn)}. Copy takes all ${num(data.total)}. ` : ''}
            · is a space, ↵ a line break, ⇥ a tab.
            {split && (id === 'mistral7b' && list[0].ids.length > 1 ? ' A small number means one key holds several tokens. Mistral 7B puts a space in front of every text.' : ' A small number means one character took several tokens.')}
          </p>
        </div>
      )}
    </div>
  )
})
