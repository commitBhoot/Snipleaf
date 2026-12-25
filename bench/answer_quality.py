"""Does a real model answer as well from our shortened text as from the full text? Uses the OpenAI API and costs money.

  python bench/answer_quality.py          shows the expected cost and calls nothing
  python bench/answer_quality.py --run    runs it (OPENAI_API_KEY from .env or the environment)

Articles: SQuAD questions, full article against our 500-token excerpt. An answer counts if it contains an accepted answer.
JSON: one field of one GitHub record, compact JSON against packed.
Logs: 150 lines, plain against packed. The question gives a value found on one line only and asks for that line's time.
"""
import argparse
import json
import os
import random
import re
import string
import sys
from concurrent.futures import ThreadPoolExecutor

from get_data import ensure
from public_bench import LOGHUB, ROOT, SEED, SQUAD, get, interval
from snipleaf.pack import pack_json, pack_log
from snipleaf.select import select
from snipleaf.tokens import count

MODEL, PRICE_IN, PRICE_OUT = "gpt-6-luna", 0.10, 0.50  # USD per million; developers.openai.com/api/docs/pricing, 2026-12-24
MAX_USD, MAX_OUTPUT = 0.50, 1500
RULES = "Answer from the document only, in as few words as possible. If the answer is not in it, reply: not found."
TIME = re.compile(r"\d\d:\d\d:\d\d")


def plain(s):
    s = "".join(c for c in s.lower() if c not in string.punctuation)
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", s).split())


def articles(n, rng):
    items = []
    for a in json.loads(get(SQUAD, "squad.json"))["data"]:
        doc = "\n\n".join(p["context"].strip() for p in a["paragraphs"])
        items += [(doc, q["question"].strip(), [x["text"] for x in q["answers"]]) for p in a["paragraphs"] for q in p["qas"]]
    return [("article", q, gold, doc, select(doc, q, 500, "a.txt").text) for doc, q, gold in rng.sample(items, n)]


def logs(n, rng):
    out, names = [], ["OpenSSH", "Hadoop", "Zookeeper", "Linux", "Spark"]
    while len(out) < n:
        name = names[len(out) % len(names)]
        lines = get(LOGHUB.format(name), name + ".log").replace("\r\n", "\n").split("\n")
        at = rng.randrange(len(lines) - 150)
        part = lines[at:at + 150]
        text = "\n".join(part)
        packed = pack_log(text)
        line = rng.choice(part)
        time = TIME.search(line)
        values = [w for w in re.findall(r"[\w./-]*\d[\w./-]*", line[time.end():] if time else "") if len(w) > 3 and text.count(w) == 1]
        if packed and values:
            q = f"One line contains {rng.choice(values)}. What time (hh:mm:ss) does that line have?"
            out.append(("log", q, [time[0]], text, packed))
    return out



def records(n, rng):
    """GitHub search results, eight records at a time: compact JSON against packed. Asks for one field of one record."""
    ensure("kr.json")
    data, out = json.loads((ROOT / "bench/data/kr.json").read_text(encoding="utf8")), []
    while len(out) < n:
        some = rng.sample(data, 8)
        text = json.dumps(some, ensure_ascii=False, separators=(",", ":"))
        packed, r = pack_json(text), rng.choice(some)
        field = rng.choice([k for k, v in r.items() if isinstance(v, (str, int)) and not isinstance(v, bool) and v != ""
                            and len(str(v)) < 80 and k not in ("full_name", "name")])
        if packed:
            out.append(("json", f"What is {field} of the record whose full_name is {r['full_name']}?", [str(r[field])], text, packed))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    p.add_argument("--n", type=int, default=100, help="questions of each kind")
    p.add_argument("--only", choices=["article", "log", "json"])
    p.add_argument("--seed", type=int, default=1, help="another number asks other questions")
    a = p.parse_args()
    rng = random.Random(SEED + a.seed)
    kinds = {"article": articles, "log": logs, "json": records}
    cases = [c for k, make in kinds.items() if a.only in (None, k) for c in make(a.n, rng)]
    tokens = sum(count(c[3]) + count(c[4]) + 150 for c in cases)
    likely, worst = ((tokens * PRICE_IN + 2 * len(cases) * o * PRICE_OUT) / 1e6 for o in (300, MAX_OUTPUT))
    print(f"{2 * len(cases)} calls to {MODEL}, about {tokens:,} input tokens: roughly ${likely:.2f}, at most ${worst:.2f}")
    if worst > MAX_USD:
        sys.exit(f"That is over this script's ${MAX_USD:.2f} limit. Use a smaller --n.")
    if not a.run:
        sys.exit("Nothing was called. Add --run to run it.")

    env = ROOT / ".env"
    if not os.environ.get("OPENAI_API_KEY") and env.exists():
        for ln in env.read_text(encoding="utf-8-sig").splitlines():
            if ln.startswith("OPENAI_API_KEY="):
                os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip("\"'")
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("No key yet: put it in .env after OPENAI_API_KEY= and save the file.")
    import openai
    client = openai.OpenAI(max_retries=2, timeout=90)

    def ask(doc, q):
        r = client.responses.create(model=MODEL, instructions=RULES, max_output_tokens=MAX_OUTPUT, store=False,
                                    input=f"<document>\n{doc}\n</document>\n\nQuestion: {q}")
        return r.output_text, r.usage.input_tokens, r.usage.output_tokens

    def both(c):
        return [ask(c[3], c[1]), ask(c[4], c[1])]

    try:
        ask("The sky is blue.", "What colour is the sky?")  # fail early, before the real run
        with ThreadPoolExecutor(6) as pool:
            replies = list(pool.map(both, cases))
    except openai.OpenAIError as e:
        sys.exit(f"OpenAI refused or failed: {type(e).__name__}, code {getattr(e, 'code', None)}")
    result = {"model": MODEL}
    for kind in dict.fromkeys(c[0] for c in cases):
        rows = [(c, r) for c, r in zip(cases, replies) if c[0] == kind]
        right = [[any(plain(g) in plain(r[i][0]) for g in c[2]) for c, r in rows] for i in (0, 1)]
        used = [sum(r[i][1] for _, r in rows) for i in (0, 1)]
        result[kind] = {"questions": len(rows), "full": sum(right[0]), "short": sum(right[1]),
                        "fullRange": interval(sum(right[0]), len(rows)), "shortRange": interval(sum(right[1]), len(rows)),
                        "onlyFull": sum(x and not y for x, y in zip(*right)), "onlyShort": sum(y and not x for x, y in zip(*right)),
                        "fullTokens": used[0], "shortTokens": used[1]}
        print(kind, result[kind])
        for (c, r), x, y in zip(rows, *right):
            if x and not y:
                print("  lost:", ascii(c[1][:100]), "| wanted", ascii(c[2][0][:40]), "| got", ascii(r[1][0][:60]))
    spent = sum(r[i][1] * PRICE_IN + r[i][2] * PRICE_OUT for r in replies for i in (0, 1)) / 1e6
    print(f"cost about ${spent:.3f}")
    (ROOT / f"bench/results_answers_{a.only or 'both'}_{a.seed}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
