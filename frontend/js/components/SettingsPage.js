// Settings & Local AI Engine Preferences Page
import { api } from "../api.js";
import { h } from "../utils.js";

const { useEffect, useState } = window.React;

const PREF_LABELS = {
  rule_based: "Rule-Based Engine (Default)",
  nvidia_api: "NVIDIA AI Engine (Optional)",
  auto: "Auto (Use Local Ollama if running, else Rule-Based Engine)",
  local_llm: "Prefer Local LLM (falls back to Rule-Based if unavailable)",
};

export function SettingsPage({
  settings,
  themes,
  directions,
  ollamaStatus,
  nvidiaStatus,
  nvidiaApiKey,
  onChangeNvidiaApiKey,
  onSettingsSaved,
  onRefreshEngine,
  addToast,
}) {
  const [form, setForm] = useState(settings);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setForm(settings);
  }, [settings]);

  const modelChoices = ["auto", ...(ollamaStatus?.models || [])];

  const handleSave = async () => {
    setSaving(true);
    try {
      const res = await api.saveSettings(form);
      onSettingsSaved(res.settings, res.ollama_status, res.compiler_status);
      addToast("Settings saved to local SQLite!", "success");
    } catch (err) {
      addToast(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", gap: "18px" } },
    h(
      "div",
      { className: "card" },
      h("h2", { style: { margin: "0 0 8px 0" } }, "⚙️ Settings & Local AI Engines"),
      h("div", { className: "alert alert-info", style: { marginBottom: 0 } },
        "DiagramAI uses the offline Rule-Based Engine by default with zero API key requirements. Optionally, you can bring your own NVIDIA API key (stored only in this browser session) or connect a local Ollama instance."
      )
    ),

    h(
      "div",
      { className: "split-2" },
      h(
        "div",
        { className: "card", style: { display: "flex", flexDirection: "column", gap: "14px" } },
        h("h3", { className: "card-title" }, "Appearance & Defaults"),
        h("div", null,
          h("label", { className: "label" }, "Application UI Theme"),
          h(
            "div",
            { style: { display: "flex", gap: "8px" } },
            ["Light", "Dark"].map((mode) =>
              h(
                "button",
                {
                  key: mode,
                  className: `btn btn-sm ${form.ui_theme === mode ? "btn-primary" : ""}`,
                  onClick: () => setForm((f) => ({ ...f, ui_theme: mode })),
                },
                mode === "Light" ? "☀️ Light" : "🌙 Dark"
              )
            )
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Default Diagram Theme"),
          h(
            "select",
            {
              className: "select",
              value: form.diagram_theme,
              onChange: (e) => setForm((f) => ({ ...f, diagram_theme: e.target.value })),
            },
            Object.keys(themes || {}).map((t) => h("option", { key: t, value: t }, t))
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Default Diagram Direction"),
          h(
            "select",
            {
              className: "select",
              value: form.default_direction,
              onChange: (e) => setForm((f) => ({ ...f, default_direction: e.target.value })),
            },
            Object.entries(directions || {}).map(([lbl, code]) =>
              h("option", { key: code, value: code }, lbl)
            )
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Default Export Resolution (DPI)"),
          h(
            "select",
            {
              className: "select",
              value: form.export_dpi,
              onChange: (e) => setForm((f) => ({ ...f, export_dpi: parseInt(e.target.value, 10) })),
            },
            [150, 220, 300, 400].map((d) => h("option", { key: d, value: d }, `${d} DPI`))
          )
        ),
        h("label", { style: { display: "flex", alignItems: "center", gap: "8px", fontSize: "0.86rem", cursor: "pointer" } },
          h("input", {
            type: "checkbox",
            checked: !!form.transparent_export,
            onChange: (e) => setForm((f) => ({ ...f, transparent_export: e.target.checked })),
          }),
          "Transparent Background by Default (SVG/PNG)"
        )
      ),

      h(
        "div",
        { className: "card", style: { display: "flex", flexDirection: "column", gap: "14px" } },
        h("h3", { className: "card-title" }, "AI Engine & Optional NVIDIA BYOK"),
        h("div", null,
          h("label", { className: "label" }, "Generation Mode"),
          h(
            "select",
            {
              className: "select",
              value: form.engine_preference || "rule_based",
              onChange: (e) => setForm((f) => ({ ...f, engine_preference: e.target.value })),
            },
            Object.entries(PREF_LABELS).map(([k, lbl]) => h("option", { key: k, value: k }, lbl))
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "NVIDIA API Key (Optional BYOK)"),
          h("input", {
            type: "password",
            className: "input",
            autoComplete: "off",
            placeholder: "nvapi-... (stored in current browser session only)",
            value: nvidiaApiKey || "",
            onChange: (e) => onChangeNvidiaApiKey?.(e.target.value),
          }),
          nvidiaStatus?.env_key_configured &&
            h(
              "div",
              { style: { fontSize: "0.75rem", color: "var(--success)", marginTop: "4px", fontWeight: 600 } },
              "✓ NVIDIA_API_KEY environment variable detected on server (used if session key is blank)."
            ),
          h(
            "div",
            { style: { fontSize: "0.76rem", color: "var(--text-muted)", marginTop: "6px", lineHeight: 1.4 } },
            "Optional. Prompts sent to the NVIDIA API leave your device—keep the Rule-Based Engine active for confidential or unpublished research."
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Ollama Local Endpoint"),
          h("input", {
            className: "input",
            value: form.ollama_url,
            onChange: (e) => setForm((f) => ({ ...f, ollama_url: e.target.value })),
          })
        ),
        h("div", null,
          h("label", { className: "label" }, "Preferred Local Model"),
          h(
            "select",
            {
              className: "select",
              value: form.preferred_model,
              onChange: (e) => setForm((f) => ({ ...f, preferred_model: e.target.value })),
            },
            modelChoices.map((m) => h("option", { key: m, value: m }, m))
          )
        ),
        h("div", null,
          h("label", { className: "label" }, "Manual LaTeX Compiler Path (Optional)"),
          h("input", {
            className: "input",
            placeholder: "Leave blank for automatic detection (pdflatex / xelatex / tectonic)",
            value: form.manual_compiler_path || "",
            onChange: (e) => setForm((f) => ({ ...f, manual_compiler_path: e.target.value })),
          })
        ),
        h("div", { className: "alert alert-info", style: { fontSize: "0.8rem", marginBottom: 0 } },
          h("strong", null, "Optional: Using Local Ollama + IBM Granite Models"),
          h("ol", { style: { margin: "6px 0 0 18px", padding: 0 } },
            h("li", null, "Install Ollama from https://ollama.com/download"),
            h("li", null, "Run Ollama locally: ollama serve"),
            h("li", null, "Pull a local model manually: ollama pull granite3.2:2b"),
            h("li", null, "Click Detect Local Engines below.")
          )
        )
      )
    ),

    h(
      "div",
      { style: { display: "flex", gap: "12px", flexWrap: "wrap" } },
      h("button", { className: "btn btn-primary", disabled: saving, onClick: handleSave },
        saving ? "Saving..." : "💾 Save Settings"
      ),
      h("button", { className: "btn", onClick: onRefreshEngine }, "🔍 Detect Local Engines")
    )
  );
}
