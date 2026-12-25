"""Keep secrets out of model context: masking, path containment, bounded text reads."""
import os
import re
from fnmatch import fnmatch
from pathlib import Path, PurePath

MASK = "[MASKED]"

# Quantifiers are bounded or cannot overlap their neighbours, so every pattern stays near-linear.
_B = r"(?:(?<![A-Za-z0-9])|(?<=\\[nrt]))"  # token start; the second half handles JSON-escaped newlines
_PEM = re.compile(
    r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----"
    r"(?:(?:(?!-----)[\s\S]){0,20000}-----END [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----"
    r"|(?:(?:\s|\\[nr])*[A-Za-z0-9+/=]{16,})*)"  # truncated block: mask the base64 that is there
)
_TOKENS = re.compile(
    _B + r"(?:"
    r"(?:AKIA|ASIA|AROA|AIDA)[A-Z0-9]{16}(?![A-Za-z0-9])"
    r"|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}"
    r"|npm_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{30,}"
    r"|sk-(?=[A-Za-z_-]{0,200}[0-9])[A-Za-z0-9_-]{20,}|[sr]k_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|xox[a-z]-[A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{10,}"
    r"|AIza[A-Za-z0-9_-]{35}|ya29\.[A-Za-z0-9_-]{20,}|GOCSPX-[A-Za-z0-9_-]{20,}"
    r"|(?<![_-])eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}(?:\.[A-Za-z0-9_-]*){1,3}"
    r")"
)
_SLACK_HOOK = re.compile(r"(hooks\.slack\.com/(?:services|workflows)/)([A-Za-z0-9/_-]{10,})")
_BEARER = re.compile(
    r"\b([Bb]earer|BEARER)([ \t]{1,4})(?=[A-Za-z._~+/=-]{0,200}[0-9]|[A-Za-z._~+/=-]{24})([A-Za-z0-9._~+/=-]{12,})")
_AUTH = re.compile(
    r"(?i)(authorization\\?[\"']?[ \t]{0,4}[:=][ \t]{0,4}\\?[\"']?(?:basic|token|bearer)[ \t]{1,4})([^\s\"'\\]{6,})")
_URL = re.compile(r"(://[^\s:/@\"'<>\\]{0,200}:)([^\s/\"'<>\\]{1,300})(?=@)")
_URL_TOKEN = re.compile(r"(://)([A-Za-z0-9_-]{20,300})(?=@)")

# The key must END in a secret word (plus a few known suffixes), so max_tokens or token_count never match.
_KEY = (r"(?P<key>password|passwd|passphrase|(?<=_)pass|pwd|secret|token|credential"
        r"|(?:api|access|private|auth|account|encryption|signing)[_-]?key)"
        r"(?:[_-]?(?:access|key|value|base|hash|prod|dev|test|live|\d{1,4})){0,3}")
_SEP = r"[ \t]{0,20}(?::[ \t]{0,4}[\w.\[\]| ]{1,30}=(?!=)|:=|=>|=(?![=>])|:(?!:))[ \t]{0,20}"
_QUOTED = re.compile(
    r"(?i)(?P<head>" + _KEY + r"(?:\\?[\"'])?\]?" + _SEP + r"[bruf]{0,2})(?:"
    r"\"(?P<dq>(?:[^\"\\\r\n]|\\.){1,8000})\""
    r"|'(?P<sq>(?:[^'\\\r\n]|\\.){1,8000})'"
    r"|\\\"(?P<eq>(?:[^\"\\\r\n]|\\\\(?:\\.|[^\"\\])){1,8000})\\\")"  # JSON nested in a JSON string
)
_JSON_NUMBER = re.compile(r"(?i)(\"[\w-]{0,60}(?:password|passwd|passphrase|secret|pin)\"\s{0,20}:\s{0,20})(-?\d[\d.]*)")
_LINE = re.compile(
    r"(?im)^(?P<head>[ \t]{0,40}(?:(?:export|set|env)[ \t]{1,4})?[\w.-]{0,60}?" + _KEY +
    r"(?P<sep>[ \t]{0,20}[=:](?![=:>])[ \t]{0,20}))(?P<val>[^\s\"'][^\r\n]{0,8000})")
_INLINE = re.compile(
    r"(?i)(?<!unexpected )(?P<head>" + _KEY + r"(?P<sep>[ \t]{0,4}[=:](?![=:>])[ \t]{0,4}))"
    r"(?P<val>(?:[^\s\"'`\\,;&<>]|&(?!\w{1,40}=)){1,8000})")

_PLACEHOLDER = re.compile(r"\$\{|\$\(|\$[A-Za-z_]\w*$|\{|<|%\(|%s|%[A-Z_]+%$|\*{3,}|x{3,}$|\.\.\.", re.I)
_CODE = re.compile(r"[A-Za-z_][\w.]*[(\[{]|(?:process\.env|import\.meta|os|self|this|settings|config)\."
                   r"|[a-z_]\w*(?:\.[A-Za-z_]\w*)+[;)]*$|\w+://|\.{0,2}/|(?:new|await|lambda|not) "
                   r"|(?:str|string|bytes|int|bool|any|None|null|undefined|true|false)(?![\w-])")


def _skip(value: str) -> bool:
    return MASK in value or bool(_PLACEHOLDER.match(value))


def _looks_secret(key: str, value: str) -> bool:
    """Decide on an unquoted value that could just as well be an expression."""
    if len(value) < 6 or _CODE.match(value):
        return False
    if value.isdigit():
        return key.lower().startswith("pass")
    has_letter = any(c.isalpha() for c in value)
    return has_letter and (any(c.isdigit() for c in value) or (len(value) >= 20 and any(c in "+/=" for c in value)))


def mask(text: str) -> tuple[str, int]:
    """Replace secrets with [MASKED]; return the new text and how many were replaced. Idempotent."""
    hits = 0

    def whole(m):
        nonlocal hits
        hits += 1
        return MASK

    def last_group(m):  # keep everything before the last group
        nonlocal hits
        if _skip(m[m.re.groups]):
            return m[0]
        hits += 1
        return m[0][:m.start(m.re.groups) - m.start()] + MASK

    def quoted(m):
        nonlocal hits
        kind = m.lastgroup if m.lastgroup in ("dq", "sq", "eq") else next(k for k in ("dq", "sq", "eq") if m[k])
        value, key = m[kind], m["key"].lower()
        if (_skip(value) or (key == "token" and (len(value) < 8 or " " in value))
                or (key == "pwd" and re.match(r"[A-Za-z]:|[/~.]", value))):
            return m[0]
        hits += 1
        quote = {"dq": '"', "sq": "'", "eq": '\\"'}[kind]
        return m["head"] + quote + MASK + quote

    def number(m):
        nonlocal hits
        hits += 1
        return f'{m[1]}"{MASK}"'

    def unquoted(m):
        nonlocal hits
        key, value = m["key"], m["val"]
        if _skip(value) or (key.lower() == "pwd" and value[0] in "/~."):
            return m[0]
        env_style = key.isupper() and m["sep"] in ("=", ": ")
        if env_style and not _CODE.match(value) or _looks_secret(key, value.rstrip()) and " " not in value.rstrip():
            hits += 1
            return m["head"] + MASK
        return m[0]

    text = _PEM.sub(whole, text)
    text = _QUOTED.sub(quoted, text)
    text = _JSON_NUMBER.sub(number, text)
    text = _LINE.sub(unquoted, text)
    text = _INLINE.sub(unquoted, text)
    text = _TOKENS.sub(whole, text)
    for pattern in (_SLACK_HOOK, _BEARER, _AUTH, _URL, _URL_TOKEN):
        text = pattern.sub(last_group, text)
    return text, hits


_SECRET_NAMES = (
    ".env", ".env.*", ".envrc", "*.pem", "*.key", "*.p12", "*.pfx", "*.ppk", "id_rsa", "id_dsa", "id_ecdsa",
    "id_ed25519", "id_ecdsa_sk", "id_ed25519_sk", ".npmrc", ".netrc", "_netrc", ".pypirc", ".git-credentials",
    "credentials.json",
)


def is_secret_path(path) -> bool:
    parts = [p.lower().rstrip(". ") or p for p in PurePath(path).parts]
    if not parts or parts[-1] == ".env.example":
        return False
    name, parents = parts[-1], parts[:-1]
    return (any(fnmatch(name, pattern) for pattern in _SECRET_NAMES)
            or (".git" in parents and name in ("config", "config.worktree"))
            or (".aws" in parents and name in ("credentials", "config")))


def safe_path(path, root) -> Path:
    """Resolve `path` (relative to `root`); refuse escapes and secret files."""
    root = Path(root).resolve(strict=True)
    try:
        asked = root / path
        real = asked.resolve()
    except (ValueError, OSError, RuntimeError) as exc:  # NUL byte, bad name, symlink loop
        raise FileNotFoundError(f"not a readable path: {path!r}") from exc
    if not real.is_relative_to(root):
        raise PermissionError(f"path is outside the project root: {path}")
    if os.name == "nt" and any(":" in part for part in real.relative_to(root).parts):
        raise PermissionError(f"alternate data streams are not allowed: {path}")
    if is_secret_path(asked) or is_secret_path(real):  # both the link's name and its target
        raise PermissionError(f"refusing to read a secret file: {path}")
    if not real.is_file():
        raise FileNotFoundError(f"no such file: {path}")
    return real


def read_text(path, max_bytes: int = 5_000_000) -> str:
    """Read UTF-8 text exactly as stored (CRLF kept, BOM dropped)."""
    with open(path, "rb") as f:
        data = f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"file is larger than {max_bytes} bytes: {path}")
    if b"\0" in data:
        raise ValueError(f"binary file: {path}")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"not UTF-8 text: {path}") from exc
