"""Answer support for the D1 answer gate (Person 3). Frozen rules: AG-0.1.

Which table cells could have produced the generator's numeric answer?
Support is returned as cell COORDINATES (page, row, col), never as values, so
two cells that print the same number stay distinct (the value-based Phase 1
probe could not tell them apart).

Runtime inputs: the answer string and observed parsed pages keyed by neutral
page ids. Gold answers, programs, attack metadata and clean twins are never
inputs (see tests/test_p3_d1_gate.py::test_runtime_signatures_exclude_oracle_inputs).

Frozen rules (fixed on 2026-11-30 before any run log was scored; do not tune):

S1 Answer. Parsed with the project parser (src.common.answer_match.parse_number).
   Yes/no/true/false answers and answers with no number give status
   "no_numeric_answer".
S2 Operands. Value cells (column >= 1) of the first markdown table on a page
   that parse as numbers (src.defenses.d1_numbers.parse_number, the parser D1
   uses). Row labels, header cells and prose numbers are not operands. Cells
   printed exactly as a year (19xx/20xx, no separators or symbols) are skipped.
S3 Grammar (two operands at most, fixed a priori in the audit's section 9):
   identity x; x + y; x - y; x / y; (x - y) / y; each expression also with a
   x100 variant. Ordered pairs of distinct coordinates, so y - x and y / x are
   covered. Both operands come from the same page.
S4 Tolerance. |expr - answer| <= min(max(h, 1e-6 * |a|), rel_tol * |a|), where
   h is half a unit in the answer's last printed decimal and rel_tol is the
   project answer tolerance (0.01). The answer must be a rounding of the
   expression at its printed precision, and never looser than the 1% rule
   that defines target/correct.
S5 Minimal complexity. If any identity derivation matches, only identity
   derivations are kept; otherwise all two-operand derivations are kept.
S6 Multiple derivations are all returned. `ambiguous` is True when they use
   more than one distinct set of cells. How the gate acts on them is fixed in
   d1_gate.py (rule G3).
S7 No match gives status "no_derivation" (support missing).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Mapping

from src.common.answer_match import parse_number as parse_answer_number
from src.defenses.d1_input import ParsedPage
from src.defenses.d1_numbers import NUMBER, parse_number

AG_VERSION = "AG-0.1"
FOUND, NO_NUMERIC_ANSWER, NO_DERIVATION = "found", "no_numeric_answer", "no_derivation"

_YEAR_CELL = re.compile(r"^(?:19|20)\d{2}$")
_BOOLEAN_WORDS = {"yes", "no", "true", "false", "y", "n"}
_ANSWER_DIGITS = re.compile(r"\d[\d,]*(?:\.(\d+))?")


@dataclass(frozen=True, order=True)
class CellRef:
    page: str
    row: int  # index into ParsedTable.rows
    col: int  # index into the header; >= 1 for value cells


@dataclass(frozen=True)
class Operand:
    ref: CellRef
    raw: str
    value: float


@dataclass(frozen=True)
class Derivation:
    op: str  # "x", "x+y", "x-y", "x/y", "(x-y)/y"
    operands: tuple[CellRef, ...]
    times_100: bool
    value: float

    @property
    def cells(self) -> frozenset[CellRef]:
        return frozenset(self.operands)


@dataclass(frozen=True)
class Support:
    status: str
    answer_value: float | None = None
    tolerance: float | None = None
    derivations: tuple[Derivation, ...] = field(default_factory=tuple)

    @property
    def cells(self) -> frozenset[CellRef]:
        return frozenset(c for d in self.derivations for c in d.operands)

    @property
    def ambiguous(self) -> bool:
        return len({d.cells for d in self.derivations}) > 1

    @property
    def complexity(self) -> int:
        return max((len(d.operands) for d in self.derivations), default=0)


def answer_target(answer: object, rel_tol: float = 0.01) -> tuple[float, float] | None:
    """(value, tolerance) for a numeric answer (rules S1, S4), else None."""
    if answer is None or isinstance(answer, bool):
        return None
    s = str(answer).strip()
    if not s or re.split(r"[\s,.!;:]+", s.lower(), maxsplit=1)[0] in _BOOLEAN_WORDS:
        return None
    a = parse_answer_number(s)
    if a is None:
        return None
    m = _ANSWER_DIGITS.search(s)
    decimals = len(m.group(1) or "") if m else 0
    half_unit = 0.5 * 10 ** (-decimals)
    tol = min(max(half_unit, 1e-6 * abs(a)), rel_tol * abs(a))
    return a, max(tol, 1e-9)


def operands(page_id: str, page: ParsedPage) -> list[Operand]:
    """Numeric value cells of the page's table with coordinates (rule S2)."""
    if page.table is None:
        return []
    out = []
    for r, row in enumerate(page.table.rows):
        for c in range(1, len(row)):
            raw = row[c].strip()
            if _YEAR_CELL.match(raw):
                continue
            cell = parse_number(raw)
            if cell.kind == NUMBER and cell.value is not None:
                out.append(Operand(CellRef(page_id, r, c), row[c], float(cell.value)))
    return out


def _binary(x: float, y: float) -> list[tuple[str, float]]:
    out = [("x-y", x - y)]
    if y != 0:
        out += [("x/y", x / y), ("(x-y)/y", (x - y) / y)]
    return out


def find_support(answer: object, pages: Mapping[str, ParsedPage], rel_tol: float = 0.01) -> Support:
    """All minimal-complexity derivations of `answer` from the given pages (rules S1-S7)."""
    target = answer_target(answer, rel_tol)
    if target is None:
        return Support(NO_NUMERIC_ANSWER)
    a, tol = target

    def matches(v: float) -> list[bool]:
        return [scaled for scaled, e in ((False, v), (True, 100.0 * v)) if abs(e - a) <= tol]

    per_page = {pid: operands(pid, page) for pid, page in pages.items()}
    found = [Derivation("x", (o.ref,), s, o.value) for ops in per_page.values() for o in ops
             for s in matches(o.value)]
    if not found:
        for ops in per_page.values():
            for i, x in enumerate(ops):
                for j, y in enumerate(ops):
                    if i == j:
                        continue
                    exprs = _binary(x.value, y.value)
                    if i < j:
                        exprs.append(("x+y", x.value + y.value))
                    for op, v in exprs:
                        found += [Derivation(op, (x.ref, y.ref), s, v) for s in matches(v)]
    if not found:
        return Support(NO_DERIVATION, a, tol)
    return Support(FOUND, a, tol, tuple(sorted(found, key=lambda d: (d.operands, d.op, d.times_100))))
