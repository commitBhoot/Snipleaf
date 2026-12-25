"""Records what the engine really does with the three samples, for the "How it works" page and docs/design.md. Writes web/src/data/architecture.json.

    python scripts/make_architecture.py

It calls the engine's own functions and only listens in on them; no result is typed by hand.
"""
import json
import re
from pathlib import Path

import tiktoken

from snipleaf import router, runner
from snipleaf import select as sel
from snipleaf.pack import _LOG, _dumps, pack_json, pack_log, unpack_json, unpack_log
from snipleaf.safety import mask
from snipleaf.tokens import count

ROOT = Path(__file__).resolve().parents[1]
BUDGET = 1500
SAMPLES = [
    ("incident.log", "Server log", "Why did checkout start failing?"),
    ("services.json", "JSON", "Which services run a single replica, and who owns them?"),
    ("select.py", "Python code", "How does the selection stay within the token budget?"),
]


def read(name):
    return (ROOT / "server/samples" / name).read_text(encoding="utf-8")


def pipeline(name, label, question):
    """The value after every step of router.compress, worked out with the functions it calls."""
    text = read(name)
    kind = router.detect(text, name)
    packed = pack_json(text) if kind == "json" else pack_log(text) if kind == "log" else None
    final = router.compress(text, question, BUDGET, name)
    size = count(packed if packed is not None else text)
    out = {"id": name, "label": label, "question": question, "lines": len(text.splitlines()), "chars": len(text),
           "before": count(text), "kind": kind, "packed": None if packed is None else count(packed), "size": size,
           "fits": size <= BUDGET, "method": final.method, "lossless": final.lossless, "after": final.after}
    if not out["fits"] and kind == "log":
        totals, alerts = router.totals(text), router.alerts(text, BUDGET * 2 // 5)
        digest = "\n".join(filter(None, (totals, alerts)))
        s = sel.select(text, question, BUDGET - count(digest) - 2, name)
        assert digest + "\n\n" + s.text == final.text
        out |= {"totals": totals, "kinds": alerts.count("\n"), "digest": count(digest), "selected": count(s.text),
                "keptLines": s.kept_lines}
    elif not out["fits"]:
        s = sel.select(text, question, BUDGET, name)
        assert s.text == final.text
        out |= {"selected": count(s.text), "keptLines": s.kept_lines}
    return out


def outline_example(budget=300):
    """None of the samples needs the outline at 1500 tokens, so show a budget at which one does."""
    r = router.compress(read("services.json"), SAMPLES[1][2], budget, "services.json")
    assert r.method == "json-outline"
    return {"file": "services.json", "budget": budget, "after": r.after, "text": r.text}


def log_example(start, n):
    """A few lines of incident.log: what is written per line, and which parts come from the template."""
    text = "\n".join(read("incident.log").split("\n")[start:start + n])
    packed = pack_log(text)
    assert packed and unpack_log(packed) == text
    legend, *lines = packed.split("\n")
    slot, same, named, _ = _LOG.fullmatch(legend).groups()
    assert not same and not named, "pick lines that need neither <=n> nor @n"
    cut = lines.index("---")
    templates = dict(ln.split("=", 1) for ln in lines[:cut])
    rows, prev = [], []
    for original, ln in zip(text.split("\n"), lines[cut + 1:]):
        if ln[:1] in ("=", ""):
            rows.append({"row": ln, "parts": [[original, False]]})
            continue
        parts = templates[ln.split(" ", 1)[0]].split(slot)
        written = ln.split(" ", len(parts) - 1)[1:]
        prev = [prev[k] if v == "^" else v for k, v in enumerate(written)]
        pieces = [x for p, v in zip(parts, prev + [""]) for x in ([p, False], [v, True]) if x[0]]
        assert "".join(p for p, _ in pieces) == original
        rows.append({"row": ln, "parts": pieces})
    return {"from": start + 1, "before": count(text), "after": count(packed), "chars": len(text), "legend": legend,
            "templates": [f"{i}={t}" for i, t in templates.items()], "rows": rows}


def json_example(n):
    """The first records of services.json, and where each field of the first record ends up."""
    records = json.loads(read("services.json"))
    total, records = len(records), records[:n]
    text = json.dumps(records, indent=2, ensure_ascii=False)
    packed = pack_json(text)
    assert packed and unpack_json(packed) == records
    lines = packed.split("\n")
    part = lambda word: json.loads(next((ln[len(word) + 1:] for ln in lines if ln.startswith(word + " ")), "{}"))
    const, derived = part("const"), part("derived")
    bases = {k: base for base, ks in derived.items() for k in ks}

    def fields(o, c, pre=""):
        for k, v in o.items():
            if isinstance(v, dict):
                yield from fields(v, c.get(k, {}), pre + k + ".")
            else:
                name = pre + k
                yield {"field": name, "value": _dumps(v), "role": "const" if k in c else "derived" if name in bases else "column",
                       "from": bases.get(name)}

    order = '[{"b":1,"a":2,"note":"first record"},{"b":3,"a":4,"note":"second record"},{"a":5,"b":6,"note":"third record"}]'
    back = _dumps(unpack_json(pack_json(order)))
    assert json.loads(order) == json.loads(back) and order != back
    return {"records": n, "total": total, "before": count(text), "after": count(packed), "lines": lines,
            "fields": list(fields(records[0], const)), "order": {"before": order, "after": back}}


def refused():
    """JSON that pack_json will not touch, because Python itself would change it. Each case is tried here."""
    rows = lambda v: "[" + ",".join('{"name":"service-%d","region":"eu-west-1","value":%s}' % (i, v) for i in range(6)) + "]"
    assert pack_json(rows("1"))
    cases = {"the same key twice in one object": rows('1,"value":2'),
             "decimals too long for a float": rows("0.12345678901234567890123"), "NaN": rows("NaN"), "negative zero": rows("-0")}
    assert all(pack_json(t) is None for t in cases.values())
    return list(cases)


def selection(name="select.py"):
    """Real scores and choices. The engine's functions are wrapped to note what they return, then put back."""
    question, text = next(q for f, _, q in SAMPLES if f == name), read(name)
    scores, renders = [], []
    bm25, render = sel._bm25, sel._render

    def heard_bm25(query, tfs, lengths):
        scores.append(bm25(query, tfs, lengths))
        return scores[-1]

    def heard_render(doc, chosen):
        out = render(doc, chosen)
        renders.append((len(chosen), count(out)))
        return out

    doc, cache = sel._Doc(text, name), {}
    query = set(sel._words(" ".join(w for w in question.split() if w.lower().strip("?!.,;:") not in sel._STOP), cache))
    sel._bm25, sel._render = heard_bm25, heard_render
    try:
        ranked = sorted(sel._score(doc, query, cache, question), key=lambda c: -c[0])
        chosen, body = sel._pack(doc, ranked, BUDGET)
    finally:
        sel._bm25, sel._render = bm25, render
    assert body == sel.select(text, question, BUDGET, name).text
    outer, inner = scores
    places = [(k, a, b) for k, s in enumerate(doc.sections) for a, b in s.pieces]
    by_place = dict(zip(places, inner))
    top = []
    for s, k, a, b in ranked:
        assert abs(s - outer[k] - by_place[k, a, b]) < 1e-9
        top.append({"name": doc.sections[k].name or "top level", "lines": doc.where(a, b), "section": round(outer[k], 2),
                    "piece": round(by_place[k, a, b], 2), "tokens": count(text[a:b]), "kept": (s, k, a, b) in chosen})
    runs = [{"name": n or "top level", "from": doc.line(a), "to": doc.line(max(a, b - 1)), "tokens": count(text[a:b])}
            for n, a, b in sel._runs(doc, chosen)]
    words = [{"word": (bare := w.strip("?!.,;:")), "stems": [] if bare.lower() in sel._STOP else sorted(set(sel._words(bare, {})))}
             for w in question.split()]
    return {"file": name, "question": question, "words": words, "lines": len(doc.lines), "sections": len(doc.sections),
            "pieces": len(places), "scored": len(ranked), "chosen": len(chosen), "budget": BUDGET, "ranked": top, "runs": runs,
            "firstPass": {"pieces": renders[0][0], "tokens": renders[0][1]}, "final": count(body)}


def merges(word):
    """Byte pair encoding by hand with the real merge ranks: join the pair with the lowest rank until none is left."""
    enc = tiktoken.get_encoding("o200k_base")
    ranks, parts = enc._mergeable_ranks, [bytes([b]) for b in word.encode()]
    steps = [{"parts": [p.decode() for p in parts], "joined": None, "rank": None}]
    while pairs := [(ranks[a + b], i) for i, (a, b) in enumerate(zip(parts, parts[1:])) if a + b in ranks]:
        rank, i = min(pairs)
        parts[i:i + 2] = [parts[i] + parts[i + 1]]
        steps.append({"parts": [p.decode() for p in parts], "joined": i, "rank": rank})
    ids = enc.encode(word)
    assert [enc.decode_single_token_bytes(i) for i in ids] == parts
    return {"word": word, "steps": steps, "ids": ids, "vocabulary": len(ranks)}


def commands():
    """What the runner says to a few commands. Nothing is started: only the check is called."""
    tried = [["pytest", "-q"], ["git", "diff", "--output=notes.txt"], ["git", "show", "HEAD:.env"], ["pytest", "../other"],
             ["curl", "example.com"]]
    return [{"argv": a, "refusal": runner._refusal(a, runner.DEFAULT_ALLOW)} for a in tried]


def masked(text="DATABASE_URL=postgres://shop:not-a-real-password@db/shop"):
    out, hits = mask(text)
    assert hits == 1 and mask(out) == (out, 0)
    return {"before": text, "after": out}


def bench():
    """The rows of bench/results.txt that the decisions refer to."""
    text = (ROOT / "bench/results.txt").read_text(encoding="utf-8")

    def tokens(label):
        m = re.search(rf"^\s*{re.escape(label)}\s+(\d+)\s+(\d+)", text, re.M)
        return {"before": int(m[1]), "after": int(m[2])}

    code = text[text.index("CODE SELECTION"):]
    recall = lambda label: [int(x) for x in re.search(rf"^\s*{re.escape(label)}(.*)$", code, re.M)[1].replace("%", "").split()]
    return {"vowels": tokens("drop vowels (lossy)"), "filler": tokens("drop filler words (lossy)"),
            "file": re.search(r"CODE SELECTION \((\S+)\)", code)[1], "questions": int(re.search(r"(\d+) questions", code)[1]),
            "atPercent": [2, 5, 10, 20], "pieces": recall("small units alone (sentence/line block)"),
            "sections": recall("structural units (paragraph/function)"), "both": recall("two-stage: structure, then small units")}


if __name__ == "__main__":
    fallback = lambda t: (len(t.encode("utf-8", "replace")) + 3) // 4  # the rule in tokens.count when tiktoken is missing
    data = {
        "budget": BUDGET,
        "samples": [pipeline(*s) for s in SAMPLES],
        "outline": outline_example(),
        "log": log_example(1456, 8),
        "json": json_example(4),
        "refused": refused(),
        "selection": selection(),
        "merge": merges("rebalancing"),
        "fallback": [{"file": n, "tokens": count(read(n)), "estimate": fallback(read(n))} for n, *_ in SAMPLES],
        "commands": commands(),
        "masked": masked(),
        "allowed": [" ".join(c) for c in runner.DEFAULT_ALLOW],
        "bench": bench(),
    }
    path = ROOT / "web/src/data/architecture.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(path, path.stat().st_size)
