<#
.SYNOPSIS
    Converts one or more Markdown (.md) files into Kobo Libra B&W sized PDFs using Pandoc and Typst.
.DESCRIPTION
    Refreshes Machine and User PATH entries, switches into each source file's directory so relative
    assets resolve, and runs Pandoc with the Typst PDF engine and kobo-libra.typ header template.
    Each generated PDF is saved alongside its source Markdown file. Exits silently (0) on success;
    displays Pandoc/Typst diagnostics and pauses for user input before exiting (1) on failure.
.PARAMETER InputFiles
    One or more Markdown file paths (.md, .markdown, .mdown, .mkd) to convert.
.EXAMPLE
    .\convert-to-kobo.ps1 "C:\path\to\notes\Chapter 1.md"
    Converts a single Markdown file to Chapter 1.pdf in the same folder.
.EXAMPLE
    .\convert-to-kobo.ps1 "C:\path\to\notes\Chapter 1.md" "C:\path\to\notes\Chapter 2.md"
    Converts multiple Markdown files in one invocation.
.EXAMPLE
    .\convert-to-kobo.bat "C:\path\to\notes\Chapter 1.md"
    Invokes the converter through the Windows Explorer / SendTo batch wrapper.
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$InputFiles
)

$ErrorActionPreference = 'Continue'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = $utf8NoBom } catch {}
$OutputEncoding = $utf8NoBom

# Ensure Machine and User PATH entries (including newly installed Pandoc/Typst) are loaded
$machinePath = [System.Environment]::GetEnvironmentVariable('Path', 'Machine')
$userPath = [System.Environment]::GetEnvironmentVariable('Path', 'User')
$combinedPath = @($machinePath, $userPath) -join ';'
if ($combinedPath) {
    $env:Path = $combinedPath
}

$templatePath = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'kobo-libra.typ'))
$errors = New-Object System.Collections.Generic.List[string]

function Pause-OnError {
    param([string[]]$Messages)
    Write-Host ''
    Write-Host '=== Kobo PDF Conversion Failed ===' -ForegroundColor Red
    foreach ($msg in $Messages) {
        Write-Host $msg -ForegroundColor Yellow
    }
    Write-Host ''
    if ([Environment]::UserInteractive) {
        try {
            [void](Read-Host 'Press Enter to exit')
        } catch {
            # Fallback if stdin is not interactive
        }
    }
}

if (-not $InputFiles -or $InputFiles.Count -eq 0) {
    Pause-OnError -Messages @('No input Markdown (.md) files were provided.', 'Usage: convert-to-kobo.bat "<file1.md>" ["<file2.md>" ...]')
    exit 1
}

if (-not (Test-Path -LiteralPath $templatePath -PathType Leaf)) {
    Pause-OnError -Messages @("Template file not found: $templatePath")
    exit 1
}

if (-not (Get-Command pandoc -ErrorAction SilentlyContinue)) {
    Pause-OnError -Messages @('pandoc was not found on PATH. Install it with: winget install --exact --id JohnMacFarlane.Pandoc')
    exit 1
}

if (-not (Get-Command typst -ErrorAction SilentlyContinue)) {
    Pause-OnError -Messages @('typst was not found on PATH. Install it with: winget install --exact --id Typst.Typst')
    exit 1
}

foreach ($rawPath in $InputFiles) {
    if ([string]::IsNullOrWhiteSpace($rawPath)) {
        continue
    }

    try {
        $fullPath = [System.IO.Path]::GetFullPath($rawPath.Trim('"'))
    } catch {
        $errors.Add("Invalid file path '$rawPath': $($_.Exception.Message)")
        continue
    }

    if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        $errors.Add("File not found: $fullPath")
        continue
    }

    $ext = [System.IO.Path]::GetExtension($fullPath)
    if ($ext -notin @('.md', '.markdown', '.mdown', '.mkd')) {
        $errors.Add("Skipped non-Markdown file: $fullPath")
        continue
    }

    $sourceDir = [System.IO.Path]::GetDirectoryName($fullPath)
    $baseName = [System.IO.Path]::GetFileNameWithoutExtension($fullPath)
    $outputPdf = Join-Path $sourceDir ($baseName + '.pdf')

    $pushed = $false
    try {
        Push-Location -LiteralPath $sourceDir
        $pushed = $true

        $pandocOutput = & pandoc $fullPath -o $outputPdf --pdf-engine=typst "--include-in-header=$templatePath" 2>&1
        $exitCode = $LASTEXITCODE

        if ($exitCode -ne 0) {
            $lines = foreach ($item in $pandocOutput) {
                if ($item -is [System.Management.Automation.ErrorRecord]) {
                    $item.Exception.Message
                } else {
                    "$item"
                }
            }
            $details = ($lines -join [Environment]::NewLine).Trim()
            if (-not $details) {
                $details = "Pandoc exited with code $exitCode."
            }
            $errors.Add("Failed converting '$fullPath':`n$details")
        }
    } catch {
        $errors.Add("Unexpected error converting '$fullPath': $($_.Exception.Message)")
    } finally {
        if ($pushed) {
            Pop-Location
        }
    }
}

if ($errors.Count -gt 0) {
    Pause-OnError -Messages $errors.ToArray()
    exit 1
}

exit 0
