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

    _ER_CONNECTOR_RE = re.compile(r"[|o\}][|o\}]?(?:--|\.\.)[|o\{][|o\{]?")
    _PAIR_OPEN_TO_CLOSE = {"[": "]", "{": "}", "(": ")"}
    _PAIR_CLOSE_TO_OPEN = {"]": "[", "}": "{", ")": "("}
    _PAIR_NAMES = {
        "[": "square brackets '[' and ']'",
        "{": "curly braces '{' and '}'",
        "(": "parentheses '(' and ')'",
    }

    @classmethod
    def _strip_mermaid_comment(cls, line: str) -> str:
        """Strip %% comments outside double-quoted strings."""
        in_quotes = False
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '"' and (i == 0 or line[i - 1] != "\\"):
                in_quotes = not in_quotes
            elif not in_quotes and line[i : i + 2] == "%%":
                return line[:i]
            i += 1
        return line

    @classmethod
    def _scan_mermaid_block(cls, lines: list[str], first_lower: str) -> tuple[list[str], bool, list[str]]:
        """Scan Mermaid block across all lines, ignoring quoted text and comments.

        Returns (errors, unclosed_quote, unclosed_delimiters).
        """
        errors: list[str] = []
        if first_lower.startswith(("flowchart", "graph", "statediagram")):
            in_quotes = False
            stack: list[tuple[str, int]] = []
            for idx, raw_ln in enumerate(lines[1:], start=2):
                cleaned = cls._strip_mermaid_comment(raw_ln)
                for i, ch in enumerate(cleaned):
                    if ch == '"' and (i == 0 or cleaned[i - 1] != "\\"):
                        in_quotes = not in_quotes
                        continue
                    if in_quotes:
                        continue
                    if ch in cls._PAIR_OPEN_TO_CLOSE:
                        stack.append((ch, idx))
                    elif ch in cls._PAIR_CLOSE_TO_OPEN:
                        expected_open = cls._PAIR_CLOSE_TO_OPEN[ch]
                        if stack and stack[-1][0] == expected_open:
                            stack.pop()
                        elif any(item[0] == expected_open for item in stack):
                            # Pop until matching opener
                            while stack and stack[-1][0] != expected_open:
                                unclosed_ch, unclosed_ln = stack.pop()
                                errors.append(f"Line {unclosed_ln}: Unbalanced {cls._PAIR_NAMES[unclosed_ch]}.")
                            if stack:
                                stack.pop()
                        else:
                            errors.append(f"Line {idx}: Unbalanced {cls._PAIR_NAMES[expected_open]}.")
            if in_quotes:
                errors.append("Unclosed double quote in diagram.")
            unclosed_chars = [ch for ch, _ in stack]
            for ch, ln_num in stack:
                errors.append(f"Line {ln_num}: Unbalanced {cls._PAIR_NAMES[ch]}.")
            return errors, in_quotes, unclosed_chars

        if first_lower.startswith(("erdiagram", "classdiagram")):
            in_quotes = False
            brace_depth = 0
            for idx, raw_ln in enumerate(lines[1:], start=2):
                cleaned = cls._strip_mermaid_comment(raw_ln)
                if first_lower.startswith("erdiagram"):
                    cleaned = cls._ER_CONNECTOR_RE.sub(" ", cleaned)
                for i, ch in enumerate(cleaned):
                    if ch == '"' and (i == 0 or cleaned[i - 1] != "\\"):
                        in_quotes = not in_quotes
                        continue
                    if in_quotes:
                        continue
                    if ch == "{":
                        brace_depth += 1
                    elif ch == "}":
                        if brace_depth > 0:
                            brace_depth -= 1
                        else:
                            errors.append(f"Line {idx}: Unexpected closing brace '}}' in class/entity block.")
            if in_quotes:
                errors.append("Unclosed double quote in diagram.")
            if brace_depth > 0:
                errors.append(f"Unbalanced class/entity braces: {brace_depth} unclosed '{{'.")
            return errors, in_quotes, ["{"] * brace_depth

        return [], False, []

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
            scan_lines = ["flowchart TD", *lines]
            scan_first = "flowchart td"
        else:
            scan_lines = lines
            scan_first = first

        block_errors, _, _ = self._scan_mermaid_block(scan_lines, scan_first)
        errors.extend(block_errors)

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
        lines = [ln.rstrip() for ln in text.splitlines()]
        first = lines[0].strip().lower()
        if not any(first.startswith(h) for h in self._MERMAID_HEADERS):
            lines.insert(0, "flowchart TD")
            first = "flowchart td"

        non_empty = [ln for ln in lines if ln.strip()]
        _, in_quotes, unclosed_delims = self._scan_mermaid_block(non_empty, first)

        if first.startswith(("flowchart", "graph", "statediagram")):
            suffix = ""
            if in_quotes:
                suffix += '"'
            for opener in reversed(unclosed_delims):
                suffix += self._PAIR_OPEN_TO_CLOSE.get(opener, "")
            if suffix:
                for i in range(len(lines) - 1, -1, -1):
                    if lines[i].strip():
                        lines[i] = lines[i] + suffix
                        break
        elif first.startswith(("erdiagram", "classdiagram")):
            if in_quotes:
                for i in range(len(lines) - 1, -1, -1):
                    if lines[i].strip():
                        lines[i] = lines[i] + '"'
                        break
            if unclosed_delims:
                lines.extend(["    }" for _ in unclosed_delims])

        return "\n".join(lines)

    def _quick_mermaid_valid(self, code: str) -> bool:
        lines = [ln.rstrip() for ln in code.splitlines() if ln.strip()]
        if not lines:
            return False
        first = lines[0].strip().lower()
        if not any(first.startswith(h) for h in self._MERMAID_HEADERS):
            return False
        errors, _, _ = self._scan_mermaid_block(lines, first)
        return len(errors) == 0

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

        # Check brace balance (ignoring % comments and escaped \{ and \})
        no_comments = "\n".join(re.split(r"(?<!\\)%", ln, maxsplit=1)[0] for ln in text.splitlines())
        unescaped = re.sub(r"\\[\{\}]", "", no_comments)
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
