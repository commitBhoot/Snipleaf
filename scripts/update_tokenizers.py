"""Find the newest open models, count our samples with their real tokenizers, and write web/src/data/tokenizers.json.

Run weekly by .github/workflows/pages.yml. Only the tokenizer file is downloaded (data, never code). An organisation that
cannot be read this time keeps its previous row, so a bad day never empties the graph.
"""
import base64
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import tiktoken
import tiktoken.model
from tokenizers import Tokenizer

from snipleaf.router import compress

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web/src/data/tokenizers.json"
# owner on Hugging Face: (name shown, search word, pattern of its main model family). Without the pattern, "newest" picks
# niche releases such as a driving or gene-research model. Edit this when a maker renames its family.
ORGS = {
    "openai": ("OpenAI (open weights)", "gpt-oss", r"gpt-oss-\d+b"),
    "Qwen": ("Alibaba Qwen", "Qwen", r"Qwen[\d.]+-"),
    "deepseek-ai": ("DeepSeek", "DeepSeek-V", r"DeepSeek-V\d"),
    "moonshotai": ("Moonshot AI", "Kimi", r"Kimi-K\d"),
    "zai-org": ("Z.ai", "GLM", r"GLM-\d"),
    "MiniMaxAI": ("MiniMax", "MiniMax-M", r"MiniMax-M\d"),
    "mistralai": ("Mistral AI", "Mistral", r"Mistral-"),
    "google": ("Google", "gemma", r"gemma-\d"),
    "meta-llama": ("Meta", "Llama", r"(Meta-)?Llama-\d"),
    "microsoft": ("Microsoft", "phi", r"phi-\d"),
    "nvidia": ("NVIDIA", "Nemotron", r"NVIDIA-Nemotron-\d"),
    "ibm-granite": ("IBM", "granite", r"granite-\d"),
    "allenai": ("Ai2", "olmo", r"olmo-?\d"),
    "HuggingFaceTB": ("Hugging Face", "SmolLM", r"SmolLM\d"),
    "CohereLabs": ("Cohere", "North", r"North-"),
    "XiaomiMiMo": ("Xiaomi", "MiMo", r"MiMo-V\d"),
    "stepfun-ai": ("StepFun", "Step", r"Step-\d"),
}
TASKS = {"text-generation", "image-text-to-text", "any-to-any"}
SKIP = re.compile(r"gguf|qat|distill|bf16|nvfp|fp\d|mopd|image|awq|gptq|int[48]|fp8|nf4|mlx|onnx|bnb|quant|draft|eagle|mtp|dflash|lora|adapter|reward|-rm\b|guard|"
                  r"embed|rerank|ocr|-base\b|assistant|speculat|litert|test|tiny-random", re.I)
SAMPLES = [("incident.log", "Server log", "Why did checkout start failing?"),
           ("services.json", "JSON", "Which services run a single replica, and who owns them?"),
           ("select.py", "Python code", "How does the selection stay within the token budget?")]
MIN_SHARE = 0.05  # of the downloads of the family's most downloaded recent model
MAX_BYTES = 60_000_000


def fetch(url):
    # On Hugging Face, gated models need an account that accepted their terms; without a token they are skipped.
    req = urllib.request.Request(url, headers={"User-Agent": "tokenizer-comparison"})
    if os.environ.get("HF_TOKEN"):
        req.add_unredirected_header("Authorization", "Bearer " + os.environ["HF_TOKEN"])
    with urllib.request.urlopen(req, timeout=90) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("file too large")
    return body


# Kimi ships its vocabulary in tiktoken's format; the split rule is in its tokenization_kimi.py, which we do not run.
KIMI_SPLIT = "|".join([
    r"[\p{Han}]+",
    r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
    r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]+[\p{Ll}\p{Lm}\p{Lo}\p{M}&&[^\p{Han}]]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
    r"\p{N}{1,3}", r" ?[^\s\p{L}\p{N}]+[\r\n]*", r"\s*[\r\n]+", r"\s+(?!\S)", r"\s+"])


def load(org, raw):
    """-> (count function, vocabulary size)"""
    if org == "moonshotai":
        ranks = {base64.b64decode(a): int(b) for a, b in (ln.split() for ln in raw.splitlines() if ln)}
        e = tiktoken.Encoding("kimi", pat_str=KIMI_SPLIT, mergeable_ranks=ranks, special_tokens={})
        return lambda t: len(e.encode_ordinary(t)), len(ranks)
    tok = Tokenizer.from_str(raw.decode("utf8")).compile()  # tokenizers >= 1.0
    return lambda t: len(tok.encode(t, add_special_tokens=False, padding=None, truncation=None).ids), tok.get_vocab_size()


def newest(org):
    """-> (model info, tokenizer file) for the newest widely used model of the organisation's main family."""
    _, word, family = ORGS[org]
    name = "tiktoken.model" if org == "moonshotai" else "tokenizer.json"
    q = urllib.parse.urlencode({"author": org, "search": word, "sort": "createdAt", "direction": -1, "limit": 100})
    models = [m for m in json.loads(fetch("https://huggingface.co/api/models?" + q))
              if m.get("pipeline_tag") in TASKS and re.match(family, m["id"].split("/")[1], re.I)
              and not SKIP.search(m["id"].split("/")[1])]
    floor = MIN_SHARE * max((m.get("downloads", 0) for m in models), default=0)
    for m in [m for m in models if m.get("downloads", 0) >= floor][:6]:
        try:
            return m, fetch(f"https://huggingface.co/{m['id']}/resolve/main/{name}")
        except (urllib.error.URLError, ValueError, TimeoutError):
            continue
    return None, None


def measure(count, texts):
    return {k: {"before": count(a), "after": count(b)} for k, (a, b) in texts.items()}


def main():
    old = json.loads(OUT.read_text(encoding="utf8")) if OUT.exists() else {"rows": [], "history": []}
    texts = {}
    for f, _, q in SAMPLES:
        full = (ROOT / "server/samples" / f).read_text(encoding="utf8")
        texts[f] = (full, compress(full, q, 1500, f).text)

    rows, today = [], date.today().isoformat()
    # tiktoken lists which encoding each hosted OpenAI model uses, so a new encoding shows up here by itself
    by_enc = {}
    for name, enc in {**tiktoken.model.MODEL_PREFIX_TO_ENCODING, **tiktoken.model.MODEL_TO_ENCODING}.items():
        if re.match(r"(gpt-[4-9]|o\d)", name):
            by_enc.setdefault(enc, set()).add(name.rstrip("-"))
    for enc, names in by_enc.items():
        e = tiktoken.get_encoding(enc)
        rows.append({"id": enc, "model": enc, "org": "OpenAI", "usedBy": sorted(names, reverse=True)[:6], "open": False,
                     "released": None, "url": "https://github.com/openai/tiktoken", "vocab": e.n_vocab,
                     "counts": measure(lambda t: len(e.encode(t, disallowed_special=())), texts)})
    failed = []
    for org, (label, _, _) in ORGS.items():
        try:
            m, raw = newest(org)
            if not raw:
                raise ValueError("no readable model")
            size, vocab = load(org, raw)
            rows.append({"id": org, "model": m["id"].split("/")[1], "org": label, "usedBy": [], "open": True,
                         "released": m["createdAt"][:10], "url": "https://huggingface.co/" + m["id"],
                         "vocab": vocab, "fingerprint": hashlib.sha256(raw).hexdigest()[:12],
                         "counts": measure(size, texts)})
        except Exception as e:  # one broken repository must not stop the others
            failed.append(org)
            print(f"{org}: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
            rows += [r for r in old["rows"] if r["id"] == org]
    known = {r["model"] for r in old["rows"]}
    added = [r["model"] for r in rows if r["model"] not in known]
    if sum(r["open"] for r in rows) < 5:
        sys.exit("Too few models could be read; keeping the previous data.")
    history = old["history"]
    if added and history and history[0]["date"] == today:  # a second run on the same day
        history[0]["added"] += added
    elif added:
        history = [{"date": today, "added": added}] + history
    data = {"updated": today, "samples": [{"id": f, "label": n} for f, n, _ in SAMPLES],
            "rows": rows, "history": history[:26], "unavailable": [ORGS[o][0] for o in failed if o not in {r["id"] for r in rows}]}
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf8", newline="\n")
    print(f"{len(rows)} tokenizers, {len(added)} new")


if __name__ == "__main__":
    main()
