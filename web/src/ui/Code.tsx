import { useEffect, useRef, useState } from 'react'

export function Copy({ text, label = 'Copy' }: { text: string | (() => string); label?: string }) {
  const [said, setSaid] = useState('')
  const timer = useRef(0)
  useEffect(() => () => clearTimeout(timer.current), [])
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(typeof text === 'string' ? text : text())
      setSaid('Copied')
    } catch {
      setSaid('Copy blocked')
    }
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setSaid(''), 1800)
  }
  return <button type="button" className="plain" onClick={copy}><span aria-live="polite">{said || label}</span></button>
}

type Language = 'python' | 'shell' | 'json' | 'text'
const rules: Record<Language, RegExp | null> = {
  python: /(#.*)|("""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|\b(from|import|def|return|for|in|if|else|elif|with|as|class|not|and|or|None|True|False|print|while|try|except|raise|lambda)\b|\b([A-Za-z_]\w*)(?=\()/g,
  shell: /(^\s*#.*)|("(?:\\.|[^"\\])*"|'[^']*')|(\s--?[\w-]+)|(^\s*[\w./-]+)/gm,
  json: /(\/\/.*)|("(?:\\.|[^"\\])*"(?!\s*:))|\b(true|false|null|-?\d[\d.eE+-]*)\b|("(?:\\.|[^"\\])*")/g,
  text: null,
}
function paint(code: string, language: Language) {
  const rule = rules[language]
  if (!rule) return code
  const out = []
  let at = 0
  for (const m of code.matchAll(rule)) {
    if (m.index > at) out.push(code.slice(at, m.index))
    out.push(<span key={m.index} className={m[1] ? 'c' : m[2] ? 's' : m[3] ? 'k' : 'f'}>{m[0]}</span>)
    at = m.index + m[0].length
  }
  out.push(code.slice(at))
  return out
}

export function Code({ children, language = 'text', title }: { children: string; language?: Language; title?: string }) {
  const name = title ?? { python: 'Python', shell: 'Terminal', json: 'JSON', text: 'Text' }[language]
  return (
    <div className="code">
      <div className="code-head"><span>{name}</span><Copy text={children} /></div>
      <pre tabIndex={0} role="region" aria-label={name}><code>{paint(children, language)}</code></pre>
    </div>
  )
}
