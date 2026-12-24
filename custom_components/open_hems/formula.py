"""Evaluate the arithmetic building blocks used by Open HEMS formulas."""

from __future__ import annotations

import re
from datetime import datetime
from math import isfinite
from operator import add, mul, sub, truediv
from typing import Any

DEFAULT_FORMULA_DECIMALS = 2
MAX_FORMULA_DECIMALS = 12

_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
_OPERATORS = {"+": add, "-": sub, "*": mul, "/": truediv}


class FormulaError(ValueError):
    """A missing reading, incomplete expression or invalid calculation."""

    def __init__(self, code: str, entity: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.entity = entity


def finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or (
        isinstance(value, str) and not _NUMBER.fullmatch(value.strip())
    ):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) else None


def compile_formula(tokens: list[dict]) -> tuple:
    """Parse an ordered list of blocks into postfix instructions."""
    instructions = []
    index = 0
    measured = 0

    def operator():
        if index < len(tokens) and tokens[index]["kind"] == "operator":
            return tokens[index]["value"]
        return None

    def factor():
        nonlocal index, measured
        op = operator()
        if op in ("+", "-"):
            index += 1
            factor()
            if op == "-":
                instructions.append(("negate", None))
        elif op == "(":
            index += 1
            expression()
            if operator() != ")":
                raise FormulaError("formula_missing_parenthesis")
            index += 1
        elif index < len(tokens) and op is None:
            token = tokens[index]
            index += 1
            if "measurement" in token:
                # The same entity can appear with different methods in one formula.
                instructions.append(("measurement", measured))
                measured += 1
                return
            kind = token["kind"]
            instructions.append(
                (
                    "reference" if token.get("reference") else kind,
                    token["entity"] if kind == "entity" else token["value"],
                )
            )
        else:
            raise FormulaError("formula_expected_value")

    def product():
        nonlocal index
        factor()
        while (op := operator()) in ("*", "/"):
            index += 1
            factor()
            instructions.append(("operator", op))

    def expression():
        nonlocal index
        product()
        while (op := operator()) in ("+", "-"):
            index += 1
            product()
            instructions.append(("operator", op))

    expression()
    if index != len(tokens):
        raise FormulaError("formula_expected_operator")
    return tuple(instructions)


def evaluate_formula(
    instructions: tuple,
    states,
    *,
    reports: list[datetime] | None = None,
    measurements: list[float] | None = None,
) -> float:
    """Evaluate a compiled formula from raw entity states with no side effects."""
    values = []
    for kind, operand in instructions:
        if kind in ("entity", "reference"):
            state = states.get(operand)
            value = finite_number(state.state) if state else None
            if value is None:
                raise FormulaError("formula_missing_value", operand)
            if reports is not None and kind == "entity":
                reports.append(state.last_reported)
            values.append(value)
        elif kind == "measurement":
            if measurements is None:
                raise FormulaError("formula_missing_value")
            values.append(measurements[operand])
        elif kind == "number":
            values.append(operand)
        elif kind == "negate":
            values[-1] = -values[-1]
        else:
            right = values.pop()
            if operand == "/" and right == 0:
                raise FormulaError("formula_division_by_zero")
            value = _OPERATORS[operand](values[-1], right)
            if not isfinite(value):
                raise FormulaError("formula_invalid_result")
            values[-1] = value
    return values[0]
