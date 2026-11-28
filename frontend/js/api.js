// REST API client communicating with Flask backend (unchanged Python logic)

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

export const api = {
  bootstrap: () => requestJSON("/api/bootstrap"),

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
    const res = await fetch(`/api/export/${fmt}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `Export ${fmt.toUpperCase()} failed`);
    }
    if (payload.as_base64) {
      return await res.json();
    }
    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : `diagram.${fmt}`;
    return { blob, filename };
  },

  listProjects: (search = "") =>
    requestJSON(`/api/projects?search=${encodeURIComponent(search)}`),

  saveProject: (payload) =>
    requestJSON("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  loadProject: (id) =>
    requestJSON(`/api/projects/${id}/load`, { method: "POST" }),

  duplicateProject: (id) =>
    requestJSON(`/api/projects/${id}/duplicate`, { method: "POST" }),

  renameProject: (id, name) =>
    requestJSON(`/api/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),

  deleteProject: (id) =>
    requestJSON(`/api/projects/${id}`, { method: "DELETE" }),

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

  saveSettings: (settings) =>
    requestJSON("/api/settings", {
      method: "POST",
      body: JSON.stringify(settings),
    }),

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
