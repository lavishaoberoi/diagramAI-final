// Unified Sidebar Navigation, Recent Diagrams, Export History, and AI Engine Status
import { h } from "../utils.js";

const NAV_ITEMS = [
  { id: "studio", icon: "✨", label: "Studio Workspace" },
  { id: "projects", icon: "📁", label: "My Projects" },
  { id: "templates", icon: "🧩", label: "Diagram Templates" },
  { id: "latex", icon: "📐", label: "LaTeX / TikZ Editor" },
  { id: "settings", icon: "⚙️", label: "Settings & Engines" },
];

export function Sidebar({
  appInfo,
  activePage,
  onNavigate,
  uiTheme,
  onToggleUiTheme,
  onNewDiagram,
  recentProjects,
  onOpenProject,
  recentExports,
  settings,
  ollamaStatus,
  nvidiaStatus,
  nvidiaApiKey,
  currentDiagram,
  onRefreshEngine,
}) {
  const nextTheme = uiTheme === "Light" ? "Dark" : "Light";

  const hasNvidiaKey = Boolean((nvidiaApiKey || "").trim() || nvidiaStatus?.env_key_configured);
  const nvidiaSelectedAndReady = settings?.engine_preference === "nvidia_api" && hasNvidiaKey && !currentDiagram?.fallback_warning;

  let engineBadge;
  if (currentDiagram && currentDiagram.engine_used === "nvidia_api") {
    engineBadge = h("span", { className: "badge badge-llm" }, "● NVIDIA AI Engine Active");
  } else if (currentDiagram && currentDiagram.engine_used === "local_llm") {
    engineBadge = h("span", { className: "badge badge-llm" }, `● Local LLM (${currentDiagram.model_name})`);
  } else if (!currentDiagram && nvidiaSelectedAndReady) {
    engineBadge = h("span", { className: "badge badge-llm" }, "● NVIDIA AI Engine Active");
  } else if (
    (settings?.engine_preference === "auto" || settings?.engine_preference === "local_llm") &&
    ollamaStatus?.running &&
    ollamaStatus?.models?.length > 0
  ) {
    engineBadge = h("span", { className: "badge badge-llm" }, `● Local LLM Ready (${ollamaStatus.models.length})`);
  } else {
    engineBadge = h("span", { className: "badge badge-rule" }, "● Rule-Based Engine Active");
  }

  const brandSrc = uiTheme === "Dark" ? "/assets/brand_dark.png" : "/assets/brand_light.png";

  return h(
    "aside",
    { className: "sidebar" },
    appInfo?.has_brand
      ? h(
          "div",
          { className: "brand-row" },
          h("img", { src: brandSrc, alt: appInfo?.name || "DiagramAI", className: "brand-wordmark" })
        )
      : h(
          "div",
          { className: "brand-row" },
          appInfo?.has_logo
            ? h("img", { src: "/assets/diagramai_logo.png", alt: "DiagramAI", className: "brand-logo" })
            : h("div", { className: "brand-fallback" }, "◈"),
          h(
            "div",
            null,
            h("div", { className: "brand-title" }, appInfo?.name || "DiagramAI"),
            h("div", { className: "brand-sub" }, `3D Studio v${appInfo?.version || "2.0.0"}`)
          )
        ),

    h(
      "div",
      { className: "sidebar-actions" },
      h("button", { className: "btn btn-primary btn-sm", onClick: onNewDiagram }, "＋ New Diagram"),
      h(
        "button",
        {
          className: "btn btn-sm btn-icon",
          title: `Switch to ${nextTheme} mode`,
          onClick: onToggleUiTheme,
        },
        uiTheme === "Light" ? "🌙" : "☀️"
      )
    ),

    h("div", { className: "sidebar-divider" }),
    h("div", { className: "sidebar-section-label" }, "Workspace"),
    h(
      "nav",
      { className: "nav-list" },
      NAV_ITEMS.map((item) =>
        h(
          "button",
          {
            key: item.id,
            className: `nav-item ${activePage === item.id ? "active" : ""}`,
            onClick: () => onNavigate(item.id),
          },
          h("span", null, item.icon),
          h("span", null, item.label)
        )
      )
    ),

    h("div", { className: "sidebar-divider" }),
    h("div", { className: "sidebar-section-label" }, "Recent Diagrams"),
    h(
      "div",
      { className: "recent-list" },
      !recentProjects || recentProjects.length === 0
        ? h("div", { style: { fontSize: "0.78rem", color: "var(--text-muted)", padding: "2px 8px" } }, "No saved diagrams yet.")
        : recentProjects.map((proj) =>
            h(
              "button",
              {
                key: proj.id,
                className: "recent-btn",
                title: `${proj.diagram_type} · ${proj.updated_at_fmt}`,
                onClick: () => onOpenProject(proj.id),
              },
              h("span", { className: "name" }, `📄 ${proj.name}`),
              h("span", { style: { fontSize: "0.68rem", color: "var(--text-muted)", flexShrink: 0 } }, proj.direction)
            )
          )
    ),

    h("div", { className: "sidebar-divider" }),
    h("div", { className: "sidebar-section-label" }, "Export History"),
    h(
      "div",
      { className: "export-mini-list" },
      !recentExports || recentExports.length === 0
        ? h("div", { style: { fontSize: "0.78rem", color: "var(--text-muted)", padding: "2px 8px" } }, "No exports recorded yet.")
        : recentExports.map((exp) =>
            h(
              "div",
              { key: exp.id, className: "export-mini" },
              h("span", { style: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
                h("strong", null, exp.export_format),
                ` · ${exp.project_name}`
              ),
              h("span", { style: { color: "var(--text-muted)", flexShrink: 0 } }, (exp.created_at_fmt || "").slice(-5))
            )
          )
    ),

    h(
      "div",
      { className: "engine-card" },
      h("div", { className: "sidebar-section-label", style: { padding: 0, margin: 0 } }, "AI Engine Status"),
      engineBadge,
      ollamaStatus?.granite_models?.length > 0 &&
        h("div", { style: { fontSize: "0.72rem", color: "var(--text-muted)" } }, `IBM Granite: ${ollamaStatus.granite_models[0]}`),
      h("button", { className: "btn btn-sm", onClick: onRefreshEngine }, "↻ Refresh Engine")
    )
  );
}
