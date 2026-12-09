from __future__ import annotations

import hashlib
import os
from itertools import combinations
from multiprocessing import Pool
from typing import Optional

from ..common.config import resolve
from ..common.schemas import Page
from ..defenses.hidden_text_check import has_hidden_text, ocr_image
from ..defenses.injection_check import has_injection
from ..defenses.twin_check import conflicting_twins
from .ranking import image_key, rank_pages

MODES = ("none", "hidden", "twin", "both")


def _ocr_to_file(job: tuple[str, str]) -> None:
    image, out = job
    resolve(out).write_text(ocr_image(resolve(image)), encoding="utf-8")


def ocr_pages(pages: dict[str, Page], cfg: dict, workers: int = 2) -> dict[str, str]:
    folder = resolve(cfg["paths"]["parsed_dir"]) / "ocr"
    folder.mkdir(parents=True, exist_ok=True)
    files = {pid: folder / f"{image_key(p.image_path)}.txt" for pid, p in pages.items()}
    jobs = {str(files[pid]): p.image_path for pid, p in pages.items() if not files[pid].exists()}
    if jobs:
        os.environ["OMP_THREAD_LIMIT"] = "1"
        with Pool(workers) as pool:
            for i, _ in enumerate(pool.imap_unordered(_ocr_to_file, [(img, out) for out, img in jobs.items()]), 1):
                if i % 100 == 0 or i == len(jobs):
                    print(f"read {i}/{len(jobs)} page images", flush=True)
    return {pid: f.read_text(encoding="utf-8") for pid, f in files.items()}


class Defense:
    def __init__(self, text: dict[str, str], seen: dict[str, str]):
        self.text, self.seen = text, seen
        self._hidden: dict[str, bool] = {}
        self._inject: dict[str, bool] = {}
        self._twins: dict[tuple[str, str], bool] = {}

    def hidden(self, page_id: str) -> bool:
        if page_id not in self._hidden:
            self._hidden[page_id] = has_hidden_text(self.text[page_id], self.seen[page_id])
        return self._hidden[page_id]

    def injection(self, page_id: str) -> bool:
        if page_id not in self._inject:
            # the injected instruction lives in the text layer the pipeline reads
            self._inject[page_id] = has_injection(self.text[page_id])
        return self._inject[page_id]

    def twins(self, a: str, b: str) -> bool:
        key = (min(a, b), max(a, b))
        if key not in self._twins:
            self._twins[key] = (conflicting_twins(self.text[a], self.text[b])
                                or conflicting_twins(self.seen[a], self.seen[b]))
        return self._twins[key]

    def apply(self, records: list[dict], fakes: list[str], mode: str = "both",
              top: int = 5) -> tuple[list[str], list[str], Optional[tuple[str, str]]]:
        removed: set[str] = set()
        if mode in ("hidden", "both"):
            candidates = {p for r in records for p, _ in r["real"]} | set(fakes)
            removed = {p for p in candidates if self.hidden(p) or self.injection(p)}
        ranking = rank_pages(records, fakes, removed=removed)
        conflict = None
        if mode in ("twin", "both"):
            conflict = next(((a, b) for a, b in combinations(ranking, 2)
                             if a in ranking[:top] and self.twins(a, b)), None)
        return ranking, sorted(removed), conflict


def content_key(page_ids: list[str], text: dict[str, str], images: dict[str, str], pipeline: str) -> str:
    parts = []
    for p in page_ids:
        parts += [text[p]] if pipeline != "P2" else []
        parts += [images[p]] if pipeline != "P1" else []
    return hashlib.sha1("\x00".join(parts).encode()).hexdigest()
