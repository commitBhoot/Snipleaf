import { flushSync } from 'react-dom'

/** Animation is on for everyone, whatever the device setting says. ?motion=off in the address turns it off for that visit. */
const still = new URLSearchParams(location.search).get('motion') === 'off'
document.documentElement.dataset.motion = still ? 'off' : 'on'
export const calm = () => still

/** Blocks below the first screen rise into place once, when they are scrolled to. Text is never hidden without this script. */
export function riseOnScroll(root: HTMLElement): () => void {
  if (calm() || !('IntersectionObserver' in window)) return () => {}
  const blocks = [...root.querySelectorAll<HTMLElement>('main .page > section > *')]
    .filter(el => el.getBoundingClientRect().top > innerHeight)
  const timers: number[] = []
  const seen = new IntersectionObserver(entries => {
    const shown = entries.filter(e => e.isIntersecting)
    // A jump down the page skips blocks: show those at once, so none is blank when scrolling back up.
    const first = Math.min(...shown.map(e => blocks.indexOf(e.target as HTMLElement)))
    for (const el of blocks.slice(0, Number.isFinite(first) ? first : 0)) {
      if (el.dataset.rise === 'wait') { seen.unobserve(el); delete el.dataset.rise }
    }
    shown.forEach((e, i) => {
      const el = e.target as HTMLElement
      seen.unobserve(el)
      el.style.setProperty('--wait', `${Math.min(i, 3) * 90}ms`)
      el.dataset.rise = 'in'
      timers.push(window.setTimeout(() => { delete el.dataset.rise; el.style.removeProperty('--wait') }, 1500))
    })
  }, { rootMargin: '0px 0px -10% 0px' })
  for (const el of blocks) { el.dataset.rise = 'wait'; seen.observe(el) }
  return () => {
    seen.disconnect()
    timers.forEach(clearTimeout)
    for (const el of blocks) delete el.dataset.rise
  }
}

/** Runs a change of the page as one smooth transition, or at once when motion is off or the browser cannot. */
export function swap(kind: 'page' | 'theme', change: () => void) {
  if (calm() || !document.startViewTransition || document.visibilityState === 'hidden') return change()
  document.documentElement.dataset.swap = kind
  const t = document.startViewTransition(change)
  t.ready.catch(() => {}) // skipped by a newer transition: the change itself still happens
  t.finished.finally(() => { if (document.documentElement.dataset.swap === kind) delete document.documentElement.dataset.swap })
}

const THEME = 'theme'
const root = document.documentElement
const wanted = new URLSearchParams(location.search).get(THEME)
const paint = (dark: boolean) => {
  root.dataset.theme = dark ? 'dark' : 'light'
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#080808' : '#ffffff')
}
paint((wanted ?? (() => { try { return localStorage.getItem(THEME) } catch { return null } })()) !== 'light')
export const isDark = () => root.dataset.theme === 'dark'
export function switchTheme(after: () => void) {
  swap('theme', () => {
    paint(!isDark())
    try { localStorage.setItem(THEME, isDark() ? 'dark' : 'light') } catch { /* storage is blocked */ }
    flushSync(after)
  })
}
