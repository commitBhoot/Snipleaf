import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _env(name, default, cast=str):
    return field(default_factory=lambda: cast(os.environ.get(name) or default))


@dataclass
class Settings:
    api_key: str = _env("ANTHROPIC_API_KEY", "")
    openai_key: str = _env("OPENAI_API_KEY", "")                     # used only when there is no Anthropic key
    redis_url: str = _env("REDIS_URL", "")
    daily_budget_usd: float = _env("DAILY_BUDGET_USD", 1.0, float)   # hard stop on model spend per UTC day
    runs_per_hour: int = _env("RUNS_PER_HOUR", 30, int)              # per visitor
    proxy_hops: int = _env("PROXY_HOPS", 0, int)                     # reverse proxies in front of the app
    max_chars: int = _env("MAX_CHARS", 400_000, int)
    max_model_calls: int = _env("MAX_MODEL_CALLS", 4, int)           # agent step limit
    cache_ttl: int = _env("CACHE_TTL", 3600, int)
    owner_key: str = _env("OWNER_KEY", "")                           # password for /api/people; without it that page is off
    static_dir: Path = _env("STATIC_DIR", ROOT / "web" / "dist", Path)

    @property
    def live(self) -> bool:
        return bool(self.api_key or self.openai_key)
