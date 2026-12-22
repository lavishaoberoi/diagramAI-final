# DiagramAI – AI-Powered Diagram Generator for Academic Research

DiagramAI is a 100% local, Python and Streamlit application that turns natural-language descriptions into structured, validated, editable, and exportable technical diagrams—including **interactive SVG previews**, **Mermaid syntax**, and **publication-ready LaTeX/TikZ code**.

It works completely on `localhost` with **zero API key requirements**.

---

## Features

- **Natural-Language to Diagram Pipeline (10 Stages)**:
  1. Natural Language Input
  2. Prompt Understanding
  3. Diagram Type Detection (15 academic & engineering diagram types)
  4. Entity Extraction
  5. Relationship Extraction
  6. Diagram Structure Generation
  7. Syntax Validation & Auto-Repair
  8. Layout Generation
  9. Interactive Vector SVG & Raster Rendering
  10. Multi-Format Preview & Export
- **15 Supported Diagram Types**:
  Flowcharts, System Architecture Diagrams, UML Class Diagrams, UML Sequence Diagrams, Use Case Diagrams, Entity Relationship Diagrams, Data Flow Diagrams, Machine Learning Pipelines, Neural Network Architectures, Database Architecture, Software Development Lifecycle Diagrams, Research Methodology Diagrams, Block Diagrams, Process Flow Diagrams, and Network Architecture Diagrams.
- **Zero-API-Key Hybrid Engine**:
  - Automatically detects local **Ollama** (`http://localhost:11434`) and installed models (including **IBM Granite** models when present).
  - Automatically activates a deterministic **Rule-Based Structural Engine** whenever Ollama is absent or idle—never mislabeling rule-based output as LLM output.
- **Dedicated LaTeX / TikZ Workbench**:
  - Syntax-highlighted display, editable `.tex` source, clipboard copy, `.tex` download, structural error detection/explanation, automatic repair, and real local compilation (`pdflatex`, `xelatex`, `lualatex`, `tectonic`) when installed.
- **Interactive Preview & Live Editing**:
  - Offline pan-and-zoom SVG canvas, live node label/shape/role editor, relationship editor, layout direction switch (`TD`, `LR`, `BT`, `RL`), 5 visual themes, and bidirectional Mermaid source sync.
- **10 Customizable Templates**:
  - Machine Learning Workflow, Deep Learning Architecture, CNN Architecture, RAG Pipeline, Agentic AI Workflow, Software Architecture, Database ER Diagram, Research Methodology, SDLC, and Data Processing Pipeline.
- **Real Multi-Format Exports**:
  - High-DPI **PNG** (with optional transparent background), vector **SVG**, **PDF**, **Mermaid (`.mmd`)**, and **LaTeX/TikZ (`.tex`)**.
- **Persistent SQLite Storage**:
  - Save, open, search, duplicate, rename, delete projects, and track export history across restarts.

---

## Technology Stack

- **Frontend / UI**: Python, Streamlit, Streamlit HTML Components, Custom CSS (Light & Dark themes)
- **Layout & Rendering**: Pure-Python hierarchical/sequence/grid layout engine, Vector SVG renderer, Pillow high-DPI PNG/PDF renderer, Graphviz DOT generation
- **AI / Parsing**: Optional local Ollama (`http://localhost:11434`, IBM Granite compatible) + Rule-Based NLP Prompt Parser & Entity/Relationship Extractor
- **Storage**: SQLite (`data/diagramai.db`) + Browser `IndexedDB` fallback

---

## System Architecture

```text
Natural Language Prompt
   │
   ▼
PromptParser ──► Diagram Type Detection (15 types)
   │
   ▼
AIService ──► [Ollama Running & Model Installed?]
   │                 ├── Yes ──► Local LLM JSON Extraction
   │                 └── No  ──► Rule-Based EntityExtractor
   ▼
MermaidGenerator + TikZGenerator
   │
   ▼
ValidationService (Check + Auto-Fix)
   │
   ▼
LayoutService (Coordinates + Vector SVG + DOT)
   │
   ▼
ExportService (PNG / SVG / PDF / .mmd / .tex) & SQLite Storage
```

---

## Installation & Execution

### Option 1: One-Click Windows Launcher

Double-click **`start.bat`** (or run `start.bat` from Command Prompt / PowerShell). It checks Python, creates `.venv` if needed, installs dependencies from `requirements.txt`, starts Streamlit on port `8501`, and opens `http://localhost:8501`.

### Option 2: Manual Installation

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open your browser to `http://localhost:8501`. After dependencies are installed, normal DiagramAI operation requires **no internet access** and **no API keys**.

---

## Optional Ollama & IBM Granite Setup

DiagramAI works fully without Ollama. To enable optional local LLM generation:

1. Download and install Ollama from [https://ollama.com/download](https://ollama.com/download).
2. Start Ollama locally (`ollama serve`).
3. Manually pull a local model of your choice (DiagramAI never downloads models automatically without confirmation), for example:
   ```powershell
   ollama pull granite3.2:2b
   ```
4. Click **Refresh Engine** in the DiagramAI sidebar or **Settings & Engines**.

---

## Rule-Based Fallback Engine

When Ollama is not detected or not running:
- `PromptParser` classifies the prompt across all 15 diagram types using weighted phrase, keyword, and structural pattern scoring.
- `EntityExtractor` parses clauses, chains (`->`, `from ... to ...`, numbered steps), decision branches (`if`, `verify`, `eligible`, `check`), ER entities & foreign keys, UML class members, sequence actors/messages, neural layers, and system components.
- The sidebar and workspace clearly display **Rule-Based Engine Active**.

---

## LaTeX Compilation Setup

The **LaTeX / TikZ Editor** generates valid standalone `.tex` files ready for Overleaf, TeXstudio, or local compilation. To compile PDFs directly inside DiagramAI on Windows:
1. Install **MiKTeX** (`winget install MiKTeX.MiKTeX`), **TeX Live**, or **Tectonic** (`winget install Tectonic.Tectonic`).
2. Ensure `pdflatex.exe` (or `tectonic.exe`) is on your system `PATH`.
3. Open **LaTeX / TikZ Editor** and click **Compile TikZ**.

If no LaTeX compiler is installed, DiagramAI clearly informs you without faking compilation, while SVG/PNG/PDF exports and `.tex` downloads remain fully operational.

---

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

---

## Troubleshooting

- **Ollama shows "Ollama Not Detected"**: Ensure Ollama is installed and `ollama serve` is active on `http://localhost:11434`, then click **Refresh Engine**.
- **LaTeX Compile reports missing compiler**: Install MiKTeX or TeX Live and restart your terminal so `PATH` updates take effect.
- **Transparent PNG check**: Enable **Transparent Background** in the Export panel before clicking **Download PNG** or **Download SVG**.
