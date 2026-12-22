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

    def test_airbnb_system_architecture_parallel_fanout(self) -> None:
        prompt = (
            "Create a clean system design architecture diagram for Airbnb. "
            "Show the main components: User App, API Gateway, Authentication Service, "
            "Listing Service, Search Service, Booking Service, Payment Service, "
            "Notification Service, and Databases. Illustrate how these services interact, "
            "how bookings and payments are processed, and how data flows between components."
        )
        diag = self.generator.generate_from_prompt(
            prompt,
            diagram_type="Auto-Detect",
            engine_preference="rule_based",
        )
        self.assertEqual(diag.diagram_type, "System Architecture Diagram")
        labels = [n.label for n in diag.nodes]
        self.assertEqual(
            labels,
            [
                "User App",
                "API Gateway",
                "Authentication Service",
                "Listing Service",
                "Search Service",
                "Booking Service",
                "Payment Service",
                "Notification Service",
                "Databases",
            ],
        )
        gw = next(n for n in diag.nodes if n.label == "API Gateway")
        self.assertNotEqual(gw.shape, "diamond")
        self.assertEqual(gw.shape, "rect")

        # Confirm parallel fan-out from API Gateway to all 6 services
        gw_targets = {e.target for e in diag.edges if e.source == gw.id}
        self.assertEqual(len(gw_targets), 6)
        self.assertTrue(all(e.label != "Flow" for e in diag.edges))

    def test_three_arrow_branch_and_ecommerce_prompts(self) -> None:
        # 1. E-commerce architecture: no duplicate edges, Cache -> Redis Cache, Message Queue shape
        p1 = (
            "Create an E-commerce system architecture with User App, API Gateway, Auth Service, "
            "Cart Service, Order Service, Payment Service, Notification Service, PostgreSQL Database, "
            "Redis Cache, Message Queue"
        )
        d1 = self.generator.generate_from_prompt(p1, engine_preference="rule_based")
        edge_pairs = [(e.source, e.target) for e in d1.edges]
        self.assertEqual(len(edge_pairs), len(set(edge_pairs)), "Duplicate edges found")
        node_by_lbl = {n.label: n for n in d1.nodes}
        self.assertEqual(node_by_lbl["Message Queue"].shape, "queue")
        cache_edges = [e for e in d1.edges if e.label == "Cache"]
        self.assertTrue(all(e.target == node_by_lbl["Redis Cache"].id for e in cache_edges))

        # 2. Short arrow prompt: trailing Database preserved and all 3 services converge into Database
        p2 = "User App -> API Gateway -> Auth Service, Booking Service, Payment Service -> Database"
        d2 = self.generator.generate_from_prompt(p2, engine_preference="rule_based")
        self.assertEqual(len(d2.nodes), 6)
        db_node = next(n for n in d2.nodes if n.label == "Database")
        db_sources = {e.source for e in d2.edges if e.target == db_node.id}
        self.assertEqual(len(db_sources), 3)

        # 3. ML flowchart prompt: No branches from Decision diamond, Retrain Model loops back to Model Evaluation
        p3 = (
            "Start -> Data Collection -> Feature Engineering -> Model Training -> Model Evaluation -> "
            "Decision: Accuracy >= 90%? -> Yes: Deploy Model -> Monitor Production -> End; "
            "No: Hyperparameter Tuning -> Retrain Model -> loop back to Model Evaluation"
        )
        d3 = self.generator.generate_from_prompt(p3, engine_preference="rule_based")
        self.assertEqual(d3.title, "ML Pipeline Flowchart")
        n3 = {n.label: n for n in d3.nodes}
        self.assertIn("Deploy Model", n3)
        self.assertIn("Hyperparameter Tuning", n3)
        self.assertNotIn("Loop Back", n3)
        self.assertNotEqual(n3["Retrain Model"].role, "terminal")
        dec_id = n3["Accuracy >= 90%?"].id
        no_edges = [e for e in d3.edges if e.label == "No"]
        self.assertEqual(len(no_edges), 1)
        self.assertEqual(no_edges[0].source, dec_id)
        self.assertEqual(no_edges[0].target, n3["Hyperparameter Tuning"].id)
        loop_edges = [e for e in d3.edges if e.label == "Loop Back"]
        self.assertEqual(len(loop_edges), 1)
        self.assertEqual(loop_edges[0].source, n3["Retrain Model"].id)
        self.assertEqual(loop_edges[0].target, n3["Model Evaluation"].id)
        end_outgoing = [e for e in d3.edges if e.source == n3["End"].id]
        self.assertEqual(end_outgoing, [])

    def test_six_checklist_prompts_er_auth_rideshare_transformer_fanout_chat(self) -> None:
        # 1. University ER with parenthetical attributes
        d1 = self.generator.generate_from_prompt(
            "Create an ER diagram for a university database: Student (student_id, name, email), Course (course_id, title, credits), Enrollment (enrollment_id, student_id, course_id, grade), Instructor (instructor_id, name, dept_id), Department (dept_id, name)",
            engine_preference="rule_based",
        )
        self.assertEqual([n.label for n in d1.nodes], ["Student", "Course", "Enrollment", "Instructor", "Department"])
        self.assertEqual(d1.nodes[0].attributes, ["PK student_id", "name", "email"])
        self.assertTrue(any(e.source == "Department" and e.target == "Instructor" for e in d1.edges))

        # 2. Auth Flowchart with two decision diamonds and loopback
        d2 = self.generator.generate_from_prompt(
            "Start -> User Login -> Enter Credentials -> Validate Input -> Decision: Credentials Valid? -> Yes: Issue JWT Token -> Redirect to Dashboard -> End; No: Increment Failed Attempts -> Decision: Attempts < 3? -> Yes: Show Retry Error -> loop back to User Login; No: Lock Account -> Send Alert Email -> End",
            engine_preference="rule_based",
        )
        n2 = {n.label: n for n in d2.nodes}
        for req in ("Issue JWT Token", "Increment Failed Attempts", "Attempts < 3?", "Show Retry Error", "Send Alert Email"):
            self.assertIn(req, n2)
        self.assertEqual([e for e in d2.edges if e.source == n2["End"].id], [])
        self.assertTrue(any(e.source == n2["Show Retry Error"].id and e.target == n2["User Login"].id for e in d2.edges))

        # 3. Ride-Sharing Backend
        d3 = self.generator.generate_from_prompt(
            "Create a ride-sharing backend architecture with User App, Driver App, API Gateway, Auth Service, Ride Matching Service, Trip Service, Payment Service, Notification Service, Receipt Service, Redis Cache, Geospatial Database, and Message Queue.",
            engine_preference="rule_based",
        )
        n3 = {n.label: n for n in d3.nodes}
        self.assertEqual(n3["Driver App"].role, "actor")
        self.assertTrue(any(e.source == n3["Ride Matching Service"].id and e.target == n3["Redis Cache"].id for e in d3.edges))
        self.assertTrue(any(e.source == n3["Ride Matching Service"].id and e.target == n3["Geospatial Database"].id for e in d3.edges))
        self.assertTrue(any(e.source == n3["Message Queue"].id and e.target == n3["Notification Service"].id for e in d3.edges))
        self.assertTrue(any(e.source == n3["Message Queue"].id and e.target == n3["Receipt Service"].id for e in d3.edges))

        # 4. Transformer Encoder with residual skip connections
        d4 = self.generator.generate_from_prompt(
            "Create a Transformer Encoder neural network architecture with Token Input, Positional Embedding, Multi-Head Self-Attention, Add & Norm, Feed Forward Network, Add & Norm (Output) and residual skip connections.",
            engine_preference="rule_based",
        )
        self.assertEqual(d4.diagram_type, "Neural Network Architecture")
        self.assertEqual(len(d4.nodes), 6)
        self.assertEqual(len([e for e in d4.edges if (e.metadata or {}).get("connection_type") == "skip"]), 2)

        # 5. Fan-Out / Fan-In
        d5 = self.generator.generate_from_prompt(
            "Web Client -> Load Balancer -> Service A, Service B, Service C -> Aggregator -> Final Response",
            engine_preference="rule_based",
        )
        n5 = {n.label: n for n in d5.nodes}
        self.assertEqual({e.target for e in d5.edges if e.source == n5["Load Balancer"].id}, {n5["Service A"].id, n5["Service B"].id, n5["Service C"].id})
        self.assertEqual({e.source for e in d5.edges if e.target == n5["Aggregator"].id}, {n5["Service A"].id, n5["Service B"].id, n5["Service C"].id})

        # 6. Real-Time Chat App
        d6 = self.generator.generate_from_prompt(
            "Create a real-time chat app architecture with Mobile App, Web App, WebSocket Server, Presence Service, Message Service, Redis Pub/Sub, and MongoDB.",
            engine_preference="rule_based",
        )
        self.assertEqual(d6.diagram_type, "System Architecture Diagram")
        self.assertEqual([n.label for n in d6.nodes], ["Mobile App", "Web App", "WebSocket Server", "Presence Service", "Message Service", "Redis Pub/Sub", "MongoDB"])


if __name__ == "__main__":
    unittest.main()
