# Builds the three images and (with -Push) pushes them to Artifact Registry.
# Pushing uploads the code images to Google Cloud: run it only when you mean to deploy.
param([switch]$Push)
. "$PSScriptRoot\common.ps1"

$images = @(
    @{ Name = 'cloudrca-api';    Args = @('-f', 'deploy/docker/backend.Dockerfile', '--target', 'api', '.') },
    @{ Name = 'cloudrca-worker'; Args = @('-f', 'deploy/docker/backend.Dockerfile', '--target', 'worker', '.') },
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
} finally { Pop-Location }
if ($Push) { Write-Host "Pushed $ImageTag to $Registry" } else { Write-Host "Built locally (tag $ImageTag). Add -Push to upload." }
