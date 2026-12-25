import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import '../css/pages/about.css'
import { num, repo, saved } from '../format'
import answers from '../data/answers.json'
import benchmarks from '../data/benchmarks.json'
import { to } from '../router'
import { BarList, Chart, Table } from '../ui/Chart'
import { Code } from '../ui/Code'
import { Key, More, PageHead } from '../ui/Parts'
import { Command, guess, Shell } from '../ui/Command'
import type { System } from '../ui/Command'

const never: [string, string][] = [
  ['reword', 'Excerpts stay word for word'],
  ['train', 'The model stays as it is'],
  ['tokenize', 'Tokenizers are fixed'],
  ['guess', 'No match gives an outline'],
]

const checked = `def _checked(text, packed, ok):
    """packed, if it decodes correctly (ok()), is encodable,
    and saves tokens; else None."""
    try:
        packed.encode("utf-8")
        return packed if ok() and count(packed) < count(text) else None
    except (ValueError, IndexError, KeyError, RecursionError):
        return None`

const weakest = benchmarks.loghub.reduce((a, b) => b.after / b.before > a.after / a.before ? b : a)
const best = benchmarks.loghub.reduce((a, b) => b.after / b.before < a.after / a.before ? b : a)

const folders: [string, string][] = [
  ['engine/', 'Python package, MCP'],
  ['server/', 'Agent and HTTP API'],
  ['web/', 'This site'],
  ['bench/', 'Measurements'],
  ['examples/', 'Local model script'],
  ['scripts/', 'Site data, publishing'],
]

const gaps: [string, string][] = [
  ['Meaning', 'Matching is mainly by words.'],
  ['Totals', 'Excerpts cannot answer “how many”.'],
  ['Claude', 'Tested with a stand-in, not a real key.'],
  ['Token counts', 'Estimates for Claude.'],
  ['Hosting', 'Render’s proxy setting is unconfirmed.'],
  ['Accuracy', `Excerpts got ${answers.rows[0].shortRight} of 100 right, full text ${answers.rows[0].fullRight}.`],
]

function Card({ id, title, kind = '', children }: { id: string; title: string; kind?: string; children: ReactNode }) {
  return <section id={id} className={`about-card ${kind}`} aria-labelledby={`${id}-h`}><h2 id={`${id}-h`}>{title}</h2>{children}</section>
}

export default function About() {
  const [system, choose] = useState<System>(guess)
  const shell = useMemo(() => ({ system, choose }), [system])
  return (
    <Shell value={shell}>
      <PageHead title={<>Why Snipleaf <em>exists</em></>}>
        <p>Models charge by the token, and much of what we send them repeats.</p>
        {repo && <p className="about-repo"><a className="button main" href={repo} target="_blank" rel="noopener noreferrer">View the code</a></p>}
      </PageHead>

      <div className="wrap about-grid">
        <Card id="never" title="What it never does" kind="wide peach">
          <ul className="about-never">{never.map(([word, why]) => <li key={word}><Key state="cut">{word}</Key><p>{why}</p></li>)}</ul>
        </Card>

        <Card id="local" title="Your text stays with you" kind="blue">
          <ol className="about-flow"><li>Full text</li><li>Snipleaf</li><li>Short text</li></ol>
          <p>The engine sends your text nowhere.</p>
          <More title="With the server"><p>The optional server sends a model the shortened text, plus any parts the model asks to see. The MCP server keeps originals on your machine for 7 days, with recognised secrets masked.</p></More>
        </Card>

        <div id="principles" className="about-pair">
          <Card id="checked" title="Checked first">
            <p>Packed text must unpack to the same content, or you get the original.</p>
            <More title="See the code"><Code language="python" title="pack.py, comment shortened">{checked}</Code></More>
          </Card>
          <Card id="marked" title="Cuts are marked">
            <p className="about-note"><code>[excerpts; 284 of 41941 tokens; full: get_original 4321fee2]</code></p>
            <p>That reference brings the original back.</p>
          </Card>
        </div>

        <div className="wide about-chart">
          <Chart title="Right answers out of 100" note={<>{answers.model}. Log savings run from {saved(weakest.before, weakest.after)} to {saved(best.before, best.after)}. <a href={to('benchmarks')}>All benchmarks</a></>}
            legend={[{ name: 'Full text', color: 'var(--c-other)' }, { name: 'Shortened', color: 'var(--c-ours)' }]}
            table={<Table head={['Text', 'Full text', 'Shortened', 'Tokens saved']} rows={answers.rows.map(r => [r.kind, r.fullRight, r.shortRight, saved(r.fullTokens, r.shortTokens)])} />}>
            <BarList max={100} names={170} room={40} rows={answers.rows.map(r => ({ id: r.kind, name: r.kind, bars: [
              { series: 'Full text', value: r.fullRight, text: num(r.fullRight), color: 'var(--c-other)' },
              { series: 'Shortened', value: r.shortRight, text: num(r.shortRight), color: 'var(--c-ours)' },
            ] }))} />
          </Chart>
        </div>

        <Card id="repository" title="In the project">
          <dl className="about-folders">{folders.map(([name, what]) => <div key={name}><dt><code>{name}</code></dt><dd>{what}</dd></div>)}</dl>
        </Card>

        <Card id="contribute" title="Work on it" kind="wide">
          <Command windows={'python -m venv .venv\n{py} -m pip install -e engine -e "server[dev]"\n{py} -m pytest -q engine/tests\n{py} -m pytest -q server/tests'}>{'python3 -m venv .venv\n{py} -m pip install -e engine -e "server[dev]"\n{py} -m pytest -q engine/tests\n{py} -m pytest -q server/tests'}</Command>
          <p>The tests need no key.</p>
          <More title="Measure a change, or work on this site">
            <Command>{'{py} bench/public_bench.py'}</Command>
            <p>Run it before and after you touch packing or selection. It rewrites the data behind the charts.</p>
            <Command>{'cd web\nnpm install\nnpm run dev'}</Command>
            <p>The site opens at http://localhost:5173.</p>
          </More>
        </Card>

        <Card id="gaps" title="Known gaps" kind="all">
          <dl className="about-gaps">{gaps.map(([name, what]) => <div key={name}><dt>{name}</dt><dd>{what}</dd></div>)}</dl>
        </Card>
      </div>
    </Shell>
  )
}
