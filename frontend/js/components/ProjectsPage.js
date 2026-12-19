// My Projects Page – Persistent SQLite CRUD and Export History
import { api } from "../api.js";
import { h, highlightCode } from "../utils.js";

const { useEffect, useState } = window.React;

export function ProjectsPage({ onOpenProject, onProjectsChanged, addToast }) {
  const [search, setSearch] = useState("");
  const [projects, setProjects] = useState([]);
  const [exportsList, setExportsList] = useState([]);
  const [dbName, setDbName] = useState("diagramai.db");
  const [loading, setLoading] = useState(true);
  const [renameValues, setRenameValues] = useState({});
  const [expandedId, setExpandedId] = useState(null);
  const [confirmClearExports, setConfirmClearExports] = useState(false);

  const fetchProjects = async (q = search) => {
    setLoading(true);
    try {
      const data = await api.listProjects(q);
      setProjects(data.projects || []);
      setExportsList(data.exports || []);
      setDbName(data.db_name || "diagramai.db");
      const map = {};
      (data.projects || []).forEach((p) => {
        map[p.id] = p.name;
      });
      setRenameValues(map);
    } catch (err) {
      addToast(err.message, "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProjects("");
  }, []);

  const handleDuplicate = async (proj) => {
    try {
      await api.duplicateProject(proj.id);
      addToast(`Duplicated '${proj.name}'.`, "success");
      await fetchProjects();
      onProjectsChanged?.();
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleDelete = async (proj) => {
    try {
      await api.deleteProject(proj.id);
      addToast(`Deleted '${proj.name}'.`, "info");
      await fetchProjects();
      onProjectsChanged?.(proj.id);
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleRename = async (proj) => {
    const newName = (renameValues[proj.id] || "").trim();
    if (!newName) return;
    try {
      await api.renameProject(proj.id, newName);
      addToast(`Renamed project to '${newName}'.`, "success");
      await fetchProjects();
      onProjectsChanged?.();
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleDeleteExport = async (exp) => {
    try {
      await api.deleteExport(exp.id);
      setExportsList((prev) => prev.filter((item) => item.id !== exp.id));
      addToast(`Removed ${exp.export_format} export record for '${exp.project_name}'.`, "info");
      await onProjectsChanged?.();
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleClearExports = async () => {
    try {
      await api.clearExports();
      setExportsList([]);
      setConfirmClearExports(false);
      addToast("Cleared all export history.", "info");
      await onProjectsChanged?.();
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", gap: "18px" } },
    h(
      "div",
      { className: "card" },
      h("h2", { style: { margin: "0 0 6px 0" } }, "📁 My Projects"),
      h("p", { style: { margin: "0 0 14px 0", color: "var(--text-secondary)", fontSize: "0.88rem" } },
        dbName === "diagramai.db"
          ? "All projects, prompts, Mermaid source, LaTeX/TikZ source, and export history are stored persistently in local SQLite."
          : "Hosted mode active: projects, recent diagrams, and export history are persisted in your browser storage across refreshes."
      ),
      h(
        "div",
        { style: { display: "flex", gap: "10px", marginBottom: "14px" } },
        h("input", {
          className: "input",
          placeholder: "Search saved projects by name, prompt, or diagram type...",
          value: search,
          onChange: (e) => {
            setSearch(e.target.value);
            fetchProjects(e.target.value);
          },
        }),
        h("button", { className: "btn", onClick: () => fetchProjects(search) }, "🔍 Search")
      ),
      h(
        "div",
        { className: "metrics-grid" },
        h("div", { className: "metric-card" },
          h("div", { className: "metric-label" }, "Saved Projects"),
          h("div", { className: "metric-value" }, projects.length)
        ),
        h("div", { className: "metric-card" },
          h("div", { className: "metric-label" }, "Recorded Exports"),
          h("div", { className: "metric-value" }, exportsList.length)
        ),
        h("div", { className: "metric-card" },
          h("div", { className: "metric-label" }, "Storage Backend"),
          h("div", { className: "metric-value", style: { fontSize: "1.05rem" } }, dbName)
        )
      )
    ),

    loading
      ? h("div", { className: "card" }, "Loading saved projects...")
      : projects.length === 0
      ? h("div", { className: "alert alert-info" },
          "No saved projects match your filter yet. Generate a diagram in Studio Workspace and click Save Project."
        )
      : h(
          "div",
          { className: "projects-scroll-container" },
          projects.map((proj) =>
            h(
              "div",
              { key: proj.id, className: "card" },
              h(
                "div",
                { style: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" } },
                h(
                  "div",
                  { style: { flex: 1, minWidth: "240px" } },
                  h("h3", { style: { margin: "0 0 6px 0" } }, proj.name),
                  h(
                    "div",
                    { style: { display: "flex", gap: "8px", flexWrap: "wrap", fontSize: "0.78rem", color: "var(--text-secondary)" } },
                    h("span", { className: "badge badge-accent" }, proj.diagram_type),
                    h("span", { className: "badge badge-neutral" }, `Direction: ${proj.direction}`),
                    h("span", { className: "badge badge-neutral" }, `Theme: ${proj.theme}`),
                    h("span", { className: proj.engine_used === "local_llm" ? "badge badge-llm" : "badge badge-rule" },
                      proj.engine_used === "local_llm" ? "Local LLM" : "Rule-Based Engine"
                    ),
                    h("span", { style: { alignSelf: "center" } }, `Updated: ${proj.updated_at_fmt}`)
                  )
                ),
                h(
                  "div",
                  { style: { display: "flex", gap: "8px", flexWrap: "wrap" } },
                  h("button", { className: "btn btn-primary btn-sm", onClick: () => onOpenProject(proj.id) }, "🚀 Open in Studio"),
                  h("button", { className: "btn btn-sm", onClick: () => handleDuplicate(proj) }, "📋 Duplicate"),
                  h("button", { className: "btn btn-danger btn-sm", onClick: () => handleDelete(proj) }, "🗑️ Delete")
                )
              ),

              h(
                "div",
                { style: { display: "flex", gap: "8px", marginTop: "12px", alignItems: "center", flexWrap: "wrap" } },
                h("input", {
                  className: "input",
                  style: { maxWidth: "360px" },
                  value: renameValues[proj.id] ?? proj.name,
                  onChange: (e) => setRenameValues((prev) => ({ ...prev, [proj.id]: e.target.value })),
                }),
                h("button", { className: "btn btn-sm", onClick: () => handleRename(proj) }, "✏️ Rename"),
                h(
                  "button",
                  {
                    className: "btn btn-sm",
                    onClick: () => setExpandedId((id) => (id === proj.id ? null : proj.id)),
                  },
                  expandedId === proj.id ? "▲ Hide Source" : "▼ Inspect Prompt, Mermaid & TikZ"
                )
              ),

              expandedId === proj.id &&
                h(
                  "div",
                  { style: { marginTop: "14px", paddingTop: "14px", borderTop: "1px solid var(--border)" } },
                  h("div", { style: { marginBottom: "10px", fontSize: "0.85rem" } },
                    h("strong", null, "Original Prompt: "),
                    proj.prompt || "Template / Edited project"
                  ),
                  h(
                    "div",
                    { className: "split-2" },
                    h("div", null,
                      h("div", { className: "label" }, "Mermaid Source"),
                      h("div", { className: "code-box code-box-compact" }, proj.mermaid_code)
                    ),
                    h("div", null,
                      h("div", { className: "label" }, "LaTeX / TikZ Source"),
                      h("div", { className: "code-box code-box-compact" }, highlightCode(proj.tikz_code, "latex"))
                    )
                  )
                )
            )
          )
        ),

    h(
      "div",
      { className: "card" },
      h(
        "div",
        { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap", marginBottom: "10px" } },
        h("h3", { style: { margin: 0 } }, "📤 Recent Export History"),
        h(
          "div",
          { style: { display: "flex", gap: "8px", alignItems: "center" } },
          !confirmClearExports
            ? h(
                "button",
                {
                  className: "btn btn-sm",
                  disabled: exportsList.length === 0,
                  onClick: () => setConfirmClearExports(true),
                },
                "🧹 Clear All History"
              )
            : [
                h(
                  "button",
                  {
                    key: "confirm-clear",
                    className: "btn btn-danger btn-sm",
                    onClick: handleClearExports,
                  },
                  "Confirm Clear All"
                ),
                h(
                  "button",
                  {
                    key: "cancel-clear",
                    className: "btn btn-sm",
                    onClick: () => setConfirmClearExports(false),
                  },
                  "Cancel"
                ),
              ]
        )
      ),
      exportsList.length === 0
        ? h("div", { style: { color: "var(--text-muted)", fontSize: "0.85rem" } }, "No exports recorded yet.")
        : h(
            "div",
            { className: "export-history-scroll" },
            h(
              "table",
              { className: "data-table" },
              h("thead", null,
                h("tr", null,
                  h("th", null, "Format"),
                  h("th", null, "Project"),
                  h("th", null, "Saved Path"),
                  h("th", null, "Timestamp"),
                  h("th", { style: { textAlign: "right", width: "90px" } }, "Action")
                )
              ),
              h("tbody", null,
                exportsList.map((e) =>
                  h("tr", { key: e.id },
                    h("td", null, h("span", { className: "badge badge-accent" }, e.export_format)),
                    h("td", null, e.project_name),
                    h("td", { style: { fontFamily: "var(--font-mono)", fontSize: "0.75rem", wordBreak: "break-word", overflowWrap: "anywhere" } }, e.file_path || "Browser Download"),
                    h("td", { style: { whiteSpace: "nowrap" } }, e.created_at_fmt),
                    h("td", { style: { textAlign: "right", whiteSpace: "nowrap" } },
                      h("button", {
                        key: `del_export_${e.id}`,
                        className: "btn btn-danger btn-sm",
                        title: "Delete this export history entry",
                        onClick: () => handleDeleteExport(e),
                      }, "🗑️ Delete")
                    )
                  )
                )
              )
            )
          )
    )
  );
}
