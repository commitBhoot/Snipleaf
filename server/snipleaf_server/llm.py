"""Model access (Claude, or OpenAI when only that key is set): model choice, prices, and one call with a spending reservation."""
import re
from datetime import datetime, timezone

import json
from types import SimpleNamespace

import anthropic
import openai

HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-6"
# USD per million tokens: input, cache write (5 min), cache read, output.
# https://platform.claude.com/docs/en/about-claude/pricing, checked 2026-12-24. Haiku price is for prompts <= 100K tokens.
PRICES = {HAIKU: (0.10, 0.125, 0.01, 0.50), OPUS: (4.0, 5.0, 0.20, 20.0)}
HAIKU_LONG = tuple(5 * p for p in PRICES[HAIKU])  # prompts over 100K tokens
LUNA, SOL = "gpt-6-luna", "gpt-6.2-sol"
# https://developers.openai.com/api/docs/pricing, checked 2026-12-24
PRICES |= {LUNA: (0.10, 0.125, 0.01, 0.50), SOL: (2.0, 2.5, 0.10, 10.0)}
OTHER = (10.0, 12.5, 1.0, 50.0)  # a fallback model we have no price for: assume the dearest listed
MAX_OUTPUT = 4000
HARD = re.compile(r"\b(why|how(?! (?:many|much|long|often)\b)|compare|explain|analy[sz]e|design|debug|review|risk|trade-?offs?|root cause|recommend)\b", re.I)


class BudgetExceeded(Exception):
    pass


def choose_model(choice, question, tokens, models=(HAIKU, OPUS)):
    """-> (model, reason) from (small, large). Plain rules: a router model would spend tokens to save tokens."""
    small, large = models
    if choice in ("small", "haiku"):
        return small, "you chose the small model"
    if choice in ("large", "opus"):
        return large, "you chose the large model"
    if HARD.search(question):
        return large, "the question needs reasoning"
    if tokens > 4000:
        return large, "a lot of context to weigh"
    return small, "a simple lookup"


def rates(model, prompt_tokens):
    if model.startswith(HAIKU):
        return HAIKU_LONG if prompt_tokens > 100_000 else PRICES[HAIKU]
    for name in (OPUS, LUNA, SOL):
        if model.startswith(name):
            return PRICES[name] if name == OPUS or prompt_tokens <= 272_000 else tuple(2 * p for p in PRICES[name])
    return OTHER


def input_cost(tokens, model):
    return tokens * rates(model, tokens)[0] / 1e6


def usage_cost(usage, model):
    """USD. With a fallback, `iterations` lists every attempt, including the declined one."""
    if attempts := getattr(usage, "iterations", None):
        return sum(_cost(a, getattr(a, "model", None) or model) for a in attempts)
    return _cost(usage, model)


def _cost(usage, model):
    p = rates(model, usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0))
    return (usage.input_tokens * p[0] + (usage.cache_creation_input_tokens or 0) * p[1]
            + (usage.cache_read_input_tokens or 0) * p[2] + usage.output_tokens * p[3]) / 1e6


class Claude:
    models = (HAIKU, OPUS)

    def __init__(self, settings, kv, client=None):
        self.s, self.kv = settings, kv
        self.client = client or anthropic.Anthropic(api_key=settings.api_key, timeout=90, max_retries=0)

    @staticmethod
    def day_key():
        return "spend:" + datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def spent_today(self):
        return float(self.kv.get(self.day_key()) or 0)

    def call(self, model, system, messages, tools, prompt_tokens, final=False):
        """Reserve the worst case first, so parallel requests cannot run past the daily limit together."""
        worst = prompt_tokens * 1.5 + 2000
        p, key = rates(model, worst), self.day_key()
        reserve = (worst * p[1] + MAX_OUTPUT * p[3]) / 1e6
        if self.kv.add(key, reserve, 172800) > self.s.daily_budget_usd:
            self.kv.add(key, -reserve, 172800)
            raise BudgetExceeded("Today's model budget is used up. Compression still works; answers return tomorrow (UTC).")
        cost = reserve  # if the outcome is unknown (a timeout, say), keep the full reservation as spent
        try:
            r = self.send(model, system, messages, tools, final)
            cost = usage_cost(r.usage, r.model)
            return r, cost
        except (anthropic.APIStatusError, openai.APIStatusError):
            cost = 0.0  # rejected requests are not billed
            raise
        except (anthropic.APITimeoutError, openai.APITimeoutError):
            raise  # it may have run, and been billed
        except (anthropic.APIConnectionError, openai.APIConnectionError):
            cost = 0.0  # never reached the provider
            raise
        finally:
            self.kv.add(key, cost - reserve, 172800)

    def send(self, model, system, messages, tools, final):
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if model == OPUS else {}
        return self.client.beta.messages.create(
            model=model, max_tokens=MAX_OUTPUT, system=system, messages=messages, tools=tools,
            tool_choice={"type": "none" if final else "auto"}, cache_control={"type": "ephemeral"},
            output_config={"effort": "medium" if model == OPUS else "low"}, **extra)


class OpenAI(Claude):
    """The same interface over OpenAI's Responses API. Conversations keep the Messages API shape the graph uses."""
    models = (LUNA, SOL)

    def __init__(self, settings, kv, client=None):
        super().__init__(settings, kv, client or openai.OpenAI(api_key=settings.openai_key, timeout=90, max_retries=0))

    def send(self, model, system, messages, tools, final):
        items = []
        for m in messages:
            if isinstance(m["content"], str):
                items.append({"role": m["role"], "content": m["content"]})
            elif m["role"] == "assistant":
                items += [i for b in m["content"] if b.type == "openai" for i in b.items]
            else:
                items += [{"type": "function_call_output", "call_id": r["tool_use_id"], "output": r["content"]}
                          for r in m["content"]]
        r = self.client.responses.create(
            model=model, instructions=system, input=items, max_output_tokens=MAX_OUTPUT, store=False,
            include=["reasoning.encrypted_content"], reasoning={"effort": "medium" if model == SOL else "low"},
            tools=[{"type": "function", "name": t["name"], "description": t["description"],
                    "parameters": t["input_schema"], "strict": False} for t in tools],
            tool_choice="none" if final else "auto")
        blocks = [SimpleNamespace(type="openai", items=[i.model_dump(exclude_none=True) for i in r.output])]
        if r.output_text:
            blocks.append(SimpleNamespace(type="text", text=r.output_text))
        for i in r.output:
            if i.type == "function_call":
                try:
                    args = json.loads(i.arguments)
                except ValueError:
                    args = {}
                blocks.append(SimpleNamespace(type="tool_use", id=i.call_id, name=i.name, input=args))
        stop = ("tool_use" if blocks[-1].type == "tool_use" else
                "max_tokens" if r.status == "incomplete" else "end_turn")
        cached = r.usage.input_tokens_details.cached_tokens or 0
        usage = SimpleNamespace(input_tokens=0, cache_creation_input_tokens=r.usage.input_tokens - cached,  # dearest case
                                cache_read_input_tokens=cached, output_tokens=r.usage.output_tokens)
        return SimpleNamespace(content=blocks, stop_reason=stop, model=r.model, usage=usage)
