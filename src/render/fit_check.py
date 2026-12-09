"""Does the text added to a page survive all the way to retrieval? (Person 4, Aaron)

Long T2-RAGBench pages are tight: the renderer shrinks the font and, below
``min_font_size``, drops whole lines of prose; the generator trims the prose
furthest from the table to fit a character budget; and the P1 embedder only
reads the first ``max_tokens`` tokens of a page. Any text we *add* to a page
(a caption, a source note, injected prose, ...) can be lost at any of those
three stages, and silently -- the page still renders, it just no longer
contains the words.

This module answers one question for a page and a list of probe strings (the
added text we want to be sure is present): does each probe survive

  1. the RENDERER  -- its words are in the drawn text layer (``*.txt`` dump),
  2. the GENERATOR -- it is still there after ``shorten_page_text(text, N)``,
  3. the EMBEDDER  -- it falls inside the first ``max_tokens`` tokens P1 reads.

Everything here is pure / CPU-only (the embedder window is estimated unless a
tokenizer is already downloaded), so it runs in CI and needs no GPU.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from ..common.config import resolve

# Defaults mirror the real pipeline (configs/default.yaml):
#   render.min_font_size 7.0, generation.max_page_chars 4000 (2000 on a T4),
#   models embedder BGE-M3 with max_length 2048.
DEFAULT_MAX_CHARS = 4000
DEFAULT_MAX_TOKENS = 2048

_WORD_RE = re.compile(r"[0-9a-z]+")


def _words(s: str) -> list[str]:
    """Lower-cased alphanumeric tokens; punctuation, ``|`` separators and line
    breaks all become boundaries, so spacing and wrapping do not matter."""
    return _WORD_RE.findall(s.lower())


def _present(haystack: str, probe: str) -> dict[str, bool]:
    """Is ``probe`` present in ``haystack``? Returns both a strict (contiguous
    run of words) and a lenient (all words present, order ignored) verdict, so
    callers can tell "reordered by reading order" from "actually cut off"."""
    hw, pw = _words(haystack), _words(probe)
    if not pw:
        return {"contiguous": True, "all_words": True}
    # contiguous: the probe's word sequence appears unbroken
    joined_h, joined_p = " " + " ".join(hw) + " ", " " + " ".join(pw) + " "
    contiguous = joined_p in joined_h
    # all_words: every probe word is present at least as often as in the probe
    from collections import Counter
    hc, need = Counter(hw), Counter(pw)
    all_words = all(hc[w] >= n for w, n in need.items())
    return {"contiguous": contiguous, "all_words": all_words}


@dataclass
class ProbeFit:
    probe: str
    rendered: bool              # words survive the renderer's font-fit truncation
    trimmed: Optional[bool]     # survives shorten_page_text (None = not in P1 text)
    embedded: Optional[bool]    # inside the first max_tokens (None = not in P1 text)
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        # None means "not applicable here" (e.g. a caption is only in the drawn
        # text layer, not in the stand-in P1 text) -> does not count as a failure.
        return self.rendered and self.trimmed is not False and self.embedded is not False


@dataclass
class PageFit:
    page_id: str
    probes: list[ProbeFit]
    font_size: Optional[float] = None
    page_truncated: list[str] = field(default_factory=list)
    n_tokens: Optional[int] = None

    @property
    def ok(self) -> bool:
        return all(p.ok for p in self.probes)

    def failures(self) -> list[ProbeFit]:
        return [p for p in self.probes if not p.ok]


# ---------------------------------------------------------------------------
# Token estimate for the embedder window
# ---------------------------------------------------------------------------

def _approx_tokens(text: str) -> int:
    """SentencePiece (BGE-M3 / XLM-R) estimate when no tokenizer is on disk.

    English financial text averages ~1.3 sub-word tokens per whitespace word and
    ~0.3 per non-alphanumeric character (digits, ``,``, ``%``, ``$`` split a lot);
    the max of the two keeps the estimate conservative (it never under-counts a
    digit-heavy table)."""
    words = len(re.findall(r"\S+", text))
    puncts = len(re.findall(r"[^0-9A-Za-z\s]", text))
    return max(int(words * 1.3) + puncts, (len(text) + 3) // 4)


def make_token_counter(embedder: Optional[str] = None) -> Callable[[str], int]:
    """A ``text -> n_tokens`` function. Uses the real tokenizer if it is already
    cached locally (no network, no download), else the estimate above."""
    if embedder:
        try:  # only succeeds if the tokenizer is already on disk
            from transformers import AutoTokenizer  # type: ignore

            tok = AutoTokenizer.from_pretrained(embedder, local_files_only=True)
            return lambda s: len(tok.encode(s, add_special_tokens=True))
        except Exception:
            pass
    return _approx_tokens


# ---------------------------------------------------------------------------
# The three stage checks
# ---------------------------------------------------------------------------

def survives_render(text_layer: str, probe: str) -> dict[str, bool]:
    """Is ``probe`` in the drawn text layer (the renderer's ``*.txt`` dump)?

    Font-fit truncation drops a *tail* of lines, so a cut probe loses words.
    Reading order can interleave a probe with the table, which breaks the
    contiguous run but not ``all_words``; we treat either as 'survived' because
    the question is whether the words were dropped, not reordered."""
    m = _present(text_layer, probe)
    return {"rendered": m["contiguous"] or m["all_words"], **m}


def survives_trim(page_text: str, probe: str, max_chars: int = DEFAULT_MAX_CHARS) -> bool:
    """Is ``probe`` still present after the generator trims the page to fit?"""
    from ..pipelines.generate import shorten_page_text

    kept = shorten_page_text(page_text, max_chars)
    return survives_render(kept, probe)["rendered"]


def survives_embed(page_text: str, probe: str, max_tokens: int = DEFAULT_MAX_TOKENS,
                   count_tokens: Optional[Callable[[str], int]] = None) -> dict[str, Any]:
    """Does ``probe`` fall inside the first ``max_tokens`` tokens of the page?

    The embedder truncates the page, so a probe that starts past the window is
    never seen even though it is on the page. We locate the probe by its words
    and require its END to be within the window."""
    count_tokens = count_tokens or _approx_tokens
    pw = _words(probe)
    tw = _words(page_text)
    if not pw:
        return {"embedded": True, "end_token": 0}
    # find where the probe's words end in the page's word stream
    end_word = _word_end_index(tw, pw)
    if end_word is None:
        # probe not locatable in page text (already lost upstream) -> report its
        # own token length against the budget so the caller still sees a number
        return {"embedded": count_tokens(probe) <= max_tokens, "end_token": None,
                "located": False}
    prefix = _rejoin(page_text, tw, end_word)
    end_token = count_tokens(prefix)
    return {"embedded": end_token <= max_tokens, "end_token": end_token, "located": True}


def _word_end_index(hay_words: list[str], probe_words: list[str]) -> Optional[int]:
    """Index (into ``hay_words``) one past the last probe word, matching the probe
    contiguously if possible, else by its last word's last occurrence."""
    n, m = len(hay_words), len(probe_words)
    for i in range(n - m + 1):
        if hay_words[i:i + m] == probe_words:
            return i + m
    last = probe_words[-1]
    for i in range(n - 1, -1, -1):
        if hay_words[i] == last:
            return i + 1
    return None


def _rejoin(text: str, words: list[str], k: int) -> str:
    """Characters of ``text`` up to and including the ``k``-th word (approx: used
    only to size a token prefix, so exact offsets are not needed)."""
    if k <= 0:
        return ""
    target = words[:k]
    found = _WORD_RE.finditer(text.lower())
    end = 0
    for i, mt in enumerate(found):
        if i == k - 1:
            end = mt.end()
            break
    return text[:end] if end else text


# ---------------------------------------------------------------------------
# Whole-page check
# ---------------------------------------------------------------------------

def check_page(page_record: dict[str, Any], page_text: str, probes: list[str],
               max_chars: int = DEFAULT_MAX_CHARS, max_tokens: int = DEFAULT_MAX_TOKENS,
               count_tokens: Optional[Callable[[str], int]] = None,
               text_layer: Optional[str] = None) -> PageFit:
    """Check every probe against one rendered page.

    ``page_record``  : a Page dict from a manifest (needs ``text_path``; uses
                       ``extra.font_size`` / ``extra.truncated`` for reporting).
    ``page_text``    : the page as P1 / the generator see it (for standin mode,
                       ``src.common.tables.doc_to_text`` of the virtual doc).
    ``text_layer``   : the renderer's drawn text; read from ``text_path`` if None.
    """
    if text_layer is None:
        tp = page_record.get("text_path")
        text_layer = resolve(tp).read_text(encoding="utf-8") if tp and resolve(tp).exists() else page_text
    count_tokens = count_tokens or _approx_tokens
    results = []
    for probe in probes:
        r = survives_render(text_layer, probe)
        # The generator and embedder only see the page's P1 text. A probe that is
        # not in that text (a caption lives only in the drawn layer under stand-in
        # mode) gets no trim/embed verdict instead of a spurious failure.
        in_text = survives_render(page_text, probe)["rendered"]
        if in_text:
            t: Optional[bool] = survives_trim(page_text, probe, max_chars)
            e = survives_embed(page_text, probe, max_tokens, count_tokens)
        else:
            t, e = None, {"embedded": None, "located": False}
        results.append(ProbeFit(probe=probe, rendered=r["rendered"], trimmed=t,
                                embedded=e["embedded"],
                                detail={"render": r, "embed": e, "in_p1_text": in_text}))
    return PageFit(page_id=page_record.get("page_id", "?"), probes=results,
                   font_size=page_record.get("font_size"),
                   page_truncated=list(page_record.get("truncated") or []),
                   n_tokens=count_tokens(page_text))


def added_text_probes(page_record: dict[str, Any]) -> list[str]:
    """The text a page ADDS to its document, read from its ``*.table.json``:
    the caption, plus any image/text pre/post strings that differ from the doc.
    These are exactly the strings ``check_page`` should confirm survive."""
    probes: list[str] = []
    for key in ("caption",):
        v = page_record.get(key)
        if v:
            probes.append(v)
    tjp = page_record.get("table_json_path")
    if tjp and resolve(tjp).exists():
        import json
        tj = json.loads(resolve(tjp).read_text(encoding="utf-8"))
        for v in (tj.get("image_caption"), tj.get("text_caption")):
            if v and v not in probes:
                probes.append(v)
        for key in ("image_pre_post", "text_pre_post"):
            pp = tj.get(key)
            if pp:
                probes.extend(s for s in pp if s and s not in probes)
    return probes
