from __future__ import annotations

from collections import Counter

import pytest

from core.models import Bill
from core.remission import MouzaLimit, calculate_remission


def _bills(count: int = 150) -> list[Bill]:
    return [
        Bill(id=f"b{i}", amount=str(1000 + (i * 37) % 5000), mouza="M1" if i < 100 else "M2")
        for i in range(count)
    ]


def test_absolute_amount_and_count() -> None:
    result = calculate_remission(_bills(), amount=200000, count=50)
    assert result.selected_count == 50
    assert result.amount_accuracy > 0.9
    assert abs(result.selected_amount - 200000) < 20000


def test_percentage_amount_and_count() -> None:
    result = calculate_remission(_bills(), amount_percent=50, count_percent=30)
    assert result.target_count == 45
    assert result.selected_count == 45
    assert result.count_accuracy == 1.0
    assert result.amount_accuracy > 0.9


def test_count_is_estimated_when_not_given() -> None:
    result = calculate_remission(_bills(), amount=200000)
    assert result.target_count > 0
    assert result.selected_count == result.target_count
    assert result.amount_accuracy > 0.9


def test_exact_simple_case() -> None:
    bills = [Bill(id=f"x{i}", amount="100") for i in range(10)]
    result = calculate_remission(bills, amount=300, count=3)
    assert result.selected_count == 3
    assert result.selected_amount == 300


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"amount": 10, "amount_percent": 5},
        {"amount": 10, "count": 2, "count_percent": 5},
    ],
)
def test_invalid_targets(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        calculate_remission(_bills(10), **kwargs)


def test_empty_bills() -> None:
    with pytest.raises(ValueError):
        calculate_remission([], amount=10)


def _two_mouzas() -> list[Bill]:
    return (
        [Bill(id=f"a{i}", amount="100", mouza="A") for i in range(100)]
        + [Bill(id=f"b{i}", amount="100", mouza="B") for i in range(50)]
    )


def test_mouza_limits_cap_bills() -> None:
    limits = {"A": MouzaLimit(max_bills=60), "B": MouzaLimit(max_bills=20)}
    result = calculate_remission(_two_mouzas(), amount=9000, count=90, mouza_limits=limits)
    counts = Counter(b.mouza for b in result.selected)
    assert counts["A"] <= 60
    assert counts["B"] <= 20
    assert result.selected_count <= 80


def test_mouza_limits_percentage_and_amount() -> None:
    limits = {"A": MouzaLimit(bills_percent=50, amount_percent=50)}
    result = calculate_remission(_two_mouzas(), amount=10000, count=100, mouza_limits=limits)
    a_selected = [b for b in result.selected if b.mouza == "A"]
    assert len(a_selected) <= 50
    assert sum(float(b.amount) for b in a_selected) <= 5001


def test_mouza_limit_serialisation() -> None:
    limit = MouzaLimit(max_bills=10, bills_percent=25.5, max_amount=5000, amount_percent=40)
    restored = MouzaLimit.from_dict(limit.to_dict())
    assert restored == limit
    assert MouzaLimit().is_empty() is True
    assert limit.is_empty() is False
