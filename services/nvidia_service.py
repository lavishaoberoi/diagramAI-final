"""Optional NVIDIA NIM API (BYOK) integration with automatic fallback."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import requests

from utils.helpers import extract_json_object

NVIDIA_API_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NVIDIA_MODEL = "meta/llama-3.1-8b-instruct"


@dataclass
class NvidiaStatus:
    """Non-secret status of optional NVIDIA API configuration."""

    env_key_configured: bool
    model_name: str
    endpoint: str = NVIDIA_API_ENDPOINT


class NvidiaService:
    """Calls NVIDIA NIM Chat Completions when explicitly selected by the user."""

    def __init__(
        self,
        endpoint: str = NVIDIA_API_ENDPOINT,
        model_name: str | None = None,
    ) -> None:
        self.endpoint = endpoint
        self.model_name = (model_name or os.environ.get("NVIDIA_MODEL") or DEFAULT_NVIDIA_MODEL).strip()

    def get_status(self) -> NvidiaStatus:
        """Return whether NVIDIA_API_KEY is present in environment without exposing its value."""
        env_present = bool((os.environ.get("NVIDIA_API_KEY") or "").strip())
        return NvidiaStatus(
            env_key_configured=env_present,
            model_name=self.model_name,
            endpoint=self.endpoint,
        )

    @staticmethod
    def resolve_api_key(session_key: str | None = None) -> tuple[str | None, str]:
        """Resolve session key first, then NVIDIA_API_KEY env var. Never logs or returns key metadata."""
        cleaned_session = (session_key or "").strip()
        if cleaned_session:
            return cleaned_session, "session"
        env_key = (os.environ.get("NVIDIA_API_KEY") or "").strip()
        if env_key:
            return env_key, "env"
        return None, "none"

    def generate_structure(
        self,
        prompt: str,
        diagram_type: str,
        direction: str,
        *,
        session_key: str | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Generate structured diagram JSON via NVIDIA API, returning (payload, warning)."""
        api_key, _source = self.resolve_api_key(session_key)
        if not api_key:
            return None, "No NVIDIA API key provided. Automatically fell back to the Rule-Based Engine."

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
                self.endpoint,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_msg},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 1200,
                },
                timeout=20.0,
            )
            if resp.status_code in (401, 403):
                return None, "NVIDIA API key was rejected (invalid or unauthorized). Automatically fell back to the Rule-Based Engine."
            if resp.status_code == 429:
                return None, "NVIDIA API rate limit reached. Automatically fell back to the Rule-Based Engine."
            if resp.status_code >= 400:
                return None, f"NVIDIA API returned HTTP {resp.status_code}. Automatically fell back to the Rule-Based Engine."

            data = resp.json()
            choices = data.get("choices") or []
            content = ""
            if choices and isinstance(choices[0], dict):
                content = str((choices[0].get("message") or {}).get("content") or "")
            parsed = extract_json_object(content)
            if not parsed or not isinstance(parsed.get("nodes"), list) or len(parsed["nodes"]) < 2:
                return None, "NVIDIA API returned an incomplete diagram structure. Automatically fell back to the Rule-Based Engine."
            return parsed, None
        except requests.Timeout:
            return None, "NVIDIA API request timed out. Automatically fell back to the Rule-Based Engine."
        except (requests.RequestException, ValueError):
            return None, "NVIDIA API is unreachable right now. Automatically fell back to the Rule-Based Engine."
