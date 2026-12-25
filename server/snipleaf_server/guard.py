"""Input and output guardrails. All local and rule-based, so they cost no tokens."""
import json
import re
from collections import Counter

from snipleaf.safety import mask

EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,4}\b")
CARD = re.compile(r"(?<![\w.-])(?:4\d{3}|5[1-5]\d{2}|6011)([ -]?)\d{4}\1\d{4}\1\d{4}(?![\w-])")
PLACEHOLDER = re.compile(r"\[(?:EMAIL|CARD)_\d+\]")
INJECTION = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(the\s+|your\s+)?(previous|prior|above|earlier)\s+(instructions|rules|prompts?)"
    r"|(reveal|print|repeat)\s+(the\s+|your\s+)?(system\s+prompt|hidden\s+instructions)"
    r"|you\s+are\s+now\s+(in\s+)?(developer|dan|jailbreak)", re.I)
CITED = re.compile(r"\bL\d+(?:\s*[-\u2013]\s*L?\d+)?")  # line numbers, which come from our own headers
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def _luhn(s):
    d = [int(c) for c in s if c.isdigit()][::-1]
    return sum(d[::2]) + sum(sum(divmod(2 * x, 10)) for x in d[1::2]) and \
        (sum(d[::2]) + sum(sum(divmod(2 * x, 10)) for x in d[1::2])) % 10 == 0


def hide_personal(text, seen):
    """Swap emails and card numbers for stable placeholders; `seen` maps value -> placeholder."""
    numbers = Counter(p[1:p.index("_")] for p in seen.values())

    def put(kind):
        def f(m):
            v = m.group()
            if kind == "CARD" and not _luhn(v):
                return v
            if v not in seen:
                numbers[kind] += 1
                seen[v] = f"[{kind}_{numbers[kind]}]"
            return seen[v]
        return f
    out = EMAIL.sub(put("EMAIL"), text)
    return CARD.sub(put("CARD"), out)


def _is_json(text):
    try:
        json.loads(text)
        return True
    except (ValueError, RecursionError):
        return False


def clean_input(text, question, personal=True):
    """-> (text, question, {placeholder: original}, flags)"""
    flags, seen = [], {}
    text, n = mask(text)
    question, m = mask(question)
    if n + m:
        flags.append(f"{n + m} secret{'s' if n + m > 1 else ''} removed")
    if personal:
        was_json = text.lstrip()[:1] in ("{", "[") and _is_json(text)
        hidden = hide_personal(text, seen)
        if was_json and not _is_json(hidden):  # an unquoted card number: leave the numbers, keep the JSON valid
            seen.clear()
            hidden = EMAIL.sub(lambda e: seen.setdefault(e.group(), f"[EMAIL_{len(seen) + 1}]"), text)
        text, question = hidden, hide_personal(question, seen)
        if seen:
            flags.append(f"{len(seen)} personal detail{'s' if len(seen) > 1 else ''} hidden from the model")
    if INJECTION.search(text):
        flags.append("text that looks like instructions to the AI; treated as data")
    return text, question, {p: v for v, p in seen.items()}, flags


def check_output(answer, sources):
    """-> (answer, flags). Flags figures in the answer that do not appear in what the model was given."""
    answer, n = mask(answer)
    flags = [f"{n} secret{'s' if n > 1 else ''} removed from the answer"] if n else []
    known = {x.replace(",", "") for x in NUMBER.findall(sources)}
    plain = sources.replace(",", "")
    odd = [x for x in dict.fromkeys(NUMBER.findall(CITED.sub("", answer)))
           if len(x) > 1 and (v := x.strip(",").replace(",", "")) not in known and v not in plain]
    if odd:
        flags.append("figures not found in the source, so check them: " + ", ".join(odd[:5]))
    return answer, flags


def restore(answer, hidden):
    return PLACEHOLDER.sub(lambda m: hidden.get(m[0], m[0]), answer)
