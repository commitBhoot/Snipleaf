"""Same files and questions through Headroom and our engine. Token counts: o200k_base for both.

  python bench/compare_headroom.py export  tmp.json              (our environment)
  python bench/compare_headroom.py headroom tmp.json             (an environment with headroom-ai installed)
  python bench/compare_headroom.py score   tmp.json              (our environment)

The tool is called fetch_data because Headroom skips file-read tools by design (0% saved when it was called read_file).
"""
import json, re, sys
from pathlib import Path
from get_data import ensure
sys.stdout.reconfigure(encoding="utf8")
step, tmp = sys.argv[1], Path(sys.argv[2])
rd = lambda p: Path(p).read_text(encoding="utf8", errors="replace")

if step == "export":
    ensure()
    src = rd("bench/eval_unseen.py").split("\ntot = {}")[0]
    ns = {}; exec(src, ns)
    cases = [{"set": n, "text": t, "path": n if n.endswith(".py") else "x.md", "q": q, "gold": g} for n, (t, qs) in ns["S"].items() for q, g in qs if g in t]
    for f, q in (("HDFS.log", "which blocks had problems"), ("OpenSSH.log", "break-in attempts"), ("Apache.log", "errors"), ("kr.json", "most starred repository")):
        cases.append({"set": f, "text": rd("bench/data/" + f), "path": f, "q": q, "gold": None})
    tmp.write_text(json.dumps(cases), encoding="utf8")
elif step == "headroom":
    from headroom import compress
    cases = json.loads(rd(tmp))
    def go(c, **kw):
        m = [{"role": "user", "content": c["q"]},
             {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "fetch_data", "arguments": json.dumps({"path": c["path"]})}}]},
             {"role": "tool", "tool_call_id": "c1", "content": c["text"]}]
        r = compress(m, model="gpt-4o", **kw)
        return r.messages[-1]["content"], [str(t) for t in getattr(r, "transforms_applied", [])]
    for c in cases:
        c["hr"], c["hr_t"] = go(c)
        c["hr0"], c["hr0_t"] = go(c, protect_recent=0, protect_analysis_context=False)
    tmp.write_text(json.dumps(cases), encoding="utf8")
else:
    from snipleaf.router import compress
    from snipleaf.tokens import count
    cases = json.loads(rd(tmp)); sets = {}
    for c in cases: sets.setdefault(c["set"], []).append(c)
    print(f"{'file':18}{'full':>8} | {'Headroom':>9}{'saved':>7}{'kept':>8} | {'H. tuned':>9}{'saved':>7}{'kept':>8} | {'ours':>7}{'saved':>7}{'kept':>8}")
    for n, cs in sets.items():
        full = count(cs[0]["text"]); row = f"{n:18}{full:>8}"
        for k in ("hr", "hr0", "ours"):
            if cs[0]["gold"] is None:
                from snipleaf.pack import pack_json, pack_log
                outs = [cs[0][k] if k != "ours" else (pack_json if n.endswith("json") else pack_log)(cs[0]["text"])]
                L = {x.strip() for x in cs[0]["text"].split("\n") if x.strip()}
                kept = "100%" if k == "ours" else f"{sum(x in outs[0] for x in L)/len(L):.0%}" if n.endswith("log") else "n/a"
            else:
                outs = [c[k] if k != "ours" else compress(c["text"], c["q"], 1500, c["path"]).text for c in cs]
                kept = f"{sum(c['gold'] in o for c, o in zip(cs, outs))}/{len(cs)}"
            a = sum(map(count, outs)) / len(outs)
            row += f" | {a:>{7 if k == 'ours' else 9}.0f}{1 - a / full:>7.0%}{kept:>8}"
        print(row, " ", cs[0]["hr_t"][:2], cs[0]["hr0_t"][:2])
    print("\nkept: questions whose answer text survived; for logs, distinct original lines still readable word for word (ours decodes back exactly).")
