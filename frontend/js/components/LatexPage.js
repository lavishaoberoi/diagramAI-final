// LaTeX & TikZ Workbench – Edit, Validate, Auto-Fix, Compile & Export
import { api } from "../api.js";
import { copyToClipboard, h, highlightCode, triggerBase64Download, triggerBlobDownload } from "../utils.js";

const { useEffect, useState } = window.React;

const DEFAULT_FALLBACK_TEX = [
  "\\documentclass[tikz,border=12pt]{standalone}",
  "\\usepackage[T1]{fontenc}",
  "\\usetikzlibrary{arrows.meta,positioning,shapes.geometric}",
  "\\begin{document}",
  "\\begin{tikzpicture}[node distance=1.4cm, >=Stealth]",
  "  \\node[rectangle, rounded corners, draw=blue!70!black, fill=blue!6, thick] (A) {Input Prompt};",
  "  \\node[rectangle, rounded corners, draw=teal!70!black, fill=teal!8, thick, right=of A] (B) {TikZ Diagram};",
  "  \\draw[->, thick] (A) -- (B);",
  "\\end{tikzpicture}",
  "\\end{document}",
].join("\n");

export function LatexPage({
  tikzCode,
  onChangeTikzCode,
  compilerStatus,
  settings,
  onDetectCompiler,
  projectId,
  projectName,
  onExportRecorded,
  addToast,
}) {
  const code = tikzCode || DEFAULT_FALLBACK_TEX;
  const [validationResult, setValidationResult] = useState(null);
  const [compileResult, setCompileResult] = useState(null);
  const [compiling, setCompiling] = useState(false);
  const [detecting, setDetecting] = useState(false);
  const [showSetupGuide, setShowSetupGuide] = useState(false);
  const [manualPath, setManualPath] = useState(settings?.manual_compiler_path || "");

  useEffect(() => {
    setManualPath(settings?.manual_compiler_path || "");
  }, [settings?.manual_compiler_path]);

  const compilerAvailable = !!compilerStatus?.available;
  const osPlat = compilerStatus?.os_platform || "windows";
  const distLabel = compilerStatus?.distribution_label || compilerStatus?.compiler_name || "";
  const slug = (projectName || "diagram").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_") || "diagram";

  const handleDetect = async (overridePath) => {
    if (!onDetectCompiler) return;
    setDetecting(true);
    try {
      const updated = await onDetectCompiler(overridePath);
      if (updated?.available) {
        setShowSetupGuide(false);
      }
    } finally {
      setDetecting(false);
    }
  };

  const handleValidate = async () => {
    try {
      const res = await api.validateTikz(code);
      setValidationResult(res);
      if (res.is_valid) {
        addToast("TikZ/LaTeX syntax check passed with 0 errors.", "success");
      } else {
        addToast(`Found ${res.errors.length} LaTeX/TikZ syntax issue(s).`, "warning");
      }
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleAutoFix = async () => {
    try {
      const res = await api.validateTikz(code);
      setValidationResult(res);
      if (res.fixed_code && res.fixed_code !== code) {
        onChangeTikzCode(res.fixed_code);
        addToast("Applied automatic LaTeX/TikZ syntax fixes.", "success");
      } else if (res.is_valid) {
        addToast("No fixes needed — LaTeX/TikZ syntax is already valid.", "info");
      } else {
        addToast("Could not automatically repair all issues; inspect braces and TikZ libraries.", "warning");
      }
    } catch (err) {
      addToast(err.message, "error");
    }
  };

  const handleCompile = async () => {
    if (!compilerAvailable) return;
    setCompiling(true);
    try {
      const res = await api.compileTikz(code, true);
      setCompileResult(res);
      if (res.success) {
        addToast(`Compiled PDF successfully with ${res.compiler_used}!`, "success");
      } else {
        addToast("LaTeX compilation did not produce a PDF.", "warning");
      }
    } catch (err) {
      addToast(err.message, "error");
    } finally {
      setCompiling(false);
    }
  };

  const handleDownloadTex = async () => {
    const blob = new Blob([code], { type: "application/x-tex" });
    triggerBlobDownload(blob, `${slug}.tex`);
    try {
      await api.recordExport({
        project_id: projectId ?? null,
        project_name: projectName || "tikz_diagram",
        export_format: "TEX",
        file_path: `${slug}.tex`,
      });
      await onExportRecorded?.();
      addToast(`Downloaded ${slug}.tex`, "success");
    } catch (err) {
      addToast(`Downloaded ${slug}.tex, but failed to record export: ${err.message}`, "warning");
    }
  };

  const handleCopy = async () => {
    const ok = await copyToClipboard(code);
    addToast(ok ? "Copied LaTeX/TikZ source to clipboard." : "Failed to copy.", ok ? "success" : "error");
  };

  const handleCopyCmd = async (cmd) => {
    const ok = await copyToClipboard(cmd);
    if (ok) addToast(`Copied command: ${cmd}`, "info");
  };

  const renderOsGuide = () => {
    if (osPlat === "macos") {
      return h(
        "div",
        { className: "setup-options-grid" },
        h("div", { className: "setup-option" },
          h("div", { className: "setup-option-title" }, "1. MacTeX (Homebrew)"),
          h("div", { className: "setup-cmd-row" },
            h("code", null, "brew install --cask mactex-no-gui"),
            h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("brew install --cask mactex-no-gui") }, "Copy")
          )
        ),
        h("div", { className: "setup-option" },
          h("div", { className: "setup-option-title" }, "2. Tectonic (Lightweight)"),
          h("div", { className: "setup-cmd-row" },
            h("code", null, "brew install tectonic"),
            h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("brew install tectonic") }, "Copy")
          )
        )
      );
    }
    if (osPlat === "linux") {
      return h(
        "div",
        { className: "setup-options-grid" },
        h("div", { className: "setup-option" },
          h("div", { className: "setup-option-title" }, "1. Ubuntu / Debian (TeX Live)"),
          h("div", { className: "setup-cmd-row" },
            h("code", null, "sudo apt install texlive-latex-base texlive-pictures"),
            h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("sudo apt install texlive-latex-base texlive-pictures") }, "Copy")
          )
        ),
        h("div", { className: "setup-option" },
          h("div", { className: "setup-option-title" }, "2. Fedora (TeX Live)"),
          h("div", { className: "setup-cmd-row" },
            h("code", null, "sudo dnf install texlive-scheme-basic texlive-pgf"),
            h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("sudo dnf install texlive-scheme-basic texlive-pgf") }, "Copy")
          )
        )
      );
    }
    return h(
      "div",
      { className: "setup-options-grid" },
      h("div", { className: "setup-option" },
        h("div", { className: "setup-option-title" }, "1. MiKTeX (Recommended on Windows)"),
        h("div", { className: "setup-cmd-row" },
          h("code", null, "winget install MiKTeX.MiKTeX"),
          h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("winget install MiKTeX.MiKTeX") }, "Copy")
        )
      ),
      h("div", { className: "setup-option" },
        h("div", { className: "setup-option-title" }, "2. Tectonic (Lightweight)"),
        h("div", { className: "setup-cmd-row" },
          h("code", null, "winget install Tectonic.Tectonic"),
          h("button", { className: "btn btn-sm", onClick: () => handleCopyCmd("winget install Tectonic.Tectonic") }, "Copy")
        )
      ),
      h("div", { className: "setup-option" },
        h("div", { className: "setup-option-title" }, "3. TeX Live"),
        h("div", { style: { fontSize: "0.8rem", color: "var(--text-secondary)" } },
          "Install from ",
          h("code", null, "https://tug.org/texlive/")
        )
      )
    );
  };

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", gap: "18px" } },
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "workbench-header" },
        h(
          "div",
          null,
          h("h2", { style: { margin: "0 0 4px 0" } }, "📐 LaTeX & TikZ Workbench"),
          h(
            "p",
            { style: { margin: 0, color: "var(--text-secondary)", fontSize: "0.86rem" } },
            "Edit, validate, auto-repair, export .tex, and locally compile TikZ figures."
          )
        ),
        h(
          "div",
          { className: "compiler-status-group" },
          compilerAvailable
            ? h(
                "div",
                {
                  className: "badge badge-llm",
                  title: compilerStatus.compiler_version || compilerStatus.compiler_name,
                },
                `● Local LaTeX Compiler: Detected | ${distLabel} | Ready`
              )
            : h(
                "span",
                { className: "badge badge-neutral" },
                "○ Local LaTeX Compiler: Not Detected"
              ),
          compilerAvailable &&
            compilerStatus.available_compilers?.length > 0 &&
            h(
              "span",
              {
                className: "badge badge-neutral",
                title: compilerStatus.compiler_version || "Detected local engines",
              },
              `Engines: ${compilerStatus.available_compilers.join(", ")}`
            ),
          h(
            "button",
            {
              className: "btn btn-sm",
              disabled: detecting,
              onClick: () => handleDetect(undefined),
              title: "Re-scan system PATH and standard TeX directories without restarting",
            },
            detecting ? "Checking..." : "↻ Detect Compiler"
          ),
          !compilerAvailable &&
            h(
              "button",
              {
                className: "btn btn-sm",
                onClick: () => setShowSetupGuide((v) => !v),
              },
              showSetupGuide ? "Hide Setup" : "Install / Path"
            )
        )
      ),

      // Compact informational notification only when compiler is unavailable
      !compilerAvailable &&
        h(
          "div",
          { className: "compact-info-strip" },
          h(
            "span",
            null,
            "ℹ PDF compilation requires an optional local LaTeX installation (MiKTeX, TeX Live, MacTeX, or Tectonic). Source editing, syntax validation, .tex download, and SVG/PNG/PDF diagram exports remain fully functional."
          )
        ),

      // Collapsible OS setup guide + manual path override (only shown when requested & unavailable)
      !compilerAvailable &&
        showSetupGuide &&
        h(
          "div",
          { className: "setup-guide-panel" },
          h(
            "div",
            { style: { fontWeight: 700, fontSize: "0.86rem", marginBottom: "8px" } },
            `Optional Local LaTeX Setup (${osPlat.toUpperCase()} · 100% Offline · No API Keys)`
          ),
          renderOsGuide(),
          h(
            "div",
            { style: { marginTop: "12px", paddingTop: "10px", borderTop: "1px solid var(--border)" } },
            h("label", { className: "label" }, "Manual Compiler Path (optional if auto-detection misses custom install)"),
            h(
              "div",
              { style: { display: "flex", gap: "8px", flexWrap: "wrap" } },
              h("input", {
                className: "input",
                style: { flex: 1, minWidth: "240px" },
                placeholder: osPlat === "windows"
                  ? "e.g. C:\\Program Files\\MiKTeX\\miktex\\bin\\x64\\pdflatex.exe"
                  : "/Library/TeX/texbin/pdflatex",
                value: manualPath,
                onChange: (e) => setManualPath(e.target.value),
              }),
              h(
                "button",
                { className: "btn btn-primary btn-sm", disabled: detecting, onClick: () => handleDetect(manualPath) },
                "Apply & Detect"
              ),
              manualPath &&
                h(
                  "button",
                  {
                    className: "btn btn-sm",
                    disabled: detecting,
                    onClick: () => {
                      setManualPath("");
                      handleDetect("");
                    },
                  },
                  "Clear"
                )
            )
          ),
          h(
            "div",
            { style: { fontSize: "0.78rem", color: "var(--text-muted)", marginTop: "8px" } },
            "After installation completes, click ",
            h("strong", null, "↻ Detect Compiler"),
            " above to enable PDF compilation without restarting DiagramAI."
          )
        )
    ),

    h(
      "div",
      { className: "split-2" },
      h(
        "div",
        { className: "card", style: { display: "flex", flexDirection: "column", gap: "12px" } },
        h(
          "div",
          { className: "card-header", style: { marginBottom: 0 } },
          h("h3", { className: "card-title" }, "Editable TikZ / LaTeX Source"),
          h("button", { className: "btn btn-sm", onClick: handleCopy }, "📋 Copy Code")
        ),
        h("textarea", {
          className: "textarea code-textarea",
          rows: 19,
          wrap: "off",
          spellCheck: false,
          value: code,
          onChange: (e) => onChangeTikzCode(e.target.value),
        }),
        h(
          "div",
          { style: { display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "8px" } },
          h("button", { className: "btn btn-sm", onClick: handleValidate }, "✓ Validate"),
          h("button", { className: "btn btn-sm", onClick: handleAutoFix }, "🔧 Auto-Fix"),
          h(
            "button",
            {
              className: "btn btn-primary btn-sm",
              disabled: compiling || !compilerAvailable,
              title: compilerAvailable
                ? `Compile PDF locally with ${compilerStatus.compiler_name}`
                : "Requires an optional local LaTeX compiler (MiKTeX, TeX Live, MacTeX, or Tectonic)",
              onClick: handleCompile,
            },
            compiling ? "Compiling..." : "⚙️ Compile TikZ"
          ),
          h("button", { className: "btn btn-sm", onClick: handleDownloadTex }, "⬇ .tex")
        )
      ),

      h(
        "div",
        { className: "card", style: { display: "flex", flexDirection: "column", gap: "12px" } },
        h("h3", { className: "card-title" }, "Syntax Highlighted View & Diagnostics"),
        h("div", { className: "code-box" }, highlightCode(code, "latex")),

        validationResult &&
          (validationResult.is_valid
            ? h("div", { className: "alert alert-success" }, "TikZ/LaTeX structural syntax check passed with 0 errors.")
            : h(
                "div",
                { className: "alert alert-danger" },
                h("strong", null, "Syntax issues detected:"),
                h(
                  "ul",
                  { style: { margin: "6px 0 0 18px", padding: 0 } },
                  (validationResult.errors || []).map((err, i) => h("li", { key: i }, err))
                )
              )),

        compileResult &&
          (compileResult.success && compileResult.pdf_base64
            ? h(
                "div",
                { className: "alert alert-success" },
                h("div", { style: { marginBottom: "8px" } }, `Compiled PDF successfully with ${compileResult.compiler_used}!`),
                h(
                  "button",
                  {
                    className: "btn btn-primary btn-sm",
                    onClick: async () => {
                      triggerBase64Download(compileResult.pdf_base64, "application/pdf", `${slug}_compiled.pdf`);
                      try {
                        await api.recordExport({
                          project_id: projectId ?? null,
                          project_name: projectName || "tikz_diagram",
                          export_format: "PDF",
                          file_path: `${slug}_compiled.pdf`,
                        });
                        await onExportRecorded?.();
                      } catch (err) {
                        addToast(`PDF downloaded, but failed to record export: ${err.message}`, "warning");
                      }
                    },
                  },
                  "⬇ Download Compiled PDF"
                )
              )
            : h(
                "div",
                { className: "alert alert-danger" },
                h("strong", null, "Compilation did not produce a PDF."),
                (compileResult.errors || []).map((err, i) => h("div", { key: i, style: { marginTop: "4px" } }, `• ${err}`)),
                (compileResult.explanations || []).map((exp, i) =>
                  h("div", { key: `ex-${i}`, style: { marginTop: "4px", fontStyle: "italic" } }, exp)
                ),
                compileResult.log_output &&
                  h(
                    "pre",
                    { style: { marginTop: "8px", maxHeight: "150px", overflow: "auto", fontSize: "0.74rem", background: "rgba(0,0,0,0.2)", padding: "8px", borderRadius: "6px" } },
                    compileResult.log_output.slice(-2500)
                  )
              ))
      )
    )
  );
}
