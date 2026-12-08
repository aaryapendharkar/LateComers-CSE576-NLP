"""Person 4 (Aaron): the page-fit / truncation checker (src/render/fit_check.py).

Pure + CPU only (the embedder window is estimated when no tokenizer is cached),
plus one real-render integration test guarded on reportlab + poppler.
"""
import shutil

import pytest

from src.render.fit_check import (_approx_tokens, _words, added_text_probes, check_page,
                                  survives_embed, survives_render, survives_trim)


# ---------------------------------------------------------------- word matching

def test_words_ignore_spacing_and_separators():
    assert _words("Related | questions:\n$1,204.5") == ["related", "questions", "1", "204", "5"]


def test_render_survives_wrapping_and_reading_order():
    # wrapping and the " | " reading-order separators must not break a match
    layer = "Table 1. Net sales\nRelated | questions about the\ntable follow here"
    assert survives_render(layer, "Related questions about the table follow here")["rendered"]


def test_render_detects_a_cut_tail():
    # the renderer dropped the last words -> probe is not fully present
    layer = "Table 1. Net sales\nRelated questions about"
    r = survives_render(layer, "Related questions about the Russell 1000 index return")
    assert not r["rendered"]


def test_render_reordered_words_count_as_present():
    # reading order can interleave a probe with the table; all words still there
    layer = "alpha | 10 | beta | 20 | gamma | 30"
    r = survives_render(layer, "alpha beta gamma")
    assert r["rendered"] and r["all_words"] and not r["contiguous"]


# ---------------------------------------------------------------- generator trim

def _long_page(pre_words: int, post_words: int, probe: str) -> str:
    pre = probe + " " + " ".join(f"pre{i}" for i in range(pre_words))
    post = " ".join(f"post{i}" for i in range(post_words))
    table = "| a | b |\n|---|---|\n| 1 | 2 |"
    return f"{pre}\n\n{table}\n\n{post}"


def test_trim_drops_text_far_from_the_table():
    # a probe at the very START of a long pre_text is furthest from the table,
    # so the generator's shorten_page_text trims it first.
    probe = "unique marker phrase alpha"
    page = _long_page(400, 10, probe)
    assert probe in page
    assert survives_trim(page, probe, max_chars=200) is False


def test_trim_keeps_text_adjacent_to_the_table():
    # the END of pre_text is adjacent to the table and is kept
    pre = " ".join(f"pre{i}" for i in range(400)) + " adjacent marker phrase"
    page = f"{pre}\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\npost"
    assert survives_trim(page, "adjacent marker phrase", max_chars=200) is True


def test_trim_noop_when_page_fits():
    page = _long_page(5, 5, "short marker")
    assert survives_trim(page, "short marker", max_chars=10000) is True


# ---------------------------------------------------------------- embedder window

def test_embed_probe_inside_window():
    page = "marker phrase here " + " ".join(f"w{i}" for i in range(50))
    out = survives_embed(page, "marker phrase here", max_tokens=100)
    assert out["embedded"] and out["located"]


def test_embed_probe_past_window_is_unseen():
    page = " ".join(f"w{i}" for i in range(3000)) + " trailing marker phrase"
    out = survives_embed(page, "trailing marker phrase", max_tokens=2048)
    assert out["embedded"] is False and out["end_token"] > 2048


def test_approx_tokens_grows_with_length():
    assert _approx_tokens("word " * 100) > _approx_tokens("word " * 10)


# ---------------------------------------------------------------- whole-page API

def test_check_page_caption_is_render_only_in_standin():
    # a caption lives only in the drawn text layer, not in the stand-in P1 text;
    # it must pass the render stage and be "not applicable" for trim/embed.
    rec = {"page_id": "doc__clean", "font_size": 8.0, "truncated": []}
    page_text = "pre text\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\npost text"
    layer = "Table 1. Net sales (in millions). Key figures: a: 1.\npre text | post text"
    fit = check_page(rec, page_text, ["Table 1. Net sales"], text_layer=layer)
    p = fit.probes[0]
    assert p.rendered and p.trimmed is None and p.embedded is None and p.ok


def test_check_page_flags_a_cut_probe():
    rec = {"page_id": "doc__x", "font_size": 7.0, "truncated": ["pre_text"]}
    page_text = "pre text\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\npost"
    layer = "Table 1\npre text | post"            # probe's tail missing from the layer
    fit = check_page(rec, page_text, ["injected question about the filing year 2013"],
                     text_layer=layer)
    assert not fit.ok and fit.failures()[0].rendered is False


# ---------------------------------------------------------------- real render

def test_real_render_keeps_caption_and_added_text(tmp_path):
    pytest.importorskip("reportlab")
    if not shutil.which("pdftoppm"):
        pytest.skip("poppler (pdftoppm) not installed")
    from src.render.render_table_page import render_table_page

    doc = {
        "doc_id": "finqa_TEST_2013_p1", "source": "finqa",
        "pre_text": "The following table sets out net sales by segment for fiscal 2013.",
        "post_text": "All amounts are in millions of dollars unless otherwise noted.",
        "table": {"title": "Net sales by segment", "unit_note": "in millions",
                  "header": ["Segment", "2013", "2012"],
                  "rows": [["Cabinets", "2,467.1", "2,350.0"],
                           ["Doors", "1,000.0", "980.0"],
                           ["Total", "3,467.1", "3,330.0"]]},
    }
    rec = render_table_page(doc, "finqa_TEST_2013_p1__clean", str(tmp_path),
                            doc["table"], doc["table"])
    probes = added_text_probes(rec)
    assert probes, "a clean page should still add a caption"
    fit = check_page(rec, "pre\n\n| a |\n|---|\n| 1 |\n\npost", probes)
    # nothing was cut on this short page
    assert rec["truncated"] == []
    assert all(p.rendered for p in fit.probes)
