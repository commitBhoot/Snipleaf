import { useId, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'

export interface Tab { id: string; name: string; body: ReactNode }
/** Pass `on` and `onChange` to control it from outside; otherwise it keeps its own state. Hidden panels stay mounted only with `keep`. */
export function Tabs({ label, tabs, on, onChange, keep = false }: { label: string; tabs: Tab[]; on?: string; onChange?(id: string): void; keep?: boolean }) {
  const [own, setOwn] = useState(tabs[0].id)
  const base = useId()
  const now = on ?? own
  const set = (id: string) => { setOwn(id); onChange?.(id) }
  const keys = (e: KeyboardEvent) => {
    const i = tabs.findIndex(t => t.id === now)
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key]
    if (next === undefined) return
    e.preventDefault()
    const id = tabs[(next + tabs.length) % tabs.length].id
    set(id)
    document.getElementById(`${base}-t-${id}`)?.focus()
  }
  return (
    <div className="tabs">
      <div className="tablist" role="tablist" aria-label={label} onKeyDown={keys}>
        {tabs.map(t => <button key={t.id} id={`${base}-t-${t.id}`} type="button" role="tab" aria-selected={now === t.id} aria-controls={`${base}-p-${t.id}`} tabIndex={now === t.id ? 0 : -1} onClick={() => set(t.id)}>{t.name}</button>)}
      </div>
      {tabs.map(t => <div key={t.id} id={`${base}-p-${t.id}`} className="panel" role="tabpanel" aria-labelledby={`${base}-t-${t.id}`} hidden={now !== t.id}>{(keep || now === t.id) && t.body}</div>)}
    </div>
  )
}
