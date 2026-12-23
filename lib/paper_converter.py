#!/usr/bin/env python3
"""Cross-platform Markdown, LaTeX/arXiv, and offline k2pdfopt PDF converter for Kobo Libra B&W."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import gzip
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile

try:
    from . import pdf_cropper
except ImportError:
    import pdf_cropper  # type: ignore[no-redef]

USER_AGENT = "kobo-md2pdf/1.0 (+https://github.com/PaulPadillaCazar/md-math-to-kobo)"

MARKDOWN_EXTS = {".md", ".markdown", ".mdown", ".mkd"}
TEX_EXTS = {".tex", ".ltx"}
PDF_EXTS = {".pdf"}
ARCHIVE_SUFFIXES = (".tar.gz", ".tgz", ".tar", ".zip", ".gz")
IMAGE_EXT_ORDER = (".pdf", ".png", ".jpg", ".jpeg", ".svg")
EPS_EXTS = {".eps", ".ps"}

# 96.0mm printable width on Kobo Libra B&W (107.0mm - 2 * 5.5mm margins)
MAX_FIGURE_WIDTH_MM = 96.0

ARXIV_MODERN_RE = re.compile(r"^\d{4}\.\d{4,5}(?:v\d+)?$")
ARXIV_LEGACY_RE = re.compile(r"^[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?$")
ARXIV_URL_RE = re.compile(
    r"^https?://(?:www\.)?arxiv\.org/(?:abs|pdf|e-print|src)/"
    r"([a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?|\d{4}\.\d{4,5}(?:v\d+)?)"
    r"(?:\.pdf)?/?$",
    re.IGNORECASE,
)

GRAPHICS_PATH_RE = re.compile(r"\\graphicspath\s*\{((?:\{[^{}]*\}\s*)+)\}")
INCLUDE_GRAPHICS_RE = re.compile(
    r"(\\includegraphics(?:\s*\*)?)(?:\[([^\]]*)\])?\{([^{}]+)\}"
)
WIDTH_OPTION_RE = re.compile(r"(width\s*=\s*)([0-9]*\.?[0-9]+)\s*(mm|cm|in|pt|bp)")
BIB_CMD_RE = re.compile(r"^[ \t]*\\bibliography\s*\{([^{}]+)\}(?:\s*\{\})?", re.MULTILINE)
ADDBIB_CMD_RE = re.compile(r"^[ \t]*\\addbibresource(?:\[[^\]]*\])?\s*\{([^{}]+)\}", re.MULTILINE)
INPUT_CMD_RE = re.compile(r"\\(?:input|include)\s*\{([^{}]+)\}")
THEBIB_RE = re.compile(r"\\begin\{thebibliography\}\s*(?:\{[^{}]*\})?(.*?)\\end\{thebibliography\}", re.DOTALL)
BIBITEM_RE = re.compile(r"\\bibitem(?:\[([^\]]*)\])?\s*\{([^{}]+)\}")
CITE_CMD_RE = re.compile(
    r"\\(?:cite|citep|citet|citealp|citealt|citeauthor|citefullauthor|citeyear|citeyearpar|citenum|citetext|Cite|Citep|Citet|Citeauthor)(?:\s*\*)?(?:\[([^\]]*)\])?(?:\[([^\]]*)\])?\s*\{([^{}]+)\}"
)
EQNARRAY_RE = re.compile(r"\\begin\{eqnarray(\*?)\}(.*?)\\end\{eqnarray\1\}", re.DOTALL)
EQNARRAY_ALIGN_RE = re.compile(r"&\s*([=<>]|\\[A-Za-z]+)\s*&")
ALIGN_ENV_RE = re.compile(r"\\begin\{(align|gather|flalign|alignat)\}(.*?)\\end\{\1\}", re.DOTALL)
RM_BRACE_RE = re.compile(r"\\rm\s*\{")
MATH_ENV_RE = re.compile(
    r"(\\begin\{(?:equation|align|alignat|gather|multline|flalign)\*?\}.*?\\end\{(?:equation|align|alignat|gather|multline|flalign)\*?\})"
    r"|(\\\[.*?\\\])"
    r"|(\$\$.*?\$\$)"
    r"|((?<!\\)\$(?!\$)(?:\\.|[^$\\])+\$)",
    re.DOTALL,
)
LEGACY_BF_RE = re.compile(r"\{\\bf\s+([^{}]+)\}")
LEGACY_RM_RE = re.compile(r"\{\\rm\s+([^{}]+)\}")
LEGACY_IT_RE = re.compile(r"\{\\it\s+([^{}]+)\}")
LEGACY_CAL_RE = re.compile(r"\{\\cal\s+([^{}]+)\}")
SECTION_CMD_RE = re.compile(r"\\((?:sub){0,2}section|(?:sub)?paragraph)(\*?)")
NESTED_MATH_ENVS = {"array", "matrix", "bmatrix", "pmatrix", "vmatrix", "Vmatrix", "Bmatrix", "smallmatrix", "cases", "split", "aligned", "gathered", "alignedat", "subarray"}

NEGATIVE_TEX_NAME_TOKENS = ("supp", "supplement", "appendix", "response", "rebuttal", "slides", "beamer")
PREFERRED_TEX_NAMES = ("main.tex", "paper.tex", "ms.tex", "article.tex", "manuscript.tex")

DEFAULT_MIN_QUALITY = 8.0
LUA_FILTER_PATH = pathlib.Path(__file__).resolve().parent / "kobo_latex.lua"
TIKZ_ENV_RE = re.compile(r"\\begin\{(?:tikzpicture|axis|circuitikz)\}")
PANDOC_MATH_WARN_RE = re.compile(r"\[WARNING\]\s+Could not convert TeX math", re.IGNORECASE)

CLEVEREF_PREFIX_MAP = {
    "eq": ("Eq.", "Equation", True),
    "eqn": ("Eq.", "Equation", True),
    "fig": ("Figure", "Figure", False),
    "tab": ("Table", "Table", False),
    "tbl": ("Table", "Table", False),
    "sec": ("Section", "Section", False),
    "subsec": ("Section", "Section", False),
    "subsubsec": ("Section", "Section", False),
    "app": ("Appendix", "Appendix", False),
    "alg": ("Algorithm", "Algorithm", False),
    "thm": ("Theorem", "Theorem", False),
    "th": ("Theorem", "Theorem", False),
    "lem": ("Lemma", "Lemma", False),
    "prop": ("Proposition", "Proposition", False),
    "def": ("Definition", "Definition", False),
    "defn": ("Definition", "Definition", False),
    "cor": ("Corollary", "Corollary", False),
    "rem": ("Remark", "Remark", False),
    "assump": ("Assumption", "Assumption", False),
    "asm": ("Assumption", "Assumption", False),
}

ACCENTSET_SHIMS = {
    r"\sim": r"\tilde",
    r"\hat": r"\hat",
    r"\bar": r"\bar",
    r"\dot": r"\dot",
    r"\ddot": r"\ddot",
    r"\circ": r"\mathring",
}

@dataclass
class ConversionQualityReport:
    """Deterministic 0-10 health score for a LaTeX -> Typst -> PDF conversion."""

    score: float
    dropped_tikz: int = 0
    math_warnings: int = 0
    raw_tex_leaks: int = 0
    unresolved_refs: int = 0
    broken_cites: int = 0
    order_ok: bool = True

    def needs_fallback(self, min_quality: float) -> bool:
        return min_quality > 0 and (self.score < min_quality or self.dropped_tikz > 0)

    def summary(self) -> str:
        reasons: list[str] = []
        if self.dropped_tikz:
            reasons.append(f"{self.dropped_tikz} inline TikZ/PGFPlots diagram(s) dropped")
        if self.math_warnings:
            reasons.append(f"{self.math_warnings} Pandoc math warning(s)")
        if self.raw_tex_leaks:
            reasons.append(f"{self.raw_tex_leaks} raw TeX leak(s)")
        if self.unresolved_refs:
            reasons.append(f"{self.unresolved_refs} unresolved ref(s)")
        if self.broken_cites:
            reasons.append(f"{self.broken_cites} broken citation(s)")
        if not self.order_ok:
            reasons.append("title/abstract/section order inverted")
        detail = ", ".join(reasons) if reasons else "clean"
        return f"quality {self.score:.1f}/10 ({detail})"

K2PDFOPT_HELP_MSG = (
    "k2pdfopt was not found on PATH.\n"
    "Because willus.com uses a human CAPTCHA, download the Linux 64-bit binary manually:\n"
    "  1. Open https://www.willus.com/k2pdfopt/download/\n"
    "  2. Run: mv ~/Downloads/k2pdfopt ~/.local/bin/k2pdfopt && chmod +x ~/.local/bin/k2pdfopt"
)


class ConversionError(RuntimeError):
    """Raised when a single input fails to convert."""


def ensure_local_bin_on_path() -> None:
    """Prepend ~/.local/bin (and XDG_BIN_HOME) so GUI launches find user-local binaries."""
    home_bin = pathlib.Path.home() / ".local" / "bin"
    xdg_bin_raw = os.environ.get("XDG_BIN_HOME", "")
    candidates = []
    if xdg_bin_raw:
        candidates.append(pathlib.Path(xdg_bin_raw))
    candidates.append(home_bin)

    path_parts = os.environ.get("PATH", "").split(os.pathsep) if os.environ.get("PATH") else []
    for cand in reversed(candidates):
        cand_str = str(cand)
        if cand.is_dir() and cand_str not in path_parts:
            path_parts.insert(0, cand_str)
    os.environ["PATH"] = os.pathsep.join(path_parts)


def parse_arxiv_id(raw: str) -> tuple[str, str] | None:
    """Parse an arXiv ID or URL into (normalized_id, filename_slug), or None if not arXiv."""
    s = raw.strip()
    if not s:
        return None

    m_url = ARXIV_URL_RE.match(s)
    if m_url:
        arxiv_id = m_url.group(1)
        return arxiv_id, arxiv_id.replace("/", "-")

    if s.lower().startswith("arxiv:"):
        s = s[6:].strip()

    if ARXIV_MODERN_RE.match(s) or ARXIV_LEGACY_RE.match(s):
        return s, s.replace("/", "-")

    return None


def strip_archive_suffix(filename: str) -> str:
    """Strip common archive extensions cleanly (e.g. 'paper.tar.gz' -> 'paper')."""
    lower = filename.lower()
    for suf in ARCHIVE_SUFFIXES:
        if lower.endswith(suf):
            return filename[: -len(suf)]
    return pathlib.Path(filename).stem


def classify_input(raw_arg: str) -> tuple[str, pathlib.Path | None, tuple[str, str] | None]:
    """Classify a CLI argument into ('markdown'|'pdf'|'tex'|'archive'|'arxiv', path, arxiv_tuple)."""
    cleaned = raw_arg.strip()
    p = pathlib.Path(cleaned)
    if p.exists():
        if not p.is_file():
            raise ConversionError(f"Not a regular file: {p}")
        name_lower = p.name.lower()
        ext_lower = p.suffix.lower()
        if ext_lower in MARKDOWN_EXTS:
            return "markdown", p.resolve(), None
        if ext_lower in PDF_EXTS:
            return "pdf", p.resolve(), None
        if ext_lower in TEX_EXTS:
            return "tex", p.resolve(), None
        if any(name_lower.endswith(suf) for suf in ARCHIVE_SUFFIXES):
            return "archive", p.resolve(), None
        raise ConversionError(f"Skipped unsupported file type: {p.resolve()}")

    arxiv = parse_arxiv_id(cleaned)
    if arxiv is not None:
        return "arxiv", None, arxiv

    raise ConversionError(f"File not found: {raw_arg}")


def compute_output_pdf(
    kind: str,
    src_path: pathlib.Path | None,
    arxiv_info: tuple[str, str] | None,
    out_dir: pathlib.Path | None,
) -> pathlib.Path:
    """Compute output PDF path, preserving .md -> .pdf and appending -kobo.pdf for PDF/TeX/arXiv."""
    if kind == "markdown":
        assert src_path is not None
        target_dir = out_dir.resolve() if out_dir else src_path.parent
        return target_dir / f"{src_path.stem}.pdf"

    if kind in ("pdf", "tex"):
        assert src_path is not None
        target_dir = out_dir.resolve() if out_dir else src_path.parent
        out_path = target_dir / f"{src_path.stem}-kobo.pdf"
        if kind == "pdf" and out_path.resolve() == src_path.resolve():
            raise ConversionError(f"Refusing to overwrite input PDF: {src_path}")
        return out_path

    if kind == "archive":
        assert src_path is not None
        target_dir = out_dir.resolve() if out_dir else src_path.parent
        stem = strip_archive_suffix(src_path.name)
        return target_dir / f"{stem}-kobo.pdf"

    if kind == "arxiv":
        assert arxiv_info is not None
        _, slug = arxiv_info
        target_dir = out_dir.resolve() if out_dir else pathlib.Path.cwd()
        return target_dir / f"{slug}-kobo.pdf"

    raise ConversionError(f"Unknown input kind: {kind}")


def _is_within_directory(base: pathlib.Path, target: pathlib.Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def extract_archive_or_eprint(archive_path: pathlib.Path, work_dir: pathlib.Path) -> tuple[str, pathlib.Path]:
    """Safely inspect and extract an archive or arXiv e-print payload into work_dir.

    Returns ('pdf', archive_path) if payload is a PDF, or ('tex_dir', work_dir) once extracted.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    header = archive_path.read_bytes()[:1024]

    # 1. PDF-only submission
    if header.startswith(b"%PDF-"):
        return "pdf", archive_path

    # 2. Zip archive with explicit path-traversal checks
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                member_path = pathlib.Path(member.filename)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ConversionError(f"Unsafe path in zip archive: {member.filename}")
                dest = work_dir / member_path
                if not _is_within_directory(work_dir, dest):
                    raise ConversionError(f"Unsafe extraction target in zip archive: {member.filename}")
            zf.extractall(work_dir)
        return "tex_dir", work_dir

    # 3. Tar archive (including .tar.gz / .tgz) with filter="data"
    if tarfile.is_tarfile(archive_path):
        try:
            with tarfile.open(archive_path, "r:*") as tf:
                tf.extractall(work_dir, filter="data")
        except TypeError:
            # Python < 3.12 fallback with manual validation
            with tarfile.open(archive_path, "r:*") as tf:
                for member in tf.getmembers():
                    member_path = pathlib.Path(member.name)
                    if member_path.is_absolute() or ".." in member_path.parts or member.issym() or member.islnk():
                        raise ConversionError(f"Unsafe member in tar archive: {member.name}")
                    dest = work_dir / member_path
                    if not _is_within_directory(work_dir, dest):
                        raise ConversionError(f"Unsafe extraction target in tar archive: {member.name}")
                tf.extractall(work_dir)
        return "tex_dir", work_dir

    # 4. Single gzipped .tex file (very common on arXiv)
    if header.startswith(b"\x1f\x8b"):
        try:
            decompressed = gzip.decompress(archive_path.read_bytes())
        except OSError as exc:
            raise ConversionError(f"Failed to decompress gzip file '{archive_path}': {exc}") from exc
        if decompressed.startswith(b"%PDF-"):
            pdf_out = work_dir / "eprint.pdf"
            pdf_out.write_bytes(decompressed)
            return "pdf", pdf_out
        tex_out = work_dir / "main.tex"
        tex_out.write_bytes(decompressed)
        return "tex_dir", work_dir

    # 5. Plain LaTeX source file (e.g. arXiv e-print served uncompressed)
    try:
        text = header.decode("utf-8", errors="ignore")
    except Exception:
        text = ""
    if "\\documentclass" in text or "\\begin{document}" in text:
        tex_out = work_dir / "main.tex"
        shutil.copy2(archive_path, tex_out)
        return "tex_dir", work_dir

    raise ConversionError(f"Unrecognized archive or e-print format: {archive_path}")


def find_root_tex(work_dir: pathlib.Path) -> pathlib.Path:
    """Detect the main root .tex/.ltx file in an extracted source directory."""
    candidates = [
        p
        for p in work_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in TEX_EXTS
    ]
    if not candidates:
        raise ConversionError(f"No .tex/.ltx source files found in {work_dir}")

    scored: list[tuple[int, int, str, pathlib.Path]] = []
    for cand in candidates:
        try:
            content = cand.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        has_docclass = "\\documentclass" in content
        has_begindoc = "\\begin{document}" in content
        if not (has_docclass and has_begindoc):
            continue

        rel = cand.relative_to(work_dir)
        depth = len(rel.parts)
        score = 0
        if depth == 1:
            score += 40
        else:
            score -= depth * 5
        name_lower = cand.name.lower()
        if name_lower in PREFERRED_TEX_NAMES:
            score += 30
        if any(tok in name_lower for tok in NEGATIVE_TEX_NAME_TOKENS):
            score -= 25
        # Prefer files that reference bibliography or include sections
        if "\\bibliography" in content or "\\begin{thebibliography}" in content:
            score += 10
        if "\\input{" in content or "\\include{" in content:
            score += 5
        scored.append((score, len(content), str(rel), cand))

    if not scored:
        raise ConversionError(
            f"No root LaTeX file containing both \\documentclass and \\begin{{document}} found in {work_dir}"
        )

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return scored[0][3]


def _length_to_mm(val: float, unit: str) -> float:
    if unit == "mm":
        return val
    if unit == "cm":
        return val * 10.0
    if unit == "in":
        return val * 25.4
    if unit == "pt":
        return val * 25.4 / 72.27
    if unit == "bp":
        return val * 25.4 / 72.0
    return val


def convert_eps_to_pdf(eps_path: pathlib.Path, out_pdf: pathlib.Path) -> pathlib.Path:
    """Convert an EPS/PS figure to a cropped vector PDF using Ghostscript."""
    gs_bin = shutil.which("gs")
    if not gs_bin:
        raise ConversionError(
            f"Ghostscript ('gs') is required to convert EPS figure '{eps_path.name}' to PDF."
        )
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        gs_bin,
        "-dNOPAUSE",
        "-dBATCH",
        "-dSAFER",
        "-dQUIET",
        "-sDEVICE=pdfwrite",
        "-dEPSCrop",
        f"-sOutputFile={out_pdf}",
        str(eps_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not out_pdf.is_file():
        err = (res.stderr or res.stdout).strip()
        raise ConversionError(f"Ghostscript failed converting '{eps_path}': {err or f'exit {res.returncode}'}")
    return out_pdf


def _extract_graphics_dirs(tex_content: str, tex_dir: pathlib.Path) -> list[pathlib.Path]:
    dirs = [tex_dir]
    for m in GRAPHICS_PATH_RE.finditer(tex_content):
        block = m.group(1)
        for dm in re.finditer(r"\{([^{}]+)\}", block):
            rel = dm.group(1).strip()
            if rel:
                cand = (tex_dir / rel).resolve()
                if cand.is_dir() and cand not in dirs:
                    dirs.append(cand)
    return dirs


def _resolve_image_file(raw_ref: str, search_dirs: list[pathlib.Path]) -> pathlib.Path | None:
    ref = raw_ref.strip()
    ref_path = pathlib.Path(ref)

    for base in search_dirs:
        direct = base / ref_path
        if direct.is_file():
            return direct
        if ref_path.suffix == "":
            for ext in IMAGE_EXT_ORDER:
                cand = base / f"{ref}{ext}"
                if cand.is_file():
                    return cand
            for ext in EPS_EXTS:
                cand = base / f"{ref}{ext}"
                if cand.is_file():
                    return cand
    return None


def _clamp_includegraphics_opts(opts: str) -> str:
    def repl(match: re.Match[str]) -> str:
        prefix, num_str, unit = match.group(1), match.group(2), match.group(3)
        try:
            mm = _length_to_mm(float(num_str), unit)
        except ValueError:
            return match.group(0)
        if mm > MAX_FIGURE_WIDTH_MM:
            return f"{prefix}\\linewidth"
        return match.group(0)

    return WIDTH_OPTION_RE.sub(repl, opts)


def _find_matching_brace(text: str, open_pos: int) -> int:
    """Return index of matching '}' for '{' at open_pos, or -1 if unbalanced."""
    depth = 0
    i = open_pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _strip_tex_comments_multiline(text: str) -> str:
    """Strip unescaped '%' comments line-by-line (preserving newlines)."""
    out = []
    for ln in text.splitlines(keepends=True):
        code = _strip_tex_comment(ln)
        if ln.endswith("\n") and not code.endswith("\n"):
            out.append(code + "\n")
        else:
            out.append(code)
    return "".join(out)


def _skip_ws_and_optional_bracket(text: str, pos: int) -> int:
    n = len(text)
    i = pos
    while i < n and text[i] in " \t\r\n":
        i += 1
    if i < n and text[i] == "[":
        close = _find_matching_bracket(text, i)
        if close != -1:
            i = close + 1
            while i < n and text[i] in " \t\r\n":
                i += 1
    return i


def _replace_macro_nargs(
    text: str,
    macro_name: str,
    nargs: int,
    repl_fn,
    allow_star: bool = False,
    skip_optional: bool = False,
) -> str:
    """Replace \\macro_name{arg1}...{argN} using balanced brace matching."""
    pattern = re.compile(rf"\\{re.escape(macro_name)}(?![A-Za-z])" + (r"(\*?)" if allow_star else ""))
    out: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = pattern.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        i = m.end()
        if skip_optional:
            i = _skip_ws_and_optional_bracket(text, i)
        args: list[str] = []
        ok = True
        for _ in range(nargs):
            while i < n and text[i] in " \t\r\n":
                i += 1
            if i >= n or text[i] != "{":
                ok = False
                break
            close = _find_matching_brace(text, i)
            if close == -1:
                ok = False
                break
            args.append(text[i + 1 : close])
            i = close + 1
        if not ok:
            out.append(text[pos : m.end()])
            pos = m.end()
            continue
        out.append(text[pos : m.start()])
        out.append(repl_fn(*args))
        pos = i
    return "".join(out)


def _replace_macro_1arg(text: str, macro_name: str, repl_fn, allow_star: bool = False, skip_optional: bool = False) -> str:
    return _replace_macro_nargs(text, macro_name, 1, repl_fn, allow_star=allow_star, skip_optional=skip_optional)


def _replace_macro_2arg(text: str, macro_name: str, repl_fn, allow_star: bool = False, skip_optional: bool = False) -> str:
    return _replace_macro_nargs(text, macro_name, 2, repl_fn, allow_star=allow_star, skip_optional=skip_optional)


def _replace_macro_3arg(text: str, macro_name: str, repl_fn, allow_star: bool = False, skip_optional: bool = False) -> str:
    return _replace_macro_nargs(text, macro_name, 3, repl_fn, allow_star=allow_star, skip_optional=skip_optional)


def _format_cleveref_keys(raw_keys: str, capitalize: bool) -> str:
    keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
    if not keys:
        return ""
    formatted: list[str] = []
    for k in keys:
        prefix = k.split(":", 1)[0].lower() if ":" in k else ""
        spec = CLEVEREF_PREFIX_MAP.get(prefix)
        if spec:
            short_lbl, cap_lbl, wrap_parens = spec
            lbl = cap_lbl if capitalize else short_lbl
            if wrap_parens:
                formatted.append(f"{lbl} (\\ref{{{k}}})")
            else:
                formatted.append(f"{lbl} \\ref{{{k}}}")
        else:
            formatted.append(f"\\ref{{{k}}}")
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) == 2:
        return f"{formatted[0]} and {formatted[1]}"
    return ", ".join(formatted[:-1]) + f", and {formatted[-1]}"


def _normalize_latex_crossrefs(content: str) -> str:
    r"""Normalize \eqref, \cref, \Cref, and \autoref so Pandoc never emits broken #link(<lbl>)[\[lbl\]]."""
    content = _replace_macro_1arg(content, "eqref", lambda k: f"(\\ref{{{k.strip()}}})")
    content = _replace_macro_1arg(content, "cref", lambda ks: _format_cleveref_keys(ks, capitalize=False))
    content = _replace_macro_1arg(content, "Cref", lambda ks: _format_cleveref_keys(ks, capitalize=True))
    content = _replace_macro_1arg(
        content,
        "autoref",
        lambda k: (
            f"(\\ref{{{k.strip()}}})"
            if k.strip().split(":", 1)[0].lower() in ("eq", "eqn")
            else f"\\ref{{{k.strip()}}}"
        ),
    )
    return content


def _custom_defined_macros(content: str) -> set[str]:
    """Return macro names explicitly defined via \\newcommand/\\renewcommand/\\def in preamble."""
    names: set[str] = set()
    m_doc = re.search(r"\\begin\{document\}", content)
    preamble = content[: m_doc.start()] if m_doc else content
    for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\{\\([A-Za-z]+)\}", preamble):
        names.add(m.group(1))
    for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\\([A-Za-z]+)", preamble):
        names.add(m.group(1))
    for m in re.finditer(r"\\def\s*\\([A-Za-z]+)", preamble):
        names.add(m.group(1))
    return names


def _uses_package(content: str, pkg_name: str) -> bool:
    for m in re.finditer(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", content):
        pkgs = [p.strip() for p in m.group(1).split(",")]
        if pkg_name in pkgs:
            return True
    return False


def _normalize_texmath_packages(content: str) -> str:
    """Declarative compatibility layer for LaTeX packages unsupported by Pandoc texmath.

    Runs across BOTH preamble (macro definitions like \\newcommand{\\lowtilde}[1]{\\accentset{\\sim}{#1}})
    and document body so expanded user macros parse cleanly.
    """
    custom_macros = _custom_defined_macros(content)
    has_physics = _uses_package(content, "physics")

    # 1. Remove harmless / problematic preamble & layout directives
    content = re.sub(r"\\IEEEoverridecommandlockouts\b", "", content)
    content = re.sub(r"\\iclrfinalcopy\b", "", content)
    content = re.sub(r"\\allowdisplaybreaks(?:\s*\[[^\]]*\])?", "", content)
    content = _replace_macro_1arg(content, "typeout", lambda _: "")
    # Strip optional placement args `[t]`/`[b]`/`[c]` on aligned/gathered/array inside math
    # (Pandoc emits literal `[t]` text in Typst output otherwise).
    content = re.sub(r"(\\begin\{(?:aligned|gathered|alignedat)\})\s*\[[tbc]\]", r"\1", content)
    # Strip authblk formatting redefinitions like `\renewcommand\Authands{ and }` (trips Pandoc)
    content = re.sub(
        r"\\(?:re)?newcommand\*?\s*(?:\{\\Auth(?:ands|sep|font|affil)\}|\\Auth(?:ands|sep|font|affil))\s*\{[^{}]*\}",
        "",
        content,
    )
    # Strip phantom sizing helpers unsupported by Pandoc texmath
    content = _replace_macro_1arg(content, "vphantom", lambda _: "")
    content = _replace_macro_1arg(content, "hphantom", lambda _: "")
    content = _replace_macro_1arg(content, "phantom", lambda _: "")
    # Unwrap \resizebox{w}{h}{body} and \scalebox{s}[...]{body} so tables/figures stay native
    content = _replace_macro_3arg(content, "resizebox", lambda _w, _h, body: body, allow_star=True)
    content = _replace_macro_2arg(content, "scalebox", lambda _s, body: body)
    # Unwrap \mbox{...} when it wraps \includegraphics (common in RevTeX papers)
    content = _replace_macro_1arg(
        content,
        "mbox",
        lambda body: body if "\\includegraphics" in body else f"\\mbox{{{body}}}",
    )
    # Normalize two-column float envs (table*/figure*) -> table/figure:
    # single-column Kobo has no column-spanning floats, and Pandoc 3.14 drops BOTH \caption and \label on table*.
    content = re.sub(r"\\(begin|end)\{table\*\}", r"\\\1{table}", content)
    content = re.sub(r"\\(begin|end)\{figure\*\}", r"\\\1{figure}", content)
    # Normalize wrapfigure/wrapfloat -> standard figure so captions/labels stay attached
    content = re.sub(
        r"\\begin\{wrapfigure\}(?:\[[^\]]*\])?\{[^{}]*\}(?:\[[^\]]*\])?\{[^{}]*\}",
        r"\\begin{figure}",
        content,
    )
    content = re.sub(r"\\end\{wrapfigure\}", r"\\end{figure}", content)
    # Remove \newcommand{\thickhline}{...} so Pandoc doesn't choke on \noalign{\hrule ...}
    content = re.sub(
        r"\\(?:re)?newcommand\*?\s*\{\\thickhline\}\s*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}",
        "",
        content,
    )
    content = re.sub(r"\\thickhline\b", r"\\hline", content)
    content = re.sub(r"\\hdashline\b", r"\\hline", content)
    content = _replace_macro_1arg(content, "cdashline", lambda _: "")

    # 2. accents package: \accentset / \underaccent
    def _shim_accentset(acc: str, base: str) -> str:
        acc_s = acc.strip()
        base_s = base.strip()
        if acc_s in ACCENTSET_SHIMS:
            return f"{ACCENTSET_SHIMS[acc_s]}{{{base_s}}}"
        return f"\\overset{{{acc_s}}}{{{base_s}}}"

    content = _replace_macro_2arg(content, "accentset", _shim_accentset)
    content = _replace_macro_2arg(content, "underaccent", lambda acc, base: f"\\underset{{{acc.strip()}}}{{{base.strip()}}}")

    # 3. mathtools
    content = re.sub(r"\\coloneqq\b", ":=", content)
    content = re.sub(r"\\eqqcolon\b", "=:", content)
    content = re.sub(r"\\Coloneqq\b", "::=", content)
    content = re.sub(r"\\begin\{dcases\*?\}", r"\\begin{cases}", content)
    content = re.sub(r"\\end\{dcases\*?\}", r"\\end{cases}", content)
    content = re.sub(r"\\begin\{cases\*\}", r"\\begin{cases}", content)
    content = re.sub(r"\\end\{cases\*\}", r"\\end{cases}", content)
    content = _replace_macro_3arg(content, "prescript", lambda sup, sub, base: f"{{}}^{{{sup}}}_{{{sub}}}{{{base}}}")

    # 4. bbm / dsfont
    for pkg_macro in ("mathbbm", "mathds"):
        content = _replace_macro_1arg(
            content,
            pkg_macro,
            lambda x: r"\mathbf{1}" if x.strip() == "1" else f"\\mathbb{{{x}}}",
        )

    # 5. bm
    content = _replace_macro_1arg(content, "bm", lambda x: f"\\boldsymbol{{{x}}}")
    content = _replace_macro_1arg(content, "hm", lambda x: f"\\boldsymbol{{{x}}}")

    # 6. braket / physics (skip if custom-redefined without \usepackage{physics})
    if has_physics or "bra" not in custom_macros:
        content = _replace_macro_1arg(content, "bra", lambda x: f"\\langle {x} |", allow_star=True)
    if has_physics or "ket" not in custom_macros:
        content = _replace_macro_1arg(content, "ket", lambda x: f"| {x} \\rangle", allow_star=True)
    if has_physics or "ketbra" not in custom_macros:
        content = _replace_macro_2arg(content, "ketbra", lambda a, b: f"| {a} \\rangle\\langle {b} |")
    if has_physics or "dyad" not in custom_macros:
        content = _replace_macro_2arg(content, "dyad", lambda a, b: f"| {a} \\rangle\\langle {b} |")
    # 2-arg \braket{a}{b} before 1-arg \braket{a}
    if has_physics or "braket" not in custom_macros:
        content = _replace_macro_2arg(content, "braket", lambda a, b: f"\\langle {a} | {b} \\rangle", allow_star=True)
        content = _replace_macro_1arg(content, "braket", lambda a: f"\\langle {a} \\rangle", allow_star=True)
    if has_physics or "abs" not in custom_macros:
        if has_physics:
            content = _replace_macro_1arg(content, "abs", lambda x: f"|{x}|", allow_star=True)
    if has_physics or "norm" not in custom_macros:
        if has_physics:
            content = _replace_macro_1arg(content, "norm", lambda x: f"\\|{x}\\|", allow_star=True)
    if has_physics:
        content = _replace_macro_2arg(content, "dv", lambda f, x: f"\\frac{{d {f}}}{{d {x}}}", allow_star=True, skip_optional=True)
        content = _replace_macro_2arg(content, "pdv", lambda f, x: f"\\frac{{\\partial {f}}}{{\\partial {x}}}", allow_star=True, skip_optional=True)

    # 7. nicefrac / xfrac
    content = _replace_macro_2arg(content, "nicefrac", lambda a, b: f"{{{a}}}/{{{b}}}")
    content = _replace_macro_2arg(content, "sfrac", lambda a, b: f"{{{a}}}/{{{b}}}")

    # 8. cancel
    content = _replace_macro_1arg(content, "cancel", lambda x: x)
    content = _replace_macro_1arg(content, "bcancel", lambda x: x)
    content = _replace_macro_1arg(content, "xcancel", lambda x: x)
    content = _replace_macro_2arg(content, "cancelto", lambda v, x: f"\\overset{{{v}}}{{{x}}}")

    # 9. siunitx
    content = _replace_macro_2arg(content, "SI", lambda v, u: f"{v}\\,\\mathrm{{{u}}}", skip_optional=True)
    content = _replace_macro_2arg(content, "qty", lambda v, u: f"{v}\\,\\mathrm{{{u}}}", skip_optional=True)
    content = _replace_macro_1arg(content, "num", lambda v: v, skip_optional=True)

    # 10. Unwrap subequations & widetext cleanly (preserving optional \label on subequations)
    def _unwrap_subeq(m: re.Match[str]) -> str:
        body = m.group(1)
        sub_lbl_m = re.match(r"\s*\\label\{([^{}]+)\}", body)
        if sub_lbl_m:
            sub_lbl = sub_lbl_m.group(1).strip()
            body = body[sub_lbl_m.end() :]
            # Attach label to first equation env inside if it lacks a label
            if "\\begin{equation" in body:
                def _attach(em: re.Match[str]) -> str:
                    seg = em.group(0)
                    if "\\label{" not in seg:
                        return seg[: -len("\\end{equation}")] + f"\\label{{{sub_lbl}}}\\end{{equation}}"
                    return seg
                body = re.sub(r"\\begin\{equation\}.*?\\end\{equation\}", _attach, body, count=1, flags=re.DOTALL)
        return body

    content = re.sub(r"\\begin\{subequations\}(.*?)\\end\{subequations\}", _unwrap_subeq, content, flags=re.DOTALL)
    content = re.sub(r"\\(?:begin|end)\{widetext\}", "", content)
    content = re.sub(r"\\(?:begin|end)\{ruledtabular\}", "", content)

    # 11. IEEE author block helpers
    content = _replace_macro_1arg(content, "IEEEauthorblockN", lambda x: f"{x} \\\\ ")
    content = _replace_macro_1arg(content, "IEEEauthorblockA", lambda x: f"{x} \\\\ ")
    return content


def _normalize_algorithms_and_keywords(content: str) -> str:
    """Convert keywords/IEEEkeywords cleanly and preserve algorithm captions/labels via sentinels."""
    # Keywords / IEEEkeywords
    content = re.sub(
        r"\\begin\{(?:IEEEkeywords|keywords)\}(.*?)\\end\{(?:IEEEkeywords|keywords)\}",
        lambda m: f"\n\n\\par\\noindent\\textbf{{Keywords:}} {m.group(1).strip()}\\par\\medskip\n\n",
        content,
        flags=re.DOTALL,
    )

    # Strip \thanks{...} out of \author{...} when there are multiple IEEE-style \thanks notes
    # so they don't pile up on the last author (`Faulwasser^{1 12345}`) or double-number (`^{21}`).
    # Render them cleanly right after \maketitle inside a compact notes block.
    m_author = re.search(r"\\author\s*\{", content)
    if m_author and "\\thanks{" in content[m_author.start() : m_author.start() + 3000]:
        open_a = m_author.end() - 1
        close_a = _find_matching_brace(content, open_a)
        if close_a != -1:
            author_inner = content[open_a + 1 : close_a]
            thanks_list: list[str] = []

            def _collect_thanks(body: str) -> str:
                cleaned = body.strip()
                if cleaned:
                    thanks_list.append(cleaned)
                return ""

            new_author_inner = _replace_macro_1arg(author_inner, "thanks", _collect_thanks)
            # Only hoist when there are >= 2 \thanks notes (classic IEEE conference format)
            # or a single note in \author (keeps LoRA's `Edward Hu` clean too!).
            if thanks_list:
                # If a single \thanks note lacks a marker and \author has `$^*$` / `^*`, prefix `*`
                if len(thanks_list) == 1 and re.search(r"\^\{?\*\}?", author_inner):
                    if not re.match(r"^(?:\$\^|\^|\\textsuperscript)", thanks_list[0]):
                        thanks_list[0] = "$^*$ " + thanks_list[0]
                # Normalize \qquad spacing inside \author into clean commas/spaces
                new_author_inner = re.sub(r"\\qquad\b", ", ", new_author_inner)
                new_author_inner = re.sub(r"\s+,", ",", new_author_inner)
                new_author_inner = re.sub(r",\s*\\\\", r" \\\\", new_author_inner)
                new_author_inner = re.sub(r"(\s*,\s*){2,}", ", ", new_author_inner)
                content = content[: open_a + 1] + new_author_inner.strip() + content[close_a:]
                notes_tex = "\n\nKOBOAUTHORNOTESSTART\n" + "\n\n".join(thanks_list) + "\nKOBOAUTHORNOTESEND\n\n"
                if "\\maketitle" in content:
                    content = content.replace("\\maketitle", "\\maketitle" + notes_tex, 1)

    # Algorithm environments: Pandoc drops \caption and \label inside \begin{algorithm}
    def _rewrite_alg(m: re.Match[str]) -> str:
        raw_body = m.group(1)
        caption = ""
        label = ""

        # Extract \caption{...} using balanced brace scan
        cap_m = re.search(r"\\caption\s*(?:\[[^\]]*\])?\s*\{", raw_body)
        if cap_m:
            open_brace = cap_m.end() - 1
            close_brace = _find_matching_brace(raw_body, open_brace)
            if close_brace != -1:
                caption = raw_body[open_brace + 1 : close_brace].strip()
                raw_body = raw_body[: cap_m.start()] + raw_body[close_brace + 1 :]

        # Extract first \label{...} inside algorithm block
        lbl_m = re.search(r"\\label\{([^{}]+)\}", raw_body)
        if lbl_m:
            label = lbl_m.group(1).strip()
            raw_body = raw_body[: lbl_m.start()] + raw_body[lbl_m.end() :]

        # Ensure every \State and \Statex inside algorithmic starts on its own paragraph
        # and number \State lines cleanly when \begin{algorithmic}[1] is used.
        use_nums = bool(re.search(r"\\begin\{algorithmic\}\s*\[\s*1\s*\]", raw_body))
        raw_body = re.sub(r"\\begin\{algorithmic\}(?:\s*\[[^\]]*\])?", "", raw_body)
        raw_body = re.sub(r"\\end\{algorithmic\}", "", raw_body)
        step_counter = 0

        def _fmt_state(sm: re.Match[str]) -> str:
            nonlocal step_counter
            if sm.group(1) == "x":
                return "\n\n\\noindent "
            step_counter += 1
            if use_nums:
                return f"\n\n\\noindent\\textbf{{{step_counter}:}}~"
            return "\n\n\\noindent "

        raw_body = re.sub(r"\\State(x?)\b[ \t]*", _fmt_state, raw_body)

        parts = ["\n\nKOBOALGSTART\n"]
        if label:
            parts.append(f"KOBOALGLABEL {label}\n\n")
        if caption:
            parts.append(f"KOBOALGCAPTION {caption}\n\n")
        parts.append(raw_body.strip())
        parts.append("\n\nKOBOALGEND\n\n")
        return "".join(parts)

    content = re.sub(
        r"\\begin\{algorithm\*?\}(?:\[[^\]]*\])?(.*?)\\end\{algorithm\*?\}",
        _rewrite_alg,
        content,
        flags=re.DOTALL,
    )
    return content


def count_inline_tikz(tex_content: str) -> int:
    """Count non-commented inline TikZ / PGFPlots / CircuiTikZ environments."""
    return len(TIKZ_ENV_RE.findall(tex_content))


def _hoist_caption_labels(content: str) -> str:
    """Move any \\label{...} placed inside \\caption{...} right after '}' so Pandoc keeps it attached."""
    out: list[str] = []
    pos = 0
    cap_re = re.compile(r"\\caption(?:\s*\*)?(?:\s*\[[^\]]*\])?\s*\{")
    while True:
        m = cap_re.search(content, pos)
        if not m:
            out.append(content[pos:])
            break
        open_idx = m.end() - 1
        close_idx = _find_matching_brace(content, open_idx)
        if close_idx == -1:
            out.append(content[pos : m.end()])
            pos = m.end()
            continue
        inner = content[open_idx + 1 : close_idx]
        if "\\label{" in inner:
            labels = re.findall(r"\\label\{([^{}]+)\}", inner)
            cleaned_inner = re.sub(r"\\label\{[^{}]+\}\s*", "", inner).strip()
            hoisted = "".join(f"\\label{{{lbl.strip()}}}" for lbl in labels)
            out.append(content[pos:open_idx])
            out.append(f"{{{cleaned_inner}}}{hoisted}")
            pos = close_idx + 1
            continue
        out.append(content[pos : close_idx + 1])
        pos = close_idx + 1
    return "".join(out)


def _hoist_section_labels(content: str) -> str:
    """Move any \\label{...} placed inside \\section{...}/\\subsection{...}/... right after '}'."""
    out: list[str] = []
    pos = 0
    n = len(content)
    while pos < n:
        m = SECTION_CMD_RE.search(content, pos)
        if not m:
            out.append(content[pos:])
            break
        # Skip if inside a comment on the current line
        line_start = content.rfind("\n", 0, m.start()) + 1
        line_prefix = content[line_start : m.start()]
        if _strip_tex_comment(line_prefix) != line_prefix:
            out.append(content[pos : m.end()])
            pos = m.end()
            continue

        out.append(content[pos : m.end()])
        i = m.end()
        # Skip whitespace
        while i < n and content[i] in " \t\r\n":
            out.append(content[i])
            i += 1
        # Optional [short title]
        if i < n and content[i] == "[":
            depth = 0
            opt_start = i
            while i < n:
                ch = content[i]
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            out.append(content[opt_start:i])
            while i < n and content[i] in " \t\r\n":
                out.append(content[i])
                i += 1

        if i < n and content[i] == "{":
            close_idx = _find_matching_brace(content, i)
            if close_idx != -1:
                inner = content[i + 1 : close_idx]
                if "\\label{" in inner:
                    labels = re.findall(r"\\label\{([^{}]+)\}", inner)
                    cleaned_inner = re.sub(r"\\label\{[^{}]+\}\s*", "", inner).strip()
                    hoisted = "".join(f"\\label{{{lbl.strip()}}}" for lbl in labels)
                    out.append(f"{{{cleaned_inner}}}{hoisted}")
                    pos = close_idx + 1
                    continue
        pos = i
    return "".join(out)


def _preserve_inline_abstract_order(content: str) -> str:
    """Keep Title/Author before Abstract when a paper omits \\maketitle and uses inline \\begin{center}."""
    m_doc = re.search(r"\\begin\{document\}", content)
    m_abs = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", content, re.DOTALL)
    if not m_doc or not m_abs or m_abs.start() < m_doc.end():
        return content

    between = content[m_doc.end() : m_abs.start()]
    between_nocomments = _strip_tex_comments_multiline(between).strip()
    if not between_nocomments or "\\maketitle" in between_nocomments:
        return content

    # Try cleanly promoting a leading \begin{center} ... {\Large \bf Title} ... \end{center}
    # into native \title{...} / \author{...} / \maketitle so kobo-libra.typ's header block
    # renders Title -> Authors -> Abstract in exact order (and --save-md gets clean YAML metadata!).
    m_center = re.search(r"\\begin\{center\}(.*?)\\end\{center\}", between_nocomments, re.DOTALL)
    if m_center:
        cbody = m_center.group(1).strip()
        # Look for the first braced title block starting with \Large, \LARGE, \huge, or \large \bf
        m_size = re.search(r"\{\s*\\(?:Huge|huge|LARGE|Large|large)\s*(?:\\bf(?:series)?|\\bfseries)?\s*", cbody)
        if m_size and "\\bf" in m_size.group(0):
            close_idx = _find_matching_brace(cbody, m_size.start())
            if close_idx != -1:
                raw_title = cbody[m_size.end() : close_idx]
                raw_title = re.sub(r"\\par\b", " ", raw_title).strip()
                rest = (cbody[: m_size.start()] + "\n" + cbody[close_idx + 1 :]).strip()
                rest = re.sub(r"\\vspace\*?\{[^{}]*\}", "", rest)
                # Strip outer \large / \sl wrappers inside author lines cleanly
                rest = re.sub(r"\{\s*\\large\s+([^{}]*?)(?:\\par\b)?\s*\}", r"\1 \\\\", rest)
                rest = re.sub(r"\{\s*\\sl\s+([^{}]*?)\s*\}", r"\\textit{\1}", rest)
                rest = re.sub(r"\\par\b", "", rest)
                rest = re.sub(r"(\\\\\s*)+", r"\\\\ ", rest).strip()
                rest = re.sub(r"^\\\\\s*|\s*\\\\$", "", rest).strip()

                # Remove existing preamble \title/\author if empty/commented; inject before \begin{document}
                preamble = content[: m_doc.start()]
                has_real_title = bool(re.search(r"^[ \t]*\\title\s*\{", preamble, re.MULTILINE))
                if not has_real_title:
                    meta_inject = f"\n\\title{{{raw_title}}}\n"
                    if rest:
                        meta_inject += f"\\author{{{rest}}}\n"
                    meta_inject += "\\date{}\n"
                    # Replace the \begin{center}...\end{center} block with \maketitle
                    doc_part = content[m_doc.start() : m_abs.start()]
                    doc_part_new = re.sub(
                        r"\\begin\{center\}.*?\\end\{center\}",
                        r"\\maketitle",
                        doc_part,
                        count=1,
                        flags=re.DOTALL,
                    )
                    return preamble + meta_inject + doc_part_new + content[m_abs.start() :]

    # Fallback: render abstract in place in the body instead of letting Pandoc hoist it above the title.
    abs_body = m_abs.group(1).strip()
    inline_abs = (
        "\n\\par\\medskip\\noindent\\rule{\\linewidth}{0.4pt}\\par\n"
        f"\\noindent\\textbf{{Abstract}}~{abs_body}\n"
        "\\par\\noindent\\rule{\\linewidth}{0.4pt}\\par\\medskip\n"
    )
    return content[: m_abs.start()] + inline_abs + content[m_abs.end() :]


def _split_top_level_tex_rows(body: str) -> list[str]:
    """Split a math environment body on top-level '\\\\', preserving braces and nested envs."""
    rows: list[str] = []
    start = 0
    brace_depth = 0
    env_depth = 0
    i = 0
    n = len(body)
    while i < n:
        if body.startswith("\\begin{", i):
            close = body.find("}", i + 7)
            if close != -1:
                env_name = body[i + 7 : close].strip().rstrip("*")
                if env_name in NESTED_MATH_ENVS:
                    env_depth += 1
                i = close + 1
                continue
        if body.startswith("\\end{", i):
            close = body.find("}", i + 5)
            if close != -1:
                env_name = body[i + 5 : close].strip().rstrip("*")
                if env_name in NESTED_MATH_ENVS and env_depth > 0:
                    env_depth -= 1
                i = close + 1
                continue
        ch = body[i]
        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            if brace_depth > 0:
                brace_depth -= 1
        elif ch == "\\" and i + 1 < n:
            if body[i + 1] == "\\" and brace_depth == 0 and env_depth == 0:
                rows.append(body[start:i])
                i += 2
                # Skip optional \\[4pt] spacing argument
                while i < n and body[i] in " \t":
                    i += 1
                if i < n and body[i] == "[":
                    end_opt = body.find("]", i + 1)
                    if end_opt != -1:
                        i = end_opt + 1
                start = i
                continue
            i += 2
            continue
        i += 1
    rows.append(body[start:])
    return rows


def _strip_top_level_ampersands(row: str) -> str:
    """Remove top-level '&' alignment tabs while keeping '&' inside nested matrix/array/cases."""
    out: list[str] = []
    brace_depth = 0
    env_depth = 0
    i = 0
    n = len(row)
    while i < n:
        if row.startswith("\\begin{", i):
            close = row.find("}", i + 7)
            if close != -1:
                env_name = row[i + 7 : close].strip().rstrip("*")
                if env_name in NESTED_MATH_ENVS:
                    env_depth += 1
                out.append(row[i : close + 1])
                i = close + 1
                continue
        if row.startswith("\\end{", i):
            close = row.find("}", i + 5)
            if close != -1:
                env_name = row[i + 5 : close].strip().rstrip("*")
                if env_name in NESTED_MATH_ENVS and env_depth > 0:
                    env_depth -= 1
                out.append(row[i : close + 1])
                i = close + 1
                continue
        ch = row[i]
        if ch == "{":
            brace_depth += 1
            out.append(ch)
        elif ch == "}":
            if brace_depth > 0:
                brace_depth -= 1
            out.append(ch)
        elif ch == "\\" and i + 1 < n:
            out.append(row[i : i + 2])
            i += 2
            continue
        elif ch == "&" and brace_depth == 0 and env_depth == 0:
            out.append(" ")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _split_multilabel_align(content: str) -> str:
    """Split non-starred align/gather blocks with >=2 labels (or single label + \\nonumber rows)
    into separate equation environments so each labeled line keeps its exact equation number."""
    def repl(match: re.Match[str]) -> str:
        body = match.group(2)
        labels = re.findall(r"\\label\{[^{}]+\}", body)
        has_nn = bool(re.search(r"\\(?:nonumber|notag)\b", body))
        if len(labels) < 2 and not (len(labels) == 1 and has_nn):
            return match.group(0)

        raw_rows = _split_top_level_tex_rows(body)
        if len(raw_rows) < 2:
            return match.group(0)

        # Safety check: every non-empty row must have balanced \left and \right
        cleaned_rows: list[str] = []
        for r in raw_rows:
            rs = r.strip()
            if not rs:
                continue
            n_left = len(re.findall(r"\\left\b", rs))
            n_right = len(re.findall(r"\\right\b", rs))
            if n_left != n_right:
                return match.group(0)
            cleaned_rows.append(rs)

        emitted: list[str] = []
        for rs in cleaned_rows:
            has_lbl = "\\label{" in rs
            unnumbered = bool(re.search(r"\\(?:nonumber|notag)\b", rs))
            rs = re.sub(r"\\(?:nonumber|notag)\b", "", rs)
            rs = _strip_top_level_ampersands(rs).strip()
            if not rs:
                continue
            env = "equation*" if (unnumbered and not has_lbl) else "equation"
            emitted.append(f"\\begin{{{env}}}\n{rs}\n\\end{{{env}}}")

        if not emitted:
            return match.group(0)
        return "\n".join(emitted)

    return ALIGN_ENV_RE.sub(repl, content)


def _mark_unnumbered_equations(content: str) -> str:
    """Wrap explicitly unnumbered display equations with KOBOUNNUMSTART/END sentinels
    so Typst suppresses numbering and does NOT increment the equation counter."""
    def wrap(seg: str) -> str:
        # Use single spaces (no blank lines!) so unnumbered equations inside macro args
        # like \Example{...}{...} do not break Pandoc's LaTeX macro parser.
        return f" KOBOUNNUMSTART {seg} KOBOUNNUMEND "

    def repl(match: re.Match[str]) -> str:
        seg = match.group(0)
        # Starred environments (equation*, align*, gather*, flalign*, alignat*, multline*)
        if re.match(r"\\begin\{(?:equation|align|alignat|gather|multline|flalign)\*\}", seg):
            return wrap(seg)
        # \[ ... \] and $$ ... $$
        if seg.startswith("\\[") or seg.startswith("$$"):
            return wrap(seg)
        # Unlabeled non-starred environment with explicit \nonumber or \notag
        if "\\label{" not in seg and re.search(r"\\(?:nonumber|notag)\b", seg):
            seg_clean = re.sub(r"\\(?:nonumber|notag)\b", "", seg)
            return wrap(seg_clean)
        return seg

    return MATH_ENV_RE.sub(repl, content)


def _upgrade_acknowledgements_and_spacers(content: str) -> str:
    """Convert standalone '\\noindent {\\bf Acknowledgements}' lines into \\section*{...}
    and strip dummy '$ \\ $' spacer lines."""
    m_doc = re.search(r"\\begin\{document\}", content)
    if not m_doc:
        return content
    head = content[: m_doc.end()]
    body = content[m_doc.end() :]

    # Remove dummy empty math spacer lines like `$ \ $`
    body = re.sub(r"^[ \t]*\$[ \t]*\\[ \t]*\$[ \t]*$", "", body, flags=re.MULTILINE)

    # Upgrade standalone bold unnumbered section labels (Acknowledgements, Funding, etc.)
    ack_re = re.compile(
        r"^[ \t]*(?:\\noindent[ \t]*)?\{\s*(?:\\bf(?:series)?|\\bfseries)\s*"
        r"(Acknowledge?ments?|Funding|Conflicts? of Interest|Data Availability|Author Contributions)\s*\}"
        r"[ \t]*(?:\\[ \t]*)*",
        re.MULTILINE | re.IGNORECASE,
    )
    body = ack_re.sub(lambda m: f"\n\n\\section*{{{m.group(1).strip()}}}\n\n", body)
    return head + body


def _load_bib_key_map(bib_files: list[pathlib.Path]) -> dict[str, str]:
    """Map lowercased BibTeX entry key -> exact key from .bib files."""
    mapping: dict[str, str] = {}
    entry_re = re.compile(r"@[A-Za-z]+\s*\{\s*([^,\s]+)\s*,")
    for bf in bib_files:
        try:
            text = bf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for ln in text.splitlines():
            stripped = ln.lstrip()
            if stripped.startswith("%"):
                continue
            m = entry_re.match(stripped)
            if m:
                exact = m.group(1).strip()
                mapping.setdefault(exact.lower(), exact)
    return mapping


def _clean_natbib_label(opt_label: str) -> str:
    """Shorten verbose natbib `\\bibitem[Short(Year)Long]` labels to crisp `Short, Year` (or `Short`)."""
    s = re.sub(r"\{\\natexlab\{([^{}]+)\}\}", r"\1", opt_label)
    s = re.sub(r"\\natexlab\{([^{}]+)\}", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("~", " ").replace(r"\&", "&")
    # Match natbib `Short(Year)Long` format
    m = re.match(r"^(.*?)\(([^()]*)\)(.*)$", s)
    if m:
        short = m.group(1).replace("{", "").replace("}", "").strip().rstrip(",")
        year = m.group(2).strip()
        if not year:
            return short
        # Handle bibtex nodate entries where year is just a disambiguation letter (`a`, `b`)
        if re.fullmatch(r"[a-z]", year):
            return f"{short}, n.d. {year}"
        return f"{short}, {year}"
    return s.replace("{", "").replace("}", "").strip()


def _format_cite_command(cm: re.Match[str], key_to_label: dict[str, str], key_to_label_ci: dict[str, str]) -> str:
    opt1 = (cm.group(1) or "").strip()
    opt2 = (cm.group(2) or "").strip()
    raw_keys = [k.strip() for k in cm.group(3).split(",") if k.strip()]
    labels = [key_to_label.get(k) or key_to_label_ci.get(k.lower()) or k for k in raw_keys]
    if not labels:
        return cm.group(0)
    # Standard LaTeX \cite[post]{key} or \citep[pre][post]{key}
    pre = opt1 if opt2 else ""
    post = opt2 if opt2 else opt1
    joined = ", ".join(labels)
    if pre:
        joined = f"{pre} {joined}"
    if post:
        joined = f"{joined}, {post}"
    return "[" + joined + "]"
def _strip_tex_comment(line: str) -> str:
    """Return the portion of a LaTeX line before the first unescaped '%'."""
    i = 0
    while i < len(line):
        if line[i] == "%":
            # Count preceding backslashes
            bs = 0
            j = i - 1
            while j >= 0 and line[j] == "\\":
                bs += 1
                j -= 1
            if bs % 2 == 0:
                return line[:i]
        i += 1
    return line


def _inline_tex_inputs(
    content: str,
    base_dir: pathlib.Path,
    allowed_root: pathlib.Path,
    depth: int = 0,
    max_depth: int = 8,
    seen: set[pathlib.Path] | None = None,
) -> str:
    """Recursively inline non-commented \\input{...} and \\include{...} files safely."""
    if depth >= max_depth:
        return content
    if seen is None:
        seen = set()

    out_lines: list[str] = []
    for line in content.splitlines(keepends=True):
        code_part = _strip_tex_comment(line)
        if not INPUT_CMD_RE.search(code_part):
            out_lines.append(line)
            continue

        def replace_input(match: re.Match[str]) -> str:
            target = match.group(1).strip()
            if not target:
                return match.group(0)
            cand = base_dir / target
            if not cand.is_file() and cand.suffix == "":
                cand = base_dir / f"{target}.tex"
            if not cand.is_file():
                return match.group(0)
            resolved = cand.resolve()
            if not (_is_within_directory(base_dir, resolved) or _is_within_directory(allowed_root, resolved)):
                return match.group(0)
            if resolved in seen:
                return ""
            next_seen = set(seen)
            next_seen.add(resolved)
            child_text = resolved.read_text(encoding="utf-8", errors="ignore")
            inlined = _inline_tex_inputs(
                child_text,
                resolved.parent,
                allowed_root,
                depth=depth + 1,
                max_depth=max_depth,
                seen=next_seen,
            )
            return inlined + "\n"

        comment_part = line[len(code_part) :]
        out_lines.append(INPUT_CMD_RE.sub(replace_input, code_part) + comment_part)

    return "".join(out_lines)


def prepare_tex_for_pandoc(
    root_tex: pathlib.Path,
    work_dir: pathlib.Path,
    converted_eps_cache: dict[pathlib.Path, pathlib.Path] | None = None,
    stats: dict[str, int] | None = None,
) -> tuple[pathlib.Path, list[pathlib.Path], list[pathlib.Path]]:
    """Preprocess a root .tex file into a sibling _kobo_prep.tex without mutating originals.

    Returns (prep_tex_path, resource_dirs, bib_files).
    If `stats` dict is provided, populates `dropped_tikz` count from comment-stripped input.
    """
    tex_dir = root_tex.parent.resolve()
    raw_content = root_tex.read_text(encoding="utf-8", errors="ignore")
    content = _inline_tex_inputs(
        raw_content,
        base_dir=tex_dir,
        allowed_root=work_dir.resolve(),
        seen={root_tex.resolve()},
    )
    # Hoist \label{...} out of \section{\label{...} Title} and \caption{...\label{...}}
    content = _hoist_section_labels(content)

    # Strip full-line/inline TeX comments early (preserving escaped '\%') so commented-out
    # equations/bibliographies are never rewritten or wrapped by downstream regexes.
    content = _strip_tex_comments_multiline(content)
    content = _hoist_caption_labels(content)

    if stats is not None:
        stats["dropped_tikz"] = count_inline_tikz(content)

    # Normalize package macros (accentset, mathtools, bbm, bm, braket/physics, subequations, etc.)
    # across BOTH preamble definitions and body text.
    content = _normalize_texmath_packages(content)

    # Normalize \eqref / \cref / \Cref / \autoref so Pandoc emits clean native references.
    content = _normalize_latex_crossrefs(content)

    # Preserve algorithm captions/labels & keywords blocks cleanly
    content = _normalize_algorithms_and_keywords(content)

    # Upgrade standalone \noindent {\bf Acknowledgements} lines & strip dummy `$ \ $` spacers
    content = _upgrade_acknowledgements_and_spacers(content)

    # Preserve Title/Author before Abstract when a paper omits \maketitle
    content = _preserve_inline_abstract_order(content)

    search_dirs = _extract_graphics_dirs(content, tex_dir)
    if work_dir.resolve() not in search_dirs:
        search_dirs.append(work_dir.resolve())

    if converted_eps_cache is None:
        converted_eps_cache = {}
    eps_out_dir = work_dir / "_kobo_eps_pdfs"

    def ensure_eps_converted(eps_file: pathlib.Path) -> pathlib.Path:
        resolved = eps_file.resolve()
        if resolved in converted_eps_cache:
            return converted_eps_cache[resolved]
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", str(resolved.relative_to(work_dir)) if _is_within_directory(work_dir, resolved) else resolved.name)
        out_pdf = eps_out_dir / f"{safe_name}.pdf"
        convert_eps_to_pdf(resolved, out_pdf)
        converted_eps_cache[resolved] = out_pdf
        return out_pdf

    # Rewrite \includegraphics calls: convert EPS -> PDF, resolve extensions, clamp oversized widths
    def replace_graphics(match: re.Match[str]) -> str:
        cmd = match.group(1)
        opts = match.group(2)
        raw_ref = match.group(3).strip()

        new_opts = _clamp_includegraphics_opts(opts) if opts is not None else None
        resolved_img = _resolve_image_file(raw_ref, search_dirs)
        new_ref = raw_ref
        if resolved_img is not None:
            if resolved_img.suffix.lower() in EPS_EXTS:
                pdf_img = ensure_eps_converted(resolved_img)
                try:
                    new_ref = pdf_img.relative_to(tex_dir).as_posix()
                except ValueError:
                    new_ref = pdf_img.as_posix()
            else:
                try:
                    new_ref = resolved_img.relative_to(tex_dir).as_posix()
                except ValueError:
                    new_ref = resolved_img.as_posix()

        if new_opts is not None:
            return f"{cmd}[{new_opts}]{{{new_ref}}}"
        return f"{cmd}{{{new_ref}}}"

    # Unwrap \iftoggle{flag}{a}{b} inside \includegraphics paths (prefer whichever file exists)
    def _resolve_iftoggle_in_graphics(m: re.Match[str]) -> str:
        raw_arg = m.group(1)
        if "\\iftoggle{" not in raw_arg:
            return m.group(0)
        def _pick(flag: str, br_a: str, br_b: str) -> str:
            cand_a = _resolve_image_file(br_a.strip(), search_dirs)
            cand_b = _resolve_image_file(br_b.strip(), search_dirs)
            if cand_a is not None:
                return br_a.strip()
            if cand_b is not None:
                return br_b.strip()
            return br_b.strip() or br_a.strip()
        resolved_arg = _replace_macro_3arg(raw_arg, "iftoggle", _pick)
        return m.group(0).replace(raw_arg, resolved_arg, 1)

    content = re.sub(
        r"\\includegraphics(?:\s*\*)?(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})+)\}",
        _resolve_iftoggle_in_graphics,
        content,
    )

    content = INCLUDE_GRAPHICS_RE.sub(replace_graphics, content)

    # Also convert any remaining .eps/.ps files in search dirs so resource resolution stays clean
    for sdir in list(search_dirs):
        if sdir == eps_out_dir or not sdir.is_dir():
            continue
        for candidate in sdir.glob("*"):
            if candidate.is_file() and candidate.suffix.lower() in EPS_EXTS:
                # Only eagerly convert if not already handled above
                if candidate.resolve() not in converted_eps_cache:
                    try:
                        ensure_eps_converted(candidate)
                    except ConversionError:
                        pass

    if eps_out_dir.is_dir() and eps_out_dir not in search_dirs:
        search_dirs.append(eps_out_dir)

    # Collect existing .bib files and matching .bbl file.
    # Prefer compiled .bbl when present alongside \bibliography{...} because it matches the
    # original paper's exact compiled citation order, keys (e.g. Klein vs KLein), and style.
    bib_files: list[pathlib.Path] = []
    bbl_candidate: pathlib.Path | None = None
    same_stem_bbl = root_tex.with_suffix(".bbl")
    if same_stem_bbl.is_file():
        bbl_candidate = same_stem_bbl
    else:
        all_bbls = sorted(work_dir.rglob("*.bbl"))
        if len(all_bbls) == 1:
            bbl_candidate = all_bbls[0]

    has_bib_cmd = bool(BIB_CMD_RE.search(content))
    if has_bib_cmd and bbl_candidate is not None:
        bbl_text = bbl_candidate.read_text(encoding="utf-8", errors="ignore")
        content = BIB_CMD_RE.sub(lambda _: bbl_text, content, count=1)
    else:
        for m in BIB_CMD_RE.finditer(content):
            for name in m.group(1).split(","):
                entry = name.strip()
                if not entry:
                    continue
                cand = tex_dir / (entry if entry.lower().endswith(".bib") else f"{entry}.bib")
                if cand.is_file() and cand.resolve() not in bib_files:
                    bib_files.append(cand.resolve())
        for m in ADDBIB_CMD_RE.finditer(content):
            entry = m.group(1).strip()
            if not entry:
                continue
            cand = tex_dir / (entry if entry.lower().endswith(".bib") else f"{entry}.bib")
            if cand.is_file() and cand.resolve() not in bib_files:
                bib_files.append(cand.resolve())

        # Case-insensitive key normalization for Pandoc --citeproc (BibTeX is case-insensitive)
        if bib_files:
            ci_map = _load_bib_key_map(bib_files)
            if ci_map:
                def _normalize_cite_case(cm: re.Match[str]) -> str:
                    opt1 = cm.group(1)
                    opt2 = cm.group(2)
                    raw_keys = [k.strip() for k in cm.group(3).split(",") if k.strip()]
                    norm_keys = [ci_map.get(k.lower(), k) for k in raw_keys]
                    opts = ""
                    if opt1 is not None:
                        opts += f"[{opt1}]"
                    if opt2 is not None:
                        opts += f"[{opt2}]"
                    cmd_head = cm.group(0).split("{", 1)[0]
                    # Rebuild preserving original command name and optional brackets
                    prefix = re.match(r"\\[A-Za-z]+\s*\*?", cmd_head)
                    head = prefix.group(0) if prefix else "\\cite"
                    return f"{head}{opts}{{{', '.join(norm_keys)}}}"

                content = CITE_CMD_RE.sub(_normalize_cite_case, content)

    # When no .bib file is used for --citeproc, convert \begin{thebibliography} + \cite{...}
    # into clean numbered References and bracketed citations so Pandoc->Typst has no dangling @labels.
    if not bib_files:
        bib_match = THEBIB_RE.search(content)
        if bib_match is not None:
            body = bib_match.group(1)
            parts = list(BIBITEM_RE.finditer(body))
            if parts:
                key_to_label: dict[str, str] = {}
                key_to_label_ci: dict[str, str] = {}
                rendered_items: list[str] = []
                for idx, m in enumerate(parts, start=1):
                    opt_label = (m.group(1) or "").strip()
                    key = m.group(2).strip()
                    label = _clean_natbib_label(opt_label) if opt_label else str(idx)
                    key_to_label[key] = label
                    key_to_label_ci.setdefault(key.lower(), label)
                    start = m.end()
                    end = parts[idx].start() if idx < len(parts) else len(body)
                    entry_text = body[start:end].strip()
                    entry_text = re.sub(r"\\newblock\b", " ", entry_text)
                    entry_text = re.sub(r"[ \t]+", " ", entry_text)
                    rendered_items.append(f"\\noindent\\textbf{{[{label}]}} {entry_text}\n")

                ref_section = (
                    "\\section*{References}\n"
                    + "\n\\medskip\n".join(rendered_items)
                    + "\n"
                )
                content = content[: bib_match.start()] + ref_section + content[bib_match.end() :]

                content = CITE_CMD_RE.sub(
                    lambda cm: _format_cite_command(cm, key_to_label, key_to_label_ci),
                    content,
                )

    # Normalize legacy LaTeX 2.09 math constructs that trip up Pandoc's texmath parser:
    # 1. \begin{eqnarray}...\end{eqnarray} with 3-column &=& alignment -> \begin{align} with &=
    def _convert_eqnarray(match: re.Match[str]) -> str:
        star = match.group(1)
        body = EQNARRAY_ALIGN_RE.sub(r"&\1 ", match.group(2))
        return f"\\begin{{align{star}}}{body}\\end{{align{star}}}"

    content = EQNARRAY_RE.sub(_convert_eqnarray, content)

    # 2. Split multi-label align/gather blocks into individually numbered equations so
    #    every \label{eq:...} gets its own Typst equation number and reference target.
    content = _split_multilabel_align(content)

    # 2. Inside math spans/environments, upgrade legacy TeX font switches ({\bf x}, {\rm for}, {\it x}, {\cal A})
    #    and strip \nonumber inside single-line \begin{equation} so Pandoc's texmath parses them cleanly.
    def _clean_math_span(match: re.Match[str]) -> str:
        seg = match.group(0)
        seg = RM_BRACE_RE.sub(r"\\mathrm{", seg)
        # Iterate twice in case of shallow nesting like {\bf {\rm x}}.
        # Keep outer braces so constructs like \dot{\bf x}, \bar{\bf A}, \nabla_{\bf M}
        # stay valid LaTeX (\dot{{\mathbf{x}}}, \bar{{\mathbf{A}}}, \nabla_{{\mathbf{M}}}).
        for _ in range(2):
            seg = LEGACY_BF_RE.sub(r"{\\mathbf{\1}}", seg)
            seg = LEGACY_RM_RE.sub(r"{\\mathrm{\1}}", seg)
            seg = LEGACY_IT_RE.sub(r"{\\mathit{\1}}", seg)
            seg = LEGACY_CAL_RE.sub(r"{\\mathcal{\1}}", seg)
        if seg.startswith("\\begin{equation") and "\\label{" in seg:
            seg = re.sub(r"\\nonumber\b", "", seg)
        # Collapse stacked negative math kerns (`\!\!\!\!\!` -> `\,`) and drop `\!` before `\mod`/`\bmod`
        # so glyphs never collide on top of each other (e.g. LyX/RevTeX `\delta_{1,k\!\!\!\!\!\mod\!2}`).
        seg = re.sub(r"(?:\\!\s*)+\\(mod|bmod|pmod)\b", r" \\\1", seg)
        seg = re.sub(r"(?:\\!\s*){2,}", r" ", seg)
        # Strip \rule[...]{w}{h} vertical strut spacers inside math environments
        seg = re.sub(r"\\rule\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}\s*\{[^{}]*\}", "", seg)
        # Unwrap LyX-style \text{\ensuremath{X}} / \ensuremath{X} inside math
        seg = _replace_macro_1arg(seg, "text", lambda inner: inner if "\\ensuremath{" in inner else f"\\text{{{inner}}}")
        seg = _replace_macro_1arg(seg, "ensuremath", lambda inner: inner)
        # Upgrade brace-less accents before font commands (`\hat\mathbf{x}` -> `\hat{\mathbf{x}}`)
        seg = re.sub(
            r"(\\(?:hat|bar|tilde|dot|ddot|vec|check|acute|grave|breve))\s*(\\(?:mathbf|boldsymbol|mathrm|mathit|mathcal)\{[^{}]*\})",
            r"\1{\2}",
            seg,
        )
        # Prevent Pandoc texmath failure on `\ref{...}` inside `\text{...}` in equations
        seg = re.sub(r"\\ref\{([^{}]+)\}", r"[\1]", seg) if "\\text{" in seg else seg
        # Upgrade common bare operators to upright \operatorname{...}
        seg = re.sub(r"(?<![\\A-Za-z])(sign|diag)\s*\(", r"\\operatorname{\1}(", seg)
        seg = re.sub(r"\\sum_\{all\s+", r"\\sum_{\\mathrm{all}\\ ", seg)
        return seg

    content = MATH_ENV_RE.sub(_clean_math_span, content)

    # 3. Tag explicitly unnumbered display equations so Typst renders them without numbers
    #    and preserves exact numbering for labeled equations.
    content = _mark_unnumbered_equations(content)

    prep_tex = tex_dir / "_kobo_prep.tex"
    prep_tex.write_text(content, encoding="utf-8")
    return prep_tex, search_dirs, bib_files


def _format_subprocess_error(res: subprocess.CompletedProcess[str]) -> str:
    combined = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
    return combined or f"Exited with code {res.returncode}."


def compile_markdown_with_pandoc(
    md_path: pathlib.Path,
    output_pdf: pathlib.Path,
    template_path: pathlib.Path,
) -> None:
    """Compile a Markdown file into a Kobo Libra PDF using Pandoc + Typst."""
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "pandoc",
        str(md_path),
        "-o",
        str(output_pdf),
        "--pdf-engine=typst",
        f"--include-in-header={template_path}",
    ]
    res = subprocess.run(cmd, cwd=str(md_path.parent), capture_output=True, text=True)
    if res.returncode != 0:
        raise ConversionError(f"Failed converting '{md_path}':\n{_format_subprocess_error(res)}")


def _rewrite_nested_subfigures(body_part: str) -> str:
    """Convert Pandoc nested #figure([#figure(...)...]) groups into kobo-subfig groups
    so outer figures count 1, 2, 3... and subfigures count 1a, 1b, 2a, 2b..."""
    out: list[str] = []
    pos = 0
    marker = "#figure("
    while True:
        idx = body_part.find(marker, pos)
        if idx == -1:
            out.append(body_part[pos:])
            break
        # Find matching ')' for this #figure(...)
        i = idx + len(marker)
        paren = 1
        in_str = False
        while i < len(body_part) and paren > 0:
            ch = body_part[i]
            if ch == "\\" and i + 1 < len(body_part):
                i += 2
                continue
            if ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "(":
                    paren += 1
                elif ch == ")":
                    paren -= 1
            i += 1
        if paren != 0:
            out.append(body_part[pos : idx + len(marker)])
            pos = idx + len(marker)
            continue

        outer_block = body_part[idx:i]
        # Check if this outer #figure contains at least one nested #figure(
        inner_idx = outer_block.find("#figure(", len(marker))
        if inner_idx == -1:
            out.append(body_part[pos:i])
            pos = i
            continue

        # Rewrite every nested #figure( ... ) inside outer_block to include kind: "kobo-subfig"
        rebuilt = outer_block[: len(marker)]
        j = len(marker)
        while j < len(outer_block):
            sub_start = outer_block.find("#figure(", j)
            if sub_start == -1:
                rebuilt += outer_block[j:]
                break
            rebuilt += outer_block[j:sub_start]
            # Find matching ')' of inner #figure(
            k = sub_start + len("#figure(")
            sp = 1
            s_in_str = False
            while k < len(outer_block) and sp > 0:
                ch = outer_block[k]
                if ch == "\\" and k + 1 < len(outer_block):
                    k += 2
                    continue
                if ch == '"':
                    s_in_str = not s_in_str
                elif not s_in_str:
                    if ch == "(":
                        sp += 1
                    elif ch == ")":
                        sp -= 1
                k += 1
            inner_fig = outer_block[sub_start:k]
            if 'kind: "kobo-subfig"' not in inner_fig:
                if re.search(r"\bkind\s*:\s*image\b", inner_fig):
                    inner_fig = re.sub(r"\bkind\s*:\s*image\b", 'kind: "kobo-subfig"', inner_fig, count=1)
                elif not re.search(r"\bkind\s*:", inner_fig):
                    before_close = inner_fig[:-1].rstrip()
                    if before_close.endswith(","):
                        inner_fig = f'{before_close}\n    kind: "kobo-subfig",\n  )'
                    else:
                        inner_fig = f'{before_close},\n    kind: "kobo-subfig",\n  )'
            rebuilt += inner_fig
            j = k

        # Reset subfigure counter right before the outer group, and make the outer group breakable
        # so multi-subfigure groups never overflow off the bottom of a 142.2mm page.
        out.append(body_part[pos:idx])
        out.append('#counter(figure.where(kind: "kobo-subfig")).update(0)\n')
        out.append('#block(breakable: true)[\n')
        out.append('#show figure.where(kind: image): set block(breakable: true)\n')
        out.append(rebuilt)
        out.append('\n]')
        pos = i

    return "".join(out)


def _find_matching_bracket(text: str, open_pos: int) -> int:
    """Return index of matching ']' for '[' at open_pos, or -1 if unbalanced."""
    depth = 0
    i = open_pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _unwrap_all_emph_blocks(text: str) -> str:
    """Unwrap every `#emph[...]` in text (used for Example bodies originally set in \\rm).
    Preserves short inline `#emph[word]` inside prose only when NOT wrapping a whole paragraph."""
    out: list[str] = []
    pos = 0
    marker = "#emph["
    while True:
        idx = text.find(marker, pos)
        if idx == -1:
            out.append(text[pos:])
            break
        open_idx = idx + len("#emph")
        close_idx = _find_matching_bracket(text, open_idx)
        if close_idx == -1:
            out.append(text[pos : idx + len(marker)])
            pos = idx + len(marker)
            continue
        inner = text[open_idx + 1 : close_idx]
        # Only unwrap paragraph-level #emph[...] (starts at line start or wraps >= 40 chars / math / newline)
        line_start = text.rfind("\n", 0, idx) + 1
        at_para_start = text[line_start:idx].strip() == ""
        if at_para_start or "\n" in inner or len(inner) >= 60 or "$ " in inner:
            out.append(text[pos:idx])
            out.append(_unwrap_all_emph_blocks(inner))
            pos = close_idx + 1
        else:
            out.append(text[pos : close_idx + 1])
            pos = close_idx + 1
    return "".join(out)


def _rewrite_example_blocks(body_part: str) -> str:
    """Fix `#block[#strong[Example N]. #emph[#strong[: Title.] body] ...]` -> upright roman block
    with crisp `#strong[Example N: Title.]` header (no double `. :`) across ALL paragraphs."""
    # First normalize the header `#strong[Example N]. #emph[#strong[: Title.]` -> `#strong[Example N: Title.]`
    # and unwrap EVERY paragraph-level `#emph[...]` inside the entire enclosing `#block[...]`.
    out: list[str] = []
    pos = 0
    pat = re.compile(r"#strong\[Example\s+([0-9A-Za-z.\-]+)\]\.\s*#emph\[#strong\[:\s*([^\]]+)\]\s*")
    while True:
        m = pat.search(body_part, pos)
        if not m:
            out.append(body_part[pos:])
            break
        # Walk backwards to find the enclosing `#block[` if present right before `#strong[Example`
        block_start = body_part.rfind("#block[", pos, m.start())
        if block_start != -1 and body_part[block_start + len("#block[") : m.start()].strip() == "":
            block_close = _find_matching_bracket(body_part, block_start + len("#block"))
        else:
            block_close = -1

        ex_num = m.group(1).strip()
        ex_title = m.group(2).strip()

        if block_close != -1:
            # First unwrap the initial #emph[...] directly after `#strong[Example N].`
            emph_abs_open = m.start() + m.group(0).find("#emph[") + len("#emph")
            first_close = _find_matching_bracket(body_part, emph_abs_open)
            if first_close != -1 and first_close <= block_close:
                first_body = body_part[m.end() : first_close]
                tail_body = body_part[first_close + 1 : block_close]
                combined = f"#strong[Example {ex_num}: {ex_title}] {first_body}{tail_body}"
            else:
                combined = f"#strong[Example {ex_num}: {ex_title}] {body_part[m.end() : block_close]}"
            combined = _unwrap_all_emph_blocks(combined)
            out.append(body_part[pos:block_start])
            out.append(f"#block[{combined}]")
            pos = block_close + 1
            continue

        # Fallback if no enclosing #block[
        out.append(body_part[pos : m.start()])
        emph_abs_open = m.start() + m.group(0).find("#emph[") + len("#emph")
        close_idx = _find_matching_bracket(body_part, emph_abs_open)
        if close_idx == -1:
            out.append(body_part[m.start() : m.end()])
            pos = m.end()
            continue
        inner_body = body_part[m.end() : close_idx]
        out.append(f"#strong[Example {ex_num}: {ex_title}] {inner_body}")
        pos = close_idx + 1
    return "".join(out)


def _postprocess_header_metadata(header_part: str) -> str:
    """Split flattened author/affiliation/email lines and strip trailing backslash in abstract."""
    # Remove stray trailing '\' right before closing abstract ']'
    header_part = re.sub(
        r"(abstract:\s*\[[\s\S]*?)\\\s*(\],\s*\n)",
        r"\1\2",
        header_part,
    )
    # Split single author entry containing `\ Affiliation \ ... email` into proper name/affiliation/email
    # Uses balanced bracket matching so `#emph[wslohmil\@mit.edu]` inside `name: [...]` doesn't truncate!
    name_tag = "( name: ["
    idx = header_part.find(name_tag)
    if idx != -1:
        open_idx = idx + len("( name: ")
        close_idx = _find_matching_bracket(header_part, open_idx)
        if close_idx != -1:
            tail = header_part[close_idx + 1 :]
            m_tail = re.match(r',\s*affiliation:\s*"",\s*email:\s*""\s*\)', tail)
            if m_tail:
                raw_name = header_part[open_idx + 1 : close_idx]
                # Never split IEEE multi-line author blocks that carry #footnote[...] (e.g. \thanks{e-mail: ...})
                if "#footnote[" in raw_name:
                    return header_part
                # Join soft line wraps first, normalize spaces before commas, then split on explicit Typst ` \ `
                joined = re.sub(r"\s*\n\s*", " ", raw_name)
                joined = re.sub(r"\s+,", ",", joined)
                raw_lines = [ln.strip() for ln in re.split(r"\s+\\\s+", joined) if ln.strip()]
                if len(raw_lines) >= 2:
                    name_line = raw_lines[0]
                    affil_lines: list[str] = []
                    email_lines: list[str] = []
                    rest_lines = raw_lines[1:]
                    for ridx, ln in enumerate(rest_lines):
                        is_continued_email = (
                            ridx + 1 < len(rest_lines)
                            and ("@" in rest_lines[ridx + 1])
                            and (ln.lstrip().startswith("`{") or ln.lstrip().startswith("{") or ln.rstrip("`").endswith(","))
                        )
                        if "@" in ln or is_continued_email:
                            email_lines.append(ln)
                        else:
                            affil_lines.append(ln)
                    affil_val = f"[{' \\ '.join(affil_lines)}]" if affil_lines else '""'
                    email_val = f"[{' \\ '.join(email_lines)}]" if email_lines else '""'
                    replacement = f"( name: [{name_line}],\n      affiliation: {affil_val},\n      email: {email_val} )"
                    end_pos = close_idx + 1 + m_tail.end()
                    header_part = header_part[:idx] + replacement + header_part[end_pos:]
    return header_part


def _rewrite_algorithm_blocks(body_part: str) -> str:
    """Convert KOBOALGSTART ... KOBOALGEND sentinel regions into numbered kobo-alg Typst figures."""
    out: list[str] = []
    pos = 0
    start_tok = "KOBOALGSTART"
    end_tok = "KOBOALGEND"
    while True:
        s = body_part.find(start_tok, pos)
        if s == -1:
            out.append(body_part[pos:])
            break
        e = body_part.find(end_tok, s + len(start_tok))
        if e == -1:
            out.append(body_part[pos:])
            break
        inner = body_part[s + len(start_tok) : e].strip()
        label = ""
        caption = ""

        # Extract KOBOALGLABEL <lbl>
        m_lbl = re.match(r"KOBOALGLABEL\s+([A-Za-z0-9_:\-\.]+)\s*", inner)
        if m_lbl:
            label = m_lbl.group(1).strip()
            inner = inner[m_lbl.end() :].lstrip()

        # Extract KOBOALGCAPTION <caption paragraph>
        if inner.startswith("KOBOALGCAPTION"):
            rest = inner[len("KOBOALGCAPTION") :].lstrip()
            parts = re.split(r"\n\s*\n", rest, maxsplit=1)
            caption = parts[0].strip()
            inner = parts[1].strip() if len(parts) > 1 else ""

        # Strip leftover KOBOALG tokens just in case
        inner = inner.replace(start_tok, "").replace(end_tok, "").strip()
        # Clean stray leading \n#block[ wrapping from Pandoc
        cap_clause = f"\n  caption: [{caption}]," if caption else ""
        lbl_suffix = f" <{label}>" if label else ""
        fig = (
            "#figure(\n"
            '  block(width: 100%, inset: (y: 0.4em), stroke: (bottom: 0.5pt + rgb("#000000")), align(left)[\n'
            f"{inner}\n"
            "  ]),\n"
            '  kind: "kobo-alg",\n'
            "  supplement: [Algorithm],"
            f"{cap_clause}\n"
            f"){lbl_suffix}"
        )
        out.append(body_part[pos:s])
        out.append(fig)
        pos = e + len(end_tok)
    return "".join(out)


def _dedup_typst_labels(body_part: str) -> tuple[str, set[str]]:
    """Syntax-aware Typst label deduplicator.

    Skips raw spans/blocks and function-call label arguments like `#link(<eq:foo>)`,
    `#ref(<eq:foo>)`, or any `(<label>)` argument, so ONLY trailing label definitions
    are deduplicated and recorded. Immune to unbalanced parens/quotes in prose or math.
    """
    label_re = re.compile(r"<([A-Za-z0-9_:\-\.]+)>")
    seen: set[str] = set()
    out: list[str] = []
    i = 0
    n = len(body_part)

    while i < n:
        ch = body_part[i]

        # Skip fenced raw blocks ```...```
        if body_part.startswith("```", i):
            end = body_part.find("```", i + 3)
            if end == -1:
                out.append(body_part[i:])
                break
            out.append(body_part[i : end + 3])
            i = end + 3
            continue

        # Skip inline raw `...`
        if ch == "`":
            end = body_part.find("`", i + 1)
            if end == -1:
                out.append(body_part[i:])
                break
            out.append(body_part[i : end + 1])
            i = end + 1
            continue

        if ch == "\\" and i + 1 < n:
            out.append(body_part[i : i + 2])
            i += 2
            continue

        if ch == "<":
            m = label_re.match(body_part, i)
            if m:
                prev_ch = body_part[i - 1] if i > 0 else ""
                # Check if inside a function-call label arg like `#link(<lbl>)`, `ref(<lbl>, ...)`, or `(<lbl>)`
                j_prev = i - 1
                while j_prev >= 0 and body_part[j_prev] in " \t":
                    j_prev -= 1
                prev_nw = body_part[j_prev] if j_prev >= 0 else ""
                j_next = m.end()
                while j_next < n and body_part[j_next] in " \t":
                    j_next += 1
                next_nw = body_part[j_next] if j_next < n else ""
                is_arg_label = (prev_nw == "(" and next_nw in (")", ",")) or (
                    prev_nw == "," and re.search(r"#(?:link|ref|cite|query)\(", body_part[max(0, j_prev - 40) : j_prev])
                )
                is_word_attached = prev_ch.isalnum() or prev_ch == "_"
                if is_arg_label or is_word_attached:
                    out.append(m.group(0))
                    i = m.end()
                    continue
                lbl = m.group(1)
                if lbl in seen:
                    i = m.end()
                    continue
                seen.add(lbl)
                out.append(m.group(0))
                i = m.end()
                continue

        out.append(ch)
        i += 1

    return "".join(out), seen


def _rewrite_surviving_links(
    body_part: str,
    block_label_map: dict[str, str],
    referenceable_labels: set[str],
) -> str:
    """Safely rewrite or guard any surviving `#link(<lbl>)[...]` calls."""
    pat = re.compile(r"#link\(\s*<([A-Za-z0-9_:\-\.]+)>\s*\)\[")
    out: list[str] = []
    pos = 0
    while True:
        m = pat.search(body_part, pos)
        if not m:
            out.append(body_part[pos:])
            break
        open_b = m.end() - 1
        close_b = _find_matching_bracket(body_part, open_b)
        if close_b == -1:
            out.append(body_part[pos : m.end()])
            pos = m.end()
            continue
        lbl = m.group(1)
        inner = body_part[open_b + 1 : close_b]
        unesc_inner = inner.replace(r"\[", "[").replace(r"\]", "]").replace(r"\_", "_").strip()
        out.append(body_part[pos : m.start()])
        if lbl in block_label_map:
            out.append(block_label_map[lbl])
        elif lbl in referenceable_labels:
            if unesc_inner in (f"[{lbl}]", lbl):
                out.append(f"@{lbl}")
            else:
                out.append(m.group(0) + inner + "]")
        else:
            out.append(f"[{lbl}]" if unesc_inner in (f"[{lbl}]", lbl) else inner)
        pos = close_b + 1
    return "".join(out)


def _postprocess_typst_refs(typ_text: str) -> str:
    """Enable equation numbering for LaTeX papers and resolve block/dangling Typst @labels."""
    # 1. Inject `#set math.equation(numbering: "(1)", supplement: none)` right after `#show: doc => conf(..., doc,)`
    #    so @eq:foo renders cleanly as "(1)" instead of "(Equation (1))".
    conf_end = re.search(r"#show:\s*doc\s*=>\s*conf\([\s\S]*?\n\)\s*\n", typ_text)
    if conf_end:
        insert_pos = conf_end.end()
        header_part = _postprocess_header_metadata(typ_text[:insert_pos])
        body_part = (
            '#set math.equation(numbering: "(1)", supplement: none)\n'
            + typ_text[insert_pos:]
        )
    else:
        header_part = ""
        body_part = typ_text

    # 1b. Replace KOBOUNNUMSTART ... $ ... $ ... KOBOUNNUMEND with unnumbered equation block
    body_part = re.sub(
        r"KOBOUNNUMSTART\s*(\$[\s\S]*?\$)\s*KOBOUNNUMEND",
        lambda m: f"#[\n#set math.equation(numbering: none)\n{m.group(1)}\n]",
        body_part,
    )
    # Clean any stray un-matched sentinel tokens
    body_part = body_part.replace("KOBOUNNUMSTART", "").replace("KOBOUNNUMEND", "")

    # 1b1. Convert KOBOAUTHORNOTESSTART ... KOBOAUTHORNOTESEND into compact unnumbered notes block
    body_part = re.sub(
        r"KOBOAUTHORNOTESSTART\s*([\s\S]*?)\s*KOBOAUTHORNOTESEND",
        lambda m: (
            '#block(width: 100%, below: 0.6em, inset: (top: 0.3em, bottom: 0.3em), '
            'stroke: (top: 0.4pt + rgb("#000000")))[\n'
            '#set text(size: 7.0pt)\n'
            '#set par(leading: 0.42em, spacing: 0.25em)\n'
            f'{m.group(1).strip()}\n'
            ']\n'
        ),
        body_part,
    )
    body_part = body_part.replace("KOBOAUTHORNOTESSTART", "").replace("KOBOAUTHORNOTESEND", "")

    # 1b2. Convert KOBOALGSTART ... KOBOALGEND regions into numbered kobo-alg figures
    body_part = _rewrite_algorithm_blocks(body_part)

    # 1c. Collapse bloated runs of >=3 `med` tokens inside display equations to `quad`
    def _collapse_med(m: re.Match[str]) -> str:
        return re.sub(r"(?:\bmed\s+){3,}", "quad ", m.group(0))

    body_part = re.sub(r"^\$ [^\n]* \$(?:\s*<[A-Za-z0-9_:\-\.]+>)?$", _collapse_med, body_part, flags=re.MULTILINE)

    # 1d. Rewrite nested subfigures & upright Example blocks
    body_part = _rewrite_nested_subfigures(body_part)
    body_part = _rewrite_example_blocks(body_part)

    # 1e. Format References section with hanging indent, disable noisy DOI underlines, and strip `\YYYY` escapes
    ref_hdr = re.search(r"#heading\(level:\s*1,\s*numbering:\s*none\)\[References\]", body_part)
    if ref_hdr:
        before_ref = body_part[: ref_hdr.end()]
        after_ref = body_part[ref_hdr.end() :]
        after_ref = re.sub(r"\\(\d{4})\b", r"\1", after_ref)
        body_part = (
            before_ref
            + '\n#set par(hanging-indent: 1.6em)\n'
            + '#show link: it => text(fill: rgb("#000000"), it.body)\n'
            + after_ref
        )

    # 2. Identify non-referenceable #block[...]<lbl> labels (theorems, definitions, lemmas, examples, etc.)
    # Step pos by `idx + len("#block[")` so nested #block[...] containers are also inspected.
    combined_for_scan = header_part + body_part
    block_label_map: dict[str, str] = {}
    env_num_re = re.compile(
        r"(?:#strong\[)?(?:Theorem|Lemma|Definition|Proposition|Corollary|Remark|Example|Assumption|Claim|Conjecture)\s+([0-9A-Za-z.\-]+)"
    )

    pos = len(header_part)
    while True:
        idx = combined_for_scan.find("#block[", pos)
        if idx == -1:
            break
        depth = 0
        i = idx + len("#block")
        end_bracket = -1
        while i < len(combined_for_scan):
            ch = combined_for_scan[i]
            if ch == "\\" and i + 1 < len(combined_for_scan):
                i += 2
                continue
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end_bracket = i
                    break
            i += 1
        if end_bracket == -1:
            break
        after = combined_for_scan[end_bracket + 1 : end_bracket + 120]
        m_lbl = re.match(r"\s*<([A-Za-z0-9_:\-\.]+)>", after)
        if m_lbl:
            lbl = m_lbl.group(1)
            block_body = combined_for_scan[idx : end_bracket + 1]
            m_num = env_num_re.search(block_body)
            block_label_map[lbl] = m_num.group(1) if m_num else lbl
        pos = idx + len("#block[")

    # 3. Syntax-aware deduplication of repeated <label> definitions in the body
    #    (never touches <label> inside #link(<...>), strings, or raw spans/blocks).
    body_part, all_defined_labels = _dedup_typst_labels(body_part)

    # 4. Compute referenceable labels (excluding non-referenceable block labels)
    referenceable_labels = all_defined_labels - set(block_label_map.keys())

    # 5. Rewrite/guard surviving #link(<lbl>)[...] calls
    body_part = _rewrite_surviving_links(body_part, block_label_map, referenceable_labels)

    # 6. Replace block references and any dangling @label references (not preceded by word char, avoiding emails)
    # Note: with `supplement: none`, Typst renders `@eq:foo` as bare `1`, so keeping LaTeX's `(@eq:foo)`
    # produces clean `(1)` citations.
    def replace_ref(match: re.Match[str]) -> str:
        prefix = match.group(1)
        lbl = match.group(2)
        if lbl in block_label_map:
            return f"{prefix}{block_label_map[lbl]}"
        if lbl in referenceable_labels:
            return match.group(0)
        # Dangling label dropped by Pandoc (e.g. from unparseable legacy math macro)
        return f"{prefix}[{lbl}]"

    body_part = re.sub(r"(^|[^\w\\])@([A-Za-z0-9_:\-]+)", replace_ref, body_part)
    # Collapse any accidental double-parenthesized equation refs `((@eq:foo))` -> `(@eq:foo)`
    body_part = re.sub(r"\(\((@[A-Za-z0-9_:\-]+)\)\)", r"(\1)", body_part)
    # Keep short multi-equation refs like `(@eq:HJ, @eq:relHJ)` on one line
    body_part = re.sub(r"\((@[A-Za-z0-9_:\-]+),\s+(@[A-Za-z0-9_:\-]+)\)", r"(\1,~\2)", body_part)
    return header_part + body_part


def _sanitize_typst_for_retry(typ_text: str, stderr_text: str) -> str | None:
    """Apply targeted fixes for recoverable Typst errors; return modified source or None."""
    updated = typ_text
    changed = False

    # 1. Missing label errors: `label `<foo>` does not exist in the document`
    for lbl in set(re.findall(r"label `<([^>]+)>` does not exist", stderr_text)):
        new_text = re.sub(rf"(^|[^\w\\])@{re.escape(lbl)}(?![A-Za-z0-9_:\-])", rf"\1[{lbl}]", updated)
        new_text = re.sub(rf"#link\(\s*<{re.escape(lbl)}>\s*\)\[([^\]]*)\]", r"\1", new_text)
        if new_text != updated:
            updated = new_text
            changed = True

    # 2. Duplicate label errors: `label `<foo>` occurs multiple times`
    for lbl in set(re.findall(r"label `<([^>]+)>` occurs multiple times", stderr_text)):
        pat = re.compile(rf"<{re.escape(lbl)}>")
        seen_one = False

        def _keep_first(m: re.Match[str]) -> str:
            nonlocal seen_one
            if not seen_one:
                seen_one = True
                return m.group(0)
            return ""

        new_text = pat.sub(_keep_first, updated)
        if new_text != updated:
            updated = new_text
            changed = True

    # 3. Malformed empty `#link()[...]`
    if "#link()[" in updated:
        new_text = re.sub(r"#link\(\)\[([^\]]*)\]", r"\1", updated)
        if new_text != updated:
            updated = new_text
            changed = True

    # 4. Missing bibliography or malformed `#cite(label("key"))[...]` emitted by Pandoc
    if "the document does not contain a bibliography" in stderr_text or "unexpected argument" in stderr_text:
        new_text = re.sub(r"#cite\(\s*<([A-Za-z0-9_:\-\.]+)>[^)]*\)(?:\[[^\]]*\])?", r"[\1]", updated)
        new_text = re.sub(r'#cite\(\s*label\("([^"]+)"\)[^)]*\)(?:\[[^\]]*\])?', r"[\1]", new_text)
        if new_text != updated:
            updated = new_text
            changed = True

    # 5. `cannot reference text` on a specific @lbl line (e.g. table/section dropped inside block)
    if "cannot reference text" in stderr_text or "cannot reference" in stderr_text:
        lines = updated.splitlines(keepends=True)
        line_changed = False
        for m_loc in re.finditer(r":(\d+):(\d+)\s*\n", stderr_text):
            ln_no = int(m_loc.group(1))
            if 1 <= ln_no <= len(lines):
                orig_ln = lines[ln_no - 1]
                # Replace any @lbl on the reported offending line
                col = int(m_loc.group(2)) - 1
                m_ref = re.search(r"@([A-Za-z0-9_:\-]+)", orig_ln[max(0, col - 2) :])
                if m_ref:
                    target_lbl = m_ref.group(1)
                    updated_all = re.sub(rf"(^|[^\w\\])@{re.escape(target_lbl)}(?![A-Za-z0-9_:\-])", rf"\1[{target_lbl}]", "".join(lines))
                    if updated_all != "".join(lines):
                        lines = updated_all.splitlines(keepends=True)
                        line_changed = True
        if line_changed:
            updated = "".join(lines)
            changed = True

    return updated if changed else None


def evaluate_latex_conversion_quality(
    dropped_tikz: int,
    final_typ: str,
    pandoc_stderr: str,
    output_pdf: pathlib.Path,
) -> ConversionQualityReport:
    """Compute a deterministic 0-10 conversion health score for Option C quality gating."""
    math_warnings = len(PANDOC_MATH_WARN_RE.findall(pandoc_stderr or ""))

    # Prefer extracted PDF text when pdftotext is installed; fall back to final Typst source
    audit_text = ""
    if output_pdf.is_file() and shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", str(output_pdf), "-"], capture_output=True, text=True, timeout=30)
            if proc.returncode == 0:
                audit_text = proc.stdout
        except (OSError, subprocess.SubprocessError):
            audit_text = ""
    if not audit_text:
        audit_text = final_typ

    raw_tex_leaks = len(re.findall(r"\$\$\\begin\{|\\begin\{(?:equation|align|eqnarray|gather)\*?\}", audit_text))
    unresolved_refs = len(
        re.findall(r"\[(?:eq|eqn|sec|subsec|fig|tab|tbl|alg|thm|lem|prop|def):[A-Za-z0-9_:\-\\]+\]", audit_text, re.IGNORECASE)
    )
    broken_cites = len(re.findall(r"\\cite\{|\[@[A-Za-z0-9_:\-]+", audit_text))

    order_ok = True
    abs_pos = audit_text.find("Abstract")
    # Match a genuine Section 1 heading on a single line (horizontal whitespace only, not across \n/\x0c)
    sec1_m = re.search(r"^[ \t]*(?:1|I)\.?[ \t]+[A-Z][A-Za-z]+", audit_text, re.MULTILINE)
    if abs_pos != -1 and sec1_m is not None and abs_pos > sec1_m.start():
        order_ok = False

    score = 10.0
    if dropped_tikz > 0:
        score -= min(5.0, 2.5 + max(0, dropped_tikz - 1) * 1.0)
    score -= min(4.0, math_warnings * 0.6)
    score -= min(4.0, raw_tex_leaks * 0.8)
    score -= min(2.5, unresolved_refs * 0.4)
    score -= min(2.0, broken_cites * 0.5)
    if not order_ok:
        score -= 1.5
    score = max(0.0, round(score, 2))

    return ConversionQualityReport(
        score=score,
        dropped_tikz=dropped_tikz,
        math_warnings=math_warnings,
        raw_tex_leaks=raw_tex_leaks,
        unresolved_refs=unresolved_refs,
        broken_cites=broken_cites,
        order_ok=order_ok,
    )


def compile_tex_with_pandoc(
    prep_tex: pathlib.Path,
    output_pdf: pathlib.Path,
    template_path: pathlib.Path,
    resource_dirs: list[pathlib.Path],
    bib_files: list[pathlib.Path],
    save_md: bool = False,
    dropped_tikz: int = 0,
    quality_out: list[ConversionQualityReport] | None = None,
) -> pathlib.Path | None:
    """Compile a preprocessed LaTeX file via Pandoc + Lua filter -> Typst source -> Typst PDF."""
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    resource_arg = os.pathsep.join(str(d) for d in resource_dirs)
    tmp_typ = prep_tex.parent / "_kobo_compile.typ"
    pandoc_cmd = [
        "pandoc",
        str(prep_tex),
        "-f",
        "latex",
        "-s",
        "-t",
        "typst",
        "--number-sections",
        f"--include-in-header={template_path}",
        f"--resource-path={resource_arg}",
        "-o",
        str(tmp_typ),
    ]
    if LUA_FILTER_PATH.is_file():
        pandoc_cmd.append(f"--lua-filter={LUA_FILTER_PATH}")
    if bib_files:
        for bib in bib_files:
            pandoc_cmd.append(f"--bibliography={bib}")
        pandoc_cmd.extend(["--citeproc", "-M", "reference-section-title=References"])

    pandoc_stderr = ""
    final_typ_text = ""
    try:
        # If a local .sty file redefines \maketitle (e.g. iclr2022_conference.sty emitting
        # "maketitle thanks aketitle") or triggers a Pandoc macro-expansion loop (e.g. PRIMEarxiv.sty),
        # run Pandoc from a clean empty temp cwd so sibling .sty files are not auto-loaded.
        has_sty_maketitle = any(
            "\\def\\maketitle" in p.read_text(encoding="utf-8", errors="ignore")
            for p in prep_tex.parent.glob("*.sty")
        )
        if has_sty_maketitle:
            with tempfile.TemporaryDirectory(prefix="kobo-pandoc-nosty-") as clean_cwd:
                res = subprocess.run(pandoc_cmd, cwd=clean_cwd, capture_output=True, text=True)
                pandoc_stderr = res.stderr or ""
        else:
            res = subprocess.run(pandoc_cmd, cwd=str(prep_tex.parent), capture_output=True, text=True)
            pandoc_stderr = res.stderr or ""
            if res.returncode != 0 and "Loop encountered in expanding macro" in _format_subprocess_error(res):
                with tempfile.TemporaryDirectory(prefix="kobo-pandoc-nosty-") as clean_cwd:
                    res = subprocess.run(pandoc_cmd, cwd=clean_cwd, capture_output=True, text=True)
                    pandoc_stderr = res.stderr or ""
        if res.returncode != 0:
            raise ConversionError(f"Failed converting LaTeX '{prep_tex.name}':\n{_format_subprocess_error(res)}")

        # Clean up Pandoc LaTeX->Typst edge cases:
        typ_text = tmp_typ.read_text(encoding="utf-8", errors="ignore")
        typ_text = re.sub(r"^(=+)\s+\u200b+", r"\1 ", typ_text, flags=re.MULTILINE)
        typ_text = re.sub(r"~(@[A-Za-z0-9_:\-]+)", r" \1", typ_text)
        typ_text = re.sub(
            r"\b(Table|Tables|Figure|Figures|Fig\.|Figs\.|Section|Sections|Subsection|Subsections|Subsubsection|subsection|section|Algorithm|Algorithms|Alg\.|Algs\.)\s+(@[A-Za-z0-9_:\-]+)",
            r"\2",
            typ_text,
        )
        # Avoid `Appendix Section 7.` when Pandoc renders `@sec:...` with `Section` supplement
        typ_text = re.sub(r"\bAppendix\s+(@(?:sec|subsec|app)[A-Za-z0-9_:\-]*)", r"Appendix (\1)", typ_text)
        typ_text = re.sub(r"Appendix\s+\((@[A-Za-z0-9_:\-]+)\)", r"\1", typ_text)
        typ_text = re.sub(r"(\s)\\(\])", r"\1\2", typ_text)
        typ_text = _postprocess_typst_refs(typ_text)
        final_typ_text = typ_text
        tmp_typ.write_text(typ_text, encoding="utf-8")

        typst_cmd = [
            "typst",
            "compile",
            "--root",
            str(prep_tex.parent.resolve()),
            str(tmp_typ),
            str(output_pdf),
        ]
        # If any referenced resource lives outside prep_tex.parent (e.g. converted EPS temp dir),
        # widen --root to '/' so Typst can read those generated PDFs cleanly.
        if any(not _is_within_directory(prep_tex.parent, d) for d in resource_dirs):
            typst_cmd[3] = "/"
        typ_res = subprocess.run(typst_cmd, cwd=str(prep_tex.parent), capture_output=True, text=True)
        # Allow up to 3 targeted sanitize-and-retry passes for recoverable Typst errors
        # (e.g., multiple distinct `cannot reference text` lines or `#cite` without `.bib`).
        for _ in range(3):
            if typ_res.returncode == 0:
                break
            retried = _sanitize_typst_for_retry(final_typ_text, _format_subprocess_error(typ_res))
            if retried is None:
                break
            final_typ_text = retried
            tmp_typ.write_text(retried, encoding="utf-8")
            typ_res = subprocess.run(typst_cmd, cwd=str(prep_tex.parent), capture_output=True, text=True)
        if typ_res.returncode != 0:
            raise ConversionError(f"Typst compilation failed for '{prep_tex.name}':\n{_format_subprocess_error(typ_res)}")
    finally:
        if tmp_typ.exists():
            try:
                tmp_typ.unlink()
            except OSError:
                pass

    if quality_out is not None:
        quality_out.append(
            evaluate_latex_conversion_quality(
                dropped_tikz=dropped_tikz,
                final_typ=final_typ_text,
                pandoc_stderr=pandoc_stderr,
                output_pdf=output_pdf,
            )
        )

    if save_md:
        out_md = output_pdf.with_suffix(".md")
        md_cmd = [
            "pandoc",
            str(prep_tex),
            "-f",
            "latex",
            "-t",
            "markdown+tex_math_dollars",
            "--wrap=none",
            "--resource-path",
            resource_arg,
            "-o",
            str(out_md),
        ]
        if LUA_FILTER_PATH.is_file():
            md_cmd.append(f"--lua-filter={LUA_FILTER_PATH}")
        if bib_files:
            for bib in bib_files:
                md_cmd.append(f"--bibliography={bib}")
            md_cmd.append("--citeproc")
        md_res = subprocess.run(md_cmd, cwd=str(prep_tex.parent), capture_output=True, text=True)
        if md_res.returncode != 0:
            raise ConversionError(f"PDF succeeded, but Markdown export failed:\n{_format_subprocess_error(md_res)}")
        return out_md

    return None


def build_k2pdfopt_cmd(input_pdf: pathlib.Path, output_pdf: pathlib.Path, preset: str) -> list[str]:
    """Build exact k2pdfopt command line for Kobo Libra B&W (1264x1680 px, 300 dpi)."""
    common = ["k2pdfopt", "-ui-", "-x", "-w", "1264", "-h", "1680", "-dpi", "300"]
    if preset == "reflow":
        return common + [
            "-col", "2", "-wrap+", "-hy-", "-c-", "-g", "0.8", "-bp", "-m", "0.12", "-om", "0.15",
            "-o", str(output_pdf), str(input_pdf),
        ]
    if preset == "native-2col":
        return common + [
            "-col", "2", "-n", "-wrap-", "-bp", "-om", "0.15",
            "-o", str(output_pdf), str(input_pdf),
        ]
    if preset == "landscape":
        return common + [
            "-ls", "-n", "-wrap-", "-col", "1", "-bp", "-om", "0.15",
            "-o", str(output_pdf), str(input_pdf),
        ]
    raise ConversionError(f"Unknown k2pdfopt preset: {preset}")


def run_k2pdfopt(input_pdf: pathlib.Path, output_pdf: pathlib.Path, preset: str) -> None:
    """Reflow/optimize a PDF locally via k2pdfopt (optional external tool)."""
    ensure_local_bin_on_path()
    k2_bin = shutil.which("k2pdfopt")
    if not k2_bin:
        raise ConversionError(K2PDFOPT_HELP_MSG)

    if output_pdf.resolve() == input_pdf.resolve():
        raise ConversionError(f"Refusing to overwrite input PDF: {input_pdf}")

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_k2pdfopt_cmd(input_pdf, output_pdf, preset)
    cmd[0] = k2_bin

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not output_pdf.is_file():
        raise ConversionError(f"k2pdfopt failed on '{input_pdf}':\n{_format_subprocess_error(res)}")


def run_pdf_optimization(
    input_pdf: pathlib.Path,
    output_pdf: pathlib.Path,
    preset: str,
    engine: str = "auto",
) -> str:
    """Optimize a PDF for Kobo Libra B&W using the built-in vector engine or optional k2pdfopt.

    Returns the name of the engine actually used ('vector' or 'k2pdfopt').
    """
    ensure_local_bin_on_path()
    if engine == "k2pdfopt":
        run_k2pdfopt(input_pdf, output_pdf, preset)
        return "k2pdfopt"

    if engine == "vector" or preset in ("native-2col", "landscape"):
        try:
            pdf_cropper.convert_pdf_vector(input_pdf, output_pdf, preset=preset)
        except Exception as exc:
            raise ConversionError(f"Built-in vector PDF conversion failed on '{input_pdf}':\n{exc}") from exc
        return "vector"

    # engine == "auto" and preset == "reflow": use k2pdfopt if installed, else built-in vector engine
    if shutil.which("k2pdfopt"):
        run_k2pdfopt(input_pdf, output_pdf, preset)
        return "k2pdfopt"

    try:
        pdf_cropper.convert_pdf_vector(input_pdf, output_pdf, preset=preset)
    except Exception as exc:
        raise ConversionError(f"Built-in vector PDF conversion failed on '{input_pdf}':\n{exc}") from exc
    return "vector"


def download_url(url: str, dest: pathlib.Path, timeout: int = 60) -> pathlib.Path:
    """Download a URL with a polite User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            dest.write_bytes(resp.read())
    except urllib.error.HTTPError as exc:
        raise ConversionError(f"HTTP {exc.code} downloading {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ConversionError(f"Network error downloading {url}: {exc.reason}") from exc
    return dest


def convert_tex_directory(
    work_dir: pathlib.Path,
    output_pdf: pathlib.Path,
    template_path: pathlib.Path,
    save_md: bool,
    root_tex_override: pathlib.Path | None = None,
    quality_out: list[ConversionQualityReport] | None = None,
) -> pathlib.Path | None:
    """Locate root .tex (unless given), preprocess images/bib, and compile via Pandoc + Typst."""
    root_tex = root_tex_override if root_tex_override is not None else find_root_tex(work_dir)
    stats: dict[str, int] = {}
    prep_tex, resource_dirs, bib_files = prepare_tex_for_pandoc(root_tex, work_dir, stats=stats)
    try:
        return compile_tex_with_pandoc(
            prep_tex,
            output_pdf,
            template_path,
            resource_dirs,
            bib_files,
            save_md=save_md,
            dropped_tikz=stats.get("dropped_tikz", 0),
            quality_out=quality_out,
        )
    finally:
        if prep_tex.exists():
            try:
                prep_tex.unlink()
            except OSError:
                pass


def convert_arxiv(
    arxiv_id: str,
    output_pdf: pathlib.Path,
    template_path: pathlib.Path,
    preset: str,
    save_md: bool,
    no_fallback: bool,
    engine: str = "auto",
    min_quality: float = DEFAULT_MIN_QUALITY,
) -> None:
    """Fetch arXiv e-print source, compile via Pandoc + Typst, and fall back to PDF optimization if needed."""
    eprint_url = f"https://arxiv.org/e-print/{arxiv_id}"
    pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
    fallback_label = "k2pdfopt" if (engine == "k2pdfopt" or (engine == "auto" and preset == "reflow" and shutil.which("k2pdfopt"))) else "built-in vector engine"

    with tempfile.TemporaryDirectory(prefix="kobo-arxiv-") as tmp_raw:
        tmp_dir = pathlib.Path(tmp_raw)
        eprint_file = tmp_dir / "eprint_payload"
        download_url(eprint_url, eprint_file)

        extract_dir = tmp_dir / "src"
        payload_kind, payload_path = extract_archive_or_eprint(eprint_file, extract_dir)

        if payload_kind == "pdf":
            if no_fallback:
                raise ConversionError(
                    f"arXiv {arxiv_id} is a PDF-only submission (no LaTeX source available), and --no-fallback was set."
                )
            print(
                f"[notice] arXiv {arxiv_id} is PDF-only; falling back to {fallback_label} ({preset})...",
                file=sys.stderr,
            )
            run_pdf_optimization(payload_path, output_pdf, preset, engine=engine)
            return

        quality_reports: list[ConversionQualityReport] = []
        try:
            convert_tex_directory(
                extract_dir,
                output_pdf,
                template_path,
                save_md=save_md,
                quality_out=quality_reports,
            )
        except ConversionError as exc:
            if no_fallback:
                raise
            first_line = str(exc).splitlines()[0]
            print(
                f"[notice] arXiv {arxiv_id} LaTeX compilation failed ({first_line}); "
                f"falling back to arXiv PDF + {fallback_label} ({preset})...",
                file=sys.stderr,
            )
            pdf_file = tmp_dir / "paper.pdf"
            download_url(pdf_url, pdf_file)
            run_pdf_optimization(pdf_file, output_pdf, preset, engine=engine)
            return

        if quality_reports:
            qr = quality_reports[-1]
            if qr.needs_fallback(min_quality):
                if no_fallback:
                    print(
                        f"[warning] arXiv {arxiv_id}: {qr.summary()} (threshold {min_quality:.1f}); "
                        "--no-fallback set, keeping Typst PDF.",
                        file=sys.stderr,
                    )
                else:
                    print(
                        f"[notice] arXiv {arxiv_id} LaTeX conversion scored {qr.summary()} "
                        f"(threshold {min_quality:.1f}); falling back to arXiv PDF + {fallback_label} ({preset})...",
                        file=sys.stderr,
                    )
                    pdf_file = tmp_dir / "paper.pdf"
                    download_url(pdf_url, pdf_file)
                    run_pdf_optimization(pdf_file, output_pdf, preset, engine=engine)


def convert_one(
    raw_arg: str,
    template_path: pathlib.Path,
    preset: str,
    out_dir: pathlib.Path | None,
    save_md: bool,
    no_fallback: bool,
    engine: str = "auto",
    min_quality: float = DEFAULT_MIN_QUALITY,
) -> pathlib.Path:
    """Convert a single input argument and return the generated PDF path."""
    kind, src_path, arxiv_info = classify_input(raw_arg)
    output_pdf = compute_output_pdf(kind, src_path, arxiv_info, out_dir)

    if kind == "markdown":
        assert src_path is not None
        compile_markdown_with_pandoc(src_path, output_pdf, template_path)
        return output_pdf

    if kind == "pdf":
        assert src_path is not None
        run_pdf_optimization(src_path, output_pdf, preset, engine=engine)
        return output_pdf

    if kind == "tex":
        assert src_path is not None
        # Stage EPS conversions inside a temp dir while keeping relative links intact
        with tempfile.TemporaryDirectory(prefix="kobo-tex-") as tmp_raw:
            tmp_dir = pathlib.Path(tmp_raw)
            eps_cache: dict[pathlib.Path, pathlib.Path] = {}
            stats: dict[str, int] = {}
            quality_reports: list[ConversionQualityReport] = []
            prep_tex, resource_dirs, bib_files = prepare_tex_for_pandoc(
                src_path, tmp_dir, converted_eps_cache=eps_cache, stats=stats
            )
            try:
                compile_tex_with_pandoc(
                    prep_tex,
                    output_pdf,
                    template_path,
                    resource_dirs,
                    bib_files,
                    save_md=save_md,
                    dropped_tikz=stats.get("dropped_tikz", 0),
                    quality_out=quality_reports,
                )
            finally:
                if prep_tex.exists():
                    try:
                        prep_tex.unlink()
                    except OSError:
                        pass
            if quality_reports and quality_reports[-1].needs_fallback(min_quality):
                print(
                    f"[warning] {src_path.name}: {quality_reports[-1].summary()}. "
                    "Consider converting the compiled journal PDF directly for complete diagrams/equations.",
                    file=sys.stderr,
                )
        return output_pdf

    if kind == "archive":
        assert src_path is not None
        with tempfile.TemporaryDirectory(prefix="kobo-arch-") as tmp_raw:
            extract_dir = pathlib.Path(tmp_raw) / "src"
            payload_kind, payload_path = extract_archive_or_eprint(src_path, extract_dir)
            if payload_kind == "pdf":
                run_pdf_optimization(payload_path, output_pdf, preset, engine=engine)
            else:
                quality_reports: list[ConversionQualityReport] = []
                convert_tex_directory(
                    extract_dir,
                    output_pdf,
                    template_path,
                    save_md=save_md,
                    quality_out=quality_reports,
                )
                if quality_reports and quality_reports[-1].needs_fallback(min_quality):
                    print(
                        f"[warning] {src_path.name}: {quality_reports[-1].summary()}. "
                        "Consider converting the compiled journal PDF directly for complete diagrams/equations.",
                        file=sys.stderr,
                    )
        return output_pdf

    if kind == "arxiv":
        assert arxiv_info is not None
        arxiv_id, _ = arxiv_info
        convert_arxiv(
            arxiv_id,
            output_pdf,
            template_path,
            preset=preset,
            save_md=save_md,
            no_fallback=no_fallback,
            engine=engine,
            min_quality=min_quality,
        )
        return output_pdf

    raise ConversionError(f"Unsupported input: {raw_arg}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paper_converter.py",
        description="Convert Markdown, LaTeX/arXiv, or PDF journal papers into Kobo Libra B&W PDFs.",
    )
    parser.add_argument(
        "--template",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parent.parent / "kobo-libra.typ",
        help="Path to kobo-libra.typ template",
    )
    parser.add_argument(
        "--preset",
        choices=("reflow", "native-2col", "landscape"),
        default="reflow",
        help="Layout preset for PDF inputs (default: reflow)",
    )
    parser.add_argument(
        "--engine",
        choices=("auto", "vector", "k2pdfopt"),
        default="auto",
        help="PDF conversion engine: auto (default), vector (built-in native vector), or k2pdfopt",
    )
    parser.add_argument(
        "-o",
        "--out-dir",
        type=pathlib.Path,
        default=None,
        help="Output directory for generated PDFs",
    )
    parser.add_argument(
        "--save-md",
        action="store_true",
        help="Also export Markdown (<name>-kobo.md) for .tex / arXiv conversions",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Disable automatic fallback to arXiv PDF + k2pdfopt if .tex source is missing or fails",
    )
    parser.add_argument(
        "--min-quality",
        type=float,
        default=DEFAULT_MIN_QUALITY,
        help="Minimum LaTeX->Typst quality score 0-10 before warning/arXiv PDF fallback (default: 8.0; 0 disables)",
    )
    parser.add_argument(
        "--print-outputs",
        action="store_true",
        help="Print generated PDF paths (one per line) to stdout on success",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Input files (.md, .pdf, .tex/.ltx, .tar.gz/.tgz/.zip) or arXiv IDs/URLs",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_local_bin_on_path()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    template_path = args.template.resolve()
    if not args.inputs:
        print("\n=== Kobo PDF Conversion Failed ===", file=sys.stderr)
        print("No input files or arXiv IDs/URLs were provided.", file=sys.stderr)
        print("Usage: convert-to-kobo [--preset ...] [--out-dir ...] [--save-md] <input...>\n", file=sys.stderr)
        return 1

    if not template_path.is_file():
        print("\n=== Kobo PDF Conversion Failed ===", file=sys.stderr)
        print(f"Template file not found: {template_path}\n", file=sys.stderr)
        return 1

    # Require pandoc/typst upfront only if any input isn't a standalone PDF
    errors: list[str] = []
    converted: list[pathlib.Path] = []
    for raw in args.inputs:
        if not raw.strip():
            continue
        try:
            kind, _, _ = classify_input(raw)
            if kind in ("markdown", "tex", "archive", "arxiv"):
                if not shutil.which("pandoc"):
                    raise ConversionError("pandoc was not found on PATH. Run ./install-linux.sh to install Pandoc 3.14+.")
                if not shutil.which("typst"):
                    raise ConversionError("typst was not found on PATH. Run ./install-linux.sh to install Typst 0.15+.")
            out_pdf = convert_one(
                raw,
                template_path=template_path,
                preset=args.preset,
                out_dir=args.out_dir,
                save_md=args.save_md,
                no_fallback=args.no_fallback,
                engine=args.engine,
                min_quality=args.min_quality,
            )
            converted.append(out_pdf)
        except ConversionError as exc:
            errors.append(str(exc))
        except Exception as exc:
            errors.append(f"Unexpected error converting '{raw}': {exc}")

    if errors:
        print("\n=== Kobo PDF Conversion Failed ===", file=sys.stderr)
        for msg in errors:
            print(msg, file=sys.stderr)
        print("", file=sys.stderr)
        return 1

    if not converted:
        print("\n=== Kobo PDF Conversion Failed ===", file=sys.stderr)
        print("No valid inputs were provided.\n", file=sys.stderr)
        return 1

    if args.print_outputs:
        for out_pdf in converted:
            print(str(out_pdf))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
