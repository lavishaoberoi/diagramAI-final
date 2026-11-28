// Diagram Templates Page – Academic Mode (2D Vector) & 3D Exploration Mode over Unified Model
import { api } from "../api.js";
import { Diagram3DViewer } from "../three-scene.js";
import { h, highlightCode, triggerBlobDownload } from "../utils.js";
import { ErInspector } from "./ErInspector.js";
import { SvgViewer } from "./SvgViewer.js";

const { useEffect, useMemo, useState } = window.React;

const CNN_LAYER_OPTIONS = [
  { value: "input_image", label: "Input Image" },
  { value: "conv2d", label: "Conv2D" },
  { value: "batchnorm", label: "BatchNorm2D" },
  { value: "relu", label: "ReLU" },
  { value: "maxpool2d", label: "MaxPool2D" },
  { value: "avgpool2d", label: "AvgPool2D" },
  { value: "resblock", label: "Residual Block" },
  { value: "flatten", label: "Flatten" },
  { value: "gap", label: "Global Avg Pool" },
  { value: "dense", label: "Fully Connected" },
  { value: "softmax", label: "Softmax Output" },
];

function nodesToCnnSpecs(nodes) {
  return (nodes || []).map((n, idx) => {
    const m = n.metadata || {};
    const inS = m.input_shape || [224, 224, 3];
    const outS = m.output_shape || [224, 224, 64];
    return {
      id: n.id || `C${idx + 1}`,
      label: n.label,
      layer_type: m.layer_type || "conv2d",
      height: inS[0] || 224,
      width: inS[1] || 224,
      channels: outS[2] || m.channels || 64,
      units: outS[2] || m.channels || 256,
      kernel_size: m.kernel_size || 3,
      stride: m.stride || 1,
      padding: m.padding || "same",
      pool_size: m.pool_size || 2,
      activation: m.activation || "ReLU",
    };
  });
}

export function TemplatesPage({
  directions,
  themes,
  defaultTheme,
  uiTheme,
  onLoadIntoStudio,
  onProjectsChanged,
  addToast,
}) {
  const [templates, setTemplates] = useState([]);
  const [category, setCategory] = useState("All");
  const [selectedKey, setSelectedKey] = useState("");
  const [customTitle, setCustomTitle] = useState("");
  const [customDir, setCustomDir] = useState("LR");
  const [customTheme, setCustomTheme] = useState(defaultTheme || "Academic Slate");
  const [customNodes, setCustomNodes] = useState([]);
  const [customEdges, setCustomEdges] = useState([]);
  const [cnnSpecs, setCnnSpecs] = useState([]);
  const [cnnSkips, setCnnSkips] = useState([]);

  const [vizMode, setVizMode] = useState("exploration"); // "academic" | "exploration"
  const [erNotation, setErNotation] = useState("crows_foot"); // "chen" | "crows_foot"
  const [previewDiagram, setPreviewDiagram] = useState(null);
  const [showCode, setShowCode] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [selectedEdgeIdx, setSelectedEdgeIdx] = useState(null);

  useEffect(() => {
    api.listTemplates().then((res) => {
      const list = res.templates || [];
      setTemplates(list);
      if (list.length > 0) {
        selectTemplate(list[0], defaultTheme || "Academic Slate");
      }
    }).catch((err) => addToast(err.message, "error"));
  }, []);

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(templates.map((t) => t.category))).sort()],
    [templates]
  );

  const filtered = useMemo(
    () => templates.filter((t) => category === "All" || t.category == category),
    [templates, category]
  );

  const selectedTpl = useMemo(
    () => filtered.find((t) => t.key === selectedKey) || filtered[0] || null,
    [filtered, selectedKey]
  );

  const isCnnTemplate = useMemo(
    () => selectedTpl?.key === "cnn_architecture" || customNodes.some((n) => n.metadata?.layer_type),
    [selectedTpl, customNodes]
  );
  const isErTemplate = selectedTpl?.diagram_type === "Entity Relationship Diagram";
  const mlGateNode = useMemo(
    () => customNodes.find((n) => n.node_type === "gate" || n.metadata?.conditions),
    [customNodes]
  );

  const runInstantiate = async (tpl, title, dir, thm, nodes, edges, mode, erNot) => {
    if (!tpl) return;
    try {
      const res = await api.instantiateTemplate({
        key: tpl.key,
        theme: thm,
        custom_title: title,
        custom_direction: dir,
        custom_nodes: nodes,
        custom_edges: edges,
        visualization_mode: mode,
        er_notation: erNot,
      });
      setPreviewDiagram(res.diagram);
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const selectTemplate = (tpl, thm = customTheme) => {
    setSelectedKey(tpl.key);
    setCustomTitle(tpl.name);
    setCustomDir(tpl.direction);
    setCustomTheme(thm);
    const clonedNodes = tpl.nodes.map((n) => ({ ...n, metadata: { ...(n.metadata || {}) } }));
    const clonedEdges = tpl.edges.map((e) => ({ ...e, metadata: { ...(e.metadata || {}) } }));
    setCustomNodes(clonedNodes);
    setCustomEdges(clonedEdges);
    setSelectedNodeId(null);

    if (tpl.key === "cnn_architecture") {
      setCnnSpecs(nodesToCnnSpecs(clonedNodes));
      setCnnSkips(
        clonedEdges
          .filter((e) => e.metadata?.connection_type === "skip")
          .map((e) => [e.source, e.target])
      );
    } else {
      setCnnSpecs([]);
      setCnnSkips([]);
    }

    runInstantiate(tpl, tpl.name, tpl.direction, thm, clonedNodes, clonedEdges, vizMode, erNotation);
  };

  useEffect(() => {
    if (!selectedTpl || customNodes.length === 0) return;
    const timer = setTimeout(() => {
      if (isCnnTemplate && cnnSpecs.length > 0) {
        api.computeCnn({
          layers: cnnSpecs,
          skip_links: cnnSkips,
          title: customTitle || selectedTpl.name,
          direction: customDir,
          theme: customTheme,
          visualization_mode: vizMode,
        }).then((res) => {
          setPreviewDiagram(res.diagram);
        }).catch((err) => addToast(err.message, "error"));
      } else {
        runInstantiate(selectedTpl, customTitle, customDir, customTheme, customNodes, customEdges, vizMode, erNotation);
      }
    }, 180);
    return () => clearTimeout(timer);
  }, [customTitle, customDir, customTheme, customNodes, customEdges, vizMode, erNotation, cnnSpecs, cnnSkips]);

  const handleSaveAsProject = async () => {
    if (!previewDiagram || !selectedTpl) return;
    try {
      const res = await api.saveProject({
        project_id: null,
        name: customTitle || selectedTpl.name,
        prompt: selectedTpl.prompt,
        theme: customTheme,
        diagram: previewDiagram,
      });
      addToast(`Saved '${res.project.name}' to My Projects!`, "success");
      onProjectsChanged?.();
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleExportTemplate = async (fmt) => {
    if (!previewDiagram) return;
    try {
      const { blob, filename } = await api.exportDiagram(fmt, {
        diagram: previewDiagram,
        theme: customTheme,
        dpi: 220,
        transparent: false,
        project_id: null,
        project_name: customTitle || selectedTpl?.name || "template",
        record: true,
      });
      triggerBlobDownload(blob, filename);
      onProjectsChanged?.();
      addToast(`Exported ${filename}`, "success");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const updateMlCondition = (condText) => {
    setCustomNodes((prev) =>
      prev.map((n) =>
        n.node_type === "gate" || n.metadata?.conditions
          ? {
              ...n,
              metadata: {
                ...(n.metadata || {}),
                active_condition: condText,
                conditions: Array.from(new Set([condText, ...((n.metadata?.conditions) || [])])),
              },
            }
          : n
      )
    );
    setCustomEdges((prev) =>
      prev.map((e) =>
        e.metadata?.branch_type === "pass" && e.source === mlGateNode?.id
          ? { ...e, label: `PASS: ${condText}`, metadata: { ...(e.metadata || {}), condition: condText } }
          : e
      )
    );
  };

  const inspectedNode = (previewDiagram?.nodes || []).find((n) => n.id === selectedNodeId) || null;
  const inspectedCnnMeta = inspectedNode?.metadata?.layer_type ? inspectedNode.metadata : null;

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", gap: "18px" } },
    h(
      "div",
      { className: "card" },
      h("h2", { style: { margin: "0 0 6px 0" } }, "🧩 Academic & Engineering Diagram Templates"),
      h("p", { style: { margin: "0 0 14px 0", color: "var(--text-secondary)", fontSize: "0.88rem" } },
        "Customize architecture parameters, ER notation, and branching conditions from one unified model across Academic 2D Vector and 3D Exploration modes."
      ),
      h(
        "div",
        { className: "split-2" },
        h("div", null,
          h("label", { className: "label" }, "Filter by Category"),
          h(
            "select",
            {
              className: "select",
              value: category,
              onChange: (e) => {
                const cat = e.target.value;
                setCategory(cat);
                const nextList = templates.filter((t) => cat === "All" || t.category === cat);
                if (nextList.length > 0) selectTemplate(nextList[0]);
              },
            },
            categories.map((c) => h("option", { key: c, value: c }, c))
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Choose Template"),
          h(
            "select",
            {
              className: "select",
              value: selectedTpl?.key || "",
              onChange: (e) => {
                const found = filtered.find((t) => t.key === e.target.value);
                if (found) selectTemplate(found);
              },
            },
            filtered.map((t) => h("option", { key: t.key, value: t.key }, t.name))
          )
        )
      )
    ),

    selectedTpl &&
      h(
        "div",
        { className: "split-templates" },
        h(
          "div",
          { className: "card", style: { display: "flex", flexDirection: "column", gap: "12px" } },
          h("div", null,
            h("h3", { style: { margin: "0 0 4px 0" } }, selectedTpl.name),
            h("div", { style: { fontSize: "0.78rem", color: "var(--text-muted)" } },
              `${selectedTpl.category} · ${selectedTpl.diagram_type}`
            ),
            h("p", { style: { fontSize: "0.83rem", color: "var(--text-secondary)", marginTop: "8px" } }, selectedTpl.description)
          ),

          h("div", null,
            h("label", { className: "label" }, "Custom Diagram Title"),
            h("input", {
              className: "input",
              value: customTitle,
              onChange: (e) => setCustomTitle(e.target.value),
            })
          ),

          h("div", { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" } },
            h("div", null,
              h("label", { className: "label" }, "Layout Direction"),
              h(
                "select",
                { className: "select", value: customDir, onChange: (e) => setCustomDir(e.target.value) },
                Object.entries(directions || {}).map(([lbl, code]) =>
                  h("option", { key: code, value: code }, lbl)
                )
              )
            ),
            h("div", null,
              h("label", { className: "label" }, "Theme"),
              h(
                "select",
                { className: "select", value: customTheme, onChange: (e) => setCustomTheme(e.target.value) },
                Object.keys(themes || {}).map((tName) =>
                  h("option", { key: tName, value: tName }, tName)
                )
              )
            )
          ),

          // ER Notation & Relationship Cardinality Controls
          isErTemplate &&
            h(
              "div",
              { style: { padding: "10px", borderRadius: "10px", background: "var(--bg-subtle)", border: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: "8px" } },
              h("strong", { style: { fontSize: "0.8rem" } }, "ER Notation & Cardinalities"),
              h(
                "div",
                { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px" } },
                h(
                  "button",
                  {
                    className: `btn btn-sm ${erNotation === "chen" ? "btn-primary" : ""}`,
                    onClick: () => {
                      setErNotation("chen");
                      setVizMode("academic");
                    },
                  },
                  "Chen Notation"
                ),
                h(
                  "button",
                  {
                    className: `btn btn-sm ${erNotation === "crows_foot" ? "btn-primary" : ""}`,
                    onClick: () => setErNotation("crows_foot"),
                  },
                  "Crow's Foot"
                )
              ),
              customEdges.map((edge, idx) =>
                h(
                  "div",
                  { key: idx, style: { display: "grid", gridTemplateColumns: "1fr 78px", gap: "6px", alignItems: "center", fontSize: "0.75rem" } },
                  h("span", null, `${edge.source} → ${edge.target} (${edge.metadata?.relationship_name || edge.label})`),
                  h(
                    "select",
                    {
                      className: "select",
                      style: { padding: "4px 6px", fontSize: "0.75rem" },
                      value: edge.metadata?.cardinality || "1:N",
                      onChange: (e) => {
                        const card = e.target.value;
                        setCustomEdges((prev) =>
                          prev.map((ed, i) =>
                            i === idx
                              ? {
                                  ...ed,
                                  label: `${card} ${ed.metadata?.relationship_name || "relates"}`,
                                  metadata: { ...(ed.metadata || {}), cardinality: card },
                                }
                              : ed
                          )
                        );
                      },
                    },
                    ["1:1", "1:N", "M:N"].map((c) => h("option", { key: c, value: c }, c))
                  )
                )
              )
            ),

          // ML Workflow Evaluation Gate Condition Editor
          mlGateNode &&
            h(
              "div",
              { style: { padding: "10px", borderRadius: "10px", background: "var(--bg-subtle)", border: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: "8px" } },
              h("strong", { style: { fontSize: "0.8rem" } }, "Evaluation Gate Threshold Condition"),
              h(
                "div",
                { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                ["Accuracy >= 90%", "Loss <= 0.05", "F1 Score >= 0.85"].map((preset) =>
                  h(
                    "button",
                    {
                      key: preset,
                      className: `chip ${mlGateNode.metadata?.active_condition === preset ? "active" : ""}`,
                      style: { fontSize: "0.71rem", padding: "4px 8px" },
                      onClick: () => updateMlCondition(preset),
                    },
                    preset
                  )
                )
              ),
              h("input", {
                className: "input",
                value: mlGateNode.metadata?.active_condition || "",
                placeholder: "Custom PASS condition (e.g. AUC >= 0.92)",
                onChange: (e) => updateMlCondition(e.target.value),
              })
            ),

          // CNN Interactive Layer Builder
          isCnnTemplate
            ? h(
                "div",
                { style: { display: "flex", flexDirection: "column", gap: "8px" } },
                h(
                  "div",
                  { style: { display: "flex", justifyContent: "space-between", alignItems: "center" } },
                  h("label", { className: "label", style: { margin: 0 } }, "CNN Layers & Parameters"),
                  h(
                    "button",
                    {
                      className: "btn btn-sm",
                      onClick: () => {
                        const idx = cnnSpecs.length + 1;
                        const insertAt = Math.max(1, cnnSpecs.length - 1);
                        const next = [...cnnSpecs];
                        next.splice(insertAt, 0, {
                          id: `C${idx}_${Date.now().toString().slice(-3)}`,
                          label: "Conv2D 3x3",
                          layer_type: "conv2d",
                          channels: 128,
                          kernel_size: 3,
                          stride: 1,
                          padding: "same",
                          activation: "ReLU",
                        });
                        setCnnSpecs(next);
                      },
                    },
                    "＋ Add Layer"
                  )
                ),
                h(
                  "div",
                  { style: { display: "flex", flexDirection: "column", gap: "6px", maxHeight: "290px", overflowY: "auto", paddingRight: "4px" } },
                  cnnSpecs.map((spec, idx) => {
                    const liveNode = (previewDiagram?.nodes || []).find((n) => n.id === spec.id);
                    const shapeBadge = liveNode?.metadata?.output_shape_str || "";
                    return h(
                      "div",
                      {
                        key: spec.id,
                        onClick: () => setSelectedNodeId(spec.id),
                        style: {
                          padding: "8px",
                          borderRadius: "8px",
                          border: selectedNodeId === spec.id ? "1.5px solid var(--accent)" : "1px solid var(--border)",
                          background: "var(--bg-subtle)",
                          cursor: "pointer",
                          display: "flex",
                          flexDirection: "column",
                          gap: "5px",
                        },
                      },
                      h(
                        "div",
                        { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" } },
                        h("strong", { style: { fontSize: "0.76rem" } }, `${idx + 1}. ${spec.label}`),
                        h("span", { style: { fontFamily: "var(--font-mono)", fontSize: "0.7rem", color: "var(--accent)" } }, shapeBadge)
                      ),
                      h(
                        "div",
                        { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "5px" } },
                        h(
                          "select",
                          {
                            className: "select",
                            style: { padding: "4px 6px", fontSize: "0.74rem" },
                            value: spec.layer_type,
                            onChange: (e) => {
                              const lt = e.target.value;
                              const opt = CNN_LAYER_OPTIONS.find((o) => o.value === lt);
                              setCnnSpecs((prev) =>
                                prev.map((item, i) => (i === idx ? { ...item, layer_type: lt, label: opt?.label || item.label } : item))
                              );
                            },
                          },
                          CNN_LAYER_OPTIONS.map((o) => h("option", { key: o.value, value: o.value }, o.label))
                        ),
                        (spec.layer_type === "conv2d" || spec.layer_type === "resblock")
                          ? h("input", {
                              type: "number",
                              className: "input",
                              style: { padding: "4px 6px", fontSize: "0.74rem" },
                              value: spec.channels,
                              title: "Output channels / filters",
                              onChange: (e) => {
                                const val = parseInt(e.target.value || "64", 10);
                                setCnnSpecs((prev) => prev.map((it, i) => (i === idx ? { ...it, channels: val } : it)));
                              },
                            })
                          : (spec.layer_type === "dense" || spec.layer_type === "softmax")
                          ? h("input", {
                              type: "number",
                              className: "input",
                              style: { padding: "4px 6px", fontSize: "0.74rem" },
                              value: spec.units,
                              title: "Units / Classes",
                              onChange: (e) => {
                                const val = parseInt(e.target.value || "10", 10);
                                setCnnSpecs((prev) => prev.map((it, i) => (i === idx ? { ...it, units: val } : it)));
                              },
                            })
                          : (spec.layer_type === "maxpool2d" || spec.layer_type === "avgpool2d")
                          ? h("input", {
                              type: "number",
                              className: "input",
                              style: { padding: "4px 6px", fontSize: "0.74rem" },
                              value: spec.pool_size,
                              title: "Pool size",
                              onChange: (e) => {
                                const val = parseInt(e.target.value || "2", 10);
                                setCnnSpecs((prev) => prev.map((it, i) => (i === idx ? { ...it, pool_size: val, stride: val } : it)));
                              },
                            })
                          : spec.layer_type === "input_image"
                          ? h("input", {
                              type: "number",
                              className: "input",
                              style: { padding: "4px 6px", fontSize: "0.74rem" },
                              value: spec.height,
                              title: "Input image size (HxW)",
                              onChange: (e) => {
                                const val = parseInt(e.target.value || "224", 10);
                                setCnnSpecs((prev) => prev.map((it, i) => (i === idx ? { ...it, height: val, width: val } : it)));
                              },
                            })
                          : h("span", { style: { fontSize: "0.72rem", color: "var(--text-muted)", alignSelf: "center" } }, "Preserves shape")
                      ),
                      h(
                        "div",
                        { style: { display: "flex", gap: "4px", justifyContent: "flex-end" } },
                        h("button", {
                          className: "btn btn-sm",
                          style: { padding: "2px 6px", fontSize: "0.7rem" },
                          disabled: idx === 0,
                          onClick: (e) => {
                            e.stopPropagation();
                            setCnnSpecs((prev) => {
                              const arr = [...prev];
                              [arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]];
                              return arr;
                            });
                          },
                        }, "↑"),
                        h("button", {
                          className: "btn btn-sm",
                          style: { padding: "2px 6px", fontSize: "0.7rem" },
                          disabled: idx === cnnSpecs.length - 1,
                          onClick: (e) => {
                            e.stopPropagation();
                            setCnnSpecs((prev) => {
                              const arr = [...prev];
                              [arr[idx], arr[idx + 1]] = [arr[idx + 1], arr[idx]];
                              return arr;
                            });
                          },
                        }, "↓"),
                        h("button", {
                          className: "btn btn-danger btn-sm",
                          style: { padding: "2px 6px", fontSize: "0.7rem" },
                          disabled: cnnSpecs.length <= 2,
                          onClick: (e) => {
                            e.stopPropagation();
                            setCnnSpecs((prev) => prev.filter((_, i) => i !== idx));
                          },
                        }, "🗑")
                      )
                    );
                  })
                )
              )
            : h("div", null,
                h("label", { className: "label" }, "Customize Node Labels"),
                h(
                  "div",
                  { style: { display: "flex", flexDirection: "column", gap: "6px", maxHeight: "230px", overflowY: "auto", paddingRight: "4px" } },
                  customNodes.map((n, idx) =>
                    h(
                      "div",
                      { key: n.id, style: { display: "flex", alignItems: "center", gap: "8px" } },
                      h("span", { style: { fontFamily: "var(--font-mono)", fontSize: "0.75rem", width: "32px", color: "var(--text-muted)" } }, n.id),
                      h("input", {
                        className: "input",
                        value: n.label,
                        onChange: (e) => {
                          const val = e.target.value;
                          setCustomNodes((prev) => prev.map((item, i) => (i === idx ? { ...item, label: val } : item)));
                        },
                      })
                    )
                  )
                )
              ),

          h(
            "div",
            { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginTop: "4px" } },
            h(
              "button",
              {
                className: "btn btn-primary",
                onClick: () =>
                  previewDiagram &&
                  onLoadIntoStudio({
                    diagram: previewDiagram,
                    prompt: selectedTpl.prompt,
                    theme: customTheme,
                    projectName: customTitle || selectedTpl.name,
                  }),
              },
              "🚀 Load into Studio"
            ),
            h("button", { className: "btn", onClick: handleSaveAsProject }, "💾 Save Project")
          )
        ),

        h(
          "div",
          { className: "card" },
          h(
            "div",
            { className: "card-header" },
            h("div", null,
              h("h3", { className: "card-title" }, "Live Template Preview"),
              h("div", { style: { fontSize: "0.74rem", color: "var(--text-muted)" } },
                vizMode === "academic"
                  ? "Academic Mode: Clean 2D publication vector layout"
                  : "Exploration Mode: Interactive 3D WebGL scene"
              )
            ),
            h(
              "div",
              { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
              h(
                "button",
                {
                  className: `btn btn-sm ${vizMode === "academic" ? "btn-primary" : ""}`,
                  onClick: () => setVizMode("academic"),
                },
                "📄 Academic Mode"
              ),
              h(
                "button",
                {
                  className: `btn btn-sm ${vizMode === "exploration" ? "btn-primary" : ""}`,
                  onClick: () => setVizMode("exploration"),
                },
                "🧊 Exploration Mode"
              ),
              h("button", { className: "btn btn-sm", onClick: () => setShowCode((v) => !v) }, showCode ? "Hide Source" : "View Source")
            )
          ),

          previewDiagram &&
            (vizMode === "exploration"
              ? h(Diagram3DViewer, {
                  diagram: previewDiagram,
                  theme: themes?.[customTheme],
                  uiTheme,
                  selectedNodeId,
                  onSelectNode: setSelectedNodeId,
                  scrollable: true,
                })
              : h(SvgViewer, {
                  svgContent: previewDiagram.svg_content,
                  height: 550,
                  scrollable: true,
                  selectedEntityId: selectedNodeId,
                  selectedEdgeIdx,
                  onSelectEntity: setSelectedNodeId,
                  onSelectEdge: setSelectedEdgeIdx,
                })),

          // Professional ER Diagram Inspector (Entity attributes/keys/types & Relationship cardinalities)
          isErTemplate &&
            previewDiagram &&
            h(ErInspector, {
              diagram: previewDiagram,
              selectedEntityId: selectedNodeId,
              selectedEdgeIdx,
              onSelectEntity: setSelectedNodeId,
              onSelectEdge: setSelectedEdgeIdx,
              onClear: () => {
                setSelectedNodeId(null);
                setSelectedEdgeIdx(null);
              },
            }),

          // CNN Layer Inspection Card (accessible in both modes when a layer is selected)
          inspectedCnnMeta &&
            h(
              "div",
              { className: "card", style: { marginTop: "12px", background: "var(--bg-subtle)" } },
              h("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" } },
                h("strong", null, `CNN Layer Inspector: ${inspectedNode.label} (${inspectedNode.id})`),
                h("button", { className: "btn btn-sm", onClick: () => setSelectedNodeId(null) }, "Close")
              ),
              h(
                "div",
                { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "8px", fontSize: "0.8rem" } },
                h("div", null, h("strong", null, "Type: "), inspectedCnnMeta.display_type || inspectedCnnMeta.layer_type),
                h("div", null, h("strong", null, "Input: "), inspectedCnnMeta.input_shape_str),
                h("div", null, h("strong", null, "Output: "), inspectedCnnMeta.output_shape_str),
                h("div", null, h("strong", null, "Parameters: "), Number(inspectedCnnMeta.params_count || 0).toLocaleString()),
                h("div", null, h("strong", null, "Operation: "), inspectedCnnMeta.operation)
              ),
              h("p", { style: { margin: "8px 0 0 0", fontSize: "0.8rem", color: "var(--text-secondary)" } }, inspectedCnnMeta.explanation)
            ),

          // Export Notes & Quick Export Bar
          previewDiagram?.export_notes?.length > 0 &&
            h(
              "div",
              { className: "compact-info-strip", style: { marginTop: "12px" } },
              previewDiagram.export_notes.join(" ")
            ),

          previewDiagram &&
            h(
              "div",
              { className: "export-btn-grid", style: { marginTop: "12px" } },
              h("button", { className: "btn btn-sm", onClick: () => handleExportTemplate("svg") }, "⬇ SVG"),
              h("button", { className: "btn btn-sm", onClick: () => handleExportTemplate("png") }, "⬇ PNG"),
              h("button", { className: "btn btn-sm", onClick: () => handleExportTemplate("pdf") }, "⬇ PDF"),
              h("button", { className: "btn btn-sm", onClick: () => handleExportTemplate("mmd") }, "⬇ Mermaid"),
              h("button", { className: "btn btn-sm", onClick: () => handleExportTemplate("tex") }, "⬇ TikZ (.tex)")
            ),

          showCode &&
            previewDiagram &&
            h(
              "div",
              { className: "split-2", style: { marginTop: "14px" } },
              h("div", null,
                h("div", { className: "label" }, "Mermaid Source"),
                h("div", { className: "code-box code-box-compact" }, previewDiagram.mermaid_code)
              ),
              h("div", null,
                h("div", { className: "label" }, "LaTeX / TikZ Source"),
                h("div", { className: "code-box code-box-compact" }, highlightCode(previewDiagram.tikz_code, "latex"))
              )
            )
        )
      )
  );
}
