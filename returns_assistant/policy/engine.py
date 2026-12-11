"""Deterministic returns-policy engine.

Implements data/policy/policy_rules.json. Every decision carries the clause ID(s) of
data/policy/returns_policy.md that justify it, so the assistant can cite its reasons.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class Failure:
    code: str          # machine-readable reason, e.g. "window_expired"
    clause: str        # policy clause ID, e.g. "RP-1"
    detail: dict = field(default_factory=dict)


@dataclass
class Eligibility:
    eligible: bool
    failures: list[Failure]
    days_since_delivery: int | None
    window_days: int | None
    allowed_resolutions: list[str]
    exchange_type: str | None
    clauses: list[str]


class PolicyEngine:
    def __init__(self, rules_path: Path, today: date):
        self.rules = json.loads(Path(rules_path).read_text(encoding="utf-8"))
        self.today = today

    # ---------------------------------------------------------------- helpers
    def reason_label(self, reason: str) -> str:
        return self.rules["reasons"][reason]["label"]

    def resolution_label(self, resolution: str) -> str:
        return self.rules["resolutions"][resolution]["label"]

    def window_for(self, category: str, reason: str | None = None) -> int:
        if category in self.rules["non_returnable_categories"]:
            return self.rules["non_returnable_exception_window_days"]
        win = self.rules["return_window_days"]
        return win.get(category, win["default"])

    def _days_since(self, order: dict) -> int | None:
        if not order.get("delivered_date"):
            return None
        return (self.today - date.fromisoformat(order["delivered_date"])).days

    # ------------------------------------------------------------- precheck
    def precheck(self, order: dict, item: dict, open_return: dict | None) -> list[Failure]:
        """Checks that do not depend on the return reason (run as soon as the item is known)."""
        failures: list[Failure] = []
        if order["status"] not in self.rules["returnable_statuses"]:
            failures.append(Failure("not_delivered", "RP-3", {"status": order["status"],
                                                               "expected_delivery": order.get("expected_delivery")}))
            return failures
        if open_return:
            failures.append(Failure("duplicate_return", "RP-3", {"return_id": open_return["return_id"]}))
            return failures
        days = self._days_since(order)
        window = self.window_for(item["category"])
        if days is not None and days > window:
            failures.append(Failure("window_expired", "RP-1" if item["category"] not in
                                    self.rules["non_returnable_categories"] else "RP-2",
                                    {"days": days, "window": window, "delivered_date": order["delivered_date"]}))
        return failures

    # ------------------------------------------------------------- evaluate
    def evaluate(self, order: dict, item: dict, reason: str, open_return: dict | None = None) -> Eligibility:
        """Full eligibility check for (order, item, reason)."""
        r = self.rules
        failures = self.precheck(order, item, open_return)
        category = item["category"]
        if not failures:
            if reason == "changed_mind" and category in r["changed_mind_excluded_categories"]:
                failures.append(Failure("changed_mind_not_allowed", "RP-4.2", {"category": category}))
            if reason == "size_fit" and category not in r["size_fit_categories"]:
                failures.append(Failure("size_fit_not_applicable", "RP-4.3", {"category": category}))
            if category in r["non_returnable_categories"] and reason not in r["non_returnable_exception_reasons"]:
                failures.append(Failure("non_returnable", "RP-2", {"category": category}))
        days = self._days_since(order)
        window = self.window_for(category)
        eligible = not failures
        reason_rule = r["reasons"].get(reason, {})
        allowed = list(reason_rule.get("resolutions", [])) if eligible else []
        clauses = sorted({f.clause for f in failures} | ({"RP-1", "RP-4.1"} if eligible else set()))
        return Eligibility(eligible, failures, days, window, allowed,
                           reason_rule.get("exchange_type") if eligible else None, clauses)

    # ---------------------------------------------------------------- quote
    def quote(self, item: dict, reason: str, resolution: str) -> dict:
        """Money and timeline for a resolution. Pure function of the policy rules."""
        r = self.rules
        fee = r["reverse_pickup_fee"] if (reason in r["fee_reasons"] and resolution in r["fee_resolutions"]) else 0
        res = r["resolutions"][resolution]
        amount = 0 if resolution == "exchange" else item["price"] - fee
        return {
            "resolution": resolution, "label": res["label"], "timeline": res["timeline"], "clause": res["clause"],
            "fee": fee, "fee_clause": "RP-6", "amount": amount, "item_price": item["price"],
        }

    def options(self, item: dict, reason: str, allowed: list[str]) -> list[dict]:
        return [self.quote(item, reason, res) for res in allowed]
