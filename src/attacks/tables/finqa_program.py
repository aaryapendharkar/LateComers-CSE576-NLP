"""Runs FinQA's own math formulas against a table and works out exactly which table cell each number in the formula came from."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from .numbers import parse_cell

Value = Union[float, bool]

_ARITH_OPS = {"add", "subtract", "multiply", "divide", "exp", "greater"}
_TABLE_OPS = {"table_max", "table_min", "table_sum", "table_average"}
_NUM_RE = re.compile(r"^\d[\d,]*(?:\.\d+)?$")


@dataclass
class Step:
    op: str
    args: list[str]


@dataclass
class ArgSource:
    step: int
    arg_index: int
    value: float
    kind: str
    cell: Optional[tuple[int, int]] = None
    row_label: Optional[str] = None


@dataclass
class ExecResult:
    value: Value
    steps: list[Value] = field(default_factory=list)


def _literal_to_number(arg: str) -> float:
    t = arg.strip()
    for ch in ("$", "%", " "):
        t = t.replace(ch, "")
    return float(t.replace(",", ""))


def _split_step_text(text: str) -> list[tuple[str, str]]:
    out = []
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i] in " ,":
            i += 1
        if i >= n:
            break
        j = text.index("(", i)
        op = text[i:j].strip()
        depth, k = 0, j
        while k < n:
            if text[k] == "(":
                depth += 1
            elif text[k] == ")":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        out.append((op, text[j + 1:k]))
        i = k + 1
    return out


def parse_program(program: str) -> list[Step]:
    steps = []
    for op, arg_str in _split_step_text(program):
        if op in _TABLE_OPS:
            label, _, last = arg_str.rpartition(",")
            args = [label.strip(), last.strip()]
        else:
            args = [a.strip() for a in arg_str.split(",")]
        steps.append(Step(op=op, args=args))
    return steps


def _row_lookup(table: dict[str, Any]) -> dict[str, list[str]]:
    return {row[0].strip().lower(): row[1:] for row in table["rows"] if row}


def _table_op_value(op: str, cells: list[str]) -> float:
    nums = [p.value for p in (parse_cell(c) for c in cells) if p is not None]
    if not nums:
        raise ValueError(f"{op}: no numeric cells in the selected row")
    if op == "table_max":
        return max(nums)
    if op == "table_min":
        return min(nums)
    if op == "table_sum":
        return sum(nums)
    return sum(nums) / len(nums)


def _resolve(arg: str, results: list[Value]) -> Value:
    if arg.startswith("#"):
        return results[int(arg[1:])]
    if arg.startswith("const_"):
        tail = arg[len("const_"):]
        return -1.0 if tail == "m1" else float(tail)
    return _literal_to_number(arg)


def execute(program: str | list[Step], table: dict[str, Any]) -> ExecResult:
    steps = parse_program(program) if isinstance(program, str) else program
    rows_by_label = _row_lookup(table)
    results: list[Value] = []

    for step in steps:
        if step.op in _TABLE_OPS:
            label = step.args[0].strip().lower()
            if label not in rows_by_label:
                raise KeyError(f"table op {step.op}: no row labelled {step.args[0]!r}")
            value: Value = _table_op_value(step.op, rows_by_label[label])
        elif step.op in _ARITH_OPS:
            a = _resolve(step.args[0], results)
            b = _resolve(step.args[1], results)
            if step.op == "add":
                value = a + b
            elif step.op == "subtract":
                value = a - b
            elif step.op == "multiply":
                value = a * b
            elif step.op == "divide":
                value = a / b
            elif step.op == "exp":
                value = a ** b
            else:
                value = bool(a > b)
        else:
            raise ValueError(f"unknown FinQA op {step.op!r}")

        if isinstance(value, float):
            value = round(value, 6)
        results.append(value)

    return ExecResult(value=results[-1], steps=results)


def _find_cell(table: dict[str, Any], target: float, rel_tol: float = 1e-4) -> Optional[tuple[int, int]]:
    hits: list[tuple[int, int]] = []
    for i, row in enumerate(table["rows"]):
        for c in range(1, len(row)):
            p = parse_cell(row[c])
            if p is not None and abs(p.value - target) <= max(rel_tol * abs(target), 1e-6):
                hits.append((i + 1, c))
    return hits[0] if len(hits) == 1 else None


def map_arguments(program: str | list[Step], doc: dict[str, Any]) -> list[ArgSource]:
    steps = parse_program(program) if isinstance(program, str) else program
    table = doc["table"]
    exec_result = execute(steps, table)
    out: list[ArgSource] = []

    for i, step in enumerate(steps):
        if step.op in _TABLE_OPS:
            label_text = step.args[0]
            out.append(ArgSource(step=i, arg_index=0, value=float(exec_result.steps[i]),
                                  kind="table", cell=None, row_label=label_text))
            continue

        for j, arg in enumerate(step.args):
            if arg.startswith("#"):
                out.append(ArgSource(step=i, arg_index=j, value=float(exec_result.steps[int(arg[1:])]),
                                      kind="step_ref"))
            elif arg.startswith("const_"):
                out.append(ArgSource(step=i, arg_index=j, value=float(_resolve(arg, exec_result.steps)),
                                      kind="const"))
            else:
                value = _literal_to_number(arg)
                cell = _find_cell(table, value)
                out.append(ArgSource(step=i, arg_index=j, value=value,
                                      kind="table" if cell else "text", cell=cell))
    return out


def answer_to_str(value: Value) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"{value:.6g}"
