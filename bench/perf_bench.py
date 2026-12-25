"""Speed, latency and memory of the engine and of the tokenizers it is compared with. Writes web/src/data/perf.json.

    python bench/perf_bench.py             everything
    python bench/perf_bench.py --offline   skip the open models' tokenizer files

Close other programs first: these are wall-clock times on one machine. Every figure is the median of repeated runs after
a warm-up run; tokenizers read different text each run. Memory is what Python allocates at the peak (tracemalloc), without the native tokenizer libraries.
"""
import argparse
import ctypes
import gc
import importlib.metadata
import json
import os
import platform
import statistics
import sys
import time
import tracemalloc
from datetime import date
from pathlib import Path

os.environ["TOKENIZERS_PARALLELISM"] = "false"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import tiktoken  # noqa: E402

import public_bench as public  # noqa: E402
import update_tokenizers as ut  # noqa: E402
from snipleaf import pack, router  # noqa: E402
from snipleaf.tokens import count  # noqa: E402

PUBLIC = ROOT / "bench/data/public"
BUDGET = 1500
ms = lambda s: round(s * 1000, 3)


def timed(fn, repeats=9, floor=0.0):
    """-> (last result, seconds per run). Runs at least `repeats` times and for at least `floor` seconds."""
    out = fn()  # warm-up
    runs, start = [], time.perf_counter()
    while len(runs) < repeats or time.perf_counter() - start < floor:
        gc.collect()
        t = time.perf_counter()
        out = fn()
        runs.append(time.perf_counter() - t)
    return out, runs


def spread(runs):
    runs = sorted(runs)
    return {"p50": ms(statistics.median(runs)), "min": ms(runs[0]), "max": ms(runs[-1]), "runs": len(runs)}


def peak_mb(fn):
    gc.collect()
    tracemalloc.start()
    fn()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return round(peak / 1e6, 2)


def stages(text, question, path):
    """Median time in each step of compress(). Steps are the functions router calls; nothing is counted twice."""
    names = {"count": "Count tokens", "detect": "Detect type", "pack_log": "Pack and verify", "pack_json": "Pack and verify",
             "describe_json": "Outline", "totals": "Count log levels", "alerts": "Collect alerts", "select": "Rank and select"}
    saved = {n: getattr(router, n) for n in names}
    depth, spent = [0], {}

    def wrap(name, fn):
        def run(*a, **k):
            depth[0] += 1
            t = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                depth[0] -= 1
                if depth[0] == 0:
                    spent[names[name]] = spent.get(names[name], 0) + time.perf_counter() - t
        return run

    rows = []
    try:
        for n, fn in saved.items():
            setattr(router, n, wrap(n, fn))
        for i in range(10):
            spent.clear()
            t = time.perf_counter()
            router.compress(text, question, BUDGET, path)
            total = time.perf_counter() - t
            if i:
                rows.append({**spent, "Other": total - sum(spent.values())})
    finally:
        for n, fn in saved.items():
            setattr(router, n, fn)
    return [{"stage": k, "ms": ms(statistics.median(r.get(k, 0) for r in rows))} for k in rows[0]]


def ram_gb():
    if sys.platform != "win32":
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
    kb = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb))
    return round(kb.value / 2**20)


def cpu():
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    return platform.processor() or platform.machine()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    read = lambda p: Path(p).read_bytes().decode("utf8", "replace")
    count("warm up")

    compress = []
    for f, kind, q in ut.SAMPLES:
        text = read(ROOT / "server/samples" / f)
        run = lambda: router.compress(text, q, BUDGET, f)
        out, runs = timed(run, 25)
        compress.append({"file": f, "kind": kind, "method": out.method, "before": out.before, "after": out.after,
                         "latency": spread(runs), "tokensPerSecond": round(out.before / statistics.median(runs)),
                         "peakMb": peak_mb(run), "stages": stages(text, q, f)})
        print(compress[-1])

    logs = []
    for name in public.LOGS:
        public.get(public.LOGHUB.format(name), f"{name}.log")
    for p in sorted(PUBLIC.glob("*.log")):
        text = read(p)
        packed, enc = timed(lambda: pack.pack_log(text), 5)
        row = {"name": p.stem, "bytes": len(text.encode()), "before": count(text), "pack": spread(enc),
               "peakMb": peak_mb(lambda: pack.pack_log(text))}
        if packed is not None:
            back, dec = timed(lambda: pack.unpack_log(packed), 5)
            if back != text:
                raise SystemExit(f"{p.name}: round trip failed")
            row |= {"after": count(packed), "unpack": spread(dec)}
        logs.append(row)
        print(row)

    squad = json.loads(public.get(public.SQUAD, "squad.json"))["data"]
    lib = Path(os.__file__).parent
    sources = {
        "Server log": (read(PUBLIC / "OpenStack.log"), "Why did the instance fail to start?", "x.log"),
        "Python code": ("\n\n".join(read(lib / n) for n in ("subprocess.py", "argparse.py", "typing.py", "tarfile.py", "inspect.py",
                                                         "turtle.py", "doctest.py", "pydoc.py", "zipfile/__init__.py", "ast.py")),
                        "How is a timeout handled?", "x.py"),
        "Prose": ("\n\n".join(p["context"] for a in squad for p in a["paragraphs"]), "When was the university founded?", "x.md"),
    }
    scaling = []
    for kind, (text, q, path) in sources.items():
        per = count(text) / len(text)
        for target in (1_000, 3_000, 10_000, 30_000, 100_000):
            part = text[:int(target / per)]
            if len(part) == len(text):
                break
            part = part[:part.rfind("\n") + 1]
            out, runs = timed(lambda: router.compress(part, q, BUDGET, path), 7)
            scaling.append({"kind": kind, "tokens": out.before, "method": out.method, "latency": spread(runs)})
            print(scaling[-1])

    # Every run reads text it has not seen: some tokenizers remember words, so repeating one text doubles their speed.
    code = "\n\n".join(read(p) for p in sorted(lib.glob("*.py")) if p.stat().st_size > 20_000)
    parts = {"Server logs": "\n".join(read(p) for p in sorted(PUBLIC.glob("*.log"))), "Python code": code,
             "Prose": "\n\n".join(p["context"] for a in json.loads(public.get(public.SQUAD_TRAIN, "squad-train.json"))["data"] for p in a["paragraphs"])}
    each, rounds = 200_000, 9
    if min(map(len, parts.values())) < each * rounds:
        raise SystemExit("not enough text for fresh runs")
    chunks = []
    for i in range(rounds):  # spread over the whole source, so each run has a different mix of files
        chunks.append("\n".join(t[(at := i * (len(t) - each) // (rounds - 1)):at + each] for t in parts.values()))
    tokenizers = []

    def speed(name, org, vocab, encode, decode):
        enc, dec, tokens, size, exact = [], [], 0, 0, True
        for i, chunk in enumerate(chunks):
            gc.collect()
            t = time.perf_counter()
            ids = encode(chunk)
            t1 = time.perf_counter()
            text = decode(ids)
            t2 = time.perf_counter()
            exact &= text == chunk
            if i:  # the first is a warm-up
                enc.append(t1 - t)
                dec.append(t2 - t1)
                tokens += len(ids)
                size += len(chunk.encode())
        row = {"name": name, "org": org, "vocab": vocab, "tokens": tokens, "bytes": size, "encode": spread(enc), "decode": spread(dec),
               "encodeMbPerSecond": round(size / sum(enc) / 1e6, 2), "decodeMbPerSecond": round(size / sum(dec) / 1e6, 2),
               "encodeTokensPerSecond": round(tokens / sum(enc)), "decodeTokensPerSecond": round(tokens / sum(dec)),
               "exactRoundTrip": exact}
        tokenizers.append(row)
        print(row)

    failed = []
    for r in json.loads(ut.OUT.read_text(encoding="utf8"))["rows"]:
        try:
            if not r["open"]:
                e = tiktoken.get_encoding(r["id"])
                speed(r["model"], r["org"], r["vocab"], lambda t: e.encode_ordinary(t), e.decode)
                tokenizers[-1]["library"] = "tiktoken"
            elif not args.offline:
                if r["id"] == "moonshotai":
                    # Its vocabulary runs in tiktoken with our own split rule, so its speed would not be comparable.
                    failed.append({"name": r["model"], "why": "runs with our own split rule, so its speed is not comparable"})
                    continue
                raw = ut.fetch(r["url"] + "/resolve/main/tokenizer.json")
                tok = ut.Tokenizer.from_str(raw.decode("utf8")).compile()
                speed(r["model"], r["org"], r["vocab"],
                      lambda t: tok.encode(t, add_special_tokens=False, padding=None, truncation=None).ids,
                      lambda ids: tok.decode(ids, skip_special_tokens=False))
                tokenizers[-1]["library"] = "tokenizers"
        except Exception as ex:
            failed.append({"name": r["model"], "why": "its tokenizer could not be read"})
            print("skipped", r["model"], repr(ex)[:200])

    data = {
        "measured": date.today().isoformat(),
        "machine": {"cpu": cpu(), "threads": os.cpu_count(), "ramGb": ram_gb(), "os": f"{platform.system()} {platform.release()}",
                    "python": platform.python_version(),
                    "libraries": {p: importlib.metadata.version(p) for p in ("tiktoken", "tokenizers")}},
        "budget": BUDGET, "compress": compress, "logs": logs, "scaling": scaling,
        "tokenizerText": {"runs": rounds - 1, "charactersPerRun": each * len(parts), "parts": list(parts)}, "tokenizers": tokenizers, "skipped": failed,
    }
    (ROOT / "web/src/data/perf.json").write_text(json.dumps(data, indent=1), encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
