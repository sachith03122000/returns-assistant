"""Mock reverse-pickup scheduling service (capacity lookup + booking)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .errors import ValidationFailed


class PickupService:
    def __init__(self, slots_path: Path, today: date):
        data = json.loads(Path(slots_path).read_text(encoding="utf-8"))
        self.today = today
        self.window_days: int = data["window_days"]
        self.no_pickup_weekdays: list[str] = data["no_pickup_weekdays"]
        self._capacity: dict[str, int] = dict(data["capacity"])

    def check(self, day: date) -> dict:
        """Validate a pickup date. Returns {"ok": bool, "reason": str|None, "clause": "RP-7"}."""
        if day <= self.today:
            return {"ok": False, "reason": "past_or_today", "clause": "RP-7"}
        if day > self.today + timedelta(days=self.window_days):
            return {"ok": False, "reason": "too_far", "clause": "RP-7"}
        if day.strftime("%A") in self.no_pickup_weekdays:
            return {"ok": False, "reason": "no_service_day", "clause": "RP-7"}
        if self._capacity.get(day.isoformat(), 0) <= 0:
            return {"ok": False, "reason": "full", "clause": "RP-7"}
        return {"ok": True, "reason": None, "clause": "RP-7"}

    def available_dates(self, near: date | None = None, limit: int = 3) -> list[date]:
        """Bookable dates, closest to `near` first (or earliest first)."""
        candidates = [self.today + timedelta(days=i) for i in range(1, self.window_days + 1)]
        ok = [d for d in candidates if self.check(d)["ok"]]
        if near is not None:
            ok.sort(key=lambda d: (abs((d - near).days), d))
        return ok[:limit]

    def book(self, day: date) -> None:
        status = self.check(day)
        if not status["ok"]:
            raise ValidationFailed(f"Pickup on {day.isoformat()} is not available ({status['reason']})")
        self._capacity[day.isoformat()] -= 1

    def release(self, day: date) -> None:
        self._capacity[day.isoformat()] = self._capacity.get(day.isoformat(), 0) + 1
