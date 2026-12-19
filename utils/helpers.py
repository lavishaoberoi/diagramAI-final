"""General utility helpers for DiagramAI."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any


def sanitize_id(text: str, prefix: str = "N") -> str:
    """Convert arbitrary label text into a safe Mermaid/TikZ identifier."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", text.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        return f"{prefix}_1"
    if cleaned[0].isdigit():
        cleaned = f"{prefix}_{cleaned}"
    reserved = {"end", "subgraph", "class", "style", "graph", "flowchart", "click", "call"}
    if cleaned.lower() in reserved:
        cleaned = f"{prefix}_{cleaned}"
    return cleaned[:40]


def escape_mermaid_label(text: str) -> str:
    """Escape characters that break Mermaid node or edge labels."""
    text = text.replace('"', "'").replace("\r\n", "\n").strip()
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    joined = "<br/>".join(ln for ln in lines if ln)
    return joined or "Step"


def escape_latex(text: str) -> str:
    """Escape LaTeX special characters inside TikZ node labels."""
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    out = []
    for ch in text:
        out.append(replacements.get(ch, ch))
    return "".join(out)


def wrap_label(text: str, max_chars: int = 20) -> list[str]:
    """Wrap text into balanced short lines for diagram nodes."""
    words = text.strip().split()
    if not words:
        return ["Node"]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= max_chars:
            current += " " + word
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines[:4]


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from LLM text output."""
    if not raw_text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL | re.IGNORECASE)
    candidates = []
    if fenced:
        candidates.append(fenced.group(1))
    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start != -1 and end > start:
        candidates.append(raw_text[start : end + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def format_timestamp(iso_str: str | None) -> str:
    """Format an ISO-8601 timestamp into a readable UI string."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_str


def now_iso() -> str:
    """Return current local timestamp as ISO string."""
    return datetime.now().isoformat(timespec="seconds")
