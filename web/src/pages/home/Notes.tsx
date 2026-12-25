import '@fontsource-variable/caveat'
import { Fragment, useState } from 'react'
import { repo } from '../../format'
import { useServer } from '../../people'
import { Copy } from '../../ui/Code'

type System = 'windows' | 'unix'
const commands: Record<System, [string, string]> = {
  windows: ['python -m venv .venv\n.venv\\Scripts\\python -m pip install -e engine', 'claude mcp add snipleaf \'--\' "$PWD\\.venv\\Scripts\\python.exe" -m snipleaf.server'],
  unix: ['python3 -m venv .venv\n.venv/bin/python -m pip install -e engine', 'claude mcp add snipleaf -- "$PWD/.venv/bin/python" -m snipleaf.server'],
}

function Step({ n, title, code }: { n: number; title: string; code: string }) {
  return (
    <li className="note"><div>
      <h3><span aria-hidden="true">{n}.</span> {title}</h3>
      <pre tabIndex={0} role="region" aria-label={`${title}, command`}><code>{code.split(/(\s)/).map((w, i) => w.trim() ? <span key={i}>{w}</span> : <Fragment key={i}>{w}</Fragment>)}</code></pre>
      <Copy text={code} label="Copy" />
    </div></li>
  )
}

/** The way in, as three sticky notes: two to copy and one that says what to do next. */
export function Notes() {
  const [system, setSystem] = useState<System>(() => /Windows/.test(navigator.userAgent) ? 'windows' : 'unix')
  const there = useServer()
  const [counted, setCounted] = useState(false)
  const [install, plain] = commands[system]
  const connect = there && counted ? plain.replace('mcp add ', `mcp add --env SNIPLEAF_PING=${location.origin}/api/ping --transport stdio `) : plain
  const pick = (id: System, name: string) => <button type="button" aria-pressed={system === id} onClick={() => setSystem(id)}>{name}</button>
  return (
    <>
      <div className="note-pick" role="group" aria-label="Show the commands for">{pick('windows', 'Windows')}{pick('unix', 'Mac, Linux')}</div>
      <ol className="notes">
        <Step n={1} title="Install it" code={install} />
        <Step n={2} title="Connect Claude Code" code={connect} />
        <li className="note"><div>
          <h3>Then just ask</h3>
          <p className="note-say">“Read incident.log. Why did checkout start failing?”</p>
          {repo && <a href={`${repo}/blob/main/docs/usage.md`} target="_blank" rel="noopener noreferrer">Read the docs</a>}
        </div></li>
      </ol>
      {there && <label className="note-count"><input type="checkbox" checked={counted} onChange={e => setCounted(e.target.checked)} />Count my setup. It sends a random number when it starts, never your text.</label>}
    </>
  )
}
