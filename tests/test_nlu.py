"""NLU tests (Member 1): preprocessing, entity extraction, dates, intents."""
import json
from datetime import date

import pytest

from returns_assistant.nlu.dates import parse_date
from returns_assistant.nlu.preprocess import normalise
from conftest import ROOT, TODAY


def test_normalise_contractions_typos_and_length():
    assert normalise("I DON'T want a refnd") == "i do not want a refund"
    assert len(normalise("x" * 5000)) == 1000


def test_multiple_entities_in_one_message(nlu):
    r = nlu.parse("I want to return the running shoes from order ORD-10001, they're too small. I'd like a refund.")
    assert r.intent.intent == "start_return"
    assert r.entities.order_id == "ORD-10001"
    assert r.entities.reason == "size_fit"
    assert r.entities.resolution == "refund"


@pytest.mark.parametrize("text,expected", [
    ("tomorrow", date(2026, 12, 12)),
    ("Monday", date(2026, 12, 14)),
    ("friday", date(2026, 12, 18)),          # today is Friday -> next Friday
    ("next wednesday", date(2026, 12, 16)),
    ("16th december", date(2026, 12, 16)),
    ("dec 17", date(2026, 12, 17)),
    ("2026-12-15", date(2026, 12, 15)),
    ("15/12", date(2026, 12, 15)),
    ("in 3 days", date(2026, 12, 14)),
])
def test_date_parsing(text, expected):
    assert parse_date(normalise(text), TODAY).value == expected


def test_invalid_calendar_date_is_flagged(nlu):
    e = nlu.parse("pickup on 31/02").entities
    assert e.pickup_date is None and e.pickup_date_invalid == "31/02"


def test_negated_resolution_is_not_chosen(nlu):
    e = nlu.parse("no, I want store credit instead of a refund").entities
    assert e.resolution == "store_credit"
    assert "refund" in e.negated_resolutions


def test_malformed_order_id_detected(nlu):
    e = nlu.parse("ORD-123").entities
    assert e.order_id is None and e.order_id_invalid == "ORD-123"


def test_numeric_date_not_read_as_size(nlu):
    e = nlu.parse("change the pickup to 16 dec").entities
    assert e.size is None and e.pickup_date == date(2026, 12, 16)


def test_correction_cue_detected(nlu):
    r = nlu.parse("actually make it Friday instead")
    assert r.entities.is_correction and r.entities.pickup_date == date(2026, 12, 18)


@pytest.mark.parametrize("text,intent", [
    ("How long do I have to return headphones?", "policy_question"),
    ("Can you cancel my order?", "out_of_scope"),
    ("never mind, cancel the return", "cancel_flow"),
    ("What's the status of RET-500001?", "track_return"),
    ("I want to talk to a human", "human_handoff"),
    ("yes please", "affirm"),
])
def test_intents(nlu, text, intent):
    assert nlu.parse(text).intent.intent == intent


def test_labelled_set_accuracy(nlu):
    """Regression guard on the labelled NLU set (full metrics are produced by scripts/evaluate.py)."""
    rows = [json.loads(l) for l in (ROOT / "data/eval/nlu_testset.jsonl").read_text().splitlines() if l.strip()]
    correct = sum(nlu.parse(r["text"]).intent.intent == r["intent"] for r in rows)
    assert correct / len(rows) >= 0.9
