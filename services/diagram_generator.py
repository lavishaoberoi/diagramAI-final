"""End-to-end 10-stage diagram generation, regeneration, and template pipeline."""

from __future__ import annotations

import re

from database.models import DiagramEdge, DiagramModel, DiagramNode
from services.ai_service import AIService
from services.layout_service import LayoutService
from services.mermaid_generator import MermaidGenerator
from services.tikz_generator import TikZGenerator
from services.validation_service import ValidationService
from utils.helpers import sanitize_id


class DiagramGenerator:
    """Orchestrates the full natural-language-to-diagram pipeline."""

    def __init__(self, ollama_url: str = "http://localhost:11434") -> None:
        self.ai_service = AIService(ollama_url=ollama_url)
        self.mermaid_gen = MermaidGenerator()
        self.tikz_gen = TikZGenerator()
        self.validator = ValidationService()
        self.layout_service = LayoutService()

    def generate_from_prompt(
        self,
        prompt: str,
        *,
        diagram_type: str = "Auto-Detect",
        direction: str = "Auto",
        theme: str = "Academic Slate",
        engine_preference: str = "rule_based",
        preferred_model: str = "auto",
        nvidia_api_key: str | None = None,
        visualization_mode: str = "exploration",
        er_notation: str = "crows_foot",
    ) -> DiagramModel:
        """Execute all 10 stages from natural language prompt to validated rendered output."""
        gen_result = self.ai_service.generate_structure(
            prompt=prompt,
            diagram_type=diagram_type,
            direction=direction,
            engine_preference=engine_preference,
            preferred_model=preferred_model,
            nvidia_api_key=nvidia_api_key,
        )

        diagram = DiagramModel(
            title=gen_result.title,
            diagram_type=gen_result.diagram_type,
            direction=gen_result.direction,
            nodes=gen_result.nodes,
            edges=gen_result.edges,
            engine_used=gen_result.engine_used,
            model_name=gen_result.model_name,
            detection_confidence=gen_result.analysis.confidence,
            detection_reason=gen_result.analysis.reason,
            pipeline_steps=list(gen_result.pipeline_steps),
            visualization_mode=visualization_mode,
            er_notation=er_notation,
            fallback_warning=gen_result.fallback_warning,
        )
        return self.compile_artifacts(diagram, theme=theme)

    def compile_artifacts(self, diagram: DiagramModel, theme: str = "Academic Slate") -> DiagramModel:
        """Generate Mermaid, TikZ, validate & auto-correct, compute layout, and render SVG."""
        mermaid_raw = self.mermaid_gen.generate(
            diagram.diagram_type, diagram.direction, diagram.nodes, diagram.edges
        )
        m_val = self.validator.validate_mermaid(mermaid_raw)
        diagram.mermaid_code = m_val.fixed_code or mermaid_raw

        tikz_raw = self.tikz_gen.generate(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
        )
        t_val = self.validator.validate_tikz(tikz_raw)
        diagram.tikz_code = t_val.fixed_code or tikz_raw

        warnings = list(m_val.errors) + list(t_val.errors)
        diagram.validation_warnings = warnings
        diagram.auto_corrected = m_val.auto_fixed or t_val.auto_fixed

        diagram.export_notes = self._build_export_notes(diagram)

        layout = self.layout_service.compute_layout(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        diagram.graphviz_dot = self.layout_service.generate_graphviz_dot(
            diagram.title, diagram.direction, diagram.nodes, diagram.edges
        )
        diagram.svg_content = self.layout_service.render_svg(
            layout,
            theme_name=theme,
            transparent=False,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )

        for step in ("Syntax Validation", "Layout Generation", "Diagram Rendering", "Preview and Export Ready"):
            if step not in diagram.pipeline_steps:
                diagram.pipeline_steps.append(step)
        return diagram

    @staticmethod
    def _build_export_notes(diagram: DiagramModel) -> list[str]:
        notes: list[str] = []
        has_cnn = any((n.metadata or {}).get("layer_type") for n in diagram.nodes)
        if has_cnn:
            notes.append(
                "Mermaid represents CNN layers as a flowchart with tensor shape edge labels; 3D volumetric planes and full layer parameters are preserved in SVG, PNG, TikZ comments, and Exploration 3D."
            )
        if diagram.diagram_type == "Entity Relationship Diagram":
            if diagram.er_notation == "chen":
                notes.append(
                    "Academic SVG/PNG/PDF renders full Chen notation (rectangles, relationship diamonds, underlined PK/multivalued/derived ellipses); Mermaid uses Crow's Foot erDiagram syntax."
                )
            else:
                notes.append(
                    "Crow's Foot cardinality and participation markers are preserved in Academic SVG/PNG/PDF and Mermaid erDiagram."
                )
        return notes

    def regenerate_from_mermaid(
        self,
        mermaid_code: str,
        *,
        title: str,
        diagram_type: str,
        theme: str = "Academic Slate",
        engine_used: str = "rule_based",
    ) -> DiagramModel:
        """Parse edited Mermaid syntax back into nodes/edges and rebuild TikZ + SVG preview."""
        val = self.validator.validate_mermaid(mermaid_code)
        clean_code = val.fixed_code or mermaid_code
        nodes, edges, direction = self.parse_mermaid_to_graph(clean_code, diagram_type)
        diagram = DiagramModel(
            title=title or diagram_type,
            diagram_type=diagram_type,
            direction=direction,
            nodes=nodes,
            edges=edges,
            mermaid_code=clean_code,
            engine_used=engine_used,
            model_name="Edited Source Sync",
            pipeline_steps=["Edited Mermaid Source", "Syntax Validation", "Layout Generation", "Diagram Rendering"],
            validation_warnings=val.errors,
            auto_corrected=val.auto_fixed,
        )
        diagram.tikz_code = self.tikz_gen.generate(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
        )
        layout = self.layout_service.compute_layout(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        diagram.graphviz_dot = self.layout_service.generate_graphviz_dot(
            diagram.title, diagram.direction, diagram.nodes, diagram.edges
        )
        diagram.svg_content = self.layout_service.render_svg(
            layout,
            theme_name=theme,
            transparent=False,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        return diagram

    @staticmethod
    def parse_mermaid_to_graph(mermaid_code: str, diagram_type: str) -> tuple[list[DiagramNode], list[DiagramEdge], str]:
        """Extract nodes, edges, and direction from Mermaid source for live preview sync."""
        lines = [ln.strip() for ln in (mermaid_code or "").splitlines() if ln.strip() and not ln.strip().startswith("%%")]
        if not lines:
            return [DiagramNode(id="N1", label="Start")], [], "TD"

        header = lines[0]
        direction = "TD"
        m_dir = re.match(r"^(?:flowchart|graph)\s+(TD|TB|LR|BT|RL)", header, flags=re.IGNORECASE)
        if m_dir:
            direction = m_dir.group(1).upper()
            if direction == "TB":
                direction = "TD"

        nodes_map: dict[str, DiagramNode] = {}
        edges: list[DiagramEdge] = []

        if header.lower().startswith("sequencediagram"):
            direction = "LR"
            for ln in lines[1:]:
                pm = re.match(r"^(actor|participant)\s+(\w+)(?:\s+as\s+(.+))?$", ln)
                if pm:
                    nid = pm.group(2)
                    lbl = (pm.group(3) or nid).strip()
                    role = "actor" if pm.group(1) == "actor" else "process"
                    nodes_map[nid] = DiagramNode(id=nid, label=lbl, shape="actor" if role == "actor" else "rect", role=role)
                    continue
                em = re.match(r"^(\w+)\s*(-->>|->>|-->|->)\s*(\w+)\s*:\s*(.+)$", ln)
                if em:
                    src, arrow, dst, lbl = em.groups()
                    for k in (src, dst):
                        if k not in nodes_map:
                            nodes_map[k] = DiagramNode(id=k, label=k)
                    edges.append(DiagramEdge(source=src, target=dst, label=lbl.strip(), style="dashed" if arrow.startswith("--") else "solid"))
            return list(nodes_map.values()), edges, direction

        if header.lower().startswith("erdiagram"):
            direction = "LR"
            curr_entity: str | None = None
            for ln in lines[1:]:
                if ln.endswith("{"):
                    curr_entity = sanitize_id(ln[:-1].strip()).upper()
                    nodes_map.setdefault(curr_entity, DiagramNode(id=curr_entity, label=curr_entity.title(), shape="er_entity", role="data"))
                elif ln == "}":
                    curr_entity = None
                elif curr_entity:
                    nodes_map[curr_entity].attributes.append(ln)
                else:
                    rm = re.match(r'^(\w+)\s+([^\s:]+)\s+(\w+)\s*:\s*"?([^"]*)"?$', ln)
                    if rm:
                        s, card_tok, t, lbl = rm.groups()
                        for k in (s, t):
                            nodes_map.setdefault(k, DiagramNode(id=k, label=k.title(), shape="er_entity", role="data"))
                        card = "1:1" if ("||--||" in card_tok or "||--|o" in card_tok) else ("M:N" if "}o--o{" in card_tok or "}|--|{" in card_tok else "1:N")
                        edges.append(DiagramEdge(source=s, target=t, label=lbl.strip(), metadata={"cardinality": card, "relationship_name": lbl.strip()}))
            return list(nodes_map.values()), edges, direction

        if header.lower().startswith("classdiagram"):
            direction = "TD"
            curr_cls: str | None = None
            for ln in lines[1:]:
                cm = re.match(r"^class\s+(\w+)\s*\{?$", ln)
                if cm:
                    curr_cls = cm.group(1)
                    nodes_map.setdefault(curr_cls, DiagramNode(id=curr_cls, label=curr_cls, shape="class_box", role="process"))
                elif ln == "}":
                    curr_cls = None
                elif curr_cls:
                    if "(" in ln:
                        nodes_map[curr_cls].methods.append(ln)
                    else:
                        nodes_map[curr_cls].attributes.append(ln)
                else:
                    em = re.match(r"^(\w+)\s*(<\|--|-->|--)\s*(\w+)(?:\s*:\s*(.+))?$", ln)
                    if em:
                        s, arr, t, lbl = em.groups()
                        for k in (s, t):
                            nodes_map.setdefault(k, DiagramNode(id=k, label=k, shape="class_box", role="process"))
                        edges.append(DiagramEdge(source=s, target=t, label=(lbl or "").strip(), style="inheritance" if "<|" in arr else "solid"))
            return list(nodes_map.values()), edges, direction

        # Flowchart / Graph parser
        node_pat = re.compile(
            r'^(\w+)\s*(?:\(\["([^"]+)"\]\)|\[\("([^"]+)"\)\]|\(\("([^"]+)"\)\)|\{"([^"]+)"\}|\["([^"]+)"\]|\[([^\]]+)\])'
        )
        edge_pat = re.compile(
            r'^(\w+)\s*(?:<-->\|"([^"]*)"\| |<-->|-->\|"([^"]*)"\||-->\|([^|]*)\||-\.\s*"([^"]*)"\s*\.->|-\.->|-->)\s*(\w+)$'
        )
        for ln in lines[1:]:
            nm = node_pat.match(ln)
            if nm:
                nid = nm.group(1)
                if nm.group(2):
                    nodes_map[nid] = DiagramNode(id=nid, label=nm.group(2), shape="round", role="terminal")
                elif nm.group(3):
                    nodes_map[nid] = DiagramNode(id=nid, label=nm.group(3), shape="cylinder", role="data")
                elif nm.group(4):
                    nodes_map[nid] = DiagramNode(id=nid, label=nm.group(4), shape="circle", role="terminal")
                elif nm.group(5):
                    nodes_map[nid] = DiagramNode(id=nid, label=nm.group(5), shape="diamond", role="decision")
                else:
                    lbl = nm.group(6) or nm.group(7) or nid
                    nodes_map[nid] = DiagramNode(id=nid, label=lbl, shape="rect", role="process")
                continue

            em = edge_pat.match(ln)
            if em:
                src = em.group(1)
                dst = em.group(6)
                lbl = em.group(2) or em.group(3) or em.group(4) or em.group(5) or ""
                style = "dashed" if "-." in ln else ("bidirectional" if "<-->" in ln else "solid")
                for k in (src, dst):
                    nodes_map.setdefault(k, DiagramNode(id=k, label=k))
                edges.append(DiagramEdge(source=src, target=dst, label=lbl.strip(), style=style))

        return list(nodes_map.values()) or [DiagramNode(id="N1", label=diagram_type)], edges, direction
