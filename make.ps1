# Makes a wake word on this PC. First time: installs everything it needs into this folder (.venv, several GB).
#   .\make.ps1 listen "hey robot"      voice samples to check first
#   .\make.ps1 make   "hey robot"      the wake word -> models\hey_robot.onnx
#   .\make.ps1 check  "hey robot" -Model models\hey_robot.onnx    only the check
# -Voices "piper, kokoro" trains with only those voices. All: piper, kokoro, chatterbox (chatterbox has its own .venv-chatterbox).
# listen also shows the similar words it learns to ignore. -Skip "hey rabbit, hey robert" leaves some out, -Skip all leaves out all.
# -Pauses also practises the phrase said slowly, with pauses between the words ("hey... robot").
# -Mine "C:\me.m4a|C:\me2.m4a" also trains with your own recordings: say it 10 times or more in each, with a second of quiet after each.
# Every run first updates to LiveKit's newest trainer. -NoUpdate skips that; -Version 2.2.0 uses that version.
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet("listen", "make", "check")][string]$Command,
    [Parameter(Mandatory, Position = 1)][string]$Phrase,
    [string]$Say = "", [string]$Ignore = "", [string]$Skip = "", [string]$Voices = "", [double]$Clips = 2, [double]$Sensitivity = 0.6, [int]$Steps = 5000, [string]$Model = "", [string]$Mine = "",
    [switch]$Pauses, [switch]$NoUpdate, [string]$Version = ""
)
$ErrorActionPreference = "Stop"
if ($Model) { $Model = (Resolve-Path $Model).Path }
if ($Mine) { $Mine = @($Mine.Split("|") | ForEach-Object { (Resolve-Path -LiteralPath $_.Trim()).Path }) -join "|" }
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"

# Only one at a time: two would fill the graphics card and use the same files. Windows lets go of this file when it ends.
if ($Command -ne "check" -or -not $NoUpdate) {
    New-Item -ItemType Directory -Force data | Out-Null
    try { $busy = [IO.File]::Open("$PSScriptRoot\data\busy.lock", "OpenOrCreate", "ReadWrite", "None") }
    catch { Write-Host "error: A wake word is already being made on this PC. Wait until it is done."; exit 1 }
}

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = Get-Item "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe" -ErrorAction SilentlyContinue }      # just installed
if (-not $uv) {
    Write-Host "This needs uv, a free tool that installs Python programs. Install it, open a new PowerShell window, then run this again:"
    Write-Host "  winget install astral-sh.uv" -ForegroundColor Cyan
    exit 1
}
# uv pip install, with what it downloads right now as "Now: ..." lines. The window (app) shows those.
function Install-Packages {
    $ErrorActionPreference = "Continue"      # uv writes everything to the error output, also when all is well
    $busy = [ordered]@{}
    # --torch-backend=auto: the PyTorch for this PC's graphics card (the normal one for Windows can't use it)
    & $uv pip install --torch-backend=auto @args 2>&1 | ForEach-Object {
        $line = "$_"
        if ($line -match "^\s*Downloading (\S+) \((.+)\)") { $busy[$Matches[1]] = $Matches[2] }
        elseif ($line -match "^\s*Downloaded (\S+)") { $busy.Remove($Matches[1]) }
        elseif ($line -match "^Prepared ") { Write-Host "Now: Installing what was downloaded"; return }
        else {
            if ($line -notmatch "^(Using|Resolved|Installed|Uninstalled|Audited|Checked) |^\s+(Building|Built) |^ [-+~] ") { [Console]::Error.WriteLine($line) }
            return
        }
        if ($busy.Count) { $first = @($busy.Keys)[0]; Write-Host "Now: Downloading $first ($($busy[$first]))$(if ($busy.Count -gt 1) { " and $($busy.Count - 1) more" })" }
    }
}
$python = ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    & $uv venv --python 3.13 .venv
    if ($LASTEXITCODE) { exit 1 }
    $NoUpdate = $false
}
if ($Version -or -not $NoUpdate) {
    Write-Host "Now: Checking for a new version of LiveKit's trainer"
    $trainer = if ($Version) { "livekit-wakeword[train]==$Version" } else { "livekit-wakeword[train]" }
    Install-Packages --python $python --upgrade-package livekit-wakeword --upgrade-package livekit-wakeword-bench $trainer piper-tts kokoro-onnx
    if ($LASTEXITCODE) {
        if ($Version) { exit 1 }
        Write-Host "Couldn't update (no internet?). Going on with what is installed." -ForegroundColor Yellow
    }
}
if (-not $Voices -and -not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { $Voices = "piper, kokoro" }      # Chatterbox would take hours
$chatter = ".venv-chatterbox\Scripts\python.exe"
if ($Command -ne "check" -and (-not $Voices -or $Voices -match "chatterbox") -and -not (Test-Path ".venv-chatterbox\ready.txt")) {
    Write-Host "Now: Getting Chatterbox (only the first time)"
    & $uv venv --quiet --clear --python 3.13 .venv-chatterbox
    # setuptools: its watermark needs pkg_resources, which newer ones don't have
    if (-not $LASTEXITCODE) { Install-Packages --python $chatter chatterbox-tts==0.1.7 "setuptools<81" }
    if ($LASTEXITCODE) { Write-Host "error: Chatterbox could not be installed. Check your internet connection, or leave it out."; exit 1 }
    Set-Content ".venv-chatterbox\ready.txt" "0.1.7" -Encoding ascii
}
$more = @("--say=$Say", "--voices=$Voices", "--ignore=$Ignore", "--skip=$Skip", "--clips=$($Clips.ToString([cultureinfo]::InvariantCulture))", "--sensitivity=$($Sensitivity.ToString([cultureinfo]::InvariantCulture))", "--steps=$Steps", "--model=$Model", "--mine=$Mine")
if ($Pauses) { $more += "--pauses" }
& $python maker.py $Command $Phrase @more
exit $LASTEXITCODE
