"""Rule-based entity and relationship extraction from natural language prompts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from database.models import DiagramEdge, DiagramNode
from services.prompt_parser import PromptAnalysis, strip_meta_and_style_sections
from utils.helpers import sanitize_id


@dataclass
class IntermediateGraph:
    """Validated intermediate graph schema separating prompt parsing from layout rendering."""

    title: str
    nodes: list[DiagramNode] = field(default_factory=list)
    edges: list[DiagramEdge] = field(default_factory=list)

    def validate(self) -> "IntermediateGraph":
        """Verify edge endpoints exist and deduplicate redundant (source, target) pairs."""
        valid_ids = {n.id for n in self.nodes}
        seen_edges: set[tuple[str, str, str]] = set()
        clean_edges: list[DiagramEdge] = []
        for e in self.edges:
            if e.source not in valid_ids or e.target not in valid_ids or e.source == e.target:
                continue
            btype = str((e.metadata or {}).get("branch_type") or "")
            key = (e.source, e.target, btype)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            clean_edges.append(e)
        self.edges = clean_edges
        return self


_LEADIN_PATTERNS = [
    r"^(?:please\s+)?(?:create|generate|build|draw|design|make|show|illustrate|explain|describe)\s+(?:an|a|the)?\s*(?:clean\s+|detailed\s+|modern\s+)?",
    r"^(?:make\s+sure\s+(?:to\s+)?|ensure\s+(?:that\s+)?|note\s+that\s+)+",
    r"^(?:flowchart|flow chart|diagram|er diagram|erd|class diagram|sequence diagram|use case diagram|system design architecture(?: diagram)?|system architecture(?: diagram)?|architecture(?: diagram)?|research methodology(?: diagram)?|machine learning (?:workflow|pipeline)|ml (?:workflow|pipeline)|neural network(?: architecture)?|data flow diagram|database architecture|network architecture|block diagram|process flow(?: diagram)?|sdlc(?: diagram)?)\s*",
    r"^(?:for|of|showing|depicting|illustrating|representing|describing|with|covering|about)\s+",
    r"^(?:an|a|the)\s+",
]

_INSTRUCTIONAL_CLAUSE_RE = re.compile(
    r"^(?:how\s+|illustrate\s+|explain\s+|describe\s+|show\s+how\s+|create\s+|generate\s+|build\s+|design\s+|make\s+sure\b|ensure\s+)|"
    r"\b(?:are\s+processed|data\s+flows\s+between|these\s+services\s+interact|between\s+components|"
    r"system\s+design\s+architecture|architecture\s+diagram)\b",
    flags=re.IGNORECASE,
)

_DECISION_KEYWORDS = ("check", "verify", "valid", "eligible", "eligibility", "approve", "approval", "decision", "test", "review", "pass", "authenticated", "if ", "?")
_DATA_KEYWORDS = ("database", "databases", "db", "store", "storage", "cache", "redis", "vector", "table", "dataset", "warehouse", "lake", "repository", "index", "postgres", "mysql", "mongo", "mongodb")
_QUEUE_KEYWORDS = ("queue", "kafka", "rabbitmq", "bus", "broker", "pubsub", "pub/sub", "event bus")
_ACTOR_KEYWORDS = ("user", "client", "student", "admin", "faculty", "customer", "doctor", "patient", "researcher", "developer", "browser", "mobile app", "web app", "driver app")
_LAYER_KEYWORDS = ("input", "conv", "pool", "relu", "norm", "attention", "transformer", "encoder", "decoder", "lstm", "dense", "fc", "dropout", "softmax", "output", "embedding")

_ER_ATTRIBUTE_CATALOG: dict[str, list[str]] = {
    "student": ["PK student_id", "full_name", "email", "enrollment_year"],
    "course": ["PK course_id", "course_code", "title", "credits"],
    "faculty": ["PK faculty_id", "name", "department", "rank"],
    "enrollment": ["PK enrollment_id", "FK student_id", "FK course_id", "semester", "grade"],
    "department": ["PK dept_id", "dept_name", "building"],
    "user": ["PK user_id", "username", "email", "role"],
    "order": ["PK order_id", "FK user_id", "order_date", "total_amount"],
    "product": ["PK product_id", "sku", "name", "price"],
    "payment": ["PK payment_id", "FK order_id", "amount", "status"],
    "patient": ["PK patient_id", "name", "dob", "blood_group"],
    "doctor": ["PK doctor_id", "name", "specialty", "license_no"],
    "appointment": ["PK appt_id", "FK patient_id", "FK doctor_id", "scheduled_at"],
    "author": ["PK author_id", "name", "affiliation"],
    "paper": ["PK paper_id", "title", "venue", "year"],
}

_UML_CATALOG: dict[str, tuple[list[str], list[str]]] = {
    "user": (["+userId: int", "+email: str", "+role: str"], ["+login()", "+logout()"]),
    "student": (["+studentId: str", "+name: str", "+gpa: float"], ["+registerCourse()", "+viewGrades()"]),
    "course": (["+courseId: str", "+title: str", "+credits: int"], ["+addStudent()", "+getSyllabus()"]),
    "faculty": (["+facultyId: str", "+department: str"], ["+assignGrade()", "+publishMaterial()"]),
    "controller": (["-service: Service"], ["+handleRequest()", "+validateInput()"]),
    "service": (["-repo: Repository"], ["+execute()", "+process()"]),
    "repository": (["-connection: DB"], ["+findById()", "+save()"]),
}


class EntityExtractor:
    """Extracts structured nodes and relationships for all 15 diagram types."""

    def extract(self, analysis: PromptAnalysis, target_type: str | None = None) -> tuple[list[DiagramNode], list[DiagramEdge], str]:
        dtype = target_type or analysis.detected_type
        title = self._derive_title(analysis.cleaned_prompt, dtype)

        raw = analysis.raw_prompt or analysis.cleaned_prompt
        if any(sym in raw for sym in ("->", "=>", "→")) and dtype not in {
            "Entity Relationship Diagram",
            "UML Class Diagram",
            "UML Sequence Diagram",
            "Use Case Diagram",
            "Neural Network Architecture",
        }:
            nodes, edges = self._extract_arrow_graph(raw, dtype)
            if len(nodes) >= 2:
                graph = IntermediateGraph(title=title, nodes=nodes, edges=edges).validate()
                return graph.nodes, graph.edges, graph.title

        if dtype == "Entity Relationship Diagram":
            nodes, edges = self._extract_er_diagram(analysis)
        elif dtype == "UML Class Diagram":
            nodes, edges = self._extract_uml_class(analysis)
        elif dtype == "UML Sequence Diagram":
            nodes, edges = self._extract_sequence(analysis)
        elif dtype == "Use Case Diagram":
            nodes, edges = self._extract_use_case(analysis)
        elif dtype == "Neural Network Architecture":
            nodes, edges = self._extract_neural_network(analysis)
        elif dtype in {
            "System Architecture Diagram",
            "Database Architecture",
            "Network Architecture Diagram",
            "Data Flow Diagram",
            "Block Diagram",
        }:
            nodes, edges = self._extract_architecture(analysis, dtype)
        else:
            nodes, edges = self._extract_sequential_flow(analysis, dtype)

        graph = IntermediateGraph(title=title, nodes=nodes, edges=edges).validate()
        return graph.nodes, graph.edges, graph.title

    def _derive_title(self, prompt: str, dtype: str) -> str:
        clean = prompt.strip()
        if not clean:
            return dtype
        low = clean.lower()
        if any(sym in clean for sym in ("->", "=>", "→")):
            if "e-commerce" in low or "ecommerce" in low or ("cart" in low and "order" in low):
                return "E-Commerce Architecture"
            if "airbnb" in low:
                return "Airbnb System Architecture"
            if any(k in low for k in ("model training", "model evaluation", "accuracy", "feature engineering", "retrain")):
                return "ML Pipeline Flowchart"
            if "booking" in low and "payment" in low:
                return "Booking & Payment Architecture"
            return dtype
        # Take concise summary up to 52 chars
        stripped = clean
        for pat in _LEADIN_PATTERNS[:2]:
            stripped = re.sub(pat, "", stripped, flags=re.IGNORECASE).strip()
        for pat in _LEADIN_PATTERNS[2:]:
            stripped = re.sub(pat, "", stripped, flags=re.IGNORECASE).strip()
        first_part = re.split(r"[,.;:]|\bshowing\b|\bwith\b|\bfrom\b", stripped, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        candidate = first_part or stripped
        if len(candidate) > 52:
            candidate = candidate[:49].rstrip() + "..."
        return candidate[:1].upper() + candidate[1:] if candidate else dtype

    @staticmethod
    def _sanitize_node_label(raw: str, max_len: int = 42) -> str:
        text = re.sub(r"\s+", " ", (raw or "").strip())
        # Strip matched outer wrappers repeatedly
        for open_c, close_c in (("[", "]"), ("(", ")"), ('"', '"'), ("'", "'"), ("**", "**"), ("`", "`")):
            if text.startswith(open_c) and text.endswith(close_c) and len(text) > len(open_c) + len(close_c):
                text = text[len(open_c) : len(text) - len(close_c)].strip()
        # Strip stray unmatched leading/trailing brackets, quotes, and punctuation
        text = text.strip(" \t\r\n[]()\"'`.,;:-–—")
        # Remove unbalanced trailing/leading bracket if its partner is missing
        if text.count("[") != text.count("]"):
            text = text.replace("[", "").replace("]", "").strip()
        if text.count("(") != text.count(")"):
            text = text.replace("(", "").replace(")", "").strip()
        if text.count('"') % 2 != 0:
            text = text.replace('"', "").strip()
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > max_len:
            cut = text[: max_len - 1].rsplit(" ", 1)[0].strip()
            text = (cut if len(cut) >= 12 else text[: max_len - 1].strip()) + "…"
        return text

    @staticmethod
    def _infer_zone(label: str) -> str:
        low = label.lower()
        if any(k in low for k in ("user", "client", "input", "request", "ingest", "application")):
            return "Input"
        if any(k in low for k in ("preprocess", "sanitiz", "clean", "feature", "token", "extract")):
            return "Preprocessing"
        if any(k in low for k in ("retriev", "vector", "rag", "knowledge", "search", "index", "database", "db")):
            return "Retrieval"
        if any(k in low for k in ("model", "agent", "llm", "engine", "train", "infer", "classifier", "neural")):
            return "Model"
        if any(k in low for k in ("guardrail", "safety", "policy", "threshold", "eval", "gate", "filter", "verif", "check")):
            return "Guardrails"
        if any(k in low for k in ("output", "format", "response", "deploy", "publish", "result", "enroll")):
            return "Output"
        if any(k in low for k in ("monitor", "log", "telemetry", "feedback", "audit", "observ")):
            return "Monitoring"
        return ""

    def _extract_structured_list_items(self, raw_prompt: str, *, deduplicate: bool = True) -> list[str]:
        """Extract explicit node titles from numbered or bulleted lists without splitting descriptions."""
        if not raw_prompt:
            return []
        items: list[str] = []
        seen: set[str] = set()
        list_re = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.+)$")

        for raw_ln in raw_prompt.splitlines():
            m = list_re.match(raw_ln)
            if not m:
                continue
            body = m.group(1).strip()
            # Prefer explicit bracketed/bold/quoted title before separator: [Title] - description
            explicit = re.match(
                r"^(?:\[([^\]]+)\]|\"([^\"]+)\"|\*\*([^*]+)\*\*)\s*(?:[-–—:]\s*.*)?$",
                body,
            )
            if explicit:
                title = next(g for g in explicit.groups() if g is not None)
            else:
                # Split on dash/colon separator only to discard the trailing description
                parts = re.split(r"\s+(?:[-–—])\s+|:\s+", body, maxsplit=1)
                title = parts[0]

            cleaned = self._sanitize_node_label(title)
            if not cleaned:
                continue
            norm = cleaned.lower()
            if norm in {"diagram", "workflow", "pipeline", "system", "architecture", "project"}:
                continue
            if not deduplicate or norm not in seen:
                seen.add(norm)
                items.append(self._title_case(cleaned))
        return items[:12]

    @staticmethod
    def _filter_instructional_prose(text: str) -> str:
        """Strip instructional meta-sentences and extract explicit component clauses."""
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
        kept: list[str] = []
        for sent in sentences:
            low = sent.lower()
            # Discard sentences that only explain what to illustrate (e.g. "Illustrate how these services interact...")
            if re.match(r"^(?:illustrate|explain|describe)\s+(?:how|what|why|the)\b", low):
                continue
            # If sentence has an explicit component list after ":" (e.g. "Show the main components: A, B, C.")
            colon_m = re.search(
                r"\b(?:components|services|entities|nodes|stages|steps|modules|layers|actors|classes)\s*:\s*(.+)$",
                sent,
                flags=re.IGNORECASE,
            )
            if colon_m:
                kept.append(colon_m.group(1).strip(" ."))
                continue
            # Discard pure lead-in sentence like "Create a clean system design architecture diagram for Airbnb."
            if re.match(r"^(?:please\s+)?(?:create|generate|build|draw|design|make)\b", low) and not re.search(
                r"\b(?:showing|covering|including|containing|featuring|with|from)\b", low
            ):
                continue
            kept.append(sent.rstrip("."))
        return ", ".join(kept) if kept else text

    def _clean_phrase_items(self, prompt: str, raw_prompt: str = "", *, deduplicate: bool = True) -> list[str]:
        filtered_raw = strip_meta_and_style_sections(raw_prompt or prompt)
        structured = self._extract_structured_list_items(filtered_raw, deduplicate=deduplicate)
        if len(structured) >= 2:
            return structured

        base_text = re.sub(r"\s+", " ", filtered_raw).strip() if filtered_raw else prompt.strip()
        text = self._filter_instructional_prose(base_text)
        # Look for anchor phrases like "showing ...", "with ...", "covering ...", "from ... to ..."
        anchor = re.search(
            r"\b(?:showing|covering|including|containing|featuring|with|stages|steps|components|entities|layers|from)\b\s+(.+)$",
            text,
            flags=re.IGNORECASE,
        )
        body = anchor.group(1) if anchor else text

        # Handle "from X ... to Y" gracefully
        body = re.sub(r"\b(?:to\s+final|to\s+the|to)\b", ",", body, flags=re.IGNORECASE)
        body = re.sub(r"\s*(?:->|=>|→|;|\|)\s*", ",", body)
        body = re.sub(r"(?:^|\s)\d+[.)]\s*", ",", body)
        body = re.sub(r"\s+(?:and\s+then|then|followed\s+by|and)\s+", ",", body, flags=re.IGNORECASE)

        raw_items = [x.strip(" .:-") for x in body.split(",")]
        items: list[str] = []
        seen: set[str] = set()
        for raw in raw_items:
            cleaned = raw
            for pat in _LEADIN_PATTERNS:
                cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r"^(?:a|an|the|final|initial)\s+", "", cleaned, flags=re.IGNORECASE).strip()
            cleaned = self._sanitize_node_label(cleaned)
            if not cleaned or _INSTRUCTIONAL_CLAUSE_RE.search(cleaned):
                continue
            words = cleaned.split()
            if not words:
                continue
            if len(words) > 7:
                cleaned = " ".join(words[:5])
            norm = cleaned.lower()
            if norm in {"diagram", "workflow", "pipeline", "system", "architecture", "project"}:
                continue
            if not deduplicate or norm not in seen:
                seen.add(norm)
                items.append(self._title_case(cleaned))
        return items[:12]

    def _classify_node(self, label: str, dtype: str, *, explicit_decision: bool = False) -> tuple[str, str]:
        low = label.lower().strip()
        # Strict decision classification: only explicit 'Decision:' prefix or trailing '?'
        if explicit_decision or label.strip().endswith("?"):
            return "diamond", "decision"
        if any(k in low for k in _QUEUE_KEYWORDS):
            return "queue", "process"
        if any(k in low for k in _DATA_KEYWORDS):
            return "cylinder", "data"
        if any(k in low for k in _ACTOR_KEYWORDS):
            return "round", "actor"
        if low in {"start", "end", "complete", "finish", "done"} or low.startswith(("start ", "end ")):
            return "round", "terminal"
        return "rect", "process"

    def _extract_arrow_graph(self, raw_prompt: str, dtype: str) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        """Parse arrow (->) chains with comma-separated fan-out/fan-in groups, ; branches, and loopback directives."""
        filtered = strip_meta_and_style_sections(raw_prompt)
        normalized = re.sub(r"\s*\n+\s*", " ", filtered).strip()
        chains = [c.strip() for c in normalized.split(";") if c.strip()]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        nodes_by_norm: dict[str, DiagramNode] = {}
        edges: list[DiagramEdge] = []
        seen_edges: set[tuple[str, str]] = set()
        decision_stack: list[DiagramNode] = []

        def add_edge(
            src: str,
            dst: str,
            label: str = "",
            style: str = "solid",
            btype: str = "",
            *,
            is_loopback: bool = False,
        ) -> None:
            if src == dst or (src, dst) in seen_edges:
                return
            seen_edges.add((src, dst))
            meta: dict[str, object] = {}
            if btype:
                meta["branch_type"] = btype
            if is_loopback:
                meta["is_loopback"] = True
            edges.append(DiagramEdge(source=src, target=dst, label=label, style=style, metadata=meta))

        def pick_branch_owner(branch_lbl: str, raw_prefix: str) -> DiagramNode | None:
            if not decision_stack:
                return None
            if "first" in raw_prefix.lower():
                return decision_stack[0]
            # Walk from most recent decision diamond up the stack to find one without this branch label yet
            for cand in reversed(decision_stack):
                existing_lbls = {e.label.lower() for e in edges if e.source == cand.id}
                if branch_lbl.lower() not in existing_lbls:
                    return cand
            return decision_stack[-1]

        for chain_idx, chain in enumerate(chains):
            tokens = [t.strip() for t in re.split(r"\s*(?:->|=>|→)\s*", chain) if t.strip()]
            if not tokens:
                continue

            prev_nodes: list[DiagramNode] = []
            # If a secondary branch (after ;) starts with a branch prefix, attach from owning decision diamond
            if chain_idx > 0 and decision_stack:
                first_bm = re.match(
                    r"^((?:first\s+|second\s+)?(?:no|fail|else|if\s+no|yes|pass|if\s+yes))\s*:",
                    tokens[0],
                    flags=re.IGNORECASE,
                )
                if first_bm:
                    kw_low = first_bm.group(1).lower()
                    target_lbl = "Yes" if any(y in kw_low for y in ("yes", "pass")) else "No"
                    owner = pick_branch_owner(target_lbl, kw_low)
                    if owner is not None:
                        prev_nodes = [owner]

            for tok in tokens:
                inc_label, inc_style, inc_btype = "", "solid", ""
                branch_m = re.match(
                    r"^((?:first\s+|second\s+)?(?:yes|pass|if\s+yes|no|fail|if\s+no|else))\s*:\s*(.+)$",
                    tok,
                    flags=re.IGNORECASE,
                )
                if branch_m:
                    kw = branch_m.group(1).lower()
                    tok = branch_m.group(2).strip()
                    if any(y in kw for y in ("yes", "pass")):
                        inc_label, inc_style, inc_btype = "Yes", "solid", "pass"
                    else:
                        inc_label, inc_style, inc_btype = "No", "dashed", "fail"

                loop_m = re.match(
                    r"^(?:loop\s*back\s+to|return\s+to|go\s+back\s+to|feedback\s+to)\s+(.+)$",
                    tok,
                    flags=re.IGNORECASE,
                )
                if loop_m:
                    target_name = self._sanitize_node_label(loop_m.group(1)).lower()
                    target_node = nodes_by_norm.get(target_name) or next(
                        (n for k, n in nodes_by_norm.items() if target_name in k or k in target_name),
                        None,
                    )
                    if target_node is not None:
                        loop_lbl = inc_label or "Loop Back"
                        for pn in prev_nodes:
                            add_edge(
                                pn.id,
                                target_node.id,
                                label=loop_lbl,
                                style="dashed",
                                btype="feedback",
                                is_loopback=True,
                            )
                    prev_nodes = []
                    continue

                # Split comma-separated parallel nodes in this stage
                raw_group = [x.strip() for x in re.split(r"\s*,\s*|\s+and\s+", tok) if x.strip()]
                stage_nodes: list[DiagramNode] = []
                for item_raw in raw_group:
                    item_clean = re.sub(r"^(?:and|or)\s+", "", item_raw.strip(), flags=re.IGNORECASE).strip()
                    explicit_dec = False
                    dec_m = re.match(r"^decision\s*:\s*(.+)$", item_clean, flags=re.IGNORECASE)
                    if dec_m:
                        explicit_dec = True
                        item_clean = dec_m.group(1).strip()

                    cleaned = self._sanitize_node_label(item_clean)
                    if not cleaned or _INSTRUCTIONAL_CLAUSE_RE.search(cleaned):
                        continue
                    label = self._title_case(cleaned)
                    norm = label.lower()
                    if norm in nodes_by_norm:
                        node = nodes_by_norm[norm]
                    else:
                        shape, role = self._classify_node(label, dtype, explicit_decision=explicit_dec)
                        nid = self._unique_id(label, used_ids)
                        node = DiagramNode(id=nid, label=label, shape=shape, role=role, group=self._infer_zone(label))
                        nodes.append(node)
                        nodes_by_norm[norm] = node
                    if node.role == "decision" and (not decision_stack or decision_stack[-1].id != node.id):
                        decision_stack.append(node)
                    stage_nodes.append(node)

                for pn in prev_nodes:
                    for sn in stage_nodes:
                        lbl = inc_label
                        if not lbl and dtype in {
                            "System Architecture Diagram",
                            "Database Architecture",
                            "Network Architecture Diagram",
                            "Data Flow Diagram",
                        }:
                            lbl = self._infer_arch_edge_label(pn.label, sn.label)
                        add_edge(pn.id, sn.id, label=lbl, style=inc_style, btype=inc_btype)

                if stage_nodes:
                    prev_nodes = stage_nodes

        return nodes, edges
    @staticmethod
    def _title_case(text: str) -> str:
        acronyms = {"AI", "ML", "DL", "API", "DB", "SQL", "LLM", "CNN", "RNN", "LSTM", "RAG", "UI", "UX", "ID", "PK", "FK", "VPC", "DNS", "CDN", "HTTP", "HTTPS", "ETL", "QA", "SDLC", "CI/CD", "PDF", "CSV", "NLP", "ReLU", "GPU"}
        acr_map = {a.lower(): a for a in acronyms}
        words = []
        for w in text.split():
            lw = w.lower()
            if lw in acr_map:
                words.append(acr_map[lw])
            elif w.isupper() and len(w) <= 5:
                words.append(w)
            else:
                words.append(w[:1].upper() + w[1:])
        return " ".join(words)

    def _unique_id(self, label: str, used: set[str], prefix: str = "N") -> str:
        base = sanitize_id(label, prefix=prefix)
        candidate = base
        idx = 2
        while candidate in used:
            candidate = f"{base}_{idx}"
            idx += 1
        used.add(candidate)
        return candidate

    def _extract_sequential_flow(self, analysis: PromptAnalysis, dtype: str) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt, analysis.raw_prompt)
        if len(items) < 3:
            items = self._default_items_for_type(dtype, analysis.cleaned_prompt)

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        edges: list[DiagramEdge] = []

        # Add Start node for Flowcharts if not already explicit
        if dtype == "Flowchart" and not any(w in items[0].lower() for w in ("start", "begin", "submit", "application", "input")):
            start_id = self._unique_id("Start", used_ids)
            nodes.append(DiagramNode(id=start_id, label="Start", shape="round", role="terminal", group="Input"))

        for idx, item in enumerate(items):
            lower = item.lower()
            is_first = idx == 0 and not nodes
            is_last = idx == len(items) - 1
            if item.strip().endswith("?") or lower.startswith("decision") or "eligibility check" in lower:
                shape, role = "diamond", "decision"
            elif dtype == "Machine Learning Pipeline" and any(k in lower for k in ("threshold", "gate", "decision")):
                shape, role = "diamond", "decision"
            elif any(k in lower for k in _DATA_KEYWORDS):
                shape, role = "cylinder", "data"
            elif is_first or is_last or any(k in lower for k in ("start", "end", "complete", "deployment", "publish", "enrollment")):
                shape, role = "round", "terminal"
            else:
                shape, role = "rect", "process"

            nid = self._unique_id(item, used_ids)
            nodes.append(DiagramNode(id=nid, label=item, shape=shape, role=role, group=self._infer_zone(item)))

        if dtype == "Flowchart" and nodes[-1].role != "terminal":
            end_id = self._unique_id("Complete", used_ids)
            nodes.append(DiagramNode(id=end_id, label="Complete", shape="round", role="terminal", group="Output"))

        # Connect sequential flow and add decision branches where diamonds exist
        for i in range(len(nodes) - 1):
            curr = nodes[i]
            nxt = nodes[i + 1]
            if curr.role == "decision":
                pass_label = "Meets Threshold" if "threshold" in curr.label.lower() or "eval" in curr.label.lower() else "Yes / Pass"
                edges.append(DiagramEdge(source=curr.id, target=nxt.id, label=pass_label, style="solid"))
                if "admission" in analysis.cleaned_prompt.lower() or "eligib" in curr.label.lower():
                    reject_id = self._unique_id(f"Reject_{curr.id}", used_ids)
                    nodes.append(DiagramNode(id=reject_id, label="Notify Rejection", shape="round", role="terminal", group="Output"))
                    edges.append(DiagramEdge(source=curr.id, target=reject_id, label="No", style="dashed"))
                elif i > 0:
                    edges.append(
                        DiagramEdge(
                            source=curr.id,
                            target=nodes[i - 1].id,
                            label="No / Retry",
                            style="dashed",
                            metadata={"branch_type": "feedback"},
                        )
                    )
            else:
                edges.append(DiagramEdge(source=curr.id, target=nxt.id, label="", style="solid"))

        # Add feedback loop for ML / Research / SDLC
        if dtype == "Machine Learning Pipeline" and len(nodes) >= 4:
            eval_node = next((n for n in nodes if "eval" in n.label.lower() or "test" in n.label.lower() or "monitor" in n.label.lower()), None)
            train_node = next((n for n in nodes if "train" in n.label.lower() or "model" in n.label.lower() or "feature" in n.label.lower()), None)
            if eval_node and train_node and eval_node.id != train_node.id:
                edges.append(
                    DiagramEdge(
                        source=eval_node.id,
                        target=train_node.id,
                        label="Tune / Retrain",
                        style="dashed",
                        metadata={"branch_type": "feedback"},
                    )
                )
        elif dtype == "Research Methodology Diagram" and len(nodes) >= 4:
            edges.append(
                DiagramEdge(
                    source=nodes[-1].id,
                    target=nodes[1].id,
                    label="Refine Hypothesis",
                    style="dashed",
                    metadata={"branch_type": "feedback"},
                )
            )
        elif dtype == "Software Development Lifecycle Diagram" and len(nodes) >= 4:
            edges.append(
                DiagramEdge(
                    source=nodes[-1].id,
                    target=nodes[0].id,
                    label="Next Iteration",
                    style="dashed",
                    metadata={"branch_type": "feedback"},
                )
            )

        return nodes, edges

    def _extract_er_diagram(self, analysis: PromptAnalysis) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        raw_text = analysis.raw_prompt or analysis.cleaned_prompt
        # Parse explicit Entity (attr1, attr2, ...) syntax first so attributes are never promoted to tables
        paren_matches = list(re.finditer(r"([A-Za-z][A-Za-z0-9 _-]{1,36}?)\s*\(([^)]+)\)", raw_text))
        parsed_entities: list[tuple[str, list[str]]] = []
        seen_ent: set[str] = set()
        for m in paren_matches:
            raw_name = m.group(1).strip()
            for pat in _LEADIN_PATTERNS:
                raw_name = re.sub(pat, "", raw_name, flags=re.IGNORECASE).strip()
            raw_name = re.sub(r"^(?:.*?:)\s*", "", raw_name).strip()
            raw_name = self._sanitize_node_label(raw_name)
            if not raw_name:
                continue
            ent_label = self._title_case(raw_name)
            norm = ent_label.lower()
            if norm in seen_ent:
                continue
            seen_ent.add(norm)
            raw_attrs = [a.strip() for a in m.group(2).split(",") if a.strip()]
            parsed_entities.append((ent_label, raw_attrs))

        if len(parsed_entities) >= 2:
            entities = [ent for ent, _ in parsed_entities]
            explicit_attrs_map = dict(parsed_entities)
        else:
            items = self._clean_phrase_items(analysis.cleaned_prompt, analysis.raw_prompt)
            entities = [item for item in items if len(item.split()) <= 3] or items
            if len(entities) < 2:
                entities = ["Entity A", "Entity B", "Relationship Record"]
            explicit_attrs_map = {}

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        entity_slugs = {ent.lower().replace(" ", "_") for ent in entities}

        for ent in entities:
            nid = self._unique_id(ent, used_ids, prefix="E")
            if ent in explicit_attrs_map:
                attrs = self._normalize_explicit_er_attributes(ent, explicit_attrs_map[ent], entity_slugs)
            else:
                attrs = self._infer_er_attributes(ent)
            nodes.append(
                DiagramNode(
                    id=nid,
                    label=ent,
                    shape="er_entity",
                    role="data",
                    attributes=attrs,
                )
            )

        edges: list[DiagramEdge] = []
        seen_edges: set[tuple[str, str]] = set()

        def add_er_edge(src_id: str, dst_id: str, rel_label: str) -> None:
            if src_id == dst_id or (src_id, dst_id) in seen_edges or (dst_id, src_id) in seen_edges:
                return
            seen_edges.add((src_id, dst_id))
            edges.append(DiagramEdge(source=src_id, target=dst_id, label=rel_label, style="solid"))

        # Infer FK-based relationships when explicit FK columns match PK columns or entity stems
        pk_to_node: dict[str, DiagramNode] = {}
        for node in nodes:
            for attr in node.attributes:
                low_attr = attr.lower()
                if low_attr.startswith("pk "):
                    pk_to_node[low_attr[3:].strip()] = node

        for node in nodes:
            for attr in node.attributes:
                low_attr = attr.lower()
                if not low_attr.startswith("fk "):
                    continue
                col = low_attr[3:].strip()
                if col in pk_to_node and pk_to_node[col].id != node.id:
                    target = pk_to_node[col]
                    add_er_edge(target.id, node.id, self._infer_er_relation(target.label, node.label))
                    continue
                stem = col[:-3] if col.endswith("_id") else col
                for target in nodes:
                    if target.id == node.id:
                        continue
                    t_low = target.label.lower().replace(" ", "_")
                    if stem == t_low or t_low.startswith(stem) or stem.startswith(t_low[:4]) or (stem == "dept" and "department" in t_low):
                        add_er_edge(target.id, node.id, self._infer_er_relation(target.label, node.label))

        if not edges:
            junction_keywords = ("enrollment", "registration", "order", "appointment", "booking", "transaction", "assignment")
            junctions = [n for n in nodes if any(jk in n.label.lower() for jk in junction_keywords)]
            principals = [n for n in nodes if n not in junctions]
            if junctions and len(principals) >= 2:
                j = junctions[0]
                for p in principals:
                    add_er_edge(p.id, j.id, self._infer_er_relation(p.label, j.label))
            else:
                for i in range(len(nodes) - 1):
                    add_er_edge(nodes[i].id, nodes[i + 1].id, self._infer_er_relation(nodes[i].label, nodes[i + 1].label))

        return nodes, edges

    @staticmethod
    def _normalize_explicit_er_attributes(entity: str, raw_attrs: list[str], all_slugs: set[str]) -> list[str]:
        slug = sanitize_id(entity).lower()
        out: list[str] = []
        has_pk = False
        for idx, raw in enumerate(raw_attrs):
            clean = re.sub(r"^(?:PK/FK|PK|FK)\s+", "", raw.strip(), flags=re.IGNORECASE).strip()
            low = clean.lower()
            if not low:
                continue
            is_own_pk = low in {f"{slug}_id", f"{slug[:4]}_id", "id"} or (idx == 0 and low.endswith("_id") and not any(s != slug and low.startswith(s[:4]) for s in all_slugs))
            if is_own_pk and not has_pk:
                out.append(f"PK {clean}")
                has_pk = True
            elif low.endswith("_id"):
                out.append(f"FK {clean}")
            else:
                out.append(clean)
        return out or [f"PK {slug}_id", "name"]

    def _infer_er_attributes(self, entity: str) -> list[str]:
        low = entity.lower()
        for key, attrs in _ER_ATTRIBUTE_CATALOG.items():
            if key in low:
                return list(attrs)
        slug = sanitize_id(entity).lower()
        return [f"PK {slug}_id", "name", "created_at", "status"]

    @staticmethod
    def _infer_er_relation(src: str, dst: str) -> str:
        s, d = src.lower(), dst.lower()
        if "student" in s and "enroll" in d:
            return "1:N enrolls"
        if "course" in s and "enroll" in d:
            return "1:N includes"
        if "faculty" in s and ("course" in d or "enroll" in d):
            return "1:N teaches"
        if "doctor" in s and "appoint" in d:
            return "1:N conducts"
        if "patient" in s and "appoint" in d:
            return "1:N books"
        if "user" in s and "order" in d:
            return "1:N places"
        return "1:N links"

    def _extract_uml_class(self, analysis: PromptAnalysis) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt)
        if len(items) < 2:
            items = ["BaseModel", "ServiceController", "DataRepository", "ClientView"]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        for item in items:
            nid = self._unique_id(item, used_ids, prefix="C")
            attrs, methods = self._infer_uml_members(item)
            nodes.append(
                DiagramNode(
                    id=nid,
                    label=item.replace(" ", ""),
                    shape="class_box",
                    role="process",
                    attributes=attrs,
                    methods=methods,
                )
            )

        edges: list[DiagramEdge] = []
        for i in range(len(nodes) - 1):
            style = "inheritance" if "base" in nodes[i].label.lower() or "abstract" in nodes[i].label.lower() else "solid"
            label = "extends" if style == "inheritance" else "uses"
            edges.append(DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label=label, style=style))
        return nodes, edges

    @staticmethod
    def _infer_uml_members(name: str) -> tuple[list[str], list[str]]:
        low = name.lower()
        for key, (attrs, methods) in _UML_CATALOG.items():
            if key in low:
                return list(attrs), list(methods)
        slug = sanitize_id(name).lower()
        return [f"-{slug}Id: str", "-status: str"], [f"+get{sanitize_id(name)}()", "+validate()"]

    def _extract_sequence(self, analysis: PromptAnalysis) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt)
        participants = [it for it in items if len(it.split()) <= 3][:6]
        if len(participants) < 2:
            participants = ["Client", "API Gateway", "Auth Service", "Database"]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        for p in participants:
            nid = self._unique_id(p, used_ids, prefix="P")
            role = "actor" if any(k in p.lower() for k in _ACTOR_KEYWORDS) else ("data" if any(k in p.lower() for k in _DATA_KEYWORDS) else "process")
            shape = "actor" if role == "actor" else ("cylinder" if role == "data" else "rect")
            nodes.append(DiagramNode(id=nid, label=p, shape=shape, role=role))

        edges: list[DiagramEdge] = []
        for i in range(len(nodes) - 1):
            edges.append(DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label=f"{i + 1}. Request", style="solid"))
        for i in range(len(nodes) - 1, 0, -1):
            step = len(edges) + 1
            edges.append(DiagramEdge(source=nodes[i].id, target=nodes[i - 1].id, label=f"{step}. Response", style="dashed"))
        return nodes, edges

    def _extract_use_case(self, analysis: PromptAnalysis) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt)
        actors = [it for it in items if any(k in it.lower() for k in _ACTOR_KEYWORDS)]
        cases = [it for it in items if it not in actors]
        if not actors:
            actors = ["Primary User", "Administrator"]
        if not cases:
            cases = ["Authenticate", "Create Record", "Review Status", "Export Report"]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        actor_nodes: list[DiagramNode] = []
        case_nodes: list[DiagramNode] = []

        for a in actors:
            nid = self._unique_id(a, used_ids, prefix="A")
            n = DiagramNode(id=nid, label=a, shape="actor", role="actor")
            nodes.append(n)
            actor_nodes.append(n)
        for c in cases:
            nid = self._unique_id(c, used_ids, prefix="UC")
            n = DiagramNode(id=nid, label=c, shape="round", role="process")
            nodes.append(n)
            case_nodes.append(n)

        edges: list[DiagramEdge] = []
        for idx, c in enumerate(case_nodes):
            actor = actor_nodes[idx % len(actor_nodes)]
            edges.append(DiagramEdge(source=actor.id, target=c.id, label="performs", style="solid"))
        return nodes, edges

    def _extract_neural_network(self, analysis: PromptAnalysis) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        raw = strip_meta_and_style_sections(analysis.raw_prompt or analysis.cleaned_prompt)
        lower = analysis.cleaned_prompt.lower()

        if any(sym in raw for sym in ("->", "=>", "→")):
            normalized = re.sub(r"\s*\n+\s*", " ", raw).strip()
            chains = [c.strip() for c in normalized.split(";") if c.strip()]
            main_tokens = [t.strip() for t in re.split(r"\s*(?:->|=>|→)\s*", chains[0]) if t.strip()]
            items: list[str] = []
            for tok in main_tokens:
                cleaned = self._sanitize_node_label(tok)
                for pat in _LEADIN_PATTERNS:
                    cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
                cleaned = self._sanitize_node_label(cleaned)
                if cleaned and not any(k in cleaned.lower() for k in ("skip connection", "residual connection")):
                    items.append(self._title_case(cleaned))

            if len(items) >= 2:
                used_ids: set[str] = set()
                nodes: list[DiagramNode] = []
                occurrences: dict[str, list[tuple[int, DiagramNode]]] = {}
                for idx, item in enumerate(items):
                    nid = self._unique_id(item, used_ids, prefix="L")
                    role = "terminal" if idx in (0, len(items) - 1) else "layer"
                    node = DiagramNode(id=nid, label=item, shape="layer", role=role)
                    nodes.append(node)
                    occurrences.setdefault(item.lower(), []).append((idx, node))

                edges: list[DiagramEdge] = [
                    DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label="tensor", style="solid")
                    for i in range(len(nodes) - 1)
                ]
                used_skip_targets: set[str] = set()

                def _resolve_nn_node(lbl: str, min_idx: int = -1, prefer_unused_skip: bool = False) -> tuple[int, DiagramNode | None]:
                    cands = occurrences.get(lbl.lower(), [])
                    if not cands:
                        for k, v in occurrences.items():
                            if lbl.lower() in k or k in lbl.lower():
                                cands = v
                                break
                    if not cands:
                        return -1, None
                    filtered_cands = [(i, n) for i, n in cands if i > min_idx] or cands
                    if prefer_unused_skip:
                        for i, n in filtered_cands:
                            if n.id not in used_skip_targets:
                                return i, n
                    return filtered_cands[0]

                for skip_chain in chains[1:]:
                    skip_toks = [t.strip() for t in re.split(r"\s*(?:->|=>|→)\s*", skip_chain) if t.strip()]
                    for j in range(len(skip_toks) - 1):
                        s_lbl = self._title_case(self._sanitize_node_label(skip_toks[j]))
                        d_lbl = self._title_case(self._sanitize_node_label(skip_toks[j + 1]))
                        s_idx, s_node = _resolve_nn_node(s_lbl)
                        _, d_node = _resolve_nn_node(d_lbl, min_idx=s_idx, prefer_unused_skip=True)
                        if s_node and d_node and s_node.id != d_node.id:
                            used_skip_targets.add(d_node.id)
                            edges.append(
                                DiagramEdge(
                                    source=s_node.id,
                                    target=d_node.id,
                                    label="Residual Skip",
                                    style="dashed",
                                    metadata={"connection_type": "skip"},
                                )
                            )
                return nodes, edges

        raw_items = self._clean_phrase_items(analysis.cleaned_prompt, analysis.raw_prompt, deduplicate=False)
        items = [it for it in raw_items if not any(k in it.lower() for k in ("skip connection", "residual connection"))]
        if len(items) < 3:
            if "cnn" in lower or "image" in lower or "vision" in lower:
                items = ["Input Image", "Conv2D + BatchNorm", "ReLU Activation", "MaxPool2D", "Global Avg Pool", "Dense + Dropout", "Softmax Output"]
            elif "transformer" in lower or "llm" in lower or "attention" in lower:
                items = ["Token Input", "Positional Embedding", "Multi-Head Self-Attention", "Add & Norm", "Feed Forward Network", "Add & Norm (Output)"]
            else:
                items = ["Input Tensor", "Embedding Layer", "Hidden Dense Layer", "ReLU Activation", "Dropout Regularization", "Output Layer"]

        used_ids = set()
        nodes = []
        for idx, item in enumerate(items):
            nid = self._unique_id(item, used_ids, prefix="L")
            role = "terminal" if idx in (0, len(items) - 1) else "layer"
            nodes.append(DiagramNode(id=nid, label=item, shape="layer", role=role))
        edges = [DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label="tensor", style="solid") for i in range(len(nodes) - 1)]

        # Add residual skip connections for Transformer / ResNet prompts
        if "residual" in lower or "skip" in lower:
            for idx, n in enumerate(nodes):
                if ("norm" in n.label.lower() or "add" in n.label.lower()) and idx >= 2:
                    edges.append(
                        DiagramEdge(
                            source=nodes[idx - 2].id,
                            target=n.id,
                            label="Residual Skip",
                            style="dashed",
                            metadata={"connection_type": "skip"},
                        )
                    )
        return nodes, edges

    def _extract_architecture(self, analysis: PromptAnalysis, dtype: str) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt, analysis.raw_prompt)
        if len(items) < 3:
            items = self._default_items_for_type(dtype, analysis.cleaned_prompt)

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        client_nodes: list[DiagramNode] = []
        gateway_nodes: list[DiagramNode] = []
        service_nodes: list[DiagramNode] = []
        cache_nodes: list[DiagramNode] = []
        queue_nodes: list[DiagramNode] = []
        db_nodes: list[DiagramNode] = []

        for item in items:
            low = item.lower()
            is_gateway = any(k in low for k in ("gateway", "router", "balancer", "firewall", "proxy", "ingress"))
            is_queue = any(k in low for k in _QUEUE_KEYWORDS)
            is_cache = any(k in low for k in ("cache", "redis", "memcached"))
            is_data = any(k in low for k in _DATA_KEYWORDS)
            is_actor = any(k in low for k in _ACTOR_KEYWORDS)

            if is_queue:
                shape, role, tier = "queue", "process", "Queue"
            elif is_cache:
                shape, role, tier = "cylinder", "data", "Cache"
            elif is_data:
                shape, role, tier = "cylinder", "data", "Database"
            elif is_actor:
                shape, role, tier = "round", "actor", "Client"
            elif is_gateway:
                shape, role, tier = "rect", "process", "Gateway"
            elif any(k in low for k in ("threshold", "gate")):
                shape, role, tier = "diamond", "decision", "Services"
            else:
                shape, role, tier = "rect", "process", "Services"

            nid = self._unique_id(item, used_ids)
            node = DiagramNode(id=nid, label=item, shape=shape, role=role, group=self._infer_zone(item) or tier)
            nodes.append(node)
            if tier == "Client":
                client_nodes.append(node)
            elif tier == "Gateway":
                gateway_nodes.append(node)
            elif tier == "Cache":
                cache_nodes.append(node)
            elif tier == "Queue":
                queue_nodes.append(node)
            elif tier == "Database":
                db_nodes.append(node)
            else:
                service_nodes.append(node)

        edges: list[DiagramEdge] = []
        seen_edges: set[tuple[str, str]] = set()

        def add_arch_edge(src: str, dst: str, label: str, style: str = "solid") -> None:
            if src == dst or (src, dst) in seen_edges:
                return
            seen_edges.add((src, dst))
            edges.append(DiagramEdge(source=src, target=dst, label=label, style=style))

        # Tiered parallel fan-out topology when Gateway + multiple Services exist
        if gateway_nodes and len(service_nodes) >= 2:
            gw = gateway_nodes[0]
            for cl in client_nodes:
                add_arch_edge(cl.id, gw.id, "HTTP / REST", "solid")

            consumer_keywords = ("notif", "receipt", "audit", "analytics", "email", "sms")
            queue_consumers = [s for s in service_nodes if any(k in s.label.lower() for k in consumer_keywords)] if queue_nodes else []
            gw_services = [s for s in service_nodes if s not in queue_consumers] or service_nodes

            for svc in gw_services:
                add_arch_edge(gw.id, svc.id, self._infer_arch_edge_label(gw.label, svc.label), "solid")

            for cn in cache_nodes:
                cache_svcs = [s for s in gw_services if any(k in s.label.lower() for k in ("ride", "match", "cart", "search", "list", "catalog", "session", "auth", "presence"))]
                if not cache_svcs:
                    cache_svcs = gw_services[: min(2, len(gw_services))]
                for s in cache_svcs[:3]:
                    add_arch_edge(s.id, cn.id, "Cache", "bidirectional")

            for qn in queue_nodes:
                pub_svcs = [s for s in gw_services if any(k in s.label.lower() for k in ("pay", "order", "book", "trip", "checkout", "message"))]
                if not pub_svcs:
                    pub_svcs = gw_services[:1]
                for s in pub_svcs[:2]:
                    add_arch_edge(s.id, qn.id, "Event / Async", "dashed")
                for qc in queue_consumers:
                    add_arch_edge(qn.id, qc.id, "Notify", "solid")

            for dn in db_nodes:
                hub_svcs = [s for s in gw_services if any(k in s.label.lower() for k in ("ride", "match", "trip", "auth", "list", "search", "book", "order", "pay", "user", "message", "core"))]
                if not hub_svcs:
                    hub_svcs = gw_services[: min(2, len(gw_services))]
                lbl = "Query / Retrieve" if "vector" in dn.label.lower() else "Read / Write"
                for s in hub_svcs[:3]:
                    add_arch_edge(s.id, dn.id, lbl, "bidirectional")
        elif len(service_nodes) >= 2 and (db_nodes or cache_nodes or queue_nodes):
            compute_nodes = client_nodes + gateway_nodes + service_nodes
            for i in range(len(compute_nodes) - 1):
                lbl = self._infer_arch_edge_label(compute_nodes[i].label, compute_nodes[i + 1].label)
                add_arch_edge(compute_nodes[i].id, compute_nodes[i + 1].id, lbl, "solid")
            hub = compute_nodes[-1] if len(compute_nodes) == 2 else compute_nodes[min(len(compute_nodes) - 1, max(1, len(compute_nodes) // 2))]
            for cn in cache_nodes:
                add_arch_edge(hub.id, cn.id, "Cache", "bidirectional")
            for qn in queue_nodes:
                add_arch_edge(hub.id, qn.id, "Event / Async", "dashed")
            for dn in db_nodes:
                lbl = "Query / Retrieve" if "vector" in dn.label.lower() else "Read / Write"
                add_arch_edge(hub.id, dn.id, lbl, "bidirectional")
        else:
            for i in range(len(nodes) - 1):
                lbl = self._infer_arch_edge_label(nodes[i].label, nodes[i + 1].label)
                add_arch_edge(nodes[i].id, nodes[i + 1].id, lbl, "solid")

        return nodes, edges

    @staticmethod
    def _infer_arch_edge_label(src: str, dst: str) -> str:
        s, d = src.lower(), dst.lower()
        if "client" in s or "user" in s or "browser" in s or "app" in s:
            return "HTTP / REST"
        if "auth" in d:
            return "Auth"
        if "notif" in d:
            return "Notify"
        if "pay" in d:
            return "Process"
        if "gateway" in s or "balancer" in s:
            return "Route"
        if "llm" in d or "model" in d:
            return "Infer"
        if "db" in d or "database" in d or "store" in d or "cache" in d:
            return "Read / Write"
        return "HTTP / REST"

    @staticmethod
    def _default_items_for_type(dtype: str, prompt: str) -> list[str]:
        low = prompt.lower()
        if "admission" in low and "student" in low:
            return [
                "Online Application",
                "Document Verification",
                "Eligibility Check",
                "Entrance Test & Interview",
                "Fee Payment",
                "Final Enrollment",
            ]
        if "chatbot" in low or ("ai" in low and dtype == "System Architecture Diagram"):
            return [
                "User Web Client",
                "API Gateway",
                "Prompt Orchestrator",
                "Vector Knowledge Store",
                "Local LLM Engine",
                "Conversation History DB",
            ]
        if "deep learning" in low and dtype == "Research Methodology Diagram":
            return [
                "Literature Survey",
                "Problem Formulation",
                "Dataset Curation",
                "Deep Learning Model Design",
                "Training & Ablation Study",
                "Empirical Evaluation",
                "Validation & Publication",
            ]
        defaults: dict[str, list[str]] = {
            "Flowchart": ["Receive Input", "Validate Criteria", "Process Request", "Generate Output"],
            "System Architecture Diagram": ["Web Client", "API Gateway", "Application Service", "Cache", "Primary Database"],
            "Machine Learning Pipeline": ["Data Collection", "Preprocessing", "Feature Engineering", "Model Training", "Evaluation", "Model Deployment"],
            "Research Methodology Diagram": ["Literature Review", "Problem Formulation", "Dataset Preparation", "Proposed Method", "Experimental Evaluation", "Statistical Analysis"],
            "Software Development Lifecycle Diagram": ["Planning", "Requirements", "System Design", "Implementation", "Testing", "Deployment", "Maintenance"],
            "Database Architecture": ["Client Apps", "Connection Pool", "Primary DB", "Read Replica", "Redis Cache", "Analytics Warehouse"],
            "Network Architecture Diagram": ["External Traffic", "Edge Firewall", "Load Balancer", "App Subnet", "Private DB Subnet"],
            "Data Flow Diagram": ["External Source", "Ingestion Process", "Transform Engine", "Data Store", "Analytics Consumer"],
            "Block Diagram": ["Reference Input", "Controller Block", "Plant Subsystem", "Sensor Feedback"],
            "Process Flow Diagram": ["Input Intake", "Initial Processing", "Quality Gate", "Final Dispatch"],
        }
        return defaults.get(dtype, ["Input", "Process", "Validation", "Output"])
