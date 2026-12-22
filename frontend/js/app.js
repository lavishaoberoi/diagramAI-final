// Root React Application for DiagramAI 3D Academic Studio
import { api } from "./api.js";
import { LatexPage } from "./components/LatexPage.js";
import { ProjectsPage } from "./components/ProjectsPage.js";
import { SettingsPage } from "./components/SettingsPage.js";
import { Sidebar } from "./components/Sidebar.js";
import { StudioPage } from "./components/StudioPage.js";
import { TemplatesPage } from "./components/TemplatesPage.js";
import { h } from "./utils.js";

const { useCallback, useEffect, useState } = window.React;

function App() {
  const [bootData, setBootData] = useState(null);
  const [bootError, setBootError] = useState("");
  const [activePage, setActivePage] = useState("studio");

  // Workspace state
  const [uiTheme, setUiTheme] = useState("Light");
  const [settings, setSettings] = useState({});
  const [ollamaStatus, setOllamaStatus] = useState({});
  const [nvidiaStatus, setNvidiaStatus] = useState({ env_key_configured: false });
  const [nvidiaApiKey, setNvidiaApiKey] = useState(() => {
    try {
      return window.sessionStorage.getItem("diagramai_nvidia_key") || "";
    } catch {
      return "";
    }
  });
  const [compilerStatus, setCompilerStatus] = useState({});
  const [recentProjects, setRecentProjects] = useState([]);
  const [recentExports, setRecentExports] = useState([]);

  const [currentProjectId, setCurrentProjectId] = useState(null);
  const [projectName, setProjectName] = useState("Untitled Diagram");
  const [promptText, setPromptText] = useState("");
  const [selectedDiagramType, setSelectedDiagramType] = useState("Auto-Detect");
  const [diagramTheme, setDiagramTheme] = useState("Academic Slate");
  const [currentDiagram, setCurrentDiagram] = useState(null);
  const [tikzEditorCode, setTikzEditorCode] = useState("");

  const [toasts, setToasts] = useState([]);

  const addToast = useCallback((message, type = "info") => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3400);
  }, []);

  const refreshSidebarLists = useCallback(async () => {
    try {
      const data = await api.listProjects("");
      setRecentProjects((data.projects || []).slice(0, 20));
      setRecentExports((data.exports || []).slice(0, 20));
    } catch {
      // ignore background refresh error
    }
  }, []);

  useEffect(() => {
    api.bootstrap()
      .then((data) => {
        setBootData(data);
        setSettings(data.settings);
        setUiTheme(data.settings.ui_theme || "Light");
        setDiagramTheme(data.settings.diagram_theme || "Academic Slate");
        setOllamaStatus(data.ollama_status || {});
        setNvidiaStatus(data.nvidia_status || { env_key_configured: false });
        setCompilerStatus(data.compiler_status || {});
        setRecentProjects(data.recent_projects || []);
        setRecentExports(data.recent_exports || []);
      })
      .catch((err) => {
        setBootError(err.message || "Failed to connect to DiagramAI Python backend.");
      });
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", uiTheme);
  }, [uiTheme]);

  const handleToggleUiTheme = async () => {
    const next = uiTheme === "Light" ? "Dark" : "Light";
    setUiTheme(next);
    const updated = { ...settings, ui_theme: next };
    setSettings(updated);
    try {
      await api.saveSettings(updated);
    } catch {
      // keep local toggle even if save fails
    }
  };

  const handleNewDiagram = () => {
    setCurrentProjectId(null);
    setProjectName("Untitled Diagram");
    setPromptText("");
    setSelectedDiagramType("Auto-Detect");
    setCurrentDiagram(null);
    setTikzEditorCode("");
    setActivePage("studio");
    addToast("Started a fresh blank diagram workspace.", "info");
  };

  const handleUpdateDiagram = (diagram, opts = {}) => {
    setCurrentDiagram(diagram);
    if (opts.syncType && diagram?.diagram_type) setSelectedDiagramType(diagram.diagram_type);
    if (diagram?.tikz_code) setTikzEditorCode(diagram.tikz_code);
    if (opts.suggestName) setProjectName(opts.suggestName);
  };

  const handleSaveProject = async () => {
    if (!currentDiagram) {
      addToast("Generate or load a diagram first before saving a project.", "warning");
      return;
    }
    try {
      const res = await api.saveProject({
        project_id: currentProjectId,
        name: projectName,
        prompt: promptText,
        theme: diagramTheme,
        diagram: currentDiagram,
      });
      setCurrentProjectId(res.project.id);
      setProjectName(res.project.name);
      if (res.recent_projects) setRecentProjects(res.recent_projects);
      await refreshSidebarLists();
      const targetLabel = res.storage_mode === "browser" ? "Browser Storage" : "SQLite";
      addToast(`Saved project '${res.project.name}' to ${targetLabel}.`, "success");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleOpenProject = async (projId) => {
    try {
      const res = await api.loadProject(projId);
      const proj = res.project;
      const diag = res.diagram;
      setCurrentProjectId(proj.id);
      setProjectName(proj.name);
      setPromptText(proj.prompt || "");
      setDiagramTheme(proj.theme || "Academic Slate");
      setSelectedDiagramType(diag.diagram_type);
      setCurrentDiagram(diag);
      setTikzEditorCode(diag.tikz_code || "");
      setActivePage("studio");
      addToast(`Opened '${proj.name}' in Studio.`, "success");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleChangeNvidiaApiKey = (val) => {
    setNvidiaApiKey(val);
    try {
      if (val) window.sessionStorage.setItem("diagramai_nvidia_key", val);
      else window.sessionStorage.removeItem("diagramai_nvidia_key");
    } catch {
      // ignore sessionStorage errors
    }
  };

  const handleRefreshEngine = async () => {
    try {
      const res = await api.refreshEngine();
      setOllamaStatus(res.ollama_status || {});
      if (res.nvidia_status) setNvidiaStatus(res.nvidia_status);
      setCompilerStatus(res.compiler_status || {});
      addToast(`Engine status refreshed: ${res.ollama_status?.status_label || "Checked"}`, "info");
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleDetectCompiler = async (manualPath) => {
    try {
      const res = await api.detectCompiler(manualPath);
      const cs = res.compiler_status || {};
      setCompilerStatus(cs);
      if (res.settings) setSettings(res.settings);
      if (cs.available) {
        const badgeLabel = cs.distribution_label || cs.compiler_name;
        addToast(`Local LaTeX Compiler: Detected | ${badgeLabel} | Ready`, "success");
      } else {
        addToast("Local LaTeX Compiler: Not Detected. TikZ editing and exports remain active.", "info");
      }
      return cs;
    } catch (err) {
      addToast(err.message, "error");
      return null;
    }
  };

  if (bootError) {
    return h(
      "div",
      { style: { padding: "40px", maxWidth: "600px", margin: "60px auto" }, className: "card" },
      h("h2", null, "Connection Error"),
      h("p", null, bootError)
    );
  }

  if (!bootData) {
    return h(
      "div",
      { style: { display: "flex", alignItems: "center", justifyContent: "center", height: "100vh", flexDirection: "column", gap: "12px" } },
      h("div", { className: "boot-spinner" }),
      h("div", { style: { fontWeight: 600, color: "var(--text-secondary)" } }, "Loading DiagramAI 3D Studio...")
    );
  }

  return h(
    "div",
    { className: "app-shell" },
    h(Sidebar, {
      appInfo: bootData.app,
      activePage,
      onNavigate: setActivePage,
      uiTheme,
      onToggleUiTheme: handleToggleUiTheme,
      onNewDiagram: handleNewDiagram,
      recentProjects,
      onOpenProject: handleOpenProject,
      recentExports,
      settings,
      ollamaStatus,
      nvidiaStatus,
      nvidiaApiKey,
      currentDiagram,
      onRefreshEngine: handleRefreshEngine,
    }),

    h(
      "main",
      { className: "main-content" },
      activePage === "studio" &&
        h(StudioPage, {
          appInfo: bootData.app,
          diagramTypes: bootData.diagram_types,
          directions: bootData.directions,
          themes: bootData.themes,
          examplePrompts: bootData.example_prompts,
          settings,
          nvidiaApiKey,
          uiTheme,
          projectId: currentProjectId,
          projectName,
          onChangeProjectName: setProjectName,
          promptText,
          onChangePromptText: setPromptText,
          selectedDiagramType,
          onChangeDiagramType: setSelectedDiagramType,
          diagramTheme,
          onChangeDiagramTheme: setDiagramTheme,
          currentDiagram,
          onUpdateDiagram: handleUpdateDiagram,
          onSaveProject: handleSaveProject,
          onOpenLatexWorkbench: () => {
            if (currentDiagram?.tikz_code) setTikzEditorCode(currentDiagram.tikz_code);
            setActivePage("latex");
          },
          onExportRecorded: refreshSidebarLists,
          addToast,
        }),

      activePage === "projects" &&
        h(ProjectsPage, {
          onOpenProject: handleOpenProject,
          onProjectsChanged: (deletedId) => {
            if (deletedId && deletedId === currentProjectId) setCurrentProjectId(null);
            refreshSidebarLists();
          },
          addToast,
        }),

      activePage === "templates" &&
        h(TemplatesPage, {
          directions: bootData.directions,
          themes: bootData.themes,
          defaultTheme: diagramTheme,
          uiTheme,
          onLoadIntoStudio: ({ diagram, prompt, theme, projectName: pName }) => {
            setCurrentProjectId(null);
            setProjectName(pName);
            setPromptText(prompt || "");
            setDiagramTheme(theme || "Academic Slate");
            setSelectedDiagramType(diagram.diagram_type);
            setCurrentDiagram(diagram);
            setTikzEditorCode(diagram.tikz_code || "");
            setActivePage("studio");
            addToast(`Loaded template '${pName}' into Studio.`, "success");
          },
          onProjectsChanged: refreshSidebarLists,
          addToast,
        }),

      activePage === "latex" &&
        h(LatexPage, {
          tikzCode: tikzEditorCode,
          onChangeTikzCode: (newCode) => {
            setTikzEditorCode(newCode);
            if (currentDiagram) {
              setCurrentDiagram((prev) => (prev ? { ...prev, tikz_code: newCode } : prev));
            }
          },
          compilerStatus,
          settings,
          onDetectCompiler: handleDetectCompiler,
          projectId: currentProjectId,
          projectName,
          onExportRecorded: refreshSidebarLists,
          addToast,
        }),

      activePage === "settings" &&
        h(SettingsPage, {
          settings,
          themes: bootData.themes,
          directions: bootData.directions,
          ollamaStatus,
          nvidiaStatus,
          nvidiaApiKey,
          onChangeNvidiaApiKey: handleChangeNvidiaApiKey,
          onSettingsSaved: (newSettings, newOllama, newCompiler) => {
            setSettings(newSettings);
            setUiTheme(newSettings.ui_theme);
            setDiagramTheme(newSettings.diagram_theme);
            if (newOllama) setOllamaStatus(newOllama);
            if (newCompiler) setCompilerStatus(newCompiler);
          },
          onRefreshEngine: handleRefreshEngine,
          addToast,
        })
    ),

    // Toast Notification Stack
    h(
      "div",
      { className: "toast-stack" },
      toasts.map((t) =>
        h(
          "div",
          { key: t.id, className: "toast" },
          h("span", null, t.type === "success" ? "✅" : t.type === "error" ? "❌" : t.type === "warning" ? "⚠️" : "ℹ️"),
          h("span", null, t.message)
        )
      )
    )
  );
}

const rootEl = document.getElementById("root");
window.ReactDOM.createRoot(rootEl).render(h(App));
