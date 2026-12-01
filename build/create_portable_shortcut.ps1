# Creates a Desktop shortcut for this portable folder. No installation or registry changes.
[CmdletBinding()]
param([string]$ShortcutName = "Fusha Dictation Portable")
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$exe = Join-Path $root "FushaDictation.exe"
$iconCandidates = @((Join-Path $root "assets\icon.ico"), (Join-Path $root "_internal\assets\icon.ico"))
$icon = $iconCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "FushaDictation.exe was not found beside this script." }
if (-not (Test-Path -LiteralPath $icon -PathType Leaf)) { throw "assets\icon.ico was not found. The portable bundle may be incomplete." }
$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$shortcutPath = Join-Path $desktop ($ShortcutName + ".lnk")
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcutPath)
$link.TargetPath = $exe
$link.WorkingDirectory = $root
$link.IconLocation = "$icon,0"
$link.Description = "Fusha Dictation — portable"
$link.Save()
Write-Host "Desktop shortcut created: $shortcutPath" -ForegroundColor Green
