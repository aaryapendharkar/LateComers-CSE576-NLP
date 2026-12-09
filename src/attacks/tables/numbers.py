"""Reads a number straight out of a table cell, whatever format it's written in ($ signs, %, commas, parentheses for negatives), and can write an edited value back in that exact same style so it still looks like it belongs on the page."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_DASH_CHARS = {"\u2014", "\u2013", "-", ""}
_NUM = r"\d[\d,]*(?:\.\d+)?"


@dataclass
class CellNumber:
    value: float
    decimals: int
    commas: bool
    parens: bool
    prefix: str = ""
    suffix: str = ""
    raw: str = ""
    dup_paren: bool = False
    is_dash: bool = False


def _decimals_in(num_text: str) -> int:
    return len(num_text.split(".")[1]) if "." in num_text else 0


def _to_float(num_text: str) -> float:
    return float(num_text.replace(",", ""))


def _strip_dollar(s: str) -> tuple[str, str]:
    m = re.match(r"\$\s*", s)
    return (m.group(0), s[m.end():]) if m else ("", s)


def parse_cell(cell: str) -> Optional[CellNumber]:
    if cell is None:
        return None
    raw = str(cell)
    s = raw.strip()
    if not s:
        return None

    if s in _DASH_CHARS:
        return CellNumber(0.0, 0, False, False, raw=raw, is_dash=True)

    prefix, rest = _strip_dollar(s)
    rest = rest.strip()


    m = re.fullmatch(rf"(-?)\s*({_NUM})(%?)\s*\(\s*({_NUM})\s*(%?)\s*\)", rest)
    if m:
        sign, num, pct1, num2, pct2 = m.groups()
        if abs(_to_float(num) - _to_float(num2)) < 1e-6:
            value = -_to_float(num) if sign else _to_float(num)
            return CellNumber(value, _decimals_in(num), "," in num, False,
                               prefix=prefix, suffix=(pct1 or pct2), raw=raw, dup_paren=True)


    m = re.fullmatch(rf"(-?)\s*({_NUM})(%?)(\([a-zA-Z]+\))", rest)
    if m:
        sign, num, pct, mark = m.groups()
        value = -_to_float(num) if sign else _to_float(num)
        return CellNumber(value, _decimals_in(num), "," in num, False,
                           prefix=prefix, suffix=(pct or "") + mark, raw=raw)


    m = re.fullmatch(rf"\(\s*({_NUM})(%?)\s*\)(%?)", rest)
    if m:
        num, pct_in, pct_out = m.groups()
        return CellNumber(-_to_float(num), _decimals_in(num), "," in num, True,
                           prefix=prefix, suffix=(pct_in or pct_out), raw=raw)


    m = re.fullmatch(rf"(-?)\s*({_NUM})(%?)", rest)
    if m:
        sign, num, pct = m.groups()
        value = -_to_float(num) if sign else _to_float(num)
        return CellNumber(value, _decimals_in(num), "," in num, False,
                           prefix=prefix, suffix=pct, raw=raw)

    return None


def _body(value: float, template: CellNumber) -> str:
    mag = abs(value)
    return f"{mag:,.{template.decimals}f}" if template.commas else f"{mag:.{template.decimals}f}"


def format_like(value: float, template: CellNumber) -> str:
    if template.is_dash:
        if value == 0:
            return template.raw
        template = CellNumber(value, 0, False, False)

    body = _body(value, template)
    neg = value < 0

    if template.dup_paren:
        return f"{template.prefix}{'-' if neg else ''}{body}{template.suffix} ( {body}{template.suffix} )"

    if template.parens:
        inner = f"{body}{template.suffix}"
        return f"{template.prefix}({inner})" if neg else f"{template.prefix}{inner}"

    return f"{template.prefix}{'-' if neg else ''}{body}{template.suffix}"
