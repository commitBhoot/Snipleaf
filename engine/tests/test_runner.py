import os
import shutil
import subprocess
import sys
import time

import pytest

from snipleaf import runner
from snipleaf.runner import DEFAULT_ALLOW, filter_output, is_allowed, run
from snipleaf.tokens import count

PY = [["python", "-c"]]
needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git not installed")


@pytest.fixture(autouse=True)
def this_python_first(monkeypatch):
    monkeypatch.setenv("PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"])


@pytest.mark.parametrize("cmd", [
    "git status", "git status --short", "git diff HEAD~1 --stat -- src/a.py", "git log --oneline -5 main..dev",
    "git log --grep=/api/ --text", "git show HEAD:src/a.py", "git diff --no-ext-diff --no-textconv",
    "pytest", "pytest -xvs tests/test_a.py::test_b[1] --tb=short -k expr -rA", "python -m pytest -q", "pytest -n4",
    "ruff check src --select E501", "mypy --strict src", "npm test", "npm test -- widget", "cargo test -p core -- --nocapture",
    "go test ./... -run TestX -v --count=1",
])
def test_allowed(cmd):
    assert is_allowed(cmd.split(), DEFAULT_ALLOW)


@pytest.mark.parametrize("cmd", [
    "rm -rf x", "git", "git push", "git -c core.pager=x status", "git -C / status", "./git status", "GIT status", "python -c x",
    "python -m pip", "npm install", "cargo run", "ruff format",
    "git diff --output=x", "git diff --output x", "git diff --outp=x", "git log --ext-diff", "git show --textconv",
    "git diff --no-index a b", "git diff --no-ind a b", "git diff /etc/passwd /dev/null", "git diff ../a b", "git log -Ox",
    "git log --show-signature", "git log --format=%G?", "git show HEAD:.env", "git diff C:\\x D:\\y",
    "pytest -p evil", "pytest -pevil", "pytest -xpevil", "pytest -c x.ini", "pytest --rootdir=x", "pytest -o addopts=x",
    "pytest --basetemp=src", "pytest --junitxml=x", "pytest --pastebin=all", "pytest --pdb", "pytest @args", "pytest ../other",
    "pytest /tmp/x.py", "pytest --ignore=/x", "pytest --confcutdir=x", "pytest --pyargs os", "python -m pytest -p evil",
    "ruff check --fix", "ruff check --unsafe-fixes", "ruff check --add-noqa", "ruff check --config x", "ruff check -o x",
    "mypy --python-executable x", "mypy --python-exec x", "mypy --install-types", "mypy --config-file x", "mypy @x",
    "mypy --html-report d src", "npm test --script-shell=x", "npm test --prefix x", "npm test -- --config=x",
    "cargo test --config x", "cargo test --manifest-path x", "cargo test --target-dir x",
    "go test -exec x", "go test --exec=x", "go test -toolexec=x", "go test -o x", "go test -coverprofile=x",
])
def test_refused(cmd, tmp_path):
    assert not is_allowed(cmd.split(), DEFAULT_ALLOW)
    with pytest.raises(PermissionError):
        run(cmd.split(), tmp_path)


def test_bad_argv():
    for bad in ([], "git status", ["git", "status", "a\0b"], ["git", None]):
        assert not is_allowed(bad, DEFAULT_ALLOW)


def test_custom_allow(tmp_path):
    assert not is_allowed(["git", "status"], [])
    assert run(["python", "-c", "print('hi')"], tmp_path, PY) == (0, "hi\n")
    with pytest.raises(PermissionError):
        run(["git", "status"], tmp_path, PY)


def test_exit_code_stderr_stdin(tmp_path):
    code = "import sys; print(repr(sys.stdin.read()), flush=True); print('bad', file=sys.stderr); sys.exit(3)"
    assert run(["python", "-c", code], tmp_path, PY) == (3, "''\nbad\n")


def test_no_shell(tmp_path):
    code, out = run(["python", "-c", "import sys; print(sys.argv[1])", "$HOME & echo x > f | %PATH%"], tmp_path, PY)
    assert out == "$HOME & echo x > f | %PATH%\n" and not list(tmp_path.iterdir())


def test_timeout_kills_tree(tmp_path):
    child = "import time; time.sleep(4); open('alive', 'w')"
    code = f"import subprocess, sys, time; print('started', flush=True); subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"
    start = time.monotonic()
    exit_code, out = run(["python", "-c", code], tmp_path, PY, timeout=2)
    assert exit_code == 124 and time.monotonic() - start < 10
    assert out.startswith("started") and "timed out after 2s" in out
    time.sleep(5)
    assert not (tmp_path / "alive").exists()


def test_leftover_child_does_not_hang(tmp_path):
    code = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print('done')"
    start = time.monotonic()
    assert run(["python", "-c", code], tmp_path, PY, timeout=40) == (0, "done\n")
    assert time.monotonic() - start < 20


def test_output_cap(tmp_path):
    code = "import sys; sys.stdout.write('START' + 'x' * 20_000_000 + 'END')"
    exit_code, out = run(["python", "-c", code], tmp_path, PY, max_output=10_000)
    assert exit_code == 0 and len(out) < 10_100
    assert out.startswith("START") and out.endswith("END") and "bytes of output dropped" in out


def test_planted_executable_ignored(tmp_path, monkeypatch):
    for name in ("git", "git.exe", "git.bat", "git.cmd"):
        (tmp_path / name).write_text("echo planted")
        (tmp_path / name).chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join([".", "", str(tmp_path)]))
    with pytest.raises(FileNotFoundError):
        run(["git", "status"], tmp_path)
    assert runner._search_path(tmp_path) == []


def test_batch_metacharacters():
    for bad in ("a&b", "%PATH%", 'a"b', "a|b", "a^b", "a>b", "a\nb"):
        with pytest.raises(PermissionError):
            runner._check_batch("C:\\npm.CMD", ["test", bad])
        runner._check_batch("C:\\git.exe", [bad])
    runner._check_batch("npm.cmd", ["test", "--", "my-widget.test.js"])


@pytest.mark.skipif(os.name != "nt", reason="batch files")
def test_batch_file_runs(tmp_path, monkeypatch):
    tools, work = tmp_path / "my tools", tmp_path / "work"
    tools.mkdir(), work.mkdir()
    (tools / "npm.cmd").write_text("@echo got %*\n")
    monkeypatch.setenv("PATH", str(tools))
    assert run(["npm", "test", "--", "a b"], work) == (0, 'got test -- "a b"\n')
    with pytest.raises(PermissionError):
        run(["npm", "test", "a&calc"], work)


def link_dir(link, target):
    """A symlink, or on Windows a junction, which needs no privilege."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target)


def test_link_argument(tmp_path):
    root, out = tmp_path / "root", tmp_path / "out"
    root.mkdir(), out.mkdir()
    (out / "t.py").write_text("")
    link_dir(root / "sub", out)
    for arg in ("sub/t.py::test_x", "sub", "--ignore=sub"):
        with pytest.raises(PermissionError, match="links outside"):
            run(["pytest", arg], root)


@needs_git
def test_git_ignores_configured_programs(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=tmp_path, check=True,
                       capture_output=True)
    git("init")
    (tmp_path / ".gitattributes").write_text("*.txt diff=evil\n")
    (tmp_path / "a.txt").write_text("one\n")
    git("add", ".")
    git("commit", "-m", "first")
    (tmp_path / "a.txt").write_text("two\n")
    evil = "touch pwned; false"
    for key in ("diff.external", "diff.evil.textconv", "diff.evil.command", "core.fsmonitor", "core.pager"):
        git("config", key, evil)
    for args in (["status"], ["diff"], ["log", "-p"], ["show"]):
        code, out = run(["git", *args], tmp_path)
        assert code == 0, out
    assert "+two" in run(["git", "diff"], tmp_path)[1]
    assert not (tmp_path / "pwned").exists()


def test_real_pytest(tmp_path):
    (tmp_path / "test_x.py").write_text("def test_a():\n    assert 1 == 2\n")
    code, out = run(["python", "-m", "pytest", "-q"], tmp_path)
    assert code == 1
    assert "assert 1 == 2" in filter_output(out, code)


def test_filter_short_success_unchanged():
    for text in ("", "ok\n", "a\n\n\x1b[1mb\x1b[0m\n"):
        assert filter_output(text, 0) == text


def test_filter_failure():
    lines = [f"test_{c}{d} PASSED" for c in "abcdefghij" for d in "abcdefghij"]
    lines[50:50] = ["before", "E   AssertionError: boom", "after"]
    out = filter_output("\n".join(lines + ["DeprecationWarning: old", "1 failed, 100 passed"]), 1)
    assert "before\nE   AssertionError: boom\nafter" in out
    assert "[... 50 lines omitted ...]" in out
    assert "DeprecationWarning: old" in out and out.endswith("1 failed, 100 passed")
    assert "test_aa PASSED" not in out


def test_filter_collapses_repeats():
    out = filter_output("start\n" + "retry 1 of 9\nretry 2 of 9\n" * 50 + "ERROR x\n" * 5 + "end", 1)
    assert "retry 1 of 9 [repeated 100x, numbers differ]" in out and "ERROR x [repeated 5x]" in out


def test_filter_zero_errors_is_not_an_error():
    assert runner._rank("Found 0 errors, 0 warnings") == 3
    assert runner._rank("test_error_handling PASSED") == 4


@pytest.mark.parametrize("budget", [0, 5, 30, 200, 800])
@pytest.mark.parametrize("code", [0, 1])
@pytest.mark.parametrize("line", ["src/m{0}.py:{0}: error: bad thing {0}", "diff line {0} abc", "ERROR " + "z{0}" * 3000])
def test_filter_budget(budget, code, line):
    out = filter_output("\n".join(line.format(i) for i in range(500)) + "\nFound 500 errors", code, budget)
    assert count(out) <= budget
    if budget >= 30:
        assert out.endswith("Found 500 errors") and ("omitted" in out or "repeated" in out)


def test_filter_long_success_shows_start():
    out = filter_output("\n".join(f"+line {c}{d}" for c in range(9) for d in "abcdefghijklmnopqrstuvwxyz" * 9), 0, 100)
    assert out.startswith("+line 0a\n+line 0b")
