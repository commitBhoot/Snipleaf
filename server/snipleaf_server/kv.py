"""The few Redis operations the app needs, with an in-memory stand-in for local use without Redis."""
import threading
import time


class MemoryKV:
    kind = "memory"

    def __init__(self):
        self._d, self._lock = {}, threading.Lock()

    def _get(self, k):
        v = self._d.get(k)
        if v and v[1] and v[1] < time.time():
            del self._d[k]
            return None
        return v

    def get(self, k):
        with self._lock:
            v = self._get(k)
            return v[0] if v else None

    def setex(self, k, ttl, value):
        with self._lock:
            if len(self._d) > 5000:  # drop expired entries so a long-running process does not grow forever
                now = time.time()
                self._d = {a: b for a, b in self._d.items() if not b[1] or b[1] > now}
            self._d[k] = (value, time.time() + ttl)

    def add(self, k, amount, ttl):
        """Atomic add; the expiry is set when the key is created."""
        with self._lock:
            v = self._get(k)
            new = (v[0] if v else 0.0) + amount
            self._d[k] = (new, v[1] if v else time.time() + ttl)
            return new

    def hadd(self, k, values):
        with self._lock:
            h = self._d.setdefault(k, ({}, None))[0]
            for f, n in values.items():
                h[f] = h.get(f, 0.0) + n

    def hall(self, k):
        with self._lock:
            return dict(self._d.get(k, ({}, None))[0])

    def push(self, k, value, keep):
        with self._lock:
            items = self._d.setdefault(k, ([], None))[0]
            items.insert(0, value)
            del items[keep:]

    def items(self, k, n):
        with self._lock:
            return list(self._d.get(k, ([], None))[0][:n])

    def ping(self):
        return True


class RedisKV:
    kind = "redis"

    def __init__(self, client):
        self.r = client

    def get(self, k):
        return self.r.get(k)

    def setex(self, k, ttl, value):
        self.r.setex(k, ttl, value)

    def add(self, k, amount, ttl):
        with self.r.pipeline(transaction=True) as p:
            p.set(k, 0, ex=ttl, nx=True)
            p.incrbyfloat(k, amount)
            return float(p.execute()[1])

    def hadd(self, k, values):
        with self.r.pipeline(transaction=True) as p:
            for f, n in values.items():
                p.hincrbyfloat(k, f, n)
            p.execute()

    def hall(self, k):
        return {f: float(n) for f, n in self.r.hgetall(k).items()}

    def push(self, k, value, keep):
        with self.r.pipeline(transaction=True) as p:
            p.lpush(k, value)
            p.ltrim(k, 0, keep - 1)
            p.execute()

    def items(self, k, n):
        return self.r.lrange(k, 0, n - 1)

    def ping(self):
        return bool(self.r.ping())


def connect(url):
    if not url:
        return MemoryKV()
    import redis
    return RedisKV(redis.Redis.from_url(url, decode_responses=True, socket_timeout=5, socket_connect_timeout=5))
