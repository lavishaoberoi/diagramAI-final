"""Syntax validation and automatic correction for Mermaid and LaTeX/TikZ code."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    """Result of validating Mermaid or TikZ source."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    fixed_code: str = ""
    auto_fixed: bool = False


class ValidationService:
    """Validates and repairs Mermaid and LaTeX/TikZ diagram syntax."""

    _MERMAID_HEADERS = (
        "flowchart",
        "graph",
        "sequencediagram",
        "classdiagram",
        "erdiagram",
        "statediagram",
    )

    def validate_mermaid(self, code: str) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        text = (code or "").strip()
        if not text:
            return ValidationResult(
                is_valid=False,
                errors=["Mermaid source is empty."],
                fixed_code='flowchart TD\n    N1["Empty Diagram"]',
                auto_fixed=True,
            )

        lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
        first = lines[0].strip().lower()
        if not any(first.startswith(h) for h in self._MERMAID_HEADERS):
            errors.append("Missing valid Mermaid diagram header (e.g., 'flowchart TD', 'erDiagram', 'classDiagram', 'sequenceDiagram').")

        # Check bracket/brace/paren/quote balance per line (for flowchart/graph)
        if first.startswith(("flowchart", "graph")):
            for idx, ln in enumerate(lines[1:], start=2):
                stripped = ln.strip()
                if stripped.startswith("%%"):
                    continue
                if stripped.count('"') % 2 != 0:
                    errors.append(f"Line {idx}: Unclosed double quote.")
                if stripped.count("[") != stripped.count("]"):
                    errors.append(f"Line {idx}: Unbalanced square brackets '[' and ']'.")
                if stripped.count("{") != stripped.count("}"):
                    errors.append(f"Line {idx}: Unbalanced curly braces '{{' and '}}'.")
                if stripped.count("(") != stripped.count(")"):
                    errors.append(f"Line {idx}: Unbalanced parentheses '(' and ')'.")
        elif first.startswith(("erdiagram", "classdiagram")):
            open_braces = sum(ln.count("{") for ln in lines)
            close_braces = sum(ln.count("}") for ln in lines)
            if open_braces != close_braces:
                errors.append(f"Unbalanced class/entity braces: {open_braces} '{{' vs {close_braces} '}}'.")

        if len(lines) < 2:
            warnings.append("Diagram contains a header without any nodes or relationships.")

        if errors:
            fixed = self.auto_fix_mermaid(text)
            recheck = self._quick_mermaid_valid(fixed)
            return ValidationResult(
                is_valid=recheck,
                errors=errors,
                warnings=warnings,
                fixed_code=fixed,
                auto_fixed=fixed != text,
            )

        return ValidationResult(is_valid=True, errors=[], warnings=warnings, fixed_code=text, auto_fixed=False)

    def auto_fix_mermaid(self, code: str) -> str:
        text = (code or "").strip()
        if not text:
            return 'flowchart TD\n    N1["Start"]'
        lines = text.splitlines()
        first = lines[0].strip().lower()
        if not any(first.startswith(h) for h in self._MERMAID_HEADERS):
            lines.insert(0, "flowchart TD")

        fixed_lines: list[str] = [lines[0]]
        is_flow = lines[0].strip().lower().startswith(("flowchart", "graph"))
        for ln in lines[1:]:
            s = ln.rstrip()
            if is_flow:
                if s.count('"') % 2 != 0:
                    s += '"'
                if s.count("[") > s.count("]"):
                    s += "]" * (s.count("[") - s.count("]"))
                if s.count("{") > s.count("}"):
                    s += "}" * (s.count("{") - s.count("}"))
                if s.count("(") > s.count(")"):
                    s += ")" * (s.count("(") - s.count(")"))
            fixed_lines.append(s)

        if lines[0].strip().lower().startswith(("erdiagram", "classdiagram")):
            joined = "\n".join(fixed_lines)
            diff = joined.count("{") - joined.count("}")
            if diff > 0:
                fixed_lines.extend(["    }" for _ in range(diff)])

        return "\n".join(fixed_lines)

    def _quick_mermaid_valid(self, code: str) -> bool:
        lines = [ln.strip() for ln in code.splitlines() if ln.strip()]
        if not lines:
            return False
        if not any(lines[0].lower().startswith(h) for h in self._MERMAID_HEADERS):
            return False
        if lines[0].lower().startswith(("flowchart", "graph")):
            for ln in lines[1:]:
                if ln.count('"') % 2 != 0 or ln.count("[") != ln.count("]") or ln.count("{") != ln.count("}") or ln.count("(") != ln.count(")"):
                    return False
        return True

    def validate_tikz(self, code: str) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        text = (code or "").strip()
        if not text:
            return ValidationResult(
                is_valid=False,
                errors=["LaTeX/TikZ source is empty."],
                fixed_code=self.auto_fix_tikz(""),
                auto_fixed=True,
            )

        if r"\documentclass" not in text:
            errors.append(r"Missing \documentclass declaration.")
        if "tikz" not in text:
            errors.append(r"Missing TikZ package or standalone tikz option.")
        if r"\begin{document}" not in text:
            errors.append(r"Missing \begin{document}.")
        if r"\end{document}" not in text:
            errors.append(r"Missing \end{document}.")
        if r"\begin{tikzpicture}" not in text:
            errors.append(r"Missing \begin{tikzpicture}.")
        if r"\end{tikzpicture}" not in text:
            errors.append(r"Missing \end{tikzpicture}.")

        # Check brace balance (ignoring escaped \{ and \})
        unescaped = re.sub(r"\\[\{\}]", "", text)
        open_b = unescaped.count("{")
        close_b = unescaped.count("}")
        if open_b != close_b:
            errors.append(f"Unbalanced LaTeX braces: {open_b} '{{' vs {close_b} '}}'.")

        # Check missing semicolons on \node or \draw statements inside tikzpicture
        in_tikz = False
        for idx, raw_ln in enumerate(text.splitlines(), start=1):
            ln = raw_ln.strip()
            if r"\begin{tikzpicture}" in ln:
                in_tikz = True
                continue
            if r"\end{tikzpicture}" in ln:
                in_tikz = False
                continue
            if in_tikz and (ln.startswith(r"\node") or ln.startswith(r"\draw") or ln.startswith(r"\path")):
                code_part = re.split(r"(?<!\\)%", ln, maxsplit=1)[0].rstrip()
                if code_part and not code_part.endswith(";") and not code_part.endswith("{") and not code_part.endswith("["):
                    errors.append(f"Line {idx}: TikZ statement missing trailing semicolon ';'.")

        if errors:
            fixed = self.auto_fix_tikz(text)
            re_ok = (
                r"\documentclass" in fixed
                and r"\begin{document}" in fixed
                and r"\end{document}" in fixed
                and r"\begin{tikzpicture}" in fixed
                and r"\end{tikzpicture}" in fixed
            )
            return ValidationResult(
                is_valid=re_ok and open_b == close_b,
                errors=errors,
                warnings=warnings,
                fixed_code=fixed,
                auto_fixed=fixed != text,
            )

        return ValidationResult(is_valid=True, errors=[], warnings=warnings, fixed_code=text, auto_fixed=False)

    def auto_fix_tikz(self, code: str) -> str:
        text = (code or "").strip()
        if not text:
            return "\n".join(
                [
                    r"\documentclass[tikz,border=12pt]{standalone}",
                    r"\usetikzlibrary{arrows.meta,positioning}",
                    r"\begin{document}",
                    r"\begin{tikzpicture}",
                    r"  \node[draw, rounded corners] (N1) {Diagram};",
                    r"\end{tikzpicture}",
                    r"\end{document}",
                ]
            )

        lines = text.splitlines()
        has_docclass = any(r"\documentclass" in ln for ln in lines)
        if not has_docclass:
            lines.insert(0, r"\documentclass[tikz,border=12pt]{standalone}")
            lines.insert(1, r"\usetikzlibrary{arrows.meta,positioning,shapes.geometric}")

        joined = "\n".join(lines)
        if "tikz" not in joined:
            lines.insert(1, r"\usepackage{tikz}")
        if r"\begin{document}" not in joined:
            # Insert before \begin{tikzpicture} or after preamble
            idx = next((i for i, l in enumerate(lines) if r"\begin{tikzpicture}" in l), len(lines))
            lines.insert(idx, r"\begin{document}")
        joined = "\n".join(lines)
        if r"\begin{tikzpicture}" not in joined:
            idx = next((i for i, l in enumerate(lines) if r"\begin{document}" in l), 0) + 1
            lines.insert(idx, r"\begin{tikzpicture}[>=Stealth]")

        # Fix missing semicolons on single-line \node / \draw statements inside tikzpicture
        fixed_lines: list[str] = []
        in_tikz = False
        for ln in lines:
            stripped = ln.strip()
            if r"\begin{tikzpicture}" in stripped:
                in_tikz = True
            elif r"\end{tikzpicture}" in stripped:
                in_tikz = False
            elif in_tikz and (stripped.startswith(r"\node") or stripped.startswith(r"\draw") or stripped.startswith(r"\path")):
                code_part = re.split(r"(?<!\\)%", ln, maxsplit=1)[0].rstrip()
                if code_part and not code_part.endswith(";") and not code_part.endswith("{") and not code_part.endswith("["):
                    ln = code_part + ";"
            fixed_lines.append(ln)

        joined = "\n".join(fixed_lines)
        if r"\end{tikzpicture}" not in joined:
            end_doc_idx = next((i for i, l in enumerate(fixed_lines) if r"\end{document}" in l), len(fixed_lines))
            fixed_lines.insert(end_doc_idx, r"\end{tikzpicture}")
        joined = "\n".join(fixed_lines)
        if r"\end{document}" not in joined:
            fixed_lines.append(r"\end{document}")

        # Balance braces if unescaped open > close
        result = "\n".join(fixed_lines)
        unescaped = re.sub(r"\\[\{\}]", "", result)
        diff = unescaped.count("{") - unescaped.count("}")
        if diff > 0:
            result = result.replace(r"\end{tikzpicture}", ("}" * diff) + "\n" + r"\end{tikzpicture}", 1)
        return result
