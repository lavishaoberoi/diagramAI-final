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

    def test_complex_multisection_ai_pipeline_prompt(self) -> None:
        prompt = """Design a clean AI Pipeline & Agent Architecture diagram.

Purpose & Scope:
Show end-to-end flow from user input to monitored output.

Nodes to Include:
1. [User / Client Input] - Web app, mobile, or API request
2. [Preprocessing & Validation] - Sanitization, schema check, PII masking
3. [Retrieval / Vector DB] - (e.g., Pinecone/FAISS) semantic search
4. [Model / Agent Engine] - LLM, vision model, or classifier
5. [Evaluation / Threshold Gate] - Quality score check
6. [Guardrails & Safety] - Policy & hallucination filter
7. [Output & Formatting] - Structured JSON/UI response
8. [Monitoring & Logging] - Telemetry, latency, and feedback loop

Visual Style:
- Modern look on a white background
- One primary accent (#2563EB or #0EA5E9)
- Soft pastel tints for each zone
- Rounded rectangles for services, cylinders for databases/vector stores
- Dashed borders for external APIs
- Sans-serif typography
- Orthogonal connectors
- Include a compact legend for line styles
"""
        diagram = self.generator.generate_from_prompt(
            prompt,
            diagram_type="Auto-Detect",
            engine_preference="rule_based",
        )
        labels = [n.label for n in diagram.nodes]
        # 1. Zero style/layout instructions appear as nodes
        joined_labels = " | ".join(labels).lower()
        for forbidden in ("2563eb", "pastel", "sans-serif", "orthogonal", "legend", "modern look", "dashed border", "rounded rectangle"):
            self.assertNotIn(forbidden, joined_labels)
        # 2. Clean node count and no broken unmatched brackets/quotes
        self.assertEqual(len(diagram.nodes), 8, f"Unexpected node list: {labels}")
        for lbl in labels:
            self.assertEqual(lbl.count("["), lbl.count("]"), f"Unbalanced [] in {lbl}")
            self.assertEqual(lbl.count("("), lbl.count(")"), f"Unbalanced () in {lbl}")
            self.assertEqual(lbl.count('"') % 2, 0, f"Unbalanced quotes in {lbl}")
        self.assertEqual(diagram.validation_warnings, [])
        # 3. 'Meets Threshold' only attached to a decision diamond (never to non-decision nodes)
        node_map = {n.id: n for n in diagram.nodes}
        for e in diagram.edges:
            if e.label in {"Meets Threshold", "PASS", "FAIL", "Yes / Pass"}:
                src = node_map[e.source]
                self.assertEqual(src.role, "decision", f"Conditional edge '{e.label}' attached to non-decision node '{src.label}'")

    def test_default_rule_based_and_nvidia_byok_fallback(self) -> None:
        from unittest.mock import patch
        from database.models import AppSettings
        from services.nvidia_service import NvidiaService

        self.assertEqual(AppSettings().engine_preference, "rule_based")

        # Missing key falls back cleanly to rule_based with warning
        with patch.dict("os.environ", {"NVIDIA_API_KEY": ""}, clear=False):
            diag = self.generator.generate_from_prompt(
                "Create a flowchart for student admission",
                engine_preference="nvidia_api",
                nvidia_api_key="",
            )
            self.assertEqual(diag.engine_used, "rule_based")
            self.assertIn("Rule-Based Engine", diag.fallback_warning)
            self.assertGreaterEqual(len(diag.nodes), 3)

        # Invalid key (HTTP 401) falls back cleanly to rule_based with warning
        class _Resp401:
            status_code = 401

        with patch("services.nvidia_service.requests.post", return_value=_Resp401()):
            diag = self.generator.generate_from_prompt(
                "Create a flowchart for student admission",
                engine_preference="nvidia_api",
                nvidia_api_key="nvapi-invalid-test",
            )
            self.assertEqual(diag.engine_used, "rule_based")
            self.assertIn("rejected", diag.fallback_warning.lower())

        # Valid NVIDIA response uses nvidia_api engine
        class _Resp200:
            status_code = 200

            @staticmethod
            def json() -> dict:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"title":"Admission","diagram_type":"Flowchart","direction":"TD","nodes":[{"id":"N1","label":"Apply","shape":"round","role":"terminal"},{"id":"N2","label":"Enroll","shape":"round","role":"terminal"}],"edges":[{"source":"N1","target":"N2","label":"next","style":"solid"}]}'
                            }
                        }
                    ]
                }

        with patch("services.nvidia_service.requests.post", return_value=_Resp200()):
            diag = self.generator.generate_from_prompt(
                "Create a flowchart for student admission",
                engine_preference="nvidia_api",
                nvidia_api_key="nvapi-valid-test",
            )
            self.assertEqual(diag.engine_used, "nvidia_api")
            self.assertEqual(diag.fallback_warning, "")

        # Status never exposes key value
        with patch.dict("os.environ", {"NVIDIA_API_KEY": "nvapi-secret-value"}, clear=False):
            st = NvidiaService().get_status()
            self.assertTrue(st.env_key_configured)
            self.assertNotIn("nvapi-secret-value", str(st))


if __name__ == "__main__":
    unittest.main()
