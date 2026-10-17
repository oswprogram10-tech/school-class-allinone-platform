[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$wavePath = Join-Path $PSScriptRoot 'WAVE.md'
if (-not (Test-Path -LiteralPath $wavePath -PathType Leaf)) { throw 'MECE wave definition is missing.' }
$cells = @('SMOKE-A', 'SMOKE-B')
foreach ($cell in $cells) {
    foreach ($relativePath in @("cells/$cell/TASK.md", "cells/$cell/INPUT.txt")) {
        if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $relativePath) -PathType Leaf)) { throw "Required smoke-test file is missing: .mece/$relativePath" }
    }
    if (Test-Path -LiteralPath (Join-Path (Join-Path $PSScriptRoot "cells/$cell") 'REPORT.md')) { throw "Refusing to overwrite a prior smoke report for $cell. Archive the prior test run explicitly before retrying." }
}

$results = @()
foreach ($cell in $cells) {
    $result = & (Join-Path $PSScriptRoot 'Run-Cell.ps1') -CellId $cell
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "Smoke cell $cell failed with exit code $LASTEXITCODE." }
    $results += $result
}

$synthesisPath = Join-Path $PSScriptRoot 'SYNTHESIS.md'
if (Test-Path -LiteralPath $synthesisPath) { throw "Refusing to overwrite an existing synthesis: $synthesisPath" }
$authSummary = @(& opencode.cmd auth list 2>&1)
$authCode = $LASTEXITCODE
if ($authCode -ne 0) { throw 'Could not verify the OpenCode saved-account listing.' }
$authText = $authSummary -join [Environment]::NewLine
$credentialVisible = $authText -match '(?im)^\s*OpenCode Console\s+Personal\s+stored\s*$'
if (-not $credentialVisible) { throw 'The previously observed OpenCode Console Personal credential no longer appears in the account list.' }

$cellEvidence = $results | ForEach-Object { '- {0}: exit code {1}; verified report {2}; log {3}' -f $_.Cell, $_.ExitCode, $_.Report, $_.Log }
$contentLines = @(
    '# MECE smoke-test synthesis'
    ''
    "- Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss K')"
    "- Project: $projectRoot"
    "- OpenCode CLI: $(& opencode.cmd --version)"
    '- Saved account: OpenCode Console Personal (stored; no credential material copied into this repository)'
    '- Model request: completed through opencode/deepseek-v4.1-flash-free when both cell reports and successful exit codes are present below.'
    '- Boundary: two sequential cells used synthetic input and had permission only for their own report. Project source and data were outside the writable set.'
    ''
    '## Results'
    ''
    $cellEvidence
    ''
    '## MECE checks'
    ''
    '- Both reports contain their cell ID, owned input path, and RESULT=5.'
    '- The cells have disjoint input and report ownership and were run sequentially.'
    '- Existing project source and user data were not assigned to either cell.'
    ''
    '## Conclusion'
    ''
    'The scripted Codex-to-OpenCode handoff and authenticated model response succeeded for this installation. This does not enable automatic OpenCode discovery as a native Codex subagent; start approved cells with .mece/Run-Cell.ps1.'
)
$content = $contentLines -join [Environment]::NewLine
$content | Set-Content -LiteralPath $synthesisPath -Encoding UTF8
[pscustomobject]@{ Status = 'PASS'; Cells = $results; Synthesis = $synthesisPath }



