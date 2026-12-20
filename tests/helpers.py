"""Shared by the tests: a fixed day, and where a moment sits in a cut file."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Optional

DAY = datetime(2026, 6, 5, tzinfo=UTC)


def at(hour: int, minute: int = 0, second: float = 0.0) -> datetime:
    """An instant on the test day (UTC)."""
    return DAY + timedelta(hours=hour, minutes=minute, seconds=second)


def position_of(timeline: list[dict], starts: datetime, moment: datetime) -> Optional[float]:
    """Seconds into the cut file at which ``moment`` plays; None when it fell into a gap."""
    offset = (moment - starts).total_seconds()
    for entry in timeline:
        if entry["t"] <= offset < entry["t"] + entry["len"]:
            return entry["pos"] + (offset - entry["t"])
    return None
