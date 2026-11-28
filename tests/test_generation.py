"""Tests for prompt parsing, type detection, entity extraction, Mermaid, and TikZ generation."""

from __future__ import annotations

import unittest

from services.diagram_generator import DiagramGenerator
from services.entity_extractor import EntityExtractor
from services.prompt_parser import PromptParser
from utils.config import DIAGRAM_TYPES


class TestGenerationPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = PromptParser()
        self.extractor = EntityExtractor()
        self.generator = DiagramGenerator(ollama_url="http://127.0.0.1:19999")  # Force offline rule-based path

    def test_five_core_prompts_produce_distinct_relevant_diagrams(self) -> None:
        prompts = [
            ("Create a flowchart for a student admission system.", "Flowchart"),
            ("Generate a machine learning pipeline from data collection to model deployment.", "Machine Learning Pipeline"),
            ("Create an ER diagram for a university database with Student, Course, Faculty and Enrollment.", "Entity Relationship Diagram"),
            ("Create a system architecture for an AI chatbot.", "System Architecture Diagram"),
            ("Generate a research methodology diagram for a deep learning project.", "Research Methodology Diagram"),
        ]

        mermaids: list[str] = []
        tikzs: list[str] = []
        for prompt, expected_type in prompts:
            diagram = self.generator.generate_from_prompt(prompt, engine_preference="rule_based")
            self.assertEqual(diagram.diagram_type, expected_type, f"Failed type detection for: {prompt}")
            self.assertEqual(diagram.engine_used, "rule_based")
            self.assertGreaterEqual(len(diagram.nodes), 3)
            self.assertGreaterEqual(len(diagram.edges), 2)
            self.assertIn("<svg", diagram.svg_content)
            self.assertIn(r"\begin{tikzpicture}", diagram.tikz_code)
            mermaids.append(diagram.mermaid_code)
            tikzs.append(diagram.tikz_code)

        # Ensure every prompt generates a genuinely different diagram
        self.assertEqual(len(set(mermaids)), len(prompts))
        self.assertEqual(len(set(tikzs)), len(prompts))

    def test_university_er_extracts_exact_entities(self) -> None:
        prompt = "Create an ER diagram for a university database with Student, Course, Faculty and Enrollment."
        diagram = self.generator.generate_from_prompt(prompt, engine_preference="rule_based")
        labels = {n.label.lower() for n in diagram.nodes}
        for expected in ("student", "course", "faculty", "enrollment"):
            self.assertIn(expected, labels)
        self.assertTrue(diagram.mermaid_code.startswith("erDiagram"))

    def test_all_15_diagram_types_generate_valid_artifacts(self) -> None:
        for dtype in DIAGRAM_TYPES:
            diagram = self.generator.generate_from_prompt(
                f"Create a {dtype} showing component A, step B, validation check, and output C.",
                diagram_type=dtype,
                engine_preference="rule_based",
            )
            self.assertEqual(diagram.diagram_type, dtype)
            self.assertGreaterEqual(len(diagram.nodes), 2)
            self.assertTrue(diagram.mermaid_code.strip())
            self.assertIn(r"\end{tikzpicture}", diagram.tikz_code)
            self.assertIn("</svg>", diagram.svg_content)


if __name__ == "__main__":
    unittest.main()
