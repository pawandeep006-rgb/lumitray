param(
    [switch]$EnableAutostart
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
$VenvPythonW = Join-Path $Venv "Scripts\pythonw.exe"

if (-not (Test-Path $VenvPython)) {
    $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($PyLauncher) {
        & $PyLauncher.Source -3 -m venv $Venv
    } else {
        $Python = Get-Command python -ErrorAction Stop
        & $Python.Source -m venv $Venv
    }
}

& $VenvPython -m pip install --upgrade "$ProjectRoot"
if ($LASTEXITCODE -ne 0) {
    throw "LumiTray installation failed"
}

$Shell = New-Object -ComObject WScript.Shell
$StartMenu = [Environment]::GetFolderPath("Programs")
$Shortcut = $Shell.CreateShortcut((Join-Path $StartMenu "LumiTray.lnk"))
$Shortcut.TargetPath = $VenvPythonW
$Shortcut.Arguments = "-m lumitray tray"
$Shortcut.WorkingDirectory = $ProjectRoot
$Shortcut.Description = "Privacy-preserving automatic laptop brightness"
$Shortcut.WindowStyle = 7
$Shortcut.Save()

if ($EnableAutostart) {
    $Startup = [Environment]::GetFolderPath("Startup")
    $StartupShortcut = $Shell.CreateShortcut((Join-Path $Startup "LumiTray.lnk"))
    $StartupShortcut.TargetPath = $VenvPythonW
    $StartupShortcut.Arguments = "-m lumitray tray"
    $StartupShortcut.WorkingDirectory = $ProjectRoot
    $StartupShortcut.WindowStyle = 7
    $StartupShortcut.Save()
}

Write-Host "LumiTray installed successfully."
Write-Host "Start it from the Start Menu or run: $VenvPython -m lumitray tray"
Write-Host "Hardware check: $VenvPython -m lumitray brightness-test --delta 5"
