import { useState } from 'react'
import type { ReactNode } from 'react'
import { num } from '../../format'
import { Code } from '../../ui/Code'
import { More, Section } from '../../ui/Parts'
import { answers, list, loghub, perf, squad, wilson } from './data'
import { Pick } from './parts'

const { machine } = perf
const link = (href: string, name: string) => <a href={href} target="_blank" rel="noopener noreferrer">{name}</a>
const Facts = ({ rows }: { rows: [string, ReactNode, ReactNode][] }) => <dl className="bench-list">{rows.map(([id, k, v]) => <div key={id}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
const [wiki] = answers.rows
const range = wilson(wiki.shortRight, wiki.questions).map(v => v.toFixed(0)).join(' to ')

const runs = [
  { id: 'public', name: 'Answers kept, log sizes', note: '', code: 'python bench/public_bench.py' },
  { id: 'perf', name: 'Speed and memory', note: 'Downloads the logs and articles the first time.', code: 'python bench/perf_bench.py' },
  { id: 'answers', name: 'Model answers', note: 'Calls the OpenAI API and costs money. Without --run it only shows the expected cost.', code: ['article --seed 1', 'log --seed 2', 'json --seed 3'].map(k => `python bench/answer_quality.py --only ${k} --run`).join('\n') },
  { id: 'headroom', name: 'Headroom', note: 'The middle step needs a separate environment with headroom-ai installed.', code: ['export', 'headroom', 'score'].map(k => `python bench/compare_headroom.py ${k} tmp.json`).join('\n') },
  { id: 'models', name: 'Newest models', note: '', code: 'python scripts/update_tokenizers.py' },
] as const

export function Method() {
  const [on, setOn] = useState<(typeof runs)[number]['id']>('public')
  const run = runs.find(r => r.id === on)!
  return (
    <Section id="method" title="How we measured" lead={`One computer, one model, ${wiki.questions} questions of each kind.`}>
      <div className="bench-grid">
        <div className="chart s4">
          <h3>Machine</h3>
          <Facts rows={[
            ['cpu', 'Processor', machine.cpu.replace(/\((R|TM)\)/g, '')],
            ['system', 'System', `${machine.os}, ${machine.ramGb} GB, Python ${machine.python}`],
            ['libraries', 'Libraries', list(Object.entries(machine.libraries).map(([n, v]) => `${n} ${v}`))],
            ['model', 'Model', answers.model],
          ]} />
        </div>
        <div className="chart s4">
          <h3>Data</h3>
          <Facts rows={[
            ['squad', link('https://rajpurkar.github.io/SQuAD-explorer/', 'SQuAD 1.1'), `${num(squad.questions)} questions, ${squad.articles} articles`],
            ['loghub', link('https://github.com/logpai/loghub', 'LogHub'), `${loghub.length} real systems, 2,000 lines each`],
            ['github', 'GitHub API', 'Public repository records'],
            ['own', 'Our samples', 'A log, a JSON file, Python code'],
          ]} />
          <More title="Limits">
            <ul>
              <li>Compare the times with each other, not with another machine.</li>
              <li>A score of {wiki.shortRight} from {wiki.questions} questions means somewhere from {range}.</li>
              <li>The model saw 150-line parts of five logs, and eight JSON records at a time.</li>
              <li>Speed by size used the OpenStack log, Python's standard library and SQuAD articles, cut to length.</li>
              <li>Tokens are counted with o200k_base unless a card says otherwise. Claude's tokenizer is not public, so counts for Claude are estimates.</li>
            </ul>
          </More>
        </div>
        <div className="chart s4 last">
          <h3>Run it yourself</h3>
          <div className="bench-controls"><Pick label="Test" options={runs} value={on} onChange={setOn} /></div>
          <Code language="shell">{run.code}</Code>
          {run.note && <p className="hint">{run.note}</p>}
        </div>
      </div>
    </Section>
  )
}
