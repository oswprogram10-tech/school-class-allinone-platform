param([string]$Project='schoolclassscorecheck',[string]$Region='us-central1')
$ErrorActionPreference='Stop'
function Cloud([string[]]$Arguments) {
  & gcloud @Arguments --quiet
  if($LASTEXITCODE -ne 0){throw ('Cloud operation failed: '+($Arguments | Select-Object -First 3))}
}
$Bucket="$Project-app-converter"
$Operator="tg-app-operator@$Project.iam.gserviceaccount.com"
$Packager="tg-app-packager@$Project.iam.gserviceaccount.com"
$Runtime="tg-app-runtime@$Project.iam.gserviceaccount.com"
$Builder="tg-app-builder@$Project.iam.gserviceaccount.com"
$Repository="$Region-docker.pkg.dev/$Project/thinkgrow-apps"
Cloud -Arguments @('services','enable','run.googleapis.com','cloudbuild.googleapis.com','artifactregistry.googleapis.com','iamcredentials.googleapis.com','cloudscheduler.googleapis.com','--project',$Project)
foreach($Id in @('tg-app-operator','tg-app-packager','tg-app-runtime','tg-app-builder')){
  & gcloud iam service-accounts describe "$Id@$Project.iam.gserviceaccount.com" --project $Project --format='value(email)' 2>$null
  if($LASTEXITCODE -ne 0){Cloud -Arguments @('iam','service-accounts','create',$Id,'--project',$Project)}
}
$Policy=(& gcloud projects get-iam-policy $Project --format=json | ConvertFrom-Json)
foreach($Account in @($Runtime,$Builder)){
  if(@($Policy.bindings | Where-Object {$_.members -contains "serviceAccount:$Account"}).Count -gt 0){throw 'The source-builder/runtime account already has project roles; isolated deployment refused.'}
}
function CustomRole([string]$Id,[string[]]$Permissions){
  $Existing=& gcloud iam roles describe $Id --project $Project --format=json 2>$null
  if($LASTEXITCODE -ne 0){Cloud -Arguments @('iam','roles','create',$Id,'--project',$Project,'--title',$Id,('--permissions='+($Permissions -join ',')),'--stage=GA')}
  elseif((@(($Existing | ConvertFrom-Json).includedPermissions | Sort-Object) -join ',') -ne (@($Permissions | Sort-Object) -join ',')){throw 'Unexpected converter role definition; deployment refused.'}
}
CustomRole -Id tgAppPublisher -Permissions @('run.services.get','run.services.update','run.services.setIamPolicy')
CustomRole -Id tgAppCreate -Permissions @('run.services.create','run.operations.get')
CustomRole -Id tgAppBuildSubmit -Permissions @('cloudbuild.builds.create','cloudbuild.builds.get','cloudbuild.operations.get')
$PublisherRole="projects/$Project/roles/tgAppPublisher"
$ProjectNumber=& gcloud projects describe $Project --format='value(projectNumber)'
if($LASTEXITCODE -ne 0){throw 'Project number unavailable'}
Cloud -Arguments @('projects','add-iam-policy-binding',$Project,'--member',"serviceAccount:$Operator",'--role',$PublisherRole,'--condition',"expression=resource.name.startsWith('projects/$Project/locations/$Region/services/tg-app-') || resource.name.startsWith('projects/$ProjectNumber/locations/$Region/services/tg-app-'),title=converted-app-publication-only",'--format=value(etag)')
& gcloud artifacts repositories describe thinkgrow-apps --location $Region --project $Project --format='value(name)' 2>$null
if($LASTEXITCODE -ne 0){Cloud -Arguments @('artifacts','repositories','create','thinkgrow-apps','--repository-format=docker','--location',$Region,'--project',$Project)}
& gcloud storage buckets describe "gs://$Bucket" --format='value(name)' 2>$null
if($LASTEXITCODE -ne 0){Cloud -Arguments @('storage','buckets','create',"gs://$Bucket",'--uniform-bucket-level-access','--location',$Region,'--project',$Project)}
foreach($Role in @('roles/datastore.user',"projects/$Project/roles/tgAppCreate", "projects/$Project/roles/tgAppBuildSubmit",'roles/logging.logWriter','roles/serviceusage.serviceUsageConsumer')){
  Cloud -Arguments @('projects','add-iam-policy-binding',$Project,'--member',"serviceAccount:$Operator",'--role',$Role,'--condition=None','--format=value(etag)')
}
Cloud -Arguments @('projects','add-iam-policy-binding',$Project,'--member',"serviceAccount:$Packager",'--role','roles/logging.logWriter','--condition=None','--format=value(etag)')
Cloud -Arguments @('projects','add-iam-policy-binding',$Project,'--member',"serviceAccount:$Packager",'--role','roles/serviceusage.serviceUsageConsumer','--condition=None','--format=value(etag)')
foreach($Account in @($Operator,$Packager)){
  Cloud -Arguments @('artifacts','repositories','add-iam-policy-binding','thinkgrow-apps','--location',$Region,'--project',$Project,'--member',"serviceAccount:$Account",'--role','roles/artifactregistry.writer','--format=value(etag)')
  Cloud -Arguments @('storage','buckets','add-iam-policy-binding',"gs://$Bucket",'--member',"serviceAccount:$Account",'--role',$(if($Account -eq $Operator){'roles/storage.objectAdmin'}else{'roles/storage.objectAdmin'}),'--format=value(etag)')
  Cloud -Arguments @('storage','buckets','add-iam-policy-binding',"gs://$Bucket",'--member',"serviceAccount:$Account",'--role','roles/storage.legacyBucketReader','--format=value(etag)')
}
foreach($Account in @($Runtime,$Builder,$Packager)){
  Cloud -Arguments @('iam','service-accounts','add-iam-policy-binding',$Account,'--member',"serviceAccount:$Operator",'--role','roles/iam.serviceAccountUser','--project',$Project,'--format=value(etag)')
}
Cloud -Arguments @('iam','service-accounts','add-iam-policy-binding',$Operator,'--member',"serviceAccount:$Operator",'--role','roles/iam.serviceAccountTokenCreator','--project',$Project,'--format=value(etag)')
# The source builder and application runtime intentionally receive NO project,
# database, bucket or artifact roles. Only the trusted controller has those roles.
$Root=Split-Path $PSScriptRoot -Parent
Cloud -Arguments @('builds','submit',(Join-Path $Root 'cloud/converter_runtime'),'--tag',"$Repository/converter-build:latest",'--service-account',"projects/$Project/serviceAccounts/$Packager",'--gcs-source-staging-dir',"gs://$Bucket/bootstrap",'--project',$Project,'--region',$Region,'--gcs-log-dir',"gs://$Bucket/logs")
$Image=& gcloud artifacts docker images describe "$Repository/converter-build:latest" --project $Project --format='value(image_summary.fully_qualified_digest)'
if($LASTEXITCODE -ne 0 -or $Image -notmatch '@sha256:'){throw 'Builder image digest missing'}
Cloud -Arguments @('run','jobs','deploy','thinkgrow-converter-build','--image',$Image,'--service-account',$Builder,'--region',$Region,'--project',$Project,'--cpu=2','--memory=2Gi','--max-retries=0','--task-timeout=1500s','--tasks=1')
Cloud -Arguments @('run','jobs','add-iam-policy-binding','thinkgrow-converter-build','--region',$Region,'--project',$Project,'--member',"serviceAccount:$Operator",'--role','roles/run.jobsExecutorWithOverrides','--format=value(etag)')
Cloud -Arguments @('builds','submit',(Join-Path $Root 'cloud/converter_runtime/base'),'--tag',"$Repository/node-runtime:latest",'--service-account',"projects/$Project/serviceAccounts/$Packager",'--gcs-source-staging-dir',"gs://$Bucket/bootstrap",'--gcs-log-dir',"gs://$Bucket/logs",'--project',$Project,'--region',$Region)
$Base=& gcloud artifacts docker images describe "$Repository/node-runtime:latest" --project $Project --format='value(image_summary.fully_qualified_digest)'
if($LASTEXITCODE -ne 0 -or $Base -notmatch '@sha256:'){throw 'Runtime base image digest missing'}
$Stage=Join-Path $Root ('.build/converter-controller-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $Stage 'cloud') -Force | Out-Null
Get-ChildItem (Join-Path $Root 'cloud') -File -Filter '*.py' | Copy-Item -Destination (Join-Path $Stage 'cloud')
Copy-Item (Join-Path $Root 'cloud/requirements.txt') (Join-Path $Stage 'requirements.txt')
Copy-Item (Join-Path $Root 'cloud/Dockerfile.converter-controller') (Join-Path $Stage 'Dockerfile')
Cloud -Arguments @('builds','submit',$Stage,'--tag',"$Repository/converter-controller:latest",'--service-account',"projects/$Project/serviceAccounts/$Packager",'--gcs-source-staging-dir',"gs://$Bucket/bootstrap",'--gcs-log-dir',"gs://$Bucket/logs",'--project',$Project,'--region',$Region)
$Controller=& gcloud artifacts docker images describe "$Repository/converter-controller:latest" --project $Project --format='value(image_summary.fully_qualified_digest)'
if($LASTEXITCODE -ne 0 -or $Controller -notmatch '@sha256:'){throw 'Controller image digest missing'}
Cloud -Arguments @('storage','buckets','add-iam-policy-binding',"gs://$Project-media",'--member',"serviceAccount:$Operator",'--role','roles/storage.objectAdmin','--condition',"expression=resource.name.startsWith('projects/_/buckets/$Project-media/objects/app-conversions/') || resource.name.startsWith('projects/_/buckets/$Project-media/objects/class-materials/'),title=converter-materials-only",'--format=value(etag)')
$Environment="THINKGROW_ENV=cloud,GCLOUD_PROJECT=$Project,THINKGROW_PUBLIC_ORIGIN=https://$Project.web.app,THINKGROW_MEDIA_BUCKET=$Project-media,THINKGROW_CONVERTER_BACKEND=cloud-run-job,THINKGROW_CONVERTER_REGION=$Region,THINKGROW_CONVERTER_BUCKET=$Bucket,THINKGROW_CONVERTER_OPERATOR_SA=$Operator,THINKGROW_CONVERTER_RUNTIME_SA=$Runtime,THINKGROW_CONVERTER_PACKAGER_SA=$Packager,THINKGROW_CONVERTER_NODE_IMAGE=$Base"
Cloud -Arguments @('run','jobs','deploy','thinkgrow-app-converter','--image',$Controller,'--service-account',$Operator,'--region',$Region,'--project',$Project,'--cpu=1','--memory=2Gi','--max-retries=0','--task-timeout=3600s','--tasks=1','--set-env-vars',$Environment)
Cloud -Arguments @('run','jobs','add-iam-policy-binding','thinkgrow-app-converter','--region',$Region,'--project',$Project,'--member',"serviceAccount:$Operator",'--role','roles/run.invoker','--format=value(etag)')
& gcloud scheduler jobs describe thinkgrow-app-converter --location $Region --project $Project --format='value(name)' 2>$null
$SchedulerAction=if($LASTEXITCODE -eq 0){'update'}else{'create'}
Cloud -Arguments @('scheduler','jobs',$SchedulerAction,'http','thinkgrow-app-converter','--location',$Region,'--project',$Project,'--schedule','*/5 * * * *','--uri',"https://run.googleapis.com/v2/projects/$Project/locations/$Region/jobs/thinkgrow-app-converter:run",'--http-method=POST','--oauth-service-account-email',$Operator,'--headers','Content-Type=application/json','--message-body','{}')
Write-Output 'Converter infrastructure is ready. Test a synthetic package before publishing the marketplace UI.'
