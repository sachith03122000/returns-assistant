"""Mock Order service (lookup only). Backed by data/orders.json."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from .errors import NotFound, ValidationFailed

ORDER_ID_RE = re.compile(r"^ORD-\d{5}$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


class OrderService:
    def __init__(self, orders_path: Path):
        data = json.loads(Path(orders_path).read_text(encoding="utf-8"))
        self._orders = {o["order_id"]: o for o in data["orders"]}

    @staticmethod
    def validate_order_id(order_id: str) -> str:
        oid = (order_id or "").strip().upper()
        if not ORDER_ID_RE.match(oid):
            raise ValidationFailed(f"'{order_id}' is not a valid order ID (expected format ORD-12345)")
        return oid

    @staticmethod
    def validate_phone(phone: str) -> str:
        digits = re.sub(r"\D", "", phone or "")
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if not PHONE_RE.match(digits):
            raise ValidationFailed(f"'{phone}' is not a valid 10-digit mobile number")
        return digits

    def get_order(self, order_id: str) -> dict:
        """Lookup by order ID. Raises ValidationFailed (bad format) or NotFound."""
        oid = self.validate_order_id(order_id)
        order = self._orders.get(oid)
        if order is None:
            raise NotFound(f"No order found with ID {oid}")
        return copy.deepcopy(order)

    def find_orders_by_phone(self, phone: str) -> list[dict]:
        """Lookup by registered phone number. Returns newest first. Raises NotFound when empty."""
        digits = self.validate_phone(phone)
        found = [copy.deepcopy(o) for o in self._orders.values() if o["phone"] == digits]
        if not found:
            raise NotFound("No orders are registered to that phone number")
        return sorted(found, key=lambda o: o["order_date"], reverse=True)

    @staticmethod
    def get_item(order: dict, item_id: str) -> dict:
        for item in order["items"]:
            if item["item_id"] == item_id:
                return item
        raise NotFound(f"Item {item_id} is not part of order {order['order_id']}")
