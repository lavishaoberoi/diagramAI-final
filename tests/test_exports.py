"""Tests for PNG, SVG, PDF, Mermaid (.mmd), and TikZ (.tex) exports."""

from __future__ import annotations

import io
import tempfile
import unittest

from PIL import Image

from services.diagram_generator import DiagramGenerator
from services.export_service import ExportService


class TestExports(unittest.TestCase):
    def setUp(self) -> None:
        self.gen = DiagramGenerator(ollama_url="http://127.0.0.1:19999")
        self.diagram = self.gen.generate_from_prompt(
            "Create a machine learning workflow showing data collection, preprocessing, feature extraction, model training, evaluation and deployment.",
            engine_preference="rule_based",
        )

    def test_all_export_formats_contain_real_diagram_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exporter = ExportService(output_dir=tmp)

            svg_bytes = exporter.export_svg(self.diagram, theme_name="Academic Slate", transparent=False)
            self.assertTrue(svg_bytes.lstrip().startswith(b"<svg"))
            self.assertIn(b"Data Collection", svg_bytes)

            png_bytes = exporter.export_png(self.diagram, theme_name="Academic Slate", dpi=220, transparent=False)
            self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
            img = Image.open(io.BytesIO(png_bytes))
            self.assertGreater(img.width, 300)
            self.assertGreater(img.height, 200)

            png_trans = exporter.export_png(self.diagram, theme_name="Academic Slate", dpi=220, transparent=True)
            img_trans = Image.open(io.BytesIO(png_trans))
            self.assertEqual(img_trans.mode, "RGBA")
            self.assertEqual(img_trans.getpixel((0, 0))[3], 0)

            pdf_bytes = exporter.export_pdf(self.diagram, theme_name="Academic Slate", dpi=220)
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
            self.assertGreater(len(pdf_bytes), 2000)

            mmd_bytes = exporter.export_mermaid(self.diagram)
            self.assertIn(b"flowchart", mmd_bytes)

            tex_bytes = exporter.export_tikz(self.diagram)
            self.assertIn(rb"\begin{tikzpicture}", tex_bytes)

            saved_path = exporter.save_export_file("ML Workflow", "png", png_bytes)
            self.assertTrue(saved_path.exists())
            self.assertEqual(saved_path.read_bytes(), png_bytes)


if __name__ == "__main__":
    unittest.main()
