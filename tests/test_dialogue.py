"""Dialogue manager tests (Member 2): state tracking, corrections, confirmation, failure handling.
Includes the negative / edge-input tests listed in the report (T8-T12)."""
from returns_assistant.dialogue.state import DialogueState


def acts(reply):
    return [a["act"] for a in reply.acts]


def created(talk):
    return [r for r in talk.bot.backend.returns.all_returns() if r["return_id"] != "RET-500001"]


def test_no_write_without_explicit_confirmation(talk):
    talk("ORD-10001 the shoes are too small, refund please")
    r = talk("Monday")
    assert "confirm_summary" in acts(r)
    assert created(talk) == []                       # nothing written yet
    r = talk("no")
    assert "ask_what_to_change" in acts(r) and created(talk) == []


def test_correction_invalidates_and_rechecks_dependents(talk):
    talk("ORD-10001 the shoes don't fit, refund")
    talk("monday")
    r = talk("actually they are defective")
    assert "correction" in acts(r) and "quote_changed" in acts(r)
    assert r.state["fee"] == 0 and r.state["refund_amount"] == 3499


def test_changing_order_clears_item_and_reason_dependents(talk):
    talk("ORD-10002")
    talk("the t-shirt")
    talk("too big")
    r = talk("sorry I meant order ORD-10007")
    assert r.state["order_id"] == "ORD-10007"
    assert r.state["item"] == "Terra ceramic dinner set (12 pc)"


def test_follow_up_resolved_against_context(talk):
    talk("ORD-10001 shoes too small, store credit")
    r = talk("make it Friday")
    assert r.state["pickup_date"] == "2026-12-18"


def test_item_ambiguity_asks_then_resolves_by_ordinal(talk):
    r = talk("I want to return something from ORD-10002")
    assert "choose_item" in acts(r)
    r = talk("the second one")
    assert r.state["item"] == "Classic cotton crew-neck T-shirt"


def test_resolution_not_allowed_for_reason(talk):
    talk("ORD-10009 I changed my mind")
    r = talk("exchange it")
    assert "resolution_not_allowed" in acts(r)


def test_service_error_reports_no_fake_id(talk):
    for m in ["ORD-10009 I do not like it", "store credit", "tomorrow"]:
        talk(m)
    r = talk("yes")
    assert "service_error" in acts(r) and "RET-" not in r.text and created(talk) == []


# ---------------- negative / edge inputs ----------------
def test_empty_input(talk):
    r = talk("   ")
    assert acts(r)[0] == "empty_input"


def test_gibberish_is_not_understood_and_reprompts(talk):
    r = talk("asdfgh qwerty")
    assert "not_understood" in acts(r) and "ask_order_id" in acts(r)


def test_unavailable_pickup_dates_rejected(talk):
    talk("ORD-10007 arrived broken, refund")
    r = talk("sunday")
    assert "pickup_unavailable" in acts(r) and r.state["pickup_date"] is None
    r = talk("15 dec")                                 # fully booked
    assert "pickup_unavailable" in acts(r)
    r = talk("31/02")                                  # impossible date
    assert "invalid_date" in acts(r)


def test_invalid_phone_and_unknown_order(talk):
    talk("I don't have my order number")
    r = talk("12345")
    assert "invalid_phone" in acts(r)
    r = talk("ORD-99999")
    assert "order_not_found" in acts(r)


def test_out_of_scope_mid_flow_keeps_state(talk):
    talk("ORD-10001 too small")
    r = talk("can you change my delivery address?")
    assert acts(r)[0] == "out_of_scope" and r.state["order_id"] == "ORD-10001"


def test_state_round_trip_serialisation(talk):
    talk("ORD-10001 too small, refund")
    st = talk.bot.sessions.get(talk.sid)
    again = DialogueState.from_dict(st.to_dict())
    assert again.summary() == st.summary()
