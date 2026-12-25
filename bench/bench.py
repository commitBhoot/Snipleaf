"""Token-reduction benchmark. Token counts use o200k_base as a PROXY (not Claude's tokenizer)."""
import ast, argparse, json, math, re, sys
import xml.etree.ElementTree as ET
from collections import Counter
import tiktoken
sys.stdout.reconfigure(encoding='utf8')
enc = tiktoken.get_encoding('o200k_base')
T = lambda s: len(enc.encode(s, disallowed_special=()))
D = 'bench/data/'
rd = lambda p: open(p, encoding='utf8', errors='replace').read()
def row(name, a, b, ok): print(f'  {name:44}{a:>8}{b:>8}{1-b/a:>8.1%}  {ok}')

# ---------- 1. logs: template mining, order preserved ----------
VAR = re.compile(r'\S*\d\S*')
def log_enc(text):
    ids, out = {}, []
    for ln in text.split('\n'):
        vs = VAR.findall(ln); t = VAR.sub('\x00', ln)
        i = ids.setdefault(t, len(ids)); out.append(' '.join([str(i)] + vs))
    return '\n'.join(f'{i}={t.replace(chr(0), "<>")}' for t, i in ids.items()) + '\n---\n' + '\n'.join(out)
def log_dec(s):
    h, b = s.split('\n---\n', 1)
    ts = dict(l.split('=', 1) for l in h.split('\n'))
    r = []
    for l in b.split('\n'):
        i, *vs = l.split(' '); it = iter(vs)
        r.append(re.sub('<>', lambda m: next(it), ts[i]))
    return '\n'.join(r)
def log_enc2(text):
    """same, plus '^' where a value equals the previous line's value in that position"""
    h, b = log_enc(text).split('\n---\n', 1); prev, out = [], []
    for l in b.split('\n'):
        c = l.split(' ')
        out.append(' '.join([c[0]] + ['^' if k < len(prev) and v == prev[k] else v for k, v in enumerate(c) if k]))
        prev = c
    return h + '\n---\n' + '\n'.join(out)
def log_dec2(s):
    h, b = s.split('\n---\n', 1); prev, out = [], []
    for l in b.split('\n'):
        c = l.split(' '); c = [prev[k] if v == '^' else v for k, v in enumerate(c)]
        out.append(' '.join(c)); prev = c
    return log_dec(h + '\n---\n' + '\n'.join(out))
print('LOGS (lossless)'.ljust(46), 'before', '  after', '  saved  round-trip')
for n in ('HDFS', 'OpenSSH', 'Apache'):
    x = rd(D+n+'.log').strip('\n'); a = T(x)
    for nm, e, d in (('templates', log_enc, log_dec), ('templates + repeat marks', log_enc2, log_dec2)):
        y = e(x); row(f'{n}: {nm}', a, T(y), d(y) == x)

# ---------- 2. JSON ----------
def flat(o, p=''):
    r = {}
    for k, v in o.items():
        if isinstance(v, dict) and v: r.update(flat(v, p+k+'.'))
        else: r[p+k] = v
    return r
def unflat(f):
    r = {}
    for k, v in f.items():
        *ps, last = k.split('.'); c = r
        for q in ps: c = c.setdefault(q, {})
        c[last] = v
    return r
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
def col_enc(rows, derive=None):
    f = [flat(r) for r in rows]; keys = list(f[0]); assert all(list(r) == keys for r in f)
    const, der, cols = {}, {}, []
    for k in keys:
        vs = [r[k] for r in f]
        if all(J(v) == J(vs[0]) for v in vs): const[k] = vs[0]; continue
        if derive and k != derive and all(isinstance(v, str) for v in vs):
            t = {v.replace(r[derive], '{}') for v, r in zip(vs, f)}
            if len(t) == 1 and '{}' in next(iter(t)): der[k] = t.pop(); continue
        cols.append(k)
    return J({'order': keys, 'const': const, 'derived': der, 'cols': cols}) if False else \
        'const ' + J(const) + (f'\nderived from {derive} ' + J(der) if derive else '') + '\ncols ' + J(cols) + '\n' + '\n'.join(J([r[k] for k in cols])[1:-1] for r in f)
def col_dec(s, derive=None):
    L = s.split('\n'); const = json.loads(L[0][6:]); i = 1; der = {}
    if derive: der = json.loads(L[1][len(f'derived from {derive} '):]); i = 2
    cols = json.loads(L[i][5:]); R = []
    for l in L[i+1:]:
        r = dict(zip(cols, json.loads('['+l+']'))); r.update(const)
        r.update({k: t.replace('{}', r[derive]) for k, t in der.items()}); R.append(unflat(r))
    return R
raw = rd(D+'kr.json'); data = json.loads(raw); a = T(raw)
print('\nJSON: GitHub API response,', len(data), 'records')
row('minify', a, T(J(data)), json.loads(J(data)) == data)
ks = {}
[ks.setdefault(tuple(flat(r)), []).append(r) for r in data]          # group records by schema
def groups(d=None): return '\n\n'.join(col_enc(g, d) for g in ks.values())
def gdec(s, d=None): return [r for p in s.split('\n\n') for r in col_dec(p, d)]
flatdata = [r for g in ks.values() for r in g]
row('columnar + constants factored', a, T(groups()), gdec(groups()) == flatdata)
row('columnar + constants + derived columns', a, T(groups('name')), gdec(groups('name'), 'name') == flatdata)
want = ['name', 'stargazers_count', 'pushed_at', 'description']
row('keep only 4 needed fields (lossy)', a, T(J(want)+'\n'+'\n'.join(J([r[k] for k in want]) for r in data)), 'lossy')

# ---------- 3. prose word-dropping ----------
ns = {'a': 'http://www.w3.org/2005/Atom'}
docs = [(' '.join(e.find('a:title', ns).text.split()), ' '.join(e.find('a:summary', ns).text.split())) for e in ET.parse(D+'papers.xml').getroot().findall('a:entry', ns)]
prose = '\n\n'.join(t+'\n'+s for t, s in docs); a = T(prose)
print('\nPROSE:', len(docs), 'paper abstracts')
row('whitespace cleanup', a, T(re.sub(r'\s+', ' ', prose)), 'lossless')
STOP = set('a an the of to in on for and or is are was were be been that this these those with as by at from it its we our they their which can has have'.split())
row('drop filler words (lossy)', a, T(' '.join(w for w in prose.split() if w.lower() not in STOP)), 'lossy')
row('drop vowels (lossy)', a, T(re.sub(r'(?<=\w)[aeiou](?=\w)', '', prose)), 'lossy')

# ---------- 4. query-aware selection ----------
words = lambda s: [w[:6] for w in re.findall(r'[a-z0-9]+', re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', s).lower().replace('_', ' ')) if w not in STOP]
def bm25(q, units):
    tf = [Counter(words(u)) for u in units]; N = len(units); L = [sum(c.values()) for c in tf]; av = sum(L)/N or 1
    df = Counter(w for c in tf for w in c); r = []
    for c, l in zip(tf, L):
        r.append(sum(math.log(1+(N-df[w]+.5)/(df[w]+.5))*c[w]*2.2/(c[w]+1.2*(.25+.75*l/av)) for w in set(words(q)) if w in c))
    return r
def pack(scores, units, budget):
    out, used = [], 0
    for i in sorted(range(len(units)), key=lambda i: -scores[i]):
        n = T(units[i])+1
        if used+n <= budget: out.append(i); used += n
    return '\n'.join(units[i] for i in sorted(out)), used
sents = lambda s: re.split(r'(?<=[.!?]) (?=[A-Z$\\])', s)
def evaluate(title, full, sections, small, qs):
    """sections=[(header, body)], small(body)->list of small units"""
    a = T(full); missing = [g for _, g in qs if g not in full]; assert not missing, missing
    print(f'\n{title}: {a} tokens, {len(qs)} questions. Answer kept (recall) at each token budget')
    fixed = [full[i:i+400] for i in range(0, len(full), 400)]
    secs = [h+'\n'+b for h, b in sections]
    sm = [(k, u) for k, (h, b) in enumerate(sections) for u in small(b)]
    alone = [u for _, u in sm]; ctx = [sections[k][0]+' | '+u for k, u in sm]
    buds = (.02, .05, .10, .20)
    print('  '+'splitter'.ljust(44)+''.join(f'{b:>8.0%}' for b in buds))
    def go(nm, f):
        r = [sum(g in f(q, a*b) for q, g in qs)/len(qs) for b in buds]
        print('  '+nm.ljust(44)+''.join(f'{x:>8.0%}' for x in r))
    go('first N tokens (truncation)', lambda q, b: enc.decode(enc.encode(full, disallowed_special=())[:int(b)]))
    go('fixed 400-char chunks', lambda q, b: pack(bm25(q, fixed), fixed, b)[0])
    go('small units alone (sentence/line block)', lambda q, b: pack(bm25(q, alone), alone, b)[0])
    go('structural units (paragraph/function)', lambda q, b: pack(bm25(q, secs), secs, b)[0])
    def two(q, b):
        p = bm25(q, secs); c = bm25(q, ctx)
        return pack([c[i]+p[k] for i, (k, _) in enumerate(sm)], ctx, b)[0]
    go('two-stage: structure, then small units', two)

PQ = [("how much cheaper is dropping old observations in a software engineering agent", "halves cost"),
("largest savings claimed for cascading several LLM APIs", "98% cost reduction"),
("how few tokens do minimal draft reasoning notes need versus chain of thought", "7.6%"),
("superword tokenizer token reduction with a 200k vocabulary", "33% fewer tokens"),
("split tree tokenizer reduction compared with WordPiece", "more than 11%"),
("compression gain of min-cost encoding over o200k_base", "26%"),
("how much shorter are sequences with compositional tokenization", "by 30%"),
("agent pruning average saving in completion tokens", "18.4%"),
("dollar cost of the economical multi-agent communication topology", "5.6"),
("speed of distilled task-agnostic prompt compressor versus existing methods", "3x-6x faster"),
("cost reduction of long context prompt compression on LooGLE", "94.0%"),
("size of agent context after intent-conditioned compressor on SWE-bench Lite", "25.7%"),
("fraction of input removed by tool-output pruning model", "92%"),
("token reduction range of self-adaptive pruning for coding agents", "23-54%"),
("exact match rate for dictionary encoding of logs", "0.99"),
("accuracy loss of TOON notation in agentic systems", "9pp"),
("do fewer tokens make terminal agents faster", "20-80% longer"),
("best document chunking strategy nDCG", "Paragraph Group Chunking"),
("columnar notation savings versus JSON on operational datasets", "46-51%"),
("byte patches segmented based on what signal", "entropy of the next byte")]
evaluate('PROSE SELECTION', prose, docs, sents, PQ)

src = rd(argparse.__file__); L = src.split('\n'); secs = []
def add(n, pre):
    s = min([n.lineno]+[d.lineno for d in n.decorator_list])-1
    secs.append((pre+n.name, '\n'.join(L[s:n.end_lineno])))
for n in ast.parse(src).body:
    if isinstance(n, ast.ClassDef):
        ms = [m for m in n.body if isinstance(m, ast.FunctionDef)]
        if ms: secs.append((n.name, '\n'.join(L[n.lineno-1:ms[0].lineno-1])))
        for m in ms: add(m, n.name+'.')
        if not ms: add(n, '')
    elif isinstance(n, ast.FunctionDef): add(n, '')
blocks = lambda b: ['\n'.join(x) for x in (lambda l: [l[i:i+6] for i in range(0, len(l), 6)])([x for x in b.split('\n') if x.strip()])]
CQ = [("where are unrecognized arguments reported as an error", "unrecognized arguments: %s"),
("exit status code used when parser reports an error", "self.exit(2"),
("how does FileType open the file", "return open(string"),
("which check raises conflicting option string error", "conflicting option string"),
("error for mutually exclusive arguments that are required", "mutually exclusive arguments must be optional"),
("how the count action increments its value", "count + 1"),
("read arguments from file prefix chars", "fromfile_prefix_chars"),
("message for ambiguous option prefix match", "ambiguous option: %(option)s"),
("invalid choice error message when checking value", "invalid choice: %(value)r"),
("where is the terminal width determined for help formatter", "get_terminal_size"),
("expected one argument nargs error", "expected one argument"),
("namespace equality comparison", "vars(self) == vars(other)"),
("store const action sets attribute", "setattr(namespace, self.dest, self.const)"),
("dest required for positional or option strings", "dest= is required for options"),
("version action prints version and exits", "parser.exit()")]
CQ = [(q, g) for q, g in CQ if g in src or print('  (skipped, not in this Python version):', g)]
evaluate('CODE SELECTION (argparse.py)', src, secs, blocks, CQ)
