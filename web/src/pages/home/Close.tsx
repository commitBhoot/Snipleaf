import { useRef, useState } from 'react'
import { num } from '../../format'
import { to } from '../../router'
import { carry, LIMIT } from '../../ui/useRun'

/** The last call: a real box to paste into. The text goes to the playground with the reader. */
export function Close() {
  const area = useRef<HTMLTextAreaElement>(null)
  const [size, setSize] = useState(0)
  return (
    <section className="wrap section" aria-labelledby="close-h">
      <div className="close">
        <div className="close-say">
          <h2 id="close-h">Paste your <em>longest log</em></h2>
          <p className="lead">See how few of its tokens your question needs.</p>
          <ul>
            <li>Up to {num(LIMIT)} characters</li>
            <li>Stays in your browser</li>
            <li>Free, with no account</li>
          </ul>
        </div>
        <form onSubmit={e => { e.preventDefault(); carry.text = area.current!.value.trim() ? area.current!.value : ''; location.href = to('playground') }}>
          <label className="sr-only" htmlFor="close-text">Your log, JSON or code</label>
          <textarea id="close-text" ref={area} wrap="off" spellCheck={false} autoComplete="off" autoCapitalize="off" placeholder={'2026-06-11 03:11:03 ERROR payment-api checkout failed\n2026-06-11 03:11:04 INFO  gateway GET /api/cart 200\n…'} onInput={e => setSize(e.currentTarget.value.length)} />
          <div className="close-foot"><p className="num" data-over={size > LIMIT}>{size ? `${num(size)} characters` : 'A log, JSON or code'}</p><button type="submit" className="button main">Shorten it</button></div>
        </form>
      </div>
    </section>
  )
}
