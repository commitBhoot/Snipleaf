"""Runs the text processing in one separate process that is killed if a document takes too long.

Python holds one lock per process, so a slow document handled in the web process would freeze every other visitor.
"""
import multiprocessing as mp
import threading

TIMEOUT = 20


class TooSlow(Exception):
    pass


def _compress(text, question, budget, name):
    from snipleaf.router import compress, kept_map
    r = compress(text, question, budget, name)
    return r, kept_map(r.text, r.method, text.count("\n") + 1)


def _loop(conn):
    from .graph import run_tool
    from .guard import clean_input
    jobs = {"clean": clean_input, "compress": _compress, "tool": run_tool}
    while True:
        try:
            name, args = conn.recv()
        except (EOFError, KeyboardInterrupt):
            return
        try:
            conn.send((True, jobs[name](*args)))
        except Exception as e:
            conn.send((False, type(e).__name__))


class Worker:
    def __init__(self):
        self.lock, self.process, self.conn = threading.Lock(), None, None

    def _start(self):
        ctx = mp.get_context("spawn")
        self.conn, theirs = ctx.Pipe()
        self.process = ctx.Process(target=_loop, args=(theirs,), daemon=True)
        self.process.start()
        theirs.close()

    def _stop(self):
        self.process.kill()
        self.process.join()
        self.conn.close()
        self.process = None

    def call(self, name, *args, timeout=TIMEOUT):
        with self.lock:
            if self.process is None or not self.process.is_alive():
                self._start()
            try:
                self.conn.send((name, args))
                if not self.conn.poll(timeout):
                    raise TimeoutError
                ok, out = self.conn.recv()
            except (TimeoutError, EOFError, OSError):  # too slow, or it died (out of memory, say)
                self._stop()
                raise TooSlow from None
        if not ok:
            raise RuntimeError(f"{name} failed: {out}")
        return out


worker = Worker()
