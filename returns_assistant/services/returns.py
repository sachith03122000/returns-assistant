"""Mock Returns service: the write action (create a return / RMA) plus return-status lookup.

Supports fault injection (data/returns_seed.json -> service_faults) so the assistant's
error handling can be demonstrated and tested deterministically.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path

from .errors import Conflict, NotFound, ServiceUnavailable, ValidationFailed

RETURN_ID_RE = re.compile(r"^RET-\d{6}$")


class ReturnsService:
    def __init__(self, seed_path: Path, today: date, persist_path: Path | None = None):
        data = json.loads(Path(seed_path).read_text(encoding="utf-8"))
        self.today = today
        self._next = int(data["next_return_number"])
        self._returns: dict[str, dict] = {r["return_id"]: r for r in data["returns"]}
        self._fail_orders = set(data.get("service_faults", {}).get("create_return_unavailable_for_orders", []))
        self.force_unavailable = False  # toggled by tests to simulate an outage
        self._persist_path = persist_path

    # ---------- lookups ----------
    def get_return(self, return_id: str) -> dict:
        rid = (return_id or "").strip().upper()
        if not RETURN_ID_RE.match(rid):
            raise ValidationFailed(f"'{return_id}' is not a valid return ID (expected RET-123456)")
        if rid not in self._returns:
            raise NotFound(f"No return found with ID {rid}")
        return copy.deepcopy(self._returns[rid])

    def open_return_for_item(self, item_id: str) -> dict | None:
        for r in self._returns.values():
            if r["item_id"] == item_id and r["status"] not in ("closed", "rejected"):
                return copy.deepcopy(r)
        return None

    # ---------- write ----------
    def create_return(self, *, order_id: str, item_id: str, item_name: str, reason: str, resolution: str,
                      exchange_variant: str | None, pickup_date: date, refund_amount: int, fee: int) -> dict:
        if self.force_unavailable or order_id in self._fail_orders:
            raise ServiceUnavailable("Returns service is temporarily unavailable (simulated outage)")
        if self.open_return_for_item(item_id):
            raise Conflict(f"Item {item_id} already has an open return")
        rid = f"RET-{self._next}"
        self._next += 1
        record = {
            "return_id": rid, "order_id": order_id, "item_id": item_id, "item_name": item_name,
            "reason": reason, "resolution": resolution, "exchange_variant": exchange_variant,
            "pickup_date": pickup_date.isoformat(), "refund_amount": refund_amount, "fee": fee,
            "status": "pickup_scheduled", "created_on": self.today.isoformat(),
        }
        self._returns[rid] = record
        self._persist()
        return copy.deepcopy(record)

    def all_returns(self) -> list[dict]:
        return [copy.deepcopy(r) for r in self._returns.values()]

    def _persist(self) -> None:
        if self._persist_path is None:
            return
        self._persist_path.parent.mkdir(parents=True, exist_ok=True)
        self._persist_path.write_text(json.dumps(self.all_returns(), indent=2), encoding="utf-8")
