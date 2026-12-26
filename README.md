# Snipleaf

> Cut the tokens. Keep the answer.

**[Try it live → snipleaf.vercel.app](https://snipleaf.vercel.app)** · [benchmarks](https://snipleaf.vercel.app/#/benchmarks) · [how it works](https://snipleaf.vercel.app/#/how)

[![Snipleaf](docs/hero.png)](https://snipleaf.vercel.app)

Send an AI model fewer tokens and keep the part that matters. Paste a log, JSON or code, and Snipleaf often cuts 90%+ of the tokens while keeping the line that answers your question. It runs in your browser — nothing is uploaded, and there is no sign-up. Snipleaf picks a method for each kind of text:

| Text | Method | Loses anything? |
|---|---|---|
| Logs | Each repeated line pattern is stored once, then only the values that change | No, if the result fits the budget |
| JSON | Field names, constants and derivable values are stored once | No, if the result fits the budget |
| Code, prose, large logs | Only the parts that match the question, word for word, plus each kind of warning and error in logs | Yes, it is an excerpt |

## What's here

- `engine/`: the Python engine (`snipleaf`) and an MCP server for Claude Code and other agents
- `server/`: a LangGraph agent behind FastAPI, with guardrails, Redis cache and spending limits
- `web/`: the website, in React: playground, benchmarks and a page on how it works. The playground runs the same Python engine in the visitor's browser, so nothing is uploaded
- `bench/`: the measurements, including a comparison with Headroom

How to install and use it, with every function and setting: [docs/usage.md](docs/usage.md). How it is built: [docs/design.md](docs/design.md). `python scripts/check_docs.py` runs the Python examples in the guide and compares what they print.

## Run the website

```
cd web
npm install
npm run dev
```

Open http://localhost:5173.

## Run the agent

```
uv venv --python 3.12 .venv
uv pip install -e engine -e "server[dev]"
```

Copy `.env.example` to `.env`, then start it with `.venv/Scripts/python -m uvicorn snipleaf_server.main:app --env-file .env` (on macOS and Linux, `.venv/bin/python`). The API is described at http://localhost:8000/api/docs.

Without a key it runs in demo mode: it shows what would be sent and makes no model calls. With `ANTHROPIC_API_KEY`, Claude answers. With only `OPENAI_API_KEY`, GPT-6.2 Sol or GPT-6 Luna answers. The model can search the full document when the excerpt is not enough.

```
guard_input -> cache -> compress -> route -> agent <-> tools -> guard_output
```

- **Guardrails:** secrets are removed; emails and card numbers are hidden from the model and put back in the answer; text that looks like instructions is flagged; figures in the answer that are not in the source are flagged. All rule-based, so they can miss things.
- **Limits:** a daily spending cap, runs per hour for each visitor, and at most four model calls per question.
- **Privacy:** documents and questions are not written to the usage history. Answers and the text sent for them are cached for an hour, with secrets already removed.

## Use it with a small language model

The engine only shrinks text, so it works in front of any model. `examples/small_model.py` asks a model running on your own machine about a file far bigger than it handles well.

```python
from snipleaf.router import compress
short = compress(text, question, budget=1000, path="app.log").text
```

## Publish

- **Website:** push to GitHub. The workflow runs the tests and publishes `web/` as the `gh-pages` branch, which GitHub Pages serves. Vercel publishes the same folder on every push, with Root Directory `web` and `VITE_REPO_URL` set to the repository address.
- **Hugging Face:** `python scripts/publish_space.py yourname/snipleaf` uploads the built page to a free static Space (private until you add `--public`).
- **AWS:** paste `scripts/ec2.sh` into User data when you launch an EC2 server. It starts the site, the agent and Redis behind HTTPS. Not yet tried on a real server.
- **Agent:** `render.yaml` describes the app and its Redis store for Render, and `docker-compose.yml` runs both locally.

## Benchmarks

`python bench/public_bench.py` downloads two public datasets, runs both tests and updates the graphs on the page.

- **SQuAD 1.1:** 1,000 questions about 48 Wikipedia articles. Counts how often the sentence with the answer is kept.
- **LogHub:** logs from 16 systems, packed and decoded back to check that nothing is lost.

`python bench/perf_bench.py` measures speed and memory. It downloads what it needs.

`python bench/get_data.py` fetches the sample files we can't include. The other tests call it when they need it.

`python bench/answer_quality.py --only article --run` asks a real OpenAI model the same questions with the full and the shortened text. Repeat with `log` and `json`. Each run stops before it can pass $0.50:

| Text | Tokens saved | Right with full text | Right with ours |
|---|---|---|---|
| Wikipedia articles, 500-token excerpt | 93% | 90 of 100 | 86 of 100 |
| Logs, packed | 61% | 98 of 100 | 99 of 100 |
| JSON, packed | 80% | 98 of 100 | 98 of 100 |

The first log format scored 91 against 97, because the model misread times that were abbreviated. Times are now written out, and the row above is a retest on new questions.

Selection ideas were tried on SQuAD's separate training articles, not on the published questions. The log packer was improved while looking at LogHub samples, so expect different savings on other logs.

## The newest-models graph

Every Monday the GitHub workflow runs `scripts/update_tokenizers.py`, which finds each maker's newest main model on Hugging Face, measures it and republishes the page. To include models that need accepted terms, such as Llama, accept them on Hugging Face and add a read-only token as the repository secret `HF_TOKEN`.

## Before opening the agent to the public

- Set a spend limit with your AI provider too. The free Render store can restart and forget what was spent that day.
- On a test deploy, check that each visitor's own address reaches the hourly limit (`PROXY_HOPS`). The value in `render.yaml` is not confirmed.

## Limits

- Matching is mainly by words, so an excerpt can miss the answer. An optional 30 MB model adds matching by meaning, which helps a little (see `engine/README.md`).
- Excerpts cost some accuracy: with 500 tokens instead of a full article, GPT-6 Luna answered 86 of 100 questions correctly instead of 90. The agent can search the full text when an excerpt falls short.
- The Claude path has only been tested with a stand-in client, not a real key.
- Token budgets use OpenAI's o200k_base. Anthropic publishes no tokenizer for Claude, so Claude counts differ.

## Licence

Made by Praharsh Bhoot: [GitHub](https://github.com/commitBhoot), [LinkedIn](https://www.linkedin.com/in/praharsh-bhoot-58a2a3334), [email](mailto:bhootpraharsh04@gmail.com).

MIT, see [LICENSE](LICENSE). The test data in `bench/data` belongs to its own authors and keeps its own terms, see [CREDITS.md](CREDITS.md).
