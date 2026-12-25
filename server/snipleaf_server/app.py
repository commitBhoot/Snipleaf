"""HTTP API, and the built React app."""
import json
import logging
import threading
import time
from pathlib import Path

import anthropic
import anyio
import openai
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal

from .graph import build_graph, summary
from .kv import connect
from .llm import BudgetExceeded, Claude, OpenAI
from .people import routes
from .settings import Settings
from .work import TooSlow

log = logging.getLogger("snipleaf")
SAMPLES = [
    {"id": "incident.log", "label": "Server log", "question": "Why did checkout start failing?"},
    {"id": "services.json", "label": "JSON", "question": "Which services run a single replica, and who owns them?"},
    {"id": "select.py", "label": "Python code", "question": "How does the selection stay within the token budget?"},
]
SAMPLE_DIR = Path(__file__).resolve().parents[1] / "samples"
MAX_PARALLEL = 6


class EventStream(StreamingResponse):
    """Closes its generator when the visitor leaves, which frees the run's slot at once."""
    def __init__(self, events):
        super().__init__(events, media_type="text/event-stream",
                         headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        self.events = events

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.events.close()


class RunRequest(BaseModel):
    text: str = Field(min_length=1)
    name: str = Field(default="pasted.txt", max_length=120, pattern=r"^[\w .()\-]+$")
    question: str = Field(min_length=1, max_length=1000)
    budget: int = Field(default=1500, ge=200, le=8000)
    choice: Literal["auto", "small", "large", "haiku", "opus"] = "auto"
    personal: bool = True


def create_app(settings=None, kv=None, client=None):
    s = settings or Settings()
    kv = kv or connect(s.redis_url)
    claude = (Claude if s.api_key or client else OpenAI)(s, kv, client) if s.live or client else None
    graph = build_graph(s, kv, claude)
    health_threads = anyio.CapacityLimiter(2)
    slots = threading.BoundedSemaphore(MAX_PARALLEL)
    app = FastAPI(title="Snipleaf", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    @app.middleware("http")
    async def limits_and_headers(request: Request, call_next):
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdigit():
                return JSONResponse({"detail": "Content-Length is required."}, 411)
            if int(size) > s.max_chars * 6 + 10_000:
                return JSONResponse({"detail": "That document is too large."}, 413)
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/api/docs"):
            r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' blob:; "
                                                    "worker-src 'self' blob:; connect-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                                                    "img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'")
        return r

    def visitor(request):
        if s.proxy_hops:  # only the entries added by our own proxies can be trusted: count from the right
            chain = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
            if len(chain) >= s.proxy_hops:
                return chain[-s.proxy_hops]
        return request.client.host if request.client else "unknown"

    app.include_router(routes(s, kv, visitor))

    @app.get("/api/health")
    async def health():  # has its own threads, so waiting runs cannot starve it
        try:
            ok = await anyio.to_thread.run_sync(kv.ping, limiter=health_threads)
        except Exception:
            ok = False
        body = {"ok": ok, "mode": "live" if claude else "demo", "store": kv.kind}
        return JSONResponse(body, 200 if ok else 503)

    @app.get("/api/samples")
    def samples():
        return [{**x, "text": (SAMPLE_DIR / x["id"]).read_text(encoding="utf-8")} for x in SAMPLES]

    @app.get("/api/stats")
    def stats():
        out = {"totals": kv.hall("totals"), "methods": kv.hall("methods"),
               "recent": [json.loads(x) for x in kv.items("recent", 12)]}
        if claude:
            out["budget"] = {"spent": max(0.0, claude.spent_today()), "limit": s.daily_budget_usd}
        return out

    def record(r, ms):
        # Figures only. Documents, questions and answers are never written to the shared history.
        kv.hadd("totals", {"runs": 1, "before": r["before"], "after": r["after"], "cost": r["cost"],
                           "cached": int(r["cached"])})
        kv.hadd("methods", {"cache" if r["cached"] else r["method"]: 1})
        kv.push("recent", json.dumps({"at": int(time.time()), "method": "cache" if r["cached"] else r["method"],
                                      "before": r["before"], "after": r["after"], "ms": ms}), 50)

    @app.post("/api/run")
    def run(body: RunRequest, request: Request):
        if len(body.text) > s.max_chars:
            raise HTTPException(413, f"That document is too long. The limit is {s.max_chars:,} characters.")
        if not body.text.strip() or not body.question.strip():
            raise HTTPException(422, "Add a document and a question.")
        hour = int(time.time() // 3600)
        if kv.add(f"rate:{visitor(request)}:{hour}", 1, 3600) > s.runs_per_hour:
            raise HTTPException(429, "You've reached this hour's limit. Try again later.")

        def events():
            send = lambda kind, data: f"event: {kind}\ndata: {json.dumps(data)}\n\n"
            if not slots.acquire(blocking=False):
                yield send("problem", {"message": "The server is busy. Try again in a moment."})
                return
            try:
                state = body.model_dump()
                start = last = time.perf_counter()
                for step in graph.stream(state, {"recursion_limit": 30}, stream_mode="updates"):
                    for node, update in step.items():
                        now = time.perf_counter()
                        state.update(update)
                        yield send("step", {"node": node, "note": update.get("note"), "ms": round((now - last) * 1000)})
                        last = now
                result = summary(state)
                record(result, round((time.perf_counter() - start) * 1000))
                yield send("result", result)
            except BudgetExceeded as e:
                yield send("problem", {"message": str(e)})
            except TooSlow:
                yield send("problem", {"message": "That document takes too long to process. Try a smaller part of it."})
            except (anthropic.InternalServerError, openai.InternalServerError):
                yield send("problem", {"message": "The AI model is busy right now. Try again in a minute."})
            except (anthropic.RateLimitError, openai.RateLimitError):
                yield send("problem", {"message": "The AI provider is rate-limiting this app. Try again later."})
            except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                    openai.AuthenticationError, openai.PermissionDeniedError):
                log.error("the API key was rejected")
                yield send("problem", {"message": "The server's API key was rejected. Its owner needs to check it."})
            except (anthropic.APIConnectionError, openai.APIConnectionError):
                yield send("problem", {"message": "Couldn't reach the AI model. Try again."})
            except Exception as e:
                log.error("run failed: %s", type(e).__name__, exc_info=True)
                yield send("problem", {"message": "Something went wrong on the server. Try again."})
            finally:
                slots.release()

        return EventStream(events())

    if s.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=s.static_dir, html=True))
    else:
        @app.get("/", include_in_schema=False)
        def home():
            return RedirectResponse("/api/docs")
    return app
