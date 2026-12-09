"""Remission calculator.

Given a list of bills, pick an approximate subset whose total amount and bill
count match the requested goals. Goals can be given as absolute values or as
percentages of the loaded bills. The result is intentionally approximate: a
sliding window over sorted amounts is refined with local swaps.
"""

from __future__ import annotations

import bisect
import heapq
from dataclasses import dataclass
from typing import Iterable

from core.models import Bill
from core.numbers import to_float


@dataclass(slots=True)
class RemissionResult:
    selected: list[Bill]
    remaining: list[Bill]
    target_amount: float
    target_count: int
    total_amount: float
    total_count: int

    @property
    def selected_amount(self) -> float:
        return sum(to_float(b.amount) for b in self.selected)

    @property
    def selected_count(self) -> int:
        return len(self.selected)

    @property
    def remaining_amount(self) -> float:
        return self.total_amount - self.selected_amount

    @property
    def amount_accuracy(self) -> float:
        if self.target_amount <= 0:
            return 1.0 if self.selected_amount <= 0 else 0.0
        return max(0.0, 1.0 - abs(self.selected_amount - self.target_amount) / self.target_amount)

    @property
    def count_accuracy(self) -> float:
        if self.target_count <= 0:
            return 1.0 if self.selected_count == 0 else 0.0
        return max(0.0, 1.0 - abs(self.selected_count - self.target_count) / self.target_count)


def calculate_remission(
    bills: Iterable[Bill],
    *,
    amount: float | None = None,
    amount_percent: float | None = None,
    count: int | None = None,
    count_percent: float | None = None,
) -> RemissionResult:
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills available for the remission calculation")
    if amount is not None and amount_percent is not None:
        raise ValueError("Choose either an amount or an amount percentage, not both")
    if amount is None and amount_percent is None:
        raise ValueError("Enter a remission amount or percentage")
    if count is not None and count_percent is not None:
        raise ValueError("Choose either a bill count or a bill percentage, not both")

    total_count = len(bill_list)
    amounts = [max(0.0, to_float(b.amount)) for b in bill_list]
    total_amount = sum(amounts)

    if amount is not None:
        target_amount = max(0.0, float(amount))
    else:
        target_amount = total_amount * max(0.0, float(amount_percent or 0)) / 100.0
    target_amount = min(target_amount, total_amount)

    if count is not None:
        target_count = int(count)
    elif count_percent is not None:
        target_count = int(round(total_count * max(0.0, float(count_percent)) / 100.0))
    else:
        average = (total_amount / total_count) if total_count else 0.0
        target_count = int(round(target_amount / average)) if average > 0 else 0
    target_count = max(0, min(target_count, total_count))

    if target_count == 0:
        selected_indices: set[int] = set()
    elif target_count >= total_count:
        selected_indices = set(range(total_count))
    else:
        selected_indices = _select_subset(amounts, target_amount, target_count)

    selected = [bill for index, bill in enumerate(bill_list) if index in selected_indices]
    remaining = [bill for index, bill in enumerate(bill_list) if index not in selected_indices]
    return RemissionResult(
        selected=selected,
        remaining=remaining,
        target_amount=target_amount,
        target_count=target_count,
        total_amount=total_amount,
        total_count=total_count,
    )


def _select_subset(amounts: list[float], target_amount: float, k: int) -> set[int]:
    n = len(amounts)
    order = sorted(range(n), key=lambda i: amounts[i])

    # 1) Best contiguous window of exactly k bills in sorted order.
    prefix = [0.0]
    for index in order:
        prefix.append(prefix[-1] + amounts[index])

    best_start = 0
    best_diff = float("inf")
    for start in range(0, n - k + 1):
        window_sum = prefix[start + k] - prefix[start]
        diff = abs(window_sum - target_amount)
        if diff < best_diff:
            best_diff = diff
            best_start = start

    selected: set[int] = {order[i] for i in range(best_start, best_start + k)}
    current_sum = sum(amounts[i] for i in selected)

    # 2) Local refinement by swapping selected extremes with nearby unselected bills.
    all_sorted = sorted((amounts[i], i) for i in range(n))
    all_values = [pair[0] for pair in all_sorted]

    max_heap = [(-amounts[i], i) for i in selected]
    min_heap = [(amounts[i], i) for i in selected]
    heapq.heapify(max_heap)
    heapq.heapify(min_heap)

    for _ in range(200):
        while max_heap and max_heap[0][1] not in selected:
            heapq.heappop(max_heap)
        while min_heap and min_heap[0][1] not in selected:
            heapq.heappop(min_heap)
        if not max_heap or not min_heap:
            break

        diff = current_sum - target_amount
        if abs(diff) <= max(1.0, target_amount * 0.002):
            break

        if diff > 0:
            extreme_amount, extreme_index = -max_heap[0][0], max_heap[0][1]
            desired = extreme_amount - diff
            candidates = _nearby_unselected(all_sorted, all_values, desired, selected, extreme_index, extreme_amount, want_lower=True)
            best_candidate: tuple[float, int] | None = None
            best_improvement = 0.0
            for cand_amount, cand_index in candidates:
                new_diff = abs(diff - (extreme_amount - cand_amount))
                improvement = abs(diff) - new_diff
                if improvement > best_improvement:
                    best_improvement = improvement
                    best_candidate = (cand_amount, cand_index)
            if best_candidate is None:
                break
            candidate_amount, candidate_index = best_candidate
        else:
            extreme_amount, extreme_index = min_heap[0]
            desired = extreme_amount - diff
            candidates = _nearby_unselected(all_sorted, all_values, desired, selected, extreme_index, extreme_amount, want_lower=False)
            best_candidate = None
            best_improvement = 0.0
            for cand_amount, cand_index in candidates:
                new_diff = abs(diff + (cand_amount - extreme_amount))
                improvement = abs(diff) - new_diff
                if improvement > best_improvement:
                    best_improvement = improvement
                    best_candidate = (cand_amount, cand_index)
            if best_candidate is None:
                break
            candidate_amount, candidate_index = best_candidate

        selected.remove(extreme_index)
        selected.add(candidate_index)
        current_sum += candidate_amount - extreme_amount
        heapq.heappush(max_heap, (-candidate_amount, candidate_index))
        heapq.heappush(min_heap, (candidate_amount, candidate_index))

    return selected


def _nearby_unselected(
    all_sorted: list[tuple[float, int]],
    all_values: list[float],
    desired: float,
    selected: set[int],
    exclude_index: int,
    extreme_amount: float,
    want_lower: bool,
    radius: int = 12,
) -> list[tuple[float, int]]:
    pos = bisect.bisect_left(all_values, desired)
    found: list[tuple[float, int]] = []
    left = pos - 1
    right = pos
    while len(found) < radius and (left >= 0 or right < len(all_sorted)):
        for index in (left, right):
            if 0 <= index < len(all_sorted):
                amount, bill_index = all_sorted[index]
                if bill_index in selected or bill_index == exclude_index:
                    continue
                if want_lower and amount >= extreme_amount:
                    continue
                if (not want_lower) and amount <= extreme_amount:
                    continue
                found.append((amount, bill_index))
        left -= 1
        right += 1
    return found
