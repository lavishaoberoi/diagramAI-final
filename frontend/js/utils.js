// Shared React helpers, download helper, clipboard copy, and syntax highlighter

export const h = window.React.createElement;
export const Fragment = window.React.Fragment;

export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

export function triggerBase64Download(b64, mime, filename) {
  const byteChars = atob(b64);
  const byteNumbers = new Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) {
    byteNumbers[i] = byteChars.charCodeAt(i);
  }
  const blob = new Blob([new Uint8Array(byteNumbers)], { type: mime });
  triggerBlobDownload(blob, filename);
}

export async function copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text || "");
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text || "";
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    return ok;
  }
}

export function highlightCode(code, lang = "latex") {
  const lines = String(code || "").split("\n");
  return lines.map((line, idx) => {
    const trimmed = line.trim();
    if (
      (lang === "latex" && trimmed.startsWith("%")) ||
      (lang === "mermaid" && trimmed.startsWith("%%")) ||
      (lang === "dot" && (trimmed.startsWith("//") || trimmed.startsWith("#")))
    ) {
      return h("div", { key: idx, className: "tok-cmt" }, line || " ");
    }
    if (lang === "latex") {
      const parts = line.split(/(\\[A-Za-z@]+|\[[^\]]*\]|\{[^}]*\})/g);
      return h(
        "div",
        { key: idx },
        parts.map((part, i) => {
          if (!part) return null;
          if (part.startsWith("\\")) return h("span", { key: i, className: "tok-cmd" }, part);
          if (part.startsWith("[")) return h("span", { key: i, className: "tok-opt" }, part);
          if (part.startsWith("{")) return h("span", { key: i, className: "tok-str" }, part);
          return part;
        })
      );
    }
    return h("div", { key: idx }, line || " ");
  });
}
