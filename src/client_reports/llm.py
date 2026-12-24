"""Optional LLM adapter that rewrites the executive summary with Claude.

Design rules:
* Off by default. Used only when ANTHROPIC_API_KEY is set (or a client is
  injected, which is how the tests exercise it with a mock).
* The model never computes numbers. It receives the rule-based facts and may
  only rephrase them. A guardrail rejects any reply that contains a number
  not present in the facts, and the rule-based summary is kept instead.
* Any error, refusal or empty reply falls back to the rule-based text.
"""
from __future__ import annotations

import os
import re
from dataclasses import replace

from .narrative import Narrative

DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = (
    "You write short executive summaries for monthly marketing performance reports "
    "sent by a digital agency to its clients. Rephrase only the facts you are given, "
    "in plain English, in at most 90 words and one paragraph. Do not add numbers, "
    "dates or claims that are not in the facts. No headings, no bullet points."
)

_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUM_RE.findall(text)}


def numbers_are_grounded(candidate: str, facts: str) -> bool:
    """True if every number in `candidate` also appears in `facts`."""
    return _numbers(candidate) <= _numbers(facts)


def build_facts(narrative: Narrative, client_name: str, month_label: str) -> str:
    lines = [f"Client: {client_name}", f"Reporting month: {month_label}",
             f"Summary: {narrative.summary}"]
    lines += [f"- {i.text}" for i in narrative.insights]
    return "\n".join(lines)


class ClaudeSummaryWriter:
    def __init__(self, client=None, model: str = DEFAULT_MODEL, max_tokens: int = 1024):
        self._client = client
        self.model = model
        self.max_tokens = max_tokens

    @classmethod
    def from_env(cls) -> "ClaudeSummaryWriter | None":
        """Return a writer only if ANTHROPIC_API_KEY is set and the SDK imports."""
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return None
        try:
            import anthropic  # type: ignore
        except ImportError:
            return None
        return cls(client=anthropic.Anthropic())

    def _call(self, facts: str) -> str | None:
        response = self._client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=SYSTEM_PROMPT,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": f"Facts:\n{facts}\n\nWrite the summary."}],
        )
        if getattr(response, "stop_reason", None) == "refusal":
            return None
        parts = [getattr(b, "text", "") for b in response.content
                 if getattr(b, "type", None) == "text"]
        text = " ".join(p.strip() for p in parts if p).strip()
        return text or None

    def rewrite(self, narrative: Narrative, client_name: str, month_label: str) -> Narrative:
        facts = build_facts(narrative, client_name, month_label)
        try:
            text = self._call(facts)
        except Exception as exc:  # network/auth/SDK errors -> keep rule-based text
            return replace(narrative, meta={**narrative.meta, "llm_status": f"error: {type(exc).__name__}"})
        if not text:
            return replace(narrative, meta={**narrative.meta, "llm_status": "empty_or_refused"})
        if not numbers_are_grounded(text, facts):
            return replace(narrative, meta={**narrative.meta, "llm_status": "rejected_ungrounded_numbers"})
        return replace(narrative, summary=text, source="llm",
                       meta={**narrative.meta, "llm_status": "ok", "llm_model": self.model})
