# snipleaf

Cuts the tokens an AI agent reads. It picks a method by content type:

- **Logs and JSON:** packed losslessly when the result fits the budget. The packer decodes its own output and compares before returning it.
- **Code, prose, large logs:** the parts that match the question, verbatim, with line numbers.
- **Large JSON:** an outline first, then only the fields you ask for.

## Use with Claude Code

```
pip install -e engine
claude mcp add snipleaf -- <full path to that environment's python> -m snipleaf.server
```

| Tool | Does |
|---|---|
| `read_relevant` | parts of a file that answer a question |
| `shrink_json` | named fields from each JSON record |
| `run_filtered` | runs an allowed command, returns failures and summary |
| `get_original` | brings back anything that was cut |
| `savings_report` | estimated tokens saved |

Settings (environment variables): `SNIPLEAF_ROOT` (folder it may read, default current), `SNIPLEAF_HOME` (storage, default `~/.snipleaf`), `SNIPLEAF_ALLOW` (extra commands, separated by `;`).

## Optional: match by meaning too

Install `snipleaf[meaning]`, download `model.safetensors` and `tokenizer.json` from [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) (30 MB, MIT licence) into a folder, and set `SNIPLEAF_MODEL` to that folder. It runs on your machine. On 3,000 SQuAD training questions it kept the answer 91.5% of the time instead of 90.3% at 250 tokens, and 95.6% instead of 94.8% at 500.

## Limits

- Token counts use OpenAI's o200k_base as a stand-in for Claude's tokenizer.
- Matching is by words: a question using different words from the text can miss. The optional model below helps a little.
- Not suited to totals ("how many errors?") over a large log: you get excerpts.
- `run_filtered` is an allowlist, not a sandbox. Test runners execute project code.
- Secret masking is pattern-based and can miss unusual formats. Masked originals are kept locally for 7 days.

Tests: `python -m pytest` in this folder. Benchmarks: `bench/bench.py`, `bench/eval_unseen.py`.
