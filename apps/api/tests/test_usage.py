"""Per-dealer usage and cost (founder, 2026-11-28): counted from our own records, priced only where a rate is known."""

from datetime import UTC, datetime

from ondra_api.config import Settings
from ondra_api.db import current_tenant, tenant_session
from ondra_api.services import usage
from ondra_core.models import AiUsage, Call, Contact, Conversation, Message
from sqlalchemy import select, text

from .conftest import login


def test_sms_segments_follow_carrier_rules():
    assert usage.sms_segments("x" * 160) == 1 and usage.sms_segments("x" * 161) == 2 and usage.sms_segments("x" * 306) == 2
    assert usage.sms_segments("x" * 307) == 3
    assert usage.sms_segments("Thanks 🙂") == 1 and usage.sms_segments("🙂" + "x" * 70) == 2  # an emoji makes it UCS-2
    assert usage.sms_segments("{" * 80) == 1 and usage.sms_segments("{" * 81) == 2  # two slots each


def test_claude_prices_and_unknown_models():
    # Sonnet 5.5: $2 in, $10 out, $0.10 cache read, $2.50 cache write per million.
    assert abs(usage.claude_cost("claude-sonnet-5-5", 1_000_000, 100_000, 2_000_000, 0) - (2 + 1 + 0.2)) < 1e-9
    assert abs(usage.claude_cost("claude-haiku-5-5-20261101", 1_000_000, 1_000_000) - 0.60) < 1e-9
    assert usage.claude_cost("some-other-model", 10, 10) is None  # never guessed


async def test_model_calls_are_charged_to_the_dealership_doing_the_work(database):
    t = database["a"]
    current_tenant.set(t)
    await usage.record("reply", "claude-sonnet-5-5", {"input_tokens": 1200, "output_tokens": 90, "cache_read_input_tokens": 4000})
    current_tenant.set(None)
    await usage.record("reply", "claude-sonnet-5-5", {"input_tokens": 1})  # outside any dealership's work: skipped
    async with tenant_session(t) as db:
        rows = (await db.execute(select(AiUsage).where(AiUsage.input_tokens == 1200))).scalars().all()
        assert len(rows) == 1 and rows[0].cache_read_tokens == 4000
        await db.execute(text("DELETE FROM ai_usage"))
    async with tenant_session(database["b"]) as db:  # the other dealership sees none of it
        assert (await db.execute(select(AiUsage))).scalars().all() == []


async def test_a_month_adds_up_and_unpriced_items_are_named(client, database):
    t = database["a"]
    month = "2031-03"  # a month no other test writes to
    when = datetime(2031, 3, 10, 15, tzinfo=UTC)
    async with tenant_session(t) as db:
        c = Contact(display_name="Usage Test", preferred_channel="sms")
        db.add(c)
        await db.flush()
        conv = Conversation(contact_id=c.id, channel="sms", ai_mode="auto")
        db.add(conv)
        await db.flush()
        db.add_all([
            Message(conversation_id=conv.id, direction="inbound", author_type="customer", status="received", body="hi", created_at=when),
            Message(conversation_id=conv.id, direction="outbound", author_type="ai", status="sent", body="x" * 200, created_at=when),
            Message(conversation_id=conv.id, direction="outbound", author_type="ai", status="queued", body="draft", is_draft=True, created_at=when),
            Call(direction="inbound", contact_id=c.id, started_at=when, duration_s=180, handled_by="ai",
                 metrics={"summary": {}, "usage": [{"kind": "llm", "model": "claude-haiku-5-5", "input_tokens": 50_000, "output_tokens": 2_000},
                                                   {"kind": "tts", "model": "sonic-3", "characters_count": 1500},
                                                   {"kind": "stt", "model": "nova-3", "audio_duration": 120.0}]}),
            AiUsage(purpose="reply", model="claude-sonnet-5-5", input_tokens=1_000_000, output_tokens=0, created_at=when),
        ])
        cid = c.id
    try:
        rates = Settings(cost_phone_minute=0.01, cost_sms_segment=0.01)
        async with tenant_session(t) as db:
            r = await usage.monthly(db, month, rates)
        lines = {x["what"].split(" (")[0]: x for x in r["lines"]}
        assert lines["Phone line"]["quantity"] == 3 and lines["Phone line"]["cost"] == 0.03
        assert lines["Texts"]["quantity"] == 3  # "hi" is 1 segment, 200 characters are 2; the draft isn't counted
        assert lines["Ondra on the line"]["cost"] is None and "Ondra on the line (LiveKit agent)" in r["unpriced"]
        assert lines["Ondra's voice sonic-3"]["quantity"] == 1500
        assert abs(r["estimated_cost"] - (0.03 + 0.03 + 0.005 + 0.001 + 2.0)) < 0.01  # phone, texts, voice model, reply model
        # Admins only, through the API.
        assert (await client.get(f"/settings/usage?month={month}", headers=await login(client, "daniel@prestigemotors.example"))).status_code == 403
        owner = await login(client, "owner@prestigemotors.example")
        assert (await client.get(f"/settings/usage?month={month}", headers=owner)).json()["month"] == month
        assert (await client.get("/settings/usage?month=March", headers=owner)).status_code == 422
    finally:
        async with tenant_session(t) as db:
            await db.execute(text("DELETE FROM calls WHERE contact_id = :c"), {"c": cid})
            await db.execute(text("DELETE FROM contacts WHERE id = :c"), {"c": cid})
            await db.execute(text("DELETE FROM ai_usage WHERE created_at >= '2031-03-01'"))
