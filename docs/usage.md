# Using Snipleaf

Shorten logs, JSON and long text before you send them to a model.

How it is built is in [design.md](design.md).

- [Install](#install)
- [Quick start](#quick-start)
- [Claude Code and MCP](#claude-code-and-mcp)
- [Python API](#python-api)
- [Settings](#settings)
- [HTTP server](#http-server)
- [Small local models](#small-local-models)
- [Examples](#examples)
- [Run the benchmarks](#run-the-benchmarks)
- [Limits](#limits)

## Install

Run this in the project folder, with Python 3.10 or newer.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e engine
```

macOS, Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e engine
```

Check it. This prints “6 tokens”:

```python
from snipleaf.tokens import count
print(count("Snipleaf is installed."), "tokens")
```

Snipleaf is not on PyPI, so it installs from the folder. The first count downloads OpenAI’s token list once. Without a connection, counts are estimated instead. Run every example here from the project folder.

## Quick start

```python
from pathlib import Path
from snipleaf.router import compress

path = "server/samples/incident.log"
text = Path(path).read_text(encoding="utf-8")
question = "Why did checkout start failing?"

short = compress(text, question, budget=1500, path=path)
prompt = f"{short.text}\n\nQuestion: {question}"   # send this to any model

print(f"{short.before:,} tokens in, {short.after:,} out")
print(f"method: {short.method}, lossless: {short.lossless}")
```

Output:

```text
41,941 tokens in, 1,472 out
method: selected, lossless: False
```

This log was cut to excerpts, so `lossless` is False. Check it before you rely on an answer.

## Claude Code and MCP

Windows (PowerShell):

```powershell
claude mcp add snipleaf '--' "$PWD\.venv\Scripts\python.exe" -m snipleaf.server
```

macOS, Linux:

```bash
claude mcp add snipleaf -- "$PWD/.venv/bin/python" -m snipleaf.server
```

#### Other MCP clients

JSON, with your own full paths:

```json
{
  "mcpServers": {
    "snipleaf": {
      "command": "/full/path/to/.venv/bin/python",
      "args": ["-m", "snipleaf.server"],
      "env": { "SNIPLEAF_ROOT": "/full/path/to/your/project" }
    }
  }
}
```

`SNIPLEAF_ROOT` is the folder it may read. Without it, that is the folder it is started in.

On Windows the command ends in `.venv\\Scripts\\python.exe`, with doubled backslashes in JSON.

In PowerShell, keep the quotes around `--`. Without them PowerShell can swallow it.

### Its tools

#### `read_relevant`

Reads the parts of a file that answer a question.

| Parameter | Meaning |
|---|---|
| `path` str | A UTF-8 text file of up to 5,000,000 bytes. |
| `question` str | What you want to know. |
| `budget` int, default 1500 | Tokens to return, from 100 to 8,000. |

A real call:

```json
{"path": "server/samples/incident.log", "question": "Why did checkout start failing?", "budget": 300}
```

Output:

```text
Whole log: 1549 lines; INFO 1500, ERROR 48, WARN 1
Kinds of warning and error (first line, count, example):
L1193 x1: 2026-11-03T03:11:03Z WARN payment-api db pool max_connections=5 (was 50) loaded from config/db.yaml
L1229 x48: 2026-11-03T03:12:03Z ERROR payment-api checkout failed: timed out after 5000ms waiting for a db connection from pool (5/5 in use) request=1765b1d5

## L1277-1280
2026-11-03T03:12:55Z ERROR payment-api checkout failed: timed out after 5000ms waiting for a db connection from pool (5/5 in use) request=aec00386
2026-11-03T03:12:55Z INFO gateway POST /api/checkout status=503 ms=5043
2026-11-03T03:12:57Z INFO gateway GET /api/products status=200 ms=67
2026-11-03T03:13:00Z ERROR payment-api checkout failed: timed out after 5000ms waiting for a db connection from pool (5/5 in use) request=9b455447
[excerpts; 284 of 41941 tokens; full: get_original 4321fee2]
```

#### `shrink_json`

Reads only the fields you name from each record.

| Parameter | Meaning |
|---|---|
| `path` str | A JSON file. |
| `fields` list[str] | Field names, with dots for nested ones. |

A real call:

```json
{"path": "server/samples/services.json", "fields": ["name", "replicas"]}
```

Output:

```text
#fields of 38 records, one per line
cols name,replicas
auth,3
billing,3
cart,3
catalog,3
checkout,3
email,3
exports,3
feature-flags,3
gateway,3
images,3
inventory,3
invoices,3
ledger,1
media,3
notifications,3
orders,3
payments,3
pricing,3
profiles,3
promos,3
ratings,3
recommendations,3
refunds,3
reports,3
returns,3
search,3
sessions,3
shipping,3
sms,3
subscriptions,3
support,3
tax,1
tracking,3
uploads,3
users,3
vouchers,3
warehouse,3
webhooks,3
```

#### `run_filtered`

Runs a test, lint or git command and returns what failed.

| Parameter | Meaning |
|---|---|
| `argv` list[str] | The command as a list. See what is allowed. |
| `budget` int, default 800 | Tokens to return, from 100 to 8,000. |

A real call:

```json
{"argv": ["python", "-m", "pytest", "--version"]}
```

Output:

```text
pytest 9.2.0

[exit 0]
```

#### `get_original`

Brings back text that was cut, for 7 days.

| Parameter | Meaning |
|---|---|
| `ref` str | The reference printed at the end of a shortened result. |
| `start_line` int, default 1 | The first line to return. |
| `max_lines` int, default 200 | How many lines, up to 1,000. |
| `question` str, optional | Return the parts that match this instead of a line range. |

Originals stay on your machine, with recognised secrets already masked.

A real call:

```json
{"ref": "4321fee2", "start_line": 1, "max_lines": 3}
```

Output:

```text
2026-11-03T02:40:01Z INFO gateway GET /api/users/me status=200 ms=20
2026-11-03T02:40:02Z INFO gateway GET /api/products status=200 ms=101
2026-11-03T02:40:05Z INFO gateway GET /api/search status=200 ms=62
[lines 1-3 of 1550]
```

#### `savings_report`

Adds up the tokens saved so far.

It takes no parameters.

This is the report after the other calls shown here.

A real call:

```json
{}
```

Output:

```text
tool | method | calls | before | after
get_original | restore | 1 | 0 | 90
read_relevant | selected | 1 | 41941 | 307
run_filtered | full | 1 | 8 | 13
shrink_json | fields | 1 | 5170 | 176
net: 46533 tokens saved of 47119 (99%)
Estimates, compared with sending everything in full; tool-definition overhead not included.
```

#### Secrets

Files such as `.env` are refused.

Paths are relative to the folder it may read. Secrets found in other text are masked, by pattern, so unusual ones can slip through.

## Python API

`compress` picks the method for you. Most projects need nothing else.

### `compress`

```python
from snipleaf.router import compress

log = "\n".join(f"10:00:{s:02} INFO api GET /orders ms={s + 20}"
                for s in range(60))

packed = compress(log, budget=1500, path="api.log")
print(packed.method, packed.lossless, packed.before, packed.after)

question = "What happened at 10:00:42?"
excerpt = compress(log, question, budget=200, path="api.log")
print(excerpt.method, excerpt.lossless, excerpt.before, excerpt.after)
```

Output:

```text
packed-log True 839 649
selected False 839 190
```

#### What it returns

| Result field | Meaning |
|---|---|
| `text` | What to send to the model |
| `method` | How it was shortened |
| `before, after` | Tokens in and out, by o200k_base |
| `lossless` | True when nothing was left out |

#### Methods

| Method | Meaning |
|---|---|
| `full` | All of it, unchanged |
| `packed-log` | Every line, patterns stored once |
| `packed-json` | Every record, names stored once |
| `json-outline` | Field names and two records only |
| `selected` | Excerpts, word for word |
| `no-match` | An outline: nothing matched |

**Parameters**

In `snipleaf.router`:

```python
compress(text: str, question: str = '', budget: int = 1500, path: str = '') -> Result
```

| Parameter | Meaning |
|---|---|
| `text` str | The text to shorten. |
| `question` str, optional | Decides which parts are kept when text has to be cut. Without it, text over the budget mostly comes back as an outline. |
| `budget` int, default 1500 | The most tokens to return. Use 100 or more: a log summary can pass a tiny budget by a token. |
| `path` str, optional | The file name. Its ending settles the type of logs, code and prose; anything else is judged by its content. The file is not opened. |

### `pack_log`

Stores each line pattern once, then only the values that change.

In `snipleaf.pack`:

```python
pack_log(text: str) -> str | None
unpack_log(packed: str) -> str
```

| Parameter | Meaning |
|---|---|
| `text` str | A log of any format. Line endings are kept. |
| `packed` str | What `pack_log` returned. |

**Returns:** `pack_log`: the packed log, or `None` if packing saves no tokens or does not unpack to the same text. `unpack_log`: the original log.

**Errors:** `unpack_log` raises `ValueError` when the text is not a packed log.

```python
from snipleaf.pack import pack_log, unpack_log

log = "\n".join(f"10:00:{s:02} INFO api GET /orders status=200 ms={s + 20}" for s in range(20))
packed = pack_log(log)

print("\n".join(packed.split("\n")[:5]))
print("same after unpacking:", unpack_log(packed) == log)
print("too short to gain:", pack_log("one line"))
```

Output:

```text
#log id=template; after ---, each line: id + values for its <> in order. ^ = same as that position in the row above; =x is literal x
0=<> INFO api GET /orders status=200 ms=<>
---
0 10:00:00 20
0 10:00:01 21
same after unpacking: True
too short to gain: None
```

### `pack_json`

Turns records into a table, without losing any.

In `snipleaf.pack`:

```python
pack_json(text: str) -> str | None
unpack_json(packed: str)
```

| Parameter | Meaning |
|---|---|
| `text` str | JSON. A list of similar records shrinks most. |
| `packed` str | What `pack_json` returned. |

**Returns:** `pack_json`: the packed JSON, or `None` if the text is not valid JSON, would not come back the same or would not shrink. `unpack_json`: the data as Python objects, with records in order. Keys inside an object may change order.

**Errors:** `unpack_json` raises `ValueError` when rows or cells are missing.

```python
import json
from snipleaf.pack import pack_json, unpack_json

data = [{"name": n, "url": f"https://example.com/{n}", "region": "eu-west", "replicas": r}
        for n, r in [("auth", 2), ("billing", 1), ("search", 3), ("web", 4)]]
packed = pack_json(json.dumps(data))

print(packed)
print("same after unpacking:", unpack_json(packed) == data)
```

Output:

```text
#table 4 records, one per line, cells in cols order; const = same in all; derived = {column:{field:template}}, {} = that column's value
const {"region":"eu-west"}
derived {"name":{"url":"https://example.com/{}"}}
cols name,replicas
auth,2
billing,1
search,3
web,4
same after unpacking: True
```

### `pick_fields`

Keeps only the fields you name.

In `snipleaf.pack`:

```python
pick_fields(text: str, fields: list[str]) -> str
```

| Parameter | Meaning |
|---|---|
| `text` str | JSON with a list of records, or a single object. |
| `fields` list[str] | Field names. Use dots for nested fields, as in `owner.team`. |

**Returns:** A table with one row per record. Fields that no record has are named in its first line.

**Errors:** `ValueError` if none of the fields exist (the message lists the real ones), there are no records, or the JSON is not valid.

```python
from pathlib import Path
from snipleaf.pack import pick_fields

text = Path("server/samples/services.json").read_text(encoding="utf-8")
out = pick_fields(text, ["name", "owner.team", "replicas"])
print("\n".join(out.split("\n")[:6]))

try:
    pick_fields(text, ["nmae"])
except ValueError as error:
    print(str(error)[:76] + "...")
```

Output:

```text
#fields of 38 records, one per line
cols name,owner.team,replicas
auth,commerce,3
billing,platform,3
cart,platform,3
catalog,commerce,3
none of ['nmae'] found. Available fields: name, owner.email, owner.team, rep...
```

### `describe_json`

Shows what a JSON file holds.

In `snipleaf.pack`:

```python
describe_json(text: str, sample: int = 2) -> str
```

| Parameter | Meaning |
|---|---|
| `text` str | Any JSON. |
| `sample` int, default 2 | How many records to show, with long values cut. |

**Returns:** The outline as text.

**Errors:** `ValueError` if the JSON is not valid or is nested too deeply.

```python
from pathlib import Path
from snipleaf.pack import describe_json

text = Path("server/samples/services.json").read_text(encoding="utf-8")
print(describe_json(text, sample=0))
```

Output:

```text
top level: list of 38 records
fields: name, owner.email, owner.team, repository, health_url, image, region, replicas, autoscaling.enabled, autoscaling.max, tls, log_level
```

### `select`

Keeps the parts that match a question, word for word.

In `snipleaf.select`:

```python
select(text, question, budget=1500, path='') -> Selection
```

| Parameter | Meaning |
|---|---|
| `text` str | The text to shorten. |
| `question` str | What to look for. Common words such as “the” are ignored. |
| `budget` int, default 1500 | The most tokens to return. |
| `path` str, optional | The file name, used to tell code, Markdown and prose apart. |

**Returns:** A `Selection`: `text`, `kept_lines`, `total_lines` and `matched`. When `matched` is false, `text` is the outline. Text within the budget comes back whole.

```python
from pathlib import Path
from snipleaf.select import select

path = "server/samples/select.py"
text = Path(path).read_text(encoding="utf-8")

part = select(text, "How is a camelCase name split?", budget=250, path=path)
print(part.matched, part.kept_lines, "of", part.total_lines, "lines")
print("\n".join(part.text.split("\n")[:6]))
```

Output:

```text
True 15 of 513 lines
## _split_word L86-92
def _split_word(w):
    if "\u3040" <= w[0] <= "\u9fff" or "\uac00" <= w[0] <= "\ud7af" or "\uf900" <= w[0] <= "\ufaff":
        return [*w, *(w[i:i + 2] for i in range(len(w) - 1))]
    if w.islower() or w.isupper() or w.istitle():
        return [_stem(w.lower())]
```

### `outline`

Lists the functions, headings or paragraphs of a text.

In `snipleaf.select`:

```python
outline(text, path='', max_tokens=400) -> str
```

| Parameter | Meaning |
|---|---|
| `text` str | The text to shorten. |
| `path` str, optional | The file name. |
| `max_tokens` int, default 400 | The deepest levels are dropped first to fit. |

**Returns:** One line per section, with its line range.

```python
from pathlib import Path
from snipleaf.select import outline

path = "server/samples/select.py"
print(outline(Path(path).read_text(encoding="utf-8"), path, max_tokens=60))
```

Output:

```text
Selection L21-26
_Section L29-35
_Doc L38-56
_stem L70-83
_split_word L86-92
_words L95-101
_definition L128-148
... 20 more sections
```

### `run`

Runs one allowed command. This is not a sandbox.

In `snipleaf.runner`:

```python
run(argv: list[str], cwd, allow=DEFAULT_ALLOW, timeout: float = 120,
    max_output: int = 5_000_000) -> tuple[int, str]
```

| Parameter | Meaning |
|---|---|
| `argv` list[str] | The command as a list. No shell is used. |
| `cwd` str or Path | The folder to run in. Paths in the command must stay inside it. |
| `allow` list, has a default | Commands that may start. The default is `git` status, diff, log and show, `pytest`, `python -m pytest`, `ruff check`, `mypy`, `npm test`, `cargo test` and `go test`. |
| `timeout` float, default 120 | Seconds before the command and everything it started is stopped. |
| `max_output` int, default 5,000,000 | Bytes kept. The middle is dropped first. |

**Returns:** The exit code and the raw output, so pass it through `mask`. Code 124 means it ran out of time. A test runner still executes the project’s code.

**Errors:** `PermissionError` if the command, an option or a path is not allowed. `FileNotFoundError` if the program or folder is missing.

```python
from snipleaf.runner import run

code, output = run(["python", "-m", "pytest", "--version"], cwd=".")
print(code, output.strip())

try:
    run(["git", "push"], cwd=".")
except PermissionError as error:
    print("refused:", error)
```

Output:

```text
0 pytest 9.2.0
refused: command is not on the allow list
```

### `filter_output`

Keeps errors, warnings and the final summary.

In `snipleaf.runner`:

```python
filter_output(output: str, exit_code: int, budget: int = 800) -> str
```

| Parameter | Meaning |
|---|---|
| `output` str | What the command printed. |
| `exit_code` int | Anything but 0 counts as a failure. |
| `budget` int, default 800 | The most tokens to return. |

**Returns:** The shortened output. It says how many lines were left out, and where.

```python
from snipleaf.runner import filter_output

output = "\n".join([
    *(f"tests/test_api.py::test_route_{i} PASSED" for i in range(200)),
    "tests/test_cart.py::test_total FAILED",
    "E   assert 41 == 42",
    "tests/test_cart.py:18: AssertionError",
    "1 failed, 200 passed in 3.10s",
])
print(filter_output(output, exit_code=1, budget=100))
```

Output:

```text
[... 200 lines omitted ...]
tests/test_cart.py::test_total FAILED
E   assert 41 == 42
tests/test_cart.py:18: AssertionError
1 failed, 200 passed in 3.10s
```

### `mask`

Hides passwords and keys it recognises. It can miss some.

In `snipleaf.safety`:

```python
mask(text: str) -> tuple[str, int]
```

| Parameter | Meaning |
|---|---|
| `text` str | Any text. |

**Returns:** The text with each secret replaced by `[MASKED]`, and how many were replaced. It works by pattern. `compress` does not call it; the MCP server does.

```python
from snipleaf.safety import mask

text, hidden = mask("db_password = 'correct-horse-42'\nmax_tokens = 1500")
print(text)
print(hidden, "hidden")
```

Output:

```text
db_password = '[MASKED]'
max_tokens = 1500
1 hidden
```

### `count`

Counts tokens. For models other than OpenAI’s, an estimate.

In `snipleaf.tokens`:

```python
count(text: str) -> int
```

| Parameter | Meaning |
|---|---|
| `text` str | Any text. |

**Returns:** The number of tokens in OpenAI’s o200k_base. If tiktoken cannot load it, one token per four bytes, rounded up.

```python
from snipleaf.tokens import count

print(count("Send fewer tokens."))
```

Output:

```text
4
```

## Settings

All are environment variables, and all are optional.

### Engine and MCP server

| Setting | Default | What it does |
|---|---|---|
| `SNIPLEAF_ROOT` | the current folder | The only folder the MCP tools may use. |
| `SNIPLEAF_HOME` | ~/.snipleaf | Where originals and savings are stored. |
| `SNIPLEAF_ALLOW` | empty | More commands to allow, such as `make test;tox`. |
| `SNIPLEAF_PING` | off | An address that counts setups in use, such as `https://your-site/api/ping`. The MCP server sends it one random number when it starts, never text or file names. |
| `SNIPLEAF_MODEL` | off | A folder with a small model that matches by meaning. It needs `model.safetensors` and `tokenizer.json` of [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) (30 MB), and `pip install -e "engine[meaning]"`. |

### Server

| Setting | Default | What it does |
|---|---|---|
| `OWNER_KEY` | empty | Password for `/api/people`, the page with visitors and MCP setups. Without it that page is off. |
| `ANTHROPIC_API_KEY` | empty | With it, Claude answers. |
| `OPENAI_API_KEY` | empty | Used only without an Anthropic key. |
| `DAILY_BUDGET_USD` | 1.0 | Model calls stop here, per UTC day. |
| `REDIS_URL` | empty | Keeps the cache and limits. Without it, a restart resets them. |
| `RUNS_PER_HOUR` | 30 | Runs for each visitor. |
| `PROXY_HOPS` | 0 | Your reverse proxies in front. Tells visitors apart. |
| `MAX_CHARS` | 400000 | The longest document. |
| `MAX_MODEL_CALLS` | 4 | Model calls for one question. |
| `CACHE_TTL` | 3600 | Seconds an answer is cached. |
| `STATIC_DIR` | web/dist | The built website to serve. |
| `PORT` | 8000 | Read by the Docker image only. |

## HTTP server

Copy `.env.example` to `.env` first. Without a key, no model is called.

Windows (PowerShell):

```powershell
.venv\Scripts\python -m pip install -e engine -e server
.venv\Scripts\python -m uvicorn snipleaf_server.main:app --env-file .env
```

macOS, Linux:

```bash
.venv/bin/python -m pip install -e engine -e server
.venv/bin/python -m uvicorn snipleaf_server.main:app --env-file .env
```

| Endpoint | What it does |
|---|---|
| `POST /api/run` | Runs one question |
| `GET /api/samples` | Three sample documents |
| `GET /api/stats` | Totals and the last 12 runs |
| `POST /api/visit` | Counts a visitor once a day |
| `POST /api/ping` | Counts an MCP setup that agreed to it |
| `GET /api/people` | Shows those numbers to the owner |
| `GET /api/health` | Whether it works |
| `GET /api/docs` | Try the API in a browser |

`body.json`:

```json
{
  "text": "10:00:02 ERROR db timed out",
  "question": "What failed?"
}
```

Windows (PowerShell):

```powershell
curl.exe -N -H "Content-Type: application/json" -d "@body.json" http://localhost:8000/api/run
```

macOS, Linux:

```bash
curl -N -H "Content-Type: application/json" -d "@body.json" http://localhost:8000/api/run
```

#### Request fields

| Request field | Meaning |
|---|---|
| `text` string, required | The document, up to `MAX_CHARS`. |
| `question` string, required | Up to 1,000 characters. |
| `name` default: pasted.txt | The file name, which helps to tell the type. |
| `budget` default: 1500 | Tokens of the document to send, from 200 to 8,000. |
| `choice` default: auto | `auto`, `small` or `large` model. |
| `personal` default: true | Hide email addresses and card numbers from the model, and put them back in the answer. |

#### Reading the reply

Demo mode, 20-line log. Long fields shortened here:

```text
event: step
data: {"node": "guard_input", "note": "nothing to hide or flag", "ms": 2}

event: step
data: {"node": "cache", "note": "not seen before", "ms": 2}

event: step
data: {"node": "compress", "note": "repeated log patterns stored once, nothing lost", "ms": 3}

event: step
data: {"node": "route", "note": "a simple lookup", "ms": 2}

event: result
data: {
 "answer": null,
 "context": "#log id=template; after ---, each line: ...",
 "method": "packed-log",
 "lossless": true,
 "before": 339,
 "after": 252,
 "kept": [1.0, 1.0, "..."],
 "model": "claude-haiku-5-5",
 "calls": 0,
 "cached": false,
 "flags": [],
 "cost": 0.0,
 "input_cost_before": 3.39e-05,
 "input_cost_after": 2.5200000000000003e-05
}
```

The reply is a stream of server-sent events.

| Event | Meaning |
|---|---|
| `step` | One step has finished: `guard_input`, `cache`, `compress`, `route`, `agent`, `tools` or `guard_output`. In demo mode the run ends after `route`. |
| `result` | The last event. `answer` is null in demo mode, `context` is what the model got, and `kept` is the share sent of each of 120 slices of the document. |
| `problem` | The run stopped. `message` says why, for example that the daily budget is used up. |

#### Error codes

| Status | Meaning |
|---|---|
| `411` | The request has no length. |
| `413` | The document is too long. |
| `422` | A field is not valid. |
| `429` | Over the hourly limit. |
| `503` | From `/api/health`: the store does not answer. A healthy server returns `{"ok":true,"mode":"demo","store":"memory"}`. |

#### Docker

`docker compose up --build` starts the server and Redis. The compose file passes on only the two API keys, `OWNER_KEY` and `DAILY_BUDGET_USD`; add other settings to it yourself.

## Small local models

Set the budget to what is left of the model’s context window.

```python
from pathlib import Path
from snipleaf.router import compress

path = "server/samples/incident.log"
text = Path(path).read_text(encoding="utf-8")
question = "Why did checkout start failing?"

# the model's limit, its reply, the question and instructions
window, answer, extra = 4096, 600, 200
short = compress(text, question, budget=window - answer - extra, path=path)
print(f"{short.before:,} tokens in the file, {short.after:,} sent")
```

Output:

```text
41,941 tokens in the file, 3,218 sent
```

Your model may count more tokens than o200k_base does, so leave some room.

#### A complete script

Windows (PowerShell):

```powershell
.venv\Scripts\python -m pip install transformers torch
.venv\Scripts\python examples/small_model.py server/samples/incident.log "Why did checkout start failing?"
```

macOS, Linux:

```bash
.venv/bin/python -m pip install transformers torch
.venv/bin/python examples/small_model.py server/samples/incident.log "Why did checkout start failing?"
```

It downloads a Qwen model of about 1.5 GB on first use, then answers on your machine.

## Examples

```python
from pathlib import Path
from snipleaf.router import compress

path = "server/samples/services.json"
text = Path(path).read_text(encoding="utf-8")

short = compress(text, "Which services run a single replica?", path=path)
print(f"{short.before:,} tokens in, {short.after:,} out")
print("lossless:", short.lossless)
print("\n".join(line[:96] for line in short.text.split("\n")[:3]))
```

Output:

```text
5,170 tokens in, 629 out
lossless: True
#table 38 records, one per line, cells in cols order; a.b = b inside a; const = same in all; der
const {"region":"eu-west-1","autoscaling":{"max":10},"tls":true,"log_level":"info"}
derived {"name":{"repository":"https://git.example.com/shop/{}","health_url":"https://{}.interna
```

All 38 records fit once packed. Only the start of each line is printed.

## Run the benchmarks

The results are on the website’s benchmarks page. Yours may differ a little.

Windows (PowerShell):

```powershell
.venv\Scripts\python bench/public_bench.py
```

macOS, Linux:

```bash
.venv/bin/python bench/public_bench.py
```

### `public_bench.py`

1,000 questions on public articles, and 16 real logs.

It measures how often the answer survives (SQuAD) and how far logs shrink (LogHub). It downloads both and rewrites `web/src/data/benchmarks.json`.

### `perf_bench.py`

Speed and memory.

It downloads what it needs, about 40 MB plus the tokenizer files, and needs the `tokenizers` package.

### `eval_unseen.py`

28 questions on unseen files.

These files were not used to choose the method. Run `bench/get_data.py` first. Its GitHub sample changes over time.

### `answer_quality.py`

Whether a real model still answers correctly.

It needs an OpenAI key. It prints the cost and stops unless you add `--run`. The full set passes the script’s own $0.50 limit, so add `--only article`, `log` or `json`.

### `compare_headroom.py`

The same files through Headroom.

It has three steps, listed at the top of the script, and needs a second environment with Headroom installed.

## Limits

- **Excerpts can miss.** Matching is mainly by words. Raise the budget, reword the question, or fetch the original.
- **No totals.** Excerpts cannot count lines. Only the count per log level covers it all.
- **Counts are estimates.** We count with OpenAI’s o200k_base. Claude’s counts differ.
- **Secrets can slip through.** Masking works by pattern. Do not rely on it alone.
- **Not a sandbox.** `run_filtered` limits which programs start, not what they do.
- **Size and time.** Tools read files up to 5 MB. The server allows 20 seconds a step.
- **Claude answers.** The server’s Claude path has been tested only with a stand-in client, not with a real key.
