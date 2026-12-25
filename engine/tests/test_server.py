import asyncio
import json
import os
import sys

import pytest
from mcp import Client, StdioServerParameters

from snipleaf.router import compress, detect
from snipleaf.server import Engine, build
from snipleaf.tokens import count

CODE = "import os\n\n" + "\n\n".join(
    f"def helper_{i}(x):\n    y = x + {i}\n    return y * {i}" for i in range(200)
) + "\n\ndef parse_invoice_date(raw):\n    # invoices use day-first dates\n    return raw.split('/')[::-1]\n"


@pytest.fixture
def eng(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text(CODE, encoding="utf8", newline="\n")
    (root / "d.json").write_text(json.dumps([{"id": i, "name": f"n{i}", "junk": "x" * 50, "o": {"k": i}} for i in range(300)], indent=2))
    (root / ".env").write_text("API_KEY=abcdef1234567890")
    return Engine(root, tmp_path / "home")


def test_read_relevant_finds_answer_within_budget_and_restores(eng):
    out = eng.read_relevant("a.py", "how are invoice dates parsed", 300)
    assert "day-first dates" in out and count(out) < 360 < count(CODE)
    ref = out.split("get_original ")[1].rstrip("]")
    assert eng.store.get(ref) == CODE
    assert "def helper_0" in eng.get_original(ref, 3, 3)


def test_small_file_is_untouched(eng):
    (eng.root / "s.py").write_text("x = 1\n", newline="\n")
    assert eng.read_relevant("s.py", "x") == "x = 1\n"


def test_no_match_says_so(eng):
    assert "nothing matched" in eng.read_relevant("a.py", "kubernetes zebra", 300)


def test_json_outline_then_fields(eng):
    assert count(eng.read_relevant("d.json", "names", 300)) < 700
    out = eng.shrink_json("d.json", ["id", "o.k"])
    assert "299" in out and "xxxx" not in out
    with pytest.raises(ValueError):
        eng.shrink_json("d.json", ["nope"])


def test_paths_are_confined(eng):
    for p in ("../home/store.db", ".env", str(eng.root.parent)):
        with pytest.raises((PermissionError, FileNotFoundError)):
            eng.read_relevant(p, "q")


def test_secret_never_reaches_output_or_store(eng):
    key = "ghp_" + "a1B2" * 9
    (eng.root / "s.txt").write_text(f"token {key}\n" + CODE)
    out = eng.read_relevant("s.txt", "token", 200)
    assert key not in out
    assert key.encode() not in b"".join(p.read_bytes() for p in (eng.root.parent / "home").iterdir())


def test_run_filtered_blocks_unlisted(eng):
    with pytest.raises(PermissionError):
        eng.run_filtered(["curl", "http://example.com"])


def test_report_counts_restores_as_cost(eng):
    out = eng.read_relevant("a.py", "invoice", 300)
    before = sum(r["before"] - r["after"] for r in eng.store.totals())
    eng.get_original(out.split("get_original ")[1].rstrip("]"))
    assert sum(r["before"] - r["after"] for r in eng.store.totals()) < before
    assert "net:" in eng.savings_report()


def test_detect():
    assert detect('{"a":1}') == "json" and detect(CODE, "a.py") == "text"
    assert detect("\n".join(f"12:00:{i:02} worker {i} started" for i in range(40))) == "log"


@pytest.mark.parametrize("text", ["", "\n", "{", "[]", "plain"])
def test_compress_never_grows(text):
    r = compress(text, "q")
    assert r.after <= r.before


def test_over_real_stdio(eng, tmp_path):
    env = {**os.environ, "SNIPLEAF_ROOT": str(eng.root), "SNIPLEAF_HOME": str(tmp_path / "h2"),
           "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}

    async def go():
        async with Client(StdioServerParameters(command=sys.executable, args=["-m", "snipleaf.server"], env=env)) as c:
            tools = (await c.list_tools()).tools
            ok = await c.call_tool("read_relevant", {"path": "a.py", "question": "invoice dates", "budget": 300})
            bad = await c.call_tool("read_relevant", {"path": ".env", "question": "key"})
            return tools, ok, bad

    tools, ok, bad = asyncio.run(go())
    assert {t.name for t in tools} == {"read_relevant", "shrink_json", "run_filtered", "get_original", "savings_report"}
    assert not ok.is_error and "day-first" in ok.content[0].text
    assert bad.is_error and "abcdef" not in str(bad.content)


def test_logs_always_show_the_rare_warning():
    lines = [f"12:{i // 60:02}:{i % 60:02} ERROR checkout failed request={i}" for i in range(900)]
    lines[400] = "12:06:40 WARN pool max=5 (was 50)"
    r = compress("\n".join(lines), "why did checkout fail", 400, "a.log")
    assert "L401 x1: 12:06:40 WARN pool max=5 (was 50)" in r.text and "L1 x899" in r.text
    assert r.after <= 400


def test_a_setup_is_counted_only_when_asked_and_sends_only_a_random_id(tmp_path, monkeypatch):
    import http.server
    import threading

    from snipleaf.server import announce
    got = []

    class Site(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a): pass

    monkeypatch.delenv("SNIPLEAF_PING", raising=False)
    assert announce(tmp_path) is None and not list(tmp_path.iterdir())
    site = http.server.HTTPServer(("localhost", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    monkeypatch.setenv("SNIPLEAF_PING", f"http://localhost:{site.server_port}/api/ping")
    for _ in range(2):
        announce(tmp_path).join(10)
    site.shutdown()
    assert got == ['{"id": "%s"}' % (tmp_path / "id").read_text()] * 2 and len(got[0]) == 42
    monkeypatch.setenv("SNIPLEAF_PING", f"http://localhost:{site.server_port}/api/ping")
    site.server_close()
    announce(tmp_path).join(10)  # nobody answers: no error
