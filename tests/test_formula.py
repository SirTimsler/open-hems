"""Regression tests for mixed arithmetic and invalid source readings."""

import unittest
from types import SimpleNamespace

from custom_components.open_hems import workspace
from custom_components.open_hems.formula import (
    FormulaError,
    compile_formula,
    evaluate_formula,
)


class FormulaTest(unittest.TestCase):
    def tokens(self, *values):
        return [
            {"kind": "number", "value": value}
            if isinstance(value, (int, float))
            else {"kind": "entity", "entity": value}
            if value.startswith("sensor.")
            else {"kind": "operator", "value": value}
            for value in values
        ]

    def test_operators_precedence_and_unary_sign(self):
        self.assertEqual(
            evaluate_formula(compile_formula(self.tokens(2, "+", 3, "*", 4)), {}), 14
        )
        self.assertEqual(
            evaluate_formula(
                compile_formula(self.tokens("-", "(", 2, "+", 3, ")", "*", 4)), {}
            ),
            -20,
        )
        self.assertEqual(
            evaluate_formula(compile_formula(self.tokens(12, "/", 3, "/", 2)), {}), 2
        )

    def test_schema_rejects_incomplete_and_unknown_blocks(self):
        for tokens in (
            self.tokens("(", 2, "+", 3),
            self.tokens(2, 3),
            self.tokens(2, "**", 3),
        ):
            with self.subTest(tokens=tokens), self.assertRaises(workspace.vol.Invalid):
                workspace.validate_workspace(
                    {"formulas": [{"id": "bad", "name": "Ungültig", "tokens": tokens}]},
                    {},
                )

    def test_indeterminate_operands_and_zero_divisors(self):
        instructions = compile_formula(self.tokens(2, "/", "sensor.reading"))
        for reading in ("unavailable", "nan", "1_2"):
            with (
                self.subTest(reading=reading),
                self.assertRaisesRegex(FormulaError, "formula_missing_value"),
            ):
                evaluate_formula(
                    instructions, {"sensor.reading": SimpleNamespace(state=reading)}
                )
        with self.assertRaisesRegex(FormulaError, "formula_division_by_zero"):
            evaluate_formula(
                instructions, {"sensor.reading": SimpleNamespace(state="0")}
            )
