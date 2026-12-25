import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { onOpen } from '../chat'
import type { Topic } from '../talk'
import { answer, suggested, topic } from '../talk'

type Message = { from: 'you'; text: string } | { from: 'site'; topic: Topic | null }

export const Chat = memo(function Chat() {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [log, setLog] = useState<Message[]>([{ from: 'site', topic: topic('who') }])
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const timer = useRef(0)
  const back = useRef<HTMLElement | null>(null)

  const ask = useCallback((text: string, known?: Topic) => {
    setLog(l => [...l, { from: 'you', text }])
    setBusy(true)
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      setLog(l => [...l, { from: 'site', topic: known ?? answer(text) }])
      setBusy(false)
    }, 450)
  }, [])
  useEffect(() => onOpen(id => {
    back.current = document.activeElement as HTMLElement
    setOpen(true)
    if (id) ask(topic(id).ask, topic(id))
  }), [ask])
  // The button steps aside while someone scrolls down to read, and comes back when they scroll up
  const [away, setAway] = useState(false)
  useEffect(() => {
    let last = scrollY
    const move = () => {
      if (Math.abs(scrollY - last) < 12) return
      setAway(scrollY > last && scrollY > 80)
      last = scrollY
    }
    addEventListener('scroll', move, { passive: true })
    return () => removeEventListener('scroll', move)
  }, [])
  useEffect(() => { if (open) input.current?.focus({ preventScroll: true }) }, [open])
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }) }, [log, busy, open])
  const close = () => { setOpen(false); setTimeout(() => (back.current?.isConnected ? back.current : document.querySelector<HTMLElement>('.launcher'))?.focus({ preventScroll: true })) }

  const used = new Set(log.flatMap(m => m.from === 'site' && m.topic ? [m.topic.id] : []))
  const chips = suggested.filter(t => !used.has(t.id)).slice(0, 3)
  return (
    <>
      {!open && <button type="button" className="launcher" aria-label="Ask a question" title="Ask a question" data-away={away || undefined} onClick={e => { back.current = e.currentTarget; setOpen(true) }}>?</button>}
      <section className="chat" role="dialog" aria-label="Ask a question" hidden={!open} onKeyDown={e => { if (e.key === 'Escape') close() }}>
        <div className="chat-head">
          <div><h2>Questions</h2><p>Prepared answers about this project</p></div>
          <button type="button" className="chat-close" onClick={close} aria-label="Close chat"><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="m4 4 12 12M16 4 4 16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg></button>
        </div>
        <div ref={box} className="chat-log" role="log" aria-live="polite" tabIndex={0} aria-label="Conversation">
          {log.map((m, i) => m.from === 'you' ? <p key={i} className="you">{m.text}</p> : (
            <div key={i} className="reply">
              <p>{m.topic ? m.topic.say : "I don't have an answer for that. I only know this project, so try one of the questions below or use different words."}</p>
              {m.topic?.code && <pre tabIndex={0} aria-label="Commands">{m.topic.code}</pre>}
              {m.topic?.go && <a href={m.topic.go[0]} onClick={() => { if (innerWidth < 640) setOpen(false) }}>{m.topic.go[1]}</a>}
            </div>
          ))}
          {busy && <p className="reply typing" aria-label="Looking for the answer"><i /><i /><i /></p>}
        </div>
        <div className="chips" role="group" aria-label="Questions you can ask">{chips.map(c => <button key={c.id} type="button" disabled={busy} onClick={() => { input.current?.focus(); ask(c.ask, c) }}>{c.ask}</button>)}</div>
        <form onSubmit={e => {
          e.preventDefault()
          const text = input.current!.value.trim()
          if (!text || busy) return
          input.current!.value = ''
          ask(text)
        }}>
          <label className="sr-only" htmlFor="ask-q">Your question</label>
          <input ref={input} id="ask-q" type="text" maxLength={300} autoComplete="off" placeholder="Ask about this project" />
          <button type="submit" className="main">Ask</button>
        </form>
        <p className="hint">What you type stays in your browser.</p>
      </section>
    </>
  )
})
