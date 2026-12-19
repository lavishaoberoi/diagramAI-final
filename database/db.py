"""SQLite persistence layer for DiagramAI projects, exports, and settings."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator, Optional

from database.models import AppSettings, ExportRecord, Project
from utils.config import DEFAULT_DB_PATH
from utils.helpers import now_iso


class DatabaseManager:
    """Thread-safe SQLite manager for projects, history, and settings."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.is_ephemeral = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
        requested = Path(db_path) if db_path else DEFAULT_DB_PATH
        try:
            if db_path is None and self.is_ephemeral:
                raise OSError("Hosted Vercel environment uses ephemeral filesystem")
            requested.parent.mkdir(parents=True, exist_ok=True)
            self.db_path = requested
            self._init_schema()
        except (OSError, sqlite3.OperationalError):
            self.is_ephemeral = True
            fallback = Path(tempfile.gettempdir()) / "diagramai.db"
            try:
                fallback.parent.mkdir(parents=True, exist_ok=True)
                self.db_path = fallback
                self._init_schema()
            except (OSError, sqlite3.OperationalError):
                self.db_path = Path(":memory:")
                self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        with closing(conn):
            with conn:
                yield conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    prompt TEXT NOT NULL DEFAULT '',
                    diagram_type TEXT NOT NULL DEFAULT 'Flowchart',
                    direction TEXT NOT NULL DEFAULT 'TD',
                    theme TEXT NOT NULL DEFAULT 'Academic Slate',
                    mermaid_code TEXT NOT NULL DEFAULT '',
                    tikz_code TEXT NOT NULL DEFAULT '',
                    structure_json TEXT NOT NULL DEFAULT '{}',
                    engine_used TEXT NOT NULL DEFAULT 'rule_based',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS export_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER,
                    project_name TEXT NOT NULL,
                    export_format TEXT NOT NULL,
                    file_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def create_project(
        self,
        name: str,
        prompt: str,
        diagram_type: str,
        direction: str = "TD",
        theme: str = "Academic Slate",
        mermaid_code: str = "",
        tikz_code: str = "",
        structure_json: str = "{}",
        engine_used: str = "rule_based",
    ) -> Project:
        """Create and persist a new project."""
        ts = now_iso()
        clean_name = name.strip() or "Untitled Diagram"
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO projects (
                    name, prompt, diagram_type, direction, theme,
                    mermaid_code, tikz_code, structure_json, engine_used,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_name,
                    prompt,
                    diagram_type,
                    direction,
                    theme,
                    mermaid_code,
                    tikz_code,
                    structure_json,
                    engine_used,
                    ts,
                    ts,
                ),
            )
            project_id = int(cursor.lastrowid)
        return self.get_project(project_id)  # type: ignore[return-value]

    def update_project(
        self,
        project_id: int,
        *,
        name: Optional[str] = None,
        prompt: Optional[str] = None,
        diagram_type: Optional[str] = None,
        direction: Optional[str] = None,
        theme: Optional[str] = None,
        mermaid_code: Optional[str] = None,
        tikz_code: Optional[str] = None,
        structure_json: Optional[str] = None,
        engine_used: Optional[str] = None,
    ) -> Project | None:
        """Update an existing project by ID."""
        existing = self.get_project(project_id)
        if not existing:
            return None
        ts = now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE projects
                SET name = ?, prompt = ?, diagram_type = ?, direction = ?, theme = ?,
                    mermaid_code = ?, tikz_code = ?, structure_json = ?, engine_used = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    (name.strip() or existing.name) if name is not None else existing.name,
                    prompt if prompt is not None else existing.prompt,
                    diagram_type if diagram_type is not None else existing.diagram_type,
                    direction if direction is not None else existing.direction,
                    theme if theme is not None else existing.theme,
                    mermaid_code if mermaid_code is not None else existing.mermaid_code,
                    tikz_code if tikz_code is not None else existing.tikz_code,
                    structure_json if structure_json is not None else existing.structure_json,
                    engine_used if engine_used is not None else existing.engine_used,
                    ts,
                    project_id,
                ),
            )
        return self.get_project(project_id)

    def save_project(
        self,
        *,
        project_id: int | None,
        name: str,
        prompt: str,
        diagram_type: str,
        direction: str,
        theme: str,
        mermaid_code: str,
        tikz_code: str,
        structure_json: str,
        engine_used: str,
    ) -> Project:
        """Update an existing project or create a new one if project_id is None."""
        if project_id is not None:
            updated = self.update_project(
                project_id,
                name=name,
                prompt=prompt,
                diagram_type=diagram_type,
                direction=direction,
                theme=theme,
                mermaid_code=mermaid_code,
                tikz_code=tikz_code,
                structure_json=structure_json,
                engine_used=engine_used,
            )
            if updated is not None:
                return updated
        return self.create_project(
            name=name,
            prompt=prompt,
            diagram_type=diagram_type,
            direction=direction,
            theme=theme,
            mermaid_code=mermaid_code,
            tikz_code=tikz_code,
            structure_json=structure_json,
            engine_used=engine_used,
        )

    def get_project(self, project_id: int) -> Project | None:
        """Fetch a single project by primary key."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._row_to_project(row) if row else None

    def list_projects(self, search: str = "", limit: int = 100) -> list[Project]:
        """List saved projects ordered by most recently updated."""
        with self._connect() as conn:
            if search.strip():
                like = f"%{search.strip()}%"
                rows = conn.execute(
                    """
                    SELECT * FROM projects
                    WHERE name LIKE ? OR prompt LIKE ? OR diagram_type LIKE ?
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ?
                    """,
                    (like, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM projects ORDER BY updated_at DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_project(r) for r in rows]

    def list_recent_projects(self, limit: int = 5) -> list[Project]:
        """Return the N most recently updated projects."""
        return self.list_projects(limit=limit)

    def rename_project(self, project_id: int, new_name: str) -> Project | None:
        """Rename an existing project."""
        clean = new_name.strip()
        if not clean:
            return self.get_project(project_id)
        return self.update_project(project_id, name=clean)

    def delete_project(self, project_id: int) -> bool:
        """Delete a project by ID. Returns True if a row was removed."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cursor.rowcount > 0

    def record_export(
        self,
        project_id: int | None,
        project_name: str,
        export_format: str,
        file_path: str = "",
    ) -> ExportRecord:
        """Record an export event in SQLite history."""
        ts = now_iso()
        with self._connect() as conn:
            resolved_project_id: int | None = None
            if project_id is not None:
                row = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
                if row is not None:
                    resolved_project_id = int(row["id"])
            cursor = conn.execute(
                """
                INSERT INTO export_history (project_id, project_name, export_format, file_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (resolved_project_id, project_name or "Untitled Diagram", export_format.upper(), file_path, ts),
            )
            rec_id = int(cursor.lastrowid)
        return ExportRecord(
            id=rec_id,
            project_id=resolved_project_id,
            project_name=project_name or "Untitled Diagram",
            export_format=export_format.upper(),
            file_path=file_path,
            created_at=ts,
        )

    def list_exports(self, limit: int = 30) -> list[ExportRecord]:
        """List recent export records."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM export_history ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            ExportRecord(
                id=int(r["id"]),
                project_id=r["project_id"],
                project_name=r["project_name"],
                export_format=r["export_format"],
                file_path=r["file_path"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def delete_export(self, export_id: int) -> bool:
        """Delete a single export history record by ID without touching files on disk."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM export_history WHERE id = ?", (export_id,))
            return cursor.rowcount > 0

    def clear_exports(self) -> int:
        """Clear all export history records without touching saved projects or files on disk."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM export_history")
            return int(cursor.rowcount)

    def get_settings(self) -> AppSettings:
        """Load persisted application settings or defaults."""
        defaults = AppSettings()
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        if not data:
            return defaults
        return AppSettings(
            ui_theme=data.get("ui_theme", defaults.ui_theme),
            diagram_theme=data.get("diagram_theme", defaults.diagram_theme),
            default_direction=data.get("default_direction", defaults.default_direction),
            ollama_url=data.get("ollama_url", defaults.ollama_url),
            preferred_model=data.get("preferred_model", defaults.preferred_model),
            engine_preference=data.get("engine_preference", defaults.engine_preference),
            export_dpi=int(data.get("export_dpi", defaults.export_dpi)),
            transparent_export=data.get("transparent_export", "false").lower() == "true",
            manual_compiler_path=data.get("manual_compiler_path", defaults.manual_compiler_path),
        )

    def save_settings(self, settings: AppSettings) -> None:
        """Persist application settings to SQLite."""
        mapping = {
            "ui_theme": settings.ui_theme,
            "diagram_theme": settings.diagram_theme,
            "default_direction": settings.default_direction,
            "ollama_url": settings.ollama_url,
            "preferred_model": settings.preferred_model,
            "engine_preference": settings.engine_preference,
            "export_dpi": str(settings.export_dpi),
            "transparent_export": json.dumps(bool(settings.transparent_export)),
            "manual_compiler_path": settings.manual_compiler_path or "",
        }
        with self._connect() as conn:
            for k, v in mapping.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (k, v),
                )

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> Project:
        return Project(
            id=int(row["id"]),
            name=row["name"],
            prompt=row["prompt"],
            diagram_type=row["diagram_type"],
            direction=row["direction"],
            theme=row["theme"],
            mermaid_code=row["mermaid_code"],
            tikz_code=row["tikz_code"],
            structure_json=row["structure_json"],
            engine_used=row["engine_used"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
