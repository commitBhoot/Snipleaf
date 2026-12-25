import { useCallback, useEffect, useRef, useState } from 'react'
import type { Original, Run } from '../format'
import { num } from '../format'
import { samples } from '../data/samples'
import { engine } from '../engine'

/** In characters. A million takes about 3 seconds on our laptop at worst (JSON), measured in the browser. */
export const LIMIT = 1_000_000
/** Text brought along from another page. */
export const carry = { text: '' }
const PAUSE = 500
export type Sample = (typeof samples)[number]

/** Everything behind the playground: the text, the question, the budget, and one run of the real engine at a time. */
export function useRun() {
  const first = samples[0]
  const [brought] = useState(() => carry.text)
  useEffect(() => { carry.text = '' }, [])
  // The text lives in the textarea, not in React state, so typing stays quick in a very long document.
  const area = useRef<HTMLTextAreaElement>(null)
  const loaded = useRef(brought ? { name: '', head: '' } : { name: first.id, head: first.text.slice(0, 200) })
  const wait = useRef(0)
  const cache = useRef<Original | null>(null)
  const running = useRef<Promise<unknown>>(Promise.resolve())

  const [version, setVersion] = useState(0)
  const [sample, setSample] = useState<string | null>(brought ? null : first.id)
  const [question, setQuestion] = useState(brought ? '' : first.question)
  const [budget, setBudget] = useState(1500)
  const [original, setOriginal] = useState<Original | null>(null)
  const [run, setRun] = useState<Run | null>(null)
  const [busy, setBusy] = useState(true)
  const [progress, setProgress] = useState('Starting')
  const [problem, setProblem] = useState<{ text: string; retry: boolean } | null>(null)
  const [fileNote, setFileNote] = useState('')

  useEffect(() => {
    let live = true
    setBusy(true)
    const stop = (text: string, retry: boolean) => {
      setProblem({ text, retry })
      setBusy(false)
    }
    const go = async () => {
      const text = area.current!.value
      if (!text.trim() || text.length > LIMIT) {
        cache.current = null
        setOriginal(null)
        setRun(null)
        stop(text.length > LIMIT
          ? `That is ${num(text.length)} characters. The limit here is ${num(LIMIT)}, so nothing was run. Remove some of the text.`
          : 'Paste some text, drop a file or pick a sample to see a result.', false)
        return
      }
      setProblem(null)
      try {
        const ready = engine.load(setProgress)
        ready.catch(() => {}) // reported below, after the counts are on screen
        let source = cache.current
        if (source?.text !== text) {
          setOriginal(null)
          setRun(null)
          const counts = await engine.count(text)
          if (!live) return
          source = cache.current = { text, lines: text.split('\n').length, counts }
        }
        setOriginal(source)
        await ready
        // One run at a time: anything that went stale while waiting is dropped before it starts.
        await running.current
        if (!live) return
        setProgress('Choosing what to send')
        const { name, head } = loaded.current
        const job = engine.compress(text, question, budget, text.startsWith(head) ? name : '')
        running.current = job.catch(() => {})
        const out = await job
        if (!live) return
        const counts = await engine.count(out.text)
        if (!live) return
        setRun({ original: source, out, counts, budget })
        setBusy(false)
      } catch (e) {
        if (!live) return
        setRun(null)
        stop(e instanceof Error && e.message ? e.message : 'The engine stopped before it finished.', true)
      }
    }
    const timer = setTimeout(go, wait.current)
    wait.current = PAUSE
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [version, question, budget])

  const rerun = useCallback(() => {
    wait.current = 0
    setVersion(v => v + 1)
  }, [])

  const put = (text: string, name: string) => {
    area.current!.value = text
    area.current!.scrollTop = 0
    loaded.current = { name, head: text.slice(0, 200) }
    setFileNote('')
    rerun()
  }

  const pick = (s: Sample) => {
    setSample(s.id)
    setQuestion(s.question)
    put(s.text, s.id)
  }

  const open = async (file: File | undefined) => {
    if (!file) return
    const tooLong = `That file is over ${num(LIMIT)} characters, the limit here, so it was not opened. Try a smaller piece of it.`
    if (file.size > LIMIT * 3) return setFileNote(tooLong) // UTF-8 needs at most 3 bytes per character counted here
    let text: string
    try {
      text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    } catch {
      return setFileNote('That file could not be read as UTF-8 text.')
    }
    if (text.includes('\0')) return setFileNote('That does not look like a text file.')
    if (text.length > LIMIT) return setFileNote(tooLong)
    setSample(null)
    if (samples.some(s => s.question === question)) setQuestion('')
    put(text, file.name)
  }

  /** Call on every input event of the textarea. */
  const typed = () => { setSample(null); setFileNote(''); wait.current = PAUSE; setVersion(v => v + 1) }

  return {
    area, firstText: brought || first.text, typed, pick, open, rerun, sample, question, setQuestion, budget, setBudget,
    original, run: run && run.original === original ? run : null, busy, progress, problem, fileNote,
  }
}
