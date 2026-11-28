"""Tests for Mermaid and LaTeX/TikZ syntax validation and auto-repair."""

from __future__ import annotations

import unittest

from services.validation_service import ValidationService


class TestValidationService(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = ValidationService()

    def test_valid_mermaid_passes(self) -> None:
        code = 'flowchart TD\n    A["Start"] --> B["Process"]\n    B --> C(["End"])'
        res = self.validator.validate_mermaid(code)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.errors, [])

    def test_broken_mermaid_detected_and_auto_fixed(self) -> None:
        broken = 'A["Unclosed Quote --> B["Next"]\n    B --> C["Finish"'
        res = self.validator.validate_mermaid(broken)
        self.assertTrue(len(res.errors) > 0)
        self.assertTrue(res.auto_fixed)
        self.assertTrue(res.fixed_code.startswith("flowchart TD"))
        recheck = self.validator.validate_mermaid(res.fixed_code)
        self.assertTrue(recheck.is_valid)

    def test_broken_tikz_detected_and_auto_fixed(self) -> None:
        broken = "\n".join(
            [
                r"\begin{tikzpicture}",
                r"  \node[process] (A) {Input}",
                r"  \draw[->] (A) -- (B)",
            ]
        )
        res = self.validator.validate_tikz(broken)
        self.assertTrue(len(res.errors) > 0)
        self.assertTrue(res.auto_fixed)
        self.assertIn(r"\documentclass", res.fixed_code)
        self.assertIn(r"\end{tikzpicture}", res.fixed_code)
        self.assertIn(r"\end{document}", res.fixed_code)
        recheck = self.validator.validate_tikz(res.fixed_code)
        self.assertTrue(recheck.is_valid)


if __name__ == "__main__":
    unittest.main()
