import json
import os
import time

import pytest

from snipleaf.safety import MASK, mask, read_text, safe_path

A = "Ab1" * 20  # filler; every secret below is fake and assembled at run time

SECRETS = {
    "aws": "AKIA" + "ABCDEFGH12345678",
    "github": "gh" + "p_" + A[:36],
    "github_pat": "github" + "_pat_" + A,
    "openai": "sk" + "-proj-" + A,
    "anthropic": "sk" + "-ant-api03-" + A,
    "slack": "xo" + "xb-1234567890-" + A[:20],
    "google": "AI" + "za" + A[:35],
    "jwt": "ey" + "J" + A[:20] + ".ey" + "J" + A[:20] + "." + A[:30],
    "stripe": "sk" + "_live_" + A[:24],
}


@pytest.mark.parametrize("name", SECRETS)
@pytest.mark.parametrize("wrap", ["{}", "found {} here", "(\"{}\")", "x={}\n", "a\\n{}"])
def test_key_formats(name, wrap):
    out, n = mask(wrap.format(SECRETS[name]))
    assert SECRETS[name] not in out and n == 1
    assert out == wrap.format(MASK)


def test_bearer_and_basic():
    assert mask("Authorization: Bearer " + A)[0] == "Authorization: Bearer " + MASK
    assert mask("Authorization: Basic dXNlcjpwYXNz")[0] == "Authorization: Basic " + MASK
    assert mask("uses bearer authentication and bearer tokens")[1] == 0


@pytest.mark.parametrize("kind", ["RSA ", "", "OPENSSH ", "EC "])
def test_pem(kind):
    pem = f"-----BEGIN {kind}PRIVATE " + f"KEY-----\nProc-Type: 4,ENCRYPTED\n{A}\n{A}\n-----END {kind}PRIVATE KEY-----"
    assert mask(f"a\n{pem}\nb") == (f"a\n{MASK}\nb", 1)
    out, n = mask(json.dumps({"private_key": pem, "x": 1}))
    assert json.loads(out) == {"private_key": MASK, "x": 1} and n == 1


def test_truncated_pem():
    out, _ = mask("-----BEGIN PRIVATE " + f"KEY-----\n{A}\n{A}\n")
    assert A not in out


def test_url_credentials():
    assert mask("postgres://bob:hunter2@db:5432/x")[0] == f"postgres://bob:{MASK}@db:5432/x"
    assert mask("redis://:p@ss@db")[0] == f"redis://:{MASK}@db"
    for ok in ("http://localhost:8080/a@b", "ssh://git@github.com/x", "postgres://u:${PW}@h", "see http://h:80\\nbob@x.com"):
        assert mask(ok) == (ok, 0)


@pytest.mark.parametrize("line, secret", [
    ('password = "hunter two"', "hunter two"),
    ("db_password='it\\'s'", "it\\'s"),
    ('API_KEY: str = "abcd"', "abcd"),
    ('os.environ["API_TOKEN"] = "abcdefgh"', "abcdefgh"),
    ('clientSecret: "zzz"', "zzz"),
    ('"secretAccessKey" => "zzz"', "zzz"),
])
def test_quoted_assignment(line, secret):
    out, n = mask(line)
    assert n == 1 and out == line.replace(secret, MASK)


def test_json_stays_valid():
    data = {"password": 'a"b\\', "api_key": "x, y}", "user": "bob", "n": {"client_secret": "\\", "pin": 1234},
            "password2": "é\n", "max_tokens": 400, "token": None, "secret": True, "cmd": "export DB_PASSWORD=foo\nls"}
    for text in (json.dumps(data), json.dumps(data, indent=2), json.dumps(data, separators=(",", ":"))):
        out = json.loads(mask(text)[0])
        assert out["password"] == out["api_key"] == out["password2"] == out["n"]["client_secret"] == out["n"]["pin"] == MASK
        assert (out["user"], out["max_tokens"], out["token"], out["secret"]) == ("bob", 400, None, True)
        assert out["cmd"] == f"export DB_PASSWORD={MASK}\nls"


def test_json_nested_in_json():
    inner = {"password": 'pa"ss\\w', "user": "bob"}
    out = json.loads(mask(json.dumps({"body": json.dumps(inner)}))[0])
    assert json.loads(out["body"]) == {"password": MASK, "user": "bob"}


@pytest.mark.parametrize("line, secret", [
    ("DB_PASSWORD=hunter", "hunter"),
    ("export SECRET_KEY=a&b c$d", "a&b c$d"),
    ("+API_KEY=abc", "abc"),
    (".env:3:API_KEY=abc", "abc"),
    ("  DB_PASSWORD: hunter", "hunter"),
    ("aws_secret_access_key = wJalr1/K7+x", "wJalr1/K7+x"),
    ("password: hunter22", "hunter22"),
    ("GET /cb?token=abc123def&x=1", "abc123def"),
])
def test_unquoted(line, secret):
    out, n = mask(line)
    assert n == 1 and out == line.replace(secret, MASK)


@pytest.mark.parametrize("code", [
    "token = get_token()", "max_tokens=400", "MAX_TOKENS=400", '"max_tokens": "400"', "token = tokens[0]",
    "password = config.password", "api_key=os.environ['API_KEY']", "API_KEY=os.getenv('X')", "if token == \"identifier\":",
    "password: str", "def f(token: str = None, password=password):", "self.token = token", "tokenizer = \"cl100k_base\"",
    "commit 3f786850e387550fdab836ed7e6dc881de23001b", "id: 123e4567-e89b-12d3-a456-426614174000",
    "sha256:" + "ab12" * 16, "token_count: 123456", "SyntaxError: Unexpected token: abc123x", "PWD=/home/bob", "API_KEY: str", "API_KEY: str | None = None", "  TOKEN: string;",
    "PASSWORD=${DB_PASSWORD}", 'password: "{password}"', "sk-learn-is-a-long-kebab-name", "token = \"(\"",
    "std::token::Token1abc", "secret => secret1x",
])
def test_no_false_positives(code):
    assert mask(code) == (code, 0)


def test_idempotent():
    text = "\n".join(SECRETS.values()) + '\nPASSWORD=foo bar\npassword="x y"\npostgres://a:b@c\nAuthorization: Bearer ' + A
    once, n = mask(text)
    assert n == len(SECRETS) + 4 and mask(once) == (once, 0)


@pytest.mark.parametrize("unit", [
    "a", " ", "-----BEGIN PRIVATE KEY-----", "eyJaaaaaaa-", "sk-", "password", "password=", "password: '", "password=\\\"",
    "://a:", "Bearer ", "token : ", "A_", "\\", "api_key: a", "for x in range(10):\n    token = next(it)\n", "secret=a&",
])
def test_linear_time(unit):
    text = unit * (2_000_000 // len(unit))
    start = time.perf_counter()
    mask(text)
    assert time.perf_counter() - start < 10


def test_safe_path_ok(tmp_path):
    (tmp_path / "d").mkdir()
    for name in ("d/a.py", ".env.example", "id_rsa.pub", "config"):
        (tmp_path / name).write_text("x")
        assert safe_path(name, tmp_path) == (tmp_path / name).resolve()
        assert safe_path(tmp_path / name, tmp_path) == (tmp_path / name).resolve()


def test_safe_path_outside(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "root2").mkdir()
    (tmp_path / "root2" / "f").write_text("x")
    for bad in ("../root2/f", tmp_path / "root2" / "f", "../missing", "d/../../root2/f"):
        with pytest.raises(PermissionError):
            safe_path(bad, root)


@pytest.mark.parametrize("name", [".env", ".ENV", ".env.local", "a.pem", "b.key", "id_rsa", "id_ed25519", ".git/config",
                                  ".npmrc", ".netrc", "credentials.json", ".aws/credentials"])
def test_safe_path_secret(tmp_path, name):
    target = tmp_path / name
    target.parent.mkdir(exist_ok=True)
    target.write_text("x")
    with pytest.raises(PermissionError):
        safe_path(name, tmp_path)


def test_safe_path_missing(tmp_path):
    (tmp_path / "d").mkdir()
    for bad in ("nope", "d", ".", "a\0b"):
        with pytest.raises(FileNotFoundError):
            safe_path(bad, tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="Windows file name rules")
@pytest.mark.parametrize("name", [".env::$DATA", ".env.", ".env ", "ok.txt:stream"])
def test_safe_path_windows_aliases(tmp_path, name):
    (tmp_path / ".env").write_text("x")
    (tmp_path / "ok.txt").write_text("x")
    with pytest.raises((PermissionError, FileNotFoundError)):
        safe_path(name, tmp_path)


def link_dir(link, target):
    """A symlink, or on Windows a junction, which needs no privilege."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target)


def test_safe_path_linked_dir(tmp_path):
    root, out = tmp_path / "root", tmp_path / "out"
    root.mkdir(), out.mkdir()
    (out / "f").write_text("x")
    link_dir(root / "sub", out)
    with pytest.raises(PermissionError):
        safe_path("sub/f", root)


def test_safe_path_symlinks(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "out").write_text("x")
    (root / ".env").write_text("x")
    try:
        (root / "l1").symlink_to(tmp_path / "out")
        (root / "l2").symlink_to(root / ".env")
    except OSError:
        pytest.skip("symlinks need a privilege here")
    for link in ("l1", "l2"):
        with pytest.raises(PermissionError):
            safe_path(link, root)


def test_read_text(tmp_path):
    f = tmp_path / "f"
    f.write_bytes(b"\xef\xbb\xbfa\r\nb\rc\n\xc3\xa9")
    assert read_text(f) == "a\r\nb\rc\né"
    f.write_bytes(b"12345")
    assert read_text(f, 5) == "12345"
    with pytest.raises(ValueError):
        read_text(f, 4)
    for binary in (b"a\0b", b"\xff\xfe\xfa"):
        f.write_bytes(binary)
        with pytest.raises(ValueError):
            read_text(f)
