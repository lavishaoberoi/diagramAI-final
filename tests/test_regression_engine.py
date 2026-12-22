"""Regression tests for DiagramAI's hardened rule-based graph engine and layout bounds."""

from __future__ import annotations

import unittest

from services.diagram_generator import DiagramGenerator
from services.layout_service import LayoutService


class TestRuleBasedEngineRegression(unittest.TestCase):
    def setUp(self) -> None:
        self.gen = DiagramGenerator()
        self.layout_svc = LayoutService()

    def _assert_clean_bounds_and_no_placeholders(self, diagram) -> None:
        labels = [n.label for n in diagram.nodes]
        for placeholder in ("Entity A", "Entity B", "Relationship Record"):
            self.assertNotIn(placeholder, labels)

        node_ids = {n.id for n in diagram.nodes}
        for e in diagram.edges:
            self.assertIn(e.source, node_ids)
            self.assertIn(e.target, node_ids)

        layout = self.layout_svc.compute_layout(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
        )
        for pn in layout.nodes.values():
            self.assertGreaterEqual(pn.x, 0.0)
            self.assertGreaterEqual(pn.y, 0.0)
            self.assertLessEqual(pn.x + pn.w, layout.width)
            self.assertLessEqual(pn.y + pn.h, layout.height)

    def test_a_er_diagram_with_parenthetical_fields_and_fks(self) -> None:
        prompt = (
            "Create an ER diagram for a university database: "
            "Student (student_id, name, email), "
            "Course (course_id, title, credits), "
            "Enrollment (enrollment_id, student_id, course_id, grade), "
            "Instructor (instructor_id, name, dept_id), "
            "Department (dept_id, name)"
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        self.assertEqual(diag.diagram_type, "Entity Relationship Diagram")
        self.assertEqual(len(diag.nodes), 5)
        self.assertTrue(any(e.source == "Department" and e.target == "Instructor" for e in diag.edges))
        self.assertTrue(any(e.source == "Student" and e.target == "Enrollment" for e in diag.edges))
        self.assertTrue(any(e.source == "Course" and e.target == "Enrollment" for e in diag.edges))
        self._assert_clean_bounds_and_no_placeholders(diag)

    def test_b_multibranch_flowchart_strict_diamonds_and_loopbacks(self) -> None:
        prompt = (
            "Start -> Credit Check -> Approve Loan -> Decision: Score >= 700? -> "
            "Yes: Issue Offer -> End; "
            "No: Decision: Has Co-Signer? -> Yes: Manual Review -> loop back to Approve Loan; "
            "No: Reject Application -> End"
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        self.assertEqual(diag.diagram_type, "Flowchart")
        by_lbl = {n.label: n for n in diag.nodes}
        # Plain action steps must NOT be diamonds
        self.assertEqual(by_lbl["Credit Check"].shape, "rect")
        self.assertEqual(by_lbl["Approve Loan"].shape, "rect")
        # Explicit Decision / ? nodes ARE diamonds
        self.assertEqual(by_lbl["Score >= 700?"].shape, "diamond")
        self.assertEqual(by_lbl["Has Co-Signer?"].shape, "diamond")
        # Nested No branch attaches to Has Co-Signer?, not End
        self.assertEqual([e for e in diag.edges if e.source == by_lbl["End"].id], [])
        self.assertTrue(
            any(
                e.source == by_lbl["Has Co-Signer?"].id
                and e.target == by_lbl["Reject Application"].id
                and e.label == "No"
                for e in diag.edges
            )
        )
        # Loopback edge has is_loopback=True and targets Approve Loan
        loop_edges = [e for e in diag.edges if (e.metadata or {}).get("is_loopback")]
        self.assertEqual(len(loop_edges), 1)
        self.assertEqual(loop_edges[0].source, by_lbl["Manual Review"].id)
        self.assertEqual(loop_edges[0].target, by_lbl["Approve Loan"].id)
        self._assert_clean_bounds_and_no_placeholders(diag)

    def test_c_fanout_fanin_architecture_with_broker_and_cache(self) -> None:
        prompt = (
            "Create a ride-sharing backend architecture with User App, Driver App, API Gateway, "
            "Auth Service, Ride Matching Service, Trip Service, Payment Service, "
            "Notification Service, Receipt Service, Redis Cache, Geospatial Database, and Message Queue."
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        self.assertEqual(diag.diagram_type, "System Architecture Diagram")
        by_lbl = {n.label: n for n in diag.nodes}
        self.assertEqual(by_lbl["API Gateway"].shape, "rect")
        self.assertEqual(by_lbl["Message Queue"].shape, "queue")
        self.assertEqual(by_lbl["Redis Cache"].shape, "cylinder")
        self.assertTrue(any(e.source == by_lbl["Ride Matching Service"].id and e.target == by_lbl["Redis Cache"].id and e.label == "Cache" for e in diag.edges))
        self.assertTrue(any(e.source == by_lbl["Message Queue"].id and e.target == by_lbl["Notification Service"].id for e in diag.edges))
        self._assert_clean_bounds_and_no_placeholders(diag)

    def test_d_conversational_phrasing_strips_filler_and_avoids_placeholders(self) -> None:
        prompt = (
            "Please create a clean diagram of an online learning platform. "
            "Make sure to show the main components: Student Portal, API Gateway, Course Service, "
            "Video Streaming Service, Quiz Service, Progress Database, and Redis Cache. "
            "Illustrate how data flows between components."
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        labels = [n.label for n in diag.nodes]
        self.assertEqual(len(labels), 7)
        for filler in ("Make Sure", "Illustrate", "Data Flows", "Clean Diagram"):
            self.assertFalse(any(filler.lower() in lbl.lower() for lbl in labels), f"Filler found in {labels}")
        self._assert_clean_bounds_and_no_placeholders(diag)

    def test_e_transformer_duplicate_layernorm_and_explicit_skips(self) -> None:
        prompt = (
            "Transformer Encoder: Token Input -> Positional Embedding -> Multi-Head Attention -> "
            "Add & LayerNorm -> Feed Forward Network -> Add & LayerNorm; "
            "Positional Embedding -> Add & LayerNorm; "
            "Add & LayerNorm -> Add & LayerNorm"
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        self.assertEqual(diag.diagram_type, "Neural Network Architecture")
        norm_nodes = [n for n in diag.nodes if n.label == "Add & LayerNorm"]
        self.assertEqual(len(norm_nodes), 2)
        self.assertNotEqual(norm_nodes[0].id, norm_nodes[1].id)
        skip_edges = [e for e in diag.edges if (e.metadata or {}).get("connection_type") == "skip"]
        self.assertEqual(len(skip_edges), 2)
        self.assertEqual(skip_edges[0].target, norm_nodes[0].id)
        self.assertEqual(skip_edges[1].target, norm_nodes[1].id)
        self._assert_clean_bounds_and_no_placeholders(diag)

    def test_f_prefixed_loopback_unicode_mfa_flowchart(self) -> None:
        prompt = (
            "Start → Auth / SSO Login → Check MFA → Decision: MFA Verified? → "
            "Yes: Grant Access → End; "
            "No: Decision: Retry Allowed? → Yes: loop back to Auth / SSO Login; "
            "No: Lock Account → End"
        )
        diag = self.gen.generate_from_prompt(prompt, engine_preference="rule_based")
        self.assertEqual(diag.diagram_type, "Flowchart")
        labels = [n.label for n in diag.nodes]
        self.assertFalse(any("loop back" in lbl.lower() for lbl in labels), f"Unexpected Loop Back node in {labels}")
        by_lbl = {n.label: n for n in diag.nodes}
        loop_edges = [e for e in diag.edges if (e.metadata or {}).get("is_loopback")]
        self.assertEqual(len(loop_edges), 1)
        self.assertEqual(loop_edges[0].source, by_lbl["Retry Allowed?"].id)
        self.assertEqual(loop_edges[0].target, by_lbl["Auth / SSO Login"].id)
        self.assertEqual(loop_edges[0].label, "Yes")
        self._assert_clean_bounds_and_no_placeholders(diag)


if __name__ == "__main__":
    unittest.main()
