"""Mermaid syntax generator for all 15 supported diagram types."""

from __future__ import annotations

from database.models import DiagramEdge, DiagramNode
from utils.helpers import escape_mermaid_label, sanitize_id


class MermaidGenerator:
    """Generates clean, valid Mermaid syntax from structured nodes and edges."""

    def generate(
        self,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> str:
        if diagram_type == "Entity Relationship Diagram":
            return self._generate_er(nodes, edges)
        if diagram_type == "UML Class Diagram":
            return self._generate_class(nodes, edges)
        if diagram_type == "UML Sequence Diagram":
            return self._generate_sequence(nodes, edges)
        return self._generate_flowchart(direction, nodes, edges)

    def _generate_flowchart(
        self,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> str:
        safe_dir = direction if direction in {"TD", "TB", "LR", "BT", "RL"} else "TD"
        lines = [f"flowchart {safe_dir}"]
        for node in nodes:
            meta = node.metadata or {}
            out_shape = meta.get("output_shape_str")
            raw_lbl = f"{node.label} ({out_shape})" if out_shape else node.label
            lbl = escape_mermaid_label(raw_lbl)
            if node.shape == "diamond" or node.role == "decision":
                lines.append(f'    {node.id}{{"{lbl}"}}')
            elif node.shape == "cylinder" or node.role == "data":
                lines.append(f'    {node.id}[("{lbl}")]')
            elif node.shape == "round" or node.role == "terminal":
                lines.append(f'    {node.id}(["{lbl}"])')
            elif node.shape == "circle":
                lines.append(f'    {node.id}(("{lbl}"))')
            else:
                lines.append(f'    {node.id}["{lbl}"]')

        for edge in edges:
            lbl = escape_mermaid_label(edge.label) if edge.label else ""
            if edge.style == "dashed":
                arrow = f"-. \"{lbl}\" .->" if lbl else "-.->"
            elif edge.style == "bidirectional":
                arrow = f"<-->|\"{lbl}\"|" if lbl else "<-->"
            else:
                arrow = f"-->|\"{lbl}\"|" if lbl else "-->"
            lines.append(f"    {edge.source} {arrow} {edge.target}")

        return "\n".join(lines)

    def _generate_er(self, nodes: list[DiagramNode], edges: list[DiagramEdge]) -> str:
        lines = ["erDiagram"]
        id_to_name = {n.id: sanitize_id(n.label).upper() for n in nodes}
        for node in nodes:
            ename = id_to_name[node.id]
            lines.append(f"    {ename} {{")
            attrs = node.attributes or [f"PK {ename.lower()}_id", "name"]
            for attr in attrs[:6]:
                parts = attr.strip().split()
                if parts and parts[0].upper() in {"PK", "FK"} and len(parts) >= 2:
                    key_tag = parts[0].upper()
                    field_name = sanitize_id("_".join(parts[1:])).lower()
                    lines.append(f"        string {field_name} {key_tag}")
                else:
                    field_name = sanitize_id(attr).lower()
                    lines.append(f"        string {field_name}")
            lines.append("    }")

        for edge in edges:
            src = id_to_name.get(edge.source, sanitize_id(edge.source).upper())
            dst = id_to_name.get(edge.target, sanitize_id(edge.target).upper())
            meta = edge.metadata or {}
            rel_name = meta.get("relationship_name") or edge.label or "relates_to"
            lbl = escape_mermaid_label(rel_name)
            connector = self._mermaid_er_connector(meta, edge.label)
            lines.append(f'    {src} {connector} {dst} : "{lbl}"')
        return "\n".join(lines)

    @staticmethod
    def _mermaid_er_connector(meta: dict, label: str) -> str:
        card = str(meta.get("cardinality") or "").upper()
        if not card:
            up = (label or "").upper()
            if "1:1" in up:
                card = "1:1"
            elif "M:N" in up or "N:M" in up:
                card = "M:N"
            else:
                card = "1:N"
        src_opt = str(meta.get("source_participation") or "mandatory").lower() == "optional"
        dst_opt = str(meta.get("target_participation") or "optional").lower() == "optional"

        if card == "1:1":
            left = "|o" if src_opt else "||"
            right = "o|" if dst_opt else "||"
            return f"{left}--{right}"
        if card in {"M:N", "N:M"}:
            left = "}o" if src_opt else "}|"
            right = "o{" if dst_opt else "|{"
            return f"{left}--{right}"
        left = "|o" if src_opt else "||"
        right = "o{" if dst_opt else "|{"
        return f"{left}--{right}"

    @staticmethod
    def _quote_if_needed(label: str) -> str:
        if any(ch in label for ch in ("(", ")", "[", "]")):
            return f'"{label}"'
        return label

    def _generate_class(self, nodes: list[DiagramNode], edges: list[DiagramEdge]) -> str:
        lines = ["classDiagram"]
        id_to_cls = {n.id: sanitize_id(n.label.replace(" ", "")) for n in nodes}
        for node in nodes:
            cname = id_to_cls[node.id]
            lines.append(f"    class {cname} {{")
            for attr in node.attributes[:5]:
                lines.append(f"        {attr}")
            for method in node.methods[:5]:
                lines.append(f"        {method}")
            lines.append("    }")

        for edge in edges:
            src = id_to_cls.get(edge.source, sanitize_id(edge.source))
            dst = id_to_cls.get(edge.target, sanitize_id(edge.target))
            arrow = "<|--" if edge.style == "inheritance" else "-->"
            raw_lbl = escape_mermaid_label(edge.label) if edge.label else ""
            lbl = f" : {self._quote_if_needed(raw_lbl)}" if raw_lbl else ""
            lines.append(f"    {src} {arrow} {dst}{lbl}")
        return "\n".join(lines)

    def _generate_sequence(self, nodes: list[DiagramNode], edges: list[DiagramEdge]) -> str:
        lines = ["sequenceDiagram"]
        for node in nodes:
            kw = "actor" if node.role == "actor" or node.shape == "actor" else "participant"
            lbl = self._quote_if_needed(escape_mermaid_label(node.label))
            lines.append(f"    {kw} {node.id} as {lbl}")
        for edge in edges:
            arrow = "-->>" if edge.style == "dashed" else "->>"
            lbl = escape_mermaid_label(edge.label or "message")
            lines.append(f"    {edge.source}{arrow}{edge.target}: {lbl}")
        return "\n".join(lines)
