"""Rule-based entity and relationship extraction from natural language prompts."""

from __future__ import annotations

import re

from database.models import DiagramEdge, DiagramNode
from services.prompt_parser import PromptAnalysis, strip_meta_and_style_sections
from utils.helpers import sanitize_id


_LEADIN_PATTERNS = [
    r"^(?:please\s+)?(?:create|generate|build|draw|design|make|show)\s+(?:a|an)?\s*",
    r"^(?:flowchart|flow chart|diagram|er diagram|erd|class diagram|sequence diagram|use case diagram|system architecture|architecture|research methodology(?: diagram)?|machine learning (?:workflow|pipeline)|ml (?:workflow|pipeline)|neural network(?: architecture)?|data flow diagram|database architecture|network architecture|block diagram|process flow(?: diagram)?|sdlc(?: diagram)?)\s*",
    r"^(?:for|of|showing|depicting|illustrating|representing|describing|with|covering|about)\s+",
    r"^(?:a|an|the)\s+",
]

_DECISION_KEYWORDS = ("check", "verify", "valid", "eligible", "eligibility", "approve", "approval", "decision", "test", "review", "pass", "authenticated", "if ")
_DATA_KEYWORDS = ("database", "db", "store", "storage", "cache", "redis", "vector", "table", "dataset", "warehouse", "lake", "repository", "index")
_ACTOR_KEYWORDS = ("user", "client", "student", "admin", "faculty", "customer", "doctor", "patient", "researcher", "developer", "browser")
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

        return nodes, edges, title

    def _derive_title(self, prompt: str, dtype: str) -> str:
        clean = prompt.strip()
        if not clean:
            return dtype
        # Take concise summary up to 60 chars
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

    def _extract_structured_list_items(self, raw_prompt: str) -> list[str]:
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
            if norm in {"diagram", "workflow", "pipeline", "system", "architecture", "project", "database"}:
                continue
            if norm not in seen:
                seen.add(norm)
                items.append(self._title_case(cleaned))
        return items[:12]

    def _clean_phrase_items(self, prompt: str, raw_prompt: str = "") -> list[str]:
        filtered_raw = strip_meta_and_style_sections(raw_prompt or prompt)
        structured = self._extract_structured_list_items(filtered_raw)
        if len(structured) >= 2:
            return structured

        text = re.sub(r"\s+", " ", filtered_raw).strip() if filtered_raw else prompt.strip()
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
            words = cleaned.split()
            if not words:
                continue
            if len(words) > 7:
                cleaned = " ".join(words[:5])
            norm = cleaned.lower()
            if norm in {"diagram", "workflow", "pipeline", "system", "architecture", "project", "database"}:
                continue
            if norm not in seen:
                seen.add(norm)
                items.append(self._title_case(cleaned))
        return items[:12]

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
            if any(k in lower for k in _DECISION_KEYWORDS) and dtype in {"Flowchart", "Process Flow Diagram", "Research Methodology Diagram"}:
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
        items = self._clean_phrase_items(analysis.cleaned_prompt)
        # Filter out generic words and keep entity nouns
        entities = [item for item in items if len(item.split()) <= 3]
        if len(entities) < 2:
            entities = ["Entity A", "Entity B", "Relationship Record"]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        for ent in entities:
            nid = self._unique_id(ent, used_ids, prefix="E")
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
        # Detect junction / associative entities (e.g., Enrollment, Order, Appointment, Registration)
        junction_keywords = ("enrollment", "registration", "order", "appointment", "booking", "transaction", "assignment")
        junctions = [n for n in nodes if any(jk in n.label.lower() for jk in junction_keywords)]
        principals = [n for n in nodes if n not in junctions]

        if junctions and len(principals) >= 2:
            j = junctions[0]
            for p in principals:
                rel_label = self._infer_er_relation(p.label, j.label)
                edges.append(DiagramEdge(source=p.id, target=j.id, label=rel_label, style="solid"))
            # Add extra FKs into junction attributes if missing
            existing_attrs = " ".join(j.attributes).lower()
            for p in principals:
                fk_name = f"FK {p.label.lower().replace(' ', '_')}_id"
                if p.label.lower().replace(" ", "_") + "_id" not in existing_attrs:
                    j.attributes.append(fk_name)
        else:
            for i in range(len(nodes) - 1):
                rel_label = self._infer_er_relation(nodes[i].label, nodes[i + 1].label)
                edges.append(DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label=rel_label, style="solid"))

        return nodes, edges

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
        items = self._clean_phrase_items(analysis.cleaned_prompt)
        lower = analysis.cleaned_prompt.lower()
        if len(items) < 3:
            if "cnn" in lower or "image" in lower or "vision" in lower:
                items = ["Input Image", "Conv2D + BatchNorm", "ReLU Activation", "MaxPool2D", "Global Avg Pool", "Dense + Dropout", "Softmax Output"]
            elif "transformer" in lower or "llm" in lower or "attention" in lower:
                items = ["Token Input", "Positional Embedding", "Multi-Head Attention", "Add & LayerNorm", "Feed Forward MLP", "Linear Projection", "Softmax Output"]
            else:
                items = ["Input Tensor", "Embedding Layer", "Hidden Dense Layer", "ReLU Activation", "Dropout Regularization", "Output Layer"]

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        for idx, item in enumerate(items):
            nid = self._unique_id(item, used_ids, prefix="L")
            role = "terminal" if idx in (0, len(items) - 1) else "layer"
            nodes.append(DiagramNode(id=nid, label=item, shape="layer", role=role))
        edges = [DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label="tensor", style="solid") for i in range(len(nodes) - 1)]
        return nodes, edges

    def _extract_architecture(self, analysis: PromptAnalysis, dtype: str) -> tuple[list[DiagramNode], list[DiagramEdge]]:
        items = self._clean_phrase_items(analysis.cleaned_prompt, analysis.raw_prompt)
        if len(items) < 3:
            items = self._default_items_for_type(dtype, analysis.cleaned_prompt)

        used_ids: set[str] = set()
        nodes: list[DiagramNode] = []
        for item in items:
            low = item.lower()
            if any(k in low for k in _DATA_KEYWORDS):
                shape, role = "cylinder", "data"
            elif any(k in low for k in _ACTOR_KEYWORDS):
                shape, role = "round", "actor"
            elif any(k in low for k in ("gateway", "router", "balancer", "firewall", "proxy", "threshold", "gate")):
                shape, role = "diamond", "decision"
            else:
                shape, role = "rect", "process"
            nid = self._unique_id(item, used_ids)
            nodes.append(DiagramNode(id=nid, label=item, shape=shape, role=role, group=self._infer_zone(item)))

        edges: list[DiagramEdge] = []
        # Connect processing spine + link data stores from orchestrator/service nodes
        data_nodes = [n for n in nodes if n.role == "data"]
        compute_nodes = [n for n in nodes if n.role != "data"]

        if len(compute_nodes) >= 2 and data_nodes:
            for i in range(len(compute_nodes) - 1):
                lbl = self._infer_arch_edge_label(compute_nodes[i].label, compute_nodes[i + 1].label)
                edges.append(DiagramEdge(source=compute_nodes[i].id, target=compute_nodes[i + 1].id, label=lbl, style="solid"))
            hub = compute_nodes[-1] if len(compute_nodes) == 2 else compute_nodes[min(len(compute_nodes) - 1, max(1, len(compute_nodes) // 2))]
            for dn in data_nodes:
                lbl = "Query / Retrieve" if "vector" in dn.label.lower() else "Read / Write"
                edges.append(DiagramEdge(source=hub.id, target=dn.id, label=lbl, style="bidirectional"))
        else:
            for i in range(len(nodes) - 1):
                lbl = self._infer_arch_edge_label(nodes[i].label, nodes[i + 1].label)
                edges.append(DiagramEdge(source=nodes[i].id, target=nodes[i + 1].id, label=lbl, style="solid"))

        return nodes, edges

    @staticmethod
    def _infer_arch_edge_label(src: str, dst: str) -> str:
        s, d = src.lower(), dst.lower()
        if "client" in s or "user" in s or "browser" in s:
            return "HTTPS"
        if "gateway" in s or "balancer" in s:
            return "Route"
        if "auth" in d:
            return "Verify Token"
        if "llm" in d or "model" in d:
            return "Infer"
        if "db" in d or "store" in d or "cache" in d:
            return "Query"
        return "Flow"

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
