# How Snipleaf is built

Every number here was recorded from the real code. The clickable version of the first diagram is on the website, under “How it works”. How to use Snipleaf is in [usage.md](usage.md).

- [The path of a text](#the-path-of-a-text)
- [Packing](#packing)
- [Tokens](#tokens)
- [Selection](#selection)
- [Three ways in, one engine](#three-ways-in-one-engine)
- [The agent](#the-agent)
- [The command runner](#the-command-runner)
- [Data structures](#data-structures)
- [What we chose, and what it costs](#what-we-chose-and-what-it-costs)

## The path of a text

```mermaid
flowchart LR
  A[Text and question] --> B[Detect type]
  B -->|log or JSON| C[Pack and verify]
  B -->|code and prose| D{Fits the budget?}
  C --> D
  D -->|yes| O[Text for the model]
  D -->|no, JSON| E[Outline] --> O
  D -->|no, log| F[Totals and alerts] --> G[Select] --> O
  D -->|no, text| G
```

The sample log has 41,941 tokens. Packing brings it to 28,278 with nothing lost. With a budget of 1,500, the question then picks the parts, and 1,472 tokens are sent. All of it takes about 110 ms on one laptop (median of 25 calls), half of it for packing and checking.

## Packing

Repeats are stored once. In a list of JSON records, each field becomes one of three things:

- **A constant**, written once, if every record has the same value.
- **Derived**, written once as a formula, if it follows from another field: `https://git.example.com/shop/{}`.
- **A column**, with one cell for each record, otherwise.

Four records of the sample go from 540 tokens to 169. Logs work the same way: each line pattern is stored once, then only the values that change.

Every packed text is unpacked and compared before it is used. If it differs, or saves nothing, the original goes on.

**What comes back:** every value and its type, and the order of records and lists. **What does not:** spaces and line breaks between values, the spelling of a number (1.50 returns as 1.5), and sometimes the order of keys inside an object. If the first records say `{"b":3,"a":4}`, a later `{"a":5,"b":6}` returns as `{"b":6,"a":5}`.

**Left alone:** text that packing would not make smaller, and JSON that Python itself would change (the same key twice in one object, decimals too long for a float, NaN, negative zero).

A short line at the top tells the model how to read the packed text. Its tokens are counted too.

## Tokens

Counts come from OpenAI’s o200k_base, a list of 199,998 byte strings. The pair with the lowest rank joins first, until no pair is left: “rebalancing” ends as three tokens, `re`, `bal` and `ancing`.

A model only knows the numbers it was trained on, so we shorten the text instead of making a new list. Claude’s tokenizer is not public, so counts for Claude are estimates.

If the list cannot be loaded, four bytes count as one token. On the samples that is too low:

| File | Tokens | Bytes divided by 4 |
|---|---|---|
| incident.log | 41,941 | 27,368 |
| services.json | 5,170 | 4,325 |
| select.py | 6,465 | 5,539 |

## Selection

Common words in the question are dropped. The rest are cut to a stem, so “selection” also finds “selected”. Each text is split into sections, then pieces. Both are exact copies, never rewritten.

| Text | Section | Piece |
|---|---|---|
| Python | Functions and classes, from the syntax tree | Up to 6 lines |
| Other code | Definitions, found by pattern and indentation | Up to 6 lines |
| Markdown | Headings | Sentences |
| Prose | Paragraphs | Sentences |
| Logs and the rest | Blocks of about 40 lines | Up to 6 lines |

Both levels are scored with BM25, with k1 = 1.2 and b = 0.75: rare words weigh more, and long parts do not win by length.

`score = Σ idf(w) × 2.2 n / (n + 1.2 (0.25 + 0.75 length / average))`

Pieces are added in order of score. Neighbours are merged, the result is counted again and the room that is left is filled. The final text is counted once more, and the last piece is removed until it fits.

## Three ways in, one engine

| Way in | Path | Runs |
|---|---|---|
| A coding agent | MCP client → MCP server → guards → **snipleaf** → SQLite → short reply | On your computer |
| An API | HTTP client → FastAPI → LangGraph → **snipleaf** → LangGraph → event stream | On a server |
| The website | The page → two web workers → Pyodide → **snipleaf** → the page | In your browser |

- **Coding agent.** Paths stay in the project, commands come from a list, and secrets are masked. The masked original is kept for 7 days in a file on your disk, under a short id that brings the rest back.
- **API.** FastAPI limits the size, the runs per hour and the number of runs at a time (six). Redis holds limits, spending and cached answers. Without a Redis address, memory does.
- **Website.** One worker counts tokens, the other runs Python compiled to WebAssembly. Your text is never uploaded.

## The agent

LangGraph runs it, behind the API.

| Step | What it does |
|---|---|
| `guard_input` | Removes secrets, hides emails and card numbers, flags planted instructions. |
| `cache` | Looks for the same document and question within the last hour. |
| `compress` | Runs Snipleaf in a separate process, stopped after 20 seconds. The model sees this short text first. |
| `route` | Picks the small or the large model by fixed rules. Without an API key, the run ends here. |
| `agent` | Asks the model, within a daily spending limit. |
| `tools` | search, count_lines, read_lines and pick_fields, on the full document. Read only. |
| `guard_output` | Masks secrets, flags figures that are not in the source, puts hidden details back. |

The guards are rules, so they cost no tokens and can miss things.

## The command runner

It limits what starts. It is not a sandbox: a test runner still runs the project’s code.

| Command | Result |
|---|---|
| `pytest -q` | allowed |
| `git diff --output=notes.txt` | refused: git option not allowed |
| `git show HEAD:.env` | refused: a secret file |
| `pytest ../other` | refused: path must be relative and inside the working directory |
| `curl example.com` | refused: command is not on the allow list |

Secrets are masked before anything is shown or stored: `postgres://shop:[MASKED]@db/shop`. Files such as `.env` and private keys are refused outright.

## Data structures

| Structure | Holds | Where and why | Code |
|---|---|---|---|
| `Result` | text, method, before, after, lossless | What compress returns | `router.py` |
| `Section` | name, level, line range, list of (start, end) | Selection. Spans point into the original, so nothing is copied or changed | `select.py` |
| `Packed log` | template id to template, then one row per line | One pass to read back | `pack.py` |
| `Packed table` | constants, derived formulas, columns, rows | JSON lists of records | `pack.py` |
| `originals` | ref, hash, body, created | SQLite, 7 days. The ref is the start of the SHA-256, so the same text is stored once | `store.py` |
| `stats` | tool, method, calls, before, after | SQLite, one row per tool and method | `store.py` |
| `run:…` | context, answer and checks, as JSON | Redis or memory, 1 hour. The key is a SHA-256 of the cleaned text, question and settings | `graph.py` |
| `rate:… and spend:…` | one number each | Redis or memory. Runs per visitor and hour, dollars per day | `app.py, llm.py` |

## What we chose, and what it costs

| Choice | Why | Cost |
|---|---|---|
| Score sections and pieces | Sections find the right place, pieces find the right lines. With 2% of argparse.py sent, 15 questions: pieces only kept 73% of the answers, sections only 80%, both 93%. | A second scoring pass |
| Never shorten words | Tokenizers know whole words. Without vowels, the same text went from 8,566 tokens to 14,603. | Plain prose can only be selected from, not packed |
| Check every packed text | A packed text that reads back wrong would mislead the model without anyone noticing. | About 5% of packing time: 86 ms against 1,917 ms for 16 public logs |
| Show rare alerts first | The line that explains an incident is often logged once and shares no words with the question. | Up to two fifths of a log’s budget, even when the question is about something else |
| Write every time in full | When times were shortened to “same as above”, models were often a second or two off. | More tokens per log line |
| No shell in the runner | Arguments go straight to the program, so nothing in them is run as a command. | No pipes or redirects, and other commands must be allowed by hand |
| One process for text work | A slow document would otherwise freeze every other visitor. | One document at a time |
