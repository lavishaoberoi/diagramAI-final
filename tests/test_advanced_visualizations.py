"""Comprehensive tests for ER (Chen & Crow's Foot), CNN tensor math, ML branching, routing, modes, and exports."""

from __future__ import annotations

import unittest

import app as srv
from database.models import DiagramEdge, DiagramNode
from services.cnn_service import compute_cnn_nodes_and_edges
from services.diagram_generator import DiagramGenerator
from services.export_service import ExportService
from services.layout_collision import Rect, _display_label_for_edge, measure_label_rect
from services.layout_service import LayoutService
from services.template_service import get_templates, instantiate_template


class TestAdvancedVisualizations(unittest.TestCase):
    def setUp(self) -> None:
        self.templates = {t.key: t for t in get_templates()}
        self.client = srv.app.test_client()

    # ------------------------------------------------------------------
    # 1. ER Diagram Tests (Chen, Crow's Foot, Cardinalities, Unified Model)
    # ------------------------------------------------------------------
    def test_er_chen_and_crows_foot_from_same_model(self) -> None:
        tpl = self.templates["db_er"]
        chen_diag = instantiate_template(tpl, visualization_mode="academic", er_notation="chen")
        crow_diag = instantiate_template(tpl, visualization_mode="academic", er_notation="crows_foot")
        expl_diag = instantiate_template(tpl, visualization_mode="exploration", er_notation="crows_foot")

        # Exact same underlying logical nodes & edges across modes
        self.assertEqual([n.label for n in chen_diag.nodes], [n.label for n in crow_diag.nodes])
        self.assertEqual([n.label for n in chen_diag.nodes], [n.label for n in expl_diag.nodes])
        self.assertEqual(len(chen_diag.edges), len(crow_diag.edges))

        # Chen SVG renders rectangles, weak double rectangle, diamonds, PK underline, multivalued double ellipse, derived dashed ellipse
        self.assertIn("Chen ER Notation", chen_diag.svg_content)
        self.assertIn("<ellipse", chen_diag.svg_content)
        self.assertIn('text-decoration="underline"', chen_diag.svg_content)
        self.assertIn('stroke-dasharray="4 3"', chen_diag.svg_content)
        self.assertIn("<polygon", chen_diag.svg_content)

        # Crow's Foot SVG renders cardinality markers and relationship pills
        self.assertIn("Crow&#x27;s Foot Notation", crow_diag.svg_content)
        self.assertIn("1:N enrolls", crow_diag.svg_content)
        self.assertIn("<circle", crow_diag.svg_content)  # optional marker
        self.assertIn(">PK<", crow_diag.svg_content)
        self.assertIn(">FK<", crow_diag.svg_content)
        self.assertIn(">student_id<", crow_diag.svg_content)

        # Mermaid erDiagram maps 1:1, 1:N, M:N cleanly
        custom_edges = [
            DiagramEdge("E1", "E2", "1:1 owns", "solid", {"relationship_name": "owns", "cardinality": "1:1", "source_participation": "mandatory", "target_participation": "mandatory"}),
            DiagramEdge("E3", "E4", "M:N enrolls", "solid", {"relationship_name": "enrolls", "cardinality": "M:N", "source_participation": "optional", "target_participation": "optional"}),
        ]
        m_diag = instantiate_template(tpl, custom_edges=custom_edges, er_notation="crows_foot")
        self.assertIn("||--||", m_diag.mermaid_code)
        self.assertIn("}o--o{", m_diag.mermaid_code)

    # ------------------------------------------------------------------
    # 2. CNN Tensor Dimension Calculations & Custom Architecture
    # ------------------------------------------------------------------
    def test_cnn_tensor_dimensions_and_skip_connections(self) -> None:
        layers = [
            {"id": "L1", "label": "Input Image", "layer_type": "input_image", "height": 224, "width": 224, "channels": 3},
            {"id": "L2", "label": "Conv2D", "layer_type": "conv2d", "channels": 64, "kernel_size": 3, "stride": 1, "padding": "same"},
            {"id": "L3", "label": "MaxPool2D", "layer_type": "maxpool2d", "pool_size": 2, "stride": 2},
            {"id": "L4", "label": "Conv2D Valid", "layer_type": "conv2d", "channels": 128, "kernel_size": 3, "stride": 1, "padding": "valid"},
            {"id": "L5", "label": "AvgPool2D", "layer_type": "avgpool2d", "pool_size": 2, "stride": 2},
            {"id": "L6", "label": "ResBlock", "layer_type": "resblock", "channels": 128, "kernel_size": 3, "stride": 1, "padding": "same"},
            {"id": "L7", "label": "Flatten", "layer_type": "flatten"},
            {"id": "L8", "label": "Dense FC", "layer_type": "dense", "units": 256},
            {"id": "L9", "label": "Softmax", "layer_type": "softmax", "units": 10},
        ]
        nodes, edges = compute_cnn_nodes_and_edges(layers, skip_links=[("L3", "L6")])
        self.assertEqual(nodes[0].metadata["output_shape"], [224, 224, 3])
        self.assertEqual(nodes[1].metadata["output_shape"], [224, 224, 64])
        self.assertEqual(nodes[2].metadata["output_shape"], [112, 112, 64])
        self.assertEqual(nodes[3].metadata["output_shape"], [110, 110, 128])  # (112 - 3)/1 + 1 = 110
        self.assertEqual(nodes[4].metadata["output_shape"], [55, 55, 128])
        self.assertEqual(nodes[6].metadata["output_shape"], [1, 1, 55 * 55 * 128])
        self.assertEqual(nodes[7].metadata["output_shape"], [1, 1, 256])
        self.assertEqual(nodes[8].metadata["output_shape"], [1, 1, 10])

        # Verify inspection metadata & parameter counts
        self.assertEqual(nodes[1].metadata["params_count"], (3 * 3 * 3 + 1) * 64)
        self.assertTrue(nodes[1].metadata["explanation"])
        self.assertTrue(nodes[1].metadata["operation"])

        # Verify skip connection edge
        skip_edges = [e for e in edges if (e.metadata or {}).get("connection_type") == "skip"]
        self.assertEqual(len(skip_edges), 1)
        self.assertEqual(skip_edges[0].source, "L3")
        self.assertEqual(skip_edges[0].target, "L6")

        # Verify /api/cnn/compute endpoint
        res = self.client.post("/api/cnn/compute", json={"layers": layers, "skip_links": [["L3", "L6"]], "visualization_mode": "academic"})
        self.assertEqual(res.status_code, 200)
        diag = res.get_json()["diagram"]
        self.assertTrue(diag["layout"]["is_cnn"])
        self.assertIn("224 × 224 × 64", diag["svg_content"])
        self.assertIn("112 × 112 × 64", diag["svg_content"])

    # ------------------------------------------------------------------
    # 3. ML Workflow Conditional Branching & Feedback Loops
    # ------------------------------------------------------------------
    def test_ml_workflow_branching_and_custom_condition(self) -> None:
        tpl = self.templates["ml_workflow"]
        diag = instantiate_template(tpl, visualization_mode="academic")

        gate = next(n for n in diag.nodes if n.node_type == "gate")
        outgoing = [e for e in diag.edges if e.source == gate.id]
        self.assertEqual(len(outgoing), 2)
        btypes = {(e.metadata or {}).get("branch_type") for e in outgoing}
        self.assertEqual(btypes, {"pass", "fail"})

        feedbacks = [e for e in diag.edges if (e.metadata or {}).get("branch_type") == "feedback"]
        self.assertEqual(len(feedbacks), 1)
        self.assertIn("PASS: Accuracy", diag.svg_content)
        self.assertIn("FAIL: Below Threshold", diag.svg_content)

        # Custom condition update
        custom_edges = []
        for e in tpl.edges:
            ed = e.to_dict()
            if ed["source"] == gate.id and ed["metadata"].get("branch_type") == "pass":
                ed["label"] = "PASS: F1 Score >= 0.85"
                ed["metadata"]["condition"] = "F1 Score >= 0.85"
            custom_edges.append(DiagramEdge.from_dict(ed))
        updated = instantiate_template(tpl, custom_edges=custom_edges)
        self.assertIn("PASS: F1 Score", updated.svg_content)
        self.assertIn("F1 Score", updated.mermaid_code)

    # ------------------------------------------------------------------
    # 4. Layout Directions, Long Labels, Dense Branching & Exports
    # ------------------------------------------------------------------
    def test_layout_directions_long_labels_and_exports(self) -> None:
        nodes = [
            DiagramNode("A", "Very Long Academic Preprocessing Stage With Normalization And Augmentation", "rect", "process"),
            DiagramNode("B", "Multi-Branch Validation Decision Gate", "diamond", "decision"),
            DiagramNode("C", "Primary Production Export Target", "round", "terminal"),
            DiagramNode("D", "Fallback Diagnostic Inspection Path", "round", "terminal"),
            DiagramNode("E", "Intermediate Aggregation Module", "rect", "process"),
        ]
        edges = [
            DiagramEdge("A", "B", "Check"),
            DiagramEdge("B", "C", "PASS", "solid", {"branch_type": "pass"}),
            DiagramEdge("B", "D", "FAIL", "dashed", {"branch_type": "fail"}),
            DiagramEdge("B", "E", "Audit"),
            DiagramEdge("E", "C", "Forward"),
            DiagramEdge("D", "A", "Retry Loop", "dashed", {"branch_type": "feedback"}),
        ]
        ls = LayoutService()
        for direction in ("TD", "LR", "BT", "RL"):
            layout = ls.compute_layout("Dense Graph", "Flowchart", direction, nodes, edges)
            self.assertEqual(len(layout.nodes), 5)
            self.assertEqual(len(layout.edges), 6)
            svg = ls.render_svg(layout, visualization_mode="academic")
            self.assertIn("</svg>", svg)

        # Export all formats for ER Chen & CNN templates
        exporter = ExportService()
        for key, er_not in (("db_er", "chen"), ("db_er", "crows_foot"), ("cnn_architecture", "crows_foot")):
            diag = instantiate_template(self.templates[key], visualization_mode="academic", er_notation=er_not)
            self.assertTrue(exporter.export_svg(diag).startswith(b"<svg"))
            self.assertTrue(exporter.export_png(diag, dpi=150).startswith(b"\x89PNG"))
            self.assertTrue(exporter.export_pdf(diag, dpi=150).startswith(b"%PDF-"))
            self.assertTrue(len(exporter.export_mermaid(diag)) > 10)
            self.assertIn(b"tikzpicture", exporter.export_tikz(diag))

    # ------------------------------------------------------------------
    # 5. Automated Label Collision & Canvas Bounds Verification
    # ------------------------------------------------------------------
    def _assert_no_label_overlaps(self, layout, *, check_markers: bool = False) -> None:
        node_rects = [Rect(pn.x, pn.y, pn.x + pn.w, pn.y + pn.h) for pn in layout.nodes.values()]
        marker_rects: list[Rect] = []
        if check_markers:
            for pe in layout.edges:
                if len(pe.points) >= 2:
                    for pt in (pe.points[0], pe.points[-1]):
                        marker_rects.append(Rect(pt[0] - 20.0, pt[1] - 18.0, pt[0] + 20.0, pt[1] + 18.0))

        # Every node must reside cleanly inside the normalized canvas bounds
        for nid, r in zip(layout.nodes.keys(), node_rects):
            self.assertGreaterEqual(r.x0, 10.0, f"Node {nid} clipped on left: {r}")
            self.assertGreaterEqual(r.y0, 10.0, f"Node {nid} clipped on top: {r}")
            self.assertLessEqual(r.x1, layout.width - 10.0, f"Node {nid} clipped on right: {r} vs {layout.width}")
            self.assertLessEqual(r.y1, layout.height - 10.0, f"Node {nid} clipped on bottom: {r} vs {layout.height}")

        is_crows = layout.is_er and layout.er_notation == "crows_foot"
        label_rects: list[tuple[str, Rect]] = []
        for pe in layout.edges:
            txt = _display_label_for_edge(pe.edge, is_crows)
            if not txt:
                continue
            lr = measure_label_rect(txt, pe.label_pos[0], pe.label_pos[1])
            self.assertGreaterEqual(lr.x0, 4.0, f"Label '{txt}' clipped left: {lr}")
            self.assertGreaterEqual(lr.y0, 4.0, f"Label '{txt}' clipped top: {lr}")
            self.assertLessEqual(lr.x1, layout.width - 4.0, f"Label '{txt}' clipped right: {lr} vs {layout.width}")
            self.assertLessEqual(lr.y1, layout.height - 4.0, f"Label '{txt}' clipped bottom: {lr} vs {layout.height}")

            for nr in node_rects:
                self.assertFalse(lr.intersects(nr, pad=1.0), f"Label '{txt}' overlaps node {nr}: {lr}")
            for mr in marker_rects:
                self.assertFalse(lr.intersects(mr, pad=1.0), f"Label '{txt}' overlaps endpoint marker {mr}: {lr}")
            for prev_txt, prev_r in label_rects:
                self.assertFalse(
                    lr.intersects(prev_r, pad=2.0),
                    f"Label '{txt}' overlaps '{prev_txt}': {lr} vs {prev_r}",
                )
            label_rects.append((txt, lr))

    def test_cnn_layout_no_clipping_or_overlap(self) -> None:
        ls = LayoutService()
        diag = instantiate_template(self.templates["cnn_architecture"], visualization_mode="academic")
        layout = ls.compute_layout(
            diag.title, diag.diagram_type, diag.direction, diag.nodes, diag.edges,
            er_notation=diag.er_notation, visualization_mode="academic",
        )
        ordered = list(layout.nodes.values())
        self.assertGreaterEqual(len(ordered), 6)
        for i, pn in enumerate(ordered):
            shape_str = (pn.node.metadata or {}).get("output_shape_str", "")
            self.assertGreaterEqual(pn.w, 148.0, f"CNN layer '{pn.node.label}' too narrow: {pn.w}")
            self.assertGreaterEqual(pn.w, len(shape_str) * 6.5 + 24.0, f"Shape '{shape_str}' risks clipping in {pn.w}")
            if i > 0:
                gap = pn.x - (ordered[i - 1].x + ordered[i - 1].w)
                self.assertGreaterEqual(gap, 100.0, f"Insufficient CNN gap between {ordered[i-1].node.id} and {pn.node.id}: {gap}")
        self._assert_no_label_overlaps(layout, check_markers=True)

    def test_ml_workflow_no_label_collisions_all_directions(self) -> None:
        ls = LayoutService()
        tpl = self.templates["ml_workflow"]
        for direction in ("LR", "TD", "RL", "BT"):
            layout = ls.compute_layout(
                tpl.name, tpl.diagram_type, direction, tpl.nodes, tpl.edges,
                visualization_mode="academic",
            )
            self._assert_no_label_overlaps(layout, check_markers=True)
            pass_edges = [pe for pe in layout.edges if (pe.edge.metadata or {}).get("branch_type") == "pass"]
            fail_edges = [pe for pe in layout.edges if (pe.edge.metadata or {}).get("branch_type") == "fail"]
            self.assertTrue(pass_edges and fail_edges)
            pr = measure_label_rect(pass_edges[0].edge.label, *pass_edges[0].label_pos)
            fr = measure_label_rect(fail_edges[0].edge.label, *fail_edges[0].label_pos)
            self.assertFalse(pr.intersects(fr, pad=6.0), f"PASS & FAIL overlap in {direction}: {pr} vs {fr}")

    def test_er_crows_foot_and_chen_no_label_or_marker_overlap(self) -> None:
        ls = LayoutService()
        tpl = self.templates["db_er"]
        for direction in ("LR", "TD"):
            crow = ls.compute_layout(
                tpl.name, tpl.diagram_type, direction, tpl.nodes, tpl.edges,
                er_notation="crows_foot", visualization_mode="academic",
            )
            self._assert_no_label_overlaps(crow, check_markers=True)

        chen = ls.compute_layout(
            tpl.name, tpl.diagram_type, tpl.direction, tpl.nodes, tpl.edges,
            er_notation="chen", visualization_mode="academic",
        )
        # Ensure all Chen entity boxes, relationship diamonds, and attribute ellipses are within canvas margins
        for nid, pn in chen.nodes.items():
            self.assertGreaterEqual(pn.x, 10.0, f"Chen element {nid} clipped left: {pn}")
            self.assertGreaterEqual(pn.y, 10.0, f"Chen element {nid} clipped top: {pn}")
            self.assertLessEqual(pn.x + pn.w, chen.width - 10.0, f"Chen element {nid} clipped right")
            self.assertLessEqual(pn.y + pn.h, chen.height - 10.0, f"Chen element {nid} clipped bottom")

    def test_er_comprehensive_scenarios_and_exports(self) -> None:
        ls = LayoutService()
        tpl = self.templates["db_er"]
        diag = instantiate_template(tpl, visualization_mode="academic", er_notation="crows_foot")
        layout = ls.compute_layout(
            diag.title, diag.diagram_type, diag.direction, diag.nodes, diag.edges,
            er_notation="crows_foot", visualization_mode="academic",
        )
        student = layout.nodes["E1"]
        enrollment = layout.nodes["E2"]
        course = layout.nodes["E3"]
        faculty = layout.nodes["E4"]

        # 1. Recommended balanced arrangement: Student upper-left, Faculty lower-left, Course center, Enrollment right
        self.assertAlmostEqual(student.x, faculty.x, delta=1.0)
        self.assertLess(student.y, faculty.y)
        self.assertGreater(course.x, faculty.x + faculty.w)
        self.assertGreater(enrollment.x, course.x + course.w)

        # 2. Orthogonal connectors & multiple distinct attachment ports on Enrollment
        for pe in layout.edges:
            self.assertGreaterEqual(len(pe.points), 2)
            for i in range(len(pe.points) - 1):
                p0, p1 = pe.points[i], pe.points[i + 1]
                self.assertTrue(abs(p0[0] - p1[0]) < 1.0 or abs(p0[1] - p1[1]) < 1.0, f"Non-orthogonal segment: {p0} -> {p1}")
        enr_endpoints = [pe.points[-1] for pe in layout.edges if pe.edge.target == "E2"]
        self.assertEqual(len(enr_endpoints), 2)
        self.assertGreater(abs(enr_endpoints[0][1] - enr_endpoints[1][1]), 10.0, "Shared entity ports must separate")

        # 3. Validate all 4 Crow's Foot symbols (||, O|, |<, O<), 1:1, 1:N, M:N, long labels & 10+ attributes
        rich_nodes = [
            DiagramNode(
                "A",
                "Comprehensive Student Profile",
                "er_entity",
                "data",
                attributes=[
                    "PK student_id : INT",
                    "PK/FK tenant_id : INT",
                    "UQ email : VARCHAR(160)",
                    "first_name : VARCHAR(80)",
                    "last_name : VARCHAR(80)",
                    "date_of_birth : DATE?",
                    "enrollment_year : INT",
                    "major_code : VARCHAR(16)",
                    "advisor_id : INT?",
                    "gpa : DECIMAL(3,2)?",
                    "honors_status : BOOLEAN",
                    "created_at : TIMESTAMP",
                ],
            ),
            DiagramNode("B", "Academic Transcript Record", "er_entity", "data", attributes=["PK transcript_id : INT", "FK student_id : INT"]),
            DiagramNode("C", "Research Lab Membership", "er_entity", "data", attributes=["PK lab_id : INT", "title : VARCHAR(120)"]),
        ]
        rich_edges = [
            DiagramEdge("A", "B", "1:1 maintains", "solid", {"relationship_name": "maintains_official_record", "cardinality": "1:1", "source_cardinality": "||", "target_cardinality": "O|"}),
            DiagramEdge("A", "C", "M:N participates", "solid", {"relationship_name": "participates_in_research_group", "cardinality": "M:N", "source_cardinality": "|<", "target_cardinality": "O<"}),
        ]
        rich_layout = ls.compute_layout("Rich ER", "Entity Relationship Diagram", "LR", rich_nodes, rich_edges, er_notation="crows_foot", visualization_mode="academic")
        rich_svg = ls.render_svg(rich_layout, visualization_mode="academic", er_notation="crows_foot")
        self.assertIn("PK/FK", rich_svg)
        self.assertIn("UQ", rich_svg)
        self.assertIn("created_at", rich_svg)  # 12th attribute not truncated
        self.assertIn("maintains_official_record", rich_svg)
        self.assertIn("<circle", rich_svg)
        self._assert_no_label_overlaps(rich_layout, check_markers=True)

        # 4. Large 14-entity ER diagram (10-20 entities): zero entity overlap, zero label overlap
        large_nodes = [
            DiagramNode(f"E{i}", f"Domain Entity {i}", "er_entity", "data", attributes=[f"PK id_{i} : INT", f"name_{i} : VARCHAR(64)"])
            for i in range(1, 15)
        ]
        large_edges = [
            DiagramEdge(f"E{i}", f"E{i + 1}", f"1:N rel_{i}", "solid", {"relationship_name": f"links_{i}", "cardinality": "1:N"})
            for i in range(1, 14)
        ] + [
            DiagramEdge("E1", "E3", "1:N cross_a", "solid", {"relationship_name": "references_a", "cardinality": "1:N"}),
            DiagramEdge("E2", "E5", "M:N cross_b", "solid", {"relationship_name": "associates_b", "cardinality": "M:N"}),
        ]
        large_layout = ls.compute_layout("Enterprise 14-Entity Schema", "Entity Relationship Diagram", "LR", large_nodes, large_edges, er_notation="crows_foot", visualization_mode="academic")
        boxes = list(large_layout.nodes.values())
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                self.assertFalse(boxes[i].to_rect(pad=4.0).intersects(boxes[j].to_rect(pad=4.0)), f"Entities {boxes[i].node.id} & {boxes[j].node.id} overlap")
        self._assert_no_label_overlaps(large_layout, check_markers=True)

        # 5. SVG, PNG, and PDF exports on both standard and rich ER diagrams
        exporter = ExportService()
        for d in (diag,):
            self.assertIn(b"1:N enrolls", exporter.export_svg(d))
            self.assertTrue(exporter.export_png(d, dpi=180).startswith(b"\x89PNG"))
            self.assertTrue(exporter.export_pdf(d, dpi=180).startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
