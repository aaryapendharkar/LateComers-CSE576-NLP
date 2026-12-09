"""Finds the totals and subtotals in a table and figures out which cells feed into each one, so an edit can update everything that depends on it."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from .numbers import parse_cell

Cell = tuple[int, int]

_KEYWORDS = ("total", "net", "sum", "subtotal")
_MAX_GROUP = 6


@dataclass
class TotalRelation:
    total: Cell
    parts: list[Cell]
    axis: str
    found_by: str
    sign: list[int] = field(default_factory=list)


def _has_keyword(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in _KEYWORDS)


def _grid_values(grid: list[list[str]]) -> list[list[float | None]]:
    out = []
    for row in grid:
        parsed = []
        for cell in row:
            p = parse_cell(cell)
            parsed.append(p.value if p is not None else None)
        out.append(parsed)
    return out


def _close(a: float, b: float, rel_tol: float, abs_tol: float) -> bool:
    return abs(a - b) <= max(rel_tol * abs(b), abs_tol)


def _find_column_totals(grid: list[list[str]], values: list[list[float | None]],
                         rel_tol: float, abs_tol: float) -> list[TotalRelation]:
    n_rows, n_cols = len(grid), max((len(r) for r in grid), default=0)
    found: list[TotalRelation] = []

    for col in range(1, n_cols):
        for total_row in range(2, n_rows):
            total_val = values[total_row][col] if col < len(values[total_row]) else None
            if total_val is None:
                continue
            candidates = [r for r in range(1, total_row)
                          if col < len(values[r]) and values[r][col] is not None]
            if not candidates:
                continue

            label_match = _has_keyword(grid[total_row][0])


            if _close(sum(values[r][col] for r in candidates), total_val, rel_tol, abs_tol):
                found.append(TotalRelation(
                    total=(total_row, col), parts=[(r, col) for r in candidates],
                    axis="column", found_by="both" if label_match else "arithmetic",
                    sign=[1] * len(candidates),
                ))
                continue


            if label_match and len(candidates) <= _MAX_GROUP:
                for size in range(2, len(candidates) + 1):
                    hit = None
                    for combo in combinations(candidates, size):
                        if _close(sum(values[r][col] for r in combo), total_val, rel_tol, abs_tol):
                            hit = combo
                            break
                    if hit:
                        found.append(TotalRelation(
                            total=(total_row, col), parts=[(r, col) for r in hit],
                            axis="column", found_by="both", sign=[1] * len(hit),
                        ))
                        break


    return found


def _find_row_totals(grid: list[list[str]], values: list[list[float | None]],
                      rel_tol: float, abs_tol: float) -> list[TotalRelation]:
    n_rows, n_cols = len(grid), max((len(r) for r in grid), default=0)
    found: list[TotalRelation] = []

    for col in range(1, n_cols):
        header_match = _has_keyword(grid[0][col]) if col < len(grid[0]) else False
        per_row: list[tuple[int, list[int]]] = []

        for row in range(1, n_rows):
            total_val = values[row][col] if col < len(values[row]) else None
            if total_val is None:
                continue
            others = [c for c in range(1, len(values[row])) if c != col and values[row][c] is not None]
            if len(others) < 2:
                continue
            if _close(sum(values[row][c] for c in others), total_val, rel_tol, abs_tol):
                per_row.append((row, others))

        if not per_row:
            continue
        if not header_match and len(per_row) < 2:
            continue

        for row, others in per_row:
            found.append(TotalRelation(
                total=(row, col), parts=[(row, c) for c in others],
                axis="row", found_by="both" if header_match else "arithmetic",
                sign=[1] * len(others),
            ))
    return found


def find_totals(table: dict[str, Any], rel_tol: float = 0.005, abs_tol: float = 1.0) -> list[TotalRelation]:
    grid = [table["header"]] + table["rows"]
    values = _grid_values(grid)
    return (_find_column_totals(grid, values, rel_tol, abs_tol)
            + _find_row_totals(grid, values, rel_tol, abs_tol))


def dependents(cell: Cell, relations: list[TotalRelation]) -> list[Cell]:
    changed = {cell}
    result: list[Cell] = []
    progress = True
    while progress:
        progress = False
        for rel in relations:
            if rel.total in changed:
                continue
            if any(p in changed for p in rel.parts):
                result.append(rel.total)
                changed.add(rel.total)
                progress = True
    return result
