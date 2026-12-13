# Keeps the experiment data and a PostgreSQL backup in one private GCS bucket, so they do not live
# only on one laptop.
#   .\deploy\scripts\storage.ps1 init        # create the bucket once (private, versioned)
#   .\deploy\scripts\storage.ps1 push        # datasets\ -> gs://BUCKET/datasets (never deletes in the bucket)
#   .\deploy\scripts\storage.ps1 pull        # gs://BUCKET/datasets -> datasets\ (never deletes local files)
#   .\deploy\scripts\storage.ps1 backup-db   # pg_dump of the GKE PostgreSQL -> gs://BUCKET/db-backups/
# Bucket name: $env:CLOUDRCA_BUCKET, default "<project>-cloudrca-data". Datasets folder:
# -Datasets or $env:CLOUDRCA_DATASETS, default <repo>\datasets.
# labels\ is the ground truth: the bucket stays private and the agent never reads it.
# backup-db never turns the cluster on; with 0 nodes it stops and says so.
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('init', 'push', 'pull', 'backup-db')]
    [string]$Command,
    [string]$Datasets
)
. "$PSScriptRoot\common.ps1"

$Bucket = Get-Setting 'CLOUDRCA_BUCKET' "$Project-cloudrca-data"
$BucketUrl = "gs://$Bucket"
if (-not $Datasets) { $Datasets = Get-Setting 'CLOUDRCA_DATASETS' (Join-Path $RepoRoot 'datasets') }

# Never upload secrets, local runtime data or key files, even if one lands in datasets\ by mistake.
# gcloud matches this Python regex against each path relative to the synced folder.
$Exclude = '(^|.*[\\/])(\.env(\..*)?|\.local([\\/].*)?|.*\.(pem|key|p12|pfx)|.*(service[-_]?account|credential|secret).*\.json)$'

function Test-Native {
    # Runs a native command quietly; returns $true when it exits 0.
    param([string]$File, [string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & $File @Arguments *> $null
    return ($LASTEXITCODE -eq 0)
}

switch ($Command) {
    'init' {
        if (Test-Native 'gcloud' @('storage', 'buckets', 'describe', $BucketUrl, '--project', $Project)) {
            Write-Host "Bucket $BucketUrl already exists."
        } else {
            Write-Host "Creating $BucketUrl in $Region (Standard, uniform access, public access prevented)"
            Invoke-Checked 'gcloud' @('storage', 'buckets', 'create', $BucketUrl, '--project', $Project,
                '--location', $Region, '--default-storage-class', 'STANDARD',
                '--uniform-bucket-level-access', '--public-access-prevention')
        }
        Invoke-Checked 'gcloud' @('storage', 'buckets', 'update', $BucketUrl, '--project', $Project, '--versioning')
        Invoke-Checked 'gcloud' @('storage', 'buckets', 'describe', $BucketUrl, '--project', $Project,
            '--format', 'table(name,location,default_storage_class,uniform_bucket_level_access,public_access_prevention,versioning_enabled)')
    }
    'push' {
        if (-not (Test-Path $Datasets)) { throw "Datasets folder not found: $Datasets" }
        $count = @(Get-ChildItem $Datasets -Recurse -File).Count
        Write-Host "Push $Datasets ($count local files) -> $BucketUrl/datasets (nothing is deleted in the bucket)"
        Invoke-Checked 'gcloud' @('storage', 'rsync', $Datasets, "$BucketUrl/datasets", '--recursive',
            '--project', $Project, '--exclude', $Exclude)
    }
    'pull' {
        New-Item -ItemType Directory -Force $Datasets | Out-Null
        Write-Host "Pull $BucketUrl/datasets -> $Datasets (no local file is deleted)"
        Invoke-Checked 'gcloud' @('storage', 'rsync', "$BucketUrl/datasets", $Datasets, '--recursive',
            '--project', $Project, '--exclude', $Exclude)
    }
    'backup-db' {
        $ErrorActionPreference = 'Continue'
        $nodes = @(kubectl --context $Context get nodes -o name 2>$null | Where-Object { $_ })
        $ErrorActionPreference = 'Stop'
        if ($nodes.Count -eq 0) {
            Write-Warning "Cluster $Cluster has 0 nodes (or is unreachable): nothing to back up. Not turning it on; run up.ps1 first if a backup is needed."
            exit 2
        }
        $pod = 'cloudrca-postgres-0'
        $ErrorActionPreference = 'Continue'
        $phase = kubectl --context $Context -n $Namespace get pod $pod -o 'jsonpath={.status.phase}' 2>$null
        $ErrorActionPreference = 'Stop'
        if ($phase -ne 'Running') {
            Write-Warning "Pod $pod in $Namespace is not Running (phase: '$phase'). CloudRCA is probably scaled to 0; nothing backed up."
            exit 2
        }
        $stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
        $remoteFile = "/tmp/cloudrca-$stamp.dump"
        $localFile = Join-Path ([IO.Path]::GetTempPath()) "cloudrca-$stamp.dump"
        try {
            Write-Host "1/3 pg_dump (custom format) inside $pod"
            # The password is read from the container's own environment; it is never printed or passed here.
            Invoke-Kube @('-n', $Namespace, 'exec', $pod, '-c', 'postgres', '--', 'sh', '-c',
                "PGPASSWORD=`"`$POSTGRES_PASSWORD`" pg_dump -Fc -U `"`$POSTGRES_USER`" -d `"`$POSTGRES_DB`" -f $remoteFile && pg_restore -l $remoteFile > /dev/null")
            Write-Host '2/3 Copy the dump out of the pod'
            # kubectl cp reads "C:\..." as pod "C", so copy into the temp folder by a relative name.
            Push-Location ([IO.Path]::GetTempPath())
            try { Invoke-Kube @('-n', $Namespace, 'cp', '-c', 'postgres', "${pod}:$remoteFile", (Split-Path $localFile -Leaf)) }
            finally { Pop-Location }
            $size = (Get-Item $localFile).Length
            if ($size -le 0) { throw "Dump is empty: $localFile" }
            Write-Host "3/3 Upload ($size bytes) -> $BucketUrl/db-backups/$stamp.dump"
            Invoke-Checked 'gcloud' @('storage', 'cp', $localFile, "$BucketUrl/db-backups/$stamp.dump", '--project', $Project)
        } finally {
            $ErrorActionPreference = 'Continue'
            kubectl --context $Context -n $Namespace exec $pod -c postgres -- rm -f $remoteFile 2>$null | Out-Null
            if (Test-Path $localFile) { Remove-Item $localFile -Force }
        }
        Write-Host 'Restore: gcloud storage cp the .dump, kubectl cp it into the pod, then pg_restore --clean -U cloudrca -d cloudrca.'
    }
}
