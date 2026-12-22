"""Orchestrates Local LLM (Ollama) and Rule-Based diagram structure generation."""

from __future__ import annotations

from dataclasses import dataclass, field

from database.models import DiagramEdge, DiagramNode
from services.entity_extractor import EntityExtractor
from services.nvidia_service import NvidiaService, NvidiaStatus
from services.ollama_service import OllamaService, OllamaStatus
from services.prompt_parser import PromptAnalysis, PromptParser
from utils.helpers import sanitize_id


@dataclass
class GenerationResult:
    """Intermediate structural generation output before Mermaid/TikZ/layout rendering."""

    title: str
    diagram_type: str
    direction: str
    nodes: list[DiagramNode]
    edges: list[DiagramEdge]
    analysis: PromptAnalysis
    engine_used: str  # "nvidia_api", "local_llm", or "rule_based"
    model_name: str
    ollama_status: OllamaStatus
    pipeline_steps: list[str] = field(default_factory=list)
    fallback_warning: str = ""


class AIService:
    """Coordinates Rule-Based default engine with optional NVIDIA API (BYOK) and local Ollama LLM."""

    def __init__(self, ollama_url: str = "http://localhost:11434") -> None:
        self.ollama = OllamaService(base_url=ollama_url)
        self.nvidia = NvidiaService()
        self.parser = PromptParser()
        self.extractor = EntityExtractor()

    def get_engine_status(self, preferred_model: str = "auto") -> OllamaStatus:
        """Check local Ollama status without requiring any external API keys."""
        return self.ollama.detect_status(preferred_model=preferred_model)

    def get_nvidia_status(self) -> NvidiaStatus:
        """Check whether NVIDIA_API_KEY is configured in environment without exposing it."""
        return self.nvidia.get_status()

    def generate_structure(
        self,
        prompt: str,
        *,
        diagram_type: str = "Auto-Detect",
        direction: str = "Auto",
        engine_preference: str = "rule_based",
        preferred_model: str = "auto",
        nvidia_api_key: str | None = None,
    ) -> GenerationResult:
        """Run Prompt Understanding, Type Detection, Entity & Relationship Extraction."""
        pipeline_steps = [
            "Prompt Understanding",
            "Diagram Type Detection",
        ]
        analysis = self.parser.parse(prompt)
        resolved_type = analysis.detected_type if diagram_type == "Auto-Detect" else diagram_type
        resolved_dir = analysis.recommended_direction if direction == "Auto" else direction
        fallback_warning = ""

        if engine_preference == "nvidia_api":
            ollama_status = OllamaStatus(
                installed=False,
                running=False,
                status_label="NVIDIA AI Engine Selected",
                detail="Optional NVIDIA API (BYOK) selected.",
            )
            nv_data, nv_warn = self.nvidia.generate_structure(
                prompt=analysis.cleaned_prompt,
                diagram_type=resolved_type,
                direction=resolved_dir,
                session_key=nvidia_api_key,
            )
            if nv_data:
                nodes, edges, title = self._normalize_llm_payload(nv_data, resolved_type)
                if len(nodes) >= 2:
                    pipeline_steps.extend(
                        [
                            f"NVIDIA AI Engine ({self.nvidia.model_name})",
                            "Diagram Structure Generation",
                        ]
                    )
                    return GenerationResult(
                        title=title,
                        diagram_type=resolved_type,
                        direction=resolved_dir,
                        nodes=nodes,
                        edges=edges,
                        analysis=analysis,
                        engine_used="nvidia_api",
                        model_name=self.nvidia.model_name,
                        ollama_status=ollama_status,
                        pipeline_steps=pipeline_steps,
                    )
                fallback_warning = "NVIDIA API returned fewer than 2 nodes. Automatically fell back to the Rule-Based Engine."
            else:
                fallback_warning = nv_warn or "NVIDIA API unavailable. Automatically fell back to the Rule-Based Engine."
            pipeline_steps.append("Automatic Fallback to Rule-Based Engine")

        use_llm_pref = engine_preference in ("auto", "local_llm")
        if use_llm_pref:
            ollama_status = self.ollama.detect_status(preferred_model=preferred_model)
        elif engine_preference != "nvidia_api":
            ollama_status = OllamaStatus(
                installed=False,
                running=False,
                status_label="Rule-Based Engine Active",
                detail="Rule-based generation selected.",
            )

        use_llm = (
            use_llm_pref
            and ollama_status.running
            and ollama_status.selected_model is not None
        )

        if use_llm and ollama_status.selected_model:
            llm_data = self.ollama.generate_structure(
                prompt=analysis.cleaned_prompt,
                diagram_type=resolved_type,
                direction=resolved_dir,
                model_name=ollama_status.selected_model,
            )
            if llm_data:
                nodes, edges, title = self._normalize_llm_payload(llm_data, resolved_type)
                if len(nodes) >= 2:
                    pipeline_steps.extend(
                        [
                            f"Local LLM Extraction ({ollama_status.selected_model})",
                            "Diagram Structure Generation",
                        ]
                    )
                    return GenerationResult(
                        title=title,
                        diagram_type=resolved_type,
                        direction=resolved_dir,
                        nodes=nodes,
                        edges=edges,
                        analysis=analysis,
                        engine_used="local_llm",
                        model_name=ollama_status.selected_model,
                        ollama_status=ollama_status,
                        pipeline_steps=pipeline_steps,
                    )

        # Deterministic rule-based generation default / fallback
        nodes, edges, title = self.extractor.extract(analysis, target_type=resolved_type)
        pipeline_steps.extend(
            [
                "Rule-Based Entity Extraction",
                "Relationship Extraction",
                "Diagram Structure Generation",
            ]
        )
        return GenerationResult(
            title=title,
            diagram_type=resolved_type,
            direction=resolved_dir,
            nodes=nodes,
            edges=edges,
            analysis=analysis,
            engine_used="rule_based",
            model_name="Rule-Based Structural Engine",
            ollama_status=ollama_status,
            pipeline_steps=pipeline_steps,
            fallback_warning=fallback_warning,
        )

    @staticmethod
    def _normalize_llm_payload(payload: dict, fallback_type: str) -> tuple[list[DiagramNode], list[DiagramEdge], str]:
        title = str(payload.get("title") or fallback_type).strip()
        used_ids: set[str] = set()
        id_map: dict[str, str] = {}
        nodes: list[DiagramNode] = []

        for raw in payload.get("nodes", []):
            if not isinstance(raw, dict):
                continue
            raw_id = str(raw.get("id") or raw.get("label") or f"N{len(nodes)+1}")
            label = str(raw.get("label") or raw_id).strip()
            nid = sanitize_id(raw_id)
            while nid in used_ids:
                nid = f"{nid}_{len(used_ids) + 1}"
            used_ids.add(nid)
            id_map[raw_id] = nid
            nodes.append(
                DiagramNode(
                    id=nid,
                    label=label[:60],
                    shape=str(raw.get("shape", "rect")),
                    role=str(raw.get("role", "process")),
                    attributes=[str(a) for a in raw.get("attributes", []) if a],
                    methods=[str(m) for m in raw.get("methods", []) if m],
                )
            )

        edges: list[DiagramEdge] = []
        valid_ids = {n.id for n in nodes}
        for raw in payload.get("edges", []):
            if not isinstance(raw, dict):
                continue
            src = id_map.get(str(raw.get("source", "")), sanitize_id(str(raw.get("source", ""))))
            dst = id_map.get(str(raw.get("target", "")), sanitize_id(str(raw.get("target", ""))))
            if src in valid_ids and dst in valid_ids and src != dst:
                edges.append(
                    DiagramEdge(
                        source=src,
                        target=dst,
                        label=str(raw.get("label", "")).strip()[:40],
                        style=str(raw.get("style", "solid")),
                    )
                )

        if not edges and len(nodes) >= 2:
            edges = [DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id) for i in range(len(nodes) - 1)]
        return nodes, edges, title
