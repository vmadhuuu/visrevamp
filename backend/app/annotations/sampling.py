from __future__ import annotations

import math
from collections import Counter
from typing import Any


def _clean(value: Any) -> str:
    return str(value).strip()


def sample_cta_rows(
    rows: list[dict[str, Any]],
    source_name: str,
    max_rows: int,
) -> list[dict[str, Any]]:
    """Deterministically cover common, rare, lexical/numeric outlier, and spread values."""
    if max_rows <= 0 or not rows:
        return []
    nonempty = [
        (index, row, _clean(row.get(source_name, "")))
        for index, row in enumerate(rows)
        if _clean(row.get(source_name, ""))
    ]
    if len(nonempty) <= max_rows:
        return [row for _, row, _ in nonempty]

    counts = Counter(value.casefold() for _, _, value in nonempty)
    selected: list[int] = []

    def add(index: int) -> None:
        if index not in selected and len(selected) < max_rows:
            selected.append(index)

    # Common representatives.
    first_for_value: dict[str, int] = {}
    for index, _, value in nonempty:
        first_for_value.setdefault(value.casefold(), index)
    common = [
        item for item in sorted(counts.items(), key=lambda item: (-item[1], item[0])) if item[1] > 1
    ]
    for value, _ in common[:2]:
        add(first_for_value[value])

    # Rare categorical values.
    rare_added = 0
    for index, _, value in nonempty:
        if counts[value.casefold()] == 1:
            add(index)
            rare_added += 1
            if rare_added >= 2 or len(selected) >= max_rows:
                break

    # Lexical/string-length outliers.
    lexical = sorted(nonempty, key=lambda item: (len(item[2]), item[2].casefold(), item[0]))
    add(lexical[0][0])
    add(lexical[-1][0])

    # Numeric extremes when values can be parsed.
    numeric: list[tuple[float, int]] = []
    for index, _, value in nonempty:
        try:
            number = float(value.replace(",", ""))
            if math.isfinite(number):
                numeric.append((number, index))
        except ValueError:
            continue
    if numeric:
        numeric.sort()
        add(numeric[0][1])
        add(numeric[-1][1])

    # Coarse lexical/length cluster representatives.
    clusters: dict[tuple[str, int], int] = {}
    for index, _, value in nonempty:
        key = (value[0].casefold(), min(len(value) // 8, 4))
        clusters.setdefault(key, index)
    for key in sorted(clusters):
        add(clusters[key])
        if len(selected) >= max_rows:
            break

    # Evenly distributed rows fill any remaining capacity.
    if len(selected) < max_rows:
        step = (len(nonempty) - 1) / max(1, max_rows - len(selected))
        for position in range(max_rows):
            add(nonempty[round(position * step) % len(nonempty)][0])
            if len(selected) >= max_rows:
                break
    if len(selected) < max_rows:
        for index, _, _ in nonempty:
            add(index)
            if len(selected) >= max_rows:
                break

    return [rows[index] for index in selected]
