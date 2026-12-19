// Browser-side persistence using IndexedDB with safe localStorage fallback
// Used automatically in hosted/Vercel environments or when SQLite backend is unavailable.

const DB_NAME = "diagramai_browser_db";
const DB_VERSION = 1;
const LS_PREFIX = "diagramai_v2_";

function nowIso() {
  return new Date().toISOString().slice(0, 19);
}

export function formatTimestamp(isoStr) {
  if (!isoStr) return "—";
  try {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  } catch {
    return isoStr;
  }
}

export function isHostedEnvironment() {
  try {
    const host = (window.location?.hostname || "").toLowerCase();
    return Boolean(host && host !== "localhost" && host !== "127.0.0.1" && host !== "::1" && host !== "[::1]");
  } catch {
    return false;
  }
}

let dbPromise = null;
let useLocalStorageFallback = false;

function openDB() {
  if (useLocalStorageFallback) return Promise.resolve(null);
  if (dbPromise) return dbPromise;

  dbPromise = new Promise((resolve) => {
    if (typeof window === "undefined" || !window.indexedDB) {
      useLocalStorageFallback = true;
      resolve(null);
      return;
    }
    try {
      const req = window.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (event) => {
        const db = event.target.result;
        if (!db.objectStoreNames.contains("projects")) {
          db.createObjectStore("projects", { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains("exports")) {
          db.createObjectStore("exports", { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains("meta")) {
          db.createObjectStore("meta", { keyPath: "key" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => {
        useLocalStorageFallback = true;
        resolve(null);
      };
    } catch {
      useLocalStorageFallback = true;
      resolve(null);
    }
  });
  return dbPromise;
}

function lsRead(storeName, fallback) {
  try {
    const raw = window.localStorage.getItem(`${LS_PREFIX}${storeName}`);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function lsWrite(storeName, value) {
  try {
    window.localStorage.setItem(`${LS_PREFIX}${storeName}`, JSON.stringify(value));
  } catch {
    // ignore storage quota errors
  }
}

async function idbGetAll(storeName) {
  const db = await openDB();
  if (!db) {
    const items = lsRead(storeName, []);
    return Array.isArray(items) ? items : [];
  }
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(storeName, "readonly");
      const req = tx.objectStore(storeName).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => resolve([]);
    } catch {
      resolve([]);
    }
  });
}

async function idbGet(storeName, key) {
  const db = await openDB();
  if (!db) {
    if (storeName === "meta") {
      const map = lsRead("meta", {});
      return map[key] || null;
    }
    const items = lsRead(storeName, []);
    return items.find((item) => String(item.id) === String(key)) || null;
  }
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(storeName, "readonly");
      const req = tx.objectStore(storeName).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

async function idbPut(storeName, record) {
  const db = await openDB();
  if (!db) {
    if (storeName === "meta") {
      const map = lsRead("meta", {});
      map[record.key] = record;
      lsWrite("meta", map);
      return record;
    }
    const items = lsRead(storeName, []);
    const idx = items.findIndex((item) => String(item.id) === String(record.id));
    if (idx >= 0) items[idx] = record;
    else items.push(record);
    lsWrite(storeName, items);
    return record;
  }
  return new Promise((resolve, reject) => {
    try {
      const tx = db.transaction(storeName, "readwrite");
      tx.objectStore(storeName).put(record);
      tx.oncomplete = () => resolve(record);
      tx.onerror = () => reject(tx.error || new Error("IndexedDB write failed"));
    } catch (err) {
      reject(err);
    }
  });
}

async function idbDelete(storeName, key) {
  const db = await openDB();
  if (!db) {
    const items = lsRead(storeName, []);
    const next = items.filter((item) => String(item.id) !== String(key));
    lsWrite(storeName, next);
    return next.length !== items.length;
  }
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(storeName, "readwrite");
      tx.objectStore(storeName).delete(key);
      tx.oncomplete = () => resolve(true);
      tx.onerror = () => resolve(false);
    } catch {
      resolve(false);
    }
  });
}

async function nextId(counterKey, existingItems) {
  const meta = await idbGet("meta", counterKey);
  const maxExisting = existingItems.reduce((acc, item) => Math.max(acc, Number(item.id) || 0), 0);
  const next = Math.max(Number(meta?.value) || 0, maxExisting) + 1;
  await idbPut("meta", { key: counterKey, value: next });
  return next;
}

function hydrateProject(proj) {
  return {
    ...proj,
    created_at_fmt: formatTimestamp(proj.created_at),
    updated_at_fmt: formatTimestamp(proj.updated_at),
  };
}

function hydrateExport(exp) {
  return {
    ...exp,
    created_at_fmt: formatTimestamp(exp.created_at),
  };
}

export const browserStorage = {
  getStorageLabel() {
    return useLocalStorageFallback ? "Browser localStorage" : "Browser IndexedDB";
  },

  async listProjects(search = "", limit = 100) {
    const all = await idbGetAll("projects");
    const q = (search || "").trim().toLowerCase();
    const filtered = q
      ? all.filter(
          (p) =>
            (p.name || "").toLowerCase().includes(q) ||
            (p.prompt || "").toLowerCase().includes(q) ||
            (p.diagram_type || "").toLowerCase().includes(q)
        )
      : all;
    filtered.sort((a, b) => {
      const cmp = String(b.updated_at || "").localeCompare(String(a.updated_at || ""));
      return cmp !== 0 ? cmp : Number(b.id) - Number(a.id);
    });
    return filtered.slice(0, limit).map(hydrateProject);
  },

  async getProject(projectId) {
    const proj = await idbGet("projects", Number(projectId));
    return proj ? hydrateProject(proj) : null;
  },

  async saveProject({
    project_id = null,
    name,
    prompt = "",
    diagram_type = "Flowchart",
    direction = "TD",
    theme = "Academic Slate",
    mermaid_code = "",
    tikz_code = "",
    structure_json = "{}",
    engine_used = "rule_based",
  }) {
    const ts = nowIso();
    const existing = project_id != null ? await idbGet("projects", Number(project_id)) : null;
    let id = existing ? existing.id : null;
    if (id == null) {
      const all = await idbGetAll("projects");
      id = await nextId("project_seq", all);
    }
    const record = {
      id,
      name: (name || "").trim() || existing?.name || "Untitled Diagram",
      prompt: prompt ?? existing?.prompt ?? "",
      diagram_type: diagram_type || existing?.diagram_type || "Flowchart",
      direction: direction || existing?.direction || "TD",
      theme: theme || existing?.theme || "Academic Slate",
      mermaid_code: mermaid_code ?? existing?.mermaid_code ?? "",
      tikz_code: tikz_code ?? existing?.tikz_code ?? "",
      structure_json: structure_json ?? existing?.structure_json ?? "{}",
      engine_used: engine_used || existing?.engine_used || "rule_based",
      created_at: existing?.created_at || ts,
      updated_at: ts,
    };
    await idbPut("projects", record);
    return hydrateProject(record);
  },

  async duplicateProject(projectId) {
    const orig = await idbGet("projects", Number(projectId));
    if (!orig) return null;
    return this.saveProject({
      project_id: null,
      name: `${orig.name} (Copy)`,
      prompt: orig.prompt,
      diagram_type: orig.diagram_type,
      direction: orig.direction,
      theme: orig.theme,
      mermaid_code: orig.mermaid_code,
      tikz_code: orig.tikz_code,
      structure_json: orig.structure_json,
      engine_used: orig.engine_used,
    });
  },

  async renameProject(projectId, newName) {
    const orig = await idbGet("projects", Number(projectId));
    if (!orig) return null;
    const clean = (newName || "").trim();
    if (!clean) return hydrateProject(orig);
    const updated = { ...orig, name: clean, updated_at: nowIso() };
    await idbPut("projects", updated);
    return hydrateProject(updated);
  },

  async deleteProject(projectId) {
    return idbDelete("projects", Number(projectId));
  },

  async recordExport({ project_id = null, project_name = "Untitled Diagram", export_format = "PNG", file_path = "" }) {
    const all = await idbGetAll("exports");
    const id = await nextId("export_seq", all);
    const record = {
      id,
      project_id: project_id != null ? Number(project_id) : null,
      project_name: project_name || "Untitled Diagram",
      export_format: String(export_format || "PNG").toUpperCase(),
      file_path: file_path || `browser-download/${(project_name || "diagram").toLowerCase().replace(/[^a-z0-9]+/g, "_")}.${String(export_format || "png").toLowerCase()}`,
      created_at: nowIso(),
    };
    await idbPut("exports", record);
    return hydrateExport(record);
  },

  async listExports(limit = 25) {
    const all = await idbGetAll("exports");
    all.sort((a, b) => {
      const cmp = String(b.created_at || "").localeCompare(String(a.created_at || ""));
      return cmp !== 0 ? cmp : Number(b.id) - Number(a.id);
    });
    return all.slice(0, limit).map(hydrateExport);
  },

  async deleteExport(exportId) {
    return idbDelete("exports", Number(exportId));
  },

  async clearExports() {
    const db = await openDB();
    if (!db) {
      lsWrite("exports", []);
      return true;
    }
    return new Promise((resolve) => {
      try {
        const tx = db.transaction("exports", "readwrite");
        tx.objectStore("exports").clear();
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      } catch {
        resolve(false);
      }
    });
  },

  async getSettings() {
    const meta = await idbGet("meta", "app_settings");
    return meta?.value || null;
  },

  async saveSettings(settings) {
    await idbPut("meta", { key: "app_settings", value: settings });
  },
};
