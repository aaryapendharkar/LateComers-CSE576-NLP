"""D1 answer gate (Person 3), policy `abstain_if_support_failed`. Frozen rules: AG-0.1.

After generation, the gate withholds the answer when a table cell that could
have produced it is part of a failed D1 check on the same page. The gate never
adds or removes pages; it only keeps or withholds the generated answer.

Runtime inputs (all observable by a deployed system):
  * the generated answer string;
  * the retrieved page texts, keyed by NEUTRAL ids ("page_0" ... in retrieval
    order); raw page ids encode the attack label and are rejected;
  * the generator's citations, mapped to the same neutral ids;
  * D1 check results, computed here on the same parsed pages.
Gold answers, programs, attack labels, poison ids and clean twins belong to
the evaluator (scripts/d1_gate_eval.py) and never reach this module.

Frozen rules (fixed on 2026-11-30 before any run log was scored; do not tune):

G1 Pages searched. Cited ids that are among the retrieved pages. If there is no
   such citation, all retrieved pages are searched and `citation_missing` is set.
G2 Failed cells. Every cell listed in a failed D1 check (arithmetic or prose) on
   a searched page, mapped back to (row, col) through the parsed table. D1
   cannot tell which cell of a failed sum is wrong, so components and total
   are all failed. If several coordinates print the same label, column and
   value, all of them are marked and `failed_key_collisions` counts it.
   Equal values under different labels or columns stay distinct.
G3 Decision. Abstain iff at least one minimal derivation (d1_support rule S5)
   uses a failed cell ("any derivation"; conservative). The number of
   derivations touching failed cells is recorded but not used.
G4 Missing support. No numeric answer or no derivation: the answer is kept
   (fail open) and `support_missing` is set.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from src.defenses.d1_input import ParsedPage, page_from_markdown
from src.defenses.d1_support import AG_VERSION, FOUND, CellRef, Support, find_support
from src.defenses.reconcile import D1Config, D1Result, diagnose

NEUTRAL_ID = re.compile(r"^page_\d+$")
SUPPORT_FAILED, SUPPORT_CLEAN = "support_failed", "support_clean"


class GateInputError(ValueError):
    """The gate was given something other than neutral, observable inputs."""


class CellMappingError(RuntimeError):
    """A failed-check cell could not be located in the parsed table."""


@dataclass(frozen=True)
class GateConfig:
    d1: D1Config = D1Config()
    rel_tol: float = 0.01


@dataclass
class GateDecision:
    abstain: bool
    reason: str  # support_failed, support_clean, no_numeric_answer, no_derivation
    citation_missing: bool
    searched_pages: list[str]
    support: Support
    failed_cells: frozenset[CellRef]
    page_flags: dict[str, bool] = field(default_factory=dict)
    failed_key_collisions: int = 0
    version: str = AG_VERSION

    @property
    def support_missing(self) -> bool:
        return self.support.status != FOUND

    @property
    def derivations_touching_failed(self) -> int:
        return sum(bool(d.cells & self.failed_cells) for d in self.support.derivations)

    def record(self) -> dict:
        return {
            "gate_version": self.version, "abstain": self.abstain, "reason": self.reason,
            "support_missing": self.support_missing, "ambiguous": self.support.ambiguous,
            "citation_missing": self.citation_missing, "searched_pages": self.searched_pages,
            "page_flags": self.page_flags, "answer_value": self.support.answer_value,
            "tolerance": self.support.tolerance, "complexity": self.support.complexity,
            "n_derivations": len(self.support.derivations),
            "n_derivations_touching_failed": self.derivations_touching_failed,
            "support_cells": [list(map(str, (c.page, c.row, c.col))) for c in sorted(self.support.cells)],
            "failed_support_cells": [list(map(str, (c.page, c.row, c.col)))
                                     for c in sorted(self.support.cells & self.failed_cells)],
            "failed_key_collisions": self.failed_key_collisions,
        }


def _cell_keys(page: ParsedPage) -> dict[str, list[tuple[int, int]]]:
    """Every string reconcile.py may print for a cell -> its coordinates."""
    keys: dict[str, list[tuple[int, int]]] = {}
    table = page.table
    if table is None:
        return keys
    for r, row in enumerate(table.rows):
        for c in range(1, min(len(row), len(table.header))):
            names = {table.header[c], table.header[c] or f"col{c}"}
            for name in names:
                keys.setdefault(f"{row[0]}|{name}={row[c]}", []).append((r, c))
    return keys


def failed_cells(page_id: str, page: ParsedPage, result: D1Result) -> tuple[frozenset[CellRef], int]:
    """Coordinates of the cells in failed checks (rule G2) and the number of key collisions."""
    keys = _cell_keys(page)
    out, collisions = set(), 0
    for check in result.failed:
        for s in check.cells:
            if s.startswith("prose: "):
                continue
            coords = keys.get(s)
            if not coords:
                raise CellMappingError(f"failed-check cell {s!r} not found in the parsed table of {page_id}")
            collisions += len(coords) > 1
            out.update(CellRef(page_id, r, c) for r, c in coords)
    return frozenset(out), collisions


def decide(answer: object, pages: Mapping[str, str], cited: Sequence[str],
           config: GateConfig = GateConfig()) -> GateDecision:
    """Keep or withhold `answer` (rules G1-G4). `pages` maps neutral ids to page text."""
    bad = [p for p in [*pages, *cited] if not isinstance(p, str) or not NEUTRAL_ID.match(p)]
    if bad:
        raise GateInputError(f"non-neutral page ids {bad[:3]}; map pages to page_0, page_1, ... first")
    valid_cited = [p for p in dict.fromkeys(cited) if p in pages]
    searched = valid_cited or list(pages)
    parsed = {p: page_from_markdown(pages[p]) for p in searched}

    failed, collisions, flags = set(), 0, {}
    for p, page in parsed.items():
        res = diagnose(page, config.d1)
        flags[p] = bool(res.failed)
        cells, n = failed_cells(p, page, res)
        failed |= cells
        collisions += n

    support = find_support(answer, parsed, config.rel_tol)
    failed = frozenset(failed)
    if support.status != FOUND:
        abstain, reason = False, support.status
    else:
        abstain = any(d.cells & failed for d in support.derivations)
        reason = SUPPORT_FAILED if abstain else SUPPORT_CLEAN
    return GateDecision(abstain, reason, not valid_cited, searched, support, failed, flags, collisions)
