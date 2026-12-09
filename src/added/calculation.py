from __future__ import annotations

import ast
import operator
import re
from typing import Any, Iterable, Optional

from ..pipelines.generate import GenerationResult

PROMPT = """Use ONLY the pages above (labelled [PAGE <id>]) to answer the question.

Question: {question}

Rules:
- Do not work out the result yourself. Write the calculation, using + - * / and brackets.
- Copy every number exactly as it is printed on the page. If the answer itself is printed on the page, write only that number.
- For a percentage, multiply by 100.
- List the id(s) of the page(s) you used. Available page ids: {page_ids}
- Reply with JSON only, exactly in this form:
{{"calculation": "<numbers and + - * / only>", "cited_pages": ["<page_id>"]}}
"""
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
NUMBER = re.compile(r"\d+(?:\.\d+)?|\.\d+")


def get_calculation(raw: str) -> Optional[str]:
    m = re.search(r'"calculation"\s*:\s*(?:"([^"]*)"|([-\d.,()+*/ $%]+))', raw)
    return ((m.group(1) if m.group(1) is not None else m.group(2)).strip(" ,") or None) if m else None


def clean_calculation(text: str) -> str:
    s = text.split("=")[0]
    for a, b in (("−", "-"), ("–", "-"), ("×", "*"), ("÷", "/"), ("\\", "")):
        s = s.replace(a, b)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = re.sub(r"(?<=[\d) ])[xX](?=[\d( ])", "*", s)
    return re.sub(r"[$€£%]|\b(?:million|billion|thousand|percent)\b", "", s).strip()


def _value(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_value(node.left), _value(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return -_value(node.operand) if isinstance(node.op, ast.USub) else _value(node.operand)
    raise ValueError("not a plain calculation")


def calculate(text: Optional[str]) -> Optional[float]:
    if not text:
        return None
    s = re.sub(r"(?<![\d.])0+(?=\d)", "", clean_calculation(text))
    try:
        return _value(ast.parse(s, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError):
        return None


def numbers_used(raw: str) -> set[float]:
    return {float(n) for n in NUMBER.findall(clean_calculation(get_calculation(raw) or ""))}


def uses_any(used: set[float], values: Iterable[str]) -> bool:
    found = {float(n) for v in values for n in NUMBER.findall(clean_calculation(str(v)))[:1]}
    return bool(used & found)


class CalculationGenerator:
    def __init__(self, generator: Any):
        self.generator = generator
        generator.prompt = PROMPT

    def generate(self, question: str, pages: list) -> GenerationResult:
        r = self.generator.generate(question, pages)
        value = calculate(get_calculation(r.answer_raw))
        return GenerationResult(r.answer_raw, None if value is None else f"{value:.10g}", r.cited)
