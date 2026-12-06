<#
.SYNOPSIS
    Automated diagnostic and regression test suite for the Kobo Libra Markdown-to-PDF converter.
.DESCRIPTION
    Verifies:
      1. Pandoc & Typst installation and versions
      2. Core workspace files and Windows "Send to" shortcut target
      3. Pandoc <-> Typst math-symbol compatibility matrix (catches deprecated/removed Typst symbols)
      4. End-to-end conversion of built-in fixtures (sample-test.md, tests/chapter1-benchmark.md) and optional -ExtraFiles
      5. Zero Pandoc/Typst warnings and exact 107.0mm x 142.2mm PDF MediaBox on every page
      6. Error-handling path (non-zero exit code + diagnostic message on missing file)
.EXAMPLE
    .\run-diagnostics.ps1
.EXAMPLE
    .\run-diagnostics.ps1 -ExtraFiles "C:\path\to\notes\Chapter 2.md"
#>
param(
    [string[]]$ExtraFiles = @(),
    [switch]$KeepTemp
)

$ErrorActionPreference = 'Continue'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = $utf8NoBom } catch {}
$OutputEncoding = $utf8NoBom

# Refresh Machine + User PATH
$machinePath = [System.Environment]::GetEnvironmentVariable('Path', 'Machine')
$userPath = [System.Environment]::GetEnvironmentVariable('Path', 'User')
$combinedPath = @($machinePath, $userPath) -join ';'
if ($combinedPath) { $env:Path = $combinedPath }

$root = $PSScriptRoot
$templatePath = Join-Path $root 'kobo-libra.typ'
$batPath = Join-Path $root 'convert-to-kobo.bat'
$ps1Path = Join-Path $root 'convert-to-kobo.ps1'

$expectedWidthMm = 107.0
$expectedHeightMm = 142.2
$dimToleranceMm = 0.15

$results = New-Object System.Collections.Generic.List[object]

function Add-CheckResult {
    param(
        [string]$Name,
        [bool]$Passed,
        [string]$Details
    )
    $results.Add([PSCustomObject]@{
        Check   = $Name
        Status  = if ($Passed) { 'PASS' } else { 'FAIL' }
        Details = $Details
    })
    $color = if ($Passed) { 'Green' } else { 'Red' }
    $tag = if ($Passed) { '[PASS]' } else { '[FAIL]' }
    Write-Host ("{0} {1} - {2}" -f $tag, $Name, $Details) -ForegroundColor $color
}

function Format-NativeOutput {
    param($RawOutput)
    $lines = foreach ($item in $RawOutput) {
        if ($item -is [System.Management.Automation.ErrorRecord]) {
            $item.Exception.Message
        } else {
            "$item"
        }
    }
    return ($lines -join [Environment]::NewLine).Trim()
}

function Test-PdfGeometry {
    param([string]$PdfPath)
    if (-not (Test-Path -LiteralPath $PdfPath -PathType Leaf)) {
        return [PSCustomObject]@{ Valid = $false; Pages = 0; Message = "PDF not found: $PdfPath" }
    }
    $info = Get-Item -LiteralPath $PdfPath
    if ($info.Length -lt 1000) {
        return [PSCustomObject]@{ Valid = $false; Pages = 0; Message = "PDF unexpectedly small ($($info.Length) bytes)" }
    }
    $bytes = [System.IO.File]::ReadAllBytes($PdfPath)
    $ascii = [System.Text.Encoding]::ASCII.GetString($bytes)
    $matches = [regex]::Matches($ascii, '/MediaBox\s*\[\s*([0-9.\s]+)\]')
    if ($matches.Count -eq 0) {
        return [PSCustomObject]@{ Valid = $false; Pages = 0; Message = 'No /MediaBox entries found in PDF' }
    }

    $badPages = New-Object System.Collections.Generic.List[string]
    $pageIdx = 0
    foreach ($m in $matches) {
        $pageIdx++
        $parts = $m.Groups[1].Value.Trim() -split '\s+'
        if ($parts.Count -lt 4) {
            $badPages.Add("p$pageIdx(malformed)")
            continue
        }
        $wMm = [math]::Round(([double]$parts[2] - [double]$parts[0]) * 25.4 / 72.0, 2)
        $hMm = [math]::Round(([double]$parts[3] - [double]$parts[1]) * 25.4 / 72.0, 2)
        if ([math]::Abs($wMm - $expectedWidthMm) -gt $dimToleranceMm -or [math]::Abs($hMm - $expectedHeightMm) -gt $dimToleranceMm) {
            $badPages.Add("p$pageIdx(${wMm}x${hMm}mm)")
        }
    }

    if ($badPages.Count -gt 0) {
        return [PSCustomObject]@{
            Valid   = $false
            Pages   = $matches.Count
            Message = "Page size mismatch (expected ${expectedWidthMm}x${expectedHeightMm}mm): $($badPages -join ', ')"
        }
    }

    return [PSCustomObject]@{
        Valid   = $true
        Pages   = $matches.Count
        Message = "$($matches.Count) pages, all ${expectedWidthMm}mm x ${expectedHeightMm}mm ($([math]::Round($info.Length / 1KB, 1)) KB)"
    }
}

Write-Host ''
Write-Host '=== Kobo Libra Markdown-to-PDF Diagnostics ===' -ForegroundColor Cyan
Write-Host ''

# 1. Check Pandoc & Typst
$pandocCmd = Get-Command pandoc -ErrorAction SilentlyContinue
if ($pandocCmd) {
    $pandocVer = (& pandoc --version | Select-Object -First 1)
    Add-CheckResult 'Pandoc installed' $true "$pandocVer ($($pandocCmd.Source))"
} else {
    Add-CheckResult 'Pandoc installed' $false 'pandoc not found on PATH'
}

$typstCmd = Get-Command typst -ErrorAction SilentlyContinue
if ($typstCmd) {
    $typstVer = (& typst --version | Select-Object -First 1)
    Add-CheckResult 'Typst installed' $true "$typstVer ($($typstCmd.Source))"
} else {
    Add-CheckResult 'Typst installed' $false 'typst not found on PATH'
}

# 2. Core files & Windows SendTo shortcut
$coreMissing = @($templatePath, $batPath, $ps1Path) | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) }
Add-CheckResult 'Workspace files present' ($coreMissing.Count -eq 0) $(if ($coreMissing.Count -eq 0) { 'kobo-libra.typ, convert-to-kobo.ps1, convert-to-kobo.bat' } else { "Missing: $($coreMissing -join ', ')" })

$sendToLnk = Join-Path $env:APPDATA 'Microsoft\Windows\SendTo\Convert to Kobo PDF.lnk'
if (Test-Path -LiteralPath $sendToLnk -PathType Leaf) {
    try {
        $wsh = New-Object -ComObject WScript.Shell
        $sc = $wsh.CreateShortcut($sendToLnk)
        $targetMatches = [string]::Equals($sc.TargetPath, $batPath, [System.StringComparison]::OrdinalIgnoreCase)
        Add-CheckResult 'Windows SendTo shortcut' $targetMatches "Target: $($sc.TargetPath)"
    } catch {
        Add-CheckResult 'Windows SendTo shortcut' $false "Could not inspect shortcut: $($_.Exception.Message)"
    }
} else {
    Add-CheckResult 'Windows SendTo shortcut' $false "Not found at $sendToLnk"
}

# 3. Pandoc <-> Typst math-symbol compatibility matrix
$tempDir = Join-Path $env:TEMP ("kobo-diag-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tempDir | Out-Null

$mathMatrixMd = Join-Path $tempDir 'math-symbol-matrix.md'
$mathMatrixPdf = Join-Path $tempDir 'math-symbol-matrix.pdf'
@'
# Math Symbol & Layout Compatibility Matrix

Set & relation symbols: $\mathcal{P}_{x_0} \triangleq (x_0 + \operatorname{Im}(S)) \cap \mathbb{R}_{\ge 0}^n$, $\cap \bigcap \sqcap \bigsqcap \cup \bigcup \sqcup \bigsqcup \uplus \biguplus$.

Logic & membership: $\emptyset \varnothing \in \notin \ni \subset \supset \subseteq \supseteq \subsetneq \supsetneq \forall \exists \nexists \neg \land \lor \bigwedge \bigvee \vdash \models$.

Comparisons & arrows: $\le \ge \neq \approx \equiv \cong \sim \simeq \propto \triangleq \doteq \succeq \preceq \implies \iff \to \mapsto \xrightarrow{\lambda_j(x)}$.

Circled & binary operators: $\pm \mp \times \div \cdot \ast \star \circ \bullet \oplus \ominus \otimes \oslash \odot \bigoplus \bigotimes \bigodot \setminus \wr$.

Calculus & delimiters: $\sum \prod \coprod \int \iint \iiint \oint \partial \nabla \infty \hbar \ell \wp \Re \Im \aleph \langle \rangle \lfloor \rfloor \lceil \rceil \| \mid \nmid \parallel \perp \angle \blacksquare$.

Oversized display equation auto-scaling test:

$$H_0^{(d)} = \begin{bmatrix} 1 & m_1 & \cdots & m_d \\ m_1 & m_2 & \cdots & m_{d+1} \\ \vdots & \vdots & \ddots & \vdots \\ m_d & m_{d+1} & \cdots & m_{2d} \end{bmatrix} \succeq 0, \qquad H_1^{(d)} = \begin{bmatrix} m_1 & m_2 & \cdots & m_{d+1} \\ m_2 & m_3 & \cdots & m_{d+2} \\ \vdots & \vdots & \ddots & \vdots \\ m_{d+1} & m_{d+2} & \cdots & m_{2d+1} \end{bmatrix} \succeq 0$$
'@ | Set-Content -Path $mathMatrixMd -Encoding UTF8

$matrixOut = & pandoc $mathMatrixMd -o $mathMatrixPdf --pdf-engine=typst "--include-in-header=$templatePath" 2>&1
$matrixExit = $LASTEXITCODE
$matrixMsg = Format-NativeOutput $matrixOut
if ($matrixExit -eq 0 -and -not $matrixMsg) {
    $geom = Test-PdfGeometry $mathMatrixPdf
    Add-CheckResult 'Math symbol & wide-equation matrix' $geom.Valid $geom.Message
} else {
    Add-CheckResult 'Math symbol & wide-equation matrix' $false "Exit=$matrixExit; $matrixMsg"
}

# 4. End-to-end fixture conversions (via convert-to-kobo.bat + warning check + PDF geometry check)
$fixtures = New-Object System.Collections.Generic.List[string]
foreach ($defaultFixture in @(
    (Join-Path $root 'sample-test.md'),
    (Join-Path $root 'tests\chapter1-benchmark.md')
)) {
    if (Test-Path -LiteralPath $defaultFixture -PathType Leaf) {
        $fixtures.Add($defaultFixture)
    }
}
foreach ($extra in $ExtraFiles) {
    if (-not [string]::IsNullOrWhiteSpace($extra)) {
        $fixtures.Add([System.IO.Path]::GetFullPath($extra.Trim('"')))
    }
}

foreach ($mdFile in $fixtures) {
    $label = [System.IO.Path]::GetFileName($mdFile)
    if (-not (Test-Path -LiteralPath $mdFile -PathType Leaf)) {
        Add-CheckResult "Fixture: $label" $false "File not found: $mdFile"
        continue
    }

    $dir = [System.IO.Path]::GetDirectoryName($mdFile)
    $pdfFile = Join-Path $dir ([System.IO.Path]::GetFileNameWithoutExtension($mdFile) + '.pdf')

    # 4a. Check zero Pandoc/Typst warnings directly
    $warnOut = & pandoc $mdFile -o $pdfFile --pdf-engine=typst "--include-in-header=$templatePath" 2>&1
    $warnExit = $LASTEXITCODE
    $warnText = Format-NativeOutput $warnOut

    # 4b. Run through convert-to-kobo.bat end-to-end
    $batOut = & cmd /c "`"$batPath`" `"$mdFile`" < nul" 2>&1
    $batExit = $LASTEXITCODE
    $batText = Format-NativeOutput $batOut

    if ($warnExit -ne 0 -or $batExit -ne 0) {
        Add-CheckResult "Fixture: $label" $false "Compile failed (pandoc=$warnExit, bat=$batExit): $warnText $batText"
        continue
    }
    if ($warnText) {
        Add-CheckResult "Fixture: $label" $false "Compiled with warnings: $warnText"
        continue
    }

    $geom = Test-PdfGeometry $pdfFile
    Add-CheckResult "Fixture: $label" $geom.Valid "$($geom.Message); 0 warnings"
}

# 5. Error-handling path verification (missing file should exit 1 and display error banner)
$missingMd = Join-Path $tempDir 'intentionally-missing.md'
$errOut = & cmd /c "`"$batPath`" `"$missingMd`" < nul" 2>&1
$errExit = $LASTEXITCODE
$errText = Format-NativeOutput $errOut
$errHandled = ($errExit -ne 0) -and ($errText -match 'Kobo PDF Conversion Failed') -and ($errText -match 'File not found')
Add-CheckResult 'Error-handling path (missing file)' $errHandled "Exit=$errExit; reported missing file banner cleanly"

if (-not $KeepTemp) {
    Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host ''
$failedCount = ($results | Where-Object { $_.Status -eq 'FAIL' }).Count
$passedCount = ($results | Where-Object { $_.Status -eq 'PASS' }).Count
if ($failedCount -eq 0) {
    Write-Host ("ALL {0} DIAGNOSTIC CHECKS PASSED." -f $passedCount) -ForegroundColor Green
    exit 0
} else {
    Write-Host ("{0} PASSED, {1} FAILED." -f $passedCount, $failedCount) -ForegroundColor Red
    exit 1
}
