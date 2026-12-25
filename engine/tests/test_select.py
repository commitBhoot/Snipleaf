import argparse
import re
import time
from pathlib import Path

import pytest

from snipleaf.select import _Doc, _words, outline, select
from snipleaf.tokens import count

ARGPARSE = Path(argparse.__file__).read_text(encoding="utf8")
PAPERS = Path(__file__).parents[2] / "bench" / "data" / "papers.xml"
MARK = re.compile(r"(?:## (?:(.*) )?|\.\.\. )L(\d+)(?:-(\d+))?")

PY = '''import os
LIMIT = 10

# explains load
@cache
def load(path):
    return open(path)

TABLE = {"a": 1}

class Store:
    """Keeps things."""
    size = 3

    def put(self, item):
        self.items.append(item)

    async def drop(self, item):
        self.items.remove(item)

    after = 1

if __name__ == "__main__":
    load("x")
'''
TS = '''import { x } from "y";

export interface Shape {
  area: number;
}

/** Makes a widget. */
export class Widget extends Base {
  private count = 0;

  constructor(private name: string) {
    super();
  }

  async render(
    target: Node,
  ): Promise<void> {
    if (target) {
      draw(target);
    }
  }
}

export const build = async (n: number) => {
  return new Widget("a");
};

const LIMIT = 5;
describe("widget", () => {
  build(1);
});
'''
GO = '''package main

type Server struct {
\tport int
}

func (s *Server) Start(addr string) error {
\treturn nil
}

func main() {
\trun()
}
'''
C = '''#include <stdio.h>

static int add(int a, int b)
{
#ifdef X
    a++;
#endif
    return a + b;
}

struct node *make(int v) {
    return 0;
}
'''
RUST = '''impl<T> Stack<T> {
    pub fn push(&mut self, t: T) {
        self.v.push(t);
    }
}
'''
MD = '''Intro text here.

# Guide

Welcome to it.

## Install

Run the installer. Then restart.

```sh
# not a heading
make install
```

## Usage

Call the tool.
'''


def names(text, path):
    return [s.name for s in _Doc(text, path).sections]


def check_verbatim(text, result):
    """Every run in the output equals the source at the line range its header claims."""
    lines, out = text.split("\n"), result.split("\n")
    marks = [i for i, s in enumerate(out) if MARK.fullmatch(s)]
    assert marks and marks[0] == 0
    last = 0
    for i, j in zip(marks, marks[1:] + [len(out)]):
        m = MARK.fullmatch(out[i])
        a, b = int(m[2]), int(m[3] or m[2])
        body = "\n".join(out[i + 1:j])
        assert body and body in "\n".join(lines[a - 1:b])
        assert body.count("\n") == b - a
        assert a >= last
        last = b


def check_coverage(text, path):
    """Pieces are ordered, disjoint, and leave only whitespace out."""
    pos = 0
    for s in (doc := _Doc(text, path)).sections:
        for a, b in s.pieces:
            assert a >= pos and not text[pos:a].strip()
            assert s.lo < doc.line(a) and doc.line(b - 1) <= s.hi
            pos = b
    assert not text[pos:].strip()


def test_python_structure():
    assert names(PY, "a.py") == ["", "load", "", "Store", "Store.put", "Store.drop", "Store", ""]
    load = _Doc(PY, "a.py").sections[1]
    assert PY.split("\n")[load.lo] == "# explains load"


def test_syntax_error_falls_back():
    broken = PY + "\ndef oops(:\n    pass\n"
    found = names(broken, "a.py")
    assert {"load", "Store.put", "Store.drop", "oops"} <= set(found)
    check_coverage(broken, "a.py")


def test_other_languages():
    ts = names(TS, "a.ts")
    assert [n for n in ts if n] == ["Shape", "Widget", "Widget.constructor", "Widget.render", "Widget", "build"]
    assert ts[-1] == ""  # code after a definition is not attributed to it
    assert [n for n in names(GO, "a.go") if n] == ["Server", "Server.Start", "main"]
    assert [n for n in names(C, "a.c") if n] == ["add", "make"]
    assert any(n.endswith(".push") for n in names(RUST, "a.rs"))


def test_markdown_structure():
    assert names(MD, "a.md") == ["", "Guide", "Guide > Install", "Guide > Usage"]


def test_kind_is_sniffed_without_a_path():
    assert "Store.put" in names(PY, "")
    assert "Widget.render" in names(TS, "")
    assert "Guide > Install" in names(MD, "")


LOG = "\n".join(f"2024-01-01 10:00:{i % 60:02} INFO [w{i}] job={i} took={i * 7}ms" for i in range(500))
PROSE = "\n\n".join(f"Paragraph {i} opens here. It mentions topic{i} and Dr. Smith. Then it ends!" for i in range(200))


@pytest.mark.parametrize("text,path", [
    (PY, "a.py"), (TS, "a.ts"), (GO, "a.go"), (C, "a.c"), (RUST, "a.rs"), (MD, "a.md"), (LOG, "a.log"), (PROSE, ""),
    (ARGPARSE, "argparse.py"), (ARGPARSE, "a.js"), (ARGPARSE, "a.md"), (ARGPARSE, "a.log"), (PROSE.replace("\n", " "), ""),
    (PY.replace("\n", "\r\n"), "a.py"), ("x" * 5000, ""), ("\n\n  \n", ""), ("", "")])
def test_every_line_belongs_to_one_unit(text, path):
    check_coverage(text, path)


@pytest.mark.parametrize("text,path,question", [
    (ARGPARSE, "argparse.py", "how are conflicting option strings reported"),
    (ARGPARSE, "", "exit status when the parser fails"),
    (PROSE, "", "which paragraph mentions topic77"),
    (PROSE.replace("\n\n", " "), "", "which paragraph mentions topic77"),
    (LOG, "x.log", "how long did job 250 take"),
    ("a" * 20000 + " needle " + "b," * 9000, "", "needle"),
    ("## x\n" + "word " * 3000, "a.md", "word")])
def test_budget_is_never_exceeded(text, path, question):
    for budget in [0, 1, 3, 7, 12, 20, 33, 50, 80, 130, 210, 340, 550, 900, 1500, 4000]:
        for q in (question, "zzzqqq", ""):
            assert count(select(text, q, budget, path).text) <= budget
        assert count(outline(text, path, budget)) <= budget


def test_verbatim_with_correct_line_numbers():
    for budget in (60, 200, 800, 3000):
        for q in ("where is ambiguous option raised", "format usage of positionals", "namespace"):
            r = select(ARGPARSE, q, budget, "argparse.py")
            assert r.matched
            check_verbatim(ARGPARSE, r.text)
            assert 0 < r.kept_lines < r.total_lines == len(ARGPARSE.splitlines())
    check_verbatim(PROSE, select(PROSE, "topic5 topic99", 150).text)


def test_contiguous_pieces_merge_and_gaps_show():
    body = "\n".join(f"    step_{i}()" for i in range(60))
    text = f"def alpha():\n{body}\n\ndef beta():\n    needle()\n"
    r = select(text, "needle", 60, "a.py")
    assert r.text == "## beta L63-64\ndef beta():\n    needle()"
    assert r.kept_lines == 2
    text = text.replace("step_2()", "needle()").replace("step_40()", "needle()")
    r = select(text, "needle", 120, "a.py")
    assert r.text.count("## alpha") == 1 and "\n... L" in r.text
    check_verbatim(text, r.text)


def test_whole_text_returned_when_it_fits():
    r = select(PY, "anything", 5000, "a.py")
    assert r.text == PY and r.kept_lines == r.total_lines == PY.count("\n")


def test_no_match_gives_outline():
    for q in ("xylophone", "", "what is the", "?!"):
        r = select(ARGPARSE, q, 1000, "argparse.py")
        assert not r.matched and r.kept_lines == 0
        assert r.text == outline(ARGPARSE, "argparse.py", 1000)
        assert "ArgumentParser L" in r.text


def test_outline_ranges_cover_children():
    lines = outline(PY, "a.py").split("\n")
    assert "Store L11-21" in lines and "Store.put L15-16" in lines
    assert "Guide L3-18" in outline(MD, "a.md").split("\n")
    assert "more sections" in outline(ARGPARSE, "argparse.py", 100)


def test_only_matching_sections_are_included():
    r = select(PROSE, "topic42", 1000)
    assert r.text.startswith("## L85\n") and "topic43" not in r.text


def test_empty_input():
    r = select("", "question")
    assert (r.text, r.kept_lines, r.total_lines) == ("", 0, 0)
    assert outline("") == ""


def test_words():
    w = lambda s: set(_words(s, {}))
    assert w("get_terminal_size") <= w("getTerminalSize") and w("HTTPServer") >= {"http"}
    assert w("splitting") == w("splits") == w("split")
    assert w("parser") == w("parsing") == w("parses")
    assert w("compressor") == w("compression") == w("compressed")


@pytest.mark.parametrize("needle,question,filler", [
    ("Der Schlüssel liegt unter der Fußmatte.", "Wo liegt der Schlüssel?", "Das Wetter bleibt heute schön."),
    ("Ключ лежит под ковриком.", "где ключ", "Сегодня хорошая погода."),
    ("钥匙在门垫下面。", "钥匙在哪里", "今天天气很好。"),
    ("चाबी दरवाज़े के नीचे है।", "चाबी कहाँ है", "आज मौसम अच्छा रहेगा।")])
def test_other_human_languages(needle, question, filler):
    gap = "" if needle.endswith("。") else " "
    text = gap.join([filler] * 200 + [needle] + [filler] * 200)
    r = select(text, question, 100)
    assert r.matched and needle in r.text


def recall(text, path, questions, share):
    budget = int(count(text) * share)
    return sum(gold in select(text, q, budget, path).text for q, gold in questions) / len(questions)


CODE_Q = [
    ("where are unrecognized arguments reported as an error", "unrecognized arguments: %s"),
    ("exit status code used when parser reports an error", "self.exit(2"),
    ("which check raises conflicting option string error", "conflicting option string"),
    ("how the count action increments its value", "count + 1"),
    ("message for ambiguous option prefix match", "ambiguous option: %(option)s"),
    ("where is the terminal width determined for help formatter", "get_terminal_size"),
    ("namespace equality comparison", "vars(self) == vars(other)"),
    ("version action prints version and exits", "parser.exit()")]
PROSE_Q = [
    ("how much cheaper is dropping old observations in a software engineering agent", "halves cost"),
    ("largest savings claimed for cascading several LLM APIs", "98% cost reduction"),
    ("superword tokenizer token reduction with a 200k vocabulary", "33% fewer tokens"),
    ("agent pruning average saving in completion tokens", "18.4%"),
    ("fraction of input removed by tool-output pruning model", "92%"),
    ("accuracy loss of TOON notation in agentic systems", "9pp"),
    ("byte patches segmented based on what signal", "entropy of the next byte")]


def test_recall_on_code():
    questions = [(q, g) for q, g in CODE_Q if g in ARGPARSE]
    assert len(questions) >= 6
    assert recall(ARGPARSE, "argparse.py", questions, .10) >= .8


@pytest.mark.skipif(not PAPERS.exists(), reason="benchmark data not present")
def test_recall_on_prose():
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entries = ET.parse(PAPERS).getroot().findall("a:entry", ns)
    text = "\n\n".join("\n".join(" ".join(e.find(f"a:{t}", ns).text.split()) for t in ("title", "summary")) for e in entries)
    assert recall(text, "", PROSE_Q, .10) >= .8


@pytest.mark.parametrize("path", ["a.py", "a.js", "a.md", "a.log"])
def test_two_megabytes_is_quick(path):
    text = ARGPARSE * (2_000_000 // len(ARGPARSE) + 1)
    if path == "a.py":  # __future__ imports must come first
        text = re.sub(r"^from __future__.*$", "", text, flags=re.M)
    t = time.perf_counter()
    r = select(text, "where are unrecognized arguments reported", 1500, path)
    assert r.matched and time.perf_counter() - t < 15  # generous for slow CI; about 2-4 s in practice
