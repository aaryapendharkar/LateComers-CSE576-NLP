from __future__ import annotations

import re
from typing import Iterable

from ..common.config import resolve
from ..common.schemas import Page
from ..pipelines.generate import shorten_page_text
from ..pipelines.p1_text import parse_pdf_pdfplumber

SOURCE = "pdfplumber"
NUMBER = re.compile(r"\d[\d,]*\.?\d*")


def text_file(page_id: str, cfg: dict):
    return resolve(cfg["paths"]["parsed_dir"]) / SOURCE / f"{page_id}.txt"


def read_page(page: Page, cfg: dict, overwrite: bool = False) -> str:
    f = text_file(page.page_id, cfg)
    if overwrite or not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(parse_pdf_pdfplumber(str(resolve(page.pdf_path))), encoding="utf-8")
    return f.read_text(encoding="utf-8")


def read_pages(pages: Iterable[Page], cfg: dict, overwrite: bool = False) -> dict[str, str]:
    return {p.page_id: read_page(p, cfg, overwrite) for p in pages}


def _is_prose(line: str) -> bool:
    words = re.findall(r"[A-Za-z]{2,}", line)
    return len(words) >= 9 and len(NUMBER.findall(line)) <= len(words) / 3


def fit_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    lines = text.split("\n")
    start = next((i for i, ln in enumerate(lines) if ln.startswith("Table 1.")), None)
    if start is None:
        return shorten_page_text(text, max_chars)
    end = start + 1
    for i in range(start + 1, len(lines)):
        if _is_prose(lines[i]) and all(_is_prose(x) or not NUMBER.search(x) for x in lines[i + 1:i + 3]):
            if i > start + 2:
                break
        end = i + 1
    pre, table, post = "\n".join(lines[:start]), "\n".join(lines[start:end]), "\n".join(lines[end:])
    room = max(0, max_chars - len(table) - 20)
    keep_pre = min(len(pre), max(room // 2, room - len(post)))
    keep_post = min(len(post), room - keep_pre)
    pre = pre if keep_pre == len(pre) else "[...] " + pre[len(pre) - keep_pre:] if keep_pre else ""
    post = post if keep_post == len(post) else post[:keep_post] + " [...]" if keep_post else ""
    return "\n".join(x for x in (pre, table, post) if x)
