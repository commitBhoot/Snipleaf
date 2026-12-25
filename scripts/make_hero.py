"""Record what the engine really does with the three sample documents and write web/src/data/hero.json for the home page.

Run it again whenever the engine, the samples or their questions change:  .venv/Scripts/python scripts/make_hero.py
It stops if its totals differ from web/src/data/tokenizers.json.
"""
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import tiktoken

from snipleaf import runner
from snipleaf.pack import pack_log, unpack_log
from snipleaf.router import compress, kept_map
from snipleaf.safety import mask
from snipleaf.tokens import count

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "server/samples"
DATA = ROOT / "web/src/data"
OUT = DATA / "hero.json"
BUDGET = 1500
# First and last line of the part shown as keys. The rest of the document is only counted.
WINDOWS = {"incident.log": (1191, 1195), "services.json": None, "select.py": (424, 433)}
ANSWERS = ("ledger", "tax")  # the two records of services.json that answer its question; the first is also shown in full
ENC = tiktoken.get_encoding("o200k_base")


def questions():
    """The questions of web/src/data/samples.ts, so the two can never differ."""
    source = (DATA / "samples.ts").read_text("utf-8")
    return dict(re.findall(r"id: '([^']+)'.*?question: '([^']+)'", source))


def tokens(text):
    """(token text, start, end) in characters. A character split over several tokens is one entry."""
    out, at, held = [], 0, b""
    for t in ENC.encode(text, disallowed_special=()):
        held += ENC.decode_single_token_bytes(t)
        try:
            piece = held.decode("utf-8")
        except UnicodeDecodeError:
            continue
        out.append((piece, at, at + len(piece)))
        at, held = at + len(piece), b""
    assert "".join(p for p, _, _ in out) == text
    return out


def sent_lines(result, text):
    """Line numbers whose full text is in what is sent: excerpts, and the first example of each warning or error."""
    lines, sent = text.split("\n"), set()
    for n, example in re.findall(r"^L(\d+) x\d+: (.*)$", result, re.M):
        if lines[int(n) - 1].strip() == example:
            sent.add(int(n))
    for a, b in re.findall(r"^(?:##.*|\.\.\.) L(\d+)(?:-(\d+))?$", result, re.M):
        span = range(int(a), int(b or a) + 1)
        assert "\n".join(lines[n - 1] for n in span) in result, f"L{a}-{b} is not word for word"
        sent.update(span)
    return sent


def rows_of(text, first, last, sent=None):
    """The tokens of lines first..last, cut out of the tokens of the whole text, grouped by the line they start on."""
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)
    rows = {n: [] for n in range(first, last + 1)}
    for piece, a, b in tokens(text):
        n = next((n for n in rows if starts[n - 1] <= a < starts[n]), None)
        if n:
            rows[n].append(piece)
            assert b <= starts[n] or not (sent and {n, n + 1} & sent), "a token spans a sent and a cut line"
    return [{"line": n, "sent": sent is None or n in sent, "tokens": t} for n, t in rows.items() if t]


def record(name, question):
    text = (SAMPLES / name).read_text("utf-8")
    r = compress(text, question, BUDGET, name)
    known = next(x for x in json.loads((DATA / "tokenizers.json").read_text("utf-8"))["rows"] if x["id"] == "o200k_base")
    assert known["counts"][name] == {"before": r.before, "after": r.after}, f"{name}: totals differ from tokenizers.json"
    lines = text.splitlines()
    doc = {"id": name, "question": question, "method": r.method, "lossless": r.lossless, "before": r.before, "after": r.after,
           "lines": len(lines)}
    if r.method == "packed-json":
        first = next(i for i, ln in enumerate(lines, 1) if f'"name": "{ANSWERS[0]}"' in ln) - 1
        last = next(i for i, ln in enumerate(lines[first:], first + 1) if re.match(r"  \}", ln))
        packed = r.text.split("\n")
        assert [x["name"] for x in json.loads(text) if x["replicas"] == 1] == list(ANSWERS)
        found = [i for i, ln in enumerate(packed, 1) if ln.startswith(tuple(a + "," for a in ANSWERS))]
        return doc | {"rows": rows_of(text, first, last), "packed": [row for i in found for row in rows_of(r.text, i, i)],
                      "records": len(json.loads(text)), "once": [ln for ln in packed[:found[0]] if re.match(r"const|derived|cols", ln)]}
    sent = sent_lines(r.text, text)
    return doc | {"rows": rows_of(text, *WINDOWS[name], sent), "sentLines": len(sent), "kept": kept_map(r.text, r.method, len(lines))}


def packing():
    text = (SAMPLES / "incident.log").read_text("utf-8")
    packed = pack_log(text)
    assert unpack_log(packed) == text
    template, line = '=<> INFO gateway GET /api/cart status=200 ms=<>', re.compile(r"\S+ INFO gateway GET /api/cart status=200 ms=\d+$")
    name = next(ln for ln in packed.split("\n") if ln.endswith(template)).split("=")[0]
    body = packed.split("\n---\n", 1)[1].split("\n")
    pairs = []  # "^" means "same value as the row above", so rows that use it cannot be read alone
    for row in (ln for ln in body if ln.startswith(name + " ") and "^" not in ln):
        _, when, ms = row.split(" ")
        original = f"{when} INFO gateway GET /api/cart status=200 ms={ms}"
        assert line.match(original) and original in text
        pairs.append((original, row))
    return {"before": count(text), "after": count(packed), "original": [o for o, _ in pairs[:3]], "template": name + template,
            "rows": [r for _, r in pairs[:3]]}


def commands():
    """A small throw-away project with one failing test, run through the same allowlist and filter as the MCP tool."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "test_prices.py").write_text(
            "import pytest\n\n\ndef total(price, count):\n    return price * count if count < 100 else price * 100\n\n\n"
            "@pytest.mark.parametrize('n', range(1, 102))\ndef test_total(n):\n    assert total(2, n) == 2 * n\n", "utf-8")
        os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]  # this environment's pytest
        argv = ["pytest", "-v", "--color=no"]
        code, raw = runner.run(argv, Path(folder))
    out = runner.filter_output(raw, code)
    return {"argv": argv[:2], "tests": 101, "exit": code, "before": count(raw), "after": count(out), "text": out}


def secrets():
    text = "DB_HOST=db.internal\nDB_PASSWORD=plum-tractor-42\nAPI_KEY=example-key-7f3a91"
    hidden, n = mask(text)
    return {"original": text.split("\n"), "masked": hidden.split("\n"), "count": n}


def scene():
    """The moving picture at the top of the home page: a stretch of the log around its cause, and the start of what is sent."""
    name = "incident.log"
    text = (SAMPLES / name).read_text("utf-8")
    result = compress(text, questions()[name], BUDGET, path=name).text
    rows = rows_of(text, 1187, 1199, sent_lines(result, text))
    sent = [line for line in result.split("\n") if line.strip()][:9]
    return {"rows": rows, "sent": [[p for p, _, _ in tokens(line)] for line in sent], "answer": next(i for i, line in enumerate(sent) if line.startswith("L1193 "))}


def main():
    data = {"recorded": date.today().isoformat(), "budget": BUDGET, "docs": [record(n, q) for n, q in questions().items()],
            "scene": scene(), "packing": packing(), "commands": commands(), "secrets": secrets()}
    out = json.dumps(data, ensure_ascii=False, indent=1)
    assert Path.home().name not in out, "a path of this computer is in the output"
    OUT.write_text(out + "\n", "utf-8", newline="\n")
    for d in data["docs"]:
        print(d["id"], d["method"], d["before"], d["after"], [(r["line"], r["sent"], len(r["tokens"])) for r in d["rows"]][:12])
    return data


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
