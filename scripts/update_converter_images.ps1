param([string]$Project='schoolclassscorecheck',[string]$Region='us-central1',[switch]$ControllerOnly)
$ErrorActionPreference='Stop'
$Root=Split-Path $PSScriptRoot -Parent
$Bucket="$Project-app-converter";$Packager="tg-app-packager@$Project.iam.gserviceaccount.com"
$Repository="$Region-docker.pkg.dev/$Project/thinkgrow-apps"
function Cloud([string[]]$Arguments){& gcloud @Arguments --quiet;if($LASTEXITCODE -ne 0){throw 'Converter image update failed'}}
if(-not $ControllerOnly){
Cloud -Arguments @('builds','submit',(Join-Path $Root 'cloud/converter_runtime'),'--tag',"$Repository/converter-build:latest",'--service-account',"projects/$Project/serviceAccounts/$Packager",'--gcs-source-staging-dir',"gs://$Bucket/bootstrap",'--gcs-log-dir',"gs://$Bucket/logs",'--project',$Project,'--region',$Region)
$Image=& gcloud artifacts docker images describe "$Repository/converter-build:latest" --project $Project --format='value(image_summary.fully_qualified_digest)'
if($LASTEXITCODE -ne 0 -or $Image -notmatch '@sha256:'){throw 'Missing immutable image'}
Cloud -Arguments @('run','jobs','update','thinkgrow-converter-build','--image',$Image,'--project',$Project,'--region',$Region)
}
$Stage=Join-Path $Root ('.build/converter-controller-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $Stage 'cloud') -Force | Out-Null
Get-ChildItem (Join-Path $Root 'cloud') -File -Filter '*.py' | Copy-Item -Destination (Join-Path $Stage 'cloud')
Copy-Item (Join-Path $Root 'cloud/requirements.txt') (Join-Path $Stage 'requirements.txt')
Copy-Item (Join-Path $Root 'cloud/Dockerfile.converter-controller') (Join-Path $Stage 'Dockerfile')
Cloud -Arguments @('builds','submit',$Stage,'--tag',"$Repository/converter-controller:latest",'--service-account',"projects/$Project/serviceAccounts/$Packager",'--gcs-source-staging-dir',"gs://$Bucket/bootstrap",'--gcs-log-dir',"gs://$Bucket/logs",'--project',$Project,'--region',$Region)
$Image=& gcloud artifacts docker images describe "$Repository/converter-controller:latest" --project $Project --format='value(image_summary.fully_qualified_digest)'
if($LASTEXITCODE -ne 0 -or $Image -notmatch '@sha256:'){throw 'Missing immutable image'}
Cloud -Arguments @('run','jobs','update','thinkgrow-app-converter','--image',$Image,'--project',$Project,'--region',$Region)
