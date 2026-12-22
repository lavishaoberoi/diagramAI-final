# DiagramAI – AI-Powered Diagram Generator for Academic Research

DiagramAI is a Python and Streamlit application that turns natural-language prompts and structured syntax into validated, editable, and exportable technical diagrams—including **2D Vector SVG previews**, **interactive 3D WebGL scenes (Three.js)**, **Mermaid syntax**, **Graphviz DOT**, and **publication-ready LaTeX/TikZ code**.

Use it live in your browser at **[diagram-ai-final.vercel.app](https://diagram-ai-final.vercel.app/)** with **zero setup or API keys**, or run it 100% locally on `localhost`.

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
  9. Interactive 2D Vector SVG & 3D WebGL Rendering
  10. Multi-Format Preview & Export
- **15 Supported Diagram Types with Auto-Detection**:
  Flowcharts, System Architecture Diagrams, UML Class Diagrams, UML Sequence Diagrams, Use Case Diagrams, Entity Relationship Diagrams (with Crow's Foot notation), Data Flow Diagrams, Machine Learning Pipelines, Neural Network Architectures, Database Architecture, Software Development Lifecycle Diagrams, Research Methodology Diagrams, Block Diagrams, Process Flow Diagrams, and Network Architecture Diagrams.
- **Dual View Modes**:
  - **2D Vector SVG**: Clean, publication-ready vector output for research papers, slides, and technical reports with offline pan-and-zoom.
  - **3D WebGL Scene (Three.js)**: Interactive 3D visualization with **orbit**, **isometric**, **top-down**, and **elevation** camera views.
- **Hybrid Multi-Engine Support (Zero API Key by Default)**:
  - **Rule-Based Structural Engine (Default)**: Runs deterministically with no login and no API key required—never mislabeled as LLM output.
  - **Optional NVIDIA AI Engine (Cloud LLM)**: Paste your own NVIDIA API key under **Settings & Engines** to handle full PRDs and long conversational specs. The key stays only in your active browser session (`st.session_state`).
  - **Optional Local Ollama**: Automatically detects local **Ollama** (`http://localhost:11434`) and installed models (including **IBM Granite** when present).
- **Built-In Prompt Format Guide**:
  - Collapsible syntax reference with one-click example prompts, Unicode arrow (`→`) support, and a smart nudge banner when a long/PRD-style prompt would work better in LLM mode.
- **Dedicated LaTeX / TikZ Workbench**:
  - Syntax-highlighted display, editable `.tex` source, clipboard copy, `.tex` download, structural error detection/explanation, **Auto-Fix**, and real local compilation (`pdflatex`, `xelatex`, `lualatex`, `tectonic`) when installed.
- **Editable Canvas & Customizable Templates**:
  - Live node label/shape/role editor, relationship editor, layout direction switch (`TD`, `LR`, `BT`, `RL`), 5 visual themes, bidirectional Mermaid source sync, and **10 customizable templates** (including configurable Evaluation Gate thresholds for ML pipelines):
    - Machine Learning Workflow, Deep Learning Architecture, CNN Architecture, RAG Pipeline, Agentic AI Workflow, Software Architecture, Database ER Diagram, Research Methodology, SDLC, and Data Processing Pipeline.
- **Multi-Format Code & Exports**:
  - **Mermaid (`.mmd`)**, **Graphviz DOT**, **LaTeX/TikZ (`.tex`)**, vector **SVG**, high-DPI **PNG** (with optional transparent background), and **PDF**.
- **Local & Persistent Storage**:
  - Browser-based **`IndexedDB`** persistence with a scrollable project history sidebar (works directly on the live web app and keeps history on your device) plus **SQLite** (`data/diagramai.db`) for local runs.
  - *Note: `IndexedDB` history is origin-locked to the browser domain—switching between `*.vercel.app` and a custom domain starts a fresh local history.*

---

## Prompt Format Guide

For the fastest and cleanest results with the **Rule-Based Engine**, skip conversational filler (`Create a diagram...`, `Non-functional requirements...`) and list components and connections directly (both `->` and `→` are supported):

- **Flowchart**:
  ```text
  Start → Step → Decision: Valid? → Yes: Next → End; No: Retry → End
  ```
- **System Architecture**:
  ```text
  Client → API Gateway → Auth Service, Order Service → DB, Cache
  ```
- **ER Diagram**:
  ```text
  entities: Student (student_id, name), Course (course_id, title). Student enrolls in Course.
  ```

For full PRDs or multi-section natural-language specifications, switch to the **NVIDIA AI Engine** (or local **Ollama**) in **Settings & Engines**.

---

## Technology Stack

- **Frontend / UI**: Python, Streamlit, Streamlit HTML Components, Custom CSS (Light & Dark themes)
- **Layout & Rendering**: Pure-Python hierarchical/sequence/grid layout engine, 2D Vector SVG renderer, **Three.js** WebGL 3D scene viewer, Pillow high-DPI PNG/PDF renderer, Graphviz DOT generation
- **AI / Parsing**: Deterministic Rule-Based NLP Parser & Entity/Relationship Extractor + optional **NVIDIA AI Engine** (session-scoped API key) + optional local **Ollama** (`http://localhost:11434`, IBM Granite compatible)
- **Storage**: Browser **`IndexedDB`** (web deployment / fallback) + **SQLite** (`data/diagramai.db`, local runs)

---

## System Architecture

```text
Natural Language Prompt / Structured Syntax
   │
   ▼
PromptParser ──► Diagram Type Detection (15 types)
   │
   ▼
AIService ──► [Engine Selection]
   │                 ├── NVIDIA AI Engine (Optional, session-only key)
   │                 ├── Local Ollama (If running & model installed)
   │                 └── Rule-Based EntityExtractor (Default)
   ▼
MermaidGenerator + TikZGenerator + DOT
   │
   ▼
ValidationService (Check + Auto-Fix)
   │
   ▼
LayoutService (Coordinates + 2D Vector SVG + 3D WebGL Scene)
   │
   ▼
ExportService (PNG / SVG / PDF / .mmd / .tex) & Storage (IndexedDB / SQLite)
```

---

## Live Demo & Local Installation

### Option 1: Use Live in Browser (No Setup)

Visit **[https://diagram-ai-final.vercel.app/](https://diagram-ai-final.vercel.app/)** — no download, login, or API key required.

### Option 2: One-Click Windows Launcher

Double-click **`start.bat`** (or run `start.bat` from Command Prompt / PowerShell). It checks Python, creates `.venv` if needed, installs dependencies from `requirements.txt`, starts Streamlit on port `8501`, and opens `http://localhost:8501`.

### Option 3: Manual Local Installation

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open your browser to `http://localhost:8501`. After dependencies are installed, local operation with the Rule-Based Engine requires **no internet access** and **no API keys**.

---

## Optional LLM Setup (NVIDIA API or Local Ollama)

DiagramAI works fully without any LLM configured. To enable AI-powered parsing for long conversational prompts or PRDs:

- **NVIDIA AI Engine (Live Web or Local)**: Open **Settings & Engines**, paste your NVIDIA API key into the password field, and switch the active engine. Your key is stored only in `st.session_state` for your current session.
- **Local Ollama & IBM Granite (Local Only)**:
  1. Download and install Ollama from [https://ollama.com/download](https://ollama.com/download).
  2. Start Ollama locally (`ollama serve`).
  3. Pull a local model of your choice (DiagramAI never downloads models automatically):
     ```powershell
     ollama pull granite3.2:2b
     ```
  4. Click **Refresh Engine** in the DiagramAI sidebar or **Settings & Engines**.

---

## Rule-Based Engine Details

When no LLM engine is active:
- `PromptParser` classifies the prompt across all 15 diagram types using weighted phrase, keyword, and structural pattern scoring.
- `EntityExtractor` parses clauses, chains (`->`, `→`, `from ... to ...`, numbered steps), decision branches (`Decision:`, `Yes:`, `No:`), loopbacks (`loop back to`), ER entities & parenthetical attributes with foreign keys, UML class members, sequence actors/messages, neural layers, and system components.
- The sidebar and workspace clearly display **Rule-Based Engine Active**.

---

## LaTeX Compilation Setup

The **LaTeX / TikZ Workbench** generates valid standalone `.tex` files ready for Overleaf, TeXstudio, or local compilation. To compile PDFs directly inside DiagramAI on Windows:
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
- **Long PRD prompt produces boxed requirement sentences**: Switch to the **NVIDIA AI Engine** in **Settings & Engines**, or condense the prompt to `Component A -> Component B, Component C -> Database` syntax when using the Rule-Based Engine.
- **Project history missing after switching domains**: Browser `IndexedDB` storage is origin-locked, so projects saved on `*.vercel.app` do not carry over to a custom domain or `localhost`.
- **LaTeX Compile reports missing compiler**: Install MiKTeX or TeX Live and restart your terminal so `PATH` updates take effect.
- **Transparent PNG check**: Enable **Transparent Background** in the Export panel before clicking **Download PNG** or **Download SVG**.
