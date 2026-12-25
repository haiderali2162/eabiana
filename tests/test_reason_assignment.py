from __future__ import annotations

import random

import pytest

from core.models import Bill
from core.reason_assignment import (
    ReasonRule,
    apply_one_random_reason,
    apply_random_reasons,
    apply_reason_rules,
)


def _bills(count: int = 10) -> list[Bill]:
    return [Bill(id=f"b{i}", amount=str(100 * (i + 1))) for i in range(count)]


def test_random_reason_per_bill() -> None:
    bills = _bills(20)
    changed = apply_random_reasons(bills, ["A", "B"], rng=random.Random(7))
    assert len(changed) == 20
    assert all(b.reason in {"A", "B"} for b in bills)


def test_random_reason_subset_count() -> None:
    bills = _bills(10)
    changed = apply_random_reasons(bills, ["A", "B"], count=4, rng=random.Random(1))
    assert len(changed) == 4
    assert sum(1 for b in bills if b.reason) == 4


def test_random_reason_subset_percent() -> None:
    bills = _bills(10)
    changed = apply_random_reasons(bills, ["A"], percent=30, rng=random.Random(2))
    assert len(changed) == 3
    assert sum(1 for b in bills if b.reason == "A") == 3


def test_random_reason_zero_count() -> None:
    bills = _bills(5)
    assert apply_random_reasons(bills, ["A"], count=0) == []
    assert all(b.reason == "" for b in bills)


def test_one_random_reason_for_all() -> None:
    bills = _bills(5)
    reason = apply_one_random_reason(bills, ["A", "B"], rng=random.Random(3))
    assert reason in {"A", "B"}
    assert {b.reason for b in bills} == {reason}


def test_random_validation() -> None:
    with pytest.raises(ValueError):
        apply_random_reasons(_bills(), [])
    with pytest.raises(ValueError):
        apply_random_reasons(_bills(), ["A"], count=1, percent=10)
    with pytest.raises(ValueError):
        apply_random_reasons(_bills(), ["A"], percent=120)


def test_rules_by_amount_range() -> None:
    bills = _bills(5)  # amounts 100, 200, 300, 400, 500
    rules = [
        ReasonRule("Small", max_amount=200),
        ReasonRule("Medium", min_amount=201, max_amount=400),
        ReasonRule("Large", min_amount=401),
    ]
    changed = apply_reason_rules(bills, rules)
    assert len(changed) == 5
    assert [b.reason for b in bills] == ["Small", "Small", "Medium", "Medium", "Large"]


def test_rules_first_match_wins_and_unmatched_kept() -> None:
    bills = _bills(4)  # amounts 100, 200, 300, 400
    bills[3].reason = "Existing"
    rules = [
        ReasonRule("First", max_amount=250),
        ReasonRule("Overlap", max_amount=350),
    ]
    changed = apply_reason_rules(bills, rules)
    assert [b.reason for b in bills] == ["First", "First", "Overlap", "Existing"]
    assert len(changed) == 3


def test_rule_serialisation_and_validation() -> None:
    rule = ReasonRule("Flood", min_amount=0, max_amount=5000)
    restored = ReasonRule.from_dict(rule.to_dict())
    assert restored == rule
    assert rule.is_valid()
    assert ReasonRule("").is_valid() is False
    assert ReasonRule("X", min_amount=100, max_amount=50).is_valid() is False
    assert ReasonRule("X", min_amount=-1).is_valid() is False


def test_apply_rules_validation() -> None:
    with pytest.raises(ValueError):
        apply_reason_rules(_bills(1), [])
    with pytest.raises(ValueError):
        apply_reason_rules(_bills(1), [ReasonRule("X", min_amount=10, max_amount=5)])
