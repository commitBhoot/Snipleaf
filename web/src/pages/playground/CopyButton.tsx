import { useEffect, useRef, useState } from 'react'

/** Copies text that may still have to be worked out. */
async function put(make: () => string | Promise<string>) {
  const text = make()
  if (typeof text === 'string') return navigator.clipboard.writeText(text)
  // The browser only allows copying right after a click, so it is given the promise and not the finished text.
  if ('ClipboardItem' in window && navigator.clipboard.write) {
    try {
      return await navigator.clipboard.write([new ClipboardItem({ 'text/plain': text.then(t => new Blob([t], { type: 'text/plain' })) })])
    } catch { /* an older browser that does not take promises */ }
  }
  return navigator.clipboard.writeText(await text)
}

export function CopyButton({ make, children, disabled, main = false }: { make: () => string | Promise<string>; children: string; disabled?: boolean; main?: boolean }) {
  const [said, setSaid] = useState('')
  const timer = useRef(0)
  useEffect(() => () => clearTimeout(timer.current), [])
  const copy = async () => {
    clearTimeout(timer.current)
    try {
      await put(make)
      setSaid('Copied')
    } catch {
      setSaid('Could not copy')
    }
    timer.current = window.setTimeout(() => setSaid(''), 1800)
  }
  return (
    <button type="button" className={main ? 'main' : undefined} disabled={disabled} onClick={copy}>
      <span className="play-swap"><span data-off={!!said}>{children}</span><span aria-live="polite" data-off={!said}>{said}</span></span>
    </button>
  )
}
