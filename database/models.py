"""Domain data models for DiagramAI."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class DiagramNode:
    """A visual and semantic node inside a unified structured diagram."""

    id: str
    label: str
    shape: str = "rect"  # rect, round, diamond, cylinder, circle, class_box, er_entity, actor, layer
    role: str = "process"  # terminal, process, decision, data, actor, layer
    attributes: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    group: str = ""
    node_type: str = ""  # semantic domain type e.g. conv2d, maxpool2d, weak_entity, gate
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DiagramNode":
        raw_meta = data.get("metadata")
        meta = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        return cls(
            id=str(data.get("id", "N1")),
            label=str(data.get("label", "Node")),
            shape=str(data.get("shape", "rect")),
            role=str(data.get("role", "process")),
            attributes=[str(x) for x in data.get("attributes", [])],
            methods=[str(x) for x in data.get("methods", [])],
            group=str(data.get("group", "")),
            node_type=str(data.get("node_type", "")),
            metadata=meta,
        )


@dataclass
class DiagramEdge:
    """A directed, conditional, or semantic relationship between two nodes."""

    source: str
    target: str
    label: str = ""
    style: str = "solid"  # solid, dashed, bidirectional, inheritance, composition
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DiagramEdge":
        raw_meta = data.get("metadata")
        meta = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        return cls(
            source=str(data.get("source", "")),
            target=str(data.get("target", "")),
            label=str(data.get("label", "")),
            style=str(data.get("style", "solid")),
            metadata=meta,
        )


@dataclass
class DiagramModel:
    """Complete unified structured representation of a diagram across Academic & 3D Exploration modes."""

    title: str
    diagram_type: str
    direction: str = "TD"
    nodes: list[DiagramNode] = field(default_factory=list)
    edges: list[DiagramEdge] = field(default_factory=list)
    mermaid_code: str = ""
    tikz_code: str = ""
    graphviz_dot: str = ""
    svg_content: str = ""
    engine_used: str = "rule_based"  # "local_llm" or "rule_based"
    model_name: str = "Rule-Based Structural Engine"
    detection_confidence: float = 0.85
    detection_reason: str = ""
    pipeline_steps: list[str] = field(default_factory=list)
    validation_warnings: list[str] = field(default_factory=list)
    auto_corrected: bool = False
    visualization_mode: str = "exploration"  # "academic" or "exploration"
    er_notation: str = "crows_foot"  # "chen" or "crows_foot"
    export_notes: list[str] = field(default_factory=list)
    fallback_warning: str = ""

    def to_structure_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "diagram_type": self.diagram_type,
            "direction": self.direction,
            "visualization_mode": self.visualization_mode,
            "er_notation": self.er_notation,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }


@dataclass
class Project:
    """A persisted diagram project stored in SQLite."""

    id: int | None
    name: str
    prompt: str
    diagram_type: str
    direction: str
    theme: str
    mermaid_code: str
    tikz_code: str
    structure_json: str
    engine_used: str
    created_at: str
    updated_at: str


@dataclass
class ExportRecord:
    """Record of an exported diagram artifact."""

    id: int | None
    project_id: int | None
    project_name: str
    export_format: str
    file_path: str
    created_at: str


@dataclass
class AppSettings:
    """Persisted user preferences."""

    ui_theme: str = "Light"
    diagram_theme: str = "Academic Slate"
    default_direction: str = "TD"
    ollama_url: str = "http://localhost:11434"
    preferred_model: str = "auto"
    engine_preference: str = "rule_based"  # rule_based (default), nvidia_api, auto, local_llm
    export_dpi: int = 220
    transparent_export: bool = False
    manual_compiler_path: str = ""
