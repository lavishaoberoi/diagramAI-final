"""Cross-platform tests for DiagramAI's LaTeX/TikZ compiler detection and PDF compilation."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from services.compilation_service import (
    MAX_PDF_BYTES,
    MAX_TEX_BYTES,
    CompilationService,
)

SIMPLE_VALID_TEX = "\n".join(
    [
        r"\documentclass[tikz,border=12pt]{standalone}",
        r"\begin{document}",
        r"\begin{tikzpicture}",
        r"  \node[draw] (A) {Input};",
        r"  \node[draw, right of=A] (B) {Output};",
        r"  \draw[->] (A) -- (B);",
        r"\end{tikzpicture}",
        r"\end{document}",
    ]
)


def _fake_compile_success(cmd: list[str], *, cwd: str, **_: object) -> MagicMock:
    """Simulate a compiler writing diagram.pdf inside cwd only when passed relative 'diagram.tex'."""
    assert cmd[-1] == "diagram.tex", f"Expected relative filename, got {cmd[-1]}"
    assert "-no-shell-escape" in cmd or cmd[0].lower().endswith("tectonic")
    work = Path(cwd)
    assert (work / "diagram.tex").is_file()
    (work / "diagram.pdf").write_bytes(b"%PDF-1.4\n%simulated-pdf-content\n%%EOF")
    return MagicMock(returncode=0, stdout="Output written on diagram.pdf (1 page).", stderr="")


class TestCompilationService(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = CompilationService(timeout_seconds=15)

    def _run_simulated_compile(self, tmp_dir_name: str, compiler_exe: str, version_line: str) -> None:
        with tempfile.TemporaryDirectory(prefix=tmp_dir_name) as base:
            work_dir = Path(base) / tmp_dir_name
            work_dir.mkdir(parents=True, exist_ok=True)
            ver_proc = MagicMock(returncode=0, stdout=version_line + "\n", stderr="")

            def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
                assert kwargs.get("shell") is False
                if "--version" in cmd:
                    return ver_proc
                return _fake_compile_success(cmd, cwd=str(kwargs["cwd"]))

            with patch.object(
                CompilationService, "_resolve_executable", side_effect=lambda c, sp, pl: compiler_exe if c == "pdflatex" else None
            ), patch("services.compilation_service.tempfile.TemporaryDirectory") as mock_tmp, patch(
                "services.compilation_service.subprocess.run", side_effect=fake_run
            ):
                mock_tmp.return_value.__enter__.return_value = str(work_dir)
                mock_tmp.return_value.__exit__.return_value = False

                res = self.svc.compile_tikz(SIMPLE_VALID_TEX)
                self.assertTrue(res.success, msg=f"Failed for {tmp_dir_name}: {res.errors}")
                self.assertIsNotNone(res.pdf_bytes)
                self.assertTrue(res.pdf_bytes.startswith(b"%PDF-"))

    def test_windows_username_without_spaces(self) -> None:
        self._run_simulated_compile(
            "AliceUser_tex",
            r"C:\Users\Alice\AppData\Local\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe",
            "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)",
        )

    def test_windows_username_with_spaces(self) -> None:
        self._run_simulated_compile(
            "LAVISHA OBEROI_tex",
            r"C:\Users\LAVISHA OBEROI\AppData\Local\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe",
            "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)",
        )

    def test_unicode_username_and_path(self) -> None:
        self._run_simulated_compile(
            "José_Łukasz_日本語_tex",
            r"C:\Users\José Łukasz\MiKTeX\bin\x64\pdflatex.exe",
            "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)",
        )

    def test_temporary_directory_with_spaces(self) -> None:
        self._run_simulated_compile(
            "temp dir with spaces",
            r"C:\Program Files\MiKTeX\miktex\bin\x64\pdflatex.exe",
            "MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)",
        )

    def test_linux_texlive_detection_and_compile(self) -> None:
        with patch.object(CompilationService, "current_platform", return_value="linux"), patch.object(
            CompilationService,
            "_resolve_executable",
            side_effect=lambda c, sp, pl: "/usr/bin/pdflatex" if c == "pdflatex" else None,
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            mock_run.side_effect = [
                MagicMock(returncode=0, stdout="pdfTeX 3.141592653-2.6-1.40.25 (TeX Live 2024)\n", stderr=""),
                MagicMock(returncode=0, stdout="pdfTeX 3.141592653-2.6-1.40.25 (TeX Live 2024)\n", stderr=""),
            ]
            status = self.svc.detect_compiler()
            self.assertTrue(status.available)
            self.assertEqual(status.os_platform, "linux")
            self.assertEqual(status.distribution_label, "TeX Live 2024")
            self.assertEqual(status.available_compilers, ["pdflatex"])

        with patch.object(CompilationService, "current_platform", return_value="linux"):
            self._run_simulated_compile("linux_tmp", "/usr/bin/pdflatex", "pdfTeX 3.14 (TeX Live 2024)")

    def test_macos_mactex_detection_and_compile(self) -> None:
        with patch.object(CompilationService, "current_platform", return_value="macos"), patch.object(
            CompilationService,
            "_resolve_executable",
            side_effect=lambda c, sp, pl: "/Library/TeX/texbin/pdflatex" if c in ("pdflatex", "xelatex") else None,
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0, stdout="pdfTeX 3.141592653 (TeX Live 2024/MacTeX)\n", stderr=""
            )
            status = self.svc.detect_compiler()
            self.assertTrue(status.available)
            self.assertEqual(status.os_platform, "macos")
            self.assertEqual(status.available_compilers, ["pdflatex", "xelatex"])

        with patch.object(CompilationService, "current_platform", return_value="macos"):
            self._run_simulated_compile("macos_tmp", "/Library/TeX/texbin/pdflatex", "pdfTeX 3.14 (TeX Live 2024)")

    def test_miktex_unavailable_graceful_fallback(self) -> None:
        with patch.object(CompilationService, "_resolve_executable", return_value=None):
            status = self.svc.detect_compiler()
            self.assertFalse(status.available)
            self.assertIsNone(status.compiler_name)
            self.assertEqual(status.available_compilers, [])

            res = self.svc.compile_tikz(SIMPLE_VALID_TEX)
            self.assertFalse(res.success)
            self.assertIsNone(res.pdf_bytes)
            self.assertTrue(res.install_instructions)
            self.assertTrue(len(res.errors) > 0)

    def test_missing_latex_package_diagnostic(self) -> None:
        log_output = "! LaTeX Error: File `nonexistentpkg.sty' not found.\n! Emergency stop."
        with patch.object(
            CompilationService, "_resolve_executable", side_effect=lambda c, sp, pl: "/usr/bin/pdflatex" if c == "pdflatex" else None
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            mock_run.side_effect = lambda cmd, **kw: (
                MagicMock(returncode=0, stdout="MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)\n", stderr="")
                if "--version" in cmd
                else MagicMock(returncode=1, stdout=log_output, stderr="")
            )
            res = self.svc.compile_tikz(SIMPLE_VALID_TEX)
            self.assertFalse(res.success)
            self.assertTrue(any("nonexistentpkg.sty" in e for e in res.errors))
            self.assertTrue(any("nonexistentpkg.sty" in ex for ex in res.explanations))

    def test_invalid_tikz_syntax_returns_clear_error(self) -> None:
        log_output = "! Undefined control sequence.\nl.5   \\unknowncmd\n! Emergency stop."
        with patch.object(
            CompilationService, "_resolve_executable", side_effect=lambda c, sp, pl: "/usr/bin/pdflatex" if c == "pdflatex" else None
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            mock_run.side_effect = lambda cmd, **kw: (
                MagicMock(returncode=0, stdout="MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)\n", stderr="")
                if "--version" in cmd
                else MagicMock(returncode=1, stdout=log_output, stderr="")
            )
            res = self.svc.compile_tikz(r"\begin{tikzpicture}\unknowncmd\end{tikzpicture}", auto_fix=False)
            self.assertFalse(res.success)
            self.assertTrue(any("Undefined control sequence" in e for e in res.errors))
            self.assertTrue(any("usetikzlibrary" in ex for ex in res.explanations))

    def test_large_diagram_timeout_and_size_guards(self) -> None:
        # 1. Input exceeding safety limit rejected without invoking subprocess
        oversized = SIMPLE_VALID_TEX + ("\n% " + "x" * MAX_TEX_BYTES)
        res_big = self.svc.compile_tikz(oversized)
        self.assertFalse(res_big.success)
        self.assertTrue(any("safety limit" in e for e in res_big.errors))

        # 2. Large permitted diagram (<512 KB) succeeds cleanly
        many_nodes = "\n".join(f"  \\node[draw] (N{i}) {{Step {i}}};" for i in range(250))
        large_valid = (
            "\\documentclass[tikz,border=12pt]{standalone}\n"
            "\\begin{document}\n\\begin{tikzpicture}\n"
            + many_nodes
            + "\n\\end{tikzpicture}\n\\end{document}\n"
        )
        self.assertLess(len(large_valid.encode("utf-8")), MAX_TEX_BYTES)
        with patch.object(
            CompilationService, "_resolve_executable", side_effect=lambda c, sp, pl: "/usr/bin/pdflatex" if c == "pdflatex" else None
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            mock_run.side_effect = [
                MagicMock(returncode=0, stdout="MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)\n", stderr=""),
                lambda cmd, **kw: _fake_compile_success(cmd, cwd=str(kw["cwd"])),
            ]
            # Use callable side_effect cleanly
            calls = {"n": 0}

            def _side(cmd: list[str], **kw: object) -> MagicMock:
                calls["n"] += 1
                if calls["n"] == 1:
                    return MagicMock(returncode=0, stdout="MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)\n", stderr="")
                return _fake_compile_success(cmd, cwd=str(kw["cwd"]))

            mock_run.side_effect = _side
            res_ok = self.svc.compile_tikz(large_valid)
            self.assertTrue(res_ok.success)

        # 3. Timeout handled cleanly
        with patch.object(
            CompilationService, "_resolve_executable", side_effect=lambda c, sp, pl: "/usr/bin/pdflatex" if c == "pdflatex" else None
        ), patch("services.compilation_service.subprocess.run") as mock_run:
            def _timeout_side(cmd: list[str], **kw: object) -> MagicMock:
                if "--version" in cmd:
                    return MagicMock(returncode=0, stdout="MiKTeX-pdfTeX 4.23 (MiKTeX 25.12)\n", stderr="")
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=15)

            mock_run.side_effect = _timeout_side
            res_to = self.svc.compile_tikz(SIMPLE_VALID_TEX)
            self.assertFalse(res_to.success)
            self.assertTrue(any("timed out" in e.lower() for e in res_to.errors))

    def test_manual_compiler_path_validation_blocks_arbitrary_binaries(self) -> None:
        self.assertIsNone(CompilationService.validate_manual_compiler_path(r"C:\Windows\System32\cmd.exe"))
        with tempfile.TemporaryDirectory() as tmp:
            fake_pdflatex = Path(tmp) / "pdflatex.exe"
            fake_pdflatex.write_text("", encoding="utf-8")
            validated = CompilationService.validate_manual_compiler_path(str(fake_pdflatex))
            self.assertIsNotNone(validated)
            self.assertEqual(validated[0], "pdflatex")


if __name__ == "__main__":
    unittest.main()
