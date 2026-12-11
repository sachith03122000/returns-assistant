"""Optional LLM fallback for entity extraction (off by default: RA_LLM_PROVIDER=none).

Only called when the rule-based NLU understands nothing in a message. The LLM returns a
schema-constrained JSON object (Anthropic structured outputs via a Pydantic model). Its output
is treated as *candidate* values: every value still passes the same validators and mock-service
lookups as rule-extracted values, so the LLM cannot introduce an order, price or policy fact.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

from .entities import Entities

log = logging.getLogger(__name__)


class LLMExtraction(BaseModel):
    intent: Literal["start_return", "inform", "policy_question", "affirm", "deny", "out_of_scope", "unknown"]
    order_id: Optional[str] = None          # format ORD-12345 only
    phone: Optional[str] = None             # 10 digits
    reason: Optional[Literal["damaged", "defective", "wrong_item", "size_fit", "not_as_described", "changed_mind"]] = None
    resolution: Optional[Literal["refund", "exchange", "store_credit"]] = None
    pickup_date: Optional[str] = None       # ISO yyyy-mm-dd
    size: Optional[str] = None


SYSTEM = (
    "You extract structured fields from one customer message sent to an online store's returns assistant. "
    "Only fill a field when the message clearly states it; otherwise leave it null. Never guess order IDs, "
    "phone numbers or dates. Resolve relative dates against the reference date given. "
    "If the message is unrelated to returns, refunds or exchanges, use intent out_of_scope."
)


class LLMExtractor:
    def __init__(self, model: str, timeout_s: float = 20.0):
        import anthropic  # imported lazily so the offline default needs no extra package

        self._client = anthropic.Anthropic(timeout=timeout_s, max_retries=1)
        self._model = model

    def extract(self, text: str, today: date, awaiting: str | None) -> tuple[str, Entities] | None:
        """Returns (intent, Entities) or None on any failure (the caller then keeps the rule-based result)."""
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=1024,
                system=SYSTEM,
                messages=[{
                    "role": "user",
                    "content": f"Reference date: {today.isoformat()}\nThe assistant last asked for: {awaiting or 'nothing'}\n"
                               f"Customer message: {text}",
                }],
                output_format=LLMExtraction,
            )
            if response.stop_reason == "refusal" or response.parsed_output is None:
                return None
            out: LLMExtraction = response.parsed_output
        except Exception as exc:  # network, auth, rate limit, validation: degrade to rules
            log.warning("LLM fallback failed: %s", exc)
            return None
        ents = Entities(order_id=out.order_id, phone=out.phone, reason=out.reason, resolution=out.resolution,
                        size=(out.size or None))
        if out.pickup_date:
            try:
                ents.pickup_date = date.fromisoformat(out.pickup_date)
                ents.pickup_date_raw = out.pickup_date
            except ValueError:
                ents.pickup_date_invalid = out.pickup_date
        return out.intent, ents


def build_llm_extractor(provider: str, model: str, timeout_s: float) -> Optional[LLMExtractor]:
    if provider != "anthropic":
        return None
    try:
        return LLMExtractor(model, timeout_s)
    except Exception as exc:  # package missing or no credentials configured
        log.warning("LLM fallback disabled: %s", exc)
        return None
