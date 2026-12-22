"""Natural language prompt understanding and diagram type detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from utils.config import DIAGRAM_TYPES


@dataclass
class PromptAnalysis:
    """Structured analysis of a user's natural language diagram prompt."""

    cleaned_prompt: str
    detected_type: str
    suggested_types: list[str] = field(default_factory=list)
    confidence: float = 0.8
    reason: str = ""
    recommended_direction: str = "TD"
    clauses: list[str] = field(default_factory=list)
    has_branches: bool = False
    domain_hints: list[str] = field(default_factory=list)
    raw_prompt: str = ""


_META_SECTION_HEADERS = (
    "visual style",
    "layout & structure",
    "layout and structure",
    "layout",
    "palette",
    "color system",
    "color palette",
    "colors",
    "typography",
    "font",
    "fonts",
    "shapes",
    "shape system",
    "legend",
    "purpose & scope",
    "purpose and scope",
    "purpose",
    "scope",
    "audience",
    "viewpoint",
    "goal",
    "goals",
    "styling",
    "style",
    "aesthetics",
    "design notes",
    "connectors",
    "line styles",
)

_STRUCTURAL_SECTION_HEADERS = (
    "nodes to include",
    "core components to include",
    "components to include",
    "nodes",
    "components",
    "core components",
    "stages",
    "steps",
    "pipeline",
    "pipeline stages",
    "zones",
    "layers",
    "entities",
    "classes",
    "actors",
    "workflow",
    "architecture",
    "flow",
    "relationships",
    "edges",
    "connections",
)

_STYLE_SENTENCE_RE = re.compile(
    r"#[0-9a-fA-F]{3,8}\b|"
    r"\b(?:pastel\s+tint|sans-serif|serif\s+font|typography|orthogonal\s+connector|"
    r"dashed\s+border|compact\s+legend|rounded\s+rectangle|cylinders?\s+for\s+database|"
    r"white\s+background|dark\s+background|modern\s+look|primary\s+accent|"
    r"color-coded|line\s+styles?|solid\s+lines?\s+for|dashed\s+lines?\s+for|"
    r"font\s+size|aspect\s+ratio)\b",
    flags=re.IGNORECASE,
)


def strip_meta_and_style_sections(text: str) -> str:
    """Remove visual/style/meta sections and styling-rule sentences from a prompt."""
    if not text:
        return ""
    kept_lines: list[str] = []
    in_meta_section = False

    for raw_ln in text.splitlines():
        stripped = raw_ln.strip()
        if not stripped:
            if not in_meta_section:
                kept_lines.append("")
            continue

        # Normalize potential markdown heading/bold prefix for header detection
        header_cand = re.sub(r"^[#*\-\s]+", "", stripped)
        header_cand_clean = re.sub(r"[*_`]+", "", header_cand).strip()
        header_lower = header_cand_clean.rstrip(":").strip().lower()

        is_colon_header = header_cand_clean.endswith(":") and len(header_lower.split()) <= 5
        if header_lower in _META_SECTION_HEADERS and (is_colon_header or stripped.startswith("#") or len(header_cand_clean.split()) <= 4):
            in_meta_section = True
            continue
        if header_lower in _STRUCTURAL_SECTION_HEADERS and (is_colon_header or stripped.startswith("#") or len(header_cand_clean.split()) <= 4):
            in_meta_section = False
            kept_lines.append(stripped)
            continue

        if in_meta_section:
            continue

        if _STYLE_SENTENCE_RE.search(stripped):
            continue

        kept_lines.append(raw_ln.rstrip())

    return "\n".join(kept_lines).strip()


_TYPE_RULES: dict[str, dict[str, object]] = {
    "Flowchart": {
        "phrases": ["flowchart", "flow chart", "decision tree", "control flow", "admission system", "approval process"],
        "keywords": ["flowchart", "step", "decision", "if", "else", "verify", "check", "eligible", "approve", "reject", "workflow"],
        "direction": "TD",
    },
    "System Architecture Diagram": {
        "phrases": ["system architecture", "microservices architecture", "software architecture", "chatbot architecture", "cloud architecture"],
        "keywords": ["architecture", "gateway", "client", "server", "backend", "frontend", "microservice", "api", "service", "cache", "broker", "orchestrator", "vector", "chatbot"],
        "direction": "LR",
    },
    "UML Class Diagram": {
        "phrases": ["class diagram", "uml class", "object model", "class hierarchy"],
        "keywords": ["class", "classes", "inherit", "inheritance", "extends", "implements", "attribute", "method", "interface", "abstract", "polymorphism"],
        "direction": "TD",
    },
    "UML Sequence Diagram": {
        "phrases": ["sequence diagram", "uml sequence", "message sequence", "interaction diagram"],
        "keywords": ["sequence", "lifeline", "sends", "responds", "returns", "calls", "request", "response", "callback", "handshake"],
        "direction": "LR",
    },
    "Use Case Diagram": {
        "phrases": ["use case", "use-case", "actor interaction"],
        "keywords": ["use case", "actor", "actors", "admin", "customer", "guest", "user can", "performs", "registers"],
        "direction": "LR",
    },
    "Entity Relationship Diagram": {
        "phrases": ["er diagram", "erd", "entity relationship", "entity-relationship", "university database", "schema diagram"],
        "keywords": ["entity", "entities", "relationship", "erd", "primary key", "foreign key", "cardinality", "enrollment", "student", "course", "faculty"],
        "direction": "LR",
    },
    "Data Flow Diagram": {
        "phrases": ["data flow", "dfd", "data-flow", "etl pipeline", "data pipeline"],
        "keywords": ["dfd", "data store", "external entity", "ingest", "transform", "load", "stream", "sink", "etl", "telemetry"],
        "direction": "LR",
    },
    "Machine Learning Pipeline": {
        "phrases": ["machine learning", "ml pipeline", "ml workflow", "training pipeline", "predictive modeling"],
        "keywords": ["machine learning", "ml", "preprocessing", "feature", "training", "evaluation", "deployment", "model", "dataset", "split", "inference", "cross-validation"],
        "direction": "LR",
    },
    "Neural Network Architecture": {
        "phrases": ["neural network", "deep learning architecture", "cnn architecture", "transformer architecture", "autoencoder"],
        "keywords": ["neural", "cnn", "rnn", "lstm", "transformer", "attention", "conv", "convolution", "pooling", "relu", "softmax", "layer", "encoder", "decoder", "embedding", "resnet"],
        "direction": "LR",
    },
    "Database Architecture": {
        "phrases": ["database architecture", "db architecture", "storage architecture", "replication topology"],
        "keywords": ["postgres", "mysql", "mongodb", "redis", "replica", "shard", "sharding", "warehouse", "lakehouse", "backup", "index", "partition"],
        "direction": "LR",
    },
    "Software Development Lifecycle Diagram": {
        "phrases": ["sdlc", "software development lifecycle", "software lifecycle", "ci/cd lifecycle"],
        "keywords": ["sdlc", "requirements", "planning", "design", "implementation", "coding", "testing", "maintenance", "deployment", "agile", "sprint"],
        "direction": "LR",
    },
    "Research Methodology Diagram": {
        "phrases": ["research methodology", "research design", "thesis methodology", "experimental methodology"],
        "keywords": ["research", "methodology", "literature", "hypothesis", "ablation", "baseline", "experiment", "empirical", "validation", "survey", "findings", "publication"],
        "direction": "TD",
    },
    "Block Diagram": {
        "phrases": ["block diagram", "control system", "hardware block", "signal processing"],
        "keywords": ["block", "sensor", "actuator", "controller", "feedback", "signal", "module", "subsystem", "filter", "amplifier"],
        "direction": "LR",
    },
    "Process Flow Diagram": {
        "phrases": ["process flow", "pfd", "business process", "manufacturing process", "operational flow"],
        "keywords": ["process", "stage", "handoff", "review", "audit", "dispatch", "fulfillment", "qa", "inspection", "packaging"],
        "direction": "LR",
    },
    "Network Architecture Diagram": {
        "phrases": ["network architecture", "network topology", "cloud network", "vpc architecture"],
        "keywords": ["network", "firewall", "router", "switch", "subnet", "vpc", "load balancer", "dns", "cdn", "vpn", "dmz", "gateway", "nat"],
        "direction": "LR",
    },
}

_BRANCH_WORDS = (
    "if ",
    "whether",
    "eligible",
    "eligibility",
    "valid",
    "verify",
    "check",
    "approve",
    "reject",
    "pass",
    "fail",
    "else",
    "otherwise",
    "retry",
    "success",
    "error",
)


class PromptParser:
    """Analyzes natural-language descriptions to detect diagram type, clauses, and structure."""

    def parse(self, prompt: str) -> PromptAnalysis:
        filtered_raw = strip_meta_and_style_sections(prompt or "")
        effective_raw = filtered_raw if filtered_raw.strip() else (prompt or "").strip()
        cleaned = re.sub(r"\s+", " ", effective_raw.strip())
        lower = cleaned.lower()

        scores: dict[str, float] = {dtype: 0.0 for dtype in DIAGRAM_TYPES}
        reasons: dict[str, list[str]] = {dtype: [] for dtype in DIAGRAM_TYPES}

        for dtype, rule in _TYPE_RULES.items():
            phrases: list[str] = rule["phrases"]  # type: ignore[assignment]
            keywords: list[str] = rule["keywords"]  # type: ignore[assignment]
            for phrase in phrases:
                if phrase in lower:
                    scores[dtype] += 5.0
                    reasons[dtype].append(f"matched phrase '{phrase}'")
            for kw in keywords:
                if re.search(rf"\b{re.escape(kw)}\b", lower):
                    scores[dtype] += 1.4
                    if len(reasons[dtype]) < 4:
                        reasons[dtype].append(f"keyword '{kw}'")

        # Structural nudges
        if re.search(r"\bwith\s+[A-Z]\w+(?:\s*,\s*[A-Z]\w+){2,}", cleaned) and "database" in lower:
            scores["Entity Relationship Diagram"] += 3.5
        if re.search(r"[A-Za-z_]+\s*\([^)]*_(?:id|key)\b", cleaned):
            scores["Entity Relationship Diagram"] += 5.0
        if "->" in cleaned or "then" in lower or ("from " in lower and " to " in lower):
            scores["Flowchart"] += 0.8
            scores["Process Flow Diagram"] += 0.5
        if any(tok in lower for tok in ("decision:", "yes:", "no:", "loop back to")):
            scores["Flowchart"] += 6.0
        if any(tok in lower for tok in ("transformer", "self-attention", "multi-head attention", "layer norm", "residual", "feed forward")):
            scores["Neural Network Architecture"] += 6.0
        if any(tok in lower for tok in ("websocket", "pub/sub", "mongodb", "redis", "api gateway", "microservice", "ride matching")):
            scores["System Architecture Diagram"] += 6.0
        if "deep learning" in lower and ("research" in lower or "methodology" in lower):
            scores["Research Methodology Diagram"] += 3.0

        ranked = sorted(DIAGRAM_TYPES, key=lambda d: scores[d], reverse=True)
        best_type = ranked[0] if scores[ranked[0]] > 0 else "Flowchart"
        best_score = scores[best_type]
        confidence = min(0.98, round(0.55 + best_score * 0.06, 2)) if best_score > 0 else 0.52

        suggested = [d for d in ranked[:4] if scores[d] > 0]
        if best_type not in suggested:
            suggested.insert(0, best_type)
        for fallback in ("Flowchart", "System Architecture Diagram", "Process Flow Diagram"):
            if len(suggested) < 3 and fallback not in suggested:
                suggested.append(fallback)

        direction = str(_TYPE_RULES.get(best_type, {}).get("direction", "TD"))
        clauses = self._split_clauses(cleaned)
        has_branches = any(bw in lower for bw in _BRANCH_WORDS)

        domain_hints = [
            kw
            for kw in ("ml", "deep learning", "chatbot", "university", "admission", "network", "database", "research", "api", "cloud")
            if kw in lower
        ]
        reason_text = ", ".join(reasons.get(best_type, [])) or "general sequential structure"

        return PromptAnalysis(
            cleaned_prompt=cleaned,
            detected_type=best_type,
            suggested_types=suggested[:4],
            confidence=confidence,
            reason=f"Detected {best_type} via {reason_text}.",
            recommended_direction=direction,
            clauses=clauses,
            has_branches=has_branches,
            domain_hints=domain_hints,
            raw_prompt=effective_raw,
        )

    @staticmethod
    def _split_clauses(text: str) -> list[str]:
        if not text:
            return []
        normalized = text
        normalized = re.sub(r"\s*(?:->|=>|→)\s*", " | ", normalized)
        normalized = re.sub(r"(?:^|\s)\d+[.)]\s+", " | ", normalized)
        normalized = re.sub(r"\s*;\s*", " | ", normalized)
        normalized = re.sub(r"\s*,\s*(?:and\s+|then\s+|to\s+)?", " | ", normalized)
        normalized = re.sub(r"\s+(?:and then|then|followed by|after which)\s+", " | ", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\s+\band\b\s+", " | ", normalized, flags=re.IGNORECASE)
        parts = [p.strip(" .:-") for p in normalized.split("|") if p.strip(" .:-")]
        return parts
