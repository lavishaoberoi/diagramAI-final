"""Tests for SQLite project persistence, renaming, deleting, and export history."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from database.db import DatabaseManager
from database.models import AppSettings


class TestDatabaseManager(unittest.TestCase):
    def test_project_crud_and_persistence_across_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_diagramai.db"
            db1 = DatabaseManager(db_path=db_path)

            created = db1.create_project(
                name="Chatbot Architecture",
                prompt="Create a system architecture for an AI chatbot.",
                diagram_type="System Architecture Diagram",
                direction="LR",
                theme="Academic Slate",
                mermaid_code="flowchart LR\n    A[Client] --> B[LLM]",
                tikz_code=r"\documentclass{standalone}",
                structure_json='{"nodes": []}',
                engine_used="rule_based",
            )
            self.assertIsNotNone(created.id)
            db1.record_export(created.id, created.name, "PNG", str(Path(tmp) / "chatbot.png"))

            # Simulate Streamlit restart with a brand new DatabaseManager instance
            db2 = DatabaseManager(db_path=db_path)
            fetched = db2.get_project(created.id)  # type: ignore[arg-type]
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched.name, "Chatbot Architecture")
            self.assertEqual(fetched.diagram_type, "System Architecture Diagram")

            renamed = db2.rename_project(created.id, "AI Chatbot v2")  # type: ignore[arg-type]
            self.assertEqual(renamed.name, "AI Chatbot v2")

            projects = db2.list_projects(search="Chatbot")
            self.assertEqual(len(projects), 1)
            self.assertEqual(projects[0].name, "AI Chatbot v2")

            exports = db2.list_exports()
            self.assertEqual(len(exports), 1)
            self.assertEqual(exports[0].export_format, "PNG")

            deleted = db2.delete_project(created.id)  # type: ignore[arg-type]
            self.assertTrue(deleted)
            self.assertIsNone(db2.get_project(created.id))  # type: ignore[arg-type]

    def test_settings_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_settings.db"
            db = DatabaseManager(db_path=db_path)
            custom = AppSettings(ui_theme="Dark", diagram_theme="Midnight Research", export_dpi=300, transparent_export=True)
            db.save_settings(custom)

            db_reloaded = DatabaseManager(db_path=db_path)
            loaded = db_reloaded.get_settings()
            self.assertEqual(loaded.ui_theme, "Dark")
            self.assertEqual(loaded.diagram_theme, "Midnight Research")
            self.assertEqual(loaded.export_dpi, 300)
            self.assertTrue(loaded.transparent_export)

    def test_record_export_handles_stale_project_id_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_exports.db"
            db = DatabaseManager(db_path=db_path)
            rec = db.record_export(99999, "Orphaned Diagram", "TEX", "orphaned.tex")
            self.assertIsNone(rec.project_id)
            self.assertEqual(rec.export_format, "TEX")

            db_reloaded = DatabaseManager(db_path=db_path)
            exports = db_reloaded.list_exports()
            self.assertEqual(len(exports), 1)
            self.assertEqual(exports[0].project_name, "Orphaned Diagram")
            self.assertEqual(exports[0].export_format, "TEX")

    def test_delete_and_clear_exports_leave_projects_and_files_intact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_del_exports.db"
            dummy_file = Path(tmp) / "kept.svg"
            dummy_file.write_text("<svg/>", encoding="utf-8")

            db = DatabaseManager(db_path=db_path)
            proj = db.create_project("Kept Project", "prompt", "Flowchart")
            e1 = db.record_export(proj.id, proj.name, "SVG", str(dummy_file))
            e2 = db.record_export(proj.id, proj.name, "PNG", "kept.png")
            e3 = db.record_export(proj.id, proj.name, "TEX", "kept.tex")

            self.assertTrue(db.delete_export(e2.id))
            self.assertFalse(db.delete_export(e2.id))
            remaining = db.list_exports()
            self.assertEqual([e.id for e in remaining], [e3.id, e1.id])
            self.assertTrue(dummy_file.exists())

            cleared = db.clear_exports()
            self.assertEqual(cleared, 2)
            db_reloaded = DatabaseManager(db_path=db_path)
            self.assertEqual(db_reloaded.list_exports(), [])
            self.assertEqual(len(db_reloaded.list_projects()), 1)
            self.assertTrue(dummy_file.exists())


if __name__ == "__main__":
    unittest.main()
