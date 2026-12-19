"""Tests for Mermaid and LaTeX/TikZ syntax validation and auto-repair."""

from __future__ import annotations

import unittest

from database.models import DiagramEdge, DiagramNode
from services.diagram_generator import DiagramGenerator
from services.mermaid_generator import MermaidGenerator
from services.validation_service import ValidationService
from utils.config import EXAMPLE_PROMPTS


class TestValidationService(unittest.TestCase):
    def setUp(self) -> None:
        self.validator = ValidationService()

    def test_valid_mermaid_passes(self) -> None:
        code = 'flowchart TD\n    A["Start"] --> B["Process"]\n    B --> C(["End"])'
        res = self.validator.validate_mermaid(code)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.errors, [])

    def test_multiline_and_quoted_brackets_no_false_positives(self) -> None:
        code = "\n".join(
            [
                "flowchart TD",
                '    A["Line 1',
                '    Line 2 (with parens) [and brackets]"] --> B["Node (2)"]',
                '    %% comment with [unbalanced (stuff',
                '    B --> C(["Done"])',
            ]
        )
        res = self.validator.validate_mermaid(code)
        self.assertTrue(res.is_valid, f"Unexpected errors: {res.errors}")
        self.assertEqual(res.errors, [])

    def test_er_crows_foot_connectors_no_false_brace_warning(self) -> None:
        code = "\n".join(
            [
                "erDiagram",
                "    STUDENT {",
                "        string student_id PK",
                "        string name",
                "    }",
                "    COURSE {",
                "        string course_id PK",
                "        string title",
                "    }",
                '    STUDENT ||--|{ COURSE : "enrolls in"',
                '    COURSE }o--o{ STUDENT : "optional"',
            ]
        )
        res = self.validator.validate_mermaid(code)
        self.assertTrue(res.is_valid, f"Unexpected errors: {res.errors}")
        self.assertEqual(res.errors, [])

    def test_mermaid_generator_uses_br_and_quotes_parens(self) -> None:
        gen = MermaidGenerator()
        nodes = [
            DiagramNode(id="N1", label="Line 1\nLine 2 (v1)", shape="rect"),
            DiagramNode(id="N2", label="Output [0, 1]", shape="round"),
        ]
        edges = [DiagramEdge(source="N1", target="N2", label="next (step)")]
        mmd = gen.generate("Flowchart", "TD", nodes, edges)
        self.assertIn("Line 1<br/>Line 2 (v1)", mmd)
        self.assertNotIn("Line 1\nLine 2", mmd)
        res = self.validator.validate_mermaid(mmd)
        self.assertTrue(res.is_valid, f"Unexpected errors: {res.errors}")

    def test_builtin_example_prompts_zero_validation_errors(self) -> None:
        diag_gen = DiagramGenerator()
        for ex in EXAMPLE_PROMPTS:
            diagram = diag_gen.generate_from_prompt(
                ex["prompt"],
                diagram_type=ex["type"],
                engine_preference="rule_based",
            )
            m_res = self.validator.validate_mermaid(diagram.mermaid_code)
            self.assertTrue(m_res.is_valid, f"{ex['title']} Mermaid invalid: {m_res.errors}")
            self.assertEqual(m_res.errors, [], f"{ex['title']} Mermaid errors: {m_res.errors}")
            t_res = self.validator.validate_tikz(diagram.tikz_code)
            self.assertTrue(t_res.is_valid, f"{ex['title']} TikZ invalid: {t_res.errors}")
            self.assertEqual(t_res.errors, [], f"{ex['title']} TikZ errors: {t_res.errors}")
            self.assertEqual(
                diagram.validation_warnings,
                [],
                f"{ex['title']} had validation warnings: {diagram.validation_warnings}",
            )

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
