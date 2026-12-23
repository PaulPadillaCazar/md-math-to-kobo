# Antigravity Context Hydration — `md-math-to-kobo`

> **Purpose:** Read this file first in any new Antigravity session when debugging, extending, or upgrading this project. It captures the exact architecture, toolchain versions, non-obvious Pandoc/Typst invariants, past bug fixes, and verification procedures so you do not have to rediscover them.

---

## 1. Project Identity & Environment

- **Workspace:** `<repo-root>` (the root directory of this cloned repository)
- **Supported Platforms:**
  - **Linux (KDE Plasma 6 / Dolphin & CLI):** Bash (`convert-to-kobo.sh`, `install-linux.sh`, `run-diagnostics.sh`) + `python3` for PDF `/MediaBox` audit + `notify-send` / `kdialog` (`zenity` fallback) for `--gui` feedback.
  - **Windows 11:** Windows PowerShell 5.1 (`powershell.exe`, not `pwsh`; avoid `&&`/`||` command chaining and POSIX utilities/flags).
- **Verified Toolchain:**
  - `pandoc 3.14` (Linux: `~/.local/bin/pandoc` installed by `./install-linux.sh`; Windows: `C:\Program Files\Pandoc\pandoc.exe` via `winget` ID `JohnMacFarlane.Pandoc`)
  - `typst 0.15.1` (Linux: `~/.local/bin/typst` installed by `./install-linux.sh`; Windows: via `winget` ID `Typst.Typst`)
- **Primary User Workflow:** Converting math-dense Obsidian Markdown study notes (e.g., control theory / biomolecular systems chapters with LaTeX math, multi-column tables, blockquotes, and Python code) into PDFs tailored for a **7-inch monochrome Kobo Libra B&W e-reader** via **KDE Dolphin right-click → Convert to Kobo PDF**, `convert-to-kobo` CLI, or Windows File Explorer **Send to → Convert to Kobo PDF**.
- **Output Location & Naming Invariant:**
  - `.md`/`.markdown`/`.mdown`/`.mkd` → `<sourceDir>/<baseName>.pdf` (unchanged for backward compatibility).
  - `.pdf`, `.tex`/`.ltx`, archives (`.tar.gz`/`.tgz`/`.tar`/`.zip`/`.gz`) → `<sourceDir>/<baseName>-kobo.pdf` (or `--out-dir`) so original journal PDFs are never overwritten.
  - arXiv ID/URL → `<cwd>/<sanitized-id>-kobo.pdf` (or `--out-dir`).
  - Opt-in `--save-md` writes `<baseName>-kobo.md` alongside `<baseName>-kobo.pdf`.

---

## 2. File Map

| File | Role |
| :--- | :--- |
| `.gitignore` | Ignores generated PDFs (keeping `sample-test.pdf` as a smoke-test artifact), temporary `.tmp.typ`/`debug.typ` dumps, and PNGs. |
| `kobo-libra.typ` | Typst header passed via `--include-in-header`. Overrides Pandoc's `conf(...)` and sets Kobo geometry (`107.0mm × 142.2mm`, `5.5mm` margins), monochrome `#000000` on `#ffffff` styling, auto-scaling display math, multi-page breakable tables, and wrapped monochrome code blocks. |
| `lib/kobo_latex.lua` | Built-in Pandoc 3.x Lua filter rewriting internal cross-ref `#link(<lbl>)[\[lbl\]]` nodes to native `@lbl` (never double-wrapping `eq:` parens), formatting `keywords`/`IEEEkeywords` divs, and dropping harmless residual LaTeX layout commands. |
| `lib/paper_converter.py` | Cross-platform Python 3 stdlib engine supporting Markdown, `.tex`/`.ltx`, `.tar.gz`/`.tgz`/`.tar`/`.zip`/`.gz` archives, arXiv IDs/URLs (with quality-gated PDF fallback), declarative `texmath` package shims, Lua filter integration, Ghostscript `.eps`→`.pdf` conversion, `.bbl` inlining (incl. `natbib` label shortening), recursive `\input`/`\include` inlining, `\includegraphics` extension resolution & width clamping, optional `--save-md`, `--min-quality` health scoring, and PDF engine routing (`auto` / `vector` / `k2pdfopt`). |
| `lib/pdf_cropper.py` | Built-in zero-`k2pdfopt` native vector PDF column-cropper/slicer using `pdftoppm` (120 DPI layout analysis), Pillow (ink/gutter detection & whitespace-aligned vertical slicing), and Typst `0.15+` (`#box(clip: true)[#place(...)[#image("source.pdf", page: N)]]`). Includes Ghostscript PDF normalization and 300-DPI PNG fallbacks for malformed PDFs. |
| `convert-to-kobo.sh` | Linux Bash wrapper. Resolves real script dir via `readlink -f`, prepends `~/.local/bin` to `PATH`, delegates to `lib/paper_converter.py`, exits silently (`0`) in CLI mode, or emits `notify-send` / `kdialog` (`zenity` fallback) feedback in `--gui` mode. |
| `install-linux.sh` | Linux user-local installer/uninstaller. Downloads Pandoc `3.14` and Typst `0.15.1` (`x86_64`/`aarch64`) into `~/.local/bin`, creates `~/.local/bin/convert-to-kobo` symlink, installs both Dolphin Service Menus (`convert-to-kobo.desktop` and `convert-to-kobo-pdf.desktop`), and prints manual setup instructions if `k2pdfopt` is missing. |
| `run-diagnostics.sh` | Linux automated regression & diagnostic suite (tool versions, executable files, CLI symlink, both Dolphin Service Menus, Python unit tests, math-symbol matrix, `sample-test.md`, `tests/chapter1-benchmark.md`, `tests/sample-paper.tex`, optional extra files, exact `107.0mm × 142.2mm` `/MediaBox` audit via `python3`, 0 warnings check, missing-file error path, optional `k2pdfopt` check). |
| `convert-to-kobo.ps1` | Windows multi-file converter. Refreshes Machine+User `PATH` from registry, sets UTF-8 console encoding, `Push-Location`s to each source file's folder, invokes `pandoc "<in>.md" -o "<out>.pdf" --pdf-engine=typst --include-in-header="<abs>\kobo-libra.typ"`, exits silently (`0`) on success, or formats clean Pandoc/Typst errors and pauses (`Read-Host`) on failure (`1`). |
| `convert-to-kobo.bat` | Thin Windows `cmd.exe` wrapper (`chcp 65001 >nul` + `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0convert-to-kobo.ps1" %*`) targeted by the Windows `SendTo` shortcut. |
| `install-sendto-shortcut.ps1` | Portable Windows installer/uninstaller creating `%APPDATA%\Microsoft\Windows\SendTo\<ShortcutName>.lnk` pointing to `convert-to-kobo.bat` via `$PSScriptRoot`. |
| `run-diagnostics.ps1` | Windows 8-check automated regression & diagnostic suite (tool versions, files, `SendTo` `.lnk` target, math-symbol matrix, `sample-test.md`, `tests/chapter1-benchmark.md`, optional `-ExtraFiles`, exact `107.0mm × 142.2mm` PDF `/MediaBox` audit on every page, 0 warnings check, missing-file error path). |
| `sample-test.md` | Minimal smoke-test fixture (headings, prose, `$E = mc^2$`, aligned math, integrals, matrix, Greek, 4-col table, long code line with unbroken URL). |
| `tests/chapter1-benchmark.md` | Real-world 50-page stress-test fixture (wide equations, dual 4×4 matrices, 6-column tables both standalone and inside blockquotes, Python code blocks, Unicode superscripts). |
| `tests/sample-paper.tex` | Academic LaTeX fixture (`twocolumn`, custom macros, theorems/lemmas, wide 4×4 Hankel matrix, table, bibliography). |
| `tests/test_paper_converter.py` | Python `unittest` suite for arXiv parsing, output naming, safe archive extraction, EPS→PDF conversion, `.bbl` inlining, `k2pdfopt` preset flags, arXiv fallback, and end-to-end `sample-paper.tex` conversion. |
| `README.md` | User-facing project documentation, Quick Start (Linux & Windows), CLI help reference, and troubleshooting. |
| `~/.local/bin/convert-to-kobo` | Linux CLI symlink targeting `<repo-root>/convert-to-kobo.sh`. |
| `~/.local/share/kio/servicemenus/convert-to-kobo.desktop` | KDE Plasma 6 Dolphin Service Menu (`chmod 755`) for `.md`, `.tex`, `.tar.gz`, `.tgz`, `.zip`. |
| `~/.local/share/kio/servicemenus/convert-to-kobo-pdf.desktop` | KDE Plasma 6 Dolphin PDF submenu (`chmod 755`) offering all 3 `k2pdfopt` presets. |
| `%APPDATA%\Microsoft\Windows\SendTo\Convert to Kobo PDF.lnk` | Windows SendTo shortcut targeting `<repo-root>\convert-to-kobo.bat`. |

---

## 3. Critical Architectural Invariants & Past Bugs (Do NOT Regress)

### Invariant A: `kobo-libra.typ` MUST override Pandoc's `conf(...)`
- In Pandoc's built-in Typst template (`pandoc -D typst`), `$header-includes$` is inserted **after** `$template.typst()$` defines `#let conf(...)` and **before** `#show: doc => conf(..., doc)` is invoked.
- If `kobo-libra.typ` only contained top-level `#set page(...)` / `#set text(...)`, Pandoc's `conf(...)` would immediately overwrite them back to US-Letter (`8.5in × 11in`, `1.25in` margins, `11pt`).
- Furthermore, Pandoc's default `conf(...)` unconditionally emits `block(below: 1em, width: 100%)[...]` even when no YAML frontmatter exists; putting `set page(...)` inside `doc` *after* that block triggers a blank US-Letter Page 1!
- **Solution in place:** `kobo-libra.typ` redefines `#let conf(..., ..rest, doc)` directly, applies `_kobo-apply-styles` first, and only renders a header block when `title`, `authors`, `date`, or `abstract` is non-empty.
- **If Pandoc is upgraded in the future:** Run `pandoc -D typst` and verify `$header-includes$` still sits between `$template.typst()$` and `#show: doc => conf(...)`.

### Invariant B: Pandoc ↔ Typst 0.15+ Math Symbol Compatibility
- **Past Bug:** Pandoc 3.9 emitted legacy Typst symbol names (`sect`, `minus.circle`, `times.circle`, `dot.circle`) that Typst 0.15 (Codex v0.3.0) removed in favor of `inter`, `minus.o`, `times.o`, `dot.o`. This caused `error: unknown variable: sect` on `\cap`.
- **Solution in place:** Upgraded Pandoc to **3.14** and added the `Math symbol & wide-equation matrix` check in `run-diagnostics.ps1`.
- **If a future Typst upgrade breaks a symbol again:** Run `.\run-diagnostics.ps1` first; either upgrade Pandoc (`winget upgrade --exact --id JohnMacFarlane.Pandoc`) or, if upstream Pandoc hasn't caught up yet, add a targeted `#let` compatibility alias in `kobo-libra.typ` or a Pandoc Lua filter.

### Invariant C: Wide Display Equations Auto-Scale on Narrow `96mm` Width
- **Past Bug:** On `chapter1-benchmark.md` (pages 14 and 16), wide display equations (e.g., dual 4×4 Hankel/Stieltjes matrices and 3-step derivation chains) clipped off both left and right page margins.
- **Solution in place:** `show math.equation.where(block: true): it => layout(bounds => ...)` measures `it`; when `sz.width > bounds.width`, it wraps `it` in `scale(x: ratio, y: ratio, reflow: true, it)` (with `breakable: false`); when `sz.width <= bounds.width`, it keeps `10pt` native size and `breakable: true`.

### Invariant D: Multi-Page Tables Inside Pandoc `#figure(..., kind: table)`
- **Past Bug:** Pandoc wraps every Markdown table in `#figure(align(center)[#table(..., table.header(...))], kind: table)`. Typst `figure` defaults to `breakable: false`, causing the 6-row Model Fidelity table in `chapter1-benchmark.md` to crush its bottom rows on top of one another at the bottom of a single page.
- **Solution in place:** `show figure.where(kind: table): set block(breakable: true)` + `set table.cell(breakable: false)` + compact `7.8pt` font and `(x: 2.8pt, y: 3pt)` inset. Tables now break cleanly between rows across pages and automatically repeat their header row (`table.header(...)`).

### Invariant E: Zero Font Warnings & Clean Monochrome E-Ink
- Only reference fonts bundled inside Typst 0.15+ across all platforms (`New Computer Modern`, `New Computer Modern Math`, `Libertinus Serif`, `DejaVu Sans Mono`, verified via `typst fonts --ignore-system-fonts`). Do **not** include OS-specific fonts (such as `Georgia`, `Cambria Math`, `Consolas`, `Courier New`, or `STIX Two Text`) in font fallback tuples, because Typst 0.15 emits `warning: unknown font family` for every missing name on systems that lack them.
- Keep `set raw(theme: none)` and `#000000` / `#ffffff` everywhere so B&W E-Ink displays render crisp black ink without low-contrast gray dithering.

### Invariant F: Linux Symlink, GUI PATH & Dolphin Service Menu Gotchas
- `convert-to-kobo.sh` is invoked via the `~/.local/bin/convert-to-kobo` symlink, so it **must** resolve `SCRIPT_DIR` via `readlink -f "${BASH_SOURCE[0]}"` (never `dirname "$0"`), or `kobo-libra.typ` will not be found.
- KDE Dolphin Service Menu launches often do not source `.bashrc`/`.zshrc`, so `convert-to-kobo.sh` and `run-diagnostics.sh` explicitly prepend `~/.local/bin` to `PATH`.
- Keep GUI feedback (`notify-send` / `kdialog`) strictly behind `--gui` (used in `convert-to-kobo.desktop` `Exec=... --gui %F`) so CLI and diagnostic runs remain scriptable and quiet on exit `0`.
- Keep `chmod 755` on `~/.local/share/kio/servicemenus/convert-to-kobo.desktop` so KDE KIO treats the desktop entry as executable/trusted.

### Invariant H: arXiv / LaTeX Preprocessing & Offline `k2pdfopt` Presets
- Never overwrite an input `.pdf`; write `<stem>-kobo.pdf` for PDF/TeX/arXiv inputs while keeping `.md` → `<stem>.pdf`.
- Always extract archives safely (`tarfile.extractall(..., filter="data")` and prefix-checked `zipfile` extraction) and handle single gzipped `.tex` payloads plus PDF-only arXiv submissions.
- Convert `.eps`/`.ps` figures to cropped vector `.pdf` via Ghostscript (`gs -dSAFER -dEPSCrop`), since Typst `0.15.1` embeds vector `.pdf` images natively.
- Always clamp oversized explicit `\includegraphics` widths (`> 96.0mm`) to `\linewidth`.
- **LaTeX→Typst Consistency Pipeline (`lib/paper_converter.py` + `kobo-libra.typ`):**
  - **Strip comments early** (`_strip_tex_comments_multiline`, preserving escaped `\%`) so commented-out equations or `\bibliography` lines are never rewritten or wrapped.
  - **Hoist section & caption labels** (`_hoist_section_labels`, `_hoist_caption_labels`): moves `\label{...}` out of `\section{\label{col} Title}` and `\caption{...\label{fig:x}}`, and strips stray `\u200b` prefixes on Typst headings.
  - **Two-column float normalization (`table*`→`table`, `figure*`→`figure`):** Pandoc 3.14 silently drops both `\caption` and `\label` on `\begin{table*}`; normalizing `table*`/`figure*` to `table`/`figure` restores all captions and table cross-refs across IEEE, ML, and RevTeX papers.
  - **Cross-ref normalization + Lua filter (`lib/kobo_latex.lua`):** `_normalize_latex_crossrefs` converts `\eqref{x}` → `(\ref{x})`, `\cref`/`\Cref` (with prefix map + multi-key formatting), and `\autoref`. `kobo_latex.lua` always emits bare `@lbl` (never `(@lbl)`) for internal `#link(<lbl>)[\[lbl\]]` nodes so `(\ref{eq:x})` never becomes `((1))`, plus belt-and-suspenders `((@lbl))` → `(@lbl)` collapse.
  - **Declarative `texmath` compatibility layer (`_normalize_texmath_packages`):** runs across **both preamble and body** (handles `\newcommand{\lowtilde}[1]{\accentset{\sim}{#1}}`). Covers `accents` (`\accentset`, `\underaccent`), `mathtools` (`\coloneqq`, `dcases`, `\prescript`), `bbm`/`dsfont`, `bm`, `braket`/`physics` (`\bra`, `\ket`, `\ketbra`, `\dyad`, `\braket`, `\dv`, `\pdv`, `\abs`, `\norm`), `nicefrac`/`sfrac`, `cancel`, `siunitx`, `\vphantom`/`\hphantom`/`\phantom`, `\resizebox`/`\scalebox`, `\mbox` around `\includegraphics`, `wrapfigure`→`figure`, `subequations`/`widetext`/`ruledtabular`, `\thickhline`/`\hdashline`/`\cdashline`, `\renewcommand\Authands`, `\iclrfinalcopy`, `\begin{aligned}[t]`, `\rule` struts in math, LyX `\text{\ensuremath{...}}`, brace-less `\hat\mathbf{x}`, `\iftoggle` in `\includegraphics`, and stacked negative `\!` math kerns (e.g., `\!\!\!\!\!\mod\!2`).
  - **Algorithms, keywords & IEEE/LoRA frontmatter:** `_normalize_algorithms_and_keywords` extracts `\caption`/`\label` from `\begin{algorithm}`, numbers `\State` steps cleanly (`1:~`), strips `\begin{algorithmic}[1]`, and formats `keywords`/`IEEEkeywords`. `_rewrite_algorithm_blocks` emits breakable `kobo-alg` figures with top captions. IEEE `\thanks{...}` notes are extracted from `\author{...}` into a compact unnumbered `7.0pt` notes block (`KOBOAUTHORNOTESSTART`/`END`) with `*` preservation when a single note matches `^*` in `\author`.
  - **Syntax-aware label dedup & safe compile retry:** `_dedup_typst_labels` skips raw blocks/spans and function-arg labels like `#link(<eq:foo>)` (never using global paren depth, which drifts on unbalanced prose/math). `compile_tex_with_pandoc` runs Pandoc from a clean empty cwd when sibling `.sty` files define `\def\maketitle` (eliminating `maketitle thanks aketitle`) or trigger `Loop encountered in expanding macro`, and runs up to 3 `_sanitize_typst_for_retry` passes for missing/duplicate labels, `#cite(<key>)/#cite(label("key"))` without `.bib`, and `cannot reference text`.
  - **Option C automatic quality gate (`--min-quality`, default `8.0`):** `evaluate_latex_conversion_quality` computes a deterministic 0–10 score from dropped inline TikZ/PGFPlots/CircuiTikZ count, Pandoc math warnings, raw TeX leaks, unresolved refs, broken cites, and title/abstract/section order. For arXiv IDs (unless `--no-fallback`), score `< min_quality` or any dropped TikZ automatically downloads the arXiv PDF and falls back to the vector cropper; local `.tex`/`.tar.gz` emit a clear stderr warning while keeping the generated `-kobo.pdf`.
  - **Preserve Title → Authors → Abstract order** (`_preserve_inline_abstract_order`): when a paper omits `\maketitle` and uses `\begin{center} {\Large \bf Title} ... \end{center}` before `\begin{abstract}`, promote it into `\title{...}` / `\author{...}` / `\date{}` / `\maketitle` (or fall back to an inline framed abstract with `\textbf{Abstract}~` non-breaking space). `_postprocess_header_metadata` guards IEEE `#footnote[` inside `name: [...]`, normalizes spaces before commas, and keeps multi-line `{a, b,` / `c, d}@domain` email blocks together.
  - **Exact equation numbering:** `_split_multilabel_align` splits non-starred `align`/`gather`/`flalign`/`alignat` blocks with ≥2 labels (or 1 label + `\nonumber`) into individual `equation`/`equation*` blocks while keeping nested `array`/`matrix`/`cases` intact. `_mark_unnumbered_equations` wraps explicitly unnumbered equations (`*`, `\[...\]`, `$$...$$`, unlabeled `\nonumber`/`\notag`) with **single-space** `KOBOUNNUMSTART ... KOBOUNNUMEND` sentinels (no blank lines, which break Pandoc macro arguments like `\Example{...}{...}`), converted to `#[#set math.equation(numbering: none) ...]`.
  - **Wide numbered equations (`kobo-libra.typ`):** When a display equation exceeds printable width, scale **only** `it.body` and keep `(N)` at native `10pt` right-aligned.
  - **Bibliography & citations:** Prefer a compiled `.bbl` alongside `\bibliography{...}` (supporting trailing `{}` in `\bibliography{refs}{}`, stripping `\newblock`, shortening verbose `natbib` `\bibitem[Short(Year)Long]` labels + `n.d. a/b` nodate entries via `_clean_natbib_label`, supporting `\citeauthor`/`\citeyear`/etc., preserving `\cite[page 35]{key}`, case-insensitive lookup). When no `.bbl` exists, normalize `\cite` key casing against `.bib` entries for `--citeproc` and pass `-M reference-section-title=References`. Format References with `hanging-indent: 1.6em`, strip Pandoc `\YYYY` escapes, and unwrap links via `#show link: it => text(fill: rgb("#000000"), it.body)` so outer `underline` rules never underline DOI journal titles.
  - **Subfigures, Example blocks & headings:** `_rewrite_nested_subfigures` handles existing `kind: image` and trailing commas safely (`kobo-subfig`, breakable outer group). `_rewrite_example_blocks` normalizes `#strong[Example N: Title.]` and unwraps **all** paragraph-level `#emph[...]` blocks inside the enclosing `#block[...]`. `kobo-libra.typ` suppresses numbering on `level: 4/5` headings (eliminating `3.0.0.2`), centers odd-row author grids, uses upright `author.email`, and wraps `abstract-title` in a `#box` gap.
  - **Legacy TeX math & upgrades:** Upgrade `\begin{eqnarray}`→`\begin{align}`, preserve outer braces in legacy font switches (`\dot{\mathbf{x}}`, `\nabla_{\mathbf{M}}`), upgrade bare `sign(`/`diag(` to `\operatorname{...}(`, upgrade standalone `\noindent {\bf Acknowledgements}` lines to `\section*{...}`, and strip dummy `$ \ $` spacer lines.
  - **Bottom margin & internal links (`kobo-libra.typ`):** Use `bottom-margin = if pagenumbering != none { 8.5mm } else { 5.5mm }` so numbered LaTeX papers get breathing room above page numbers while Markdown notes stay `5.5mm`. Only underline external URLs in `show link:`, leaving internal `label`/`location` cross-refs un-underlined.
- **PDF engine routing (`--engine`):** `auto` (default) uses `lib/pdf_cropper.py` (pure native vector, zero external downloads) for `native-2col`, `landscape`, and for `reflow` whenever `k2pdfopt` is absent; if `k2pdfopt` is installed, `auto` + `reflow` uses it for bitmap word-wrapping.
- **`lib/pdf_cropper.py` invariants:** Keeps Typst `--root` scoped to its temporary directory by staging `source.pdf` inside `tmp_dir`; automatically detects full-width vs 2-column bands (`[43%..57%]` center gutter check with balanced-ink validation); slices tall regions only on whitespace rows (fallback lowest-ink row).
- **`k2pdfopt` presets (strictly optional):** Target Kobo Libra B&W (`1264 × 1680 px`, `300 dpi`) with `-ui- -x`. Never bypass the `willus.com` CAPTCHA automatically.

### Invariant G: Windows Sandbox & PowerShell 5.1 Gotchas
- In Antigravity's Windows sandbox, executing `pandoc`, `typst`, `winget`, `git`, `gh`, or accessing `%APPDATA%\Microsoft\Windows\SendTo` requires `BypassSandbox: true` (always keep those commands isolated from pure workspace reads).
- Always keep `$ErrorActionPreference = 'Continue'` around native `pandoc` calls in PowerShell 5.1 (`2>&1`), extract clean text from `ErrorRecord.Exception.Message` objects, and check exit codes via `$LASTEXITCODE`.
- Use `chcp 65001 >nul` in `.bat` + UTF-8 `OutputEncoding` in `.ps1` so Typst's Unicode box-drawing diagnostics don't turn into CP437 mojibake (`ΓöîΓöÇ`).

---

## 4. Standard Debugging & Verification Workflow (For Future Sessions)

Run these commands from `<repo-root>`:

**Linux:**
1. **Run the full regression suite first:**
   ```bash
   ./run-diagnostics.sh
   ```
2. **Test a user-reported failing Markdown file:**
   ```bash
   ./run-diagnostics.sh "/path/to/file.md"
   ```
3. **Inspect intermediate Typst source when debugging a Pandoc/Typst compilation error:**
   ```bash
   pandoc "<input>.md" -s -t typst "--include-in-header=./kobo-libra.typ" -o "<scratch>/debug.typ"
   ```
4. **Visually inspect specific rendered pages (NEVER rely solely on exit code 0 for layout changes):**
   ```bash
   typst compile --pages 1,14,16,32,33 --ppi 150 "<scratch>/debug.typ" "<scratch>/page-{p}.png"
   ```
   Then view the generated PNGs with `read_file` to verify margins, equation scaling, table breaks, and code wrapping.

**Windows:**
1. **Run the full regression suite first:**
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\run-diagnostics.ps1"
   ```
2. **Test a user-reported failing Markdown file via `-ExtraFiles`:**
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\run-diagnostics.ps1" -ExtraFiles "<path-to-file.md>"
   ```
3. **Inspect intermediate Typst source & render pages:** Same `pandoc ... -s -t typst` and `typst compile --pages ... --ppi 150` commands as above.
4. **Re-run `run-diagnostics.ps1` / `run-diagnostics.sh` after every edit** and confirm `ALL N DIAGNOSTIC CHECKS PASSED` with `0 warnings`.

---

## 5. Natural Extension Points (Ideas for Future Upgrades)

- **Obsidian Compatibility Lua Filter (`filters/obsidian.lua`):** Convert Obsidian callouts (`> [!note]`, `> [!theorem]`), `![[image.png]]` wikilink embeds, `==highlights==`, and `%%comments%%` cleanly before Typst rendering.
- **Optional Frontmatter / Profile Toggles:** Support YAML metadata or CLI flags for font size (`9pt`/`10pt`/`11pt`), optional table of contents (`toc: true`), running chapter header/page numbers, or landscape mode for ultra-wide tables.
- **Additional E-Reader Presets:** Separate `.typ` presets (e.g., `kobo-sage.typ`, `kobo-clara.typ`) selectable via separate `SendTo` shortcuts created with `install-sendto-shortcut.ps1`.
- **Automated Visual Overflow Audit:** Add a Typst `query`/`metadata` layout audit in `run-diagnostics.ps1` that programmatically asserts no `block`, `table`, or `raw` bounding box exceeds `96.0mm`.
