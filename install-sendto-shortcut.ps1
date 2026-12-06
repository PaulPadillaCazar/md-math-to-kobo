<#
.SYNOPSIS
    Installs or removes the Windows "Send to" shortcut for converting Markdown files to Kobo Libra PDFs.
.DESCRIPTION
    Creates a Windows Explorer "Send to" shortcut (.lnk) inside %APPDATA%\Microsoft\Windows\SendTo
    pointing to convert-to-kobo.bat in the same directory as this script. Once installed, you can
    right-click one or more .md files in File Explorer -> Show more options -> Send to -> Convert to Kobo PDF.
.PARAMETER ShortcutName
    Display name for the Windows "Send to" menu entry (without the .lnk extension).
    Defaults to "Convert to Kobo PDF".
.PARAMETER Uninstall
    Removes the specified shortcut from %APPDATA%\Microsoft\Windows\SendTo if it exists.
.EXAMPLE
    .\install-sendto-shortcut.ps1
    Installs "Convert to Kobo PDF.lnk" in the current user's Windows SendTo folder.
.EXAMPLE
    .\install-sendto-shortcut.ps1 -ShortcutName "Kobo Math PDF"
    Installs the SendTo shortcut under a custom menu label.
.EXAMPLE
    .\install-sendto-shortcut.ps1 -Uninstall
    Removes "Convert to Kobo PDF.lnk" from the Windows SendTo folder.
#>
param(
    [string]$ShortcutName = 'Convert to Kobo PDF',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

$targetBat = Join-Path $PSScriptRoot 'convert-to-kobo.bat'
$sendToDir = Join-Path $env:APPDATA 'Microsoft\Windows\SendTo'
$lnkPath = Join-Path $sendToDir ($ShortcutName + '.lnk')

if ($Uninstall) {
    if (Test-Path -LiteralPath $lnkPath -PathType Leaf) {
        Remove-Item -LiteralPath $lnkPath -Force
        Write-Host "Removed SendTo shortcut: $lnkPath" -ForegroundColor Yellow
    } else {
        Write-Host "SendTo shortcut not found (nothing to remove): $lnkPath"
    }
    exit 0
}

if (-not (Test-Path -LiteralPath $targetBat -PathType Leaf)) {
    Write-Error "Launcher batch file not found: $targetBat"
    exit 1
}

if (-not (Test-Path -LiteralPath $sendToDir -PathType Container)) {
    New-Item -ItemType Directory -Force -Path $sendToDir | Out-Null
}

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($lnkPath)
$shortcut.TargetPath = $targetBat
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = 'Convert Markdown files to Kobo Libra B&W PDF'
$shortcut.Save()

Write-Host "Installed SendTo shortcut: $lnkPath" -ForegroundColor Green
Write-Host "Target: $targetBat"
exit 0
