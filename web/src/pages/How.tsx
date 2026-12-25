import '../css/pages/how.css'
import { to } from '../router'
import { PageHead, Section } from '../ui/Parts'
import { Pipeline } from './how/Pipeline'

export default function How() {
  return (
    <>
      <PageHead title={<>How it <em>works</em></>}>
        <p>Pick a file, then pick a step. Every number was recorded from the real code.</p>
      </PageHead>
      <Section id="pipeline" title="The path of a text">
        <Pipeline />
      </Section>
      <Section id="ways" title="Three ways to use it">
        <div className="arch-grid">
          <article className="arch-card w4">
            <h3>In Claude Code</h3>
            <p className="soft">Five tools that read files, shrink JSON and run tests, with short replies. Works with other MCP clients too.</p>
            <a href={to('home', 'add')}>Set it up</a>
          </article>
          <article className="arch-card w4">
            <h3>In your own code</h3>
            <p className="soft">One Python function. Give it a text, a question and a limit, then send the result to any model.</p>
            <code>compress(text, question, budget=1500)</code>
          </article>
          <article className="arch-card w4">
            <h3>On a server</h3>
            <p className="soft">An HTTP API with a LangGraph agent that can look further into the text, plus guards and a spending limit.</p>
            <code>POST /api/run</code>
          </article>
        </div>
      </Section>
    </>
  )
}
