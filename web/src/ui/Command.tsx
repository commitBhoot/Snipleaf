import { createContext, useContext } from 'react'
import { Copy } from './Code'

export type System = 'windows' | 'unix'
export const guess = (): System => /Win/.test(navigator.userAgent) ? 'windows' : 'unix'
export const Shell = createContext<{ system: System; choose(s: System): void }>({ system: 'unix', choose: () => {} })

/** A command that differs per system. {py} becomes the project's own Python. */
export function Command({ children, windows }: { children: string; windows?: string }) {
  const { system, choose } = useContext(Shell)
  const same = !windows && !children.includes('{py}')
  const text = (system === 'windows' ? windows ?? children : children).replaceAll('{py}', system === 'windows' ? '.venv\\Scripts\\python' : '.venv/bin/python')
  const option = (id: System, name: string) => <button type="button" className="plain" aria-pressed={system === id} onClick={() => choose(id)}>{name}</button>
  return (
    <div className="code">
      <div className="code-head">
        {same ? <span>Terminal</span> : <div className="systems" role="group" aria-label="Show the command for">{option('windows', 'PowerShell')}{option('unix', 'macOS, Linux')}</div>}
        <Copy text={text} />
      </div>
      <pre tabIndex={0} role="region" aria-label="Command"><code>{text}</code></pre>
    </div>
  )
}
