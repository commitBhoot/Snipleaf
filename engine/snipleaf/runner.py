"""Run a small set of read-only developer commands and boil their output down.

Test runners execute project code by design: the allow list limits which program starts and with which
arguments, it is not a sandbox. `run` returns raw output, so callers must pass it through safety.mask.
"""
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from .safety import is_secret_path
from .tokens import count

DEFAULT_ALLOW = [
    ["git", "status"], ["git", "diff"], ["git", "log"], ["git", "show"],
    ["pytest"], ["python", "-m", "pytest"], ["ruff", "check"], ["mypy"],
    ["npm", "test"], ["cargo", "test"], ["go", "test"],
]
MAX_OUTPUT = 5_000_000

# git has too many harmless options to list, so the harmful ones are refused, abbreviations included.
_GIT_DENY = ("--output", "--no-index", "--ext-diff", "--textconv", "--show-signature", "--remerge-diff",
             "--diff-merges", "--stdin", "--pathspec-from-file")
_GIT_HARDEN = ["--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false",
               "-c", f"core.hooksPath={os.devnull}"]  # a repo's own config can otherwise name programs to run

# Everything else: only these options, spelled in full. (short-option regex, long options)
_OPTIONS = {
    "pytest": (r"-[vqsxlh]+|-[kmn].*|-r[A-Za-z]*", """--verbose --quiet --exitfirst --maxfail --tb --lf --last-failed
        --ff --failed-first --nf --new-first --sw --stepwise --co --collect-only --durations --durations-min --no-header
        --no-summary --disable-warnings --showlocals --deselect --ignore --ignore-glob --strict-markers --strict-config
        --color --capture --markers --fixtures --version --help --timeout --cov --no-cov --numprocesses"""),
    "ruff": (r"-[qvsneh]", """--select --ignore --extend-select --extend-ignore --statistics --output-format --no-cache
        --quiet --verbose --silent --exclude --extend-exclude --show-files --diff --no-fix --preview --no-preview
        --target-version --line-length --exit-zero --respect-gitignore --force-exclude --isolated --help"""),
    "mypy": (r"-[vh]+", """--strict --ignore-missing-imports --no-error-summary --show-error-codes --hide-error-codes
        --show-error-context --show-column-numbers --show-error-end --pretty --no-pretty --no-color-output
        --no-incremental --check-untyped-defs --python-version --platform --follow-imports --exclude
        --namespace-packages --explicit-package-bases --warn-unreachable --warn-unused-ignores --warn-return-any
        --warn-redundant-casts --disallow-untyped-defs --disallow-incomplete-defs --disallow-any-generics
        --no-implicit-optional --strict-optional --enable-error-code --disable-error-code --verbose --version --help"""),
    "npm": (r"-s", "--silent --"),
    "cargo": (r"-[qv]+|-[pj].*", """--lib --bins --bin --test --tests --doc --examples --example --all --workspace
        --exclude --no-fail-fast --quiet --verbose --package --features --all-features --no-default-features --release
        --offline --locked --frozen --no-run --jobs --color --message-format -- --nocapture --no-capture --test-threads
        --ignored --include-ignored --exact --skip --show-output --list"""),
    "go": (r"-(?:v|run|skip|count|short|race|timeout|failfast|cover|covermode|coverpkg|bench|benchmem|benchtime|json"
           r"|tags|parallel|p|list|shuffle|cpu|vet)(?:=.*)?", ""),
}
_BATCH_UNSAFE = re.compile(r'[&|<>^%!"()\r\n]')


def _escapes(arg: str) -> bool:
    """True for an absolute path, a home path, a drive path or one with a '..' component."""
    return bool(re.match(r"[/\\~]|[A-Za-z]:(?!:)", arg)) or ".." in re.split(r"[/\\]", arg.split("::")[0])


def _refusal(argv, allow, cwd: Path | None = None) -> str | None:
    """Why this command may not run, or None if it may."""
    if isinstance(argv, str) or not argv or not all(isinstance(a, str) and "\0" not in a for a in argv):
        return "argv must be a non-empty list of strings"
    argv = list(argv)
    prefixes = [p.split() if isinstance(p, str) else list(p) for p in allow]
    prefix = max((p for p in prefixes if p and argv[:len(p)] == p), key=len, default=None)
    if prefix is None:
        return "command is not on the allow list"
    tool = "pytest" if argv[:3] == ["python", "-m", "pytest"] else argv[0]
    short, long = _OPTIONS.get(tool, (".*", ""))
    for arg in argv[len(prefix):]:
        name, _, value = arg.partition("=")
        is_option = arg.startswith("-")
        if tool == "git":
            abbreviated = len(name) > 2 and name != "--text" and any(d.startswith(name) for d in _GIT_DENY)
            if abbreviated or arg.startswith("-O") or "%G" in arg:
                return f"git option not allowed: {arg}"
            value = ""  # remaining '=' values are patterns and formats, not files
        elif is_option and not re.fullmatch(short, "-" + arg.lstrip("-") if tool == "go" else arg, re.S) \
                and name not in long.split():
            return f"{tool} option not allowed: {arg}"
        elif arg.startswith("@") and tool in ("pytest", "mypy"):
            return f"argument files are not allowed: {arg}"
        for path in ([value] if is_option else [arg, value]):
            if not path:
                continue
            if _escapes(path):
                return f"path must be relative and inside the working directory: {arg}"
            if any(is_secret_path(piece) for piece in path.split(":") if piece):
                return f"refusing a secret file: {arg}"
            if cwd and _links_outside(cwd, path.split("::")[0]):
                return f"path links outside the working directory: {arg}"
    return None


def _links_outside(cwd: Path, path: str) -> bool:
    try:
        target = cwd / path
        return target.exists() and not target.resolve().is_relative_to(cwd)
    except (OSError, ValueError, RuntimeError):
        return False  # not a usable file name, for example a -k expression


def is_allowed(argv, allow=DEFAULT_ALLOW) -> bool:
    return _refusal(argv, allow) is None


def _search_path(cwd: Path) -> list[str]:
    """PATH without relative entries and without the working directory itself."""
    here = {cwd.resolve(), Path.cwd().resolve()}
    entries = (e.strip('"') for e in os.environ.get("PATH", "").split(os.pathsep))
    return [e for e in entries if os.path.isabs(e) and Path(e).resolve() not in here]


def _find_executable(name: str, cwd: Path) -> str:
    """Like shutil.which, which on Windows would look in the current directory first."""
    suffixes = (".exe", ".com", ".cmd", ".bat") if os.name == "nt" else ("",)
    for folder in _search_path(cwd):
        for suffix in suffixes:
            candidate = os.path.join(folder, name + suffix)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    if name == "python" and sys.executable:
        return sys.executable
    raise FileNotFoundError(f"{name} is not installed or not on PATH")


def _check_batch(exe: str, args: list[str]) -> None:
    """cmd.exe re-parses the arguments of .cmd/.bat files, so quoting cannot be trusted."""
    if exe.lower().endswith((".cmd", ".bat")) and any(_BATCH_UNSAFE.search(a) for a in args):
        raise PermissionError("argument contains characters that cmd.exe would interpret")


class _Tree:
    """Kills a process and all its descendants, even after the first process has exited."""

    def __init__(self, proc):
        self.proc, self.job = proc, None
        if os.name == "nt":
            self._assign_job()

    def _assign_job(self):
        import ctypes
        from ctypes import wintypes
        k32 = self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        job = k32.CreateJobObjectW(None, None)
        if job and k32.AssignProcessToJobObject(job, int(self.proc._handle)):
            self.job = job
        elif job:
            k32.CloseHandle(job)

    def kill(self):
        if os.name != "nt":
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                pass
        elif self.job:
            self.k32.TerminateJobObject(self.job, 1)
        else:
            taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
            subprocess.run([taskkill, "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
        if self.proc.poll() is None:
            self.proc.kill()

    def close(self):
        if self.job:
            self.k32.CloseHandle(self.job)
            self.job = None


class _Capture(threading.Thread):
    """Drains a pipe to the end (so the child never blocks) but keeps only the first and last `cap // 2` bytes."""

    def __init__(self, pipe, cap):
        super().__init__(daemon=True)
        self.pipe, self.half = pipe, max(cap // 2, 1)
        self.head, self.tail, self.total, self.lock = bytearray(), bytearray(), 0, threading.Lock()
        self.start()

    def run(self):
        try:
            while chunk := self.pipe.read(65536):
                with self.lock:
                    self.total += len(chunk)
                    room = self.half - len(self.head)
                    self.head += chunk[:room]
                    self.tail += chunk[room:]
                    if len(self.tail) > 2 * self.half:
                        del self.tail[:-self.half]
        except (OSError, ValueError):
            pass

    def text(self) -> str:
        with self.lock:
            tail = bytes(self.tail[-self.half:])
            dropped = self.total - len(self.head) - len(tail)
            note = f"\n[snipleaf: {dropped} bytes of output dropped]\n".encode() if dropped else b""
            return (bytes(self.head) + note + tail).decode("utf-8", "replace").replace("\r\n", "\n")


def _command(argv: list[str], exe: str) -> list[str]:
    rest = argv[1:]
    if argv[0] == "git":
        if rest[:1] and rest[0] in ("diff", "log", "show"):
            rest[1:1] = ["--no-ext-diff", "--no-textconv"]
        rest = _GIT_HARDEN + rest
    elif argv[:2] == ["ruff", "check"]:  # a project can set fix = true in its config
        rest = ["check", "--no-fix", "--no-fix-only"] + [a for a in rest[1:] if a != "--no-fix"]
    return [exe] + rest


def run(argv: list[str], cwd, allow=DEFAULT_ALLOW, timeout: float = 120, max_output: int = MAX_OUTPUT) -> tuple[int, str]:
    """Run an allowed command without a shell; return (exit code, stdout and stderr combined). 124 means timeout."""
    cwd = Path(cwd).resolve(strict=True)
    if reason := _refusal(argv, allow, cwd):
        raise PermissionError(reason)
    exe = _find_executable(argv[0], cwd)
    command = _command(list(argv), exe)
    _check_batch(exe, command[1:])
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_") and k.upper() != "PATH"}
    env.update(PATH=os.pathsep.join(_search_path(cwd)), GIT_PAGER="cat", PAGER="cat", GIT_TERMINAL_PROMPT="0",
               GIT_NO_LAZY_FETCH="1", NO_COLOR="1", PYTHONIOENCODING="utf-8", NoDefaultCurrentDirectoryInExePath="1")
    deadline = time.monotonic() + timeout
    proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, bufsize=0, start_new_session=os.name != "nt",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    tree = _Tree(proc)
    capture = _Capture(proc.stdout, max_output)
    code = None
    try:
        code = proc.wait(max(deadline - time.monotonic(), 0))
        capture.join(2)  # a leftover background child may still hold the pipe open
    except subprocess.TimeoutExpired:
        pass
    finally:
        if code is None or capture.is_alive():
            tree.kill()
            proc.wait()
            capture.join(5)
        tree.close()
        if not capture.is_alive():
            proc.stdout.close()
    if code is None:
        note = f"[snipleaf: timed out after {timeout:g}s, process tree killed, output is partial]"
        return 124, f"{capture.text().rstrip()}\n{note}".lstrip()
    return code, capture.text()


_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")
_NONE_FOUND = re.compile(r"\b(?:0|no) (?:errors?|fail\w*|warnings?)\b", re.I)
_NOISE = re.compile(r"\bPASSED\b|\.\.\. ok$|^\s*(?:--- PASS|=== RUN|ok\s|✓|√|Compiling |Download)|^[.sx]+\s*(?:\[\s*\d+%\])?$")
_ERROR = re.compile(
    r"\b(?:err|errors?|fail(?:ed|ures?|s|ing)?|fatal|panic(?:ked)?|exception|traceback|assert(?:ion)?|undefined|cannot"
    r"|not found|denied|timed out|killed)\b|\w(?:Error|Exception)\b|^E\s|^>\s|[✗✕×]|^\s*File \".*\", line \d"
    r"|^\S+\.\w+:\d+", re.I)
_WARNING = re.compile(r"\bwarn(?:ings?)?\b|\w+Warning\b|deprecat", re.I)
_MAX_LINE = 400


def _rank(line: str) -> int:
    """0 error, 1 warning, 3 ordinary, 4 noise (2 is reserved for context around errors)."""
    if _NOISE.search(line):
        return 4
    line = _NONE_FOUND.sub("", line)
    return 0 if _ERROR.search(line) else 1 if _WARNING.search(line) else 3


def _collapse(output: str) -> list[list]:
    """[text, rank, lines represented, text is exact]; consecutive lines that differ only in numbers are merged unless they are errors."""
    items, previous = [], None
    for line in _ANSI.sub("", output).split("\n"):
        line = line.rstrip().rsplit("\r", 1)[-1]  # keep the last state of a progress bar
        if not line:
            continue
        if len(line) > _MAX_LINE:
            line = f"{line[:300]} [... {len(line) - 400} chars ...] {line[-100:]}"
        rank = _rank(line)
        key = line if rank < 2 else re.sub(r"\d+", "#", line)
        if key == previous:
            items[-1][2] += 1
            items[-1][3] &= line == items[-1][0]
        else:
            items.append([line, rank, 1, True])
            previous = key
    return items


def _render(items, keep) -> str:
    out, omitted = [], 0
    for i, (line, _, n, exact) in enumerate(items):
        if i not in keep:
            omitted += n
            continue
        if omitted:
            out.append(f"[... {omitted} lines omitted ...]")
            omitted = 0
        out.append(line if n == 1 else f"{line} [repeated {n}x{'' if exact else ', numbers differ'}]")
    if omitted:
        out.append(f"[... {omitted} lines omitted ...]")
    return "\n".join(out)


def filter_output(output: str, exit_code: int, budget: int = 800) -> str:
    """Keep the final summary, errors, warnings and nearby lines, in that order of priority, within `budget` tokens."""
    if exit_code == 0 and len(output) <= budget * 20 and count(output) <= budget:
        return output
    items = _collapse(output)
    size = len(items)
    order = list(range(size - 1, max(size - 4, -1), -1))
    seen, errors, warnings = set(), [], []
    for i, (line, rank, *_) in enumerate(items):
        if rank < 2 and line not in seen:  # the same message again adds nothing
            seen.add(line)
            (errors if rank == 0 else warnings).append(i)
    order += errors + warnings
    order += [j for i in errors for j in (i - 1, i + 1, i - 2, i + 2) if 0 <= j < size and items[j][1] != 4]
    if exit_code == 0 or not errors:  # a long diff or an unrecognised failure: show the beginning too
        order += [i for i in range(size) if items[i][1] != 4]

    chosen, used = {}, 0  # dict keeps priority order
    for i in order:
        if i in chosen:
            continue
        cost = count(items[i][0]) + 1 + (0 if i - 1 in chosen or i + 1 in chosen else 10)  # 10: omission marker
        if used + cost > budget:
            if used > budget * 0.9:
                break
            continue
        chosen[i] = None
        used += cost
    text = _render(items, chosen)
    while chosen and count(text) > budget:
        for i in list(chosen)[-max(len(chosen) // 10, 1):]:
            del chosen[i]
        text = _render(items, chosen)
    while text and count(text) > budget:
        text = text[:len(text) * 3 // 4]
    return text
