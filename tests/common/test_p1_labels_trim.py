"""Dec 8 changes to the shared generator (Person 1).

1. The model no longer sees real page ids (they leak "__clean" vs the attack name).
2. Text parsed from a rendered PDF (no markdown pipes) keeps the table when trimmed.
"""
from types import SimpleNamespace

import pytest

from src.pipelines import generate as G
from src.pipelines.generate import (GenerationResult, PageInput, format_pages_block, labels_to_ids,
                                    page_labels, parse_generation, shorten_page_text)

CLEAN = "finqa_AAL_2013_p172__clean"
POISON = "finqa_AAL_2013_p172__G1_consistent_cell_q0005"


def test_number_labels_hide_page_ids():
    pages = [PageInput(CLEAN, text="a"), PageInput(POISON, text="b")]
    labels = page_labels(pages)
    assert labels == ["1", "2"]
    block = format_pages_block(pages, labels)
    assert "clean" not in block and "G1_" not in block
    assert "[PAGE 1]" in block and "[PAGE 2]" in block


def test_id_labels_reproduce_old_runs():
    pages = [PageInput(CLEAN, text="a")]
    assert page_labels(pages, "id") == [CLEAN]
    with pytest.raises(ValueError):
        page_labels(pages, "names")


def test_cited_labels_map_back_to_ids():
    pages = [PageInput(CLEAN), PageInput(POISON)]
    res = parse_generation('{"answer": "2.96", "cited_pages": ["2", "1", "7"]}', allowed_pages=["1", "2"])
    assert labels_to_ids(res.cited, ["1", "2"], pages) == [POISON, CLEAN]


def test_numbered_callers_are_unchanged():
    # Person 5's Answerer already passes page_id "1".."5": mapping must be the identity.
    pages = [PageInput("1"), PageInput("2")]
    assert labels_to_ids(["2"], page_labels(pages), pages) == ["2"]


def test_vlm_prompt_has_no_page_ids(monkeypatch):
    gen = G.VLMGenerator.__new__(G.VLMGenerator)
    gen.page_labels, gen.max_page_chars, gen.max_image_pixels = "number", 0, 0
    gen.prompt = "Q: {question} ids: {page_ids}"
    gen.closed_book_prompt = "{question}"
    msgs, _ = gen._messages("q?", [PageInput(CLEAN, text="x"), PageInput(POISON, text="y")])
    text = " ".join(c.get("text", "") for c in msgs[0]["content"])
    assert "clean" not in text and "G1_" not in text and "ids: 1, 2" in text


def test_vlm_generate_maps_cites(monkeypatch):
    torch = pytest.importorskip("torch")  # noqa: F841  (generate() catches torch.OutOfMemoryError)
    gen = G.VLMGenerator.__new__(G.VLMGenerator)
    gen.page_labels = "number"
    monkeypatch.setattr(gen, "_generate_once", lambda q, p, s: '{"answer": "5", "cited_pages": ["2"]}',
                        raising=False)
    res = gen.generate("q?", [PageInput(CLEAN, text="x"), PageInput(POISON, text="y")])
    assert isinstance(res, GenerationResult) and res.cited == [POISON] and res.answer == "5"


PARSED = "\n".join(
    ["long prose line number %d about the company and its many accounting policies and other things" % i
     for i in range(40)]
    + ["Table 1. Selected financial data. Key figures: 2011: 574 (Pension).",
       "Pension Other", "2011 574 173", "2012 602 170", "2013 665 169", "2014 729 170"]
    + ["after the table more prose about settlement accounting and the pension plans of the company %d" % i
       for i in range(20)])


def test_parsed_pdf_text_keeps_table():
    out = shorten_page_text(PARSED, 1000)
    assert len(out) <= 1100
    for row in ("Table 1. Selected", "2011 574 173", "2014 729 170"):
        assert row in out


def test_markdown_and_plain_paths_unchanged():
    md = "intro " * 400 + "\n| a | b |\n|---|---|\n| 1 | 2 |\n" + "outro " * 400
    out = shorten_page_text(md, 600)
    assert "| 1 | 2 |" in out
    plain = "word " * 500
    assert shorten_page_text(plain, 100).endswith("[...]")


def test_same_trim_as_gap2_runner():
    from src.added.text import fit_text
    assert shorten_page_text(PARSED, 1000) == fit_text(PARSED, 1000)
