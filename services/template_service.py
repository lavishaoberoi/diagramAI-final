"""Catalog of 10 customizable academic and engineering diagram templates."""

from __future__ import annotations

from dataclasses import dataclass

from database.models import DiagramEdge, DiagramModel, DiagramNode
from services.cnn_service import compute_cnn_nodes_and_edges
from services.diagram_generator import DiagramGenerator


@dataclass
class DiagramTemplate:
    """Reusable customizable diagram template."""

    key: str
    name: str
    category: str
    diagram_type: str
    direction: str
    description: str
    prompt: str
    nodes: list[DiagramNode]
    edges: list[DiagramEdge]


_DEFAULT_CNN_LAYERS = [
    {"id": "C1", "label": "Input Image", "layer_type": "input_image", "height": 224, "width": 224, "channels": 3},
    {"id": "C2", "label": "Conv2D 3x3", "layer_type": "conv2d", "channels": 64, "kernel_size": 3, "stride": 1, "padding": "same", "activation": "ReLU"},
    {"id": "C3", "label": "BatchNorm", "layer_type": "batchnorm"},
    {"id": "C4", "label": "ReLU", "layer_type": "relu"},
    {"id": "C5", "label": "MaxPool2D", "layer_type": "maxpool2d", "pool_size": 2, "stride": 2},
    {"id": "C6", "label": "Conv2D 3x3", "layer_type": "conv2d", "channels": 128, "kernel_size": 3, "stride": 1, "padding": "same", "activation": "ReLU"},
    {"id": "C7", "label": "Residual Block", "layer_type": "resblock", "channels": 128, "kernel_size": 3, "stride": 1, "padding": "same", "activation": "ReLU"},
    {"id": "C8", "label": "MaxPool2D", "layer_type": "maxpool2d", "pool_size": 2, "stride": 2},
    {"id": "C9", "label": "Global Avg Pool", "layer_type": "gap"},
    {"id": "C10", "label": "Dense FC", "layer_type": "dense", "units": 256, "activation": "ReLU"},
    {"id": "C11", "label": "Softmax Output", "layer_type": "softmax", "units": 1000},
]
_CNN_NODES, _CNN_EDGES = compute_cnn_nodes_and_edges(_DEFAULT_CNN_LAYERS, skip_links=[("C6", "C8")])


TEMPLATES: list[DiagramTemplate] = [
    DiagramTemplate(
        key="ml_workflow",
        name="Machine Learning Workflow",
        category="AI & Data Science",
        diagram_type="Machine Learning Pipeline",
        direction="TD",
        description="End-to-end ML pipeline with Evaluation Gate, PASS/FAIL branching, configurable thresholds, and hyperparameter retraining feedback loop.",
        prompt="Create a machine learning workflow showing data collection, preprocessing, feature extraction, model training, model evaluation, evaluation gate, deployment, monitoring, and hyperparameter tuning feedback loop.",
        nodes=[
            DiagramNode("N1", "Data Collection", "cylinder", "data", node_type="data"),
            DiagramNode("N2", "Data Preprocessing", "rect", "process", node_type="process"),
            DiagramNode("N3", "Feature Extraction", "rect", "process", node_type="process"),
            DiagramNode("N4", "Model Training", "rect", "process", node_type="process"),
            DiagramNode("N5", "Model Evaluation", "rect", "process", node_type="process"),
            DiagramNode(
                "N6",
                "Evaluation Gate",
                "diamond",
                "decision",
                node_type="gate",
                metadata={
                    "conditions": [
                        "Accuracy >= 90%",
                        "Loss <= 0.05",
                        "F1 Score >= 0.85",
                    ],
                    "active_condition": "Accuracy >= 90%",
                    "fail_condition": "Below Threshold",
                },
            ),
            DiagramNode("N7", "Model Deployment", "round", "terminal", node_type="terminal"),
            DiagramNode("N8", "Production Monitoring", "round", "terminal", node_type="terminal"),
            DiagramNode("N9", "Hyperparameter Tuning", "rect", "process", node_type="tuning"),
            DiagramNode("N10", "Retraining", "rect", "process", node_type="retraining"),
        ],
        edges=[
            DiagramEdge("N1", "N2", "Raw Data", "solid", {"branch_type": "normal"}),
            DiagramEdge("N2", "N3", "Clean Split", "solid", {"branch_type": "normal"}),
            DiagramEdge("N3", "N4", "Feature Matrix", "solid", {"branch_type": "normal"}),
            DiagramEdge("N4", "N5", "Trained Model", "solid", {"branch_type": "normal"}),
            DiagramEdge("N5", "N6", "Metrics", "solid", {"branch_type": "normal"}),
            DiagramEdge("N6", "N7", "PASS: Accuracy >= 90%", "solid", {"branch_type": "pass", "condition": "Accuracy >= 90%"}),
            DiagramEdge("N7", "N8", "Serve Live", "solid", {"branch_type": "pass"}),
            DiagramEdge("N6", "N9", "FAIL: Below Threshold", "dashed", {"branch_type": "fail", "condition": "Below Threshold"}),
            DiagramEdge("N9", "N10", "Updated Params", "dashed", {"branch_type": "fail"}),
            DiagramEdge("N10", "N5", "Re-evaluate", "dashed", {"branch_type": "feedback"}),
        ],
    ),
    DiagramTemplate(
        key="dl_architecture",
        name="Deep Learning Architecture",
        category="Deep Learning",
        diagram_type="Neural Network Architecture",
        direction="LR",
        description="Encoder-Transformer-Decoder deep learning architecture.",
        prompt="Generate a deep learning architecture with Input Embedding, Positional Encoding, Multi-Head Attention, Feed Forward Network, Normalization, and Output Head.",
        nodes=[
            DiagramNode("L1", "Input Embedding", "layer", "terminal"),
            DiagramNode("L2", "Positional Encoding", "layer", "layer"),
            DiagramNode("L3", "Multi-Head Attention", "layer", "layer"),
            DiagramNode("L4", "Add & LayerNorm", "layer", "layer"),
            DiagramNode("L5", "Feed Forward MLP", "layer", "layer"),
            DiagramNode("L6", "Task Output Head", "layer", "terminal"),
        ],
        edges=[
            DiagramEdge("L1", "L2", "d_model"),
            DiagramEdge("L2", "L3", "Q, K, V"),
            DiagramEdge("L3", "L4", "Residual"),
            DiagramEdge("L4", "L5", "Normalized"),
            DiagramEdge("L5", "L6", "Logits"),
        ],
    ),
    DiagramTemplate(
        key="cnn_architecture",
        name="CNN Architecture",
        category="Deep Learning",
        diagram_type="Neural Network Architecture",
        direction="LR",
        description="Convolutional neural network with computed tensor transformations (224x224x3 -> 1x1x1000), pooling, residual skip connection, and interactive layer inspection.",
        prompt="Create a CNN architecture with Input Image, Conv2D 3x3, BatchNorm, ReLU, MaxPool2D, Residual Block, Global Average Pooling, Dense FC, and Softmax.",
        nodes=_CNN_NODES,
        edges=_CNN_EDGES,
    ),
    DiagramTemplate(
        key="rag_pipeline",
        name="RAG Pipeline",
        category="Generative AI",
        diagram_type="System Architecture Diagram",
        direction="LR",
        description="Retrieval-Augmented Generation with document chunking, vector store, and local LLM.",
        prompt="Create a RAG pipeline showing Document Corpus, Chunking & Embeddings, Vector Database, User Query, Hybrid Retriever, Context Prompt Builder, and Local LLM Answer.",
        nodes=[
            DiagramNode("R1", "User Query", "round", "actor"),
            DiagramNode("R2", "Embedding Model", "rect", "process"),
            DiagramNode("R3", "Vector Database", "cylinder", "data"),
            DiagramNode("R4", "Context Reranker", "rect", "process"),
            DiagramNode("R5", "Local LLM Generator", "rect", "process"),
            DiagramNode("R6", "Grounded Response", "round", "terminal"),
        ],
        edges=[
            DiagramEdge("R1", "R2", "Encode"),
            DiagramEdge("R2", "R3", "Top-K Search", "bidirectional"),
            DiagramEdge("R3", "R4", "Chunks"),
            DiagramEdge("R1", "R4", "Original Prompt", "dashed"),
            DiagramEdge("R4", "R5", "Augmented Prompt"),
            DiagramEdge("R5", "R6", "Cited Output"),
        ],
    ),
    DiagramTemplate(
        key="agentic_ai",
        name="Agentic AI Workflow",
        category="Generative AI",
        diagram_type="Flowchart",
        direction="TD",
        description="Autonomous agent loop with planning, tool execution, reflection, and stop check.",
        prompt="Create an agentic AI workflow with User Goal, Planner Agent, Tool Selection, Action Execution, Observation Check, Reflection Memory, and Final Answer.",
        nodes=[
            DiagramNode("A1", "User Goal", "round", "terminal"),
            DiagramNode("A2", "Task Planner", "rect", "process"),
            DiagramNode("A3", "Tool Execution", "rect", "process"),
            DiagramNode("A4", "Goal Achieved?", "diamond", "decision"),
            DiagramNode("A5", "Episodic Memory", "cylinder", "data"),
            DiagramNode("A6", "Final Synthesis", "round", "terminal"),
        ],
        edges=[
            DiagramEdge("A1", "A2", "Objective"),
            DiagramEdge("A2", "A3", "Next Action"),
            DiagramEdge("A3", "A4", "Observation"),
            DiagramEdge("A4", "A6", "Yes", "solid", {"branch_type": "pass"}),
            DiagramEdge("A4", "A5", "No / Update", "dashed", {"branch_type": "fail"}),
            DiagramEdge("A5", "A2", "Re-plan", "dashed", {"branch_type": "feedback"}),
        ],
    ),
    DiagramTemplate(
        key="software_arch",
        name="Software Architecture",
        category="Systems Engineering",
        diagram_type="System Architecture Diagram",
        direction="LR",
        description="Layered web application architecture with gateway, services, cache, and SQL store.",
        prompt="Create a software architecture with Client App, API Gateway, Auth Service, Core Domain Service, Redis Cache, and PostgreSQL Database.",
        nodes=[
            DiagramNode("S1", "Client Browser", "round", "actor"),
            DiagramNode("S2", "API Gateway", "diamond", "decision"),
            DiagramNode("S3", "Auth Service", "rect", "process"),
            DiagramNode("S4", "Domain Service", "rect", "process"),
            DiagramNode("S5", "Redis Cache", "cylinder", "data"),
            DiagramNode("S6", "PostgreSQL DB", "cylinder", "data"),
        ],
        edges=[
            DiagramEdge("S1", "S2", "HTTPS"),
            DiagramEdge("S2", "S3", "JWT Verify"),
            DiagramEdge("S2", "S4", "REST / RPC"),
            DiagramEdge("S4", "S5", "Cache Lookup", "bidirectional"),
            DiagramEdge("S4", "S6", "Persist", "bidirectional"),
        ],
    ),
    DiagramTemplate(
        key="db_er",
        name="Database ER Diagram",
        category="Data Modeling",
        diagram_type="Entity Relationship Diagram",
        direction="LR",
        description="Academic university relational schema supporting Chen notation, Crow's Foot notation, and 3D entity exploration from one unified ER model.",
        prompt="Create an ER diagram for a university database with Student, Course, Faculty and Enrollment.",
        nodes=[
            DiagramNode(
                "E1",
                "Student",
                "er_entity",
                "data",
                attributes=["PK student_id", "full_name", "email", "gpa"],
                node_type="entity",
                metadata={
                    "weak": False,
                    "attributes_meta": [
                        {"name": "student_id", "kind": "pk", "data_type": "INT", "nullable": False, "description": "Unique student identifier"},
                        {"name": "full_name", "kind": "normal", "data_type": "VARCHAR(120)", "nullable": False, "description": "Student legal full name"},
                        {"name": "email", "kind": "multivalued", "unique": True, "data_type": "VARCHAR(160)", "nullable": False, "description": "University email address"},
                        {"name": "gpa", "kind": "derived", "data_type": "DECIMAL(3,2)", "nullable": True, "description": "Derived cumulative grade point average"},
                    ],
                },
            ),
            DiagramNode(
                "E2",
                "Enrollment",
                "er_entity",
                "data",
                attributes=["PK enrollment_id", "FK student_id", "FK course_id", "grade"],
                node_type="weak_entity",
                metadata={
                    "weak": True,
                    "attributes_meta": [
                        {"name": "enrollment_id", "kind": "pk", "data_type": "INT", "nullable": False, "description": "Unique enrollment record ID"},
                        {"name": "student_id", "kind": "fk", "data_type": "INT", "nullable": False, "description": "Foreign key referencing Student(student_id)"},
                        {"name": "course_id", "kind": "fk", "data_type": "INT", "nullable": False, "description": "Foreign key referencing Course(course_id)"},
                        {"name": "grade", "kind": "normal", "data_type": "CHAR(2)", "nullable": True, "description": "Final letter grade awarded"},
                    ],
                },
            ),
            DiagramNode(
                "E3",
                "Course",
                "er_entity",
                "data",
                attributes=["PK course_id", "title", "credits", "FK faculty_id"],
                node_type="entity",
                metadata={
                    "weak": False,
                    "attributes_meta": [
                        {"name": "course_id", "kind": "pk", "data_type": "INT", "nullable": False, "description": "Unique course catalog identifier"},
                        {"name": "title", "kind": "normal", "data_type": "VARCHAR(140)", "nullable": False, "description": "Official course title"},
                        {"name": "credits", "kind": "normal", "data_type": "TINYINT", "nullable": False, "description": "Credit hours"},
                        {"name": "faculty_id", "kind": "fk", "data_type": "INT", "nullable": False, "description": "Foreign key referencing Faculty(faculty_id)"},
                    ],
                },
            ),
            DiagramNode(
                "E4",
                "Faculty",
                "er_entity",
                "data",
                attributes=["PK faculty_id", "name", "department"],
                node_type="entity",
                metadata={
                    "weak": False,
                    "attributes_meta": [
                        {"name": "faculty_id", "kind": "pk", "data_type": "INT", "nullable": False, "description": "Unique faculty member ID"},
                        {"name": "name", "kind": "normal", "data_type": "VARCHAR(120)", "nullable": False, "description": "Instructor full name"},
                        {"name": "department", "kind": "normal", "data_type": "VARCHAR(80)", "nullable": False, "description": "Academic department"},
                    ],
                },
            ),
        ],
        edges=[
            DiagramEdge(
                "E1",
                "E2",
                "1:N enrolls",
                "solid",
                {
                    "relationship_name": "enrolls",
                    "cardinality": "1:N",
                    "source_participation": "mandatory",
                    "target_participation": "optional",
                    "identifying": True,
                },
            ),
            DiagramEdge(
                "E3",
                "E2",
                "1:N includes",
                "solid",
                {
                    "relationship_name": "includes",
                    "cardinality": "1:N",
                    "source_participation": "mandatory",
                    "target_participation": "optional",
                    "identifying": True,
                },
            ),
            DiagramEdge(
                "E4",
                "E3",
                "1:N teaches",
                "solid",
                {
                    "relationship_name": "teaches",
                    "cardinality": "1:N",
                    "source_participation": "mandatory",
                    "target_participation": "mandatory",
                    "identifying": False,
                },
            ),
        ],
    ),
    DiagramTemplate(
        key="research_methodology",
        name="Research Methodology",
        category="Academic Research",
        diagram_type="Research Methodology Diagram",
        direction="TD",
        description="Structured thesis/paper workflow from literature synthesis to statistical validation.",
        prompt="Generate a research methodology diagram covering literature review, hypothesis formulation, dataset curation, proposed model, ablation study, and statistical validation.",
        nodes=[
            DiagramNode("M1", "Literature Review", "round", "terminal"),
            DiagramNode("M2", "Hypothesis & Gap Analysis", "rect", "process"),
            DiagramNode("M3", "Dataset Curation", "cylinder", "data"),
            DiagramNode("M4", "Proposed Methodology", "rect", "process"),
            DiagramNode("M5", "Ablation & Benchmarks", "diamond", "decision"),
            DiagramNode("M6", "Statistical Validation & Paper", "round", "terminal"),
        ],
        edges=[
            DiagramEdge("M1", "M2", "Research Gap"),
            DiagramEdge("M2", "M3", "Protocol"),
            DiagramEdge("M3", "M4", "Benchmarks"),
            DiagramEdge("M4", "M5", "Results"),
            DiagramEdge("M5", "M6", "Significant", "solid", {"branch_type": "pass"}),
            DiagramEdge("M5", "M4", "Refine Model", "dashed", {"branch_type": "feedback"}),
        ],
    ),
    DiagramTemplate(
        key="sdlc",
        name="SDLC",
        category="Software Engineering",
        diagram_type="Software Development Lifecycle Diagram",
        direction="LR",
        description="Iterative Software Development Lifecycle from planning through maintenance.",
        prompt="Create an SDLC diagram with Planning, Requirements, System Design, Implementation, Automated Testing, Deployment, and Maintenance.",
        nodes=[
            DiagramNode("D1", "Planning", "round", "terminal"),
            DiagramNode("D2", "Requirements", "rect", "process"),
            DiagramNode("D3", "System Design", "rect", "process"),
            DiagramNode("D4", "Implementation", "rect", "process"),
            DiagramNode("D5", "QA & Testing", "diamond", "decision"),
            DiagramNode("D6", "Deployment & Ops", "round", "terminal"),
        ],
        edges=[
            DiagramEdge("D1", "D2", "Scope"),
            DiagramEdge("D2", "D3", "Specs"),
            DiagramEdge("D3", "D4", "Blueprint"),
            DiagramEdge("D4", "D5", "Build"),
            DiagramEdge("D5", "D6", "Release", "solid", {"branch_type": "pass"}),
            DiagramEdge("D5", "D4", "Fix Defects", "dashed", {"branch_type": "feedback"}),
        ],
    ),
    DiagramTemplate(
        key="data_pipeline",
        name="Data Processing Pipeline",
        category="Data Engineering",
        diagram_type="Data Flow Diagram",
        direction="LR",
        description="Streaming & batch ETL pipeline with schema validation and analytical warehouse.",
        prompt="Create a data processing pipeline with Raw Event Sources, Ingestion Queue, Schema Validation, ETL Transform, Analytical Warehouse, and BI Dashboards.",
        nodes=[
            DiagramNode("P1", "Raw Event Sources", "round", "actor"),
            DiagramNode("P2", "Ingestion Broker", "rect", "process"),
            DiagramNode("P3", "Schema Validation", "diamond", "decision"),
            DiagramNode("P4", "ETL Transform", "rect", "process"),
            DiagramNode("P5", "Analytics Warehouse", "cylinder", "data"),
            DiagramNode("P6", "Research Dashboards", "round", "terminal"),
        ],
        edges=[
            DiagramEdge("P1", "P2", "Stream"),
            DiagramEdge("P2", "P3", "Batch"),
            DiagramEdge("P3", "P4", "Valid", "solid", {"branch_type": "pass"}),
            DiagramEdge("P4", "P5", "Curated Tables"),
            DiagramEdge("P5", "P6", "SQL Metrics"),
        ],
    ),
]


def get_templates() -> list[DiagramTemplate]:
    return TEMPLATES


def instantiate_template(
    template: DiagramTemplate,
    *,
    theme: str = "Academic Slate",
    custom_title: str | None = None,
    custom_direction: str | None = None,
    custom_nodes: list[DiagramNode] | None = None,
    custom_edges: list[DiagramEdge] | None = None,
    visualization_mode: str = "exploration",
    er_notation: str = "crows_foot",
) -> DiagramModel:
    """Compile a template into a unified DiagramModel with Mermaid, TikZ, and SVG."""
    nodes = [DiagramNode.from_dict(n.to_dict()) for n in (custom_nodes or template.nodes)]
    edges = [DiagramEdge.from_dict(e.to_dict()) for e in (custom_edges or template.edges)]
    diagram = DiagramModel(
        title=custom_title or template.name,
        diagram_type=template.diagram_type,
        direction=custom_direction or template.direction,
        nodes=nodes,
        edges=edges,
        engine_used="rule_based",
        model_name=f"Template: {template.name}",
        pipeline_steps=["Template Selection", "Syntax Validation", "Layout Generation", "Diagram Rendering"],
        visualization_mode=visualization_mode,
        er_notation=er_notation,
    )
    return DiagramGenerator().compile_artifacts(diagram, theme=theme)
