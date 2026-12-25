"""Assign remission reasons to bills: randomly or by amount criteria.

The helpers here are GUI-independent so they can be unit-tested headlessly.
Each function updates ``Bill.reason`` in place and returns the affected bills.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Iterable, Sequence

from core.models import Bill
from core.numbers import to_float


@dataclass(slots=True)
class ReasonRule:
    """Assign a reason to bills whose amount falls within a range."""

    reason: str
    min_amount: float | None = None
    max_amount: float | None = None

    def matches(self, amount: float) -> bool:
        if self.min_amount is not None and amount < self.min_amount:
            return False
        if self.max_amount is not None and amount > self.max_amount:
            return False
        return True

    def is_valid(self) -> bool:
        if not str(self.reason or "").strip():
            return False
        if self.min_amount is not None and self.min_amount < 0:
            return False
        if self.max_amount is not None and self.max_amount < 0:
            return False
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            return False
        return True

    def to_dict(self) -> dict:
        return {
            "reason": self.reason,
            "min_amount": self.min_amount,
            "max_amount": self.max_amount,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "ReasonRule":
        data = data or {}
        return cls(
            reason=str(data.get("reason") or ""),
            min_amount=float(data["min_amount"]) if data.get("min_amount") is not None else None,
            max_amount=float(data["max_amount"]) if data.get("max_amount") is not None else None,
        )


def _clean_reasons(reasons: Iterable[str]) -> list[str]:
    cleaned: list[str] = []
    for reason in reasons:
        value = str(reason or "").strip()
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned


def apply_random_reasons(
    bills: Iterable[Bill],
    reasons: Iterable[str],
    *,
    count: int | None = None,
    percent: float | None = None,
    rng: random.Random | None = None,
) -> list[Bill]:
    """Give random reasons to all bills or to a random subset.

    When ``count`` and ``percent`` are both omitted every bill gets its own
    random reason. Otherwise only the requested number/percentage of randomly
    chosen bills are updated. Existing reasons are overwritten.
    """
    bill_list = list(bills)
    pool = _clean_reasons(reasons)
    if not pool:
        raise ValueError("Add at least one reason first.")
    if count is not None and percent is not None:
        raise ValueError("Choose either a bill count or a bill percentage, not both.")
    if not bill_list:
        return []

    if count is None and percent is None:
        target = bill_list
    else:
        if percent is not None:
            pct = float(percent)
            if pct < 0 or pct > 100:
                raise ValueError("Bill percentage must be between 0 and 100.")
            size = int(round(len(bill_list) * pct / 100.0))
        else:
            size = int(count or 0)
        if size < 0:
            raise ValueError("Bill count cannot be negative.")
        size = min(size, len(bill_list))
        if size == 0:
            return []
        generator = rng or random.Random()
        target = generator.sample(bill_list, size)

    generator = rng or random.Random()
    for bill in target:
        bill.reason = generator.choice(pool)
    return list(target)


def apply_one_random_reason(
    bills: Iterable[Bill],
    reasons: Iterable[str],
    *,
    rng: random.Random | None = None,
) -> str | None:
    """Pick one reason at random and assign it to every bill."""
    bill_list = list(bills)
    pool = _clean_reasons(reasons)
    if not pool:
        raise ValueError("Add at least one reason first.")
    if not bill_list:
        return None
    generator = rng or random.Random()
    reason = generator.choice(pool)
    for bill in bill_list:
        bill.reason = reason
    return reason


def apply_reason_rules(bills: Iterable[Bill], rules: Sequence[ReasonRule]) -> list[Bill]:
    """Assign reasons by amount rules; the first matching rule wins.

    Bills that match no rule keep their existing reason.
    """
    rule_list = [rule for rule in rules]
    if not rule_list:
        raise ValueError("Add at least one reason rule.")
    for rule in rule_list:
        if not rule.is_valid():
            raise ValueError(f"Invalid reason rule for '{rule.reason or '(no reason)'}'.")

    affected: list[Bill] = []
    for bill in bills:
        amount = to_float(bill.amount)
        for rule in rule_list:
            if rule.matches(amount):
                bill.reason = str(rule.reason).strip()
                affected.append(bill)
                break
    return affected
