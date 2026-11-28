param(
    [string]$ProjectId = "schoolclassscorecheck",
    [string]$Region = "us-central1",
    [string]$ApiServiceAccount = "think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
    [string]$BuildContextBucket = "schoolclassscorecheck-server-game-build",
    [switch]$ResolvePinnedImageDigests
)

$ErrorActionPreference = "Stop"
$script:GcloudExe = (Get-Command gcloud.cmd -ErrorAction SilentlyContinue).Source
if (-not $script:GcloudExe) { $script:GcloudExe = (Get-Command gcloud -ErrorAction SilentlyContinue).Source }
if (-not $script:GcloudExe -and $env:USERPROFILE) {
    $localSdkGcloud = Join-Path $env:USERPROFILE "AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"
    if (Test-Path -LiteralPath $localSdkGcloud) { $script:GcloudExe = $localSdkGcloud }
}
if (-not $script:GcloudExe) { throw "Google Cloud CLI(gcloud)를 찾을 수 없습니다. 설치 후 다시 실행하세요." }

$poolId = "thinkgrow-server-game-build"
$buildAccountId = "tg-server-game-build"
$operatorAccountId = "tg-server-game-ops"
$runtimeAccountId = "tg-game-runtime"
$imageRepo = "server-game-images"
$npmRepo = "server-game-npm"
$pythonRepo = "server-game-python"
$baseRepo = "server-game-base"
$toolsRepo = "server-game-tools"
$poolFullName = "projects/$ProjectId/locations/$Region/workerPools/$poolId"
$buildSA = "$buildAccountId@$ProjectId.iam.gserviceaccount.com"
$operatorSA = "$operatorAccountId@$ProjectId.iam.gserviceaccount.com"
$runtimeSA = "$runtimeAccountId@$ProjectId.iam.gserviceaccount.com"

function Invoke-GcloudText {
    param([string[]]$Arguments)
    # gcloud writes progress lines ("Operation ... finished successfully.", "Listing items ...")
    # to stderr. Under Windows PowerShell 5.1 with ErrorActionPreference=Stop, a redirected
    # stderr line becomes a terminating NativeCommandError, so relax it for this call only and
    # judge success by the exit code.
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $result = & $script:GcloudExe @Arguments 2>&1 | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { $_ }
        }
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($LASTEXITCODE -ne 0) {
        throw "gcloud 실패($LASTEXITCODE): $($Arguments -join ' ')`n$($result -join "`n")"
    }
    return ($result -join "`n").Trim()
}

function Invoke-GcloudJson {
    param([string[]]$Arguments)
    $content = Invoke-GcloudText -Arguments $Arguments
    if (-not $content) { return $null }
    $jsonStart = $content.IndexOfAny([char[]]@('[', '{'))
    if ($jsonStart -lt 0) { throw "gcloud가 JSON 대신 다른 결과를 반환했습니다: $($Arguments -join ' ')`n$content" }
    return ($content.Substring($jsonStart) | ConvertFrom-Json)
}

function Add-ProjectBinding {
    param([string]$Member, [string]$Role)
    # The project policy already holds conditional bindings (B21/B22/school-registry Firestore
    # access), so non-interactive gcloud refuses an add without an explicit condition.
    # These grants are unconditional; --condition=None says so and leaves other bindings alone.
    Invoke-GcloudText -Arguments @("projects", "add-iam-policy-binding", $ProjectId,
        "--member=$Member", "--role=$Role", "--condition=None", "--quiet", "--format=none") | Out-Null
}

function Add-BucketBinding {
    param([string]$Bucket, [string]$Member, [string]$Role)
    Invoke-GcloudText -Arguments @("storage", "buckets", "add-iam-policy-binding", "gs://$Bucket",
        "--member=$Member", "--role=$Role", "--quiet", "--format=none") | Out-Null
}

function Add-RepositoryBinding {
    param([string]$Repository, [string]$Member, [string]$Role)
    Invoke-GcloudText -Arguments @("artifacts", "repositories", "add-iam-policy-binding", $Repository,
        "--project=$ProjectId", "--location=$Region", "--member=$Member", "--role=$Role", "--quiet", "--format=none") | Out-Null
}

function Add-ServiceAccountBinding {
    param([string]$ServiceAccount, [string]$Member, [string]$Role)
    Invoke-GcloudText -Arguments @("iam", "service-accounts", "add-iam-policy-binding", $ServiceAccount,
        "--project=$ProjectId", "--member=$Member", "--role=$Role", "--quiet", "--format=none") | Out-Null
}

function Ensure-ServiceAccount {
    param([string]$AccountId, [string]$DisplayName)
    $accounts = Invoke-GcloudJson -Arguments @("iam", "service-accounts", "list", "--project=$ProjectId", "--format=json")
    $email = "$AccountId@$ProjectId.iam.gserviceaccount.com"
    if (-not ($accounts | Where-Object { $_.email -eq $email })) {
        Invoke-GcloudText -Arguments @("iam", "service-accounts", "create", $AccountId,
            "--project=$ProjectId", "--display-name=$DisplayName", "--quiet") | Out-Null
    }
    return $email
}

function Ensure-Repository {
    param([string]$Repository, [string]$Format, [string]$RemoteKind, [string]$Description, [string]$Upstream)
    $repos = Invoke-GcloudJson -Arguments @("artifacts", "repositories", "list", "--project=$ProjectId", "--location=$Region", "--format=json")
    $repoFull = "projects/$ProjectId/locations/$Region/repositories/$Repository"
    $existing = $repos | Where-Object { $_.name -eq $repoFull } | Select-Object -First 1
    if (-not $existing) {
        $create = @("artifacts", "repositories", "create", $Repository, "--project=$ProjectId",
            "--location=$Region", "--repository-format=$Format", "--description=$Description", "--quiet")
        if ($RemoteKind) {
            $create += @("--mode=remote-repository", "--remote-repo-config-desc=$Description", "--remote-$RemoteKind-repo=$Upstream")
        }
        Invoke-GcloudText -Arguments $create | Out-Null
        $existing = Invoke-GcloudJson -Arguments @("artifacts", "repositories", "describe", $Repository,
            "--project=$ProjectId", "--location=$Region", "--format=json")
    }
    if ($existing.format -ne $Format) { throw "Artifact Registry '$Repository'의 형식이 예상과 달라 변경하지 않았습니다." }
    if ($RemoteKind) {
        if ($existing.mode -ne "REMOTE_REPOSITORY") { throw "Artifact Registry '$Repository'가 원격 저장소가 아니어서 변경하지 않았습니다." }
        $config = $existing.remoteRepositoryConfig
        $remoteConfig = $config.($RemoteKind + "Repository")
        if ($RemoteKind -eq "docker") {
            if (-not $remoteConfig -and $config.commonRepository) { $remoteConfig = $config.commonRepository }
            $actual = $remoteConfig.publicRepository
            if (-not $actual -and $remoteConfig.customRepository) { $actual = ([string]$remoteConfig.customRepository.uri).TrimEnd("/") }
            if (-not $actual -and $remoteConfig.uri) { $actual = ([string]$remoteConfig.uri).TrimEnd("/") }
            $expectedUpstream = if ($Upstream -eq "DOCKER-HUB") { "DOCKER_HUB" } else { ([string]$Upstream).TrimEnd("/") }
        } else {
            $actual = $remoteConfig.publicRepository
            $expectedUpstream = $Upstream
        }
        if ($actual -ne $expectedUpstream) { throw "Artifact Registry '$Repository'의 upstream이 예상과 달라 변경하지 않았습니다." }
    } elseif ($existing.mode -and $existing.mode -notin @("STANDARD_REPOSITORY", "NONE")) {
        throw "Artifact Registry '$Repository'가 표준 저장소가 아니어서 변경하지 않았습니다."
    }
}

function Ensure-PrivateBuildPool {
    $pools = Invoke-GcloudJson -Arguments @("builds", "worker-pools", "list", "--project=$ProjectId", "--region=$Region", "--format=json")
    $existing = $pools | Where-Object { $_.name -like "*/workerPools/$poolId" } | Select-Object -First 1
    if (-not $existing) {
        Invoke-GcloudText -Arguments @("builds", "worker-pools", "create", $poolId,
            "--project=$ProjectId", "--region=$Region", "--worker-machine-type=e2-medium",
            "--worker-disk-size=100GB", "--no-public-egress", "--quiet") | Out-Null
        $existing = Invoke-GcloudJson -Arguments @("builds", "worker-pools", "describe", $poolId,
            "--project=$ProjectId", "--region=$Region", "--format=json")
    }
    $workerConfig = $existing.privatePoolV1Config.workerConfig
    $egressOption = $existing.privatePoolV1Config.networkConfig.egressOption
    if (-not $workerConfig) { $workerConfig = $existing.workerConfig }
    if (-not $egressOption) { $egressOption = $workerConfig.egressOption }
    if ($egressOption -ne "NO_PUBLIC_EGRESS" -or
        $workerConfig.machineType -ne "e2-medium" -or
        [int]$workerConfig.diskSizeGb -ne 100) {
        throw "기존 Cloud Build 풀의 외부 통신·기기·디스크 설정이 예상과 달라 변경하지 않았습니다."
    }
}

function Ensure-BuildBucket {
    $buckets = Invoke-GcloudJson -Arguments @("storage", "buckets", "list", "--project=$ProjectId", "--format=json")
    $existing = $buckets | Where-Object { $_.name -eq $BuildContextBucket } | Select-Object -First 1
    $created = $false
    if (-not $existing) {
        Invoke-GcloudText -Arguments @("storage", "buckets", "create", "gs://$BuildContextBucket",
            "--project=$ProjectId", "--location=$Region", "--uniform-bucket-level-access",
            "--public-access-prevention", "--soft-delete-duration=0s", "--quiet") | Out-Null
        $created = $true
        $existing = Invoke-GcloudJson -Arguments @("storage", "buckets", "describe", "gs://$BuildContextBucket", "--format=json")
    }
    if ($existing.location -ne $Region.ToUpperInvariant() -and $existing.location -ne $Region) {
        throw "빌드 전용 버킷의 리전이 $Region이 아니어서 사용하지 않습니다."
    }
    $uniformAccess = $existing.uniform_bucket_level_access
    if ($null -eq $uniformAccess) { $uniformAccess = $existing.iamConfiguration.uniformBucketLevelAccess.enabled }
    $publicAccessPrevention = $existing.public_access_prevention
    if (-not $publicAccessPrevention) { $publicAccessPrevention = $existing.iamConfiguration.publicAccessPrevention }
    if (-not $uniformAccess -or $publicAccessPrevention -ne "enforced") {
        throw "기존 빌드 버킷의 비공개·전용 설정 또는 소유 표시가 예상과 달라 수정하지 않았습니다."
    }
    $softDeleteSeconds = $existing.soft_delete_policy.retentionDurationSeconds
    if ($null -eq $softDeleteSeconds) { $softDeleteSeconds = $existing.softDeletePolicy.retentionDurationSeconds }
    if ($null -ne $softDeleteSeconds -and [int]$softDeleteSeconds -ne 0) {
        throw "빌드 버킷의 soft delete가 비활성화되지 않아 안전을 위해 중단했습니다."
    }
    if ($existing.retention_policy -or $existing.retentionPolicy) {
        throw "빌드 버킷에 보존 정책이 있어 즉시 정리 동작을 보장할 수 없습니다. 변경하지 않았습니다."
    }
    if ($created) {
        Invoke-GcloudText -Arguments @("storage", "buckets", "update", "gs://$BuildContextBucket",
            "--project=$ProjectId", "--update-labels=purpose=server-game-build-context", "--quiet") | Out-Null
    } elseif ($existing.labels.purpose -ne "server-game-build-context") {
        throw "기존 빌드 버킷에 전용 소유 표시가 없어 변경하지 않았습니다."
    }
    $life = $existing.lifecycle_rule
    if ($null -eq $life) { $life = $existing.lifecycle_config.rule }
    if ($null -eq $life) { $life = $existing.lifecycle.rule }
    if (-not $life) {
        if (-not $created) {
            throw "기존 버킷에는 수명주기 규칙이 없습니다. 기존 객체를 삭제할 수 있으므로 자동 규칙을 추가하지 않았습니다."
        }
        $temporaryLifecycle = [IO.Path]::GetTempFileName()
        try {
            $config = @{ rule = @(@{ action = @{ type = "Delete" }; condition = @{ age = 7; matchesPrefix = @("server-game-builds/") } }) } |
                ConvertTo-Json -Depth 8
            [IO.File]::WriteAllText($temporaryLifecycle, $config, [Text.UTF8Encoding]::new($false))
            Invoke-GcloudText -Arguments @("storage", "buckets", "update", "gs://$BuildContextBucket",
                "--project=$ProjectId", "--lifecycle-file=$temporaryLifecycle", "--quiet") | Out-Null
        } finally {
            Remove-Item -LiteralPath $temporaryLifecycle -Force -ErrorAction SilentlyContinue
        }
    } else {
        $lifeRules = @($life)
        if ($lifeRules.Count -ne 1 -or
            $lifeRules[0].action.type -ne "Delete" -or
            [int]$lifeRules[0].condition.age -ne 7 -or
            @($lifeRules[0].condition.matchesPrefix).Count -ne 1 -or
            $lifeRules[0].condition.matchesPrefix[0] -ne "server-game-builds/") {
            throw "빌드 버킷의 수명주기 규칙이 예상과 달라 덮어쓰지 않았습니다. 운영자가 직접 검토해야 합니다."
        }
    }
}

function Assert-ManagedServiceAccountProjectRoles {
    param([object[]]$KnownAccounts)
    $expectedRoles = @{
        $buildSA = @("roles/logging.logWriter")
        $operatorSA = @()
        $runtimeSA = @()
    }
    $managed = @($buildSA, $operatorSA, $runtimeSA)
    $existingManaged = @($managed | Where-Object {
        $candidate = $_
        @($KnownAccounts | Where-Object { $_.email -eq $candidate }).Count -gt 0
    })
    if (-not $existingManaged.Count) { return }

    $projectPolicy = Invoke-GcloudJson -Arguments @("projects", "get-iam-policy", $ProjectId, "--format=json")
    foreach ($serviceAccount in $existingManaged) {
        $member = "serviceAccount:$serviceAccount"
        $directRoles = @($projectPolicy.bindings | Where-Object { $_.members -contains $member } | ForEach-Object { $_.role })
        $unexpected = @($directRoles | Where-Object { $_ -notin $expectedRoles[$serviceAccount] })
        if ($unexpected.Count) {
            throw "기존 전용 서비스 계정 '$serviceAccount'에 예상 밖 프로젝트 역할이 있습니다. 권한을 제거하지 않고 중단했습니다: $($unexpected -join ', ')"
        }
    }
}

function Resolve-ImageDigest {
    param([string]$ImageTag)
    $digest = Invoke-GcloudText -Arguments @("artifacts", "docker", "images", "describe", $ImageTag, "--project=$ProjectId", "--format=value(image_summary.digest)")
    if ($digest -notmatch "^sha256:[a-f0-9]{64}$") { throw "이미지 다이제스트를 고정할 수 없습니다: $ImageTag" }
    return $digest
}

if ($ProjectId -notmatch "^[a-z][a-z0-9-]{4,28}[a-z0-9]$" -or $Region -ne "us-central1" -or
    $BuildContextBucket -notmatch "^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$") {
    throw "프로젝트 ID, 리전(us-central1), 버킷 이름을 확인하세요."
}
if ($ApiServiceAccount -notmatch "^[a-z][a-z0-9-]+@" + [regex]::Escape($ProjectId) + "\.iam\.gserviceaccount\.com$") {
    throw "기존 Cloud Run API 서비스 계정 주소가 올바르지 않습니다."
}

$activeAccount = Invoke-GcloudText -Arguments @("auth", "list", "--filter=status:ACTIVE", "--format=value(account)")
if (-not $activeAccount) { throw "gcloud 로그인 계정이 없습니다. 먼저 firebase.cmd와 별개로 gcloud에 로그인하세요." }
$verifiedProject = Invoke-GcloudText -Arguments @("projects", "describe", $ProjectId, "--format=value(projectId)")
if ($verifiedProject -ne $ProjectId) { throw "현재 로그인 계정으로 대상 프로젝트를 확인할 수 없습니다." }
$projectNumber = Invoke-GcloudText -Arguments @("projects", "describe", $ProjectId, "--format=value(projectNumber)")
if ($projectNumber -notmatch "^[0-9]+$") { throw "프로젝트 번호를 확인할 수 없습니다." }
$knownAccounts = Invoke-GcloudJson -Arguments @("iam", "service-accounts", "list", "--project=$ProjectId", "--format=json")
if (-not ($knownAccounts | Where-Object { $_.email -eq $ApiServiceAccount })) {
    throw "지정한 API 서비스 계정이 현재 프로젝트에 없습니다: $ApiServiceAccount"
}
Assert-ManagedServiceAccountProjectRoles -KnownAccounts $knownAccounts

Write-Host "대상 프로젝트: $ProjectId ($projectNumber), 리전: $Region"
Write-Host "활성 gcloud 계정: $activeAccount"
Write-Host "생성/확인할 항목: 비공개 빌드 버킷, Artifact Registry 5개, 외부 IP 없는 Cloud Build 풀, 최소 권한 서비스 계정 및 IAM 연결"
Write-Host "기존 학생 자료 버킷, 기존 Cloud Run 서비스, 데이터, 기능 활성화 플래그는 변경하지 않습니다."
Write-Host "예상 과금: Cloud Build 실행 분, Artifact Registry 캐시 용량/요청, 버킷 저장·요청. 무료 한도 여부는 사용량·결제 계정에 따릅니다."
$confirmation = Read-Host "계속하려면 정확히 입력하세요: CREATE SERVER-GAME ISOLATION RESOURCES IN $ProjectId"
if ($confirmation -ne "CREATE SERVER-GAME ISOLATION RESOURCES IN $ProjectId") { throw "확인 문자열이 일치하지 않아 변경하지 않았습니다." }

Invoke-GcloudText -Arguments @("services", "enable", "cloudbuild.googleapis.com", "artifactregistry.googleapis.com",
    "iam.googleapis.com", "iamcredentials.googleapis.com", "storage.googleapis.com", "run.googleapis.com",
    "--project=$ProjectId", "--quiet") | Out-Null

$buildSA = Ensure-ServiceAccount -AccountId $buildAccountId -DisplayName "Thinkgrow isolated game builder"
$operatorSA = Ensure-ServiceAccount -AccountId $operatorAccountId -DisplayName "Thinkgrow isolated game operator"
$runtimeSA = Ensure-ServiceAccount -AccountId $runtimeAccountId -DisplayName "Thinkgrow untrusted game runtime (no project roles)"

Ensure-BuildBucket
Ensure-Repository -Repository $imageRepo -Format "DOCKER" -RemoteKind "" -Description "Private approved server-game images" -Upstream ""
Ensure-Repository -Repository $npmRepo -Format "NPM" -RemoteKind "npm" -Description "Private proxy for approved npm packages" -Upstream "NPMJS"
Ensure-Repository -Repository $pythonRepo -Format "PYTHON" -RemoteKind "python" -Description "Private proxy for approved Python wheels" -Upstream "PYPI"
Ensure-Repository -Repository $baseRepo -Format "DOCKER" -RemoteKind "docker" -Description "Private proxy for pinned public base images" -Upstream "DOCKER-HUB"
Ensure-Repository -Repository $toolsRepo -Format "DOCKER" -RemoteKind "docker" -Description "Private proxy for digest-pinned Google build tools" -Upstream "https://gcr.io"
Ensure-PrivateBuildPool

Add-ProjectBinding -Member "serviceAccount:$buildSA" -Role "roles/logging.logWriter"
$cloudBuildAgent = "service-$projectNumber@gcp-sa-cloudbuild.iam.gserviceaccount.com"
Add-ServiceAccountBinding -ServiceAccount $buildSA -Member "serviceAccount:$cloudBuildAgent" -Role "roles/iam.serviceAccountTokenCreator"

Add-BucketBinding -Bucket $BuildContextBucket -Member "serviceAccount:$ApiServiceAccount" -Role "roles/storage.objectUser"
Add-BucketBinding -Bucket $BuildContextBucket -Member "serviceAccount:$buildSA" -Role "roles/storage.objectViewer"
Add-BucketBinding -Bucket $BuildContextBucket -Member "serviceAccount:$cloudBuildAgent" -Role "roles/storage.objectViewer"
foreach ($repo in @($npmRepo, $pythonRepo, $baseRepo, $toolsRepo)) {
    Add-RepositoryBinding -Repository $repo -Member "serviceAccount:$buildSA" -Role "roles/artifactregistry.reader"
}
Add-RepositoryBinding -Repository $imageRepo -Member "serviceAccount:$buildSA" -Role "roles/artifactregistry.writer"
Add-RepositoryBinding -Repository $toolsRepo -Member "serviceAccount:$cloudBuildAgent" -Role "roles/artifactregistry.reader"
Add-RepositoryBinding -Repository $imageRepo -Member "serviceAccount:service-$projectNumber@serverless-robot-prod.iam.gserviceaccount.com" -Role "roles/artifactregistry.reader"

$dockerPrefix = "$Region-docker.pkg.dev/$ProjectId"

Write-Host ""
Write-Host "완료. 이 스크립트는 Cloud Run에 배포하지 않았고 서버형 게임 플래그를 켜지 않았습니다."
Write-Host "THINKGROW_SERVER_GAME_BUILD_BUCKET=$BuildContextBucket"
Write-Host "THINKGROW_SERVER_GAME_BUILD_POOL=$poolFullName"
Write-Host "THINKGROW_SERVER_GAME_BUILD_SA=$buildSA"
Write-Host "THINKGROW_SERVER_GAME_OPERATOR_SA=$operatorSA"
Write-Host "THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY=$dockerPrefix/$imageRepo"
Write-Host "THINKGROW_SERVER_GAME_NPM_REGISTRY=https://$Region-npm.pkg.dev/$ProjectId/$npmRepo/"
Write-Host "THINKGROW_SERVER_GAME_PYTHON_INDEX=https://$Region-python.pkg.dev/$ProjectId/$pythonRepo/simple/"
if ($ResolvePinnedImageDigests) {
    $basePrefix = "$dockerPrefix/$baseRepo"
    $toolPrefix = "$dockerPrefix/$toolsRepo"
    $baseImages = [ordered]@{}
    foreach ($item in @(@("node:20", "library/node:20"), @("node:22", "library/node:22"),
                        @("python:3.11", "library/python:3.11"), @("python:3.12", "library/python:3.12"))) {
        $digest = Resolve-ImageDigest -ImageTag "$basePrefix/$($item[1])"
        $baseImages[$item[0]] = "$basePrefix/$($item[1].Split(':')[0])@$digest"
    }
    $tokenBuilderDigest = Resolve-ImageDigest -ImageTag "$toolPrefix/google.com/cloudsdktool/google-cloud-cli:slim"
    $dockerBuilderDigest = Resolve-ImageDigest -ImageTag "$toolPrefix/cloud-builders/docker:latest"
    $dockerfileFrontendDigest = Resolve-ImageDigest -ImageTag "$basePrefix/docker/dockerfile:1.7"
    $tokenBuilder = "$toolPrefix/google.com/cloudsdktool/google-cloud-cli@$tokenBuilderDigest"
    $dockerBuilder = "$toolPrefix/cloud-builders/docker@$dockerBuilderDigest"
    $dockerfileFrontend = "$basePrefix/docker/dockerfile@$dockerfileFrontendDigest"
    Write-Host "THINKGROW_SERVER_GAME_DOCKERFILE_FRONTEND_IMAGE=$dockerfileFrontend"
    Write-Host "THINKGROW_SERVER_GAME_TOKEN_BUILDER_IMAGE=$tokenBuilder"
    Write-Host "THINKGROW_SERVER_GAME_DOCKER_BUILDER_IMAGE=$dockerBuilder"
    Write-Host "THINKGROW_SERVER_GAME_BASE_IMAGES=$($baseImages | ConvertTo-Json -Compress)"
} else {
    Write-Host "Pinned image digests were not resolved. Authenticate a trusted Docker client to the remote mirrors, fetch the reviewed upstream images, then rerun with -ResolvePinnedImageDigests."
}
Write-Host ""
Write-Host "안전 단계: 앱 계정에 Cloud Build 제출 또는 Cloud Run 서비스/IAM 권한을 부여하지 않았습니다."
Write-Host "따라서 현재 준비만으로는 앱이 서버형 게임을 빌드하거나 배포할 수 없습니다."
Write-Host "기본 빌드 계정 경계와 기존 Cloud Run 서비스 격리가 검증된 뒤 별도 프로젝트/정책으로 권한을 설계하세요."
Write-Host "확인 후에도 THINKGROW_BUILD_ISOLATION_VERIFIED 및 THINKGROW_SERVER_GAMES_ENABLED는 0 상태로 유지하세요."
