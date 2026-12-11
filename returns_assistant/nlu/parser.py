"""NLU pipeline: preprocess -> entity extraction -> intent classification -> (optional) LLM fallback."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import entities as ent
from .intent import IntentResult, classify
from .preprocess import normalise


@dataclass
class NLUResult:
    raw: str
    text: str                 # normalised text
    intent: IntentResult
    entities: ent.Entities
    source: str = "rules"     # "rules" or "llm"

    def to_dict(self) -> dict:
        return {
            "text": self.text, "intent": self.intent.intent, "confidence": self.intent.confidence,
            "matched": self.intent.matched, "affirm": self.intent.is_affirm, "deny": self.intent.is_deny,
            "entities": self.entities.slot_values(), "correction": self.entities.is_correction, "source": self.source,
        }


class NLU:
    def __init__(self, today: date, llm_extractor=None):
        self.today = today
        self.llm = llm_extractor

    def parse(self, message: str, awaiting: str | None = None) -> NLUResult:
        text = normalise(message)
        e = ent.extract(text, self.today)
        intent = classify(text, e)
        result = NLUResult(message, text, intent, e)
        if intent.intent == "unknown" and self.llm is not None and text:
            llm_out = self.llm.extract(message, self.today, awaiting)
            if llm_out is not None:
                llm_intent, llm_ents = llm_out
                result.entities = llm_ents
                result.intent = IntentResult(llm_intent, 0.6, "llm", intent.is_affirm or llm_intent == "affirm",
                                             intent.is_deny or llm_intent == "deny", intent.is_question)
                result.source = "llm"
        return result
