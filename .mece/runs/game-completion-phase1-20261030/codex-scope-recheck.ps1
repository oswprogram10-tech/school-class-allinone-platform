$ErrorActionPreference='Stop'
$reviewRoot='C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration'
$reviewTarget=Join-Path $reviewRoot 'scripts/start_demo_emulators.ps1'
$reviewStateDir=Join-Path $PSScriptRoot ('codex-scope-'+[guid]::NewGuid().ToString('n'))
New-Item -ItemType Directory -Path $reviewStateDir | Out-Null
$reviewOwned=@()
$reviewChecks=0
function Assert-Review([bool]$Condition,[string]$Label){
  if(-not $Condition){throw $Label}
  $script:reviewChecks++
  Write-Output "PASS $Label"
}
function New-ReviewWorker([string]$RunName){
  $worker=Start-Process powershell.exe -ArgumentList @('-NoProfile','-NonInteractive','-Command','Start-Sleep -Seconds 120') -WindowStyle Hidden -PassThru
  $info=Get-CimInstance Win32_Process -Filter "ProcessId=$($worker.Id)"
  $row=[ordered]@{pid=$worker.Id;startedAt=$worker.StartTime.ToString('o');commandLine=[string]$info.CommandLine}
  $script:reviewOwned+= [pscustomobject]$row
  [ordered]@{stateVersion=3;runId=$RunName;project='demo-think-grow';started=@($row)} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $reviewStateDir "$RunName.json") -Encoding UTF8
  return $worker
}
try{
  $reviewA=New-ReviewWorker 'review-a'
  $reviewB=New-ReviewWorker 'review-b'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -Stop -StateDir $reviewStateDir
  Assert-Review ($LASTEXITCODE -eq 2) 'unscoped stop is rejected'
  Assert-Review ([bool](Get-Process -Id $reviewA.Id -ErrorAction SilentlyContinue) -and [bool](Get-Process -Id $reviewB.Id -ErrorAction SilentlyContinue)) 'unscoped stop preserves both workers'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -Stop -RunId 'review-b' -StateDir $reviewStateDir
  Assert-Review ($LASTEXITCODE -eq 0) 'run B stop succeeds'
  Assert-Review (-not (Get-Process -Id $reviewB.Id -ErrorAction SilentlyContinue)) 'run B worker is stopped'
  Assert-Review ([bool](Get-Process -Id $reviewA.Id -ErrorAction SilentlyContinue)) 'run A worker stays alive'
  Assert-Review ((Test-Path -LiteralPath (Join-Path $reviewStateDir 'review-a.json')) -and -not (Test-Path -LiteralPath (Join-Path $reviewStateDir 'review-b.json'))) 'only B state is removed'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -Stop -RunId 'review-a' -StateDir $reviewStateDir
  Assert-Review ($LASTEXITCODE -eq 0 -and -not (Get-Process -Id $reviewA.Id -ErrorAction SilentlyContinue)) 'run A stop is independently scoped'

  $reviewBefore=@(Get-NetTCPConnection -State Listen | Where-Object {$_.LocalPort -in @(9099,8085,9199)} | Sort-Object LocalPort | ForEach-Object {"$($_.LocalPort):$($_.OwningProcess)"})
  Assert-Review ($reviewBefore.Count -eq 3) 'three existing demo ports are available'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -RunId 'review-reuse' -StateDir $reviewStateDir -TimeoutSeconds 30
  Assert-Review ($LASTEXITCODE -eq 0) 'real demo reuse succeeds'
  $reviewReusePath=Join-Path $reviewStateDir 'review-reuse.json'
  $reviewState=Get-Content -LiteralPath $reviewReusePath -Raw | ConvertFrom-Json
  Assert-Review (@($reviewState.started).Count -eq 0) 'reused run records no owned process'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -Stop -RunId 'review-reuse' -StateDir $reviewStateDir
  Assert-Review ($LASTEXITCODE -eq 0 -and -not (Test-Path -LiteralPath $reviewReusePath)) 'reused run stop only removes its empty state'
  $reviewAfter=@(Get-NetTCPConnection -State Listen | Where-Object {$_.LocalPort -in @(9099,8085,9199)} | Sort-Object LocalPort | ForEach-Object {"$($_.LocalPort):$($_.OwningProcess)"})
  Assert-Review (($reviewBefore -join ',') -eq ($reviewAfter -join ',')) 'all existing emulator PIDs are preserved'
  Write-Output "PASSED_CHECKS=$reviewChecks"
}finally{
  foreach($reviewRow in $reviewOwned){
    $reviewCurrent=Get-CimInstance Win32_Process -Filter "ProcessId=$($reviewRow.pid)" -ErrorAction SilentlyContinue
    if($reviewCurrent -and [string]$reviewCurrent.CommandLine -eq $reviewRow.commandLine){
      $reviewStarted=(Get-Process -Id $reviewRow.pid).StartTime
      if([math]::Abs(($reviewStarted-([datetime]::Parse($reviewRow.startedAt))).TotalSeconds) -le 3){
        Stop-Process -Id $reviewRow.pid -Force -ErrorAction SilentlyContinue
      }
    }
  }
  $reviewReusePath=Join-Path $reviewStateDir 'review-reuse.json'
  if(Test-Path -LiteralPath $reviewReusePath){
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $reviewTarget -Stop -RunId 'review-reuse' -StateDir $reviewStateDir
  }
}
