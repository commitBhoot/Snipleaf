import { useEffect, useState } from 'react'

/** Copies of the site without a server (GitHub Pages, Vercel, a Hugging Face Space) cannot count, so they do not try. */
const alone = /\.(github\.io|vercel\.app|hf\.space)$/.test(location.hostname)

/** Counts the visit, and tells whether there is a server that can count MCP setups too. */
const visit: Promise<boolean> = alone ? Promise.resolve(false) : fetch('/api/visit', { method: 'POST' }).then(r => r.ok, () => false)

export function useServer() {
  const [there, setThere] = useState(false)
  useEffect(() => { visit.then(setThere) }, [])
  return there
}
