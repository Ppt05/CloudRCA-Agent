# Shared settings for the CloudRCA GKE scripts. Dot-source it: . "$PSScriptRoot\common.ps1"
# Override any value with an environment variable of the same name before running a script.

$ErrorActionPreference = 'Stop'

function Get-Setting([string]$Name, [string]$Default) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrWhiteSpace($value)) { return $Default }
    return $value
}

$Project     = Get-Setting 'CLOUDRCA_PROJECT'   'vivid-cache-514312-p2'
$Zone        = Get-Setting 'CLOUDRCA_ZONE'      'us-central1-a'
$Region      = Get-Setting 'CLOUDRCA_REGION'    'us-central1'
$Cluster     = Get-Setting 'CLOUDRCA_CLUSTER'   'depgraph-pilot'
$NodePool    = Get-Setting 'CLOUDRCA_NODE_POOL' 'default-pool'
$Context     = Get-Setting 'CLOUDRCA_CONTEXT'   "gke_${Project}_${Zone}_${Cluster}"
$Namespace   = Get-Setting 'CLOUDRCA_NAMESPACE' 'cloudrca-app'
$Release     = 'cloudrca'   # the web image bakes http://cloudrca-api:8000; keep this name
$Registry    = Get-Setting 'CLOUDRCA_REGISTRY'  "$Region-docker.pkg.dev/$Project/cloudrca"
$ImageTag    = Get-Setting 'CLOUDRCA_IMAGE_TAG' 'dev'
$RepoRoot    = (Resolve-Path "$PSScriptRoot\..\..").Path
$Chart       = Join-Path $RepoRoot 'deploy\helm\cloudrca'

function Invoke-Checked {
    # Runs a native command and stops the script when it fails.
    param([string]$File, [string[]]$Arguments)
    # Windows PowerShell turns native stderr (docker/kubectl progress) into errors when output is
    # redirected; judge success by the exit code instead.
    $ErrorActionPreference = 'Continue'
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$File $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}

function Invoke-Kube { param([string[]]$Arguments) Invoke-Checked 'kubectl' (@('--context', $Context) + $Arguments) }

function Invoke-Helm {
    param([string[]]$Arguments)
    if (-not (Get-Command helm -ErrorAction SilentlyContinue)) {
        throw 'helm is not on PATH. Install it once: winget install Helm.Helm (then open a new terminal).'
    }
    Invoke-Checked 'helm' (@('--kube-context', $Context) + $Arguments)
}
