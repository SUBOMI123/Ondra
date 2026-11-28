"""What each dealership uses and roughly what it costs us, by month (founder, 2026-11-28: price from real costs).

Counted exactly, from our own records:
- phone: calls and minutes (calls.duration_s), and the minutes Ondra itself was on the line;
- voice AI: the language model's tokens, the voice's characters and the transcription's seconds, from LiveKit's
  per-call usage (calls.metrics.usage, recorded by apps/voice when a call ends);
- texts: messages in and out per channel, and SMS segments (what carriers bill), from the messages table;
- language model for everything else: tokens per purpose and model (ai_usage, recorded on every call).

Turned into money with rates. Claude's are from Anthropic's price list (checked 2026-11-28 against the Claude API
reference bundled with Claude Code); every other rate is a setting the founder copies from that vendor's bill, and a
cost with no rate is reported as "rate not set" rather than guessed. Estimates, not invoices.

    uv run python -m ondra_api.services.usage --month 2026-11     # every dealership, as a table
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from ondra_core.models import AiUsage
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ondra_api.config import Settings, get_settings
from ondra_api.db import current_tenant, tenant_session

log = logging.getLogger("ondra.usage")

# US dollars per million tokens: input, output, cache read, cache write (5-minute). Matched by model-id prefix.
# Source: the Claude API reference (models.md, model-migration.md), checked 2026-11-28. Haiku 5.5's rate is for
# prompts of 100K tokens or fewer, which every Ondra prompt is.
CLAUDE_PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


def claude_cost(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float | None:
    for prefix, (i, o, r, w) in CLAUDE_PRICES.items():
        if model.startswith(prefix):
            return (input_tokens * i + output_tokens * o + cache_read * r + cache_write * w) / 1_000_000
    return None  # a model we have no price for: shown as such, never guessed


# --- recording ----------------------------------------------------------------------------------------------------

async def record(purpose: str, model: str, usage: dict) -> None:
    """The sink for every language-model call (ondra_core.agent.llm.usage_sink), charged to the dealership whose
    work it was. Calls made outside any dealership's work (none today) aren't recorded."""
    tenant = current_tenant.get()
    if tenant is None:
        log.info("model call outside a dealership's work, not recorded (%s, %s)", purpose, model)
        return
    async with tenant_session(tenant) as db:
        db.add(AiUsage(purpose=purpose[:30], model=model[:80], input_tokens=int(usage.get("input_tokens") or 0),
                       output_tokens=int(usage.get("output_tokens") or 0),
                       cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
                       cache_write_tokens=int(usage.get("cache_creation_input_tokens") or 0)))


def install() -> None:
    """Called once at startup by the API, the job worker and the voice worker."""
    from ondra_core.agent import llm

    llm.usage_sink = record


# --- counting ------------------------------------------------------------------------------------------------------

_GSM = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿"
           "abcdefghijklmnopqrstuvwxyzäöñüà^{}\\[~]|€")


def sms_segments(body: str) -> int:
    """How many SMS segments a carrier bills for this text: 160 GSM-7 characters in one, 153 each when split; any
    other character (an emoji, a curly quote) makes it UCS-2: 70, then 67."""
    body = body or ""
    if all(c in _GSM for c in body):
        n = len(body) + sum(1 for c in body if c in "^{}\\[~]|€")  # these take two GSM-7 slots
        return 1 if n <= 160 else math.ceil(n / 153)
    return 1 if len(body) <= 70 else math.ceil(len(body) / 67)


def month_bounds(month: str) -> tuple[datetime, datetime]:
    y, m = (int(x) for x in month.split("-"))
    start = datetime(y, m, 1, tzinfo=UTC)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
    return start, end


@dataclass
class Line:
    what: str
    quantity: float
    unit: str
    cost: float | None  # None: no rate set for it yet

    def out(self) -> dict:
        return {"what": self.what, "quantity": round(self.quantity, 2), "unit": self.unit,
                "cost": round(self.cost, 2) if self.cost is not None else None}


def _priced(qty: float, rate: float | None) -> float | None:
    return qty * rate if rate is not None else None


async def monthly(db: AsyncSession, month: str, s: Settings | None = None) -> dict:
    """One dealership's month (the session's tenant), as quantities and estimated costs."""
    s = s or get_settings()
    start, end = month_bounds(month)
    p = {"a": start, "b": end}

    calls = (await db.execute(text("""
        SELECT count(*) AS calls, coalesce(sum(duration_s), 0) AS secs,
               coalesce(sum(duration_s) FILTER (WHERE handled_by IN ('ai', 'staff') AND metrics ? 'summary'), 0) AS ai_secs
        FROM calls WHERE coalesce(started_at, created_at) >= :a AND coalesce(started_at, created_at) < :b"""), p)).one()
    voice = (await db.execute(text("""
        SELECT u->>'kind' AS kind, u->>'model' AS model,
               sum(coalesce((u->>'input_tokens')::bigint, 0)) AS input_tokens,
               sum(coalesce((u->>'input_cached_tokens')::bigint, 0)) AS cached_tokens,
               sum(coalesce((u->>'input_cache_creation_tokens')::bigint, 0)) AS cache_write_tokens,
               sum(coalesce((u->>'output_tokens')::bigint, 0)) AS output_tokens,
               sum(coalesce((u->>'characters_count')::bigint, 0)) AS chars,
               sum(coalesce((u->>'audio_duration')::float, 0)) AS audio_secs
        FROM calls, jsonb_array_elements(coalesce(metrics->'usage', '[]'::jsonb)) u
        WHERE coalesce(started_at, created_at) >= :a AND coalesce(started_at, created_at) < :b
        GROUP BY 1, 2"""), p)).all()
    texts = (await db.execute(text("""
        SELECT c.channel, m.direction, m.body FROM messages m JOIN conversations c ON c.id = m.conversation_id
        WHERE m.created_at >= :a AND m.created_at < :b AND c.channel IN ('sms', 'whatsapp', 'email')
          AND NOT m.is_draft AND m.status <> 'failed'"""), p)).all()
    models = (await db.execute(
        select(AiUsage.purpose, AiUsage.model, func.sum(AiUsage.input_tokens), func.sum(AiUsage.output_tokens),
               func.sum(AiUsage.cache_read_tokens), func.sum(AiUsage.cache_write_tokens), func.count())
        .where(AiUsage.created_at >= start, AiUsage.created_at < end).group_by(AiUsage.purpose, AiUsage.model)
    )).all()

    lines: list[Line] = []
    minutes, ai_minutes = float(calls.secs) / 60, float(calls.ai_secs) / 60
    lines.append(Line(f"Phone line ({calls.calls} calls)", minutes, "minutes", _priced(minutes, s.cost_phone_minute)))
    lines.append(Line("Ondra on the line (LiveKit agent)", ai_minutes, "minutes", _priced(ai_minutes, s.cost_voice_agent_minute)))
    for row in voice:
        # Postgres sums arrive as Decimal: make them plain numbers before any arithmetic.
        v = argparse.Namespace(kind=row.kind, model=row.model or "", **{k: int(getattr(row, k) or 0) for k in (
            "input_tokens", "cached_tokens", "cache_write_tokens", "output_tokens", "chars")},
            audio_secs=float(row.audio_secs or 0))
        if v.kind == "llm":
            lines.append(Line(f"Voice model {v.model}", v.input_tokens + v.output_tokens, "tokens",
                              # TODO(verify): whether LiveKit's input_tokens includes the cached tokens (assumed so).
                              claude_cost(v.model or "", max(0, v.input_tokens - v.cached_tokens - v.cache_write_tokens),
                                          v.output_tokens, v.cached_tokens, v.cache_write_tokens)))
        elif v.kind == "tts":
            lines.append(Line(f"Ondra's voice {v.model}", v.chars, "characters",
                              _priced(v.chars / 1000, s.cost_voice_per_1k_chars)))
        elif v.kind == "stt":
            lines.append(Line(f"Transcription {v.model}", v.audio_secs / 60, "minutes",
                              _priced(v.audio_secs / 60, s.cost_transcription_minute)))
    for channel, label in (("sms", "Texts"), ("whatsapp", "WhatsApp messages"), ("email", "Emails")):
        rows = [t for t in texts if t.channel == channel]
        if channel == "sms":
            segs = sum(sms_segments(t.body or "") for t in rows)
            lines.append(Line(f"Texts ({len(rows)} in and out)", segs, "segments", _priced(segs, s.cost_sms_segment)))
        else:
            lines.append(Line(label, len(rows), "messages",
                              _priced(len(rows), s.cost_whatsapp_message if channel == "whatsapp" else s.cost_email)))
    for purpose, model, *nums in models:
        i, o, r, w, n = (int(x or 0) for x in nums)
        # Anthropic reports input_tokens without the cached parts, so they're priced separately.
        lines.append(Line(f"Model for {purpose.replace('_', ' ')} ({model}, {n} calls)", i + o + r + w, "tokens",
                          claude_cost(model, i, o, r, w)))
    known = [x.cost for x in lines if x.cost is not None]
    return {"month": month, "lines": [x.out() for x in lines], "estimated_cost": round(sum(known), 2),
            "unpriced": [x.what for x in lines if x.cost is None and x.quantity]}


# --- the founder's report -------------------------------------------------------------------------------------------

async def _all(month: str) -> list[tuple[str, dict]]:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    owner = create_async_engine(get_settings().migrations_database_url)
    async with async_sessionmaker(owner)() as db:
        tenants = (await db.execute(text("SELECT id, name FROM tenants ORDER BY name"))).all()
    await owner.dispose()
    out = []
    for tid, name in tenants:
        async with tenant_session(uuid.UUID(str(tid))) as db:
            out.append((name, await monthly(db, month)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Usage and estimated cost per dealership for one month.")
    ap.add_argument("--month", default=date.today().strftime("%Y-%m"), help="YYYY-MM (default: this month)")
    a = ap.parse_args()
    for name, r in asyncio.run(_all(a.month)):
        print(f"\n{name}: {r['month']}, estimated ${r['estimated_cost']:,.2f}")
        for x in r["lines"]:
            cost = f"${x['cost']:,.2f}" if x["cost"] is not None else "rate not set"
            print(f"  {x['what']:<62} {x['quantity']:>12,.2f} {x['unit']:<10} {cost}")
        if r["unpriced"]:
            print("  Not in the estimate (set the rate): " + "; ".join(r["unpriced"]))


if __name__ == "__main__":
    main()
