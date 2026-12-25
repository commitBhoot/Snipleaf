import type { ReactNode } from 'react'

const show = (s: string) => s === '' ? '▯' : s.replace(/ /g, '·').replace(/\r/g, '␍').replace(/\t/g, '⇥').replace(/\n/g, '↵')
/** A token as a keyboard key. Bone: sent. Dark and pressed: cut. Orange: the one that acts. */
export function Key({ children, state = 'kept', title }: { children: string; state?: 'kept' | 'cut' | 'act'; title?: string }) {
  return <span className={`key${state === 'kept' ? '' : ` ${state}`}`} title={title}>{show(children)}</span>
}

export function PageHead({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return <header className="wrap page-head"><h1 tabIndex={-1}>{title}</h1>{children && <div className="lead">{children}</div>}</header>
}

export function Section({ id, title, lead, children }: { id: string; title: string; lead?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className="wrap section" aria-labelledby={`${id}-h`}>
      <div className="section-head"><h2 id={`${id}-h`}>{title}</h2>{lead && <p className="lead">{lead}</p>}</div>
      {children}
    </section>
  )
}

export const Empty = ({ children }: { children: ReactNode }) => <div className="state">{children}</div>
export const Problem = ({ children, onRetry }: { children: ReactNode; onRetry?(): void }) => (
  <div className="state bad" role="alert"><p>{children}</p>{onRetry && <button type="button" onClick={onRetry}>Try again</button>}</div>
)
export const More = ({ title, children }: { title: string; children: ReactNode }) => <details className="more"><summary>{title}</summary><div>{children}</div></details>
