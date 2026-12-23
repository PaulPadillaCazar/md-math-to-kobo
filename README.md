# Markdown, LaTeX/arXiv & PDF Converter for Kobo Libra (B&W)

A lightweight, 100% local/account-free conversion toolkit for **Windows 11** and **Linux (KDE Plasma / Dolphin & CLI)** that turns math-dense Markdown notes, **arXiv/LaTeX journal papers**, and **journal PDFs** into crisp, high-contrast files tailored for a **7-inch monochrome Kobo Libra e-reader** (no API keys or cloud OCR required).

> **Looking for step-by-step examples?** See **[HELP.md](HELP.md)** for a quick guide on rendering LaTeX (`.tex`), arXiv IDs/URLs, journal PDFs, and Markdown notes.

---

## Quick Start

### Linux (KDE Plasma / Dolphin & CLI)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/PaulPadillaCazar/md-math-to-kobo.git
   cd md-math-to-kobo
   ```
2. **Install dependencies (`pandoc 3.14`, `typst 0.15.1`), CLI symlink, and Dolphin Service Menu:**
   ```bash
   ./install-linux.sh
   ```
   This downloads official Pandoc and Typst Linux binaries into `~/.local/bin` (no `sudo` required), symlinks `convert-to-kobo` into `~/.local/bin`, and creates `~/.local/share/kio/servicemenus/convert-to-kobo.desktop`.
3. **Verify your setup:**
   ```bash
   ./run-diagnostics.sh
   ```
4. **Convert a file or paper:**
   - **Dolphin (`.md`, `.tex`, `.tar.gz`, `.zip`):** Right-click → **Convert to Kobo PDF**.
   - **Dolphin (`.pdf`):** Right-click → **Convert to Kobo PDF** submenu → choose **Portrait Reflow (Default)**, **2-Column Native Vector**, or **Landscape Fit-Width (Vector)**.
   - **Terminal:**
     - Markdown: `convert-to-kobo path/to/notes.md` → `notes.pdf`
     - LaTeX / archive: `convert-to-kobo path/to/paper.tex` or `paper.tar.gz` → `paper-kobo.pdf`
     - arXiv ID or URL: `convert-to-kobo 2301.12345` or `https://arxiv.org/abs/2301.12345` → `2301.12345-kobo.pdf` (auto-falls back to arXiv PDF via the built-in vector engine if PDF-only or LaTeX fails)
     - Journal PDF: `convert-to-kobo --preset reflow path/to/journal.pdf` → `journal-kobo.pdf`
   - **Zero-download offline PDF engine:** Works **100% out of the box** using the built-in Native Vector PDF Engine (`pdftoppm` + `Pillow` + `Typst`), preserving crisp vector text, selectable PDF text, and plots while automatically detecting 2-column bands and slicing only on whitespace. Optional `k2pdfopt` is still supported via `--engine k2pdfopt` if you ever install it manually.

### Windows 11

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/PaulPadillaCazar/md-math-to-kobo.git
   cd md-math-to-kobo
   ```
2. **Install dependencies (Pandoc 3.14+ and Typst 0.15+):**
   ```powershell
   winget install --exact --id JohnMacFarlane.Pandoc
   winget install --exact --id Typst.Typst
   ```
3. **Install the Windows 11 "Send to" shortcut:**
   ```powershell
   .\install-sendto-shortcut.ps1
   ```
4. **Verify your setup:**
   ```powershell
   .\run-diagnostics.ps1
   ```
5. **Convert a file:** Right-click any `.md` file in File Explorer → **Show more options** (`Shift + F10`) → **Send to** → **Convert to Kobo PDF**.

---

## Features

- **Exact Kobo Libra B&W Page Geometry:** `107.0mm × 142.2mm` with `5.5mm` margins on all four sides (`96.0mm × 131.2mm` printable area).
- **High-Contrast Monochrome E-Ink Typography:** `10pt` pure black (`#000000`) ink on pure white (`#ffffff`) background using bundled `New Computer Modern` & `New Computer Modern Math` (zero muddy gray dithering).
- **Zero-Clipping Math & Narrow-Page Layout:**
  - Wide display equations (matrices, multi-step derivations) automatically scale proportionally (`scale(..., reflow: true)`) to fit the `96.0mm` printable width while standard equations stay at native `10pt`.
  - Multi-page Markdown tables break cleanly between rows across pages and automatically repeat their bold header row on continuation pages.
  - Fenced code blocks render in crisp monochrome with automatic line wrapping (including zero-width space break points for long unbroken URLs and identifiers).
- **Silent on Success, Readable on Error:** Closes silently when conversion succeeds; pauses with clean UTF-8 Pandoc/Typst diagnostics if a file fails to compile.
- **Automated Regression & Diagnostic Suite:** One-command verification of toolchain versions, math-symbol compatibility, PDF page geometry, and benchmark fixtures.

---

## Workspace Structure

```text
<repo-root>/
├── .gitignore                   # Ignores generated PDFs (except sample-test.pdf), temp dumps, and PNGs
├── kobo-libra.typ               # Typst header template (geometry, typography, math/table/code rules)
├── lib/
│   ├── paper_converter.py       # Cross-platform Python 3 stdlib core (md, tex/arXiv, texmath shims, quality gate)
│   ├── kobo_latex.lua           # Built-in Pandoc 3.x Lua filter (internal cross-refs, keywords, raw LaTeX cleanup)
│   └── pdf_cropper.py           # Built-in native vector PDF column-cropper/slicer (pdftoppm + Pillow + Typst)
├── convert-to-kobo.sh           # Linux Bash wrapper (PATH setup, --gui feedback, CLI flags)
├── install-linux.sh             # User-local Pandoc/Typst installer, CLI symlink & Dolphin Service Menus
├── run-diagnostics.sh           # Linux automated diagnostic & regression test suite
├── convert-to-kobo.ps1          # Core PowerShell conversion script (multi-file, PATH refresh, error handling)
├── convert-to-kobo.bat          # Windows Explorer / SendTo launcher forwarding arguments to PowerShell
├── install-sendto-shortcut.ps1  # Portable installer/uninstaller for the Windows "Send to" shortcut
├── run-diagnostics.ps1          # Windows automated diagnostic & regression test suite
├── sample-test.md               # Quick smoke-test fixture (headings, math, integrals, matrix, table, code)
├── sample-test.pdf              # Verified compiled output of sample-test.md
├── tests/
│   ├── chapter1-benchmark.md    # Real-world 50-page graduate math/control systems benchmark
│   ├── sample-paper.tex         # Academic LaTeX fixture (twocolumn, macros, theorems, wide matrix, table)
│   └── test_paper_converter.py  # Unit & integration tests for lib/paper_converter.py
├── README.md                    # Project overview & setup instructions (this file)
├── HELP.md                      # Practical usage guide (how to render LaTeX, arXiv, PDFs & Markdown)
└── ANTIGRAVITY_HYDRATION.md     # Agent context-hydration runbook for future maintenance & upgrades
```

**Shortcut / Menu Locations:**
- **Linux (KDE Dolphin — `.md`, `.tex`, `.tar.gz`, `.zip`):** `~/.local/share/kio/servicemenus/convert-to-kobo.desktop` → `<repo-root>/convert-to-kobo.sh --gui %F`
- **Linux (KDE Dolphin — `.pdf` submenu):** `~/.local/share/kio/servicemenus/convert-to-kobo-pdf.desktop` → `<repo-root>/convert-to-kobo.sh --gui --preset <preset> %F`
- **Linux (CLI symlink):** `~/.local/bin/convert-to-kobo` → `<repo-root>/convert-to-kobo.sh`
- **Windows (SendTo):** `%APPDATA%\Microsoft\Windows\SendTo\Convert to Kobo PDF.lnk` → `<repo-root>\convert-to-kobo.bat`

---

## Creating & Installing the Windows 11 "Send to" Shortcut

### Option A: Use the Bundled Portable Script
Run [`install-sendto-shortcut.ps1`](install-sendto-shortcut.ps1) from inside `<repo-root>`. It resolves paths dynamically via `$PSScriptRoot` and `%APPDATA%` so it works regardless of where you cloned the repository:

```powershell
# Install default "Convert to Kobo PDF" shortcut
.\install-sendto-shortcut.ps1

# Install with a custom menu label
.\install-sendto-shortcut.ps1 -ShortcutName "Kobo Math PDF"

# Remove the shortcut
.\install-sendto-shortcut.ps1 -Uninstall
```

### Option B: How to Create Your Own "Send to" Shortcut Script from Scratch
If you want to add additional "Send to" shortcuts (for example, pointing to custom presets like a Kobo Sage or Kobo Clara template), use this standalone PowerShell template:

```powershell
# create-custom-sendto.ps1 — Place in the same folder as your .bat launcher
param(
    [string]$ShortcutName = 'Convert to Custom Reader PDF',
    [string]$LauncherName = 'convert-to-kobo.bat'
)

$targetBat = Join-Path $PSScriptRoot $LauncherName
$sendToDir = Join-Path $env:APPDATA 'Microsoft\Windows\SendTo'
$lnkPath   = Join-Path $sendToDir ($ShortcutName + '.lnk')

if (-not (Test-Path -LiteralPath $targetBat -PathType Leaf)) {
    throw "Launcher not found: $targetBat"
}

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($lnkPath)
$shortcut.TargetPath       = $targetBat      # Batch launcher receiving selected file paths via %*
$shortcut.WorkingDirectory = $PSScriptRoot   # Ensures relative template lookups resolve cleanly
$shortcut.Description      = "Convert Markdown files via $LauncherName"
$shortcut.Save()

Write-Host "Created shortcut: $lnkPath -> $targetBat"
```

How it works:
- **`$PSScriptRoot`**: Resolves the folder containing the script so there are no hardcoded user paths.
- **`%APPDATA%\Microsoft\Windows\SendTo`**: Any `.lnk` shortcut saved in this folder appears immediately in Windows 11's right-click **Show more options → Send to** menu.
- **`WScript.Shell`**: Built-in Windows COM object that writes `.lnk` files without extra dependencies.
- **`TargetPath` & `WorkingDirectory`**: Windows passes all selected Explorer file paths as arguments (`%*`) to `convert-to-kobo.bat`, which forwards them to `convert-to-kobo.ps1`.

---

## Built-in Help & CLI Reference

Every PowerShell script includes comment-based help accessible via `Get-Help`:

```powershell
Get-Help .\convert-to-kobo.ps1 -Detailed
Get-Help .\install-sendto-shortcut.ps1 -Detailed
Get-Help .\run-diagnostics.ps1 -Detailed
```

### Converting via Command Line
- **Markdown (`.md`, `.markdown`, `.mdown`, `.mkd`)** → `<name>.pdf` in the source folder.
- **PDF, `.tex`/`.ltx`, archives (`.tar.gz`, `.tgz`, `.tar`, `.zip`, `.gz`)** → `<name>-kobo.pdf` in the source folder (so original papers are never overwritten).
- **arXiv ID or URL** → `<id>-kobo.pdf` in the current directory (or `--out-dir`).

**Linux:**
```bash
# Convert Markdown notes
convert-to-kobo "/path/to/notes/Chapter 1.md"

# Convert an arXiv paper (fetches .tex source, falls back to PDF+k2pdfopt if needed)
convert-to-kobo 2301.12345
convert-to-kobo --save-md --out-dir ~/Books https://arxiv.org/abs/2301.12345

# Convert a local .tex file or arXiv source archive (with optional Markdown export)
convert-to-kobo --save-md "/path/to/paper.tex"
convert-to-kobo "/path/to/arxiv-source.tar.gz"

# Optimize a journal PDF offline (built-in native vector engine; zero extra downloads)
convert-to-kobo --preset reflow "/path/to/journal.pdf"
convert-to-kobo --preset native-2col "/path/to/journal.pdf"
convert-to-kobo --preset landscape "/path/to/journal.pdf"

# Force engine explicitly (auto | vector | k2pdfopt)
convert-to-kobo --engine vector --preset reflow "/path/to/journal.pdf"

# Disable automatic arXiv PDF fallback (or tune Option C quality threshold, default 8.0)
convert-to-kobo --no-fallback 2301.12345
convert-to-kobo --min-quality 9.0 2301.12345

# Install/customize/uninstall Dolphin Service Menus & user-local binaries
./install-linux.sh --menu-name "Kobo Math PDF"
./install-linux.sh --uninstall
```

**Windows:**
```powershell
# Convert a single file
.\convert-to-kobo.bat "C:\path\to\notes\Chapter 1.md"

# Convert multiple files at once
.\convert-to-kobo.bat "C:\path\to\notes\Chapter 1.md" "C:\path\to\notes\Chapter 2.md"

# Or invoke the PowerShell script directly
.\convert-to-kobo.ps1 "C:\path\to\notes\Chapter 1.md"
```

### Running Diagnostics
Run the built-in test suite anytime you edit `kobo-libra.typ` or upgrade Pandoc/Typst:

**Linux:**
```bash
# Run all built-in checks
./run-diagnostics.sh

# Also validate custom Markdown files (checks 0 warnings + exact 107.0mm x 142.2mm MediaBox)
./run-diagnostics.sh "/path/to/notes/Chapter 1.md"
```

**Windows:**
```powershell
# Run all 8 built-in checks
.\run-diagnostics.ps1

# Also validate custom Markdown files (checks 0 warnings + exact 107.0mm x 142.2mm MediaBox)
.\run-diagnostics.ps1 -ExtraFiles "C:\path\to\notes\Chapter 1.md"
```

---

## Dependencies & Version Compatibility

| Dependency | Verified Version | Windows Install | Linux Install |
| :--- | :--- | :--- | :--- |
| **Pandoc** | `3.14` (requires `3.14+`) | `winget install --exact --id JohnMacFarlane.Pandoc` | `./install-linux.sh` (installs to `~/.local/bin/pandoc`) |
| **Typst** | `0.15.1` (`0.15+`) | `winget install --exact --id Typst.Typst` | `./install-linux.sh` (installs to `~/.local/bin/typst`) |
| **Ghostscript** *(optional, `.eps` figures & PDF norm)* | `10.07+` | Usually preinstalled or via installer | `sudo dnf install ghostscript` (preinstalled on Fedora/Ultramarine) |
| **pdftoppm + Pillow** *(built-in PDF vector engine)* | System | Poppler + `pillow` | Preinstalled on Fedora/Ultramarine (`poppler-utils`, `python3-pillow`) |
| **k2pdfopt** *(strictly optional bitmap reflow)* | Latest 64-bit | Manual download (`willus.com/k2pdfopt/download/`) | Optional; built-in vector engine works without it |

> **Important Version Note:** Typst 0.15+ removed several older deprecated math symbol names (e.g., `sect`, `minus.circle`, `times.circle`) in favor of `inter`, `minus.o`, `times.o`. Keep Pandoc at **3.14+** so its LaTeX-to-Typst math converter emits Typst 0.15-compatible symbols.

---

## Customizing the Layout

Edit [`kobo-libra.typ`](kobo-libra.typ) to tune typography, then run `.\run-diagnostics.ps1` to verify:

| Setting | Location in `kobo-libra.typ` | Current Default |
| :--- | :--- | :--- |
| Page size & margins | `set page(...)` | `107.0mm × 142.2mm`, `5.5mm` all sides |
| Body font & size | `set text(...)` | `New Computer Modern`, `10pt`, `#000000` |
| Line & paragraph spacing | `set par(...)` | `leading: 0.7em`, `spacing: 0.95em`, justified |
| Display math scaling | `show math.equation.where(block: true)` | Native `10pt`; auto-scales only if wider than `bounds.width` |
| Code blocks | `show raw.where(block: true)` | `7.8pt` `DejaVu Sans Mono`, monochrome border, ZWS break points |
| Tables | `show figure.where(kind: table)` / `show table` | Breakable across pages, repeating header, `7.8pt`, `2.8pt × 3pt` inset |

---

## Troubleshooting

- **`error: unknown variable: sect` (or `minus.circle`, `times.circle`):** Your Pandoc version is too old for Typst 0.15+. Upgrade Pandoc (`./install-linux.sh --force-deps` on Linux, or `winget upgrade --exact --id JohnMacFarlane.Pandoc` on Windows) and re-run diagnostics.
- **`pandoc` or `typst` not found after install:**
  - **Linux:** Ensure `~/.local/bin` is on your `PATH` (e.g., `export PATH="$HOME/.local/bin:$PATH"`) and re-run `./install-linux.sh`. Note that `convert-to-kobo.sh` automatically prepends `~/.local/bin` for Dolphin GUI launches.
  - **Windows:** `convert-to-kobo.ps1` refreshes Machine and User `PATH` from the Windows Registry automatically; if it still fails, verify both binaries via `where.exe pandoc` and `where.exe typst`.
- **Dolphin right-click entry missing on Linux:** Verify `~/.local/share/kio/servicemenus/convert-to-kobo.desktop` exists with `chmod 755` permissions (re-run `./install-linux.sh`) and restart Dolphin if needed.
- **Relative images not found:** Both `convert-to-kobo.sh` and `convert-to-kobo.ps1` run Pandoc from the source `.md` file's directory, so standard relative Markdown image links (`![](img/fig1.png)`) resolve automatically. (Obsidian `![[wikilink.png]]` embeds are not native Pandoc syntax unless pre-processed with a Lua filter.)
