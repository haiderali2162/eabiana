from __future__ import annotations

import pytest

from core.models import Bill
from core.remission import calculate_remission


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
