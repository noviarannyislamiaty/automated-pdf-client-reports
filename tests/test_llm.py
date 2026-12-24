from types import SimpleNamespace

import pytest

from client_reports.llm import (DEFAULT_MODEL, ClaudeSummaryWriter, build_facts,
                                numbers_are_grounded)
from client_reports.narrative import build_narrative

from conftest import two_month


class MockMessages:
    def __init__(self, text=None, exc=None, stop_reason="end_turn"):
        self.text, self.exc, self.stop_reason = text, exc, stop_reason
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        content = [SimpleNamespace(type="text", text=self.text)] if self.text else []
        return SimpleNamespace(content=content, stop_reason=self.stop_reason)


def mock_client(**kw):
    return SimpleNamespace(messages=MockMessages(**kw))


@pytest.fixture
def narrative():
    v = {"impressions": 100_000, "clicks": 5_000, "sessions": 5_000, "conversions": 100,
         "revenue": 10_000.0, "ad_spend": 4_000.0}
    return build_narrative(two_month(v, {**v, "revenue": 11_500.0}))


def test_grounding_check():
    facts = "Revenue grew 15.0% to $11,500 from 100 conversions."
    assert numbers_are_grounded("Revenue rose 15.0% to $11,500.", facts)
    assert not numbers_are_grounded("Revenue rose 18% to $11,500.", facts)
    assert numbers_are_grounded("A strong month overall.", facts)


def test_grounded_reply_replaces_summary(narrative):
    client = mock_client(text="A strong November: revenue grew 15.0% to $11,500.")
    out = ClaudeSummaryWriter(client=client).rewrite(narrative, "Testwood", "November 2026")
    assert out.source == "llm" and out.summary.startswith("A strong November")
    assert out.meta["llm_status"] == "ok"
    assert out.insights == narrative.insights          # insights stay rule-based
    call = client.messages.calls[0]
    assert call["model"] == DEFAULT_MODEL
    assert "Revenue grew 15.0%" in call["messages"][0]["content"]


def test_ungrounded_reply_is_rejected(narrative):
    client = mock_client(text="Revenue exploded by 250% this month.")
    out = ClaudeSummaryWriter(client=client).rewrite(narrative, "Testwood", "November 2026")
    assert out.source == "rules" and out.summary == narrative.summary
    assert out.meta["llm_status"] == "rejected_ungrounded_numbers"


def test_api_error_falls_back(narrative):
    client = mock_client(exc=RuntimeError("network down"))
    out = ClaudeSummaryWriter(client=client).rewrite(narrative, "Testwood", "November 2026")
    assert out.summary == narrative.summary and out.meta["llm_status"].startswith("error")


def test_refusal_and_empty_fall_back(narrative):
    for client in (mock_client(text="anything", stop_reason="refusal"), mock_client(text="")):
        out = ClaudeSummaryWriter(client=client).rewrite(narrative, "T", "November 2026")
        assert out.source == "rules" and out.meta["llm_status"] == "empty_or_refused"


def test_from_env_without_key_returns_none(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ClaudeSummaryWriter.from_env() is None


def test_facts_contain_every_insight(narrative):
    facts = build_facts(narrative, "Testwood", "November 2026")
    for ins in narrative.insights:
        assert ins.text in facts
