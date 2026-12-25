import json
import random
import time
from pathlib import Path

import pytest

from snipleaf import pack
from snipleaf.pack import describe_json, pack_json, pack_log, pick_fields, unpack_json, unpack_log
from snipleaf.tokens import count

DATA = Path(__file__).parents[2] / "bench" / "data"
canon = lambda v: json.dumps(v, sort_keys=True)


def sample(name):
    p = DATA / name
    if not p.exists():
        pytest.skip(f"{name} missing")
    return p.read_bytes().decode("utf-8")  # bytes, so CRLF survives


@pytest.fixture
def any_size(monkeypatch):
    """Drop the must-save-tokens rule so tiny inputs exercise the codec too."""
    monkeypatch.setattr(pack, "count", lambda s: 0 if s.startswith("#") else len(s) + 10**6)


def log_ok(text):
    p = pack_log(text)
    assert p is not None and unpack_log(p) == text
    return p


def json_ok(value):
    p = pack_json(json.dumps(value))
    assert p is not None and canon(unpack_json(p)) == canon(value)
    return p


# ---------- logs ----------
@pytest.mark.parametrize("name,least", [("HDFS.log", .30), ("OpenSSH.log", .45), ("Apache.log", .60)])
def test_sample_logs(name, least):
    x = sample(name)
    p = log_ok(x)
    assert 1 - count(p) / count(x) > least


@pytest.mark.parametrize("line", [
    "job 1 has <> and <*> marks", "a ^ 1 ^ b ^2", "x=(12), [3]; {4}: v5.", "\u00e9t\u00e9 \u0663 \u4f60\u597d 7 \U0001f600",
    "a\t1\tb  2   c ", "--- 1", "---", "1=2", "=5 x", "  9", "tail 4 ", "\x85 1\u2028 2\x0c", "lone \r 3", "0 1 2 3",
])
def test_log_edges(any_size, line):
    for text in (f"{line}\n{line}", f"\n{line}\n\n{line}\n\n", f"{line}\nonce only\n{line}\n", f"{line}\r\n{line}\r\n",
                 f"{line}\r\n{line}\n" * 2):
        log_ok(text)


def test_log_none():
    assert pack_log("") is None
    assert pack_log("hello 1") is None
    assert pack_log("".join(pack._SLOTS) + " 1\n" + "job 1 done\n" * 99) is None
    with pytest.raises(ValueError):
        unpack_log("nope")


def test_log_fuzz(any_size):
    rnd = random.Random(1)
    bits = ["<>", "^", "1", "42", " ", "  ", "\t", "=", "---", "err", "{}", "\u00e9", "x7", "(", "\r", "0=", "#log"]
    packed = 0
    for _ in range(1500):
        pool = ["".join(rnd.choices(bits, k=rnd.randint(0, 7))) for _ in range(4)]
        text = rnd.choice(["\n", "\r\n"]).join(rnd.choices(pool, k=rnd.randint(1, 12)))
        p = pack_log(text)
        if p is not None:
            packed += 1
            assert unpack_log(p) == text
    assert packed > 1000


# ---------- JSON ----------
def test_sample_json():
    x = sample("kr.json")
    p = pack_json(x)
    assert p.startswith("#table") and canon(unpack_json(p)) == canon(json.loads(x))
    assert 1 - count(p) / count(x) > .90


EDGES = [
    [{"a": 1}, {"a": True}, {"a": 1.0}, {"a": "1"}, {"a": None}, {}],
    [{"a.b": 1, "a": {"b": 2}}, {"a.b": 3, "a": {"b": 4}}],
    [{"a.b/c>d::e|f": {"x": 1}}, {"a.b/c>d::e|f": {"x": 2}}],
    [{"a:": {"b.": 1}}, {"a:": {"b.": 2}}],
    [{"a": {}}, {"a": {"b": []}}, {"a": None}, {"a": {"b": {}}}],
    [{"": 1, "b": {"": 2}}, {"": 3, "b": {"": 4}}],
    [{}, {}, {}], [{"k": "same"}] * 4,
    [{"s": s} for s in ["", " ", "a,b", '"q"', "null", "true", "1e5", "007", "-", "[x", "{y", "l\nm", "t\t", "\\", "\u00e9\u2028",
                        "<>", "^", "{}", "cols x", "NaN", "\u0663", "\u00b2"]],
    [{"n": "ab", "u": "x/ab/{}"}, {"n": "cd", "u": "x/cd/{}"}],
    [{"n": 12, "u": "id-12"}, {"n": 345, "u": "id-345"}, {"n": None, "u": None}, {}],
    [{"a": 0.1, "b": 10**30}, {"a": 1e300, "b": -5}, {"a": -0.0, "b": 0}],
    {"total": 2, "data": {"items": [{"id": 1}, {"id": 2}], "next": None}, "tags": [{"t": 1}]},
    {"a.b": [{"id": 1}, {"id": 2}]},
]


@pytest.mark.parametrize("value", EDGES)
def test_json_edges(any_size, value):
    assert json_ok(value).startswith("#table")


@pytest.mark.parametrize("text", [
    "", "{bad", "[1,]", '[{"a":1,"a":2}, {"a":1}]', "[0.1000000000000000055511151231257827, 1]", "[1e999]", "[1e-999]",
    "[NaN]", "[-0]", "[1e99999999999999999999]", '["\\ud800",    1]', "[" * 100000, '{"a":' * 3000 + "1" + "}" * 3000, "1" * 5000, "[1,2]",
])
def test_json_none(text):
    assert pack_json(text) is None


def test_json_fallback_minifies():
    text = json.dumps({"a": [1, 2, {"b": None}], "c": "x"}, indent=4)
    assert pack_json(text) == '{"a":[1,2,{"b":null}],"c":"x"}'


def test_derived_uses_best_base():
    rows = [{"id": i, "name": f"proj{i * 7919}", "url": f"https://x.io/proj{i * 7919}/a?n=proj{i * 7919}",
             "web": f"http://w/proj{i * 7919}"} for i in range(1, 30)]
    p = json_ok(rows)
    assert 'derived {"name":{"url":"https://x.io/{}/a?n={}","web":"http://w/{}"}}' in p


def test_unpacked_records_do_not_share_objects():
    rows = unpack_json(json_ok([{"id": i, "same": [1, 2, 3], "status": "active"} for i in range(50)]))
    rows[0]["same"].append(4)
    assert rows[1]["same"] == [1, 2, 3]


def test_damaged_table_raises():
    p = json_ok([{"id": i, "status": "active"} for i in range(50)])
    with pytest.raises(ValueError):
        unpack_json(p.rsplit("\n", 1)[0])


def test_json_fuzz(any_size):
    rnd = random.Random(2)
    keys = ["a", "b", "a.b", "", "x/y", "id", ":", "\u00e9"]
    leaves = [0, 1, True, False, None, 1.0, -2.5, "", "a", "ab", "u/ab", "1", "null", "x,y", '"', "\n", "{}", "^", [], {}, [{"a": 1}]]

    def obj(depth):
        return {k: obj(depth - 1) if depth and rnd.random() < .3 else rnd.choice(leaves)
                for k in rnd.sample(keys, rnd.randint(0, 5))}

    for _ in range(1500):
        pool = [obj(2) for _ in range(rnd.randint(1, 4))]
        rows = [rnd.choice(pool) for _ in range(rnd.randint(2, 8))]
        json_ok(rows if rnd.random() < .6 else {"n": 1, "w.x": {"rows": rows}, "o": rnd.choice(leaves)})


# ---------- speed ----------
def test_two_megabytes_is_quick():
    log = "".join(f"2026-01-01 10:{i % 60:02} worker-{i % 9} INFO done job {i} in {i % 977}ms\n" for i in range(36000))
    recs = json.dumps([{"id": i, "name": f"n{i}", "url": f"https://x.io/n{i}", "meta": {"ok": i % 2 == 0, "v": i / 7}}
                       for i in range(20000)])
    maps = json.dumps([{"id": i, "by": {f"k{i}": i, "z": 1}} for i in range(20000)])  # every record has its own key
    start = time.perf_counter()
    log_ok(log)
    for text in (recs, maps):
        assert canon(unpack_json(pack_json(text))) == canon(json.loads(text))
    assert time.perf_counter() - start < 30


# ---------- lossy views ----------
ROWS = {"total": 2, "items": [{"id": 1, "o": {"login": "k", "x.y": 5}, "d": "a, b"}, {"id": 2, "o": None}]}


def test_pick_fields():
    p = pick_fields(json.dumps(ROWS), ["id", "o.login", "d", "zip", "o.x.y"])
    head, cols, *rows = p.split("\n")
    assert "NOT FOUND in any record: zip" in head and cols == "cols id,o.login,d,o.x.y"
    assert rows == ['1,k,"a, b",5', "2,,,"]
    with pytest.raises(ValueError, match="o.login"):
        pick_fields(json.dumps(ROWS), ["zip"])
    for bad in ("{bad", "[]", "3", "[" * 100000, '{"b":' * 3000 + "1" + "}" * 3000):
        with pytest.raises(ValueError):
            pick_fields(bad, ["id"])


def test_describe_json():
    d = describe_json(json.dumps(ROWS), sample=1)
    assert "items: list of 2 records" in d and "o.login" in d and d.count("sample:") == 1
    assert len(describe_json(json.dumps([{"a": "x" * 9999}] * 5))) < 400
    for other in ("[]", "3", "{}", "null", '[1,"a"]'):
        assert describe_json(other)
    for bad in ("{bad", "", "[" * 100000):
        with pytest.raises(ValueError):
            describe_json(bad)
