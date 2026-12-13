# Builds the three images and (with -Push) pushes them to Artifact Registry.
# Pushing uploads the code images to Google Cloud: run it only when you mean to deploy.
#   .\deploy\scripts\build-push.ps1 -Push -Datasets E:\CloudRCA-Agent\CloudRCA-Agent\datasets
# -Datasets (or $env:CLOUDRCA_DATASETS, default <repo>\datasets) is where the frozen experiment snapshots
# live. Only snapshots\<case>\request.json + manifest.json (no *_invalid_* folder) and results\results.json
# go into the api/worker images, so the GKE web lists the real cases and /results. labels\ never does.
param([switch]$Push, [string]$Datasets)
. "$PSScriptRoot\common.ps1"
if (-not $Datasets) { $Datasets = Get-Setting 'CLOUDRCA_DATASETS' (Join-Path $RepoRoot 'datasets') }

# Stage the allowed files in a fresh temp folder and hand it to Docker as the "experiment-data" context.
$stage = Join-Path ([IO.Path]::GetTempPath()) ("cloudrca-experiment-data-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $stage | Out-Null
$cases = @()
$snapshots = Join-Path $Datasets 'snapshots'
if (Test-Path $snapshots) {
    foreach ($dir in Get-ChildItem $snapshots -Directory) {
        if ($dir.Name -like '*_invalid_*') { continue }
        $request = Join-Path $dir.FullName 'request.json'
        $manifest = Join-Path $dir.FullName 'manifest.json'
        if (-not ((Test-Path $request) -and (Test-Path $manifest))) { continue }
        $target = Join-Path (Join-Path $stage 'snapshots') $dir.Name
        New-Item -ItemType Directory -Force $target | Out-Null
        Copy-Item $request, $manifest $target
        $cases += $dir.Name
    }
}
$results = Join-Path (Join-Path $Datasets 'results') 'results.json'
$hasResults = Test-Path $results
if ($hasResults) {
    New-Item -ItemType Directory -Force (Join-Path $stage 'results') | Out-Null
    Copy-Item $results (Join-Path $stage 'results')
}
if ($cases.Count -eq 0) {
    Write-Warning "No snapshots found under $snapshots; the GKE web will list no experiment cases. Pass -Datasets <folder with snapshots\>."
} else {
    Write-Host "Experiment data: $($cases.Count) cases ($($cases -join ', ')); results.json: $hasResults"
}

$images = @(
    @{ Name = 'cloudrca-api';    Args = @('-f', 'deploy/docker/backend.Dockerfile', '--target', 'api', '--build-context', "experiment-data=$stage", '.') },
    @{ Name = 'cloudrca-worker'; Args = @('-f', 'deploy/docker/backend.Dockerfile', '--target', 'worker', '--build-context', "experiment-data=$stage", '.') },
    @{ Name = 'cloudrca-web';    Args = @('-f', 'deploy/docker/web.Dockerfile', 'frontend') }
)
Push-Location $RepoRoot
try {
    $revision = (git rev-parse --short HEAD)
    foreach ($image in $images) {
        $local = "$($image.Name):$ImageTag"
        Invoke-Checked 'docker' (@('build', '--label', "org.opencontainers.image.revision=$revision", '-t', $local) + $image.Args)
        if ($Push) {
            $remote = "$Registry/$($image.Name):$ImageTag"
            Invoke-Checked 'docker' @('tag', $local, $remote)
            Invoke-Checked 'docker' @('push', $remote)
        }
    }
} finally {
    Pop-Location
    Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
}
if ($Push) { Write-Host "Pushed $ImageTag to $Registry" } else { Write-Host "Built locally (tag $ImageTag). Add -Push to upload." }
