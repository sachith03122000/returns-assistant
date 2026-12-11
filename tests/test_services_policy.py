"""Mock services, policy engine and retriever tests (Member 3)."""
from datetime import date

import pytest

from returns_assistant.services.errors import Conflict, NotFound, ServiceUnavailable, ValidationFailed


def test_order_lookup_and_validation(backend):
    assert backend.orders.get_order("ord-10001")["order_id"] == "ORD-10001"
    with pytest.raises(ValidationFailed):
        backend.orders.get_order("ORD-1")
    with pytest.raises(NotFound):
        backend.orders.get_order("ORD-99999")


def test_phone_lookup_returns_multiple_orders_newest_first(backend):
    orders = backend.orders.find_orders_by_phone("+91 9000000001")
    assert [o["order_id"] for o in orders] == ["ORD-10002", "ORD-10001"]
    with pytest.raises(NotFound):
        backend.orders.find_orders_by_phone("9123456789")


def _ev(backend, order_id, reason):
    o = backend.orders.get_order(order_id)
    return backend.policy.evaluate(o, o["items"][0], reason)


def test_window_expired_cites_rp1(backend):
    ev = _ev(backend, "ORD-10003", "size_fit")
    assert not ev.eligible and ev.failures[0].code == "window_expired" and ev.failures[0].clause == "RP-1"


def test_electronics_window_is_10_days(backend):
    ev = _ev(backend, "ORD-10006", "defective")   # delivered 13 days ago
    assert not ev.eligible and ev.failures[0].detail["window"] == 10


def test_non_returnable_unless_damaged(backend):
    assert _ev(backend, "ORD-10005", "changed_mind").failures[0].clause == "RP-2"
    assert _ev(backend, "ORD-10005", "damaged").eligible


def test_changed_mind_not_allowed_for_electronics(backend):
    o = backend.orders.get_order("ORD-10002")
    ev = backend.policy.evaluate(o, o["items"][0], "changed_mind")
    assert not ev.eligible and ev.failures[0].clause == "RP-4.2"


def test_not_delivered_order_rejected(backend):
    assert _ev(backend, "ORD-10004", "defective").failures[0].code == "not_delivered"


def test_fee_only_for_refund_on_size_or_mind(backend):
    item = backend.orders.get_order("ORD-10001")["items"][0]
    assert backend.policy.quote(item, "size_fit", "refund")["amount"] == 3450
    assert backend.policy.quote(item, "size_fit", "store_credit")["fee"] == 0
    assert backend.policy.quote(item, "defective", "refund")["amount"] == 3499


def test_pickup_rules(backend):
    p = backend.pickup
    assert p.check(date(2026, 12, 14))["ok"]
    assert p.check(date(2026, 12, 13))["reason"] == "no_service_day"
    assert p.check(date(2026, 12, 15))["reason"] == "full"
    assert p.check(date(2026, 12, 11))["reason"] == "past_or_today"
    assert p.check(date(2026, 12, 25))["reason"] == "too_far"


def test_returns_service_fault_injection_and_duplicates(backend):
    kw = dict(item_name="x", reason="defective", resolution="refund", exchange_variant=None,
              pickup_date=date(2026, 12, 14), refund_amount=1, fee=0)
    with pytest.raises(ServiceUnavailable):
        backend.returns.create_return(order_id="ORD-10009", item_id="ORD-10009-1", **kw)
    with pytest.raises(Conflict):
        backend.returns.create_return(order_id="ORD-10010", item_id="ORD-10010-1", **kw)
    rec = backend.returns.create_return(order_id="ORD-10001", item_id="ORD-10001-1", **kw)
    assert rec["return_id"] == "RET-500002" and backend.returns.get_return("RET-500002")


def test_inventory_size_normalisation(backend):
    inv = backend.inventory
    assert inv.normalise_size("FW-RUN-01", "10") == "UK 10"
    assert inv.normalise_size("AP-FS-09", "large") == "L"
    assert inv.relative_size("footwear", "UK 9", +1) == "UK 10"
    assert inv.stock_for("AP-FS-09", "M") == 0


@pytest.mark.parametrize("question,clause", [
    ("How long do I have to return headphones?", "RP-1"),
    ("when will I get my money back", "RP-5.1"),
    ("do you pick up on sunday", "RP-7"),
    ("can I return underwear", "RP-2"),
    ("can I return a phone because I changed my mind", "RP-4.2"),
])
def test_retriever_cites_correct_clause(backend, question, clause):
    assert backend.retriever.answer(question)["clause"] == clause


def test_retriever_refuses_unrelated_question(backend):
    assert backend.retriever.answer("what is the weather in delhi")["found"] is False
