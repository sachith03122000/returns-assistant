"""Template-based natural-language generation.

Each dialogue act from the manager maps to one renderer. Renderers only print values that are
inside the act (which come from validated state or mock-service responses), so the reply can be
traced back to data: no free generation, no invented order details, prices or IDs.
"""
from __future__ import annotations

from datetime import date

REASON_LABELS = {
    "damaged": "damaged on arrival", "defective": "defective / not working", "wrong_item": "wrong item delivered",
    "size_fit": "size or fit issue", "not_as_described": "not as described", "changed_mind": "changed my mind",
}
RESOLUTION_LABELS = {"refund": "Refund", "exchange": "Exchange", "store_credit": "Store credit"}
SLOT_LABELS = {"order_id": "order", "item": "item", "reason": "reason", "resolution": "resolution",
               "exchange_variant": "exchange size", "pickup_date": "pickup date", "item_id": "item"}
FAILURE_TEXT = {
    "not_delivered": "this order hasn't been delivered yet (status: {status})",
    "duplicate_return": "this item already has an open return ({return_id})",
    "window_expired": "it was delivered on {delivered_date}, {days} days ago, and the return window for this category is {window} days",
    "changed_mind_not_allowed": "electronics can't be returned because of a change of mind",
    "size_fit_not_applicable": "the size/fit reason only applies to apparel, footwear and innerwear",
    "non_returnable": "{category} items are non-returnable unless they arrived damaged or the wrong item was sent",
}
PICKUP_REASON = {
    "past_or_today": "pickups start from tomorrow",
    "too_far": "pickups can only be booked up to 7 days ahead",
    "no_service_day": "pickups don't run on Sundays",
    "full": "that day is fully booked",
}


def money(n: int | float) -> str:
    return f"Rs {int(n):,}"


def fdate(iso: str | None) -> str:
    if not iso:
        return "-"
    return date.fromisoformat(iso).strftime("%a %d %b %Y")


def cite(clause: str) -> str:
    return f"[{clause}]"


def _option_line(i: int, q: dict) -> str:
    name = RESOLUTION_LABELS[q["resolution"]]
    if q["resolution"] == "exchange":
        return f"{i}. {name}: no fee, {q['timeline']} {cite(q['clause'])}"
    fee = f", after a {money(q['fee'])} pickup fee {cite(q['fee_clause'])}" if q["fee"] else ""
    return f"{i}. {name}: {money(q['amount'])}{fee}, {q['timeline']} {cite(q['clause'])}"


def _summary_lines(sm: dict) -> list[str]:
    q = sm["quote"]
    lines = [f"- Order: {sm['order_id']}",
             f"- Item: {sm['item']} ({sm['variant']}), {money(sm['price'])}",
             f"- Reason: {sm['reason_label']}"]
    if sm["resolution"] == "exchange":
        lines.append(f"- Resolution: Exchange for {sm['exchange_variant']} (no fee) {cite(q['clause'])}")
    else:
        fee = f" (item price {money(q['item_price'])} minus {money(q['fee'])} pickup fee {cite('RP-6')})" if q["fee"] else ""
        dest = "to your original payment method" if sm["resolution"] == "refund" else "to your Kartly wallet"
        if sm["resolution"] == "refund" and sm.get("payment_method") == "Cash on delivery":
            dest = "as a bank transfer (cash-on-delivery order)"
        lines.append(f"- Resolution: {RESOLUTION_LABELS[sm['resolution']]} of {money(q['amount'])}{fee} {dest}, {q['timeline']} {cite(q['clause'])}")
    lines.append(f"- Pickup: {fdate(sm['pickup_date'])}")
    return lines


def render(act: dict) -> str:
    a = act["act"]
    fn = RENDERERS.get(a)
    if fn is None:
        return ""
    return fn(act)


def render_all(acts: list[dict]) -> str:
    parts = [render(a) for a in acts]
    return "\n\n".join(p for p in parts if p)


def _order_found(act):
    o = act["order"]
    items = ", ".join(f"{i['name']} ({i['variant']})" for i in o["items"])
    status = f"delivered on {fdate(o['delivered_date'])}" if o.get("delivered_date") else o["status"]
    return f"I found order {o['order_id']}: {items}, {status}."


def _choose_order(act):
    lines = ["I found more than one order on that number. Which one is it?"]
    for i, o in enumerate(act["orders"], 1):
        items = ", ".join(it["name"] for it in o["items"])
        lines.append(f"{i}. {o['order_id']} (ordered {fdate(o['order_date'])}): {items}")
    return "\n".join(lines)


def _choose_item(act):
    head = "Is there another item in this order you'd like to return?" if act.get("after_reject") else \
        "Which item would you like to return?"
    lines = [head] + [f"{i}. {it['name']} ({it['variant']}), {money(it['price'])}" for i, it in enumerate(act["items"], 1)]
    return "\n".join(lines)


def _ineligible(act):
    parts = []
    for f in act["failures"]:
        tmpl = FAILURE_TEXT.get(f["code"], f["code"])
        try:
            msg = tmpl.format(**f["detail"])
        except KeyError:
            msg = tmpl
        if f["code"] == "window_expired":
            msg = msg.replace(f"{f['detail']['delivered_date']}", fdate(f["detail"]["delivered_date"]))
        parts.append(f"{msg} {cite(f['clause'])}")
    item = act["item"]["name"] if act.get("item") else "this item"
    return f"Sorry, I can't start a return for the {item}: " + "; ".join(parts) + "."


def _ask_reason(act):
    opts = "\n".join(f"{i}. {REASON_LABELS[r]}" for i, r in enumerate(act["reasons"], 1))
    return f"What's the reason for returning the {act['item']['name']}?\n{opts}"


def _eligible(act):
    days = f"{act['days']} day{'s' if act['days'] != 1 else ''}"
    head = "I re-checked eligibility for the new reason:" if act.get("recheck") else "Good news:"
    return (f"{head} the {act['item']['name']} can be returned for '{REASON_LABELS[act['reason']]}'. "
            f"It was delivered {days} ago, inside the {act['window']}-day window {cite('RP-1')}.")


def _ask_resolution(act):
    lines = ["How would you like this resolved?"] + [_option_line(i, q) for i, q in enumerate(act["options"], 1)]
    return "\n".join(lines)


def _resolution_not_allowed(act):
    allowed = ", ".join(RESOLUTION_LABELS[r].lower() for r in act["allowed"])
    return (f"{RESOLUTION_LABELS[act['resolution']]} isn't available when the reason is "
            f"'{REASON_LABELS[act['reason']]}' {cite('RP-5.3')}. The available options are: {allowed}.")


def _ask_exchange_size(act):
    v = ", ".join(act["variants"]) or "none"
    return f"Which size would you like instead of {act['current']}? In stock right now: {v}."


def _invalid_size(act):
    v = ", ".join(act["variants"]) or "none"
    return f"I couldn't match '{act['raw']}' to a size of this product. Available sizes: {v}."


def _out_of_stock(act):
    if act.get("same"):
        return (f"A replacement {act['item']['name']} ({act['variant']}) is out of stock, so an exchange isn't "
                f"possible right now {cite('RP-5.3')}. You can choose a refund or store credit instead.")
    alts = ", ".join(act["alternatives"]) or "none"
    return f"Size {act['variant']} is out of stock {cite('RP-5.3')}. Sizes in stock: {alts}. Which would you like?"


def _ask_pickup(act):
    opts = "\n".join(f"{i}. {fdate(d)}" for i, d in enumerate(act["dates"], 1))
    return f"When should the courier pick it up? The next available days are:\n{opts}\n(Or name another day within the next week; no pickups on Sundays {cite('RP-7')}.)"


def _pickup_unavailable(act):
    why = PICKUP_REASON.get(act["reason"], act["reason"])
    alts = ", ".join(fdate(d) for d in act["alternatives"]) or "no days this week"
    kept = f" I've kept your earlier date, {fdate(act['kept'])}." if act.get("kept") else ""
    return f"I can't book a pickup on {fdate(act['date'])}: {why} {cite(act['clause'])}.{kept} Available days nearby: {alts}."


def _correction(act):
    slot = SLOT_LABELS.get(act["slot"], act["slot"])
    old, new = act["old"], act["new"]
    if act["slot"] == "pickup_date":
        old, new = fdate(old), fdate(new)
    if act["slot"] == "reason":
        old, new = REASON_LABELS.get(old, old), REASON_LABELS.get(new, new)
    if act["slot"] == "resolution":
        old = RESOLUTION_LABELS.get(old, old)
        new = RESOLUTION_LABELS.get(new, new) if new else None
        if new is None:
            return f"OK, I've removed {old.lower()} as the resolution."
    return f"Updated the {slot}: {old} -> {new}."


def _quote_changed(act):
    o, n = act["old"], act["new"]
    if n["resolution"] == "exchange":
        return f"I re-checked the policy: as an exchange there's no fee and no refund amount {cite('RP-5.3')}."
    if o["resolution"] == "exchange":
        return f"I re-checked the policy: the {RESOLUTION_LABELS[n['resolution']].lower()} amount is {money(n['amount'])} (fee {money(n['fee'])}) {cite('RP-6')}."
    return (f"I re-checked the policy: the {RESOLUTION_LABELS[n['resolution']].lower()} amount changes from "
            f"{money(o['amount'])} to {money(n['amount'])} (fee {money(o['fee'])} -> {money(n['fee'])}) {cite('RP-6')}.")


def _confirm(act):
    lines = ["Please review your return request:"] + _summary_lines(act["summary"])
    lines.append("Shall I submit it? (yes / no, or tell me what to change)")
    return "\n".join(lines)


def _created(act):
    r = act["record"]
    lines = [f"Done: your return is booked. Return ID: {r['return_id']} (status: {r['status'].replace('_', ' ')})."]
    lines += _summary_lines(act["summary"])
    lines.append("Please pack the item with its tags and original packaging; the courier checks it at pickup "
                 f"{cite('RP-8')}. You can ask me for the status of {r['return_id']} at any time.")
    return "\n".join(lines)


def _return_status(act):
    r = act["record"]
    res = RESOLUTION_LABELS.get(r["resolution"], r["resolution"])
    return (f"Return {r['return_id']} for the {r['item_name']} (order {r['order_id']}): status "
            f"'{r['status'].replace('_', ' ')}', resolution {res.lower()}, pickup on {fdate(r['pickup_date'])}.")


def _policy_answer(act):
    text = f"From our returns policy, {act['title']} {cite(act['clause'])}: {act['text']}"
    if act.get("also"):
        al = act["also"]
        text += f"\n\nAlso relevant, {al['title']} {cite(al['clause'])}: {al['text']}"
    return text


RENDERERS = {
    "greet": lambda a: "Hi! I'm the Kartly returns assistant. I can start a return, refund or exchange, check a "
                       "return's status, or answer questions about the returns policy. What would you like to return?",
    "help": lambda a: "I can: (1) start a return, refund or exchange for a delivered order, (2) check a return using "
                      "its ID (RET-xxxxxx), (3) answer questions about the returns policy. To start, tell me your "
                      "order ID (like ORD-10001) and what's wrong with the item.",
    "goodbye": lambda a: "Thanks for contacting Kartly. Have a good day!",
    "goodbye_unfinished": lambda a: "OK. Your return request was not submitted, so nothing has been booked. "
                                    "You can start again any time. Goodbye!",
    "human_handoff": lambda a: "I can't transfer you to a person from this chat. Kartly customer support can "
                               f"help with anything I can't do {cite('RP-9')}.",
    "out_of_scope": lambda a: "Sorry, I can only help with returns, refunds and exchanges (and questions about "
                              "the returns policy). For order cancellations, delivery tracking, address changes or "
                              f"payment problems, please contact Kartly customer support {cite('RP-9')}.",
    "policy_answer": _policy_answer,
    "policy_no_answer": lambda a: "I couldn't find that in the returns policy, so I won't guess. Kartly customer "
                                  f"support can answer questions outside the returns policy {cite('RP-9')}.",
    "not_understood": lambda a: "Sorry, I didn't catch that.",
    "empty_input": lambda a: "It looks like your message was empty.",
    "ask_order_id": lambda a: "Please tell me the order ID (it looks like ORD-10001)." +
                              (" If you don't have it, I can look up your orders by your registered mobile number." if a.get("hint_phone") else ""),
    "ask_other_order": lambda a: "If you'd like to return something from a different order, tell me that order ID.",
    "ask_phone": lambda a: "No problem. What's the mobile number registered on your account?",
    "invalid_order_id": lambda a: f"'{a['raw']}' doesn't look like a valid order ID. Order IDs look like ORD-10001 (ORD- followed by 5 digits).",
    "order_not_found": lambda a: f"I couldn't find an order with ID {a['order_id']}. Please check the ID, or give me your registered mobile number instead.",
    "invalid_phone": lambda a: f"'{a['raw']}' isn't a valid 10-digit mobile number. Please check it and try again.",
    "phone_not_found": lambda a: "I couldn't find any orders for that mobile number. Please check the number or give me the order ID.",
    "order_found": _order_found,
    "choose_order": _choose_order,
    "choose_item": _choose_item,
    "ineligible": _ineligible,
    "ask_other_reason_or_item": lambda a: "If there's a different reason (for example the item is damaged or defective), tell me; or you can say 'start over' to return something else.",
    "ask_reason": _ask_reason,
    "eligible": _eligible,
    "ask_resolution": _ask_resolution,
    "resolution_not_allowed": _resolution_not_allowed,
    "ask_exchange_size": _ask_exchange_size,
    "invalid_size": _invalid_size,
    "same_size": lambda a: f"That's the size you already have ({a['variant']}). Which other size would you like? In stock: {', '.join(a['variants']) or 'none'}.",
    "out_of_stock": _out_of_stock,
    "exchange_variant_ok": lambda a: f"Size {a['variant']} is in stock.",
    "ask_pickup_date": _ask_pickup,
    "pickup_unavailable": _pickup_unavailable,
    "invalid_date": lambda a: f"'{a['raw']}' isn't a valid date. Try something like 'Monday' or '14 Dec'.",
    "pickup_rechecked": lambda a: f"I re-checked courier capacity: {fdate(a['date'])} is available.",
    "correction": _correction,
    "quote_changed": _quote_changed,
    "reopen_slot": lambda a: f"Sure, let's change the {SLOT_LABELS.get(a['slot'], a['slot'])}.",
    "ask_what_to_change": lambda a: "No problem, nothing has been submitted. What would you like to change: the item, reason, resolution or pickup date?",
    "confirm_summary": _confirm,
    "service_error": lambda a: "I couldn't create the return: the returns system is unavailable right now. Nothing "
                               "has been booked and no return ID was issued. Say 'retry' to try again, or try later.",
    "duplicate_return": lambda a: "This item already has an open return, so I didn't create another one.",
    "return_created": _created,
    "return_status": _return_status,
    "return_not_found": lambda a: f"I couldn't find a return with ID {a['return_id']}.",
    "invalid_return_id": lambda a: f"'{a['raw']}' isn't a valid return ID (they look like RET-500001).",
    "ask_return_id": lambda a: "Sure. What's the return ID? (It looks like RET-500001.)",
    "restarted": lambda a: "OK, let's start a new return.",
    "flow_cancelled": lambda a: "OK, I've cancelled this request. Nothing was submitted.",
    "nothing_to_cancel": lambda a: "There's no return request in progress, so there's nothing to cancel.",
    "completed_followup": lambda a: f"Your return {a['return_id']} is booked. Is there anything else I can help with, like returning another item?",
}
