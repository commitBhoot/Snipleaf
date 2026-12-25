import '../css/pages/home.css'
import type { CSSProperties, ReactNode } from 'react'
import answers from '../data/answers.json'
import { to } from '../router'
import { loghub } from './benchmarks/data'
import { Close } from './home/Close'
import { Features } from './home/Features'
import { Models, range } from './home/Models'
import { Notes } from './home/Notes'
import { Results } from './home/Results'
import { Winnow } from './home/Winnow'

const excerpt = answers.rows.find(r => r.short === 'Excerpt')!

/** What each public log saves, best at both ends and lowest in the middle, stretched so the differences show. */
const shares = loghub.map(l => 1 - l.after / l.before).sort((a, b) => b - a)
const low = shares.at(-1)!
const heights = shares.map(s => Math.round(18 + 74 * (s - low) / (shares[0] - low)))
const columns = [...heights.filter((_, i) => i % 2 === 0), ...heights.filter((_, i) => i % 2).reverse()]

function Part({ id, title, lead, children }: { id: string; title: ReactNode; lead?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className="wrap section" aria-labelledby={`${id}-h`}>
      <div className="section-head home-head"><h2 id={`${id}-h`}>{title}</h2>{lead && <p className="lead">{lead}</p>}</div>
      {children}
    </section>
  )
}

export default function Home() {
  return (
    <>
      <div className="home-top">
      <div className="home-columns" aria-hidden="true">{columns.map((h, i) => <i key={i} style={{ '--h': h, '--n': Math.min(i, columns.length - 1 - i) } as CSSProperties} />)}</div>
      <header className="wrap home-hero">
        <h1 tabIndex={-1}>Cut the tokens. <em>Keep the answer.</em></h1>
        <p className="lead">Shorter logs, JSON and code for any AI model.</p>
        <div className="buttons"><a className="button main big" href={to('playground')}>Try it on your text</a><a className="button big" href={to('benchmarks')}>See the benchmarks</a></div>
      </header>
      <div className="wrap home-show"><Winnow /></div>
      </div>

      <Part id="results" title={<>Far fewer tokens, <em>nearly the same score</em></>}><Results /></Part>
      <Part id="features" title={<>What it <em>does</em></>} lead="Measured results first, then how it gets them."><Features /></Part>
      <Part id="models" title={<>Works with <em>every model</em></>} lead={`Our samples shrink by ${range}, by each model's own count.`}><Models /></Part>
      <Part id="add" title={<>Add it in <em>two steps</em></>} lead="Run these in the project folder."><Notes /></Part>
      <Part id="questions" title="Questions">
        <div className="home-asks">
          <div><h3>What does it cost?</h3><p>Nothing. It runs on your computer. You still pay for the tokens you send.</p></div>
          <div><h3>Does my text leave the browser?</h3><p>Not on this site. In your own setup, the shortened text goes to your model.</p></div>
          <div><h3>Does it lose anything?</h3><p>Packed logs and JSON: no. Excerpts can miss the answer: {excerpt.shortRight} of {excerpt.questions} right, against {excerpt.fullRight} with the full text.</p></div>
          <div><h3>Does it work with Claude?</h3><p>Yes, through the MCP server. Claude's token counts are estimates.</p></div>
        </div>
      </Part>
      <Close />
    </>
  )
}
