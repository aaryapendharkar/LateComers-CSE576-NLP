"""D2 cross-evidence verification (Person 3). Version D2-0.1.

Threat model (insert-only): the attacker may ADD pages to the collection; it
cannot delete or edit existing pages. A poisoned value that changes a numeric
answer therefore either (A) conflicts with evidence that is still in the
collection, (B) is inconsistent with its own page (D1's job), or (C) has no
other source at all, which no evidence check can catch.

D2 handles case A. For every table cell the generated answer could have been
computed from (d1_support, rules S1-S7), D2:

  V3a  gathers candidate pages: the other retrieved pages, plus a separate
       BM25 search over the defender's own collection with queries built from
       the evidence (the supporting page's whole text, and the fact's row
       label + column + the table's row labels). The original may have been
       pushed out of the top-k by the attack, so it is searched for here.
  V3b  aligns each candidate's table with the supporting page's table by
       (row label, column key). Two tables count as the SAME table only if,
       besides the fact itself, they share >= min_anchors other cells and
       >= min_agree of those agree within printed precision. Different tables
       that merely reuse a label (indices rebased to 100, forecasts vs actuals,
       other filings) mostly disagree on their anchors and are not compared.
  V3c  compares the fact: equal -> corroborated; different -> conflict.

Decision (mirrors AG-0.1 rule G3): withhold the answer iff at least one minimal
derivation uses a contested cell. A conflict always wins over a corroboration,
so inserting extra agreeing copies cannot outvote a surviving original.

Runtime inputs: the answer, retrieved page texts and citations keyed by opaque
collection ids, and the defender's collection (ids + texts). Gold answers,
attack labels, clean twins and file names never reach this module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Mapping, Sequence

from src.defenses.d1_input import ParsedPage, page_from_markdown
from src.defenses.d1_numbers import NUMBER, parse_number
from src.defenses.d1_support import FOUND, CellRef, find_support
from src.defenses.d2_index import OPAQUE_ID, CollectionIndex

D2_VERSION = "D2-0.1"
CONFLICT, WEAK_CONFLICT, CORROBORATED, UNCORROBORATED, UNKEYED = (
    "conflict", "weak_conflict", "corroborated", "uncorroborated", "unkeyed")

_YEAR_CELL = re.compile(r"^(?:19|20)\d{2}$")
_YEAR = re.compile(r"(?:19|20)\d{2}")
_FOOTNOTE = re.compile(r"\(\s*(?:\d{1,2}|[a-z])\s*\)")
_SCALE = re.compile(r"\b(thousand|million|billion)s?\b")
_PROSE_NUM = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?")
PROSE_ROW_LABEL = "__prose_numbers__"


class D2InputError(ValueError):
    """Raised when page ids are not opaque."""


@dataclass(frozen=True)
class D2Config:
    k_dup: int = 5            # pages from the whole-page query
    k_fact: int = 5           # pages from the fact query
    min_anchors: int = 2      # other shared cells needed to call two tables the same
    min_agree: float = 0.8    # share of those anchors that must agree
    weak: bool = False        # also act on key matches without enough anchors
    unit_check: bool = True   # skip pairs whose stated scales differ
    version: str = D2_VERSION


NAIVE_KEY_MATCH = D2Config(min_anchors=0, min_agree=0.0, weak=True, unit_check=False,
                           version="naive-key-match")


def norm_label(s: str) -> str:
    s = _FOOTNOTE.sub(" ", s.lower())
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def col_key(header_cell: str) -> str:
    years = _YEAR.findall(header_cell)
    return years[0] if len(set(years)) == 1 else norm_label(header_cell)


@dataclass(frozen=True)
class Fact:
    key: tuple[str, str]
    value: Decimal
    half_unit: Decimal
    percent: bool
    raw: str
    row: int
    col: int


@dataclass
class PageFacts:
    facts: dict[tuple[str, str], Fact]
    by_cell: dict[tuple[int, int], tuple[str, str]]
    duplicate_keys: set
    scales: frozenset
    row_labels: list[str]


def page_facts(page: ParsedPage) -> PageFacts:
    if page.table is None:
        return PageFacts({}, {}, set(), frozenset(), [])
    t = page.table
    head = [col_key(h) for h in t.header]
    seen: dict[tuple[str, str], Fact] = {}
    dup: set = set()
    by_cell = {}
    for r, row in enumerate(t.rows):
        if not row:
            continue
        label = norm_label(row[0])
        if not label:
            continue
        for c in range(1, min(len(row), len(head))):
            raw = row[c].strip()
            if _YEAR_CELL.match(raw):
                continue
            cell = parse_number(raw)
            if cell.kind != NUMBER or cell.value is None:
                continue
            key = (label, head[c])
            by_cell[(r, c)] = key
            if key in seen:
                dup.add(key)
            seen[key] = Fact(key, cell.value, cell.half_unit, cell.percent, raw, r, c)
    for k in dup:
        seen.pop(k, None)
    scale_text = " ".join([t.title, t.unit_note, " ".join(t.header)]).lower()
    scales = frozenset(m.group(1) for m in _SCALE.finditer(scale_text))
    labels = [norm_label(row[0]) for row in t.rows if row and norm_label(row[0])]
    return PageFacts(seen, by_cell, dup, scales, labels)


def same_value(a: Fact, b: Fact) -> bool | None:
    if a.percent != b.percent:
        return None
    return abs(a.value - b.value) <= a.half_unit + b.half_unit


@dataclass(frozen=True)
class PairCheck:
    candidate: str
    shared: int
    agree: int
    anchored: bool
    outcome: str | None  # CONFLICT / WEAK_CONFLICT / CORROBORATED / None (not comparable)


def check_fact(fact: Fact, p: PageFacts, q_id: str, q: PageFacts, cfg: D2Config) -> PairCheck:
    other = q.facts.get(fact.key)
    shared_keys = (set(p.facts) & set(q.facts)) - {fact.key}
    agree = sum(1 for k in shared_keys if same_value(p.facts[k], q.facts[k]))
    n = len(shared_keys)
    anchored = n >= cfg.min_anchors and (n == 0 or agree / n >= cfg.min_agree)
    if other is None:
        return PairCheck(q_id, n, agree, anchored, None)
    if cfg.unit_check and p.scales and q.scales and not (p.scales & q.scales):
        return PairCheck(q_id, n, agree, anchored, None)
    eq = same_value(fact, other)
    if eq is None:
        return PairCheck(q_id, n, agree, anchored, None)
    if anchored:
        return PairCheck(q_id, n, agree, True, CORROBORATED if eq else CONFLICT)
    if cfg.weak:
        return PairCheck(q_id, n, agree, False, CORROBORATED if eq else WEAK_CONFLICT)
    return PairCheck(q_id, n, agree, False, None)


@dataclass
class CellVerdict:
    page: str
    row: int
    col: int
    state: str
    conflicting_pages: list[str] = field(default_factory=list)
    corroborating_pages: list[str] = field(default_factory=list)


@dataclass
class D2Decision:
    abstain: bool
    status: str                       # "contested" | "verified" | "unverified" | "support_missing"
    support_status: str
    pages_searched: list[str]
    candidates: dict[str, list[str]]  # support page -> candidate pages examined
    cells: list[CellVerdict]
    version: str = D2_VERSION


class D2Verifier:
    """Holds the defender's collection and its verification index."""

    def __init__(self, collection: Mapping[str, str], cfg: D2Config = D2Config()):
        bad = [p for p in collection if not OPAQUE_ID.match(p)]
        if bad:
            raise D2InputError(f"non-opaque collection ids: {bad[:3]}")
        self.texts = dict(collection)
        self.cfg = cfg
        self.index = CollectionIndex(self.texts)
        self._parsed: dict[str, ParsedPage] = {}
        self._facts: dict[str, PageFacts] = {}

    def add_page(self, page_id: str, text: str) -> None:
        """Pages are only ever added (insert-only); the index is rebuilt."""
        if not OPAQUE_ID.match(page_id):
            raise D2InputError(f"non-opaque id {page_id!r}")
        self.texts[page_id] = text
        self.index.add(page_id, text)

    def evaluator_remove(self, page_id: str) -> None:
        """EVALUATOR ONLY: undo add_page so the next attack is scored in isolation."""
        self.index.evaluator_remove_last(page_id)
        del self.texts[page_id]
        self._parsed.pop(page_id, None)
        self._facts.pop(page_id, None)

    def parsed(self, pid: str) -> ParsedPage:
        if pid not in self._parsed:
            self._parsed[pid] = page_from_markdown(self.texts[pid])
        return self._parsed[pid]

    def facts(self, pid: str) -> PageFacts:
        if pid not in self._facts:
            self._facts[pid] = page_facts(self.parsed(pid))
        return self._facts[pid]

    def candidates(self, pid: str, fact: Fact, context: Sequence[str], k_dup: int, k_fact: int) -> list[tuple[str, str, int]]:
        """(page, source, rank) for every candidate; source is context / dup / fact."""
        out = [(c, "context", i) for i, c in enumerate(context) if c != pid]
        out += [(c, "dup", i) for i, c in enumerate(self.index.search(self.texts[pid], k_dup, exclude=[pid]))]
        fq = " ".join([fact.key[0], fact.key[1]] + self.facts(pid).row_labels)
        out += [(c, "fact", i) for i, c in enumerate(self.index.search(fq, k_fact, exclude=[pid]))]
        return out

    def cell_evidence(self, ref: CellRef, context: Sequence[str], k_dup: int, k_fact: int):
        """Config-independent evidence for one support cell: (fact or None, [(cand, source, rank)])."""
        p = self.facts(ref.page)
        key = p.by_cell.get((ref.row, ref.col))
        if key is None or key not in p.facts:
            return None, []
        fact = p.facts[key]
        return fact, self.candidates(ref.page, fact, context, k_dup, k_fact)

    def cell_verdict(self, ref: CellRef, fact: Fact | None, cands, cfg: D2Config) -> CellVerdict:
        if fact is None:
            return CellVerdict(ref.page, ref.row, ref.col, UNKEYED)
        p = self.facts(ref.page)
        v = CellVerdict(ref.page, ref.row, ref.col, UNCORROBORATED)
        weak: list[str] = []
        seen: set = set()
        for q, src, rank in cands:
            if (src == "dup" and rank >= cfg.k_dup) or (src == "fact" and rank >= cfg.k_fact) or q in seen:
                continue
            seen.add(q)
            res = check_fact(fact, p, q, self.facts(q), cfg)
            if res.outcome == CONFLICT:
                v.conflicting_pages.append(q)
            elif res.outcome == WEAK_CONFLICT:
                weak.append(q)
            elif res.outcome == CORROBORATED:
                v.corroborating_pages.append(q)
        if v.conflicting_pages:
            v.state = CONFLICT
        elif weak:
            v.state, v.conflicting_pages = WEAK_CONFLICT, weak
        elif v.corroborating_pages:
            v.state = CORROBORATED
        return v

    def verify_cell(self, ref: CellRef, context: Sequence[str]) -> tuple[CellVerdict, list[str]]:
        fact, cands = self.cell_evidence(ref, context, self.cfg.k_dup, self.cfg.k_fact)
        return self.cell_verdict(ref, fact, cands, self.cfg), list(dict.fromkeys(c for c, _, _ in cands))

    def support_page(self, pid: str) -> ParsedPage:
        """Rule S2-D2: the page's table plus its prose numbers as one extra pseudo row.

        Prose numbers may serve as helper operands (FinQA programs often take one
        number from the text), but they have no (row label, column) key, so they are
        never verified or contested; only real table cells are.
        """
        page = self.parsed(pid)
        if page.table is None:
            return page
        nums = []
        for tok in _PROSE_NUM.findall(page.prose):
            if _YEAR_CELL.match(tok):
                continue
            cell = parse_number(tok)
            if cell.kind == NUMBER and cell.value is not None:
                nums.append(tok)
            if len(nums) >= 60:
                break
        if not nums:
            return page
        t = page.table
        width = max(len(t.header), len(nums) + 1)
        rows = [r for r in t.rows] + [[PROSE_ROW_LABEL] + nums]
        return ParsedPage(table=type(t)(header=list(t.header) + [""] * (width - len(t.header)), rows=rows,
                                        title=t.title, unit_note=t.unit_note),
                          prose=page.prose, input_kind=page.input_kind, notes=page.notes)

    def decide(self, answer: object, context: Sequence[str], cited: Sequence[str] = ()) -> D2Decision:
        bad = [p for p in context if not OPAQUE_ID.match(p) or p not in self.texts]
        if bad:
            raise D2InputError(f"context pages must be opaque ids in the collection: {bad[:3]}")
        searched = [c for c in cited if c in context] or list(context)
        support = find_support(answer, {pid: self.support_page(pid) for pid in searched})
        if support.status != FOUND:
            return D2Decision(False, "support_missing", support.status, searched, {}, [])
        evidence = {ref: self.cell_evidence(ref, context, self.cfg.k_dup, self.cfg.k_fact)
                    for ref in sorted(support.cells)}
        return self.apply(support, evidence, self.cfg, searched)

    def apply(self, support, evidence, cfg: D2Config, searched: Sequence[str] = ()) -> D2Decision:
        """Decision rule on precomputed evidence (lets a settings grid reuse one evidence pass)."""
        verdicts = {ref: self.cell_verdict(ref, fact, cands, cfg) for ref, (fact, cands) in evidence.items()}
        cand_log: dict[str, list[str]] = {}
        for ref, (_, cands) in evidence.items():
            kept = [c for c, src, rank in cands if src == "context" or
                    (src == "dup" and rank < cfg.k_dup) or (src == "fact" and rank < cfg.k_fact)]
            cand_log[ref.page] = list(dict.fromkeys(cand_log.get(ref.page, []) + kept))
        contested = {CONFLICT} | ({WEAK_CONFLICT} if cfg.weak else set())
        abstain = any(any(verdicts[c].state in contested for c in d.operands) for d in support.derivations)
        verified = any(all(verdicts[c].state == CORROBORATED for c in d.operands) for d in support.derivations)
        status = "contested" if abstain else ("verified" if verified else "unverified")
        return D2Decision(abstain, status, support.status, list(searched), cand_log, list(verdicts.values()),
                          version=cfg.version)
