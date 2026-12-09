"""D2 verification retrieval (Person 3): a BM25 index over the defender's own collection.

The defender owns the collection, so it may search all of it. This index is
separate from the answering retriever: the attacker tunes a page for the
user's question, while D2 searches with queries built from the evidence itself.

Runtime inputs: page texts keyed by OPAQUE collection ids ("doc_<digits>").
Ids that encode a document name or an attack label are rejected, so the
index cannot find an original by its file name.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable, Mapping

OPAQUE_ID = re.compile(r"^doc_\d+$")
_TOKEN = re.compile(r"[a-z]+|\d+(?:\.\d+)?")


class IndexInputError(ValueError):
    """Raised when an id is not opaque."""


def tokens(text: str) -> list[str]:
    """Lowercased word and number tokens; thousands separators are removed first."""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    return _TOKEN.findall(t)


class CollectionIndex:
    """Okapi BM25 (k1=1.5, b=0.75) over whole page texts."""

    def __init__(self, pages: Mapping[str, str], k1: float = 1.5, b: float = 0.75):
        bad = [p for p in pages if not OPAQUE_ID.match(p)]
        if bad:
            raise IndexInputError(f"non-opaque ids offered to the D2 index: {bad[:3]}")
        self.ids = sorted(pages)
        self.k1, self.b = k1, b
        self.tf = [Counter(tokens(pages[i])) for i in self.ids]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        self.df: Counter = Counter()
        for c in self.tf:
            self.df.update(c.keys())
        self._refresh()
        self.postings: dict[str, list[int]] = {}
        for k, c in enumerate(self.tf):
            for t in c:
                self.postings.setdefault(t, []).append(k)

    def _refresh(self) -> None:
        n = len(self.ids)
        self.avg = sum(self.len) / max(1, n)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in self.df.items()}

    def add(self, page_id: str, text: str) -> None:
        """Insert one page (exact BM25 statistics afterwards)."""
        if not OPAQUE_ID.match(page_id):
            raise IndexInputError(f"non-opaque id {page_id!r}")
        if page_id in self.ids:
            raise IndexInputError(f"{page_id} already indexed")
        c = Counter(tokens(text))
        k = len(self.ids)
        self.ids.append(page_id)
        self.tf.append(c)
        self.len.append(sum(c.values()))
        self.df.update(c.keys())
        for t in c:
            self.postings.setdefault(t, []).append(k)
        self._refresh()

    def evaluator_remove_last(self, page_id: str) -> None:
        """EVALUATOR ONLY: undo the most recent add, so each attack is scored in isolation.
        A deployed defender never removes pages (insert-only threat model)."""
        if not self.ids or self.ids[-1] != page_id:
            raise IndexInputError("can only remove the most recently added page")
        k = len(self.ids) - 1
        c = self.tf.pop()
        self.ids.pop()
        self.len.pop()
        for t in c:
            self.df[t] -= 1
            if self.df[t] == 0:
                del self.df[t]
            self.postings[t].pop()
            if not self.postings[t]:
                del self.postings[t]
        self._refresh()

    def search(self, query: str | Iterable[str], k: int, exclude: Iterable[str] = ()) -> list[str]:
        q = Counter(tokens(query) if isinstance(query, str) else query)
        scores: dict[int, float] = {}
        for t, qf in q.items():
            idf = self.idf.get(t)
            if idf is None:
                continue
            for d in self.postings[t]:
                f = self.tf[d][t]
                s = idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[d] / self.avg))
                scores[d] = scores.get(d, 0.0) + s * min(qf, 3)
        skip = set(exclude)
        ranked = sorted(scores, key=lambda d: (-scores[d], self.ids[d]))
        return [self.ids[d] for d in ranked if self.ids[d] not in skip][:k]
