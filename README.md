# Markdown-to-PDF Converter for Kobo Libra (B&W)

A lightweight, manual-trigger Markdown-to-PDF conversion toolkit for Windows 11 that turns math-dense technical notes (such as Obsidian study guides) into crisp, high-contrast PDFs tailored for a **7-inch monochrome Kobo Libra e-reader**, triggered directly from File Explorer's right-click **Send to** menu.

---

## Quick Start

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/<your-username>/md-math-to-kobo.git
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
<repo-root>\
├── .gitignore                   # Ignores generated PDFs (except sample-test.pdf), temp dumps, and PNGs
├── kobo-libra.typ               # Typst header template (geometry, typography, math/table/code rules)
├── convert-to-kobo.ps1          # Core PowerShell conversion script (multi-file, PATH refresh, error handling)
├── convert-to-kobo.bat          # Windows Explorer / SendTo launcher forwarding arguments to PowerShell
├── install-sendto-shortcut.ps1  # Portable installer/uninstaller for the Windows "Send to" shortcut
├── run-diagnostics.ps1          # Automated diagnostic & regression test suite
├── sample-test.md               # Quick smoke-test fixture (headings, math, integrals, matrix, table, code)
├── sample-test.pdf              # Verified compiled output of sample-test.md
├── tests/
│   └── chapter1-benchmark.md    # Real-world 50-page graduate math/control systems benchmark
├── README.md                    # Project documentation (this file)
└── ANTIGRAVITY_HYDRATION.md     # Agent context-hydration runbook for future maintenance & upgrades
```

**Windows Shortcut Location:**
- `%APPDATA%\Microsoft\Windows\SendTo\Convert to Kobo PDF.lnk` → `<repo-root>\convert-to-kobo.bat`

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
Each `<name>.pdf` is saved in the **same folder as its source `<name>.md` file**:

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

```powershell
# Run all 8 built-in checks
.\run-diagnostics.ps1

# Also validate custom Markdown files (checks 0 warnings + exact 107.0mm x 142.2mm MediaBox)
.\run-diagnostics.ps1 -ExtraFiles "C:\path\to\notes\Chapter 1.md"
```

---

## Dependencies & Version Compatibility

| Dependency | Verified Version | Install Command |
| :--- | :--- | :--- |
| **Pandoc** | `3.14` (requires `3.14+`) | `winget install --exact --id JohnMacFarlane.Pandoc` |
| **Typst** | `0.15.1` (`0.15+`) | `winget install --exact --id Typst.Typst` |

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

- **`error: unknown variable: sect` (or `minus.circle`, `times.circle`):** Your Pandoc version is too old for Typst 0.15+. Run `winget upgrade --exact --id JohnMacFarlane.Pandoc` and re-run `.\run-diagnostics.ps1`.
- **`pandoc` or `typst` not found after install:** `convert-to-kobo.ps1` refreshes Machine and User `PATH` from the Windows Registry automatically; if it still fails, verify both binaries are installed via `where.exe pandoc` and `where.exe typst`.
- **Relative images not found:** `convert-to-kobo.ps1` temporarily `Push-Location`s into the source `.md` file's directory before invoking Pandoc, so standard relative Markdown image links (`![](img/fig1.png)`) resolve automatically. (Obsidian `![[wikilink.png]]` embeds are not native Pandoc syntax unless pre-processed with a Lua filter.)
