"""Dialogue state (frame) for one conversation, serialisable to JSON for persistence."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

# Slots in the order the assistant asks for them.
SLOT_ORDER = ["order_id", "item_id", "reason", "resolution", "exchange_variant", "pickup_date"]

# Dependency graph used when the user corrects an earlier answer:
# changing a key invalidates (clears) the listed slots / derived facts, which are then re-checked.
DEPENDENCIES: dict[str, list[str]] = {
    "order_id": ["item_id", "eligibility", "resolution", "exchange_variant", "quote"],
    "item_id": ["eligibility", "resolution", "exchange_variant", "quote"],
    "reason": ["eligibility", "quote"],            # resolution kept but re-validated against new options
    "resolution": ["exchange_variant", "quote"],
    "exchange_variant": [],
    "pickup_date": [],
}

PHASES = ["collecting", "await_order_choice", "await_item_choice", "await_confirmation", "completed", "closed"]


@dataclass
class DialogueState:
    session_id: str
    phase: str = "collecting"
    active: bool = False                 # a return flow is in progress
    awaiting: str | None = None          # slot or decision the last question asked for
    offered: list = field(default_factory=list)  # numbered options shown with the last question
    # ---- slots (user-provided, validated) ----
    order_id: str | None = None
    phone: str | None = None
    item_id: str | None = None
    reason: str | None = None
    resolution: str | None = None
    exchange_variant: str | None = None
    pickup_date: str | None = None       # ISO date
    # ---- facts derived from mock services (never from the user) ----
    order: dict | None = None
    item: dict | None = None
    candidate_orders: list[dict] = field(default_factory=list)
    eligibility: dict | None = None
    quote: dict | None = None
    prev_quote: dict | None = None      # quote before a correction, to report what changed
    # ---- outcome ----
    result: dict | None = None           # the record returned by ReturnsService.create_return
    completed_returns: list[str] = field(default_factory=list)
    # ---- bookkeeping ----
    turn: int = 0
    corrections: list[dict] = field(default_factory=list)
    reprompts: dict = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DialogueState":
        return cls(**data)

    @property
    def pickup(self) -> date | None:
        return date.fromisoformat(self.pickup_date) if self.pickup_date else None

    def clear(self, key: str) -> None:
        setattr(self, key, None)
        if key == "item_id":
            self.item = None
        if key == "order_id":
            self.order = None

    def reset_flow(self) -> None:
        keep = {"session_id": self.session_id, "turn": self.turn, "history": self.history,
                "completed_returns": self.completed_returns}
        fresh = DialogueState(**keep)  # type: ignore[arg-type]
        self.__dict__.update(fresh.__dict__)

    def summary(self) -> dict:
        """Compact, user-reviewable view of the request (shown in the UI side panel)."""
        return {
            "phase": self.phase, "awaiting": self.awaiting, "order_id": self.order_id,
            "item": self.item["name"] if self.item else None, "reason": self.reason,
            "resolution": self.resolution, "exchange_variant": self.exchange_variant,
            "pickup_date": self.pickup_date,
            "eligible": None if self.eligibility is None else self.eligibility.get("eligible"),
            "refund_amount": self.quote["amount"] if self.quote else None,
            "fee": self.quote["fee"] if self.quote else None,
            "return_id": self.result["return_id"] if self.result else None,
        }
