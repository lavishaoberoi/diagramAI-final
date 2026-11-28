"""Optional local Ollama LLM detection and structured diagram generation."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from typing import Any

import requests

from utils.config import DEFAULT_OLLAMA_URL, GRANITE_MODEL_HINTS
from utils.helpers import extract_json_object


@dataclass
class OllamaStatus:
    """Snapshot of local Ollama availability and installed models."""

    installed: bool
    running: bool
    models: list[str] = field(default_factory=list)
    granite_models: list[str] = field(default_factory=list)
    selected_model: str | None = None
    status_label: str = "Ollama Not Detected"
    detail: str = ""


class OllamaService:
    """Zero-API-key client for optional local Ollama models (including IBM Granite)."""

    def __init__(self, base_url: str = DEFAULT_OLLAMA_URL, timeout: float = 0.6) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def detect_status(self, preferred_model: str = "auto") -> OllamaStatus:
        """Detect whether Ollama CLI is installed, server is running, and which models exist."""
        installed = shutil.which("ollama") is not None
        models: list[str] = []
        running = False
        detail = ""

        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=self.timeout)
            if resp.status_code == 200:
                running = True
                payload = resp.json()
                for item in payload.get("models", []):
                    name = item.get("name") or item.get("model")
                    if name:
                        models.append(str(name))
            else:
                detail = f"Ollama responded with HTTP {resp.status_code}."
        except requests.RequestException:
            running = False
            detail = (
                "Ollama daemon not reachable on localhost."
                if installed
                else "Ollama CLI and daemon were not detected on this system."
            )

        granite_models = [m for m in models if any(h in m.lower() for h in GRANITE_MODEL_HINTS)]

        selected_model: str | None = None
        if models:
            if preferred_model and preferred_model != "auto" and preferred_model in models:
                selected_model = preferred_model
            elif granite_models:
                selected_model = granite_models[0]
            else:
                selected_model = models[0]

        if running and models:
            status_label = "Local LLM Available"
            detail = f"{len(models)} local model(s) ready" + (
                f" (IBM Granite: {granite_models[0]})" if granite_models else ""
            )
        elif running and not models:
            status_label = "Rule-Based Engine Active"
            detail = "Ollama is running, but no local models are downloaded yet."
        elif installed and not running:
            status_label = "Rule-Based Engine Active"
            detail = "Ollama is installed but the local service is not running."
        else:
            status_label = "Ollama Not Detected"

        return OllamaStatus(
            installed=installed,
            running=running,
            models=models,
            granite_models=granite_models,
            selected_model=selected_model,
            status_label=status_label,
            detail=detail,
        )

    def generate_structure(
        self,
        prompt: str,
        diagram_type: str,
        direction: str,
        model_name: str,
    ) -> dict[str, Any] | None:
        """Ask a local Ollama model to extract structured diagram JSON (no API keys)."""
        system_instruction = (
            "You are a technical diagram architect. Convert the user's description into a clean, "
            "accurate JSON graph for an academic/engineering diagram. Return ONLY valid JSON with keys:\n"
            '{"title": string, "diagram_type": string, "direction": "TD"|"LR", '
            '"nodes": [{"id": string, "label": string, "shape": "rect"|"round"|"diamond"|"cylinder"|"circle"|"class_box"|"er_entity"|"actor"|"layer", '
            '"role": "terminal"|"process"|"decision"|"data"|"actor"|"layer", "attributes": [string], "methods": [string]}], '
            '"edges": [{"source": string, "target": string, "label": string, "style": "solid"|"dashed"|"bidirectional"}]}\n'
            "Use short alphanumeric node IDs like N1, N2. Keep labels concise (2-5 words). "
            "Ensure every edge source and target matches an existing node id."
        )
        user_msg = (
            f"Target diagram type: {diagram_type}\n"
            f"Preferred direction: {direction}\n"
            f"Description: {prompt}\n"
            "Return only JSON."
        )
        try:
            resp = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": model_name,
                    "system": system_instruction,
                    "prompt": user_msg,
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.2, "num_predict": 1200},
                },
                timeout=30.0,
            )
            if resp.status_code != 200:
                return None
            raw_output = resp.json().get("response", "")
            parsed = extract_json_object(raw_output)
            if not parsed or not isinstance(parsed.get("nodes"), list) or len(parsed["nodes"]) < 2:
                return None
            return parsed
        except (requests.RequestException, ValueError):
            return None
