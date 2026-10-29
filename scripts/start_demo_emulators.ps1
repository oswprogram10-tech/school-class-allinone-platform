<#
.SYNOPSIS
  Starts the demo-think-grow Firebase emulators needed by the live game E2E.

.DESCRIPTION
  Auth (9099), Firestore (8085), and Storage (9199) are started from
  cloud/firebase.json. Only the local demo project is used.

  A listening port is reused only when its process tree can be identified as a
  Firebase emulator for demo-think-grow and the service-specific probe answers.
  An unknown listener is reported and left untouched.

  Every run gets its own RunId and state file under
  %TEMP%\thinkgrow-emulators\state, even when it only reuses emulators that are
  already running. -Stop requires exactly one RunId or StateFile and stops only
  processes recorded in that state file whose PID, start time, and command line
  still match. -StopAll is a separate, explicit command for every state file in
  the selected state directory; it never stops an arbitrary port owner and
  never kills every Firebase CLI process.

  If another emulator set already owns the hub/logging ports, a throwaway
  config outside the repository is used so a second Firebase CLI can coexist.
  Nothing is written inside the repository and no package is installed.

.PARAMETER TimeoutSeconds
  How long to wait for the missing ports before printing the emulator log.

.PARAMETER Stop
  Stops one run selected by -RunId or -StateFile. Without a target it exits 2.

.PARAMETER StopAll
  Explicitly stops every state file in -StateDir. Cannot be combined with
  -Stop, -RunId, or -StateFile.

.PARAMETER RunId
  Identifier used to name this run's state file. Generated when omitted.

.PARAMETER StateFile
  Explicit state file path. For -Stop it selects the run; for a start it sets
  the file to write.

.PARAMETER StateDir
  Directory containing per-run state files. Defaults to
  %TEMP%\thinkgrow-emulators\state.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -Stop -RunId 20261030-120000-abcdef

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -StopAll
#>
[CmdletBinding()]
param(
  [int]$TimeoutSeconds = 120,
  [switch]$Stop,
  [switch]$StopAll,
  [string]$RunId,
  [string]$StateFile,
  [string]$StateDir = (Join-Path $env:TEMP 'thinkgrow-emulators\state')
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Project = 'demo-think-grow'
$Ports = [ordered]@{ auth = 9099; firestore = 8085; storage = 9199 }
$StateDir = [IO.Path]::GetFullPath($StateDir)
$RunRoot = Split-Path -Parent $StateDir
$Cli = Join-Path $Root 'cloud\node_modules\.bin\firebase.cmd'
if (-not (Test-Path $Cli)) {
  $command = Get-Command firebase -ErrorAction SilentlyContinue
  if (-not $command) { throw 'firebase CLI not found. Install firebase-tools or run from cloud/ with its local node_modules.' }
  $Cli = $command.Source
}

function Test-Port([int]$Port) {
  $client = New-Object System.Net.Sockets.TcpClient
  try {
    $async = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    if (-not $async.AsyncWaitHandle.WaitOne(400)) { return $false }
    $client.EndConnect($async)
    return $true
  } catch {
    return $false
  } finally {
    $client.Close()
  }
}

function Get-FreePort([int]$Start) {
  for ($port = $Start; $port -lt $Start + 100; $port++) {
    if (-not (Test-Port $port)) { return $port }
  }
  throw "no free port near $Start"
}

function Get-ProcessInfo([int]$ProcessId) {
  Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
}

function Test-FirebaseEmulatorTree([int]$ProcessId) {
  # Walks up to five ancestors. A Firebase CLI emulators:start process for the
  # synthetic project must be in the chain; emulator workers are children of it.
  $chain = @()
  $current = $ProcessId
  for ($depth = 0; $depth -lt 6 -and $current; $depth++) {
    $info = Get-ProcessInfo $current
    if (-not $info) { break }
    $chain += $info
    $current = [int]$info.ParentProcessId
  }
  foreach ($info in $chain) {
    $line = [string]$info.CommandLine
    if ($line -match 'firebase(\.js)?["'']?\s+emulators:start' -and
        $line -match ('--project[=\s]+["'']?' + [regex]::Escape($Project) + '["'']?(\s|$)')) {
      return [pscustomobject]@{ verified = $true; cli = $info; chain = $chain }
    }
  }
  return [pscustomobject]@{ verified = $false; cli = $null; chain = $chain }
}

function Test-ServiceProbe([string]$Service, [int]$Port) {
  $url = switch ($Service) {
    'auth'      { "http://127.0.0.1:$Port/emulator/v1/projects/$Project/config" }
    'firestore' { "http://127.0.0.1:$Port/" }
    'storage'   { "http://127.0.0.1:$Port/" }
  }
  try {
    $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 4 -ErrorAction Stop
    $body = [string]$response.Content
    switch ($Service) {
      'auth'      { return ($response.StatusCode -eq 200 -and $body -match 'signIn|emailPrivacy') }
      'firestore' { return ($response.StatusCode -eq 200 -and $body -notmatch 'signIn') }
      # The storage emulator answers 501 (Not Implemented) at the root. Any HTTP
      # status still proves an HTTP service answered inside the verified tree.
      'storage'   { return ($response.StatusCode -ge 200 -and $response.StatusCode -lt 600) }
    }
  } catch {
    $status = $_.Exception.Response.StatusCode.value__
    if ($Service -eq 'storage' -and $status -and $status -lt 600) { return $true }
  }
  return $false
}

function Get-EmulatorOwners([int]$Port) {
  @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -and $_ -ne $PID })
}

function Test-PortIdentity([string]$Service, [int]$Port) {
  $owners = Get-EmulatorOwners $Port
  if (-not $owners.Count) { return [pscustomobject]@{ state = 'free'; detail = 'not listening' } }
  $reasons = @()
  foreach ($owner in $owners) {
    $tree = Test-FirebaseEmulatorTree $owner
    if (-not $tree.verified) {
      $info = Get-ProcessInfo $owner
      $reasons += "pid $owner ($($info.Name)) is not a firebase emulators:start tree for $Project"
      continue
    }
    if (-not (Test-ServiceProbe $Service $Port)) {
      $reasons += "pid $owner answered but did not look like the $Service emulator"
      continue
    }
    return [pscustomobject]@{
      state = 'verified'; detail = "pid $owner, cli pid $($tree.cli.ProcessId), project $Project"
      owner = $owner
    }
  }
  return [pscustomobject]@{ state = 'conflict'; detail = ($reasons -join '; ') }
}

function Stop-OwnedProcess([int]$ProcessId, [datetime]$StartTime, [string]$CommandLine) {
  $current = Get-ProcessInfo $ProcessId
  if (-not $current) { return 'already-exited' }
  $actualStart = (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue).StartTime
  if (-not $actualStart -or [math]::Abs(($actualStart - $StartTime).TotalSeconds) -gt 3) {
    return 'pid-reused'
  }
  if ([string]$current.CommandLine -ne $CommandLine) { return 'command-mismatch' }
  & taskkill.exe /PID $ProcessId /T /F 2>&1 | Out-Null
  Start-Sleep -Milliseconds 400
  if (Get-ProcessInfo $ProcessId) { return 'stop-failed' }
  return 'stopped'
}

function Get-RecordedProcesses($State) {
  # Version 3 state files list every process this run started. Version 2 files
  # recorded a single pid; they remain readable when selected explicitly.
  $rows = @()
  if ($null -ne $State.started) {
    foreach ($row in @($State.started)) {
      if ($null -ne $row -and $row.pid) { $rows += $row }
    }
  }
  if (-not $rows.Count -and $State.pid) {
    $rows += [pscustomobject]@{ pid = $State.pid; startedAt = $State.startedAt; commandLine = $State.commandLine }
  }
  return ,$rows
}

function Stop-RecordedState([string]$Path) {
  $label = [IO.Path]::GetFileNameWithoutExtension($Path)
  if (-not (Test-Path -LiteralPath $Path)) {
    return [pscustomobject]@{ found = $false; settled = $false; lines = @("state file not found: $Path") }
  }
  try {
    $state = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
  } catch {
    return [pscustomobject]@{ found = $true; settled = $false
      lines = @("${label}: unreadable state ($($_.Exception.Message)); left untouched") }
  }
  if ($state.runId) { $label = [string]$state.runId }
  $rows = Get-RecordedProcesses $state
  if (-not $rows.Count) {
    Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    return [pscustomobject]@{ found = $true; settled = $true
      lines = @("${label}: did not start an emulator process; state file removed") }
  }
  $lines = @()
  $settled = $true
  foreach ($row in $rows) {
    try {
      $startTime = [datetime]::Parse([string]$row.startedAt, [Globalization.CultureInfo]::InvariantCulture)
    } catch {
      $lines += "$label (pid $($row.pid)): invalid start time; left untouched"
      $settled = $false
      continue
    }
    $result = Stop-OwnedProcess -ProcessId ([int]$row.pid) -StartTime $startTime -CommandLine ([string]$row.commandLine)
    if ($result -eq 'stopped' -or $result -eq 'already-exited') {
      $lines += "$label (pid $($row.pid)): $result"
    } else {
      $lines += "$label (pid $($row.pid)): $result; left untouched"
      $settled = $false
    }
  }
  if ($settled) { Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue }
  return [pscustomobject]@{ found = $true; settled = $settled; lines = $lines }
}

if ($Stop -and $StopAll) {
  Write-Host '-Stop selects one RunId/StateFile; -StopAll stops every recorded run. Use one, not both.' -ForegroundColor Red
  exit 2
}

if ($StopAll) {
  if ($RunId -or $StateFile) {
    Write-Host '-StopAll cannot be combined with -RunId or -StateFile.' -ForegroundColor Red
    exit 2
  }
  if (-not (Test-Path -LiteralPath $StateDir)) {
    Write-Host 'No emulators recorded by this script were found.'
    exit 0
  }
  $lines = @()
  foreach ($file in Get-ChildItem -LiteralPath $StateDir -Filter '*.json' -File) {
    $lines += (Stop-RecordedState $file.FullName).lines
  }
  if ($lines.Count) { Write-Host ($lines -join [Environment]::NewLine) }
  else { Write-Host 'No emulators recorded by this script were found.' }
  exit 0
}

if ($Stop) {
  if (-not $RunId -and -not $StateFile) {
    Write-Host 'Refusing an unscoped -Stop. Select one run with -RunId <id> or -StateFile <path>, or use -StopAll explicitly.' -ForegroundColor Red
    Write-Host "state directory: $StateDir"
    exit 2
  }
  if ($RunId -and $StateFile) {
    Write-Host 'Choose either -RunId or -StateFile, not both.' -ForegroundColor Red
    exit 2
  }
  if ($RunId -and $RunId -notmatch '^[A-Za-z0-9_-]{1,80}$') {
    Write-Host "invalid RunId: $RunId" -ForegroundColor Red
    exit 2
  }
  $target = if ($StateFile) { [IO.Path]::GetFullPath($StateFile) } else { Join-Path $StateDir "$RunId.json" }
  if (-not (Test-Path -LiteralPath $target)) {
    Write-Host "no state file for this run: $target" -ForegroundColor Red
    exit 2
  }
  $result = Stop-RecordedState $target
  if ($result.lines.Count) { Write-Host ($result.lines -join [Environment]::NewLine) }
  exit 0
}

if ($RunId -and $RunId -notmatch '^[A-Za-z0-9_-]{1,80}$') {
  Write-Host "invalid RunId: $RunId" -ForegroundColor Red
  exit 2
}
if (-not $RunId -and $StateFile) {
  $RunId = [IO.Path]::GetFileNameWithoutExtension($StateFile)
  if ($RunId -notmatch '^[A-Za-z0-9_-]{1,80}$') {
    Write-Host "cannot derive a valid RunId from StateFile: $StateFile" -ForegroundColor Red
    exit 2
  }
}
if (-not $RunId) {
  $RunId = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('n').Substring(0, 6)
}
$statePath = if ($StateFile) { [IO.Path]::GetFullPath($StateFile) } else { Join-Path $StateDir "$RunId.json" }
$stateDirForFile = Split-Path -Parent $statePath
New-Item -ItemType Directory -Force -Path $stateDirForFile | Out-Null


$existing = [ordered]@{}
$missing = @()
foreach ($entry in $Ports.GetEnumerator()) {
  $identity = Test-PortIdentity $entry.Key $entry.Value
  switch ($identity.state) {
    'verified' { Write-Host "reusing verified $($entry.Key) emulator at 127.0.0.1:$($entry.Value) ($($identity.detail))"; $existing[$entry.Key] = $entry.Value }
    'free'     { $missing += $entry.Key }
    'conflict' {
      Write-Host "refusing to reuse $($entry.Key) port $($entry.Value): $($identity.detail)" -ForegroundColor Red
      Write-Host 'Stop the conflicting listener yourself or choose another port; this script will not stop unknown processes.'
      exit 2
    }
  }
}

if (-not $missing.Count) {
  $reusedRows = @()
  foreach ($entry in $existing.GetEnumerator()) {
    $reusedRows += [ordered]@{ service = $entry.Key; port = $entry.Value }
  }
  [ordered]@{
    stateVersion = 3; runId = $RunId; createdAt = (Get-Date).ToString('o')
    project = $Project; only = ''; ports = $Ports; reused = $reusedRows; started = @()
    pid = $null; startedAt = $null; commandLine = $null
    logDir = $null; configArgs = @(); stateFile = $statePath
  } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $statePath -Encoding UTF8
  Write-Host 'All demo emulators are already running and verified (auth 9099, firestore 8085, storage 9199).'
  Write-Host 'This run reused them and started no process.'
  Write-Host "run id: $RunId"
  Write-Host "state file: $statePath"
  Write-Host "Stop only this run: powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -Stop -RunId '$RunId'"
  exit 0
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runDir = Join-Path $RunRoot ("run-$stamp-" + [guid]::NewGuid().ToString('n').Substring(0, 6))
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
$Log = Join-Path $runDir 'emulators.log'
$ErrLog = Join-Path $runDir 'emulators.err.log'

$only = $missing -join ','
$workingDirectory = Join-Path $Root 'cloud'
$anyOtherEmulator = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -match 'firebase(\.js)?["'']?\s+emulators:start' }).Count -gt 0

if (-not $anyOtherEmulator) {
  # Nothing else is running: the repository config already has free hub/logging ports.
  $configArgs = @('--config', (Join-Path $Root 'cloud\firebase.json'))
} else {
  # Another suite may own the hub/logging ports. Use a throwaway config outside
  # the repository with free hub/logging ports and absolute rule paths.
  $hubPort = Get-FreePort 4402
  $loggingPort = Get-FreePort 4502
  $tempDir = Join-Path $runDir 'config'
  New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
  $config = [ordered]@{
    firestore = @{ rules = (Join-Path $Root 'cloud/firestore.rules') }
    storage   = @{ rules = (Join-Path $Root 'cloud/storage.rules') }
    emulators = [ordered]@{
      auth      = @{ host = '127.0.0.1'; port = 9099 }
      firestore = @{ host = '127.0.0.1'; port = 8085 }
      storage   = @{ host = '127.0.0.1'; port = 9199 }
      hub       = @{ host = '127.0.0.1'; port = $hubPort }
      logging   = @{ host = '127.0.0.1'; port = $loggingPort }
      ui        = @{ enabled = $false }
      singleProjectMode = $true
    }
  }
  $configPath = Join-Path $tempDir 'firebase.json'
  $config | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $configPath -Encoding UTF8
  $configArgs = @('--config', $configPath)
}

$arguments = @('emulators:start', '--only', $only, '--project', $Project) + $configArgs
$process = Start-Process -FilePath $Cli -ArgumentList $arguments -WorkingDirectory $workingDirectory `
  -RedirectStandardOutput $Log -RedirectStandardError $ErrLog -WindowStyle Hidden -PassThru
Write-Host "starting $only (pid $($process.Id)); log: $Log"

$reusedRows = @()
foreach ($entry in $existing.GetEnumerator()) {
  $reusedRows += [ordered]@{ service = $entry.Key; port = $entry.Value }
}
try {
  $started = Get-Process -Id $process.Id -ErrorAction Stop
  $info = Get-ProcessInfo $process.Id
  $startedAt = $started.StartTime.ToString('o')
  $commandLine = [string]$info.CommandLine
  [ordered]@{
    stateVersion = 3; runId = $RunId; createdAt = (Get-Date).ToString('o')
    project = $Project; only = $only; ports = $Ports
    reused = $reusedRows
    started = @([ordered]@{ pid = $process.Id; startedAt = $startedAt; commandLine = $commandLine; services = @($missing) })
    pid = $process.Id; startedAt = $startedAt; commandLine = $commandLine
    logDir = $runDir; configArgs = $configArgs; stateFile = $statePath
  } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $statePath -Encoding UTF8
} catch {
  Write-Host "could not record the started process: $($_.Exception.Message)" -ForegroundColor Red
  if ($process -and -not $process.HasExited) { & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null }
  exit 1
}

$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$ready = $false
while ((Get-Date) -lt $deadline) {
  $up = @($missing | Where-Object { Test-Port $Ports[$_] })
  if ($up.Count -eq $missing.Count) { $ready = $true; break }
  if ($process.HasExited) { break }
  Start-Sleep -Milliseconds 700
}

if ($ready) {
  foreach ($entry in $missing) {
    $identity = Test-PortIdentity $entry $Ports[$entry]
    if ($identity.state -ne 'verified') {
      Write-Host "started $entry but identity check failed: $($identity.detail)" -ForegroundColor Red
      Write-Host 'Stopping only the process tree this run started.'
      & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
      Remove-Item -LiteralPath $statePath -Force -ErrorAction SilentlyContinue
      Write-Host "removed state file $statePath after failed verification"
      exit 1
    }
    Write-Host "verified started $entry emulator at 127.0.0.1:$($Ports[$entry]) ($($identity.detail))"
  }
  Write-Host "ready: $($missing -join ', ')"
  Write-Host "run id: $RunId"
  Write-Host "state file: $statePath"
  Write-Host @'

Set these before running the live suite (PowerShell):
  $env:THINKGROW_AUTH_EMULATOR='127.0.0.1:9099'
  $env:THINKGROW_FIRESTORE_EMULATOR='127.0.0.1:8085'
  $env:THINKGROW_STORAGE_EMULATOR='127.0.0.1:9199'

Stop only this run (use the run id printed above):
  powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -Stop -RunId '<run id>'

Stop every run recorded in this state directory (explicit):
  powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -StopAll
'@
  exit 0
}

Write-Host 'Emulators did not become ready. Last log lines:'
if (Test-Path $Log) { Get-Content $Log -Tail 40 }
if (Test-Path $ErrLog) { Get-Content $ErrLog -Tail 20 }
Write-Host 'Stopping only the process tree this run started.'
& taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
Remove-Item -LiteralPath $statePath -Force -ErrorAction SilentlyContinue
exit 1
