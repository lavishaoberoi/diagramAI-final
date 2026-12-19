// REST API client communicating with Flask backend with automatic browser-side
// IndexedDB/localStorage persistence fallback for hosted/Vercel environments.

import { browserStorage, isHostedEnvironment } from "./storage.js";

let storageMode = isHostedEnvironment() ? "browser" : "sqlite";

export function getStorageMode() {
  return storageMode;
}

async function requestJSON(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

async function compileBrowserProject(proj) {
  let struct = {};
  try {
    struct = JSON.parse(proj.structure_json || "{}");
  } catch {
    struct = {};
  }
  const nodes = Array.isArray(struct.nodes) ? struct.nodes : [];
  const edges = Array.isArray(struct.edges) ? struct.edges : [];

  let compiled;
  if (nodes.length === 0 && proj.mermaid_code) {
    const res = await requestJSON("/api/sync-mermaid", {
      method: "POST",
      body: JSON.stringify({
        mermaid_code: proj.mermaid_code,
        title: proj.name,
        diagram_type: proj.diagram_type,
        theme: proj.theme,
        engine_used: proj.engine_used,
      }),
    });
    compiled = res.diagram;
  } else {
    const res = await requestJSON("/api/compile", {
      method: "POST",
      body: JSON.stringify({
        theme: proj.theme || "Academic Slate",
        diagram: {
          title: proj.name,
          diagram_type: proj.diagram_type,
          direction: proj.direction,
          nodes,
          edges,
          mermaid_code: proj.mermaid_code || "",
          tikz_code: proj.tikz_code || "",
          engine_used: proj.engine_used || "rule_based",
          model_name: "Saved Project",
          pipeline_steps: ["Loaded from Browser Storage", "Syntax Validation", "Layout Generation", "Diagram Rendering"],
          visualization_mode: struct.visualization_mode || "exploration",
          er_notation: struct.er_notation || "crows_foot",
        },
      }),
    });
    compiled = res.diagram;
  }
  if (proj.tikz_code) compiled.tikz_code = proj.tikz_code;
  if (proj.mermaid_code) compiled.mermaid_code = proj.mermaid_code;
  return { project: proj, diagram: compiled };
}

export const api = {
  async bootstrap() {
    const data = await requestJSON("/api/bootstrap");
    if (data.storage_mode === "browser" || isHostedEnvironment()) {
      storageMode = "browser";
    } else {
      storageMode = "sqlite";
    }

    if (storageMode === "browser") {
      const [recent_projects, recent_exports, savedSettings] = await Promise.all([
        browserStorage.listProjects("", 20),
        browserStorage.listExports(20),
        browserStorage.getSettings(),
      ]);
      return {
        ...data,
        settings: savedSettings ? { ...data.settings, ...savedSettings } : data.settings,
        recent_projects,
        recent_exports,
        storage_mode: "browser",
      };
    }
    return data;
  },

  analyzePrompt: (prompt) =>
    requestJSON("/api/analyze-prompt", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),

  generateDiagram: (payload) =>
    requestJSON("/api/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  compileDiagram: (diagram, theme) =>
    requestJSON("/api/compile", {
      method: "POST",
      body: JSON.stringify({ diagram, theme }),
    }),

  syncMermaid: (payload) =>
    requestJSON("/api/sync-mermaid", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  validateMermaid: (code) =>
    requestJSON("/api/validate-mermaid", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  validateTikz: (code) =>
    requestJSON("/api/validate-tikz", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  compileTikz: (code, autoFix = true) =>
    requestJSON("/api/compile-tikz", {
      method: "POST",
      body: JSON.stringify({ code, auto_fix: autoFix }),
    }),

  async exportDiagram(fmt, payload) {
    const shouldRecord = payload.record !== false;
    const serverPayload = storageMode === "browser" ? { ...payload, record: false } : payload;

    const res = await fetch(`/api/export/${fmt}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(serverPayload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Export ${fmt.toUpperCase()} failed`);
    }

    if (shouldRecord && storageMode === "browser") {
      await browserStorage.recordExport({
        project_id: payload.project_id ?? null,
        project_name: payload.project_name || payload.diagram?.title || "Untitled Diagram",
        export_format: fmt.toUpperCase(),
      });
    }

    if (payload.as_base64) {
      return await res.json();
    }
    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : `diagram.${fmt}`;
    const recordWarning = res.headers.get("X-Export-Record-Warning") || "";
    return { blob, filename, recordWarning };
  },

  async recordExport({ project_id = null, project_name = "Untitled Diagram", export_format = "PNG", file_path = "" }) {
    if (storageMode === "browser") {
      const rec = await browserStorage.recordExport({ project_id, project_name, export_format, file_path });
      const recent_exports = await browserStorage.listExports(20);
      return { export: rec, recent_exports };
    }
    try {
      return await requestJSON("/api/exports/record", {
        method: "POST",
        body: JSON.stringify({ project_id, project_name, export_format, file_path }),
      });
    } catch {
      storageMode = "browser";
      const rec = await browserStorage.recordExport({ project_id, project_name, export_format, file_path });
      const recent_exports = await browserStorage.listExports(20);
      return { export: rec, recent_exports };
    }
  },

  async deleteExport(id) {
    if (storageMode === "browser") {
      const deleted = await browserStorage.deleteExport(id);
      if (!deleted) throw new Error("Export record not found.");
      const recent_exports = await browserStorage.listExports(20);
      return { deleted: true, recent_exports };
    }
    try {
      return await requestJSON(`/api/exports/${id}`, { method: "DELETE" });
    } catch (err) {
      const deleted = await browserStorage.deleteExport(id);
      if (deleted) {
        storageMode = "browser";
        const recent_exports = await browserStorage.listExports(20);
        return { deleted: true, recent_exports };
      }
      throw err;
    }
  },

  async clearExports() {
    if (storageMode === "browser") {
      await browserStorage.clearExports();
      return { cleared: true, recent_exports: [] };
    }
    try {
      return await requestJSON("/api/exports", { method: "DELETE" });
    } catch {
      storageMode = "browser";
      await browserStorage.clearExports();
      return { cleared: true, recent_exports: [] };
    }
  },

  async listProjects(search = "") {
    if (storageMode === "browser") {
      const [projects, exportsList] = await Promise.all([
        browserStorage.listProjects(search),
        browserStorage.listExports(25),
      ]);
      return {
        projects,
        exports: exportsList,
        db_name: browserStorage.getStorageLabel(),
        storage_mode: "browser",
      };
    }
    try {
      const data = await requestJSON(`/api/projects?search=${encodeURIComponent(search)}`);
      if (data.storage_mode === "browser") {
        storageMode = "browser";
        return this.listProjects(search);
      }
      return data;
    } catch {
      storageMode = "browser";
      return this.listProjects(search);
    }
  },

  async saveProject(payload) {
    const diag = payload?.diagram;
    if (!diag) {
      throw new Error("Generate or load a diagram first before saving a project.");
    }
    const saveToBrowser = async () => {
      const structure_json = JSON.stringify({
        title: diag.title,
        diagram_type: diag.diagram_type,
        direction: diag.direction,
        nodes: diag.nodes || [],
        edges: diag.edges || [],
        visualization_mode: diag.visualization_mode || "exploration",
        er_notation: diag.er_notation || "crows_foot",
      });
      const project = await browserStorage.saveProject({
        project_id: payload.project_id ?? null,
        name: payload.name || diag.title || "Untitled Diagram",
        prompt: payload.prompt || "",
        diagram_type: diag.diagram_type || "Flowchart",
        direction: diag.direction || "TD",
        theme: payload.theme || "Academic Slate",
        mermaid_code: diag.mermaid_code || "",
        tikz_code: diag.tikz_code || "",
        structure_json,
        engine_used: diag.engine_used || "rule_based",
      });
      const recent_projects = await browserStorage.listProjects("", 5);
      return { project, recent_projects, storage_mode: "browser" };
    };

    if (storageMode === "browser") {
      return saveToBrowser();
    }
    try {
      return await requestJSON("/api/projects", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    } catch {
      storageMode = "browser";
      return saveToBrowser();
    }
  },

  async loadProject(id) {
    if (storageMode === "browser") {
      const proj = await browserStorage.getProject(id);
      if (!proj) throw new Error("Project not found.");
      return compileBrowserProject(proj);
    }
    try {
      return await requestJSON(`/api/projects/${id}/load`, { method: "POST" });
    } catch (err) {
      const localProj = await browserStorage.getProject(id);
      if (localProj) {
        storageMode = "browser";
        return compileBrowserProject(localProj);
      }
      throw err;
    }
  },

  async duplicateProject(id) {
    if (storageMode === "browser") {
      const project = await browserStorage.duplicateProject(id);
      if (!project) throw new Error("Project not found.");
      return { project };
    }
    try {
      return await requestJSON(`/api/projects/${id}/duplicate`, { method: "POST" });
    } catch (err) {
      const localProj = await browserStorage.duplicateProject(id);
      if (localProj) {
        storageMode = "browser";
        return { project: localProj };
      }
      throw err;
    }
  },

  async renameProject(id, name) {
    const clean = (name || "").trim();
    if (!clean) throw new Error("Project name cannot be empty.");
    if (storageMode === "browser") {
      const project = await browserStorage.renameProject(id, clean);
      if (!project) throw new Error("Project not found.");
      return { project };
    }
    try {
      return await requestJSON(`/api/projects/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: clean }),
      });
    } catch (err) {
      const localProj = await browserStorage.renameProject(id, clean);
      if (localProj) {
        storageMode = "browser";
        return { project: localProj };
      }
      throw err;
    }
  },

  async deleteProject(id) {
    if (storageMode === "browser") {
      const deleted = await browserStorage.deleteProject(id);
      if (!deleted) throw new Error("Project not found.");
      return { deleted: true };
    }
    try {
      return await requestJSON(`/api/projects/${id}`, { method: "DELETE" });
    } catch (err) {
      const deleted = await browserStorage.deleteProject(id);
      if (deleted) {
        storageMode = "browser";
        return { deleted: true };
      }
      throw err;
    }
  },

  listTemplates: () => requestJSON("/api/templates"),

  instantiateTemplate: (payload) =>
    requestJSON("/api/templates/instantiate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  computeCnn: (payload) =>
    requestJSON("/api/cnn/compute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  async saveSettings(settings) {
    if (storageMode === "browser") {
      await browserStorage.saveSettings(settings);
      try {
        return await requestJSON("/api/settings", {
          method: "POST",
          body: JSON.stringify(settings),
        });
      } catch {
        return { settings };
      }
    }
    return requestJSON("/api/settings", {
      method: "POST",
      body: JSON.stringify(settings),
    });
  },

  refreshEngine: () =>
    requestJSON("/api/engine/refresh", { method: "POST" }),

  detectCompiler: (manualCompilerPath) =>
    requestJSON("/api/compiler/detect", {
      method: "POST",
      body: JSON.stringify(
        manualCompilerPath !== undefined ? { manual_compiler_path: manualCompilerPath } : {}
      ),
    }),
};
