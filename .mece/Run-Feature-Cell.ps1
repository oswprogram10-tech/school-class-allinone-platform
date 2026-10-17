[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidatePattern('^[A-Z0-9]+(?:-[A-Z0-9]+)*$')]
    [string] $CellId
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$cellDirectory = Join-Path (Join-Path $PSScriptRoot 'cells') $CellId
$taskPath = Join-Path $cellDirectory 'TASK.md'
$inputPath = Join-Path $cellDirectory 'INPUT.txt'
$wavePath = Join-Path $PSScriptRoot 'WAVE.md'
$reportPath = Join-Path $cellDirectory 'REPORT.md'
$opencode = Get-Command 'opencode.cmd' -ErrorAction SilentlyContinue
if (-not $opencode) { $opencode = Get-Command 'opencode' -ErrorAction SilentlyContinue }
if (-not $opencode) { throw 'OpenCode CLI is not on PATH. Install or expose the user-owned CLI, then retry.' }
if (-not (Test-Path -LiteralPath $taskPath -PathType Leaf)) { throw "Cell task not found: $taskPath" }
if (-not (Test-Path -LiteralPath $inputPath -PathType Leaf)) { throw "Cell input not found: $inputPath" }
if (-not (Test-Path -LiteralPath $wavePath -PathType Leaf)) { throw "Active MECE wave not found: $wavePath" }
if (Test-Path -LiteralPath $reportPath) { throw "Refusing to overwrite the existing cell report: $reportPath" }

$waveText = Get-Content -LiteralPath $wavePath -Raw -Encoding UTF8
$taskText = Get-Content -LiteralPath $taskPath -Raw -Encoding UTF8
$inputText = Get-Content -LiteralPath $inputPath -Raw -Encoding UTF8
$runRoot = Join-Path $PSScriptRoot 'runs'
$runDirectory = Join-Path $runRoot ((Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + $CellId)
$null = New-Item -ItemType Directory -Path $runDirectory -Force:$false
$logPath = Join-Path $runDirectory 'opencode.jsonl'
$prompt = @"
The following active MECE wave and cell task are the complete, current authorization for this run. Follow them exactly. Do not infer a different task from historical cells, reports, synthesis, or prior sessions.

Active wave:
$waveText

Cell task:
$taskText

Cell input:
$inputText

When finished, return a concise confirmation containing the cell ID and result. The required report must exist at its exact approved path. Do not take any action outside the permissions in the project configuration.
"@

Push-Location -LiteralPath $projectRoot
try {
    $lines = @(& $opencode.Source run --standalone --format json --model 'opencode/deepseek-v4.1-flash-free' $prompt 2>&1)
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
$lines | Set-Content -LiteralPath $logPath -Encoding UTF8
if ($exitCode -ne 0) { throw "OpenCode exited with code $exitCode. Inspect the run log: $logPath" }
if (-not (Test-Path -LiteralPath $reportPath -PathType Leaf)) { throw "OpenCode returned without creating the cell report. Inspect: $logPath" }
$report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8
foreach ($requiredLine in @("CELL=$CellId", "INPUT=.mece/cells/$CellId/INPUT.txt")) {
    if ($report -notmatch [regex]::Escape($requiredLine)) { throw "Cell $CellId report is missing the required text '$requiredLine': $reportPath" }
}

[pscustomobject]@{ Cell = $CellId; ExitCode = $exitCode; Report = $reportPath; Log = $logPath }
