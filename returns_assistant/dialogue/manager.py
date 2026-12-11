"""Frame-based dialogue manager for the returns assistant.

One call to `handle()` processes one user turn:
  1. NLU (intent + entities), interpreted in the context of what the assistant last asked (`state.awaiting`)
  2. global intents (policy question, out-of-scope, restart, cancel, track a return, ...)
  3. slot updates with validation against mock services; changed answers are applied as corrections
     and everything that depended on them is cleared and re-checked (see state.DEPENDENCIES)
  4. `_advance()`: run policy / stock / capacity checks and pick the next question, or the confirmation
  5. on explicit confirmation, perform the write action and report the service's real result

The manager produces *dialogue acts* (dicts). The NLG module turns acts into text, so every fact in a
reply comes from state that was filled by a validated user value or a mock-service response.
"""
from __future__ import annotations

import re
from dataclasses import asdict
from datetime import date

from ..nlu import entities as ent
from ..nlu.parser import NLU, NLUResult
from ..services.backend import Backend
from ..services.errors import Conflict, NotFound, ServiceError, ServiceUnavailable, ValidationFailed
from .state import DEPENDENCIES, DialogueState

REASON_CHOICES = ["damaged", "defective", "wrong_item", "size_fit", "not_as_described", "changed_mind"]
RETRY_RE = re.compile(r"\b(retry|try again|again)\b")
CHANGE_SLOT_WORDS = {
    "pickup_date": r"\b(date|day|pickup|pick up|when)\b",
    "resolution": r"\b(refund|exchange|credit|resolution|option)\b",
    "reason": r"\b(reason|why)\b",
    "item_id": r"\b(item|product)\b",
    "order_id": r"\b(order)\b",
    "exchange_variant": r"\b(size|variant)\b",
}


class DialogueManager:
    def __init__(self, backend: Backend, nlu: NLU | None = None):
        self.b = backend
        self.nlu = nlu or NLU(backend.settings.reference_date)

    # ================================================================== entry point
    def handle(self, state: DialogueState, message: str) -> tuple[list[dict], NLUResult]:
        state.turn += 1
        nlu = self.nlu.parse(message, awaiting=state.awaiting)
        acts: list[dict] = []
        self._dispatch(state, nlu, acts)
        state.history.append({"turn": state.turn, "user": message, "nlu": nlu.to_dict(),
                              "acts": [a["act"] for a in acts]})
        return acts, nlu

    # ================================================================== dispatch
    def _dispatch(self, s: DialogueState, nlu: NLUResult, acts: list[dict]) -> None:
        e, intent, text = nlu.entities, nlu.intent.intent, nlu.text

        if not text or not re.search(r"[a-z0-9]", text):
            acts.append({"act": "empty_input"})
            return self._reprompt(s, acts)

        # ---------------- global intents (work in any phase) ----------------
        if intent == "human_handoff":
            acts.append({"act": "human_handoff"})
            return self._reprompt(s, acts, only_if_active=True)
        if intent == "out_of_scope":
            acts.append({"act": "out_of_scope"})
            return self._reprompt(s, acts, only_if_active=True)
        if intent == "track_return" or s.awaiting == "return_id":
            if e.return_id or intent == "track_return":
                return self._track_return(s, e, acts)
        if intent == "restart":
            s.reset_flow()
            s.active = True
            acts.append({"act": "restarted"})
            return self._advance(s, acts)
        if intent == "cancel_flow":
            if s.active and s.phase != "completed":
                s.reset_flow()
                acts.append({"act": "flow_cancelled"})
            else:
                acts.append({"act": "nothing_to_cancel"})
            return None
        if intent == "policy_question":
            ans = self.b.retriever.answer(text)
            acts.append({"act": "policy_answer", **ans} if ans["found"] else {"act": "policy_no_answer"})
            return self._reprompt(s, acts, only_if_active=True)

        # ---------------- after a completed return ----------------
        if s.phase == "completed":
            if intent in ("thanks", "goodbye", "deny"):
                acts.append({"act": "goodbye"})
                s.phase = "closed"
                return None
            if intent in ("start_return", "inform") or e.order_id or e.phone:
                s.reset_flow()          # a new request; the completed return stays in completed_returns
            else:
                acts.append({"act": "completed_followup", "return_id": s.completed_returns[-1]})
                return None

        if intent in ("greet",) and not s.active:
            acts.append({"act": "greet"})
            return None
        if intent == "help":
            acts.append({"act": "help"})
            return self._reprompt(s, acts, only_if_active=True)
        if intent in ("thanks", "goodbye") and not s.active:
            acts.append({"act": "goodbye"})
            return None
        if intent == "goodbye" and s.active:
            s.reset_flow()
            s.phase = "closed"
            acts.append({"act": "goodbye_unfinished"})
            return None

        # ---------------- confirmation step ----------------
        if s.phase == "await_confirmation":
            if self._has_new_values(s, nlu):
                pass  # treat as correction(s); fall through to slot filling
            elif nlu.intent.is_affirm or (s.awaiting == "confirm" and RETRY_RE.search(text)):
                return self._execute(s, acts)
            elif nlu.intent.is_deny or intent == "deny":
                s.awaiting = "change_what"
                acts.append({"act": "ask_what_to_change"})
                return None
            elif s.awaiting == "change_what":
                slot = self._slot_named_in(text)
                if slot:
                    return self._reopen_slot(s, slot, acts)

        # ---------------- slot filling ----------------
        s.active = True
        progressed = self._apply_updates(s, nlu, acts)
        if not progressed and not any(a["act"] not in ("correction",) for a in acts):
            acts.append({"act": "not_understood", "awaiting": s.awaiting})
            s.reprompts[s.awaiting or "start"] = s.reprompts.get(s.awaiting or "start", 0) + 1
        self._advance(s, acts)

    # ================================================================== helpers
    def _reprompt(self, s: DialogueState, acts: list[dict], only_if_active: bool = False) -> None:
        if only_if_active and not s.active:
            return None
        if s.phase == "completed":
            return None
        if s.active:
            self._advance(s, acts)
        else:
            acts.append({"act": "ask_order_id"})
            s.awaiting = "order_id"

    def _has_new_values(self, s: DialogueState, nlu: NLUResult) -> bool:
        e = nlu.entities
        checks = [
            (e.order_id, s.order_id), (e.reason, s.reason), (e.resolution, s.resolution),
            (e.pickup_date.isoformat() if e.pickup_date else None, s.pickup_date),
        ]
        if any(new is not None and new != old for new, old in checks):
            return True
        if e.size or e.size_relative or e.pickup_date_invalid or e.order_id_invalid:
            return True
        if s.order and len(s.order["items"]) > 1:
            matched = ent.match_items(nlu.text, s.order["items"])
            if len(matched) == 1 and matched[0]["item_id"] != s.item_id:
                return True
        return False

    def _slot_named_in(self, text: str) -> str | None:
        for slot, pat in CHANGE_SLOT_WORDS.items():
            if re.search(pat, text):
                return slot
        return None

    def _reopen_slot(self, s: DialogueState, slot: str, acts: list[dict]) -> None:
        s.phase = "collecting"
        self._invalidate(s, slot)
        s.clear(slot)
        acts.append({"act": "reopen_slot", "slot": slot})
        self._advance(s, acts)

    def _invalidate(self, s: DialogueState, key: str) -> None:
        for dep in DEPENDENCIES.get(key, []):
            if dep in ("eligibility", "quote"):
                setattr(s, dep, None)
            else:
                s.clear(dep)

    def _record_correction(self, s: DialogueState, slot: str, old, new, acts: list[dict]) -> None:
        s.corrections.append({"turn": s.turn, "slot": slot, "old": old, "new": new})
        acts.append({"act": "correction", "slot": slot, "old": old, "new": new})
        if s.phase == "await_confirmation":
            s.phase = "collecting"

    # ================================================================== slot updates
    def _apply_updates(self, s: DialogueState, nlu: NLUResult, acts: list[dict]) -> bool:
        e, text = nlu.entities, nlu.text
        progressed = False

        # ---- context-dependent interpretation of short answers ----
        if s.awaiting == "order_id" and not e.order_id:
            m = re.fullmatch(r"\s*#?(\d{5})\s*", text)
            if m:
                e.order_id = f"ORD-{m.group(1)}"
        if not s.order and e.lacks_order_id and not e.phone:
            s.awaiting = "phone"
            acts.append({"act": "ask_phone"})
            return True
        if s.awaiting == "phone" and not e.phone and not e.order_id:
            digits = re.sub(r"\D", "", text)
            if digits:
                e.phone_invalid = digits

        # ---- order ----
        if e.order_id_invalid and not e.order_id:
            acts.append({"act": "invalid_order_id", "raw": e.order_id_invalid})
            progressed = True
        if e.order_id and e.order_id != s.order_id:
            progressed |= self._set_order_by_id(s, e.order_id, acts)
        elif e.phone and not s.order_id:
            progressed |= self._lookup_phone(s, e.phone, acts)
        elif e.phone_invalid and not s.order_id:
            acts.append({"act": "invalid_phone", "raw": e.phone_invalid})
            progressed = True

        # ---- choosing among listed orders ----
        if s.phase == "await_order_choice" and not s.order_id:
            chosen = self._pick(s.candidate_orders, e, text,
                                matcher=lambda t, orders: [o for o in orders if ent.match_items(t, o["items"])])
            if chosen:
                progressed |= self._set_order(s, chosen, acts)

        # ---- item ----
        if s.order and len(s.order["items"]) > 1:
            items = s.order["items"]
            matched = ent.match_items(text, items)
            chosen = None
            if len(matched) == 1:
                chosen = matched[0]
            elif s.phase == "await_item_choice" or s.awaiting == "item_id":
                chosen = self._pick(items, e, text, matcher=ent.match_items)
            if chosen and chosen["item_id"] != s.item_id:
                old = s.item["name"] if s.item else None
                if s.item_id:
                    self._invalidate(s, "item_id")
                    self._record_correction(s, "item", old, chosen["name"], acts)
                self._set_item(s, chosen)
                progressed = True

        # ---- reason ----
        reason = e.reason
        if reason is None and s.awaiting == "reason":
            n = e.choice_number
            if n and 1 <= n <= len(REASON_CHOICES):
                reason = REASON_CHOICES[n - 1]
        if reason and reason != s.reason:
            if s.reason:
                self._record_correction(s, "reason", s.reason, reason, acts)
                s.prev_quote = s.prev_quote or s.quote
            self._invalidate(s, "reason")
            s.reason = reason
            progressed = True

        # ---- resolution ----
        resolution = e.resolution
        if resolution is None and s.awaiting == "resolution" and e.choice_number:
            if 1 <= e.choice_number <= len(s.offered):
                resolution = s.offered[e.choice_number - 1]
        if s.resolution and s.resolution in e.negated_resolutions and not resolution:
            self._invalidate(s, "resolution")
            self._record_correction(s, "resolution", s.resolution, None, acts)
            s.resolution = None
            progressed = True
        # A size given while deciding usually means "exchange for that size".
        if resolution is None and not s.resolution and (e.size or e.size_relative) and s.reason == "size_fit":
            resolution = "exchange"
        if resolution and resolution != s.resolution:
            if s.resolution:
                self._record_correction(s, "resolution", s.resolution, resolution, acts)
                s.prev_quote = s.prev_quote or s.quote
            self._invalidate(s, "resolution")
            s.resolution = resolution
            progressed = True

        # ---- exchange size ----
        if s.item and (e.size or e.size_relative or (s.awaiting == "exchange_variant" and text)):
            progressed |= self._set_size(s, e, text, acts)

        # ---- pickup date ----
        if s.awaiting == "pickup_date" and not e.pickup_date and e.choice_number and s.offered:
            if 1 <= e.choice_number <= len(s.offered):
                e.pickup_date = date.fromisoformat(s.offered[e.choice_number - 1])
        if e.pickup_date_invalid and not e.pickup_date:
            acts.append({"act": "invalid_date", "raw": e.pickup_date_invalid})
            progressed = True
        if e.pickup_date and e.pickup_date.isoformat() != s.pickup_date:
            progressed |= self._set_pickup(s, e.pickup_date, acts)
        return progressed

    def _pick(self, options: list[dict], e: ent.Entities, text: str, matcher) -> dict | None:
        n = e.choice_number or e.ordinal
        if n:
            if n == -1:
                return options[-1]
            if 1 <= n <= len(options):
                return options[n - 1]
        matched = matcher(text, options)
        if len(matched) == 1:
            return matched[0]
        return None

    def _set_order_by_id(self, s: DialogueState, order_id: str, acts: list[dict]) -> bool:
        try:
            order = self.b.orders.get_order(order_id)
        except ValidationFailed:
            acts.append({"act": "invalid_order_id", "raw": order_id})
            return True
        except NotFound:
            acts.append({"act": "order_not_found", "order_id": order_id})
            return True
        return self._set_order(s, order, acts)

    def _set_order(self, s: DialogueState, order: dict, acts: list[dict]) -> bool:
        if s.order_id and s.order_id != order["order_id"]:
            self._invalidate(s, "order_id")
            self._record_correction(s, "order_id", s.order_id, order["order_id"], acts)
        s.order_id, s.order = order["order_id"], order
        s.candidate_orders = []
        if s.phase in ("await_order_choice",):
            s.phase = "collecting"
        acts.append({"act": "order_found", "order": order})
        if len(order["items"]) == 1:
            self._set_item(s, order["items"][0])
        return True

    def _set_item(self, s: DialogueState, item: dict) -> None:
        s.item_id, s.item = item["item_id"], item
        if s.phase == "await_item_choice":
            s.phase = "collecting"

    def _lookup_phone(self, s: DialogueState, phone: str, acts: list[dict]) -> bool:
        try:
            orders = self.b.orders.find_orders_by_phone(phone)
        except ValidationFailed:
            acts.append({"act": "invalid_phone", "raw": phone})
            return True
        except NotFound:
            acts.append({"act": "phone_not_found"})
            return True
        s.phone = phone
        if len(orders) == 1:
            return self._set_order(s, orders[0], acts)
        s.candidate_orders = orders
        s.phase = "await_order_choice"
        return True

    def _set_size(self, s: DialogueState, e: ent.Entities, text: str, acts: list[dict]) -> bool:
        item = s.item
        variant = None
        if e.size_relative:
            variant = self.b.inventory.relative_size(item["category"], item["variant"], e.size_relative)
        raw = e.size
        if variant is None and raw is None and s.awaiting == "exchange_variant":
            raw = text.strip()
        if variant is None and raw:
            variant = self.b.inventory.normalise_size(item["sku"], raw)
        if variant is None:
            if raw or e.size_relative:
                acts.append({"act": "invalid_size", "raw": raw or ("bigger" if (e.size_relative or 0) > 0 else "smaller"),
                             "variants": self.b.inventory.in_stock_variants(item["sku"], exclude=item["variant"])})
                return True
            return False
        if variant == s.exchange_variant:
            return False
        if s.exchange_variant:
            self._record_correction(s, "exchange_variant", s.exchange_variant, variant, acts)
        s.exchange_variant = variant
        return True

    def _set_pickup(self, s: DialogueState, day: date, acts: list[dict]) -> bool:
        status = self.b.pickup.check(day)
        if not status["ok"]:
            alts = self.b.pickup.available_dates(near=day)
            acts.append({"act": "pickup_unavailable", "date": day.isoformat(), "reason": status["reason"],
                         "clause": status["clause"], "alternatives": [d.isoformat() for d in alts],
                         "kept": s.pickup_date})
            s.offered = [d.isoformat() for d in alts]
            if s.awaiting != "confirm":
                s.awaiting = "pickup_date"
            return True
        old = s.pickup_date
        s.pickup_date = day.isoformat()
        if old:
            self._record_correction(s, "pickup_date", old, s.pickup_date, acts)
            acts.append({"act": "pickup_rechecked", "date": s.pickup_date})
        return True

    # ================================================================== track a return
    def _track_return(self, s: DialogueState, e: ent.Entities, acts: list[dict]) -> None:
        if not e.return_id:
            s.awaiting = "return_id"
            acts.append({"act": "ask_return_id"})
            return None
        try:
            rec = self.b.returns.get_return(e.return_id)
            acts.append({"act": "return_status", "record": rec})
        except ValidationFailed:
            acts.append({"act": "invalid_return_id", "raw": e.return_id})
        except NotFound:
            acts.append({"act": "return_not_found", "return_id": e.return_id})
        if s.awaiting == "return_id":
            s.awaiting = None
        self._reprompt(s, acts, only_if_active=True)

    # ================================================================== advance
    def _advance(self, s: DialogueState, acts: list[dict]) -> None:
        """Run all checks for the current frame and append the next question (or the confirmation)."""
        s.offered = [] if s.awaiting != "pickup_date" else s.offered
        # 1. order
        if not s.order:
            if s.phase == "await_order_choice" and s.candidate_orders:
                s.awaiting = "order_choice"
                acts.append({"act": "choose_order", "orders": s.candidate_orders})
                return
            if s.awaiting == "phone" and not any(a["act"] == "ask_phone" for a in acts):
                acts.append({"act": "ask_phone"})
                return
            if any(a["act"] == "ask_phone" for a in acts):
                return
            s.awaiting = "order_id"
            acts.append({"act": "ask_order_id", "hint_phone": s.reprompts.get("order_id", 0) >= 1})
            return
        # 2. item
        if not s.item:
            s.phase = "await_item_choice"
            s.awaiting = "item_id"
            acts.append({"act": "choose_item", "items": s.order["items"]})
            return
        # 3. reason-independent eligibility (status, duplicate, window)
        open_ret = self.b.returns.open_return_for_item(s.item_id)
        pre = self.b.policy.precheck(s.order, s.item, open_ret)
        if pre:
            self._reject(s, pre, acts, scope="item")
            return
        # 4. reason
        if not s.reason:
            s.awaiting = "reason"
            acts.append({"act": "ask_reason", "item": s.item, "reasons": REASON_CHOICES})
            return
        # 5. full eligibility
        elig = self.b.policy.evaluate(s.order, s.item, s.reason, open_ret)
        if not elig.eligible:
            self._reject(s, elig.failures, acts, scope="reason")
            return
        # Exchange is only offered when a replacement can actually be shipped (stock lookup).
        allowed = list(elig.allowed_resolutions)
        inv, item = self.b.inventory, s.item
        if "exchange" in allowed:
            if elig.exchange_type == "same":
                exchange_possible = inv.stock_for(item["sku"], item["variant"]) > 0
            else:
                exchange_possible = bool(inv.in_stock_variants(item["sku"], exclude=item["variant"]))
            if not exchange_possible:
                allowed.remove("exchange")
                if s.resolution == "exchange" or s.eligibility is None:
                    acts.append({"act": "out_of_stock", "variant": item["variant"], "item": item,
                                 "alternatives": [], "same": True})
                if s.resolution == "exchange":
                    s.resolution, s.exchange_variant = None, None
        first_time = s.eligibility is None
        s.eligibility = {"eligible": True, "days": elig.days_since_delivery, "window": elig.window_days,
                         "allowed": allowed, "exchange_type": elig.exchange_type, "clauses": elig.clauses}
        if first_time:
            acts.insert(len(acts) - (1 if acts and acts[-1]["act"] == "out_of_stock" else 0),
                        {"act": "eligible", "item": s.item, "reason": s.reason, "days": elig.days_since_delivery,
                         "window": elig.window_days,
                         "recheck": any(x["act"] == "correction" and x["slot"] == "reason" for x in acts)})
        # 6. resolution
        if s.resolution and s.resolution not in allowed:
            acts.append({"act": "resolution_not_allowed", "resolution": s.resolution, "reason": s.reason,
                         "allowed": allowed})
            s.resolution = None
            s.exchange_variant = None
        if s.resolution == "exchange":
            if not self._check_exchange(s, elig.exchange_type, acts):
                return
        if not s.resolution:
            s.awaiting = "resolution"
            s.offered = list(allowed)
            acts.append({"act": "ask_resolution", "options": self.b.policy.options(s.item, s.reason, allowed)})
            return
        new_quote = self.b.policy.quote(s.item, s.reason, s.resolution)
        prev = s.prev_quote or s.quote
        if prev and (prev["amount"] != new_quote["amount"] or prev["fee"] != new_quote["fee"]
                     or prev["resolution"] != new_quote["resolution"]):
            acts.append({"act": "quote_changed", "old": prev, "new": new_quote})
        s.quote = new_quote
        s.prev_quote = None
        # 7. pickup date (re-checked every time because capacity can change)
        if s.pickup_date:
            status = self.b.pickup.check(s.pickup)
            if not status["ok"]:
                acts.append({"act": "pickup_unavailable", "date": s.pickup_date, "reason": status["reason"],
                             "clause": status["clause"], "alternatives": [d.isoformat() for d in self.b.pickup.available_dates(near=s.pickup)],
                             "kept": None})
                s.pickup_date = None
        if not s.pickup_date:
            s.awaiting = "pickup_date"
            dates = [d.isoformat() for d in self.b.pickup.available_dates()]
            if not any(a["act"] == "pickup_unavailable" for a in acts):
                s.offered = dates
                acts.append({"act": "ask_pickup_date", "dates": dates})
            return
        # 8. everything valid -> confirmation
        s.phase = "await_confirmation"
        s.awaiting = "confirm"
        acts.append({"act": "confirm_summary", "summary": self._summary(s)})

    def _check_exchange(self, s: DialogueState, exchange_type: str | None, acts: list[dict]) -> bool:
        item, inv = s.item, self.b.inventory
        if exchange_type == "same":
            s.exchange_variant = item["variant"]   # stock already verified in _advance
            return True
        # different size
        if not s.exchange_variant:
            s.awaiting = "exchange_variant"
            acts.append({"act": "ask_exchange_size", "item": item, "current": item["variant"],
                         "variants": inv.in_stock_variants(item["sku"], exclude=item["variant"])})
            return False
        if s.exchange_variant == item["variant"]:
            acts.append({"act": "same_size", "variant": item["variant"],
                         "variants": inv.in_stock_variants(item["sku"], exclude=item["variant"])})
            s.exchange_variant = None
            s.awaiting = "exchange_variant"
            return False
        if inv.stock_for(item["sku"], s.exchange_variant) <= 0:
            acts.append({"act": "out_of_stock", "variant": s.exchange_variant, "item": item, "same": False,
                         "alternatives": inv.in_stock_variants(item["sku"], exclude=item["variant"])})
            s.exchange_variant = None
            s.awaiting = "exchange_variant"
            return False
        if s.awaiting == "exchange_variant":   # confirm the size the user just gave
            acts.append({"act": "exchange_variant_ok", "variant": s.exchange_variant,
                         "stock": inv.stock_for(item["sku"], s.exchange_variant)})
        return True

    def _reject(self, s: DialogueState, failures, acts: list[dict], scope: str) -> None:
        acts.append({"act": "ineligible", "scope": scope, "item": s.item, "order_id": s.order_id,
                     "failures": [asdict(f) for f in failures], "reason": s.reason})
        s.eligibility = {"eligible": False, "failures": [asdict(f) for f in failures]}
        if scope == "reason":
            # The item may still be returnable for another reason (e.g. defective instead of changed mind).
            s.reason = None
            s.awaiting = "reason"
            acts.append({"act": "ask_other_reason_or_item"})
        else:
            other_items = [i for i in s.order["items"] if i["item_id"] != s.item_id]
            s.item_id, s.item, s.reason, s.resolution, s.exchange_variant, s.quote = None, None, None, None, None, None
            if other_items:
                s.phase, s.awaiting = "await_item_choice", "item_id"
                acts.append({"act": "choose_item", "items": s.order["items"], "after_reject": True})
            else:
                s.order_id, s.order = None, None
                s.awaiting = "order_id"
                acts.append({"act": "ask_other_order"})

    def _summary(self, s: DialogueState) -> dict:
        return {
            "order_id": s.order_id, "item": s.item["name"], "variant": s.item["variant"], "price": s.item["price"],
            "reason": s.reason, "reason_label": self.b.policy.reason_label(s.reason),
            "resolution": s.resolution, "exchange_variant": s.exchange_variant, "quote": s.quote,
            "pickup_date": s.pickup_date, "payment_method": s.order["payment_method"],
        }

    # ================================================================== write action
    def _execute(self, s: DialogueState, acts: list[dict]) -> None:
        # Re-validate the full frame right before writing (state may be stale, e.g. capacity changed).
        before = len(acts)
        self._advance(s, acts)
        if s.phase != "await_confirmation":
            return
        del acts[before:]  # frame still valid; drop the duplicate confirmation prompt
        day = s.pickup
        try:
            self.b.pickup.book(day)
        except ValidationFailed:
            s.pickup_date = None
            s.phase = "collecting"
            acts.append({"act": "pickup_unavailable", "date": day.isoformat(), "reason": "full", "clause": "RP-7",
                         "alternatives": [d.isoformat() for d in self.b.pickup.available_dates(near=day)], "kept": None})
            return self._advance(s, acts)
        try:
            record = self.b.returns.create_return(
                order_id=s.order_id, item_id=s.item_id, item_name=s.item["name"], reason=s.reason,
                resolution=s.resolution, exchange_variant=s.exchange_variant if s.resolution == "exchange" else None,
                pickup_date=day, refund_amount=s.quote["amount"], fee=s.quote["fee"])
        except ServiceUnavailable as exc:
            self.b.pickup.release(day)
            acts.append({"act": "service_error", "message": str(exc)})
            return None
        except Conflict:
            self.b.pickup.release(day)
            acts.append({"act": "duplicate_return"})
            s.reset_flow()
            return None
        except ServiceError as exc:
            self.b.pickup.release(day)
            acts.append({"act": "service_error", "message": str(exc)})
            return None
        if s.resolution == "exchange" and s.exchange_variant:
            try:
                self.b.inventory.reserve(s.item["sku"], s.exchange_variant)
            except NotFound:
                pass  # stock was verified moments ago; the warehouse reconciles in the mock
        s.result = record
        s.completed_returns.append(record["return_id"])
        s.phase, s.awaiting, s.active = "completed", None, False
        acts.append({"act": "return_created", "record": record, "summary": self._summary(s)})
