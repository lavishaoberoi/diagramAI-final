"""Cross-platform local LaTeX/TikZ compiler detection, safe execution, and diagnostics."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from services.validation_service import ValidationService

MAX_TEX_BYTES = 512 * 1024  # 512 KB input guard
MAX_PDF_BYTES = 50 * 1024 * 1024  # 50 MB output guard
MAX_LOG_CHARS = 4000
DEFAULT_COMPILE_TIMEOUT = 45
ALLOWED_COMPILER_STEMS = ("pdflatex", "xelatex", "lualatex", "tectonic")


@dataclass
class CompilerStatus:
    """Availability of optional local LaTeX compilers."""

    available: bool
    compiler_name: str | None = None
    compiler_version: str | None = None
    distribution_label: str | None = None
    compiler_path: str | None = None
    available_compilers: list[str] = field(default_factory=list)
    os_platform: str = field(default_factory=lambda: CompilationService.current_platform())
    is_manual_override: bool = False


@dataclass
class CompilationResult:
    """Result of compiling a LaTeX/TikZ document."""

    success: bool
    compiler_used: str = ""
    pdf_bytes: bytes | None = None
    log_output: str = ""
    errors: list[str] = field(default_factory=list)
    explanations: list[str] = field(default_factory=list)
    install_instructions: str = ""


class CompilationService:
    """Detects optional local pdfLaTeX/XeLaTeX/LuaLaTeX/Tectonic and compiles TikZ safely."""

    COMPILERS = ALLOWED_COMPILER_STEMS

    def __init__(self, timeout_seconds: int = DEFAULT_COMPILE_TIMEOUT) -> None:
        self.validator = ValidationService()
        self.timeout_seconds = max(5, int(timeout_seconds))

    @staticmethod
    def current_platform() -> str:
        sys_name = platform.system().lower()
        if sys_name == "windows" or os.name == "nt":
            return "windows"
        if sys_name == "darwin":
            return "macos"
        return "linux"

    @staticmethod
    def validate_manual_compiler_path(manual_path: str | None) -> tuple[str, str] | None:
        """Validate a user-supplied compiler executable path without running arbitrary binaries."""
        raw = (manual_path or "").strip().strip('"').strip("'")
        if not raw:
            return None
        try:
            candidate = Path(raw).expanduser()
            if not candidate.is_file():
                return None
        except OSError:
            return None

        stem = candidate.stem.lower()
        if stem not in ALLOWED_COMPILER_STEMS:
            return None
        return stem, str(candidate)

    def detect_compiler(self, manual_path: str | None = None) -> CompilerStatus:
        """Detect available local LaTeX compilers safely across Windows, macOS, and Linux."""
        plat = self.current_platform()

        # Check validated manual override first
        manual = self.validate_manual_compiler_path(manual_path)
        if manual is not None:
            m_name, m_exe = manual
            version = self._probe_version(m_exe)
            dist = self._extract_distribution_label(m_name, version)
            return CompilerStatus(
                available=True,
                compiler_name=m_name,
                compiler_version=version,
                distribution_label=dist,
                compiler_path=m_exe,
                available_compilers=[m_name],
                os_platform=plat,
                is_manual_override=True,
            )

        search_path = self._build_search_path(plat)
        found: list[str] = []
        found_paths: dict[str, str] = {}

        for cmd in self.COMPILERS:
            path = self._resolve_executable(cmd, search_path, plat)
            if path:
                found.append(cmd)
                found_paths[cmd] = path

        first_name = found[0] if found else None
        first_path = found_paths.get(first_name) if first_name else None
        version = self._probe_version(first_path) if first_path else None
        dist = self._extract_distribution_label(first_name, version) if first_name else None

        return CompilerStatus(
            available=bool(found),
            compiler_name=first_name,
            compiler_version=version,
            distribution_label=dist,
            compiler_path=first_path,
            available_compilers=found,
            os_platform=plat,
            is_manual_override=False,
        )

    def _resolve_executable(self, cmd: str, search_path: str, plat: str) -> str | None:
        """Locate a specific compiler via PATH or standard OS installation directories."""
        try:
            hit = shutil.which(cmd, path=search_path)
            if hit and Path(hit).is_file():
                return hit
        except OSError:
            pass
        return self._find_in_common_dirs(cmd, plat)

    @staticmethod
    def _build_search_path(plat: str) -> str:
        """Combine current PATH with OS-specific refreshed PATH entries."""
        parts: list[str] = []
        current = os.environ.get("PATH", "")
        if current:
            parts.extend(p for p in current.split(os.pathsep) if p)

        if plat == "windows" and os.name == "nt":
            try:
                import winreg  # type: ignore

                reg_locations = (
                    (winreg.HKEY_CURRENT_USER, r"Environment"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                )
                for hive, subkey in reg_locations:
                    try:
                        with winreg.OpenKey(hive, subkey) as key:
                            val, _ = winreg.QueryValueEx(key, "Path")
                            if isinstance(val, str):
                                for entry in val.split(";"):
                                    expanded = os.path.expandvars(entry.strip())
                                    if expanded and expanded not in parts:
                                        parts.append(expanded)
                    except OSError:
                        continue
            except ImportError:
                pass
        elif plat == "macos":
            for extra in ("/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin"):
                if extra not in parts:
                    parts.append(extra)
        else:
            for extra in ("/usr/bin", "/usr/local/bin", "/home/linuxbrew/.linuxbrew/bin"):
                if extra not in parts:
                    parts.append(extra)

        return os.pathsep.join(parts)

    @staticmethod
    def _find_in_common_dirs(cmd: str, plat: str | None = None) -> str | None:
        """Search common non-user-hardcoded TeX installation directories per OS."""
        resolved_plat = plat or CompilationService.current_platform()
        candidates: list[Path] = []
        exe_name = f"{cmd}.exe" if resolved_plat == "windows" else cmd

        if resolved_plat == "windows":
            local_app = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
            app_data = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
            prog_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            prog_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))

            # Priority 1: MiKTeX standard locations
            if local_app:
                candidates.append(local_app / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64")
                candidates.append(local_app / "Programs" / "MiKTeX" / "miktex" / "bin")
            candidates.extend([
                prog_files / "MiKTeX" / "miktex" / "bin" / "x64",
                prog_files / "MiKTeX" / "miktex" / "bin",
                prog_files / "MiKTeX 2.9" / "miktex" / "bin" / "x64",
                prog_x86 / "MiKTeX" / "miktex" / "bin",
            ])

            # Priority 2: TeX Live on Windows
            for root_drive in (Path(r"C:\texlive"), Path(r"D:\texlive")):
                if root_drive.exists():
                    try:
                        for year_dir in sorted(root_drive.iterdir(), reverse=True):
                            candidates.append(year_dir / "bin" / "windows")
                            candidates.append(year_dir / "bin" / "win32")
                    except OSError:
                        pass

            # Priority 3: TinyTeX / WinGet / Scoop / Chocolatey (Tectonic etc.)
            if app_data:
                candidates.append(app_data / "TinyTeX" / "bin" / "windows")
            if local_app:
                candidates.append(local_app / "Microsoft" / "WinGet" / "Links")
            candidates.extend([
                Path.home() / "scoop" / "shims",
                Path(r"C:\ProgramData\chocolatey\bin"),
            ])

        elif resolved_plat == "macos":
            candidates.extend([
                Path("/Library/TeX/texbin"),
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                Path.home() / "Library" / "TinyTeX" / "bin" / "universal-darwin",
            ])
            tl_mac = Path("/usr/local/texlive")
            if tl_mac.exists():
                try:
                    for year_dir in sorted(tl_mac.iterdir(), reverse=True):
                        candidates.append(year_dir / "bin" / "universal-darwin")
                        candidates.append(year_dir / "bin" / "x86_64-darwin")
                except OSError:
                    pass

        else:  # linux
            candidates.extend([
                Path("/usr/bin"),
                Path("/usr/local/bin"),
                Path.home() / ".TinyTeX" / "bin" / "x86_64-linux",
                Path("/home/linuxbrew/.linuxbrew/bin"),
            ])
            tl_linux = Path("/usr/local/texlive")
            if tl_linux.exists():
                try:
                    for year_dir in sorted(tl_linux.iterdir(), reverse=True):
                        bin_dir = year_dir / "bin"
                        if bin_dir.exists():
                            for arch_dir in bin_dir.iterdir():
                                candidates.append(arch_dir)
                except OSError:
                    pass

        for folder in candidates:
            target = folder / exe_name
            try:
                if target.is_file():
                    return str(target)
            except OSError:
                continue
        return None

    @staticmethod
    def _probe_version(executable_path: str) -> str | None:
        """Probe compiler version safely using argument list with shell=False."""
        try:
            proc = subprocess.run(
                [executable_path, "--version"],
                capture_output=True,
                text=True,
                timeout=6,
                shell=False,
                stdin=subprocess.DEVNULL,
            )
            if proc.returncode != 0:
                return None
            raw = (proc.stdout or "").strip()
            if not raw:
                return None
            first_line = raw.splitlines()[0].strip()
            return first_line[:110] if first_line else None
        except (subprocess.SubprocessError, OSError):
            return None

    @staticmethod
    def _extract_distribution_label(compiler_name: str | None, version_line: str | None) -> str | None:
        """Extract concise display label such as 'MiKTeX 25.12' or 'TeX Live 2024'."""
        if not compiler_name:
            return None
        if not version_line:
            return compiler_name
        miktex = re.search(r"MiKTeX\s+[\d.]+", version_line, flags=re.IGNORECASE)
        if miktex:
            return miktex.group(0)
        texlive = re.search(r"TeX Live\s+[\d.]+", version_line, flags=re.IGNORECASE)
        if texlive:
            return texlive.group(0)
        tectonic = re.search(r"tectonic\s+[\d.]+", version_line, flags=re.IGNORECASE)
        if tectonic:
            return tectonic.group(0).title()
        return version_line[:42]

    @staticmethod
    def get_install_instructions(plat: str | None = None) -> str:
        resolved = plat or CompilationService.current_platform()
        base = (
            "PDF compilation from TikZ requires an optional local LaTeX compiler. "
            "All diagram generation, Mermaid, SVG, PNG, PDF diagram exports, and .tex downloads work without it.\n\n"
        )
        if resolved == "windows":
            return base + (
                "Windows installation options:\n"
                "1. MiKTeX: winget install MiKTeX.MiKTeX\n"
                "2. Tectonic: winget install Tectonic.Tectonic\n"
                "3. TeX Live: https://tug.org/texlive/\n"
                "After installation, click Detect Compiler (no restart required)."
            )
        if resolved == "macos":
            return base + (
                "macOS installation options:\n"
                "1. MacTeX: brew install --cask mactex-no-gui\n"
                "2. Tectonic: brew install tectonic\n"
                "After installation, click Detect Compiler."
            )
        return base + (
            "Linux installation options:\n"
            "1. Ubuntu/Debian: sudo apt install texlive-latex-base texlive-pictures\n"
            "2. Fedora: sudo dnf install texlive-scheme-basic texlive-pgf\n"
            "3. Tectonic: https://tectonic-typesetting.github.io/\n"
            "After installation, click Detect Compiler."
        )

    def compile_tikz(
        self,
        tex_source: str,
        auto_fix: bool = True,
        manual_path: str | None = None,
        allow_package_install: bool = False,
    ) -> CompilationResult:
        """Compile TikZ/LaTeX source in an isolated temp directory using relative filenames."""
        if not tex_source or not tex_source.strip():
            return CompilationResult(
                success=False,
                errors=["LaTeX/TikZ source is empty."],
                explanations=["Enter or generate TikZ code before compiling."],
            )

        encoded_size = len(tex_source.encode("utf-8", errors="replace"))
        if encoded_size > MAX_TEX_BYTES:
            return CompilationResult(
                success=False,
                errors=[f"LaTeX source exceeds the {MAX_TEX_BYTES // 1024} KB safety limit."],
                explanations=["Reduce diagram source size before local compilation."],
            )

        status = self.detect_compiler(manual_path=manual_path)
        if not status.available or not status.compiler_name or not status.compiler_path:
            return CompilationResult(
                success=False,
                errors=["No optional local LaTeX compiler was detected."],
                explanations=["Install MiKTeX, TeX Live, MacTeX, or Tectonic locally, or configure its path in Settings."],
                install_instructions=self.get_install_instructions(status.os_platform),
            )

        validation = self.validator.validate_tikz(tex_source)
        code_to_compile = (
            validation.fixed_code
            if (auto_fix and not validation.is_valid and validation.fixed_code)
            else tex_source
        )

        compiler = status.compiler_name
        compiler_exe = status.compiler_path

        with tempfile.TemporaryDirectory(prefix="diagramai_tex_") as tmp:
            tmp_dir = Path(tmp)
            rel_tex_name = "diagram.tex"
            tex_file = tmp_dir / rel_tex_name
            tex_file.write_text(code_to_compile, encoding="utf-8")

            # CRITICAL: Pass relative 'diagram.tex' with cwd=tmp_dir so TeX/MiKTeX never
            # splits spaces or Unicode in parent temp/username paths.
            is_miktex = "miktex" in (status.compiler_version or "").lower() or "miktex" in compiler_exe.lower()
            if compiler == "tectonic":
                cmd = [compiler_exe, rel_tex_name]
            else:
                cmd = [
                    compiler_exe,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-no-shell-escape",
                ]
                if is_miktex and not allow_package_install:
                    # Prevent hidden MiKTeX GUI installer prompts from hanging subprocesses
                    # and avoid downloading packages without explicit user consent.
                    cmd.append("--disable-installer")
                cmd.append(rel_tex_name)

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout_seconds,
                    cwd=str(tmp_dir),
                    shell=False,
                    stdin=subprocess.DEVNULL,
                )
            except subprocess.TimeoutExpired:
                return CompilationResult(
                    success=False,
                    compiler_used=compiler,
                    errors=[f"LaTeX compilation timed out after {self.timeout_seconds} seconds."],
                    explanations=[
                        "The document took too long to compile or waited on an interactive prompt (e.g. a missing package installer)."
                    ],
                )
            except (subprocess.SubprocessError, OSError) as exc:
                return CompilationResult(
                    success=False,
                    compiler_used=compiler,
                    errors=[self._sanitize_paths(str(exc), tmp_dir)],
                    explanations=["Subprocess execution of the local LaTeX compiler failed."],
                )

            raw_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
            log_file = tmp_dir / "diagram.log"
            if log_file.is_file():
                try:
                    file_log = log_file.read_text(encoding="utf-8", errors="replace")
                    if len(file_log) > len(raw_log):
                        raw_log = file_log + "\n" + (proc.stderr or "")
                except OSError:
                    pass

            sanitized_log = self._sanitize_paths(raw_log, tmp_dir)
            if len(sanitized_log) > MAX_LOG_CHARS:
                sanitized_log = sanitized_log[-MAX_LOG_CHARS:]

            pdf_path = tmp_dir / "diagram.pdf"
            if proc.returncode == 0 and pdf_path.is_file():
                try:
                    pdf_size = pdf_path.stat().st_size
                except OSError:
                    pdf_size = 0

                if pdf_size > MAX_PDF_BYTES:
                    return CompilationResult(
                        success=False,
                        compiler_used=compiler,
                        log_output=sanitized_log,
                        errors=[f"Compiled PDF exceeded the {MAX_PDF_BYTES // (1024 * 1024)} MB output limit."],
                        explanations=["Simplify the TikZ figure and retry."],
                    )
                if pdf_size > 0:
                    return CompilationResult(
                        success=True,
                        compiler_used=compiler,
                        pdf_bytes=pdf_path.read_bytes(),
                        log_output=sanitized_log,
                    )

            errors, explanations = self.explain_latex_errors(sanitized_log)
            if not errors and proc.returncode != 0:
                errors = [f"LaTeX compilation exited with code {proc.returncode} and did not produce a PDF."]
            elif not errors:
                errors = ["LaTeX compilation did not produce a valid non-empty PDF."]

            return CompilationResult(
                success=False,
                compiler_used=compiler,
                log_output=sanitized_log,
                errors=errors,
                explanations=explanations,
            )

    @staticmethod
    def _sanitize_paths(text: str, tmp_dir: Path) -> str:
        """Mask temporary directory and user profile prefixes before sending logs to frontend."""
        if not text:
            return ""
        out = text.replace(str(tmp_dir), "<workdir>")
        out = out.replace(str(tmp_dir).replace("\\", "/"), "<workdir>")
        home_str = str(Path.home())
        if home_str and len(home_str) > 3:
            out = out.replace(home_str, "~")
            out = out.replace(home_str.replace("\\", "/"), "~")
        return out

    @staticmethod
    def explain_latex_errors(log_text: str) -> tuple[list[str], list[str]]:
        errors = [ln.strip() for ln in log_text.splitlines() if ln.strip().startswith("!")]
        explanations: list[str] = []
        joined = log_text.lower()

        missing_pkg = re.search(r"file [`']([^'`\s]+\.(?:sty|cls|def))[`'] not found", joined)
        if missing_pkg:
            pkg_file = missing_pkg.group(1)
            errors.append(f"Missing LaTeX package file: {pkg_file}")
            explanations.append(
                f"Required LaTeX package '{pkg_file}' is not installed locally. "
                "Install it via MiKTeX Console / TeX Live Manager (tlmgr) or enable MiKTeX on-the-fly package installation."
            )
        if "could not be installed" in joined or "package installation" in joined or "so far, you have not checked" in joined:
            explanations.append(
                "MiKTeX reported a package installation or initialization notice. Check MiKTeX Console package settings."
            )
        if "undefined control sequence" in joined:
            explanations.append("A macro or TikZ command is misspelled or missing its \\usetikzlibrary{...} import.")
        if "i do not know the key" in joined or "package pgfkeys error" in joined:
            explanations.append("An unrecognized TikZ style key or shape was used; check \\usetikzlibrary{shapes.geometric,shapes.multipart,positioning}.")
        if "missing }" in joined or "runaway argument" in joined:
            explanations.append("Unbalanced curly braces { } in a \\node or \\draw statement.")
        if "shell escape" in joined or "write18" in joined:
            explanations.append("Shell-escape commands (\\write18) are disabled for security.")
        if not explanations and errors:
            explanations.append("Inspect the highlighted '!' lines in the compiler log and verify TikZ semicolons and braces.")
        return errors[:10], explanations
