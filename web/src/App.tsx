import { Component, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ComponentType, ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { riseOnScroll, swap } from './motion'
import type { PageId, Place } from './router'
import { pages, place, to } from './router'
import { Chat } from './ui/Chat'
import { PageHead, Problem } from './ui/Parts'
import { Footer, TopBar } from './ui/Shell'

const titles: Record<PageId, string> = { home: 'Snipleaf: cut the tokens, keep the answer', playground: 'Playground', benchmarks: 'Benchmarks', how: 'How it works', about: 'About' }
const files: Record<PageId, () => Promise<{ default: ComponentType }>> = {
  home: () => import('./pages/Home'),
  playground: () => import('./pages/Playground'),
  benchmarks: () => import('./pages/Benchmarks'),
  how: () => import('./pages/How'),
  about: () => import('./pages/About'),
}
/** Pages that have arrived. A page is shown only once its file is here, so a transition never passes through a blank screen. */
const ready = new Map<PageId, ComponentType>()
const fetchPage = async (id: PageId) => { if (!ready.has(id)) ready.set(id, (await files[id]()).default) }

/** A page whose file cannot be loaded (offline, or replaced by a newer version) says so instead of leaving a blank screen. */
class Guard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed
      ? <div className="wrap section"><Problem onRetry={() => location.reload()}>This page could not be shown. Check your connection, then try again.</Problem></div>
      : this.props.children
  }
}

/** Title, focus for screen readers, reveal on scroll, and where the page starts. */
function Arrived({ page, part, first }: Place & { first: boolean }) {
  useLayoutEffect(() => {
    document.title = page === 'home' ? titles.home : `${titles[page]} | Snipleaf`
    if (!first) document.querySelector<HTMLElement>('main h1')?.focus({ preventScroll: true })
    if (!part) scrollTo({ top: 0, behavior: 'instant' })
    else document.getElementById(part)?.scrollIntoView({ behavior: 'instant' })
    return riseOnScroll(document.body)
  }, [page])
  return null
}

export function App() {
  const [now, setNow] = useState<Place & { failed?: boolean } | null>(null)
  const moves = useRef(0)
  useEffect(() => {
    let turn = 0
    let shown: PageId | null = null
    const go = async () => {
      const mine = ++turn
      const next = place()
      const part = next.part && document.getElementById(next.part)
      if (next.known && next.page === shown) {
        setNow(next)
        if (part) part.scrollIntoView()
        else if (!next.part) scrollTo({ top: 0 })
        return
      }
      let failed = false
      if (next.known) await fetchPage(next.page).catch(() => { failed = true })
      if (mine !== turn) return // another link was followed while this page was loading
      shown = next.known && !failed ? next.page : null
      const show = () => setNow({ ...next, failed })
      if (!moves.current++) show()
      else swap('page', () => flushSync(show))
    }
    void go()
    addEventListener('hashchange', go)
    // A link to the address already shown fires no hashchange
    const again = (e: MouseEvent) => {
      const a = (e.target as Element).closest?.('a')
      if (a?.hash.startsWith('#/') && a.hash === location.hash) void go()
    }
    document.addEventListener('click', again)
    // Fetch a page as soon as the pointer or keyboard reaches a link to it
    const early = (e: Event) => {
      const hash = (e.target as Element).closest?.('a')?.hash ?? ''
      const id = hash === '#/' ? 'home' : pages.find(p => p === hash.split('/')[1])
      if (id) fetchPage(id).catch(() => {})
    }
    document.addEventListener('pointerover', early)
    document.addEventListener('focusin', early)
    return () => {
      turn++
      removeEventListener('hashchange', go)
      document.removeEventListener('click', again)
      document.removeEventListener('pointerover', early)
      document.removeEventListener('focusin', early)
    }
  }, [])
  const View = now && ready.get(now.page)
  return (
    <>
      <TopBar page={now?.known ? now.page : null} />
      <main>
        {!now ? <div className="wrap section waiting"><p className="soft" role="status">Loading</p></div>
          : !now.known ? <PageHead title="That page does not exist"><a href={to('home')}>Go to the home page</a></PageHead>
          : now.failed || !View ? <div className="wrap section waiting"><Problem onRetry={() => location.reload()}>This page could not be loaded. Check your connection, then try again.</Problem></div>
          : (
            <Guard key={now.page}>
              <div className="page"><View /></div>
              <Arrived {...now} first={moves.current < 2} />
            </Guard>
          )}
      </main>
      <Footer />
      <Chat />
    </>
  )
}
