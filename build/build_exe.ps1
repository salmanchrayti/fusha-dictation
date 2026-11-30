# Build Fusha Dictation Lite/Offline EXEs and optional Inno Setup installers.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.
# Usage: .\build\build_exe.ps1 -Edition All [-OneFile] [-BuildInstaller]
[CmdletBinding()]
param(
    [ValidateSet("Lite", "Offline", "All")]
    [string]$Edition = "Lite",
    [switch]$OneFile,
    [switch]$BuildInstaller
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if ($PSVersionTable.PSVersion -lt [version]"5.1") {
    throw "Windows PowerShell 5.1 or newer is required."
}

$python = Get-Command python -ErrorAction Stop
& $python.Source -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if ($LASTEXITCODE -ne 0) { throw "Python 3.10 or newer is required." }

if (-not (Test-Path "assets/icon.ico")) {
    & $python.Source tools/make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }
}

$editions = if ($Edition -eq "All") { @("Lite", "Offline") } else { @($Edition) }

function Find-ISCC {
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $programFilesX86 = [Environment]::GetFolderPath("ProgramFilesX86")
    $programFiles = [Environment]::GetFolderPath("ProgramFiles")
    foreach ($path in @(
        (Join-Path $programFilesX86 "Inno Setup 6\ISCC.exe"),
        (Join-Path $programFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )) {
        if ($path -and (Test-Path $path)) { return $path }
    }
    return $null
}

foreach ($ed in $editions) {
    $edLower = $ed.ToLowerInvariant()
    $env:FUSHA_EDITION = $edLower
    if ($OneFile) { $env:FUSHA_ONEFILE = "1" } else { $env:FUSHA_ONEFILE = "0" }
    $distName = if ($edLower -eq "offline") { "FushaDictation-Offline" } else { "FushaDictation-Lite" }
    $distPath = Join-Path (Get-Location) "dist\$distName"
    $installerPath = Join-Path (Get-Location) "dist\FushaDictation-$ed-Setup.exe"

    # لا تسمح ببقاء ملفات قديمة قد توحي بأن البناء الجديد نجح.
    if (Test-Path $distPath) { Remove-Item -LiteralPath $distPath -Recurse -Force }
    if ($BuildInstaller -and (Test-Path $installerPath)) { Remove-Item -LiteralPath $installerPath -Force }

    Write-Host "=== Building Fusha Dictation ($ed) ==="
    & $python.Source -m PyInstaller build/fusha_dictation.spec --noconfirm --clean --workpath ".pyi-work\$edLower" --distpath dist
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed for $ed (exit code $LASTEXITCODE)." }

    $exePath = Join-Path $distPath "FushaDictation.exe"
    if (-not (Test-Path $exePath -PathType Leaf)) { throw "Build reported success, but the expected executable is missing: $exePath" }
    if ((Get-Item $exePath).Length -lt 1MB) { throw "The generated executable is unexpectedly small: $exePath" }

    # فحص تشغيل صامت مناسب لنسخة Windows GUI التي لا تملك نافذة طرفية.
    & $exePath --build-smoke-test
    if ($LASTEXITCODE -ne 0) { throw "Executable smoke test failed for $ed (exit code $LASTEXITCODE)." }

    if ($BuildInstaller) {
        if ($OneFile) { throw "Inno Setup installer expects folder mode (omit -OneFile)." }
        $iscc = Find-ISCC
        if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) not found. Install Inno Setup 6 first." }
        & $iscc "/DEdition=$ed" "build\installer.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup build failed for $ed (exit code $LASTEXITCODE)." }
        if (-not (Test-Path $installerPath -PathType Leaf)) { throw "Installer build reported success, but the installer is missing: $installerPath" }
        if ((Get-Item $installerPath).Length -lt 1MB) { throw "The generated installer is unexpectedly small: $installerPath" }
    }
}

Write-Host "Build completed."
