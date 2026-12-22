"""Configuration constants, diagram types, themes, and example prompts for DiagramAI."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

APP_NAME = "DiagramAI"
APP_SUBTITLE = "AI-Powered Diagram Generator for Academic Research"
APP_VERSION = "2.0.0"

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from an optional local .env file into os.environ."""
    if not env_path.is_file():
        return
    try:
        for raw_ln in env_path.read_text(encoding="utf-8").splitlines():
            ln = raw_ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            key, val = ln.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ and val:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv_file(BASE_DIR / ".env")
_IS_SERVERLESS_OR_RO = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")) or not os.access(BASE_DIR, os.W_OK)
_RUNTIME_ROOT = Path(tempfile.gettempdir()) / "diagramai" if _IS_SERVERLESS_OR_RO else BASE_DIR
DATA_DIR = _RUNTIME_ROOT / "data"
GENERATED_DIR = _RUNTIME_ROOT / "generated"
DEFAULT_DB_PATH = DATA_DIR / "diagramai.db"
DEFAULT_OLLAMA_URL = "http://localhost:11434"

DIAGRAM_TYPES: list[str] = [
    "Flowchart",
    "System Architecture Diagram",
    "UML Class Diagram",
    "UML Sequence Diagram",
    "Use Case Diagram",
    "Entity Relationship Diagram",
    "Data Flow Diagram",
    "Machine Learning Pipeline",
    "Neural Network Architecture",
    "Database Architecture",
    "Software Development Lifecycle Diagram",
    "Research Methodology Diagram",
    "Block Diagram",
    "Process Flow Diagram",
    "Network Architecture Diagram",
]

DIAGRAM_TYPE_DESCRIPTIONS: dict[str, str] = {
    "Flowchart": "Sequential steps, decisions, and branching control flows.",
    "System Architecture Diagram": "Clients, APIs, microservices, caches, and storage tiers.",
    "UML Class Diagram": "Classes, attributes, methods, inheritance, and associations.",
    "UML Sequence Diagram": "Time-ordered interactions and messages across lifelines.",
    "Use Case Diagram": "Actors, system boundaries, and functional use cases.",
    "Entity Relationship Diagram": "Entities, attributes, primary keys, and cardinalities.",
    "Data Flow Diagram": "External entities, processes, data stores, and data streams.",
    "Machine Learning Pipeline": "Data ingestion, preprocessing, features, training, evaluation, deployment.",
    "Neural Network Architecture": "Sequential and branching tensor layers from input to prediction.",
    "Database Architecture": "Schemas, primary/replica nodes, caches, shards, and ETL sinks.",
    "Software Development Lifecycle Diagram": "Planning, requirements, design, build, test, deploy, maintain.",
    "Research Methodology Diagram": "Literature review, hypothesis, dataset, experiments, analysis, validation.",
    "Block Diagram": "Functional subsystems and signal/control interconnections.",
    "Process Flow Diagram": "Operational stages, handoffs, quality gates, and outputs.",
    "Network Architecture Diagram": "Firewalls, load balancers, subnets, routers, gateways, and servers.",
}

DIAGRAM_DIRECTIONS: dict[str, str] = {
    "Top to Bottom (TD)": "TD",
    "Left to Right (LR)": "LR",
    "Bottom to Top (BT)": "BT",
    "Right to Left (RL)": "RL",
}

THEMES: dict[str, dict[str, str]] = {
    "Academic Slate": {
        "bg": "#FFFFFF",
        "surface": "#F8FAFC",
        "border": "#CBD5E1",
        "node_fill": "#F1F5F9",
        "node_stroke": "#334155",
        "primary_fill": "#EFF6FF",
        "primary_stroke": "#2563EB",
        "decision_fill": "#FEF3C7",
        "decision_stroke": "#D97706",
        "terminal_fill": "#ECFDF5",
        "terminal_stroke": "#059669",
        "data_fill": "#F5F3FF",
        "data_stroke": "#7C3AED",
        "text": "#0F172A",
        "muted_text": "#475569",
        "edge": "#475569",
        "edge_label_bg": "#FFFFFF",
        "accent": "#2563EB",
    },
    "Midnight Research": {
        "bg": "#0F172A",
        "surface": "#1E293B",
        "border": "#334155",
        "node_fill": "#1E293B",
        "node_stroke": "#64748B",
        "primary_fill": "#172554",
        "primary_stroke": "#60A5FA",
        "decision_fill": "#422006",
        "decision_stroke": "#F59E0B",
        "terminal_fill": "#064E3B",
        "terminal_stroke": "#34D399",
        "data_fill": "#2E1065",
        "data_stroke": "#A78BFA",
        "text": "#F8FAFC",
        "muted_text": "#94A3B8",
        "edge": "#94A3B8",
        "edge_label_bg": "#0F172A",
        "accent": "#38BDF8",
    },
    "Blueprint Indigo": {
        "bg": "#F8FAFF",
        "surface": "#EEF2FF",
        "border": "#C7D2FE",
        "node_fill": "#FFFFFF",
        "node_stroke": "#4338CA",
        "primary_fill": "#E0E7FF",
        "primary_stroke": "#3730A3",
        "decision_fill": "#FFFBEB",
        "decision_stroke": "#B45309",
        "terminal_fill": "#E0F2FE",
        "terminal_stroke": "#0369A1",
        "data_fill": "#FCE7F3",
        "data_stroke": "#BE185D",
        "text": "#1E1B4B",
        "muted_text": "#4338CA",
        "edge": "#4F46E5",
        "edge_label_bg": "#F8FAFF",
        "accent": "#4F46E5",
    },
    "Emerald Lab": {
        "bg": "#FFFFFF",
        "surface": "#F0FDF4",
        "border": "#BBF7D0",
        "node_fill": "#F8FAFC",
        "node_stroke": "#0F766E",
        "primary_fill": "#ECFDF5",
        "primary_stroke": "#059669",
        "decision_fill": "#FEF9C3",
        "decision_stroke": "#CA8A04",
        "terminal_fill": "#CCFBF1",
        "terminal_stroke": "#0D9488",
        "data_fill": "#E0F2FE",
        "data_stroke": "#0284C7",
        "text": "#064E3B",
        "muted_text": "#334155",
        "edge": "#0F766E",
        "edge_label_bg": "#FFFFFF",
        "accent": "#059669",
    },
    "Monochrome Print": {
        "bg": "#FFFFFF",
        "surface": "#F9FAFB",
        "border": "#D1D5DB",
        "node_fill": "#FFFFFF",
        "node_stroke": "#111827",
        "primary_fill": "#F3F4F6",
        "primary_stroke": "#111827",
        "decision_fill": "#F9FAFB",
        "decision_stroke": "#111827",
        "terminal_fill": "#E5E7EB",
        "terminal_stroke": "#111827",
        "data_fill": "#F3F4F6",
        "data_stroke": "#374151",
        "text": "#111827",
        "muted_text": "#4B5563",
        "edge": "#1F2937",
        "edge_label_bg": "#FFFFFF",
        "accent": "#111827",
    },
}

EXAMPLE_PROMPTS: list[dict[str, str]] = [
    {
        "title": "ML Workflow",
        "type": "Machine Learning Pipeline",
        "prompt": "Create a machine learning workflow showing data collection, preprocessing, feature extraction, model training, evaluation and deployment.",
    },
    {
        "title": "Student Admission Flowchart",
        "type": "Flowchart",
        "prompt": "Create a flowchart for a student admission system from online application, document verification, eligibility check, entrance test, interview, fee payment, to final enrollment.",
    },
    {
        "title": "University ER Diagram",
        "type": "Entity Relationship Diagram",
        "prompt": "Create an ER diagram for a university database with Student, Course, Faculty and Enrollment.",
    },
    {
        "title": "AI Chatbot Architecture",
        "type": "System Architecture Diagram",
        "prompt": "Create a system architecture for an AI chatbot with Web Client, API Gateway, Auth Service, Prompt Orchestrator, Vector Database, Local LLM Engine, and Conversation Store.",
    },
    {
        "title": "Deep Learning Research",
        "type": "Research Methodology Diagram",
        "prompt": "Generate a research methodology diagram for a deep learning project covering literature review, problem formulation, dataset curation, baseline modeling, proposed architecture training, ablation study, and statistical evaluation.",
    },
]

GRANITE_MODEL_HINTS = ("granite", "ibm")
