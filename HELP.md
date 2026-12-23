# Kobo Converter Help & Usage Guide

A practical, copy-pasteable guide to converting **Markdown notes**, **LaTeX papers**, **arXiv papers**, and **journal PDFs** for a **7-inch monochrome Kobo Libra B&W** (`107.0 mm × 142.2 mm`).

---

## Quick Cheat Sheet

| What you have | Command (Terminal) | Dolphin Right-Click | Output file |
| :--- | :--- | :--- | :--- |
| Markdown notes (`.md`) | `convert-to-kobo notes.md` | Right-click → **Convert to Kobo PDF** | `notes.pdf` (same folder) |
| Local LaTeX file (`.tex`) | `convert-to-kobo paper.tex` | Right-click → **Convert to Kobo PDF** | `paper-kobo.pdf` (same folder) |
| LaTeX / arXiv archive (`.tar.gz`, `.zip`) | `convert-to-kobo source.tar.gz` | Right-click → **Convert to Kobo PDF** | `source-kobo.pdf` (same folder) |
| arXiv ID or URL | `convert-to-kobo 1706.03762` | *(CLI only)* | `1706.03762-kobo.pdf` (current dir) |
| Journal PDF (`.pdf`) | `convert-to-kobo paper.pdf` | Right-click → **Convert to Kobo PDF** → preset | `paper-kobo.pdf` (same folder) |

> **Never overwrites your original paper:** Markdown files write `<name>.pdf`, while `.tex`, archives, arXiv IDs, and `.pdf` inputs always write `<name>-kobo.pdf`.

---

## 1. How to Render LaTeX (`.tex` / `.ltx`)

### Single `.tex` file
```bash
convert-to-kobo path/to/paper.tex
```
This creates `path/to/paper-kobo.pdf` using Pandoc (`--number-sections`) + Typst (`kobo-libra.typ`), with:
- Exact Kobo Libra `107.0 mm × 142.2 mm` pages and crisp pure black-on-white typography
- Auto-scaled wide display equations and matrices so nothing clips off the 96 mm width
- Automatic handling of `\title`, `\author`, `\begin{abstract}`, `\newtheorem`, and numbered sections

### Multi-file LaTeX projects & figures
If your main `.tex` file uses `\input{intro}`, `\include{methods}`, `\graphicspath{{figs/}}`, or references figures without file extensions (`\includegraphics{fig1}`), just point `convert-to-kobo` at the **root `.tex` file** (or pass the whole `.tar.gz`/`.zip` archive):
```bash
convert-to-kobo path/to/main.tex
# or from an archive:
convert-to-kobo path/to/paper-source.tar.gz
```
What happens automatically:
- Non-commented `\input{...}` / `\include{...}` files are inlined in order.
- `.pdf`, `.png`, `.jpg`, and `.svg` figures are embedded natively.
- `.eps` / `.ps` figures are automatically converted to cropped vector `.pdf` via Ghostscript (`gs`).
- Oversized explicit widths (e.g., `width=6in`) are clamped to `\linewidth` so figures fit cleanly on Kobo.
- Bibliographies: if a `.bib` file is present, Pandoc runs `--citeproc`; if only a compiled `.bbl` or `\begin{thebibliography}` block is present, references are formatted as a numbered **References** section with `[1]`-style citations.

### Also save a Markdown copy (for Obsidian)
Add `--save-md` to export `<name>-kobo.md` alongside `<name>-kobo.pdf`:
```bash
convert-to-kobo --save-md path/to/paper.tex
```

### Choose a custom output folder
```bash
convert-to-kobo -o ~/Books/Kobo path/to/paper.tex
```

---

## 2. How to Render arXiv Papers

You do **not** need to download the `.tex` tarball yourself — pass an arXiv ID or URL directly:

```bash
# By bare arXiv ID (modern or versioned or legacy)
convert-to-kobo 1706.03762
convert-to-kobo 2301.12345v2
convert-to-kobo hep-th/9901001

# By arXiv URL (abs, pdf, or e-print links all work)
convert-to-kobo https://arxiv.org/abs/1706.03762
convert-to-kobo https://arxiv.org/pdf/1706.03762.pdf

# Save into a specific folder AND export Markdown
convert-to-kobo --save-md -o ~/Books/Kobo 1706.03762
```

### Automatic fallback for PDF-only or exotic LaTeX papers
Some arXiv papers have no `.tex` source (PDF-only) or use heavy TikZ/custom macros that cannot be parsed by Pandoc. By default:
1. `convert-to-kobo` tries compiling the arXiv `.tex` source first for the cleanest re-typeset Kobo typography.
2. If `.tex` source is missing, fails to compile, or scores below `--min-quality` (default `8.0` — e.g., due to dropped inline TikZ/PGFPlots diagrams or unparsed math warnings), it automatically prints a `[notice]`, fetches the arXiv PDF, and runs the **built-in native vector PDF engine** so you still get a complete, readable Kobo PDF. (Local `.tex`/`.tar.gz` conversions keep the Typst PDF and print a `[warning]` suggesting the compiled PDF instead.)
3. To fail immediately / disable quality-gated fallback (useful when debugging `.tex` errors), pass `--no-fallback` or `--min-quality 0`:
   ```bash
   convert-to-kobo --no-fallback 1706.03762
   ```

---

## 3. How to Convert Journal PDFs (Offline, Zero Extra Downloads)

Works **100% offline** with the built-in Native Vector PDF Engine (`pdftoppm` + `Pillow` + `Typst`). Original vector fonts, equations, plots, and selectable text are preserved — no OCR hallucinations.

### From Dolphin (KDE Plasma)
Right-click one or more `.pdf` files → **Convert to Kobo PDF** → choose a preset:
- **Portrait Reflow (Default):** Strips margins, detects 1- and 2-column bands automatically, reads left column then right column, slices cleanly on whitespace rows, and packs slices onto `107.0 mm × 142.2 mm` portrait pages. Best for **2-column IEEE / SIAM / Springer / CVPR / Elsevier** papers.
- **2-Column Native Vector:** Same automatic 2-column split, with each column slice starting cleanly on its own portrait page (no packing between bands).
- **Landscape Fit-Width (Vector):** Rotates to `142.2 mm × 107.0 mm` landscape and scales the full trimmed width to `134.2 mm`. Best for **wide 1-column papers**, wide multi-step equations, or dense full-width tables.

### From Terminal
```bash
# Default portrait smart vector crop/slice (great for 2-column journal PDFs)
convert-to-kobo paper.pdf
convert-to-kobo --preset reflow paper.pdf

# Clean page-per-column portrait vector crop
convert-to-kobo --preset native-2col paper.pdf

# Landscape fit-width vector crop (great for wide 1-column PDFs)
convert-to-kobo --preset landscape paper.pdf

# Convert multiple PDFs into a folder ready to copy onto your Kobo
convert-to-kobo --preset reflow -o ~/Books/Kobo paper1.pdf paper2.pdf
```

---

## 4. How to Render Markdown (`.md`) Notes

```bash
# Single file -> Chapter 1.pdf in the same directory
convert-to-kobo "/path/to/notes/Chapter 1.md"

# Multiple files at once
convert-to-kobo notes1.md notes2.md
```
Or right-click any `.md` file in **Dolphin** → **Convert to Kobo PDF**. Standard relative Markdown images (`![](img/fig1.png)`) resolve automatically from the `.md` file's folder.

---

## 5. All CLI Options

Run `convert-to-kobo --help` anytime to see the full reference:

| Flag | Description |
| :--- | :--- |
| `--preset <reflow\|native-2col\|landscape>` | Layout preset for `.pdf` inputs and arXiv PDF fallback (default: `reflow`). |
| `--engine <auto\|vector\|k2pdfopt>` | PDF engine selection (default: `auto` — uses built-in native vector engine unless `k2pdfopt` is installed and `reflow` is chosen). |
| `-o`, `--out-dir <dir>` | Write generated PDFs (and optional `.md` exports) into `<dir>`. |
| `--save-md` | Also save `<name>-kobo.md` when converting `.tex`, archive, or arXiv inputs. |
| `--no-fallback` | Disable automatic arXiv PDF fallback if `.tex` source is missing, fails, or scores below `--min-quality`. |
| `--min-quality <0-10>` | Minimum LaTeX → Typst quality score before warning / arXiv PDF fallback (default: `8.0`; `0` disables). |
| `--gui` | Used by Dolphin Service Menus (`notify-send` on success, `kdialog` on error). |
| `-h`, `--help` | Show CLI usage help. |

---

## 6. Diagnostics & Troubleshooting

- **Verify your installation:**
  ```bash
  ./run-diagnostics.sh
  ```
  All checks should pass with `0 warnings` and exact `107.0 mm × 142.2 mm` (portrait) / `142.2 mm × 107.0 mm` (landscape) page sizes.
- **Reinstall or customize Dolphin menu label:**
  ```bash
  ./install-linux.sh --skip-deps --menu-name "Convert to Kobo PDF"
  ```
- **A `.tex` paper uses heavy TikZ or exotic journal macros and fails:**
  Use the compiled PDF with `--preset reflow` (for 2-column papers) or `--preset landscape` (for 1-column papers) — the built-in vector engine renders every TikZ diagram and equation verbatim.
- **A 1-column journal PDF looks small in portrait:**
  Re-run with `--preset landscape` (or right-click → **Convert to Kobo PDF → Landscape Fit-Width (Vector)**) and read rotated on your Kobo Libra.
