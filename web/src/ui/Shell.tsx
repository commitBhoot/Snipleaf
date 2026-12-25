import { useEffect, useState } from 'react'
import { openChat } from '../chat'
import { contact, repo } from '../format'
import { isDark, switchTheme } from '../motion'
import type { PageId } from '../router'
import { to } from '../router'

const main: [PageId, string][] = [['playground', 'Playground'], ['benchmarks', 'Benchmarks'], ['how', 'How it works'], ['about', 'About']]
const Code = () => repo ? <a href={repo} target="_blank" rel="noopener noreferrer">GitHub</a> : null

/** The S is drawn, so it can be larger and curl at both ends. Links around it carry the name for screen readers. */
const S = 'M85.5 37.0 86.7 32.3 87.0 27.5 86.4 23.0 85.1 18.8 83.0 15.1 80.3 11.8 77.0 9.0 73.4 6.6 69.4 4.8 65.2 3.3 60.8 2.3 56.2 1.8 50.2 1.6 44.3 2.0 38.7 3.1 33.3 4.7 28.2 6.9 23.4 9.7 19.0 13.2 15.1 17.1 11.8 21.6 9.0 26.6 6.9 32.1 5.5 38.0 5.1 44.5 5.9 51.0 8.1 57.0 11.2 62.3 15.0 66.7 19.2 70.4 23.6 73.5 28.0 76.0 32.5 78.3 36.8 80.2 40.9 81.9 44.7 83.5 48.9 85.2 53.0 86.9 56.9 88.5 60.4 90.1 63.5 91.7 66.0 93.3 68.0 94.7 69.5 96.0 70.5 97.2 71.3 98.5 72.0 100.2 72.3 102.8 72.2 105.5 71.8 108.0 70.9 110.4 69.6 112.8 67.8 115.1 65.5 117.4 62.6 119.5 59.2 121.4 55.4 123.1 51.2 124.5 46.6 125.5 41.7 126.2 36.9 126.5 32.5 126.2 28.5 125.6 24.9 124.5 21.9 123.0 19.4 121.3 17.4 119.3 16.0 117.0 15.2 114.5 14.9 111.7 15.4 108.4 16.7 104.4 8.7 101.6 7.1 106.3 6.3 111.3 6.5 116.0 7.7 120.5 9.8 124.6 12.7 128.2 16.3 131.4 20.4 134.0 25.1 136.1 30.2 137.8 35.8 139.0 41.7 139.8 47.7 140.0 53.6 139.8 59.4 139.2 65.1 138.0 70.6 136.2 75.9 133.9 80.9 130.9 85.4 127.1 89.5 122.7 92.8 117.5 95.3 111.6 96.9 105.2 97.4 98.3 96.5 91.6 94.4 85.3 91.3 79.7 87.4 75.0 83.1 71.0 78.5 67.7 73.8 64.8 69.1 62.4 64.4 60.2 59.8 58.3 55.3 56.5 51.3 55.1 47.4 53.7 43.7 52.3 40.4 51.0 37.4 49.7 34.9 48.4 32.9 47.1 31.5 46.0 30.5 45.0 29.7 44.0 29.0 42.5 28.7 40.0 28.7 37.2 29.2 34.3 30.0 31.5 31.2 28.8 32.7 26.2 34.7 23.8 37.2 21.5 40.1 19.4 43.4 17.6 47.3 16.1 51.5 14.9 56.2 14.2 59.5 14.1 62.8 14.3 66.0 14.9 68.9 15.9 71.5 17.1 73.7 18.7 75.5 20.5 76.9 22.6 77.9 25.1 78.3 27.8 78.2 31.0 77.3 35.0Z'
const Name = () => <><svg viewBox="-3 -6 104 152" fill="currentColor" aria-hidden="true"><path d={S} /><circle cx="81.4" cy="36.0" r="11.5" /><circle cx="12.7" cy="103.0" r="11.5" /></svg><span className="sr-only">S</span>nip<span>leaf</span></>

function ThemeSwitch() {
  const [dark, setDark] = useState(isDark)
  return (
    <button type="button" className="icon plain" aria-label={dark ? 'Use the light look' : 'Use the dark look'} onClick={() => switchTheme(() => setDark(isDark()))}>
      <svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
        {dark ? <><circle cx="10" cy="10" r="3.6" /><path d="M10 1.8v2M10 16.2v2M1.8 10h2M16.2 10h2M4.2 4.2l1.4 1.4M14.4 14.4l1.4 1.4M4.2 15.8l1.4-1.4M14.4 5.6l1.4-1.4" /></> : <path d="M16.8 12.1A7.2 7.2 0 0 1 7.9 3.2a7.2 7.2 0 1 0 8.9 8.9Z" strokeLinejoin="round" />}
      </svg>
    </button>
  )
}

export function TopBar({ page }: { page: PageId | null }) {
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const f = () => setScrolled(scrollY > 8)
    f()
    addEventListener('scroll', f, { passive: true })
    return () => removeEventListener('scroll', f)
  }, [])
  const links = main.map(([id, name]) => <a key={id} href={to(id)} aria-current={page === id ? 'page' : undefined}>{name}</a>)
  return (
    <header className={`topbar${scrolled ? ' scrolled' : ''}`}>
      <button type="button" className="skip" onClick={() => document.querySelector<HTMLElement>('main h1')?.focus()}>Skip to content</button>
      <nav className="wrap" aria-label="Main">
        <a className="brand" aria-label="Snipleaf" href={to('home')} aria-current={page === 'home' ? 'page' : undefined}><Name /></a>
        <div className="links">{links}<Code /></div>
        <ThemeSwitch />
        <a className="button main" href={to('playground')}>Try it</a>
        <details className="menu" onKeyDown={e => { if (e.key === 'Escape') { e.currentTarget.open = false; e.currentTarget.querySelector('summary')!.focus() } }} onClick={e => { if ((e.target as Element).closest('a')) e.currentTarget.open = false }}>
          <summary className="button">Menu</summary>
          <div>{links}<Code /></div>
        </details>
      </nav>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="foot">
      <div className="wrap">
        <div>
          <a className="brand" aria-label="Snipleaf" href={to('home')}><Name /></a>
          <nav aria-label="Footer">{main.map(([id, name]) => <a key={id} href={to(id)}>{name}</a>)}<Code /><button type="button" className="plain" onClick={() => openChat()}>Ask a question</button></nav>
        </div>
        <div className="foot-legal">
          <p className="foot-by">Made by Praharsh Bhoot{contact.map(([name, address]) => <a key={name} href={address} target={address.startsWith('mailto:') ? undefined : '_blank'} rel="me noopener noreferrer">{name}</a>)}</p>
          <p>© 2026 Snipleaf. <a href="license.txt" target="_blank" rel="noopener noreferrer">MIT License</a></p>
          <p>Test data from <a href="https://rajpurkar.github.io/SQuAD-explorer/" target="_blank" rel="noopener noreferrer">SQuAD</a> and <a href="https://github.com/logpai/loghub" target="_blank" rel="noopener noreferrer">LogHub</a>.</p>
        </div>
      </div>
    </footer>
  )
}
