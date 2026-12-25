"""Public benchmarks, repeatable by anyone: python bench/public_bench.py   (writes web/src/data/benchmarks.json)

1. SQuAD 1.1 dev set: each Wikipedia article is one document, questions were written by people who are not us. A question
   counts as kept when the whole sentence holding the answer is in what we would send. Every method gets the same budget.
2. LogHub: 2,000-line samples of 16 real systems, packed losslessly and decoded back to check.
"""
import json
import random
import re
import sys
import time
import urllib.request
from collections import Counter
from datetime import date
from math import log, sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from snipleaf.pack import pack_log, unpack_log
from snipleaf.select import select
from snipleaf.tokens import count

CACHE = ROOT / "bench/data/public"
SQUAD = "https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json"
SQUAD_TRAIN = SQUAD.replace("dev", "train")
LOGHUB = "https://raw.githubusercontent.com/logpai/loghub/master/{0}/{0}_2k.log"
LOGS = ["Android", "Apache", "BGL", "HDFS", "HPC", "Hadoop", "HealthApp", "Linux", "Mac", "OpenSSH", "OpenStack", "Proxifier",
        "Spark", "Thunderbird", "Windows", "Zookeeper"]
N, SEED, BUDGETS = 1000, 20261224, (250, 500, 1000)


def get(url, name):
    f = CACHE / name
    if not f.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_bytes(urllib.request.urlopen(url, timeout=60).read())
    return f.read_bytes().decode("utf8", "replace")


words = lambda s: re.findall(r"\w+", s.lower())


def hundred_words(text):
    w = [m.span() for m in re.finditer(r"\S+", text)]
    return [text[w[i][0]:w[min(i + 99, len(w) - 1)][1]] for i in range(0, len(w), 100)]


def sentences(text):
    return [s for par in text.split("\n\n") for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(\[])", par) if s.strip()]


class Ranked:
    """Plain BM25 over equal pieces: 100-word chunks (the usual retrieval setup) or single sentences."""
    def __init__(self, units):
        self.units = units
        self.size = [count(u) + 1 for u in self.units]
        self.tf = [Counter(words(u)) for u in self.units]
        self.df = Counter(x for t in self.tf for x in t)
        self.avg = sum(sum(t.values()) for t in self.tf) / len(self.tf)

    def select(self, q, budget):
        n = len(self.units)
        def score(t):
            k = 1.2 * (0.25 + 0.75 * sum(t.values()) / self.avg)
            return sum(log(1 + (n - self.df[x] + 0.5) / (self.df[x] + 0.5)) * t[x] * 2.2 / (t[x] + k) for x in set(words(q)) if x in t)
        out, used = [], 0
        for i in sorted(range(n), key=lambda i: -score(self.tf[i])):
            if used + self.size[i] <= budget:
                out.append(i)
                used += self.size[i]
        return "\n".join(self.units[i] for i in sorted(out))


def sentence(par, start, end):
    """The sentence of the paragraph that holds the answer."""
    a = max([m.end() for m in re.finditer(r"[.!?][\"')\]]*\s+(?=[A-Z\"'(\[])", par) if m.end() <= start], default=0)
    b = min([m.start() + 1 for m in re.finditer(r"[.!?][\"')\]]*(?:\s+(?=[A-Z\"'(\[])|$)", par) if m.start() >= end], default=len(par))
    return par[a:b].strip()


def interval(k, n):
    """95% Wilson interval, in percent."""
    p, z = k / n, 1.96
    mid, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(100 * (mid - half), 1), round(100 * (mid + half), 1)]


def squad():
    items = []
    for a in json.loads(get(SQUAD, "squad.json"))["data"]:
        doc = "\n\n".join(p["context"].strip() for p in a["paragraphs"])
        for p in a["paragraphs"]:
            for q in p["qas"]:
                s = q["answers"][0]["answer_start"]
                items.append((a["title"], doc, q["question"].strip(), sentence(p["context"], s, s + len(q["answers"][0]["text"]))))
    items = random.Random(SEED).sample(items, N)
    flat = lambda s: re.sub(r"\s+", " ", s)
    chunks, sizes = {}, {}
    for t, doc, _, _ in items:
        if t not in chunks:
            chunks[t], sizes[t] = (Ranked(hundred_words(doc)), Ranked(sentences(doc))), count(doc)
    rows, spent, calls = [], 0.0, 0
    for b in BUDGETS:
        kept, sent = Counter(), Counter()
        for t, doc, q, gold in items:
            t0 = time.perf_counter()
            ours = select(doc, q, b, "a.txt").text
            spent += time.perf_counter() - t0
            calls += 1
            share = b / sizes[t]
            outs = {"ours": ours, "sentences": chunks[t][1].select(q, b), "chunks": chunks[t][0].select(q, b), "start": doc[:int(len(doc) * share)]}
            for k, o in outs.items():
                # line-range headers may fall inside a passage; the sentence itself has to be there in one piece
                kept[k] += flat(gold) in flat(re.sub(r"^(##.*|\.\.\.) L\d+(-\d+)?$", "", o, flags=re.M))
                sent[k] += count(o)
        rows.append({"budget": b, **{k: {"kept": round(100 * kept[k] / N, 1), "range": interval(kept[k], N), "sent": round(sent[k] / N)} for k in kept}})
        print(rows[-1], flush=True)
    return {"questions": N, "articles": len(sizes), "full": round(sum(sizes[t] for t, *_ in items) / N), "ms": round(1000 * spent / calls), "rows": rows}


def loghub():
    rows = []
    for name in LOGS:
        text = get(LOGHUB.format(name), name + ".log")
        packed = pack_log(text)
        assert packed is None or unpack_log(packed) == text, name
        a = count(text)
        rows.append({"name": name, "before": a, "after": count(packed) if packed else a})
        print(rows[-1], flush=True)
    return rows


if __name__ == "__main__":
    data = {"measured": date.today().isoformat(), "tokenizer": "o200k_base", "squad": squad(), "loghub": loghub()}
    (ROOT / "web/src/data/benchmarks.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf8", newline="\n")
