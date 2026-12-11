"""Facade that wires all mock services together from the data directory."""
from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings, get_settings
from ..policy.engine import PolicyEngine
from ..policy.retriever import PolicyRetriever
from .inventory import InventoryService
from .orders import OrderService
from .pickup import PickupService
from .returns import ReturnsService


@dataclass
class Backend:
    settings: Settings
    orders: OrderService
    inventory: InventoryService
    pickup: PickupService
    returns: ReturnsService
    policy: PolicyEngine
    retriever: PolicyRetriever

    @classmethod
    def from_settings(cls, settings: Settings | None = None, persist: bool = False) -> "Backend":
        s = settings or get_settings()
        d = s.data_dir
        return cls(
            settings=s,
            orders=OrderService(d / "orders.json"),
            inventory=InventoryService(d / "inventory.json"),
            pickup=PickupService(d / "pickup_slots.json", today=s.reference_date),
            returns=ReturnsService(d / "returns_seed.json", today=s.reference_date,
                                   persist_path=(s.runtime_dir / "returns.json") if persist else None),
            policy=PolicyEngine(d / "policy" / "policy_rules.json", today=s.reference_date),
            retriever=PolicyRetriever(d / "policy" / "returns_policy.md"),
        )
