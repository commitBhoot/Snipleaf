import subprocess
import sys
import threading
from pathlib import Path

import pytest

from snipleaf import store as store_module
from snipleaf.store import Store


@pytest.fixture
def db(tmp_path):
    return tmp_path / "new" / "dir" / "s.db"


def test_roundtrip_and_idempotent(db):
    s = Store(db)
    text = "héllo\r\n\0\udc80 end"
    ref = s.put(text)
    assert len(ref) == 8 and s.put(text) == ref and s.get(ref) == text
    assert s.put("other") != ref
    assert s.get("nope") is None
    s.close()
    assert Store(db).get(ref) == text


def test_masks_before_writing(db):
    s = Store(db)
    ref = s.put('password = "hunter' + 'two"')
    s.record("t", "PASSWORD=hunter" + "two", 1, 1)
    assert s.get(ref) == 'password = "[MASKED]"'
    s.close()
    assert all(b"huntertwo" not in f.read_bytes() for f in db.parent.iterdir())


def test_prefix_collision(db, monkeypatch):
    monkeypatch.setattr(Store, "_digest", staticmethod(lambda body: "a" * 8 + body.hex().ljust(56, "0")))
    s = Store(db)
    one, two = s.put("one"), s.put("two")
    assert one != two and two.startswith(one)
    assert (s.get(one), s.get(two)) == ("one", "two")
    assert (s.put("one"), s.put("two")) == (one, two)


def test_expiry(db, monkeypatch):
    s = Store(db, ttl_days=1)
    now = store_module.time.time()
    old, renewed = s.put("old"), s.put("renewed")
    monkeypatch.setattr(store_module.time, "time", lambda: now + 0.9 * 86400)
    s.put("renewed")
    monkeypatch.setattr(store_module.time, "time", lambda: now + 1.5 * 86400)
    assert s.get(old) is None and s.get(renewed) == "renewed"
    s.close()
    s = Store(db, ttl_days=1)
    assert s._db.execute("SELECT ref FROM originals").fetchall() == [(renewed,)]


def test_totals(db):
    s = Store(db)
    assert s.totals() == []
    s.record("read", "log", 100, 10)
    s.record("read", "log", 50, 5)
    s.record("run", "filter", 7, 7)
    assert s.totals() == [
        {"tool": "read", "method": "log", "calls": 2, "before": 150, "after": 15},
        {"tool": "run", "method": "filter", "calls": 1, "before": 7, "after": 7},
    ]


def test_threads(db):
    s, errors = Store(db), []

    def work(n):
        try:
            for i in range(20):
                assert s.get(s.put(f"{n}-{i}")) == f"{n}-{i}"
                s.record("t", "m", 1, 1)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and s.totals()[0]["calls"] == 120


def test_two_processes(db):
    code = ("import sys; from snipleaf.store import Store\n"
            "s = Store(sys.argv[1])\n"
            "for i in range(40): assert s.get(s.put(f'shared {i}')); s.record('t', 'm', 2, 1)")
    root = Path(__file__).parents[1]
    procs = [subprocess.Popen([sys.executable, "-c", code, str(db)], cwd=root) for _ in range(3)]
    assert [p.wait(120) for p in procs] == [0, 0, 0]
    assert Store(db).totals() == [{"tool": "t", "method": "m", "calls": 120, "before": 240, "after": 120}]
