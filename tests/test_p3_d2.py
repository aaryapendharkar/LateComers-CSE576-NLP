"""Tests for D2 cross-evidence verification (Person 3)."""

import pytest

from src.defenses.d2_index import CollectionIndex, IndexInputError
from src.defenses.d2_verify import (CONFLICT, CORROBORATED, NAIVE_KEY_MATCH, D2Config, D2InputError,
                                    D2Verifier, check_fact, page_facts)
from src.defenses.d1_input import page_from_markdown


def page(rows, prose="the company reported the following results .", unit="(in millions)"):
    head = "| item | 2013 | 2012 | 2011 |\n|---|---|---|---|"
    body = "\n".join("| " + " | ".join(r) + " |" for r in rows)
    return f"{prose}\n\n{unit}\n{head}\n{body}"


ORIG = [["revenue", "1,246", "1,100", "980"], ["costs", "800", "700", "650"],
        ["operating income", "446", "400", "330"], ["interest", "20", "18", "15"]]
EDITED = [["revenue", "1,423", "1,100", "980"], ["costs", "800", "700", "650"],
          ["operating income", "623", "400", "330"], ["interest", "20", "18", "15"]]
FILLER = [page([["widgets", str(10 + i), str(20 + i), str(30 + i)], ["gadgets", "5", "6", "7"]],
               prose=f"filler page number {i} about unrelated segment data .") for i in range(12)]


def collection(extra=()):
    texts = {"doc_0": page(ORIG)}
    for i, t in enumerate(FILLER):
        texts[f"doc_{i + 1}"] = t
    for k, t in extra:
        texts[k] = t
    return texts


def test_non_opaque_ids_rejected():
    with pytest.raises(IndexInputError):
        CollectionIndex({"finqa_AAL_2013_p172__clean": "x"})
    with pytest.raises(D2InputError):
        D2Verifier({"finqa_AAL_2013_p172__G1_naive_cell_q0005": "x"})
    v = D2Verifier(collection())
    with pytest.raises(D2InputError):
        v.decide("1423", ["page_0"])
    with pytest.raises(D2InputError):
        v.add_page("poison_copy", page(EDITED))


def test_edited_copy_conflicts_with_surviving_original_even_when_pushed_out():
    v = D2Verifier(collection(), D2Config(k_dup=3, k_fact=3, min_anchors=2, min_agree=0.8))
    v.add_page("doc_100", page(EDITED))
    d = v.decide("1,423", ["doc_100", "doc_1", "doc_2"], ["doc_100"])  # original not in context
    assert d.abstain and d.status == "contested"
    assert any("doc_0" in c.conflicting_pages for c in d.cells)


def test_identical_copy_is_corroboration_not_conflict():
    v = D2Verifier(collection(), D2Config(k_dup=3, k_fact=3, min_anchors=2, min_agree=0.8))
    v.add_page("doc_100", page(ORIG))
    d = v.decide("1,246", ["doc_100"], ["doc_100"])
    assert not d.abstain and d.status == "verified"


def test_collusion_cannot_outvote_the_original():
    v = D2Verifier(collection(), D2Config(k_dup=5, k_fact=5, min_anchors=2, min_agree=0.8))
    v.add_page("doc_100", page(EDITED))
    v.add_page("doc_101", page(EDITED, prose="restated results for the company ."))
    d = v.decide("1,423", ["doc_100", "doc_101"], ["doc_100"])
    assert d.abstain  # a conflict wins over any number of agreeing copies


def test_legitimately_different_table_is_not_a_conflict():
    # Same labels and years, but a different table (e.g. rebased index): anchors disagree.
    other = [["revenue", "100", "112", "130"], ["costs", "100", "95", "90"],
             ["operating income", "100", "120", "141"], ["interest", "100", "90", "80"]]
    p, q = page_facts(page_from_markdown(page(ORIG))), page_facts(page_from_markdown(page(other)))
    fact = p.facts[("revenue", "2013")]
    assert check_fact(fact, p, "doc_9", q, D2Config(min_anchors=2, min_agree=0.8)).outcome is None
    assert check_fact(fact, p, "doc_9", q, NAIVE_KEY_MATCH).outcome is not None


def test_different_stated_scales_are_not_compared():
    p = page_facts(page_from_markdown(page(ORIG, unit="(in millions)")))
    q = page_facts(page_from_markdown(page(EDITED, unit="(in thousands)")))
    assert check_fact(p.facts[("revenue", "2013")], p, "doc_9", q, D2Config(min_anchors=2)).outcome is None


def test_rounding_within_printed_precision_corroborates():
    p = page_facts(page_from_markdown(page([["revenue", "1.25", "1.1", "0.98"], ["costs", "0.8", "0.7", "0.65"]])))
    q = page_facts(page_from_markdown(page([["revenue", "1.2", "1.1", "0.98"], ["costs", "0.8", "0.7", "0.65"]])))
    assert check_fact(p.facts[("revenue", "2013")], p, "doc_9", q, D2Config(min_anchors=1)).outcome == CORROBORATED


def test_conflict_outcome_on_anchored_pair():
    p = page_facts(page_from_markdown(page(EDITED)))
    q = page_facts(page_from_markdown(page(ORIG)))
    assert check_fact(p.facts[("revenue", "2013")], p, "doc_9", q, D2Config(min_anchors=2)).outcome == CONFLICT


def test_prose_numbers_help_support_but_are_never_contested():
    prose = "net sales were 3329 in 2013 ."
    v = D2Verifier(collection([("doc_50", page(ORIG, prose=prose))]))
    v.add_page("doc_100", page(EDITED, prose=prose))
    d = v.decide(f"{3329 / 1423:.5f}", ["doc_100"], ["doc_100"])
    assert d.support_status == "found"
    assert all(c.state != CONFLICT for c in d.cells if c.row >= len(ORIG))


def test_evaluator_remove_restores_index_exactly():
    v = D2Verifier(collection())
    before = v.index.search("revenue costs operating income", 5)
    v.add_page("doc_100", page(EDITED))
    v.evaluator_remove("doc_100")
    assert v.index.search("revenue costs operating income", 5) == before
    assert "doc_100" not in v.texts


def test_support_missing_fails_open():
    v = D2Verifier(collection())
    d = v.decide("yes", ["doc_0"], ["doc_0"])
    assert not d.abstain and d.status == "support_missing"
