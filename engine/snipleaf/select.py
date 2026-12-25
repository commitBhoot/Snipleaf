"""Question-aware selection: keep only the parts of a text that bear on a question, verbatim.

Two-stage BM25: every structural section (function, heading, paragraph) and every small piece
inside it (a few lines, a sentence) is scored; the two scores are added and pieces are packed
greedily into the token budget. All units are character spans into the original text.
"""
import ast
import math
import os
import re
import unicodedata
import warnings
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field

from .tokens import count

PIECE_LINES, BLOCK_LINES, PIECE_CHARS, PROSE_CHARS = 6, 40, 600, 3000
MAX_CHARS_PER_TOKEN = 128  # longest o200k_base token; lets us skip counting texts that cannot fit


@dataclass
class Selection:
    text: str
    kept_lines: int
    total_lines: int
    matched: bool  # False: nothing relevant could be shown and `text` is the outline


@dataclass
class _Section:
    name: str   # "" for unnamed code, blocks and paragraphs
    level: int  # nesting depth; the outline drops deep levels first
    lo: int     # line range, 0-based, half open
    hi: int
    pieces: list = field(default_factory=list)  # (start, end) character spans


class _Doc:
    def __init__(self, text, path=""):
        self.text = text
        self.starts = [0] + [m.end() for m in re.finditer(r"\r\n?|\n", text)]
        if self.starts[-1] == len(text):
            self.starts.pop()
        self.lines = [text[a:b].rstrip("\r\n") for a, b in zip(self.starts, self.starts[1:] + [len(text)])]
        self.sections = _sections(self, path)

    def line(self, pos):
        return bisect_right(self.starts, pos)  # 1-based

    def span(self, lo, hi):
        """Characters of lines [lo, hi), without the final newline."""
        return self.starts[lo], self.starts[hi - 1] + len(self.lines[hi - 1])

    def where(self, start, end):
        a, b = self.line(start), self.line(max(start, end - 1))
        return f"L{a}" if a == b else f"L{a}-{b}"


# ---------------------------------------------------------------- words

_CJK = "\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af"
_MARKS = "\u0300-\u036f\u0900-\u0963\u0966-\u0dff\u0e00-\u0eff"  # vowel signs, which \w leaves out
_WORD = re.compile(rf"[{_CJK}]+|(?:[^\W_{_CJK}]|[{_MARKS}])+")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[^A-Z]+|[A-Z]+")
_STOP = set("""a an the of to in on for and or is are was were be been that this these those with as by at from
it its we our they their i you he she his her my your me do does did how what where which who whom whose when why
can could should would will may has have had there here than then so if but not no any some about into""".split())


def _stem(w):
    if len(w) < 4 or not w.isascii():
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for suffix in ("ation", "ing", "ion", "ed", "er", "or", "ly", "e"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4 - (suffix == "e"):
            w = w[:-len(suffix)]
            if w[-1] == w[-2] and w[-1] not in "aeiouls":
                w = w[:-1]  # splitting -> split
            break
    return w


_ACCENTS = re.compile("[\u0300-\u036f]")

def _split_word(w):
    if not w.isascii():  # Beyoncé and Beyonce are the same word
        w = unicodedata.normalize("NFC", _ACCENTS.sub("", unicodedata.normalize("NFD", w))) or w
    if "\u3040" <= w[0] <= "\u9fff" or "\uac00" <= w[0] <= "\ud7af" or "\uf900" <= w[0] <= "\ufaff":
        return [*w, *(w[i:i + 2] for i in range(len(w) - 1))]
    if w.islower() or w.isupper() or w.istitle():
        return [_stem(w.lower())]
    parts = _CAMEL.findall(w)
    return [_stem(p.lower()) for p in (parts + [w] if len(parts) > 1 else [w])]


def _words(text, cache):
    out = []
    for w in _WORD.findall(text):
        if w not in cache:
            cache[w] = _split_word(w)
        out += cache[w]
    return out


# ---------------------------------------------------------------- structure

_CODE_EXT = set("js jsx mjs cjs ts tsx java go rs c h cc cpp cxx hpp cs kt swift php scala rb sh lua dart zig".split())
_BLOCK_EXT = set("log csv tsv json jsonl xml yaml yml toml ini cfg conf sql css html htm lock".split())
_HEADING = re.compile(r" {0,3}(#{1,6})\s(.*)", re.S)
_FENCE = re.compile(r"\s*(```+|~~~+)")
_BULLET = re.compile(r"\s*(?:[-*+•]|\d+[.)])\s")
_PY_HINT = re.compile(r"^(?:(?:async )?def \w+.*|class \w+.*:.*|import [\w., ]+|from [\w.]+ import .*)$", re.M)

_KEYWORD_DEF = re.compile(
    r"\s*(?:(?:export|default|public|private|protected|internal|static|final|abstract|sealed|async|unsafe|const|"
    r"partial|declare|open|data|inline|extern|pub(?:\([^)]*\))?|typedef|override|virtual|suspend|local)\s+)*"
    r"(?:(?:function\b\s*\*?|class|interface|enum|struct|trait|fn|func|type|namespace|module|mod|def|object|record|"
    r"union|protocol|extension)\s+([\w$.:]*[\w$])|(impl\b[^{]*)|func\s*\(\s*(?:\w+\s+)?\*?(\w+)[^)]*\)\s*(\w+))")
_ARROW_DEF = re.compile(
    r"\s*(?:(?:export|default|public|private|protected|static|readonly|const|let|var)\s+)*([\w$]+)\s*(?::[^=]+)?="
    r"\s*(?:async\s*)?(?:function\b|\(.*=>|[\w$]+\s*=>)")
_C_STRUCT_FN = re.compile(r"\s*(?:static\s+|inline\s+|extern\s+)*(?:struct|enum|union)\s+\w+[\s*&]+\w+\s*\(")
_CALL_DEF = re.compile(r"\s*([^()=;\"'`{}]*?)(~?[\w$]+)\s*\(")
_NOT_DEF = set("""if for while switch catch return else new throw await case do try using lock sizeof assert when
match elif with delete typeof goto foreach yield raise print not and or in unless until""".split())
_COMMENT = ("//", "/*", "*", "#", "--", "@", "[")


def _definition(lines, i):
    """Name defined on line i of brace- or indentation-style code, or None."""
    line = lines[i][:300]
    if line.lstrip().startswith(_COMMENT[:-2]):
        return None
    if not _C_STRUCT_FN.match(line) and (m := _KEYWORD_DEF.match(line)):
        return m[1] or (m[2] or "").strip() or f"{m[3]}.{m[4]}"
    if m := _ARROW_DEF.match(line):
        return m[1]
    m = "(" in line and _CALL_DEF.match(line)
    if not m or m[1].rstrip().endswith((".", ",")) or _NOT_DEF & {m[2], *m[1].split()[:1]}:
        return None
    depth = 0  # a definition's parameter list closes and is followed by a body; a call's is not
    for j in range(i, min(i + 15, len(lines))):
        depth += lines[j].count("(") - lines[j].count(")")
        if depth <= 0:
            end = lines[j].rstrip()
            after = next((s for s in lines[j + 1:j + 3] if s.strip()), "").lstrip()
            opens = end.endswith("{") or (end.endswith("}") and "{" in end)
            return m[2] if opens or (not end.endswith((";", ",")) and after.startswith("{")) else None
    return None


def _code_sections(doc):
    """Definitions found by regex, nested and closed by indentation. (name, level, lo, hi) tuples."""
    lines, out, stack = doc.lines, [], []  # stack: (indent, qualified name)
    owner = object()
    for i, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        indent, closes = len(line) - len(line.lstrip()), False
        while stack and indent <= stack[-1][0]:
            if indent == stack[-1][0] and re.match(r"[})\]]|end\b", s):
                closes = not s.endswith(("{", "(", ":", "=>"))
                break
            if s[0] == "{" or re.match(r"#\s*(?:if|else|elif|endif|define|undef|pragma)|\w+:$|where\b", s):
                break
            stack.pop()
        name, start = None if closes else _definition(lines, i), i
        if name:
            stack.append((indent, f"{stack[-1][1]}.{name}" if stack else name))
            floor = out[-1][2] if out else 0
            while start > floor and lines[start - 1].lstrip().startswith(_COMMENT):
                start -= 1  # comments and decorators directly above belong to the definition
            if out and out[-1][2] == start and (not out[-1][0] or len(stack) > 1 and out[-1][0] == stack[-2][1]):
                out.pop()
        top = stack[-1] if stack else None
        if name or top is not owner:
            out.append([top[1] if top else "", len(stack) - 1 if top else 9, start])
            owner = top
        if closes:
            stack.pop()
    ends = [s[2] for s in out[1:]] + [len(lines)]
    return [(n, lv, lo, hi) for (n, lv, lo), hi in zip(out, ends)]


def _python_sections(doc):
    """Same tuples from the syntax tree; None if the text does not parse."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(doc.text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    out, funcs = [], (ast.FunctionDef, ast.AsyncFunctionDef)

    def walk(body, path, lo, hi):
        rest = (".".join(path), len(path) - 1 if path else 9)
        cur = lo
        for node in body:
            if not isinstance(node, (*funcs, ast.ClassDef)):
                continue
            start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
            while start > cur and doc.lines[start - 1].lstrip().startswith("#"):
                start -= 1
            out.append((*rest, cur, start))
            names, cur = path + [node.name], node.end_lineno
            if isinstance(node, ast.ClassDef) and any(isinstance(n, (*funcs, ast.ClassDef)) for n in node.body):
                walk(node.body, names, start, cur)
            else:
                out.append((".".join(names), len(path), start, cur))
        out.append((*rest, cur, hi))

    walk(tree.body, [], 0, len(doc.lines))
    return out


def _markdown_sections(doc):
    out, path, fence, lines = [("", 9, 0)], [], None, doc.lines
    for i, line in enumerate(lines):
        if m := _FENCE.match(line):
            fence = None if fence and m[1].startswith(fence) else fence or m[1]
        if fence:
            continue
        m = _HEADING.match(line)
        depth, title = (len(m[1]), m[2].strip().rstrip("#").strip()) if m else (0, "")
        if not m and line.strip() and len(line) < 100 and (i == 0 or not lines[i - 1].strip()) and i + 1 < len(lines):
            if u := re.fullmatch(r"(=|-){3,}\s*", lines[i + 1]):  # underlined heading
                depth, title = 1 + (u[1] == "-"), line.strip()
        if depth:
            path = [p for p in path if p[0] < depth] + [(depth, title)]
            out.append((" > ".join(t for _, t in path), len(path) - 1, i))
    return [(n, lv, lo, hi) for (n, lv, lo), hi in zip(out, [s[2] for s in out[1:]] + [len(lines)])]


def _paragraphs(lines, lo, hi):
    """Line ranges separated by blank lines; a fenced block stays whole."""
    start = fence = None
    for i in range(lo, hi):
        if m := _FENCE.match(lines[i]):
            fence = None if fence and m[1].startswith(fence) else fence or m[1]
        if lines[i].strip():
            start = i if start is None else start
        elif start is not None and not fence:
            yield start, i
            start = None
    if start is not None:
        yield start, hi


def _kind(doc, path):
    ext = re.split(r"[\\/]", path)[-1].rpartition(".")[2].lower() if "." in path else ""
    if ext in ("py", "pyi", "pyw"):
        return "python"
    if ext in ("md", "markdown", "mdx"):
        return "markdown"
    if ext in _CODE_EXT:
        return "code"
    if ext in _BLOCK_EXT:
        return "blocks"
    sample, lines = doc.text[:50_000], [s for s in doc.lines[:2000] if s.strip()]
    if len(_PY_HINT.findall(sample)) >= 2 and not re.search(r"[{;]\s*$", sample, re.M):
        return "python"
    if sum(s.rstrip().endswith(("{", "}", ";")) for s in lines) > len(lines) * .2 and len(lines) > 3:
        return "code"
    if not sample.startswith("#!") and len(re.findall(r"^#{1,6} \S", sample, re.M)) >= 2:
        return "markdown"
    wordy = sum(c.isalpha() or c.isspace() for c in sample) > .85 * len(sample)
    return "prose" if wordy and len(re.findall(r"[.!?](?:\s|$)|[。！？।؟]", sample)) > len(sample) / 600 else "blocks"


# ---------------------------------------------------------------- small pieces

_SENTENCE_END = re.compile(r"(?<![.!?…])[.!?…]+[\"'”’)\]]*\s+|[。！？।؟]+[」』”’)]*\s*")
_ABBREV = re.compile(r"(?:\b(?:[A-Z]|Dr|Mr|Mrs|Ms|Prof|Figs?|Eqs?|Sec|vs|al|etc|No|St|cf|approx|e\.g|i\.e))\.\s*$")


def _trim(text, a, b):
    while b > a and text[b - 1].isspace():
        b -= 1
    return a, b


def _windows(text, a, b, size=PIECE_CHARS):
    """Cut an overlong span, at a space or comma when one is near."""
    while b - a > size:
        cut = max(text.rfind(c, a + size // 2, a + size) for c in " ,\t") + 1 or a + size
        yield a, cut
        a = cut
    yield a, b


def _sentences(text, a, b):
    start = a
    for m in _SENTENCE_END.finditer(text, a, b):
        if m.end() < b and not text[m.end()].islower() and not _ABBREV.search(text, max(start, m.end() - 12), m.end()):
            yield from _windows(text, start, m.end())
            start = m.end()
    yield from _windows(text, start, b)


def _line_pieces(doc, lo, hi, size=PIECE_LINES):
    """Groups of about `size` non-blank lines; an overlong line is cut into sentences."""
    group, chars = [], 0
    for i in range(lo, hi):
        n = len(doc.lines[i])
        if not doc.lines[i].strip():
            continue
        if group and (len(group) == size or chars + n > PIECE_CHARS):
            yield doc.span(group[0], group[-1] + 1)
            group, chars = [], 0
        if n > PIECE_CHARS:
            yield from _sentences(doc.text, *doc.span(i, i + 1))
        else:
            group.append(i)
            chars += n
    if group:
        yield doc.span(group[0], group[-1] + 1)


def _prose_pieces(doc, lo, hi):
    lines = doc.lines
    for a, b in _paragraphs(lines, lo, hi):
        if _FENCE.match(lines[a]) or lines[a].lstrip().startswith("|"):
            yield from _line_pieces(doc, a, b)
            continue
        width, start = max(map(len, lines[a:b])), a
        for i in range(a, b):  # a newline ends a sentence only where the text is not hard-wrapped
            if i + 1 == b or width > 200 or len(lines[i]) < .6 * width or _BULLET.match(lines[i + 1]):
                yield from _sentences(doc.text, *doc.span(start, i + 1))
                start = i + 1


def _sections(doc, path):
    n, kind = len(doc.lines), _kind(doc, path)
    if kind == "prose":
        raw = [("", 9, a, b) for a, b in _paragraphs(doc.lines, 0, n)]
    elif kind == "markdown":
        raw = _markdown_sections(doc)
    elif kind == "blocks":
        raw = [("", 9, 0, n)]
    else:
        raw = (kind == "python" and _python_sections(doc)) or _code_sections(doc)
    out, prose = [], kind in ("prose", "markdown")
    for name, level, lo, hi in raw:
        while lo < hi and not doc.lines[lo].strip():
            lo += 1
        while hi > lo and not doc.lines[hi - 1].strip():
            hi -= 1
        if prose and lo < hi:
            pieces = [p for a, b in _prose_pieces(doc, lo, hi) if (p := _trim(doc.text, a, b))[0] < p[1]]
            if name and len(pieces) > 1:  # a heading alone says nothing: keep it with what follows
                pieces[:2] = [(pieces[0][0], pieces[1][1])]
            group, size = [], 0
            for k, p in enumerate(pieces):  # very long paragraphs become several sections
                group.append(p)
                size += p[1] - p[0]
                if size > PROSE_CHARS / 2 or k + 1 == len(pieces):
                    a, b = doc.line(group[0][0]) - 1, doc.line(group[-1][1] - 1)
                    out.append(_Section(name, level, a, b, group))
                    group, size = [], 0
            continue
        while lo < hi:
            end = hi
            if not name and hi - lo > BLOCK_LINES * 5 // 4:  # unnamed code: blocks, cut at a blank line if near
                end = lo + BLOCK_LINES
                end = next((k for k in range(end, end - 10, -1) if not doc.lines[k].strip()), end)
            pieces = [p for a, b in _line_pieces(doc, lo, end) if (p := _trim(doc.text, a, b))[0] < p[1]]
            if pieces:
                out.append(_Section(name, level, lo, end, pieces))
            lo = end
    return out


# ---------------------------------------------------------------- scoring and packing

def _bm25(query, tfs, lengths):
    n, avg = len(tfs), sum(lengths) / len(lengths) or 1
    df = Counter(w for tf in tfs for w in tf)
    idf = {w: math.log(1 + (n - df[w] + .5) / (df[w] + .5)) for w in query}
    return [sum(idf[w] * c * 2.2 / (c + 1.2 * (.25 + .75 * size / avg)) for w, c in tf.items())
            for tf, size in zip(tfs, lengths)]


def _score(doc, query, cache, question=""):
    """[(score, section index, start, end)] for every piece with a positive score."""
    piece_tf, piece_len, sec_tf, sec_len, where = [], [], [], [], []
    for k, sec in enumerate(doc.sections):
        name = _words(sec.name, cache)
        head = Counter(w for w in name if w in query)
        total, size = Counter(head), len(name)
        for a, b in sec.pieces:
            words = _words(doc.text[a:b], cache)
            tf = Counter(w for w in words if w in query)
            total.update(tf)
            size += len(words)
            piece_tf.append(tf + head)
            piece_len.append(len(words) + len(name))
            where.append((k, a, b))
        sec_tf.append(total)
        sec_len.append(size)
    if not where:
        return []
    outer, inner = _bm25(query, sec_tf, sec_len), _bm25(query, piece_tf, piece_len)
    if folder := os.environ.get("SNIPLEAF_MODEL"):  # optional: meaning helps to find the section, words the piece
        from .meaning import similarity
        texts = [f"{s.name} {doc.text[s.pieces[0][0]:s.pieces[-1][1]]}" for s in doc.sections]
        outer = [x + 10 * y for x, y in zip(outer, similarity(folder, question, texts))]
    return [(s, *w) for w, x in zip(where, inner) if (s := x + outer[w[0]]) > 0]


def _header(doc, name, a, b):
    return f"## {name[:100]} {doc.where(a, b)}" if name else f"## {doc.where(a, b)}"


def _runs(doc, chosen):
    """Merge chosen pieces, in source order, into [name, start, end] runs."""
    runs = []
    for _, k, a, b in sorted(chosen, key=lambda c: c[2]):
        name = doc.sections[k].name
        if runs and runs[-1][0] == name and not doc.text[runs[-1][2]:a].strip():
            runs[-1][2] = b
        else:
            runs.append([name, a, b])
    return runs


def _render(doc, chosen):
    out, last = [], None
    for name, a, b in _runs(doc, chosen):
        out += [f"... {doc.where(a, b)}" if name == last else _header(doc, name, a, b), doc.text[a:b]]
        last = name
    return "\n".join(out)


def _pack(doc, ranked, budget):
    """Greedy fill by estimated cost; a second pass uses the room that merging neighbours freed."""
    chosen, used, named = [], 0, set()
    for item in [*ranked, None, *ranked[:200]]:
        if item is None:
            used = count(_render(doc, chosen))
            continue
        if item in chosen:
            continue
        _, k, a, b = item
        if budget - used < 5:
            continue
        name = doc.sections[k].name
        head = f"... {doc.where(a, b)}" if name in named else _header(doc, name, a, b)
        cost = count(head + "\n") + count(doc.text[a:b] + "\n")
        if used + cost <= budget:
            chosen.append(item)
            used += cost
            named.add(name)
    while chosen:  # token counts are not exactly additive: drop the last addition until it fits
        text = _render(doc, chosen)
        if count(text) <= budget:
            return chosen, text
        chosen.pop()
    return [], ""


def _outline(doc, budget):
    found, parents = [], []  # [section, start, end]; a parent's range covers its children
    for s in doc.sections:
        a, b = s.pieces[0][0], s.pieces[-1][1]
        while parents and not (s.name + ".").startswith((parents[-1][0].name + ".", parents[-1][0].name + " > ")):
            parents.pop()
        for p in parents:
            p[2] = b
        if parents and parents[-1][0].name == s.name or not re.search(r"\w", doc.text[a:min(b, a + 2000)]):
            continue
        found.append([s, a, b])
        if s.name:
            parents.append(found[-1])
    entries = [(s.level, f"{s.name[:100] or ' '.join(doc.text[a:min(b, a + 60)].split())} {doc.where(a, b)}")
               for s, a, b in found]
    for deepest in sorted({lv for lv, _ in entries}, reverse=True):
        lines = [e for lv, e in entries if lv <= deepest]
        if len(lines) * 3 <= budget and count("\n".join(lines)) <= budget:
            return "\n".join(lines)
    out, used = [], 0  # even the top level is too long: show the start and say how much is missing
    for e in lines if entries else []:
        used += count(e + "\n")
        if used + 12 > budget:
            break
        out.append(e)
    text = "\n".join(out + [f"... {len(lines) - len(out)} more sections"]) if entries else ""
    return text if count(text) <= budget else ""


def outline(text, path="", max_tokens=400):
    """Section names with line ranges, at most max_tokens long."""
    return _outline(_Doc(text, path), max_tokens)


def select(text, question, budget=1500, path=""):
    """The parts of `text` relevant to `question`, verbatim, in at most `budget` tokens."""
    if len(text) <= budget * MAX_CHARS_PER_TOKEN and count(text) <= budget:
        total = len(re.findall(r"\r\n?|\n", text)) + (text[-1:] not in ("", "\n", "\r"))
        return Selection(text, total, total, True)
    doc, cache = _Doc(text, path), {}
    query = set(_words(" ".join(w for w in question.split() if w.lower().strip("?!.,;:") not in _STOP), cache))
    ranked = sorted(_score(doc, query, cache, question), key=lambda c: -c[0]) if query else []
    chosen, body = _pack(doc, ranked, budget)
    if ranked and not chosen:  # tiny budget: try single lines, cut short, from the best pieces
        small = []
        for _, k, a, b in ranked[:20]:
            for i in range(doc.line(a) - 1, doc.line(b - 1)):
                x, y = doc.span(i, i + 1)
                for p, q in _windows(text, max(a, x), min(b, y), 160):
                    p, q = _trim(text, p, q)
                    if hits := len(query & set(_words(text[p:q], cache))):
                        small.append((hits, k, p, q))
        chosen, body = _pack(doc, sorted(small, key=lambda c: -c[0]), budget)
    if not chosen:
        return Selection(_outline(doc, budget), 0, len(doc.lines), False)
    kept = {n for _, a, b in _runs(doc, chosen) for n in range(doc.line(a), doc.line(b - 1) + 1)}
    return Selection(body, len(kept), len(doc.lines), True)
