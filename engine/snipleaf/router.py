"""Pick the cheapest faithful form of a text: lossless packing if it fits, question-aware selection if not."""
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import PurePath
import re

from .pack import describe_json, pack_json, pack_log
from .select import select
from .tokens import count

_VALUE = re.compile(r"(?<!\S)\S*\d\S*")
LOG_EXT = {".log", ".out"}
CODE_OR_PROSE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".c", ".h", ".cpp", ".cs", ".rb",
                     ".php", ".sh", ".sql", ".html", ".css", ".md", ".rst", ".toml", ".yaml", ".yml", ".csv"}


@dataclass
class Result:
    text: str
    method: str      # full | packed-log | packed-json | json-outline | selected | no-match
    before: int
    after: int
    lossless: bool


def detect(text: str, path: str = "") -> str:
    ext = PurePath(path).suffix.lower()
    if ext in CODE_OR_PROSE_EXT:
        return "text"
    if ext in LOG_EXT:
        return "log"
    if text.lstrip()[:1] in ("{", "["):
        try:
            json.loads(text)
            return "json"
        except (ValueError, RecursionError):
            pass
    lines = [ln for ln in text.splitlines()[:400] if ln.strip()]
    shapes = Counter(_VALUE.sub("#", ln) for ln in lines)
    repetitive = len(lines) >= 20 and len(shapes) < 0.4 * len(lines)
    return "log" if repetitive and sum("#" in s for s in shapes) > len(shapes) / 2 else "text"


SEVERE = re.compile(r"\b(warn(ing)?|error|fatal|critical|severe|panic|exception)\b", re.I)


LEVEL = re.compile(r"\b(TRACE|DEBUG|INFO|NOTICE|WARN(?:ING)?|ERROR|FATAL|CRITICAL|SEVERE|PANIC)\b")


def totals(text: str) -> str:
    """Lines per level over the whole log, because "how many errors" cannot be answered from an excerpt."""
    lines = text.splitlines()
    n = Counter(m[1] for ln in lines if (m := LEVEL.search(ln)))
    return f"Whole log: {len(lines)} lines; " + ", ".join(f"{k} {v}" for k, v in n.most_common()) if n else ""


def alerts(text: str, budget: int) -> str:
    """Each distinct kind of warning or error once: line number, count, first example. Rarest kinds win when space
    is short, because the line that explains an incident is often logged once and shares no words with the question."""
    seen = {}
    for n, line in enumerate(text.split("\n"), 1):
        if SEVERE.search(line):
            seen.setdefault(_VALUE.sub("#", line), [n, line.strip()[:300], 0])[2] += 1
    head, kept = "Kinds of warning and error (first line, count, example):", []
    used = count(head) + 1
    for n, line, times in sorted(seen.values(), key=lambda v: (v[2], v[0])):
        row = f"L{n} x{times}: {line}"
        size = count(row) + 1
        if used + size <= budget:
            kept.append((n, row))
            used += size
    return "\n".join([head, *(r for _, r in sorted(kept))]) if kept else ""


def _fit(text: str, budget: int) -> str:
    """The start of text, cut to the budget."""
    note = "\n... cut to fit"
    while (size := count(text)) > budget:
        text = text.removesuffix(note)
        text = text[:min(len(text) - 1, int(len(text) * budget / size * 0.95))] + note
    return text


def compress(text: str, question: str = "", budget: int = 1500, path: str = "") -> Result:
    before = count(text)
    kind = detect(text, path)
    packed = pack_json(text) if kind == "json" else pack_log(text) if kind == "log" else None
    best, method = (packed, f"packed-{kind}") if packed is not None else (text, "full")
    size = count(best)
    if size <= budget:
        return Result(best, method, before, size, True)
    if kind == "json":
        try:
            out = _fit(describe_json(text), budget)
            if count(out) < size:
                return Result(out, "json-outline", before, count(out), False)
        except ValueError:
            pass
    if kind == "log" and (digest := "\n".join(filter(None, (totals(text), alerts(text, budget * 2 // 5))))):
        sel = select(text, question, budget - count(digest) - 2, path)
        out = digest + "\n\n" + sel.text
        return Result(out, "selected", before, count(out), False)
    sel = select(text, question, budget, path)
    return Result(sel.text, "selected" if sel.matched else "no-match", before, count(sel.text), False)


def kept_map(context, method, total_lines, buckets=120):
    """Share of each slice of the document that is sent, for the picture in the UI."""
    if method in ("full", "packed-log", "packed-json"):
        return [1.0] * buckets
    if method != "selected":
        return [0.0] * buckets
    kept = {int(n) for n in re.findall(r"^L(\d+) x\d+: ", context, re.M)}
    for a, b in re.findall(r"^(?:##.*|\.\.\.) L(\d+)(?:-(\d+))?$", context, re.M):
        kept.update(range(max(1, int(a)), min(total_lines, int(b or a)) + 1))
    out = []
    for i in range(buckets):
        lo = i * total_lines // buckets + 1
        hi = max(lo, (i + 1) * total_lines // buckets)
        out.append(round(sum(n in kept for n in range(lo, hi + 1)) / (hi - lo + 1), 2))
    return out
