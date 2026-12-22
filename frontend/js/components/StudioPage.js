// Studio Workspace – Hero, Prompt Editor, 3D/2D Preview, Live Editors, and Multi-Format Export
import { api } from "../api.js";
import { Diagram3DViewer } from "../three-scene.js";
import { copyToClipboard, h, highlightCode, triggerBlobDownload } from "../utils.js";
import { ErInspector } from "./ErInspector.js";
import { SvgViewer } from "./SvgViewer.js";

const { useEffect, useState } = window.React;

const NODE_SHAPES = ["rect", "round", "diamond", "cylinder", "er_entity", "class_box", "actor", "layer"];
const NODE_ROLES = ["process", "terminal", "decision", "data", "actor", "layer"];
const EDGE_STYLES = ["solid", "dashed", "bidirectional", "inheritance"];

const TRY_EXAMPLES = [
  {
    title: "Admission Flowchart",
    prompt: "Start -> Online Application -> Document Verification -> Decision: Eligible? -> Yes: Entrance Test -> Interview -> Fee Payment -> Enrollment -> End; No: Notify Rejection -> End",
  },
  {
    title: "E-Commerce Architecture",
    prompt: "Web Client, Mobile App -> API Gateway -> Auth Service, Catalog Service, Order Service, Payment Service -> PostgreSQL, Redis Cache",
  },
  {
    title: "Hospital ER",
    prompt: "Hospital Management ER diagram with entities: Patient (patient_id, full_name, dob), Doctor (doctor_id, name, specialization), Appointment (appt_id, patient_id, doctor_id, status). Patient books Appointment with Doctor.",
  },
  {
    title: "ML Pipeline",
    prompt: "Load Dataset -> Preprocessing -> Feature Engineering -> Model Training -> Decision: Accuracy >= 90%? -> Yes: Deploy Model -> End; No: Tune Hyperparameters -> loop back to Model Training",
  },
];

function sanitizeIdLocal(text) {
  const cleaned = String(text || "").trim().replace(/[^A-Za-z0-9_]/g, "_").replace(/_+/g, "_").replace(/^_+|_+$/g, "");
  if (!cleaned) return "N1";
  return /^\d/.test(cleaned) ? `N_${cleaned}` : cleaned.slice(0, 40);
}

export function StudioPage({
  appInfo,
  diagramTypes,
  directions,
  themes,
  examplePrompts,
  settings,
  nvidiaApiKey,
  uiTheme,
  projectId,
  projectName,
  onChangeProjectName,
  promptText,
  onChangePromptText,
  selectedDiagramType,
  onChangeDiagramType,
  diagramTheme,
  onChangeDiagramTheme,
  currentDiagram,
  onUpdateDiagram,
  onSaveProject,
  onOpenLatexWorkbench,
  onExportRecorded,
  addToast,
}) {
  const [promptAnalysis, setPromptAnalysis] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [activeTab, setActiveTab] = useState("3d");
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [selectedEdgeIdx, setSelectedEdgeIdx] = useState(null);

  // Node & Edge editor local draft
  const [draftNodes, setDraftNodes] = useState([]);
  const [draftEdges, setDraftEdges] = useState([]);
  const [newNodeLabel, setNewNodeLabel] = useState("");
  const [newNodeShape, setNewNodeShape] = useState("rect");
  const [newEdgeSrc, setNewEdgeSrc] = useState("");
  const [newEdgeDst, setNewEdgeDst] = useState("");
  const [newEdgeLbl, setNewEdgeLbl] = useState("");

  // Mermaid draft
  const [mermaidDraft, setMermaidDraft] = useState("");

  // Export state
  const [exportDpi, setExportDpi] = useState(settings?.export_dpi || 220);
  const [transparentExport, setTransparentExport] = useState(!!settings?.transparent_export);
  const [showRasterPreview, setShowRasterPreview] = useState(false);
  const [rasterPreviewSrc, setRasterPreviewSrc] = useState("");
  const [loadingPreview, setLoadingPreview] = useState(false);

  useEffect(() => {
    setExportDpi(settings?.export_dpi || 220);
    setTransparentExport(!!settings?.transparent_export);
  }, [settings]);

  useEffect(() => {
    if (currentDiagram) {
      setDraftNodes((currentDiagram.nodes || []).map((n) => ({ ...n })));
      setDraftEdges((currentDiagram.edges || []).map((e) => ({ ...e })));
      setMermaidDraft(currentDiagram.mermaid_code || "");
      const ids = (currentDiagram.nodes || []).map((n) => n.id);
      setNewEdgeSrc(ids[0] || "");
      setNewEdgeDst(ids[1] || ids[0] || "");
    } else {
      setDraftNodes([]);
      setDraftEdges([]);
      setMermaidDraft("");
      setSelectedNodeId(null);
    }
    setRasterPreviewSrc("");
  }, [currentDiagram]);

  // Debounced live prompt analysis
  useEffect(() => {
    if (!promptText || !promptText.trim()) {
      setPromptAnalysis(null);
      return;
    }
    const timer = setTimeout(() => {
      api.analyzePrompt(promptText).then((res) => {
        if (!res.empty) setPromptAnalysis(res);
      }).catch(() => {});
    }, 240);
    return () => clearTimeout(timer);
  }, [promptText]);

  // Load raster PNG preview when expanded
  useEffect(() => {
    if (!showRasterPreview || !currentDiagram) return;
    let active = true;
    setLoadingPreview(true);
    api.exportDiagram("png", {
      diagram: currentDiagram,
      theme: diagramTheme,
      dpi: exportDpi,
      transparent: transparentExport,
      project_id: projectId,
      project_name: projectName,
      record: false,
      as_base64: true,
    }).then((res) => {
      if (active && res.data_base64) {
        setRasterPreviewSrc(`data:image/png;base64,${res.data_base64}`);
      }
    }).catch((err) => {
      if (active) addToast(err.message, "error");
    }).finally(() => {
      if (active) setLoadingPreview(false);
    });
    return () => { active = false; };
  }, [showRasterPreview, currentDiagram, diagramTheme, exportDpi, transparentExport]);

  const handleGenerate = async () => {
    const trimmed = (promptText || "").trim();
    if (!trimmed) {
      addToast("Please enter a natural-language description or pick an example prompt first.", "warning");
      return;
    }
    setGenerating(true);
    try {
      const res = await api.generateDiagram({
        prompt: trimmed,
        diagram_type: selectedDiagramType,
        direction: selectedDiagramType === "Auto-Detect" ? "Auto" : (currentDiagram?.direction || settings?.default_direction || "TD"),
        theme: diagramTheme,
        engine_preference: settings?.engine_preference || "rule_based",
        preferred_model: settings?.preferred_model || "auto",
        nvidia_api_key: settings?.engine_preference === "nvidia_api" ? nvidiaApiKey : undefined,
      });
      const diag = res.diagram;
      onUpdateDiagram(diag, { suggestName: projectName === "Untitled Diagram" || !projectName ? diag.title : projectName });
      setSelectedNodeId(null);
      if (diag.fallback_warning) {
        addToast(diag.fallback_warning, "warning");
      } else {
        const engineNote = diag.engine_used === "nvidia_api"
          ? `NVIDIA AI Engine (${diag.model_name})`
          : diag.engine_used === "local_llm"
          ? `Local LLM (${diag.model_name})`
          : "Rule-Based Structural Engine";
        addToast(`Generated ${diag.diagram_type} via ${engineNote}.`, "success");
      }
    } catch (err) {
      addToast(err.message, "error");
    } finally {
      setGenerating(false);
    }
  };

  const recompileDiagram = async (updatedDiagram, targetTheme = diagramTheme) => {
    try {
      const res = await api.compileDiagram(updatedDiagram, targetTheme);
      onUpdateDiagram(res.diagram);
      return res.diagram;
    } catch (err) {
      addToast(err.message, "error");
      return null;
    }
  };

  const handleQuickNodeEdit = async (nodeId, patch) => {
    if (!currentDiagram) return;
    const nextNodes = (currentDiagram.nodes || []).map((n) => (n.id === nodeId ? { ...n, ...patch } : n));
    const compiled = await recompileDiagram({ ...currentDiagram, nodes: nextNodes });
    if (compiled) addToast(`Updated node ${nodeId}.`, "success");
  };

  const handleAddNode = async () => {
    if (!currentDiagram || !newNodeLabel.trim()) return;
    const used = new Set(draftNodes.map((n) => n.id));
    let nid = sanitizeIdLocal(newNodeLabel);
    while (used.has(nid)) nid = `${nid}_${used.size + 1}`;
    const addedNode = { id: nid, label: newNodeLabel.trim(), shape: newNodeShape, role: "process", attributes: [], methods: [], group: "" };
    const nextNodes = [...draftNodes, addedNode];
    const nextEdges = [...draftEdges];
    if (nextNodes.length >= 2) {
      nextEdges.push({ source: nextNodes[nextNodes.length - 2].id, target: nid, label: "", style: "solid" });
    }
    setNewNodeLabel("");
    const compiled = await recompileDiagram({ ...currentDiagram, nodes: nextNodes, edges: nextEdges });
    if (compiled) addToast("Node added and diagram regenerated.", "success");
  };

  const handleAddEdge = async () => {
    if (!currentDiagram || !newEdgeSrc || !newEdgeDst) return;
    const nextEdges = [...draftEdges, { source: newEdgeSrc, target: newEdgeDst, label: newEdgeLbl.trim(), style: "solid" }];
    setNewEdgeLbl("");
    const compiled = await recompileDiagram({ ...currentDiagram, nodes: draftNodes, edges: nextEdges });
    if (compiled) addToast("Relationship added.", "success");
  };

  const handleApplyNodeEdgeEdits = async () => {
    if (!currentDiagram) return;
    const cleanedNodes = draftNodes.map((n) => ({ ...n, label: (n.label || "").trim() || n.id }));
    const compiled = await recompileDiagram({ ...currentDiagram, nodes: cleanedNodes, edges: draftEdges });
    if (compiled) addToast("Diagram updated from node & relationship edits.", "success");
  };

  const handleSyncMermaid = async () => {
    if (!currentDiagram) return;
    try {
      const res = await api.syncMermaid({
        mermaid_code: mermaidDraft,
        title: currentDiagram.title,
        diagram_type: currentDiagram.diagram_type,
        theme: diagramTheme,
        engine_used: currentDiagram.engine_used,
      });
      onUpdateDiagram(res.diagram);
      addToast("Mermaid validated & 3D/2D diagram synced!", "success");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleAutoFixMermaid = async () => {
    try {
      const res = await api.validateMermaid(mermaidDraft);
      setMermaidDraft(res.fixed_code || mermaidDraft);
      addToast(res.auto_fixed ? "Mermaid syntax repaired." : "Mermaid syntax is valid.", "info");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleExport = async (fmt) => {
    if (!currentDiagram) return;
    try {
      const { blob, filename, recordWarning } = await api.exportDiagram(fmt, {
        diagram: currentDiagram,
        theme: diagramTheme,
        dpi: exportDpi,
        transparent: transparentExport,
        project_id: projectId,
        project_name: projectName,
        record: true,
      });
      triggerBlobDownload(blob, filename);
      await onExportRecorded?.();
      if (recordWarning) {
        addToast(`${fmt.toUpperCase()} exported, but export history failed to record: ${recordWarning}`, "warning");
      } else {
        addToast(`${fmt.toUpperCase()} exported (${filename}).`, "success");
      }
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", gap: "18px" } },

    // Hero Header
    h(
      "div",
      { className: "hero-banner" },
      h(
        "div",
        { className: "hero-left" },
        appInfo?.has_logo && h("img", { src: "/assets/diagramai_logo.png", alt: "DiagramAI", className: "hero-logo" }),
        h(
          "div",
          null,
          h("h1", { className: "hero-title" }, appInfo?.name || "DiagramAI"),
          h("div", { className: "hero-subtitle" }, appInfo?.subtitle || "AI-Powered Diagram Generator for Academic Research")
        )
      ),
      h(
        "div",
        { className: "hero-badges" },
        h("span", { className: "badge badge-accent" }, "🧊 Interactive 3D WebGL"),
        h("span", { className: "badge badge-neutral" }, "15 Diagram Types · Mermaid + LaTeX/TikZ · SVG/PNG/PDF")
      )
    ),

    // Top Workspace Action Bar
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "top-bar-grid" },
        h("div", null,
          h("label", { className: "label" }, "Project Name"),
          h("input", {
            className: "input",
            value: projectName,
            onChange: (e) => onChangeProjectName(e.target.value),
            placeholder: "Name used for SQLite & exported files",
          })
        ),
        h("div", null,
          h("label", { className: "label" }, "Diagram Type"),
          h(
            "select",
            {
              className: "select",
              value: selectedDiagramType,
              onChange: (e) => onChangeDiagramType(e.target.value),
            },
            ["Auto-Detect", ...(diagramTypes || [])].map((t) => h("option", { key: t, value: t }, t))
          )
        ),
        h("button", { className: "btn", onClick: onSaveProject }, "💾 Save Project"),
        h(
          "button",
          {
            className: "btn",
            disabled: !currentDiagram,
            onClick: () => handleExport("svg"),
          },
          "⬇ Export SVG"
        )
      )
    ),

    // Prompt Editor Card
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "card-header" },
        h("h3", { className: "card-title" }, "Describe Your Diagram"),
        currentDiagram &&
          h(
            "span",
            {
              className:
                currentDiagram.engine_used === "local_llm" || currentDiagram.engine_used === "nvidia_api"
                  ? "badge badge-llm"
                  : "badge badge-rule",
            },
            currentDiagram.engine_used === "nvidia_api"
              ? `NVIDIA AI: ${currentDiagram.model_name}`
              : currentDiagram.engine_used === "local_llm"
              ? `Local LLM: ${currentDiagram.model_name}`
              : "Rule-Based Generation"
          )
      ),
      h(
        "div",
        { className: "chip-row", style: { marginTop: 0, marginBottom: "8px", alignItems: "center" } },
        h("span", { style: { fontSize: "0.75rem", color: "var(--text-muted)", fontWeight: 600, marginRight: "4px" } }, "Try Example:"),
        TRY_EXAMPLES.map((ex) =>
          h(
            "button",
            {
              key: ex.title,
              className: "chip",
              title: ex.prompt,
              onClick: () => {
                onChangePromptText(ex.prompt);
                onChangeDiagramType("Auto-Detect");
                if (projectName === "Untitled Diagram" || !projectName) {
                  onChangeProjectName(ex.title);
                }
              },
            },
            ex.title
          )
        )
      ),
      h("textarea", {
        className: "textarea",
        rows: 4,
        placeholder: "Describe entities, steps, actors, decisions, layers, or relationships in plain English...",
        value: promptText,
        onChange: (e) => onChangePromptText(e.target.value),
        onKeyDown: (e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") handleGenerate();
        },
      }),

      (() => {
        const isRuleBasedActive = (settings?.engine_preference || "rule_based") === "rule_based";
        const trimmed = (promptText || "").trim();
        const wordCount = trimmed ? trimmed.split(/\s+/).length : 0;
        const hasMarkdownOrList =
          /^#{2,3}\s/m.test(trimmed) || /(?:^|\n)\s*(?:\d+\.|[-*])\s+/m.test(trimmed);
        if (!isRuleBasedActive || (wordCount <= 75 && !hasMarkdownOrList)) return null;
        return h(
          "div",
          { className: "alert alert-info", style: { marginTop: "10px", marginBottom: "6px", fontSize: "0.82rem" } },
          "Heads up: The Rule-Based Engine works best with short component lists or ",
          h("code", null, "A -> B"),
          " syntax. For full PRDs or conversational specs, try switching to the ",
          h("strong", null, "NVIDIA AI Engine"),
          " in ",
          h("strong", null, "Settings & Engines"),
          "."
        );
      })(),

      h("div", { style: { fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "10px" } }, "Example Prompts (click to load):"),
      h(
        "div",
        { className: "chip-row" },
        (examplePrompts || []).map((ex, idx) =>
          h(
            "button",
            {
              key: idx,
              className: "chip",
              title: ex.prompt,
              onClick: () => {
                onChangePromptText(ex.prompt);
                onChangeDiagramType("Auto-Detect");
                if (projectName === "Untitled Diagram" || !projectName) {
                  onChangeProjectName(ex.title);
                }
              },
            },
            ex.title
          )
        )
      ),

      promptAnalysis &&
        !promptAnalysis.empty &&
        h(
          "div",
          { style: { fontSize: "0.8rem", color: "var(--text-secondary)", marginBottom: "10px" } },
          "Suggested type: ",
          h("strong", null, promptAnalysis.detected_type),
          ` (${Math.round((promptAnalysis.confidence || 0.8) * 100)}% match) · Other fits: ${(promptAnalysis.suggested_types || []).slice(1, 3).join(", ")}`
        ),

      h(
        "div",
        { style: { display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" } },
        h(
          "button",
          { className: "btn btn-primary", disabled: generating, onClick: handleGenerate },
          generating ? "⏳ Running 10-Stage Pipeline..." : "✨ Generate 3D & Vector Diagram"
        ),
        h(
          "button",
          {
            className: "btn",
            onClick: () => onChangePromptText(""),
          },
          "🧹 Clear Prompt"
        ),
        h("span", { style: { fontSize: "0.75rem", color: "var(--text-muted)", marginLeft: "auto" } }, "Tip: Press Ctrl + Enter to generate")
      ),

      h(
        "details",
        { className: "format-guide-expander" },
        h("summary", { className: "format-guide-summary" }, "📘 Prompt Format Guide"),
        h(
          "div",
          { className: "format-guide-body" },
          h(
            "div",
            { className: "format-guide-row" },
            h("strong", null, "Flowchart: "),
            h("code", null, "Start -> Step -> Decision: Valid? -> Yes: Next -> End; No: Retry -> End")
          ),
          h(
            "div",
            { className: "format-guide-row" },
            h("strong", null, "System Architecture: "),
            h("code", null, "Client -> API Gateway -> Auth Service, Order Service -> DB, Cache")
          ),
          h(
            "div",
            { className: "format-guide-row" },
            h("strong", null, "ER Diagram: "),
            h("code", null, "entities: Student (student_id, name), Course (course_id, title). Student enrolls in Course.")
          ),
          h(
            "div",
            { style: { fontSize: "0.76rem", color: "var(--text-muted)", marginTop: "6px" } },
            "Tip: Skip filler phrases (",
            h("code", null, "Create a diagram..."),
            ", ",
            h("code", null, "Non-functional requirements..."),
            ") — just list components and connections."
          )
        )
      ),

      currentDiagram?.pipeline_steps?.length > 0 &&
        h(
          "div",
          { className: "pipeline-track" },
          currentDiagram.pipeline_steps.map((step, i) =>
            h("span", { key: i, className: "pipeline-pill" }, `✓ ${step}`)
          )
        )
    ),

    // Main Preview & Editing Workspace
    !currentDiagram
      ? h(
          "div",
          { className: "card", style: { textAlign: "center", padding: "48px 24px" } },
          h("div", { style: { fontSize: "2.4rem", marginBottom: "8px" } }, "◈"),
          h("h3", { style: { margin: "0 0 8px 0" } }, "Ready to Generate Your 3D Academic Diagram"),
          h("p", { style: { margin: "0 auto", maxWidth: "560px", color: "var(--text-secondary)", fontSize: "0.9rem" } },
            "Enter a natural-language description above or pick an example prompt to generate an interactive 3D WebGL scene, vector SVG, validated Mermaid syntax, and publication-ready LaTeX/TikZ code."
          )
        )
      : h(
          "div",
          { className: "card" },
          // Quick Controls & Metrics
          h(
            "div",
            { style: { display: "grid", gridTemplateColumns: "1.3fr 1.3fr 1.2fr 0.8fr 0.8fr", gap: "12px", marginBottom: "14px" } },
            h("div", null,
              h("label", { className: "label" }, "Direction"),
              h(
                "select",
                {
                  className: "select",
                  value: currentDiagram.direction,
                  onChange: async (e) => {
                    const nextDir = e.target.value;
                    await recompileDiagram({ ...currentDiagram, direction: nextDir });
                  },
                },
                Object.entries(directions || {}).map(([lbl, code]) =>
                  h("option", { key: code, value: code }, lbl)
                )
              )
            ),
            h("div", null,
              h("label", { className: "label" }, "Diagram Theme"),
              h(
                "select",
                {
                  className: "select",
                  value: diagramTheme,
                  onChange: async (e) => {
                    const nextTheme = e.target.value;
                    onChangeDiagramTheme(nextTheme);
                    await recompileDiagram(currentDiagram, nextTheme);
                  },
                },
                Object.keys(themes || {}).map((tName) => h("option", { key: tName, value: tName }, tName))
              )
            ),
            h("div", null,
              h("label", { className: "label" }, "Mode / Notation"),
              h(
                "div",
                { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
                h(
                  "button",
                  {
                    className: `btn btn-sm ${activeTab === "svg" ? "btn-primary" : ""}`,
                    onClick: async () => {
                      await recompileDiagram({ ...currentDiagram, visualization_mode: "academic" });
                      setActiveTab("svg");
                    },
                  },
                  "📄 Academic"
                ),
                h(
                  "button",
                  {
                    className: `btn btn-sm ${activeTab === "3d" ? "btn-primary" : ""}`,
                    onClick: async () => {
                      await recompileDiagram({ ...currentDiagram, visualization_mode: "exploration" });
                      setActiveTab("3d");
                    },
                  },
                  "🧊 Explore 3D"
                ),
                currentDiagram.diagram_type === "Entity Relationship Diagram" &&
                  h(
                    "select",
                    {
                      className: "select",
                      style: { padding: "4px 8px", fontSize: "0.75rem" },
                      value: currentDiagram.er_notation || "crows_foot",
                      onChange: async (e) => {
                        await recompileDiagram({ ...currentDiagram, er_notation: e.target.value, visualization_mode: "academic" });
                        setActiveTab("svg");
                      },
                    },
                    h("option", { value: "crows_foot" }, "Crow's Foot"),
                    h("option", { value: "chen" }, "Chen ER")
                  )
              )
            ),
            h("div", { className: "metric-card" },
              h("div", { className: "metric-label" }, "Nodes"),
              h("div", { className: "metric-value" }, (currentDiagram.nodes || []).length)
            ),
            h("div", { className: "metric-card" },
              h("div", { className: "metric-label" }, "Edges"),
              h("div", { className: "metric-value" }, (currentDiagram.edges || []).length)
            )
          ),

          currentDiagram.fallback_warning &&
            h("div", { className: "alert alert-warning" }, currentDiagram.fallback_warning),

          currentDiagram.validation_warnings?.length > 0
            ? h("div", { className: "alert alert-warning" }, `Validation notes: ${currentDiagram.validation_warnings.join(" | ")}`)
            : currentDiagram.auto_corrected
            ? h("div", { className: "alert alert-info" }, "Syntax was automatically validated and repaired.")
            : null,

          // Workspace Tabs
          h(
            "div",
            { className: "tabs-bar" },
            [
              { id: "3d", label: "🧊 3D Interactive Scene" },
              { id: "svg", label: "🖼️ 2D Vector SVG" },
              { id: "nodes", label: "✏️ Edit Nodes & Edges" },
              { id: "mermaid", label: "🔀 Mermaid Source" },
              { id: "tikz", label: "📐 LaTeX / TikZ" },
              { id: "dot", label: "🕸️ Graphviz DOT" },
            ].map((t) =>
              h(
                "button",
                {
                  key: t.id,
                  className: `tab-btn ${activeTab === t.id ? "active" : ""}`,
                  onClick: () => setActiveTab(t.id),
                },
                t.label
              )
            )
          ),

          // Tab 1: 3D Interactive Scene
          activeTab === "3d" &&
            h(Diagram3DViewer, {
              diagram: currentDiagram,
              theme: themes?.[diagramTheme],
              uiTheme,
              selectedNodeId,
              onSelectNode: setSelectedNodeId,
              onQuickEditNode: handleQuickNodeEdit,
              onSnapshotExport: async (filename) => {
                try {
                  await api.recordExport({
                    project_id: projectId ?? null,
                    project_name: projectName || currentDiagram?.title || "diagram",
                    export_format: "3D PNG",
                    file_path: filename,
                  });
                  await onExportRecorded?.();
                  addToast(`3D PNG exported (${filename}).`, "success");
                } catch (err) {
                  addToast(`3D PNG exported, but failed to record export: ${err.message}`, "warning");
                }
              },
            }),

          // Tab 2: 2D Vector SVG
          activeTab === "svg" &&
            h(
              "div",
              null,
              h(SvgViewer, {
                svgContent: currentDiagram.svg_content,
                height: 530,
                selectedEntityId: selectedNodeId,
                selectedEdgeIdx,
                onSelectEntity: setSelectedNodeId,
                onSelectEdge: setSelectedEdgeIdx,
              }),
              h(ErInspector, {
                diagram: currentDiagram,
                selectedEntityId: selectedNodeId,
                selectedEdgeIdx,
                onSelectEntity: setSelectedNodeId,
                onSelectEdge: setSelectedEdgeIdx,
                onClear: () => {
                  setSelectedNodeId(null);
                  setSelectedEdgeIdx(null);
                },
              })
            ),

          // Tab 3: Edit Nodes & Edges
          activeTab === "nodes" &&
            h(
              "div",
              null,
              h("p", { style: { fontSize: "0.84rem", color: "var(--text-secondary)", marginTop: 0 } },
                "Edit node labels, shapes, roles, or relationships directly and click Apply Node & Edge Changes to regenerate 3D, SVG, Mermaid, and TikZ."
              ),
              draftNodes.map((node, idx) =>
                h(
                  "div",
                  { key: node.id, className: "editor-row node-row" },
                  h("div", null,
                    h("label", { className: "label" }, "ID"),
                    h(
                      "div",
                      { className: "node-id-value", title: node.id },
                      h("span", { className: "node-id-text" }, node.id)
                    )
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Label"),
                    h("input", {
                      className: "input",
                      value: node.label,
                      onChange: (e) => {
                        const val = e.target.value;
                        setDraftNodes((prev) => prev.map((n, i) => (i === idx ? { ...n, label: val } : n)));
                      },
                    })
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Shape"),
                    h(
                      "select",
                      {
                        className: "select",
                        value: node.shape,
                        onChange: (e) => {
                          const val = e.target.value;
                          setDraftNodes((prev) => prev.map((n, i) => (i === idx ? { ...n, shape: val } : n)));
                        },
                      },
                      NODE_SHAPES.map((s) => h("option", { key: s, value: s }, s))
                    )
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Role"),
                    h(
                      "select",
                      {
                        className: "select",
                        value: node.role,
                        onChange: (e) => {
                          const val = e.target.value;
                          setDraftNodes((prev) => prev.map((n, i) => (i === idx ? { ...n, role: val } : n)));
                        },
                      },
                      NODE_ROLES.map((r) => h("option", { key: r, value: r }, r))
                    )
                  ),
                  h(
                    "button",
                    {
                      className: "btn btn-danger btn-sm",
                      disabled: draftNodes.length <= 1,
                      onClick: () => {
                        setDraftNodes((prev) => prev.filter((_, i) => i !== idx));
                        setDraftEdges((prev) => prev.filter((ed) => ed.source !== node.id && ed.target !== node.id));
                      },
                    },
                    "🗑"
                  )
                )
              ),

              h(
                "div",
                { className: "card", style: { marginTop: "12px", marginBottom: "14px", background: "var(--bg-subtle)" } },
                h("strong", { style: { fontSize: "0.86rem" } }, "➕ Add Node"),
                h(
                  "div",
                  { style: { display: "grid", gridTemplateColumns: "2fr 1fr auto", gap: "10px", marginTop: "8px" } },
                  h("input", {
                    className: "input",
                    placeholder: "New node label...",
                    value: newNodeLabel,
                    onChange: (e) => setNewNodeLabel(e.target.value),
                  }),
                  h(
                    "select",
                    { className: "select", value: newNodeShape, onChange: (e) => setNewNodeShape(e.target.value) },
                    ["rect", "round", "diamond", "cylinder", "layer"].map((s) => h("option", { key: s, value: s }, s))
                  ),
                  h("button", { className: "btn btn-sm", onClick: handleAddNode }, "Add Node")
                )
              ),

              h("h4", { style: { margin: "12px 0 8px 0" } }, "Relationships"),
              draftEdges.map((edge, idx) =>
                h(
                  "div",
                  { key: idx, className: "editor-row edge-row" },
                  h("div", null,
                    h("label", { className: "label" }, "From"),
                    h(
                      "select",
                      {
                        className: "select",
                        value: edge.source,
                        onChange: (e) => {
                          const v = e.target.value;
                          setDraftEdges((prev) => prev.map((ed, i) => (i === idx ? { ...ed, source: v } : ed)));
                        },
                      },
                      draftNodes.map((n) => h("option", { key: n.id, value: n.id }, `${n.id} (${n.label})`))
                    )
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "To"),
                    h(
                      "select",
                      {
                        className: "select",
                        value: edge.target,
                        onChange: (e) => {
                          const v = e.target.value;
                          setDraftEdges((prev) => prev.map((ed, i) => (i === idx ? { ...ed, target: v } : ed)));
                        },
                      },
                      draftNodes.map((n) => h("option", { key: n.id, value: n.id }, `${n.id} (${n.label})`))
                    )
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Label"),
                    h("input", {
                      className: "input",
                      value: edge.label,
                      onChange: (e) => {
                        const v = e.target.value;
                        setDraftEdges((prev) => prev.map((ed, i) => (i === idx ? { ...ed, label: v } : ed)));
                      },
                    })
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Style"),
                    h(
                      "select",
                      {
                        className: "select",
                        value: edge.style,
                        onChange: (e) => {
                          const v = e.target.value;
                          setDraftEdges((prev) => prev.map((ed, i) => (i === idx ? { ...ed, style: v } : ed)));
                        },
                      },
                      EDGE_STYLES.map((st) => h("option", { key: st, value: st }, st))
                    )
                  ),
                  h(
                    "button",
                    {
                      className: "btn btn-danger btn-sm",
                      onClick: () => setDraftEdges((prev) => prev.filter((_, i) => i !== idx)),
                    },
                    "🗑"
                  )
                )
              ),

              draftNodes.length >= 2 &&
                h(
                  "div",
                  { className: "card", style: { marginTop: "10px", marginBottom: "14px", background: "var(--bg-subtle)" } },
                  h("strong", { style: { fontSize: "0.86rem" } }, "➕ Add Relationship"),
                  h(
                    "div",
                    { style: { display: "grid", gridTemplateColumns: "1fr 1fr 1.4fr auto", gap: "10px", marginTop: "8px" } },
                    h(
                      "select",
                      { className: "select", value: newEdgeSrc, onChange: (e) => setNewEdgeSrc(e.target.value) },
                      draftNodes.map((n) => h("option", { key: n.id, value: n.id }, `${n.id} (${n.label})`))
                    ),
                    h(
                      "select",
                      { className: "select", value: newEdgeDst, onChange: (e) => setNewEdgeDst(e.target.value) },
                      draftNodes.map((n) => h("option", { key: n.id, value: n.id }, `${n.id} (${n.label})`))
                    ),
                    h("input", {
                      className: "input",
                      placeholder: "Edge label (optional)...",
                      value: newEdgeLbl,
                      onChange: (e) => setNewEdgeLbl(e.target.value),
                    }),
                    h("button", { className: "btn btn-sm", onClick: handleAddEdge }, "Add Edge")
                  )
                ),

              h("button", { className: "btn btn-primary", onClick: handleApplyNodeEdgeEdits }, "🔄 Apply Node & Edge Changes")
            ),

          // Tab 4: Mermaid Source
          activeTab === "mermaid" &&
            h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "10px" } },
              h(
                "div",
                { style: { display: "flex", justifyContent: "space-between", alignItems: "center" } },
                h("strong", { style: { fontSize: "0.88rem" } }, "Editable Mermaid Source"),
                h(
                  "button",
                  {
                    className: "btn btn-sm",
                    onClick: async () => {
                      await copyToClipboard(mermaidDraft);
                      addToast("Copied Mermaid source.", "success");
                    },
                  },
                  "📋 Copy Mermaid"
                )
              ),
              h("textarea", {
                className: "textarea code-textarea",
                rows: 13,
                wrap: "off",
                spellCheck: false,
                value: mermaidDraft,
                onChange: (e) => setMermaidDraft(e.target.value),
              }),
              h(
                "div",
                { style: { display: "flex", gap: "10px", flexWrap: "wrap" } },
                h("button", { className: "btn btn-primary", onClick: handleSyncMermaid }, "✓ Validate & Sync Preview from Mermaid"),
                h("button", { className: "btn", onClick: handleAutoFixMermaid }, "🔧 Auto-Fix Mermaid Syntax")
              )
            ),

          // Tab 5: LaTeX / TikZ
          activeTab === "tikz" &&
            h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "10px" } },
              h(
                "div",
                { style: { display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" } },
                h(
                  "button",
                  {
                    className: "btn btn-sm",
                    onClick: async () => {
                      await copyToClipboard(currentDiagram.tikz_code);
                      addToast("Copied LaTeX/TikZ source.", "success");
                    },
                  },
                  "📋 Copy TikZ / LaTeX"
                ),
                h(
                  "button",
                  { className: "btn btn-primary btn-sm", onClick: onOpenLatexWorkbench },
                  "📐 Open in Full LaTeX/TikZ Editor & Compiler"
                )
              ),
              h("div", { className: "code-box" }, highlightCode(currentDiagram.tikz_code, "latex"))
            ),

          // Tab 6: Graphviz DOT
          activeTab === "dot" &&
            h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "10px" } },
              h(
                "div",
                null,
                h(
                  "button",
                  {
                    className: "btn btn-sm",
                    onClick: async () => {
                      await copyToClipboard(currentDiagram.graphviz_dot);
                      addToast("Copied Graphviz DOT source.", "success");
                    },
                  },
                  "📋 Copy DOT"
                )
              ),
              h("div", { className: "code-box" }, highlightCode(currentDiagram.graphviz_dot, "dot"))
            )
        ),

    // Export Panel
    currentDiagram &&
      h(
        "div",
        { className: "card" },
        h("h3", { className: "card-title", style: { marginBottom: "12px" } }, "Export Diagram"),
        h(
          "div",
          { style: { display: "grid", gridTemplateColumns: "1fr 1fr 1.8fr", gap: "14px", alignItems: "center" } },
          h("div", null,
            h("label", { className: "label" }, `PNG / PDF Resolution: ${exportDpi} DPI`),
            h(
              "select",
              {
                className: "select",
                value: exportDpi,
                onChange: (e) => setExportDpi(parseInt(e.target.value, 10)),
              },
              [150, 220, 300, 400].map((d) => h("option", { key: d, value: d }, `${d} DPI`))
            )
          ),
          h("label", { style: { display: "flex", alignItems: "center", gap: "8px", fontSize: "0.85rem", fontWeight: 600, cursor: "pointer", paddingTop: "18px" } },
            h("input", {
              type: "checkbox",
              checked: transparentExport,
              onChange: (e) => setTransparentExport(e.target.checked),
            }),
            "Transparent Background (SVG / PNG)"
          ),
          h("div", { style: { fontSize: "0.78rem", color: "var(--text-muted)", paddingTop: "14px" } },
            "All exports contain the actual rendered diagram vector/raster output and require zero external cloud APIs."
          )
        ),

        h(
          "div",
          { className: "export-btn-grid" },
          h("button", { className: "btn", onClick: () => handleExport("png") }, "⬇ PNG"),
          h("button", { className: "btn", onClick: () => handleExport("svg") }, "⬇ SVG"),
          h("button", { className: "btn", onClick: () => handleExport("pdf") }, "⬇ PDF"),
          h("button", { className: "btn", onClick: () => handleExport("mmd") }, "⬇ Mermaid (.mmd)"),
          h("button", { className: "btn", onClick: () => handleExport("tex") }, "⬇ TikZ (.tex)")
        ),

        h(
          "div",
          { style: { marginTop: "14px" } },
          h(
            "button",
            {
              className: "btn btn-sm",
              onClick: () => setShowRasterPreview((v) => !v),
            },
            showRasterPreview ? "▲ Hide PNG Raster Preview" : "👁️ Export Raster Preview (Actual PNG Output)"
          ),
          showRasterPreview &&
            h(
              "div",
              { style: { marginTop: "12px", textAlign: "center", padding: "12px", borderRadius: "10px", background: "var(--bg-subtle)", border: "1px solid var(--border)" } },
              loadingPreview
                ? h("div", { style: { color: "var(--text-muted)" } }, "Rendering PNG preview...")
                : rasterPreviewSrc && h("img", { src: rasterPreviewSrc, alt: "Export PNG Preview", style: { maxWidth: "100%", borderRadius: "8px", boxShadow: "var(--shadow-md)" } })
            )
        )
      )
  );
}
