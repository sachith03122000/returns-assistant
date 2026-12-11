"""Mock Inventory service: stock lookup for exchanges and size normalisation."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .errors import NotFound


class InventoryService:
    def __init__(self, inventory_path: Path):
        data = json.loads(Path(inventory_path).read_text(encoding="utf-8"))
        self._stock: dict[str, dict[str, int]] = data["stock"]
        self._size_orders: dict[str, list[str]] = data["size_orders"]

    def variants(self, sku: str) -> dict[str, int]:
        if sku not in self._stock:
            raise NotFound(f"Unknown SKU {sku}")
        return dict(self._stock[sku])

    def stock_for(self, sku: str, variant: str) -> int:
        return self.variants(sku).get(variant, 0)

    def in_stock_variants(self, sku: str, exclude: str | None = None) -> list[str]:
        return [v for v, n in self.variants(sku).items() if n > 0 and v != exclude]

    def normalise_size(self, sku: str, raw: str) -> str | None:
        """Map user text such as '10', 'uk10', 'large', 'xl' to a variant of this SKU, or None."""
        if not raw:
            return None
        token = raw.strip().upper().replace("SIZE", "").strip()
        words = {"EXTRA SMALL": "XS", "SMALL": "S", "MEDIUM": "M", "LARGE": "L", "EXTRA LARGE": "XL",
                 "DOUBLE XL": "XXL", "2XL": "XXL"}
        token = words.get(token, token)
        token = re.sub(r"^UK\s*", "", token)
        for variant in self.variants(sku):
            v = re.sub(r"^UK\s*", "", variant.upper())
            if v == token:
                return variant
        return None

    def relative_size(self, category: str, current: str, step: int) -> str | None:
        """'one size bigger' -> step=+1. Uses the category size order."""
        order = self._size_orders.get(category)
        if not order or current not in order:
            return None
        idx = order.index(current) + step
        if 0 <= idx < len(order):
            return order[idx]
        return None

    def reserve(self, sku: str, variant: str) -> None:
        """Decrement stock when an exchange is booked (simulated write)."""
        if self._stock.get(sku, {}).get(variant, 0) <= 0:
            raise NotFound(f"{sku} {variant} is out of stock")
        self._stock[sku][variant] -= 1
