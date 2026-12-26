# Makes a wake word on this PC. First time: installs everything it needs into this folder (.venv, several GB).
#   .\make.ps1 listen "hey robot"      voice samples to check first
#   .\make.ps1 make   "hey robot"      the wake word -> models\hey_robot.onnx
#   .\make.ps1 check  "hey robot" -Model models\hey_robot.onnx    only the check
# Every run first updates to LiveKit's newest trainer. -NoUpdate skips that; -Version 2.2.0 uses that version.
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet("listen", "make", "check")][string]$Command,
    [Parameter(Mandatory, Position = 1)][string]$Phrase,
    [string]$Say = "", [string]$Ignore = "", [double]$Clips = 2, [double]$Sensitivity = 0.4, [int]$Steps = 5000, [string]$Model = "",
    [switch]$NoUpdate, [string]$Version = ""
)
$ErrorActionPreference = "Stop"
if ($Model) { $Model = (Resolve-Path $Model).Path }
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = Get-Item "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe" -ErrorAction SilentlyContinue }      # just installed
if (-not $uv) {
    Write-Host "This needs uv, a free tool that installs Python programs. Install it, open a new PowerShell window, then run this again:"
    Write-Host "  winget install astral-sh.uv" -ForegroundColor Cyan
    exit 1
}
$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    & $uv venv --python 3.13 .venv
    if ($LASTEXITCODE) { exit 1 }
    $NoUpdate = $false
}
if ($Version -or -not $NoUpdate) {
    Write-Host "Getting LiveKit's trainer..."
    $trainer = if ($Version) { "livekit-wakeword[train]==$Version" } else { "livekit-wakeword[train]" }
    # --torch-backend=auto: the PyTorch for this PC's graphics card (the normal one for Windows can't use it)
    & $uv pip install --quiet --python $python --torch-backend=auto --upgrade-package livekit-wakeword --upgrade-package livekit-wakeword-bench $trainer piper-tts kokoro-onnx
    if ($LASTEXITCODE) {
        if ($Version) { exit 1 }
        Write-Host "Couldn't update (no internet?). Going on with what is installed." -ForegroundColor Yellow
    }
}
$more = @("--say=$Say", "--ignore=$Ignore", "--clips=$($Clips.ToString([cultureinfo]::InvariantCulture))", "--sensitivity=$($Sensitivity.ToString([cultureinfo]::InvariantCulture))", "--steps=$Steps", "--model=$Model")
& $python maker.py $Command $Phrase @more
exit $LASTEXITCODE
