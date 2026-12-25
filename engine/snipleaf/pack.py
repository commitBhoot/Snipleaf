"""Lossless log/JSON packing, plus lossy JSON field picking and outlines.

pack_* decode their own output and return None unless it is lossless and cheaper than the input.
JSON objects are compared as unordered: key order inside an object is not kept, record order is.
"""
import json
import re
from collections import Counter
from decimal import Decimal
from functools import wraps

from .tokens import count


def _checked(text, packed, ok):
    """packed, if it decodes correctly (ok()), is encodable, and saves tokens; else None."""
    try:
        packed.encode("utf-8")  # lone surrogates cannot be sent anywhere
        return packed if ok() and count(packed) < count(text) else None
    except (ValueError, IndexError, KeyError, RecursionError):
        return None


# ---------- logs ----------
# The lookbehinds keep matching linear on very long words. A value is a word with a digit in it, so it can never equal "^". The second pattern also ends words at punctuation.
_VALUES = (re.compile(r"(?<!\S)\S*\d\S*"),
           re.compile(r"(?<![^\s|,;=()\[\]{}\"'<>])[^\s|,;=()\[\]{}\"'<>]*\d[^\s|,;=()\[\]{}\"'<>]*"))
_SLOTS = ("<>", "<*>", "{}", "<v>", "§", "¤")
_LOG = re.compile(r"#log id=template; after ---, each line: id \+ values for its (\S+) in order\. "
                  r"\^ = same as that position in the row above; =x is literal x"
                  r"(; <=n> repeats the line's value n)?(; @n is defined above)?(; CRLF)?")
_SAME = re.compile(r"<=(\d+)>")
_ALIAS = re.compile(r"@\d+")
# Times are always written out: a model that had to trace them back through "^" was often a second or two off.
_TIME = re.compile(r"\d\d[:.]\d\d[:.]\d\d")

def _tails(uses, slot):
    """{template: its first words + a slot for the rest} for one-off lines that start like other one-off lines."""
    starts = {t: [m.end() for m in re.finditer(r"(?<!\S)\S+\s+", t)][:12] for t in uses if uses[t] == 1}
    n = Counter(t[:e] for t, ends in starts.items() for e in ends)
    out = {}
    for t, ends in starts.items():
        gain, e = max(((len(t[:e].replace(slot, "")) * (1 - 1 / n[t[:e]]), e) for e in ends if e < len(t)), default=(0, 0))
        if gain > 4:
            out[t] = t[:e] + slot
    n = Counter(out.values())
    return {t: head for t, head in out.items() if n[head] > 2}

def _log_rows(lines, pattern, slot, same):
    """[(template, values)] per line; template None means the line is written out as it is."""
    temps = [pattern.sub(slot, ln) for ln in lines]
    uses = Counter(temps)
    tails, rows, groups = _tails(uses, slot), [], {}
    for ln, t in zip(lines, temps):
        vals = pattern.findall(ln)
        if t in tails:
            t = tails[t]
            vals = vals[:t.count(slot) - 1]
            rest = ln[len(t) - len(slot) * (len(vals) + 1) + sum(map(len, vals)):]
            vals.append(rest)
            if rest == "^":
                t = None
        elif not ln or uses[t] == 1:  # a one-off line costs less written out than as a template
            t = None
        rows.append((t, vals if t is not None else ln))
        if t is not None:
            groups.setdefault(t, []).append(vals)
    plan = {}  # template -> (template with constants and repeats filled in, value positions still written per row)
    for t, group in groups.items():
        parts, cols, keep = t.split(slot), list(zip(*group)), []
        text = parts[0]
        for k, col in enumerate(cols):
            twin = next((n for n, j in enumerate(keep, 1) if cols[j] == col), 0) if same else 0
            if len(group) > 1 and len(set(col)) == 1:
                text += col[0]
            elif twin:
                text += f"<={twin}>"
            else:
                text += slot
                keep.append(k)
            text += parts[k + 1]
        plan[t] = text, keep
    return [(plan[t][0], [v[k] for k in plan[t][1]]) if t is not None else (None, v) for t, v in rows]

def _aliases(rows):
    """Short names for long values that are written out often."""
    seen, prev = Counter(), []
    for t, vals in rows:
        if t is not None:
            seen.update(v for k, v in enumerate(vals) if len(v) > 5 and not _TIME.search(v) and not (k < len(prev) and prev[k] == v))
            prev = vals
    out = {}
    for v, n in sorted(seen.items(), key=lambda x: -x[1] * len(x[0]))[:400]:
        size, name = count(" " + v), f"@{len(out)}"
        if n > 2 and (size - count(" " + name)) * n > size + 4:
            out[v] = name
    return out

def _write_log(rows, slot, same, crlf):
    names = {} if any(_ALIAS.fullmatch(v) for t, vals in rows if t is not None for v in vals) else _aliases(rows)
    ids, prev, out = {}, [], []
    for t, vals in rows:
        if t is None:
            out.append("=" + vals if vals else "")
            continue
        out.append(" ".join([str(ids.setdefault(t, len(ids))),
                             *("^" if k < len(prev) and prev[k] == v and not _TIME.search(v) else names.get(v, v) for k, v in enumerate(vals))]))
        prev = vals
    if not ids:
        return None
    legend = (f"#log id=template; after ---, each line: id + values for its {slot} in order. "
              "^ = same as that position in the row above; =x is literal x"
              + ("; <=n> repeats the line's value n" if same and any(map(_SAME.search, ids)) else "")
              + ("; @n is defined above" if names else "") + ("; CRLF" if crlf else ""))
    return "\n".join([legend, *(f"{n}={v}" for v, n in names.items()), *(f"{i}={t}" for t, i in ids.items()), "---", *out])

def pack_log(text: str) -> str | None:
    slot = next((s for s in _SLOTS if s not in text), None)
    if not text or slot is None:
        return None
    crlf = "\r\n" in text and text.count("\r\n") == text.count("\n") == text.count("\r")
    lines = (text.replace("\r\n", "\n") if crlf else text).split("\n")
    same = not _SAME.search(text)
    options = [p for v in _VALUES if (p := _write_log(_log_rows(lines, v, slot, same), slot, same, crlf))]
    if not options:
        return None
    packed = min(options, key=count)
    return _checked(text, packed, lambda: unpack_log(packed) == text)

def unpack_log(packed: str) -> str:
    legend, *lines = packed.split("\n")
    m = _LOG.fullmatch(legend)
    if not m or "---" not in lines:
        raise ValueError("not a packed log")
    slot, same, named, crlf = m.groups()
    cut = lines.index("---")  # the lines before it always start with an id, so the first --- is ours
    defs = dict(ln.split("=", 1) for ln in lines[:cut])
    names = {n: v for n, v in defs.items() if n[0] == "@"} if named else {}
    temps = {i: t.split(slot) for i, t in defs.items() if i not in names}
    prev, out = [], []
    for ln in lines[cut + 1:]:
        if not ln or ln[0] == "=":
            out.append(ln[1:])
            continue
        parts = temps[ln.split(" ", 1)[0]]
        vals = ln.split(" ", len(parts) - 1)[1:]  # the last value may contain spaces
        if len(vals) != len(parts) - 1:
            raise ValueError(f"wrong number of values in row: {ln}")
        prev = [prev[k] if v == "^" else names.get(v, v) for k, v in enumerate(vals)]
        if same:
            parts = [_SAME.sub(lambda r: prev[int(r[1]) - 1], p) for p in parts]
        out.append("".join(p + v for p, v in zip(parts, prev + [""])))
    return ("\r\n" if crlf else "\n").join(out)

# ---------- JSON helpers ----------
_ABSENT = object()
_NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")
_BARE = re.compile(r'(?![\d.eE+-]+$)[^\s,"\[{\\](?:[^,"\\]*[^\s,"\\])?')  # strings that need no quotes
_WORDS = {"true": True, "false": False, "null": None}
_scan = json.JSONDecoder().raw_decode


def _dumps(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def _canon(v):
    return json.dumps(v, sort_keys=True)  # tells 1, 1.0 and true apart, unlike ==


def _strict(text):
    """json.loads that rejects anything Python would silently change."""
    def pairs(items):
        d = dict(items)
        if len(d) != len(items):
            raise ValueError("duplicate key")
        return d

    def real(s):
        f = float(s)
        try:
            if repr(f) == s or Decimal(s) == Decimal(repr(f)):
                return f
        except ArithmeticError:
            pass
        raise ValueError("float precision")

    def whole(s):
        if s == "-0":
            raise ValueError("negative zero")
        return int(s)

    def constant(s):
        raise ValueError(s)

    return json.loads(text, object_pairs_hook=pairs, parse_float=real, parse_int=whole, parse_constant=constant)


def _shallow(fn):
    """Report JSON nested too deeply for Python as the ValueError callers expect."""
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except RecursionError:
            raise ValueError("JSON is nested too deeply") from None
    return run


def _main_list(v):
    """(path, records) of the biggest non-empty list of objects reachable through objects, or (None, None)."""
    best, todo = (0, None, None), [((), v)]
    while todo:
        path, x = todo.pop()
        if isinstance(x, dict):
            todo += [(path + (k,), y) for k, y in x.items() if isinstance(y, (dict, list))]
        elif isinstance(x, list) and x and all(isinstance(r, dict) for r in x):
            size = len(_dumps(x))
            if size > best[0]:
                best = size, path, x
    return best[1:]


def _without(v, path):
    """v with the list at path emptied; the input is not modified."""
    return {**v, path[0]: _without(v[path[0]], path[1:])} if path else []


def _flat(o, sep, pre=""):
    r = {}
    for k, v in o.items():
        if isinstance(v, dict) and v:
            r.update(_flat(v, sep, pre + k + sep))
        else:
            r[pre + k] = v
    return r


def _unflat(flat, sep):
    if not sep:
        return dict(flat)
    r = {}
    for k, v in flat.items():
        *parents, last = k.split(sep)
        d = r
        for p in parents:
            d = d.setdefault(p, {})
        d[last] = v
    return r


def _separator(records):
    """A separator found in no key of the nested objects; "" if nothing is nested, None if all are taken."""
    keys, nested, todo = set(), False, list(records)
    while todo:
        o = todo.pop()
        keys.update(o)
        inner = [v for v in o.values() if isinstance(v, dict) and v]
        nested = nested or bool(inner)
        todo += inner
    if not nested:
        return ""
    every = "\n".join(keys)
    return next((s for s in (".", "/", ">", "::", "|") if s not in every
                 # "a:" + "::" + "b" would split in the wrong place
                 and not any(k and (k[0] == s[0] or k[-1] == s[0]) for k in keys)), None)


def _cell(v):
    if v is _ABSENT:
        return ""
    if isinstance(v, str) and v not in _WORDS and v.isprintable() and _BARE.fullmatch(v):
        return v
    return _dumps(v)


def _line(cells):
    return ",".join(map(_cell, cells))


def _cells(line):
    out, i = [], 0
    while True:
        if line[i:i + 1] in ('"', "[", "{"):
            v, i = _scan(line, i)
        else:
            end = line.find(",", i)
            end = len(line) if end < 0 else end
            s, i = line[i:end], end
            v = (_ABSENT if not s else _WORDS[s] if s in _WORDS else json.loads(s) if _NUMBER.fullmatch(s) else s)
        out.append(v)
        if i >= len(line):
            return out
        if line[i] != ",":
            raise ValueError(f"bad row: {line[:80]}")
        i += 1


# ---------- JSON tables ----------
def _fill(template, base):
    return template.replace("{}", str(base)) if type(base) in (str, int) else base  # null/absent carry over


def _derive(cols):
    """Move columns that are a fixed template around another column out of cols: {base: {column: template}}."""
    if len(cols) > 150:  # every pair of columns is compared
        return {}
    bases, texts = {}, {}
    for k, vs in cols.items():
        filled = [i for i, v in enumerate(vs) if v is not None and v is not _ABSENT]
        kinds = {type(vs[i]) for i in filled}
        if kinds == {str}:
            texts[k] = vs
        if kinds in ({str}, {int}) and "" not in vs:
            bases[k] = max(filled, key=lambda i: len(str(vs[i])))  # longest value: least chance of a stray match
    found = {}
    for b, i in bases.items():
        base, probe = cols[b], str(cols[b][i])
        for k, vs in texts.items():
            if k != b and isinstance(vs[i], str) and probe in vs[i]:
                t = vs[i].replace(probe, "{}")
                if all(_fill(t, x) == v for x, v in zip(base, vs)):
                    found.setdefault(b, {})[k] = t
    weight = {k: sum(len(v) for v in vs if isinstance(v, str)) for k, vs in texts.items()}
    derived = {}
    while found:  # greedy: the base that explains the most text first; bases themselves always stay as columns
        b = max(found, key=lambda b: sum(weight[k] for k in found[b]))
        derived[b] = found.pop(b)
        gone = derived[b].keys() | {b}
        found = {x: left for x, ks in found.items() if x not in gone
                 and (left := {k: t for k, t in ks.items() if k not in gone})}
    for ks in derived.values():
        for k in ks:
            del cols[k]
    return derived


def _table(value, path, records):
    sep = _separator(records)
    flat = [_flat(r, sep) for r in records] if sep else records
    keys = list(dict.fromkeys(k for r in flat for k in r))
    if sep and len(keys) * len(flat) > 8 * sum(map(len, flat)) + 1000:  # objects used as maps: leave them nested
        sep, flat = "", records
        keys = list(dict.fromkeys(k for r in flat for k in r))
    if len(keys) * len(flat) > 8 * sum(map(len, flat)) + 1000:
        return None
    cols, const = {}, {}
    for k in keys:
        vs = [r.get(k, _ABSENT) for r in flat]
        if _ABSENT not in vs and len(set(map(_dumps, vs))) == 1:
            const[k] = vs[0]
        else:
            cols[k] = vs
    derived = _derive(cols)
    legend = f"#table {len(flat)} records, one per line, cells in cols order"
    if any(_ABSENT in vs for vs in cols.values()):
        legend += "; empty = no such field"
    if sep:
        legend += f"; a{sep}b = b inside a"
    if const:
        legend += "; const = same in all"
    if derived:
        legend += "; derived = {column:{field:template}}, {} = that column's value"
    out = [legend]
    if path:
        out.append(f"list at {_dumps(path)} of {_dumps(_without(value, path))}")
    if const:
        out.append("const " + _dumps(_unflat(const, sep)))
    if derived:
        out.append("derived " + _dumps(derived))
    if cols:
        out.append("cols " + _line(cols))
        out += map(_line, zip(*cols.values()))
    return "\n".join(out)


def pack_json(text: str) -> str | None:
    try:
        value = _strict(text)
        want, best = _canon(value), _dumps(value)
        path, records = _main_list(value)
        table = _table(value, path, records) if records and len(records) > 1 else None
        if table and count(table) < count(best):
            best = table
    except (ValueError, RecursionError):
        return None
    return _checked(text, best, lambda: _canon(unpack_json(best)) == want)


def unpack_json(packed: str):
    if not packed.startswith("#table "):
        return json.loads(packed)
    legend, *lines = packed.split("\n")
    n = int(legend.split(" ")[1])
    m = re.search(r"; a(\S+)b = b inside a", legend)
    sep, i = m[1] if m else "", 0

    def take(word):
        nonlocal i
        if i < len(lines) and lines[i].startswith(word + " "):
            i += 1
            return lines[i - 1][len(word) + 1:]

    path, value = [], None
    if (s := take("list at")) is not None:
        path, end = _scan(s)
        value = json.loads(s[end + len(" of "):])
    const = json.loads(take("const") or "{}")
    const = _flat(const, sep) if sep else const
    derived = json.loads(take("derived") or "{}")
    head = take("cols")
    cols, rows = ([], [[]] * n) if head is None else (_cells(head), [_cells(ln) for ln in lines[i:]])
    if len(rows) != n or any(len(r) != len(cols) for r in rows):
        raise ValueError("packed table is damaged: row or cell count does not match its header")
    records, shared = [], _dumps(const)
    for r in rows:
        rec = {**json.loads(shared), **dict(zip(cols, r))}  # a fresh copy, so records never share objects
        rec.update({k: _fill(t, rec[b]) for b, ks in derived.items() for k, t in ks.items()})
        records.append(_unflat({k: v for k, v in rec.items() if v is not _ABSENT}, sep))
    if not path:
        return records
    d = value
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = records
    return value


# ---------- lossy views ----------
def _get(o, path):
    """Follow a dotted path; keys that themselves contain dots work too."""
    if not isinstance(o, dict):
        return _ABSENT
    if path in o:
        return o[path]
    for m in re.finditer(r"\.", path):
        if path[:m.start()] in o:
            v = _get(o[path[:m.start()]], path[m.end():])
            if v is not _ABSENT:
                return v
    return _ABSENT


def _fields(records, limit=150):
    names = list(dict.fromkeys(k for r in records for k in _flat(r, ".")))
    return ", ".join(names[:limit]) + (f", +{len(names) - limit} more" if len(names) > limit else "")


@_shallow
def pick_fields(text: str, fields: list[str]) -> str:
    value = json.loads(text)
    _, records = _main_list(value)
    records = records or ([value] if isinstance(value, dict) else None)
    if not records:
        raise ValueError("no records: expected a list of objects or an object")
    cols = {f: [_get(r, f) for r in records] for f in fields}
    missing = [f for f, vs in cols.items() if all(v is _ABSENT for v in vs)]
    cols = {f: vs for f, vs in cols.items() if f not in missing}
    if not cols:
        raise ValueError(f"none of {missing} found. Available fields: {_fields(records)}")
    head = f"#fields of {len(records)} records, one per line"
    if any(_ABSENT in vs for vs in cols.values()):
        head += "; empty = no such field"
    if missing:
        head += f"; NOT FOUND in any record: {', '.join(missing)}"
    return "\n".join([head, "cols " + _line(cols), *map(_line, zip(*cols.values()))])


def _short(v, width=60):
    if isinstance(v, str):
        return v if len(v) <= width else v[:width] + "..."
    if isinstance(v, list):
        return [_short(x) for x in v[:3]] + ([f"+{len(v) - 3} more"] if len(v) > 3 else [])
    return {k: _short(x) for k, x in v.items()} if isinstance(v, dict) else v


def _kind(v):
    if isinstance(v, (dict, list)):
        return f"{'object' if isinstance(v, dict) else 'list'}({len(v)})"
    return "null" if v is None else type(v).__name__


@_shallow
def describe_json(text: str, sample: int = 2) -> str:
    value = json.loads(text)
    path, records = _main_list(value)
    out = []
    if isinstance(value, dict):
        items = list(value.items())
        more = f", +{len(items) - 50} more" if len(items) > 50 else ""
        out.append("object: " + ", ".join(f"{k} {_kind(v)}" for k, v in items[:50]) + more)
    elif not records:
        out.append(_kind(value) + ": " + _dumps(_short(value, 200))[:500])
    if records:
        out.append(f"{'.'.join(path) or 'top level'}: list of {len(records)} records")
        out.append("fields: " + _fields(records))
        for r in records[:max(sample, 0)]:
            s = _dumps(_short(r))
            out.append("sample: " + (s if len(s) <= 600 else s[:600] + "..."))
    return "\n".join(out)
