"""DiagramAI – Flask Backend Server & REST API wrapping untouched Python services."""

from __future__ import annotations

import base64
import io
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_file, send_from_directory
from flask_cors import CORS

from database.db import DatabaseManager
from database.models import AppSettings, DiagramEdge, DiagramModel, DiagramNode
from services.cnn_service import CNN_LAYER_CATALOG, compute_cnn_nodes_and_edges
from services.compilation_service import CompilationService
from services.diagram_generator import DiagramGenerator
from services.export_service import ExportService
from services.layout_service import DiagramLayout, LayoutService
from services.nvidia_service import NvidiaService
from services.ollama_service import OllamaService
from services.prompt_parser import PromptParser
from services.template_service import get_templates, instantiate_template
from services.validation_service import ValidationService
from utils.config import (
    APP_NAME,
    APP_SUBTITLE,
    APP_VERSION,
    BASE_DIR,
    DIAGRAM_DIRECTIONS,
    DIAGRAM_TYPES,
    DIAGRAM_TYPE_DESCRIPTIONS,
    EXAMPLE_PROMPTS,
    THEMES,
)
from utils.helpers import format_timestamp, sanitize_id

FRONTEND_DIR = BASE_DIR / "frontend"
ASSETS_DIR = BASE_DIR / "assets"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="/static")
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
CORS(app)

db = DatabaseManager()
layout_service = LayoutService()
export_service = ExportService()
validation_service = ValidationService()
compilation_service = CompilationService()


def _serialize_layout(layout: DiagramLayout) -> dict[str, Any]:
    return {
        "title": layout.title,
        "diagram_type": layout.diagram_type,
        "direction": layout.direction,
        "width": layout.width,
        "height": layout.height,
        "is_sequence": layout.is_sequence,
        "lifeline_bottom": layout.lifeline_bottom,
        "is_cnn": layout.is_cnn,
        "is_er": layout.is_er,
        "er_notation": layout.er_notation,
        "nodes": [
            {
                "id": pn.node.id,
                "label": pn.node.label,
                "shape": pn.node.shape,
                "role": pn.node.role,
                "attributes": pn.node.attributes,
                "methods": pn.node.methods,
                "group": pn.node.group,
                "node_type": pn.node.node_type,
                "metadata": pn.node.metadata,
                "x": pn.x,
                "y": pn.y,
                "w": pn.w,
                "h": pn.h,
                "cx": pn.cx,
                "cy": pn.cy,
            }
            for pn in layout.nodes.values()
        ],
        "edges": [
            {
                "source": pe.edge.source,
                "target": pe.edge.target,
                "label": pe.edge.label,
                "style": pe.edge.style,
                "metadata": pe.edge.metadata,
                "curve_type": pe.curve_type,
                "points": [[px, py] for px, py in pe.points],
                "label_pos": [pe.label_pos[0], pe.label_pos[1]],
            }
            for pe in layout.edges
        ],
    }


def _serialize_diagram(diagram: DiagramModel, theme: str = "Academic Slate") -> dict[str, Any]:
    layout = layout_service.compute_layout(
        diagram.title,
        diagram.diagram_type,
        diagram.direction,
        diagram.nodes,
        diagram.edges,
        er_notation=diagram.er_notation,
        visualization_mode=diagram.visualization_mode,
    )
    return {
        "title": diagram.title,
        "diagram_type": diagram.diagram_type,
        "direction": diagram.direction,
        "nodes": [n.to_dict() for n in diagram.nodes],
        "edges": [e.to_dict() for e in diagram.edges],
        "mermaid_code": diagram.mermaid_code,
        "tikz_code": diagram.tikz_code,
        "graphviz_dot": diagram.graphviz_dot,
        "svg_content": diagram.svg_content,
        "engine_used": diagram.engine_used,
        "model_name": diagram.model_name,
        "detection_confidence": diagram.detection_confidence,
        "detection_reason": diagram.detection_reason,
        "pipeline_steps": list(diagram.pipeline_steps),
        "validation_warnings": list(diagram.validation_warnings),
        "auto_corrected": diagram.auto_corrected,
        "visualization_mode": diagram.visualization_mode,
        "er_notation": diagram.er_notation,
        "export_notes": list(diagram.export_notes),
        "fallback_warning": diagram.fallback_warning,
        "theme": theme,
        "layout": _serialize_layout(layout),
    }


def _diagram_from_payload(data: dict[str, Any]) -> DiagramModel:
    nodes = [DiagramNode.from_dict(n) for n in data.get("nodes", [])]
    edges = [DiagramEdge.from_dict(e) for e in data.get("edges", [])]
    return DiagramModel(
        title=str(data.get("title") or "Untitled Diagram"),
        diagram_type=str(data.get("diagram_type") or "Flowchart"),
        direction=str(data.get("direction") or "TD"),
        nodes=nodes,
        edges=edges,
        mermaid_code=str(data.get("mermaid_code") or ""),
        tikz_code=str(data.get("tikz_code") or ""),
        graphviz_dot=str(data.get("graphviz_dot") or ""),
        svg_content=str(data.get("svg_content") or ""),
        engine_used=str(data.get("engine_used") or "rule_based"),
        model_name=str(data.get("model_name") or "Rule-Based Structural Engine"),
        detection_confidence=float(data.get("detection_confidence") or 0.85),
        detection_reason=str(data.get("detection_reason") or ""),
        pipeline_steps=[str(s) for s in data.get("pipeline_steps", [])],
        validation_warnings=[str(w) for w in data.get("validation_warnings", [])],
        auto_corrected=bool(data.get("auto_corrected", False)),
        visualization_mode=str(data.get("visualization_mode") or "exploration"),
        er_notation=str(data.get("er_notation") or "crows_foot"),
        export_notes=[str(n) for n in data.get("export_notes", [])],
    )


def _serialize_project(proj: Any) -> dict[str, Any]:
    return {
        "id": proj.id,
        "name": proj.name,
        "prompt": proj.prompt,
        "diagram_type": proj.diagram_type,
        "direction": proj.direction,
        "theme": proj.theme,
        "mermaid_code": proj.mermaid_code,
        "tikz_code": proj.tikz_code,
        "structure_json": proj.structure_json,
        "engine_used": proj.engine_used,
        "created_at": proj.created_at,
        "updated_at": proj.updated_at,
        "created_at_fmt": format_timestamp(proj.created_at),
        "updated_at_fmt": format_timestamp(proj.updated_at),
    }


def _serialize_export(exp: Any) -> dict[str, Any]:
    return {
        "id": exp.id,
        "project_id": exp.project_id,
        "project_name": exp.project_name,
        "export_format": exp.export_format,
        "file_path": exp.file_path,
        "created_at": exp.created_at,
        "created_at_fmt": format_timestamp(exp.created_at),
    }


@app.route("/")
def serve_index() -> Any:
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/robots.txt")
def serve_robots() -> Any:
    public_robots = BASE_DIR / "public" / "robots.txt"
    if public_robots.exists():
        return send_file(public_robots, mimetype="text/plain")
    return app.response_class(
        "User-agent: Google-Extended\nAllow: /\n\nUser-agent: *\nAllow: /\n",
        mimetype="text/plain",
    )


@app.route("/assets/<path:filename>")
def serve_assets(filename: str) -> Any:
    return send_from_directory(ASSETS_DIR, filename)


@app.route("/api/bootstrap", methods=["GET"])
def api_bootstrap() -> Any:
    settings = db.get_settings()
    ollama_status = OllamaService(base_url=settings.ollama_url).detect_status(
        preferred_model=settings.preferred_model
    )
    try:
        compiler_status = compilation_service.detect_compiler(manual_path=settings.manual_compiler_path)
    except Exception:
        compiler_status = None
    compiler_payload = (
        {
            **asdict(compiler_status),
            "install_instructions": compilation_service.get_install_instructions(compiler_status.os_platform),
        }
        if compiler_status is not None
        else {
            "available": False,
            "compiler_name": None,
            "compiler_version": None,
            "distribution_label": None,
            "compiler_path": None,
            "available_compilers": [],
            "os_platform": compilation_service.current_platform(),
            "is_manual_override": False,
            "install_instructions": compilation_service.get_install_instructions(),
        }
    )
    recent_projects = [_serialize_project(p) for p in db.list_recent_projects(limit=20)]
    recent_exports = [_serialize_export(e) for e in db.list_exports(limit=20)]
    return jsonify(
        {
            "app": {
                "name": APP_NAME,
                "subtitle": APP_SUBTITLE,
                "version": APP_VERSION,
                "has_logo": (ASSETS_DIR / "diagramai_logo.png").exists(),
                "has_brand": (ASSETS_DIR / "brand_light.png").exists() and (ASSETS_DIR / "brand_dark.png").exists(),
            },
            "diagram_types": DIAGRAM_TYPES,
            "diagram_type_descriptions": DIAGRAM_TYPE_DESCRIPTIONS,
            "directions": DIAGRAM_DIRECTIONS,
            "themes": THEMES,
            "example_prompts": EXAMPLE_PROMPTS,
            "settings": asdict(settings),
            "ollama_status": asdict(ollama_status),
            "nvidia_status": asdict(NvidiaService().get_status()),
            "compiler_status": compiler_payload,
            "recent_projects": recent_projects,
            "recent_exports": recent_exports,
            "storage_mode": "browser" if db.is_ephemeral else "sqlite",
        }
    )


@app.route("/api/analyze-prompt", methods=["POST"])
def api_analyze_prompt() -> Any:
    body = request.get_json(silent=True) or {}
    prompt = str(body.get("prompt") or "")
    if not prompt.strip():
        return jsonify({"empty": True})
    analysis = PromptParser().parse(prompt)
    return jsonify(
        {
            "empty": False,
            "detected_type": analysis.detected_type,
            "suggested_types": analysis.suggested_types,
            "confidence": analysis.confidence,
            "reason": analysis.reason,
            "recommended_direction": analysis.recommended_direction,
            "has_branches": analysis.has_branches,
            "domain_hints": analysis.domain_hints,
        }
    )


@app.route("/api/generate", methods=["POST"])
def api_generate() -> Any:
    body = request.get_json(silent=True) or {}
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "Please enter a natural-language description or pick an example prompt first."}), 400

    settings = db.get_settings()
    diagram_type = str(body.get("diagram_type") or "Auto-Detect")
    direction = str(body.get("direction") or settings.default_direction)
    if diagram_type == "Auto-Detect":
        direction = "Auto"
    theme = str(body.get("theme") or settings.diagram_theme)
    engine_pref = str(body.get("engine_preference") or settings.engine_preference)
    pref_model = str(body.get("preferred_model") or settings.preferred_model)
    nvidia_api_key = str(body.get("nvidia_api_key") or "").strip() or None

    generator = DiagramGenerator(ollama_url=settings.ollama_url)
    diagram = generator.generate_from_prompt(
        prompt,
        diagram_type=diagram_type,
        direction=direction,
        theme=theme,
        engine_preference=engine_pref,
        preferred_model=pref_model,
        nvidia_api_key=nvidia_api_key,
    )
    return jsonify({"diagram": _serialize_diagram(diagram, theme=theme)})


@app.route("/api/compile", methods=["POST"])
def api_compile() -> Any:
    body = request.get_json(silent=True) or {}
    diag_data = body.get("diagram") or {}
    theme = str(body.get("theme") or "Academic Slate")
    settings = db.get_settings()
    diagram = _diagram_from_payload(diag_data)
    generator = DiagramGenerator(ollama_url=settings.ollama_url)
    compiled = generator.compile_artifacts(diagram, theme=theme)
    return jsonify({"diagram": _serialize_diagram(compiled, theme=theme)})


@app.route("/api/sync-mermaid", methods=["POST"])
def api_sync_mermaid() -> Any:
    body = request.get_json(silent=True) or {}
    mermaid_code = str(body.get("mermaid_code") or "")
    title = str(body.get("title") or "Diagram")
    diagram_type = str(body.get("diagram_type") or "Flowchart")
    theme = str(body.get("theme") or "Academic Slate")
    engine_used = str(body.get("engine_used") or "rule_based")

    settings = db.get_settings()
    generator = DiagramGenerator(ollama_url=settings.ollama_url)
    updated = generator.regenerate_from_mermaid(
        mermaid_code,
        title=title,
        diagram_type=diagram_type,
        theme=theme,
        engine_used=engine_used,
    )
    return jsonify({"diagram": _serialize_diagram(updated, theme=theme)})


@app.route("/api/validate-mermaid", methods=["POST"])
def api_validate_mermaid() -> Any:
    body = request.get_json(silent=True) or {}
    code = str(body.get("code") or "")
    res = validation_service.validate_mermaid(code)
    return jsonify(asdict(res))


@app.route("/api/validate-tikz", methods=["POST"])
def api_validate_tikz() -> Any:
    body = request.get_json(silent=True) or {}
    code = str(body.get("code") or "")
    res = validation_service.validate_tikz(code)
    return jsonify(asdict(res))


@app.route("/api/compile-tikz", methods=["POST"])
def api_compile_tikz() -> Any:
    body = request.get_json(silent=True) or {}
    code = str(body.get("code") or "")
    auto_fix = bool(body.get("auto_fix", True))
    settings = db.get_settings()
    manual_path = str(body.get("manual_compiler_path") or settings.manual_compiler_path or "")
    res = compilation_service.compile_tikz(code, auto_fix=auto_fix, manual_path=manual_path)
    pdf_b64 = base64.b64encode(res.pdf_bytes).decode("ascii") if res.pdf_bytes else None
    return jsonify(
        {
            "success": res.success,
            "compiler_used": res.compiler_used,
            "log_output": res.log_output,
            "errors": res.errors,
            "explanations": res.explanations,
            "install_instructions": res.install_instructions,
            "pdf_base64": pdf_b64,
        }
    )


@app.route("/api/export/<fmt>", methods=["POST"])
def api_export(fmt: str) -> Any:
    fmt_clean = fmt.lower().strip()
    body = request.get_json(silent=True) or {}
    diag_data = body.get("diagram") or {}
    diagram = _diagram_from_payload(diag_data)
    theme = str(body.get("theme") or "Academic Slate")
    dpi = int(body.get("dpi") or 220)
    transparent = bool(body.get("transparent", False))
    project_id = body.get("project_id")
    project_name = str(body.get("project_name") or diagram.title or "diagram")
    record = bool(body.get("record", True))

    slug = sanitize_id(project_name or diagram.title).lower()

    if fmt_clean == "svg":
        payload = export_service.export_svg(diagram, theme_name=theme, transparent=transparent)
        mime = "image/svg+xml"
        ext = "svg"
    elif fmt_clean == "png":
        payload = export_service.export_png(diagram, theme_name=theme, dpi=dpi, transparent=transparent)
        mime = "image/png"
        ext = "png"
    elif fmt_clean == "pdf":
        payload = export_service.export_pdf(diagram, theme_name=theme, dpi=dpi)
        mime = "application/pdf"
        ext = "pdf"
    elif fmt_clean == "mmd":
        payload = export_service.export_mermaid(diagram)
        mime = "text/plain"
        ext = "mmd"
    elif fmt_clean == "tex":
        payload = export_service.export_tikz(diagram)
        mime = "application/x-tex"
        ext = "tex"
    else:
        return jsonify({"error": f"Unsupported export format: {fmt}"}), 400

    record_warning = ""
    if record:
        try:
            saved_path = export_service.save_export_file(project_name, ext, payload)
            db.record_export(project_id, project_name, ext.upper(), str(saved_path))
        except Exception as exc:
            app.logger.warning("Failed to record export in SQLite: %s", exc)
            record_warning = str(exc)

    if body.get("as_base64"):
        resp_body: dict[str, Any] = {
            "filename": f"{slug}.{ext}",
            "mime": mime,
            "data_base64": base64.b64encode(payload).decode("ascii"),
        }
        if record_warning:
            resp_body["record_warning"] = record_warning
        return jsonify(resp_body)

    response = send_file(
        io.BytesIO(payload),
        mimetype=mime,
        as_attachment=True,
        download_name=f"{slug}.{ext}",
    )
    if record_warning:
        response.headers["X-Export-Record-Warning"] = record_warning
    return response


@app.route("/api/exports/record", methods=["POST"])
def api_record_export() -> Any:
    body = request.get_json(silent=True) or {}
    project_id = body.get("project_id")
    project_name = str(body.get("project_name") or "Untitled Diagram")
    export_format = str(body.get("export_format") or "PNG").upper().strip()
    file_path = str(body.get("file_path") or "")
    rec = db.record_export(project_id, project_name, export_format, file_path)
    return jsonify(
        {
            "export": _serialize_export(rec),
            "recent_exports": [_serialize_export(e) for e in db.list_exports(limit=20)],
        }
    )


@app.route("/api/exports/<int:export_id>", methods=["DELETE"])
def api_delete_export(export_id: int) -> Any:
    deleted = db.delete_export(export_id)
    if not deleted:
        return jsonify({"error": "Export record not found."}), 404
    return jsonify(
        {
            "deleted": True,
            "recent_exports": [_serialize_export(e) for e in db.list_exports(limit=20)],
        }
    )


@app.route("/api/exports", methods=["DELETE"])
def api_clear_exports() -> Any:
    cleared = db.clear_exports()
    return jsonify({"cleared": cleared, "recent_exports": []})


@app.route("/api/projects", methods=["GET"])
def api_list_projects() -> Any:
    search = request.args.get("search", "")
    projects = [_serialize_project(p) for p in db.list_projects(search=search)]
    exports = [_serialize_export(e) for e in db.list_exports(limit=25)]
    return jsonify(
        {
            "projects": projects,
            "exports": exports,
            "db_name": "Browser IndexedDB" if db.is_ephemeral else db.db_path.name,
            "storage_mode": "browser" if db.is_ephemeral else "sqlite",
        }
    )


@app.route("/api/projects", methods=["POST"])
def api_save_project() -> Any:
    body = request.get_json(silent=True) or {}
    diag_data = body.get("diagram")
    if not diag_data:
        return jsonify({"error": "Generate or load a diagram first before saving a project."}), 400

    diagram = _diagram_from_payload(diag_data)
    project_id = body.get("project_id")
    name = str(body.get("name") or diagram.title or "Untitled Diagram")
    prompt = str(body.get("prompt") or "")
    theme = str(body.get("theme") or "Academic Slate")

    saved = db.save_project(
        project_id=project_id,
        name=name,
        prompt=prompt,
        diagram_type=diagram.diagram_type,
        direction=diagram.direction,
        theme=theme,
        mermaid_code=diagram.mermaid_code,
        tikz_code=diagram.tikz_code,
        structure_json=json.dumps(diagram.to_structure_dict()),
        engine_used=diagram.engine_used,
    )
    return jsonify(
        {
            "project": _serialize_project(saved),
            "recent_projects": [_serialize_project(p) for p in db.list_recent_projects(limit=20)],
        }
    )


@app.route("/api/projects/<int:project_id>/load", methods=["POST"])
def api_load_project(project_id: int) -> Any:
    project = db.get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found."}), 404

    try:
        struct = json.loads(project.structure_json or "{}")
    except json.JSONDecodeError:
        struct = {}
    nodes = [DiagramNode.from_dict(n) for n in struct.get("nodes", [])]
    edges = [DiagramEdge.from_dict(e) for e in struct.get("edges", [])]

    gen = DiagramGenerator()
    if not nodes and project.mermaid_code:
        diagram = gen.regenerate_from_mermaid(
            project.mermaid_code,
            title=project.name,
            diagram_type=project.diagram_type,
            theme=project.theme,
            engine_used=project.engine_used,
        )
    else:
        diagram = DiagramModel(
            title=project.name,
            diagram_type=project.diagram_type,
            direction=project.direction,
            nodes=nodes,
            edges=edges,
            mermaid_code=project.mermaid_code,
            tikz_code=project.tikz_code,
            engine_used=project.engine_used,
            model_name="Saved Project",
            pipeline_steps=["Loaded from SQLite", "Syntax Validation", "Layout Generation", "Diagram Rendering"],
            visualization_mode=str(struct.get("visualization_mode") or "exploration"),
            er_notation=str(struct.get("er_notation") or "crows_foot"),
        )
        diagram = gen.compile_artifacts(diagram, theme=project.theme)

    if project.tikz_code:
        diagram.tikz_code = project.tikz_code
    if project.mermaid_code:
        diagram.mermaid_code = project.mermaid_code

    return jsonify(
        {
            "project": _serialize_project(project),
            "diagram": _serialize_diagram(diagram, theme=project.theme),
        }
    )


@app.route("/api/projects/<int:project_id>/duplicate", methods=["POST"])
def api_duplicate_project(project_id: int) -> Any:
    proj = db.get_project(project_id)
    if not proj:
        return jsonify({"error": "Project not found."}), 404
    dup = db.create_project(
        name=f"{proj.name} (Copy)",
        prompt=proj.prompt,
        diagram_type=proj.diagram_type,
        direction=proj.direction,
        theme=proj.theme,
        mermaid_code=proj.mermaid_code,
        tikz_code=proj.tikz_code,
        structure_json=proj.structure_json,
        engine_used=proj.engine_used,
    )
    return jsonify({"project": _serialize_project(dup)})


@app.route("/api/projects/<int:project_id>", methods=["PATCH"])
def api_rename_project(project_id: int) -> Any:
    body = request.get_json(silent=True) or {}
    new_name = str(body.get("name") or "").strip()
    if not new_name:
        return jsonify({"error": "Project name cannot be empty."}), 400
    updated = db.rename_project(project_id, new_name)
    if not updated:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({"project": _serialize_project(updated)})


@app.route("/api/projects/<int:project_id>", methods=["DELETE"])
def api_delete_project(project_id: int) -> Any:
    deleted = db.delete_project(project_id)
    if not deleted:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({"deleted": True})


@app.route("/api/templates", methods=["GET"])
def api_list_templates() -> Any:
    templates = get_templates()
    return jsonify(
        {
            "templates": [
                {
                    "key": t.key,
                    "name": t.name,
                    "category": t.category,
                    "diagram_type": t.diagram_type,
                    "direction": t.direction,
                    "description": t.description,
                    "prompt": t.prompt,
                    "nodes": [n.to_dict() for n in t.nodes],
                    "edges": [e.to_dict() for e in t.edges],
                }
                for t in templates
            ]
        }
    )


@app.route("/api/templates/instantiate", methods=["POST"])
def api_instantiate_template() -> Any:
    body = request.get_json(silent=True) or {}
    key = str(body.get("key") or "")
    templates = get_templates()
    tpl = next((t for t in templates if t.key == key), None)
    if tpl is None:
        return jsonify({"error": "Template not found."}), 404

    theme = str(body.get("theme") or "Academic Slate")
    custom_title = body.get("custom_title")
    custom_direction = body.get("custom_direction")
    raw_nodes = body.get("custom_nodes")
    raw_edges = body.get("custom_edges")
    visualization_mode = str(body.get("visualization_mode") or "exploration")
    er_notation = str(body.get("er_notation") or "crows_foot")
    custom_nodes = [DiagramNode.from_dict(n) for n in raw_nodes] if isinstance(raw_nodes, list) and raw_nodes else None
    custom_edges = [DiagramEdge.from_dict(e) for e in raw_edges] if isinstance(raw_edges, list) and raw_edges else None

    diagram = instantiate_template(
        tpl,
        theme=theme,
        custom_title=custom_title,
        custom_direction=custom_direction,
        custom_nodes=custom_nodes,
        custom_edges=custom_edges,
        visualization_mode=visualization_mode,
        er_notation=er_notation,
    )
    return jsonify({"diagram": _serialize_diagram(diagram, theme=theme)})


@app.route("/api/cnn/compute", methods=["POST"])
def api_compute_cnn() -> Any:
    body = request.get_json(silent=True) or {}
    layers = body.get("layers") or []
    raw_skips = body.get("skip_links") or []
    skip_links = [(str(s[0]), str(s[1])) for s in raw_skips if isinstance(s, (list, tuple)) and len(s) >= 2]
    nodes, edges = compute_cnn_nodes_and_edges(layers, skip_links=skip_links)
    title = str(body.get("title") or "CNN Architecture")
    direction = str(body.get("direction") or "LR")
    theme = str(body.get("theme") or "Academic Slate")
    visualization_mode = str(body.get("visualization_mode") or "exploration")

    diagram = DiagramModel(
        title=title,
        diagram_type="Neural Network Architecture",
        direction=direction,
        nodes=nodes,
        edges=edges,
        engine_used="rule_based",
        model_name="CNN Tensor Calculator",
        pipeline_steps=["CNN Layer Specification", "Tensor Shape Propagation", "Layout Generation", "Diagram Rendering"],
        visualization_mode=visualization_mode,
    )
    compiled = DiagramGenerator().compile_artifacts(diagram, theme=theme)
    return jsonify({"diagram": _serialize_diagram(compiled, theme=theme), "layer_catalog": CNN_LAYER_CATALOG})


@app.route("/api/settings", methods=["POST"])
def api_save_settings() -> Any:
    body = request.get_json(silent=True) or {}
    current = db.get_settings()
    new_settings = AppSettings(
        ui_theme=str(body.get("ui_theme") or current.ui_theme),
        diagram_theme=str(body.get("diagram_theme") or current.diagram_theme),
        default_direction=str(body.get("default_direction") or current.default_direction),
        ollama_url=str(body.get("ollama_url") or current.ollama_url).strip() or "http://localhost:11434",
        preferred_model=str(body.get("preferred_model") or current.preferred_model),
        engine_preference=str(body.get("engine_preference") or current.engine_preference),
        export_dpi=int(body.get("export_dpi") or current.export_dpi),
        transparent_export=bool(body.get("transparent_export", current.transparent_export)),
        manual_compiler_path=str(
            body["manual_compiler_path"] if "manual_compiler_path" in body else current.manual_compiler_path
        ).strip(),
    )
    db.save_settings(new_settings)
    ollama_status = OllamaService(base_url=new_settings.ollama_url).detect_status(
        preferred_model=new_settings.preferred_model
    )
    compiler_status = compilation_service.detect_compiler(manual_path=new_settings.manual_compiler_path)
    return jsonify(
        {
            "settings": asdict(new_settings),
            "ollama_status": asdict(ollama_status),
            "compiler_status": {
                **asdict(compiler_status),
                "install_instructions": compilation_service.get_install_instructions(compiler_status.os_platform),
            },
        }
    )


@app.route("/api/compiler/detect", methods=["GET", "POST"])
def api_detect_compiler() -> Any:
    body = request.get_json(silent=True) or {}
    settings = db.get_settings()
    if "manual_compiler_path" in body:
        manual_path = str(body.get("manual_compiler_path") or "").strip()
        if manual_path and compilation_service.validate_manual_compiler_path(manual_path) is None:
            return jsonify({"error": "Manual compiler path must point to an existing pdflatex, xelatex, lualatex, or tectonic executable."}), 400
        settings.manual_compiler_path = manual_path
        db.save_settings(settings)
    else:
        manual_path = settings.manual_compiler_path

    try:
        compiler_status = compilation_service.detect_compiler(manual_path=manual_path)
        payload = {
            **asdict(compiler_status),
            "install_instructions": compilation_service.get_install_instructions(compiler_status.os_platform),
        }
    except Exception:
        plat = compilation_service.current_platform()
        payload = {
            "available": False,
            "compiler_name": None,
            "compiler_version": None,
            "distribution_label": None,
            "compiler_path": None,
            "available_compilers": [],
            "os_platform": plat,
            "is_manual_override": False,
            "install_instructions": compilation_service.get_install_instructions(plat),
        }
    return jsonify({"compiler_status": payload, "settings": asdict(settings)})


@app.route("/api/engine/refresh", methods=["POST"])
def api_refresh_engine() -> Any:
    settings = db.get_settings()
    ollama_status = OllamaService(base_url=settings.ollama_url).detect_status(
        preferred_model=settings.preferred_model
    )
    compiler_status = compilation_service.detect_compiler(manual_path=settings.manual_compiler_path)
    return jsonify(
        {
            "ollama_status": asdict(ollama_status),
            "nvidia_status": asdict(NvidiaService().get_status()),
            "compiler_status": {
                **asdict(compiler_status),
                "install_instructions": compilation_service.get_install_instructions(compiler_status.os_platform),
            },
        }
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8501"))
    app.run(host="127.0.0.1", port=port, debug=False)
