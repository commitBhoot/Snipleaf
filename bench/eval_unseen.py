"""Held-out check: files and questions not used when choosing the method. Baseline = first N tokens / fixed chunks."""
import http.client, subprocess as sp, sys, re, time
sys.path.insert(0, 'engine'); sys.stdout.reconfigure(encoding='utf8')
from snipleaf.select import select
from snipleaf.tokens import count
rd = lambda p: open(p, encoding='utf8').read()
S = {
 'subprocess.py': (rd(sp.__file__), [
  ("what happens when the timeout expires in run", "process.kill()"),
  ("error when capture_output is combined with stdout", "stdout and stderr arguments may not be used"),
  ("how are arguments quoted for the windows command line", "def list2cmdline"),
  ("which shell binary is used on unix when shell is true", "/bin/sh"),
  ("warning emitted if a child is still running when garbage collected", "is still running"),
  ("return code check raises called process error", "raise CalledProcessError"),
  ("read the comspec environment variable", "ComSpec"),
  ("bufsize must be integer check", "bufsize must be an integer"),
  ("message when process died from a signal", "died with"),
  ("get status and output of a command string", "def getstatusoutput")]),
 'http/client.py': (rd(http.client.__file__), [
  ("limit on number of headers", "_MAXHEADERS = "),
  ("line too long exception", "got more than %d bytes"),
  ("how chunk size is parsed from hex", "int(line, 16)"),
  ("default https port", "HTTPS_PORT = 443"),
  ("reject control characters in url", "URL can't contain control characters"),
  ("tunnel connection failed", "Tunnel connection failed"),
  ("disable nagle algorithm on socket", "TCP_NODELAY"),
  ("server closed connection without response", "Remote end closed connection without"),
  ("non numeric port", "nonnumeric port"),
  ("how content length is determined for the request body", "def _get_content_length")]),
 'headroom README': (rd('bench/data/headroom.md'), [
  ("how much was saved on incident debugging", "57%"),
  ("latency of compression for large inputs", "1.4 ms"),
  ("which component handles json", "SmartCrusher"),
  ("how to undo wrapping an agent", "headroom unwrap"),
  ("score on math benchmark", "GSM8K"),
  ("where do learned corrections get written", "CLAUDE.local.md"),
  ("run without any network", "HEADROOM_OFFLINE"),
  ("command to check health", "headroom doctor")]),
}
tot = {}
for n, (t, qs) in S.items():
    a = count(t); miss = [g for _, g in qs if g not in t]
    if miss: print('skipped, not present:', miss)
    qs = [q for q in qs if q[1] in t]; L = t.split('\n')
    print(f'\n{n}: {a} tokens, {len(qs)} questions')
    for b in (500, 1000, 1500):
        t0 = time.time(); R = [select(t, q, b, n if n.endswith('.py') else 'x.md') for q, _ in qs]; dt = (time.time()-t0)/len(qs)
        sizes = [count(r.text) for r in R]; assert max(sizes) <= b, sizes
        ok = [g in r.text for r, (_, g) in zip(R, qs)]
        cut = t[:int(len(t)*b/a)]; base = sum(g in cut for _, g in qs)
        tot.setdefault(b, []).extend(ok)
        print(f'  budget {b}: kept {sum(ok)}/{len(ok)}  first-{b}-tokens {base}/{len(ok)}  saved {1-sum(sizes)/len(sizes)/a:.0%}  {dt*1000:.0f} ms', '' if all(ok) else 'missed: '+str([q for (q, _), o in zip(qs, ok) if not o]))
print('\nTOTAL', {b: f'{sum(v)}/{len(v)}' for b, v in tot.items()})
