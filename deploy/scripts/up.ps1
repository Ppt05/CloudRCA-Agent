# Turns a work session on: node pool up, CloudRCA installed or scaled back, then a port-forward.
#   .\deploy\scripts\up.ps1                 # 2 nodes, install/upgrade, port-forward on 3000
#   .\deploy\scripts\up.ps1 -Nodes 0        # do not touch the node pool (already up)
#   .\deploy\scripts\up.ps1 -NoPortForward
# Resizing the node pool starts billing for the nodes. Data in PostgreSQL lives on a PVC and
# comes back unchanged (F12).
param([int]$Nodes = 2, [switch]$NoPortForward, [int]$LocalPort = 3000)
. "$PSScriptRoot\common.ps1"
$started = Get-Date

# Stop before any node starts when the image tag is not in Artifact Registry (the default 'dev' never is):
# helm would otherwise roll the pods to a missing image and wait 10 minutes.
$ErrorActionPreference = 'Continue'
gcloud artifacts docker images describe "$Registry/cloudrca-api:$ImageTag" --project $Project --format='value(image_summary.digest)' *> $null
$tagFound = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = 'Stop'
if (-not $tagFound) {
    throw "Image $Registry/cloudrca-api:$ImageTag not found. Set `$env:CLOUDRCA_IMAGE_TAG (e.g. v0.3.0) or run build-push.ps1 -Push first."
}
Write-Host "Image tag $ImageTag found in $Registry"

if ($Nodes -gt 0) {
    Write-Host "1/5 Node pool $NodePool -> $Nodes nodes"
    Invoke-Checked 'gcloud' @('container', 'clusters', 'resize', $Cluster, '--node-pool', $NodePool,
        '--num-nodes', "$Nodes", '--zone', $Zone, '--project', $Project, '--quiet')
}
Write-Host '2/5 Waiting for nodes Ready'
# Right after a resize from 0 the nodes are not registered yet, so "kubectl wait --all" can see none.
# Poll until the expected number of nodes reports Ready.
$want = [Math]::Max($Nodes, 1)
$deadline = (Get-Date).AddMinutes(10)
while ($true) {
    $ErrorActionPreference = 'Continue'
    $json = kubectl --context $Context get nodes -o json 2>$null
    $ErrorActionPreference = 'Stop'
    $ready = 0
    if ($LASTEXITCODE -eq 0 -and $json) {
        $ready = @(($json | Out-String | ConvertFrom-Json).items | Where-Object {
            @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -gt 0 }).Count
    }
    if ($ready -ge $want) { Write-Host "$ready node(s) Ready"; break }
    if ((Get-Date) -gt $deadline) { throw "Only $ready of $want nodes Ready after 10 min" }
    Start-Sleep -Seconds 10
}

# The control-plane endpoint for the NetworkPolicy rule that lets kubectl reach the API server.
$apiIps = (Invoke-Kube @('get', 'endpointslices', '-n', 'default', '-l', 'kubernetes.io/service-name=kubernetes', '-o', 'jsonpath={.items[*].endpoints[*].addresses[*]}')) -split '\s+' | Where-Object { $_ }
$cidrs = ($apiIps | ForEach-Object { "$_/32" }) -join ','

# Model ids (not secrets) from the environment, e.g. $env:GEMINI_MODEL, like the local .env.
$modelArgs = @()
foreach ($pair in @(@('GEMINI_MODEL', 'llm.geminiModel'), @('OPENROUTER_MODEL', 'llm.openrouterModel'), @('OPENROUTER_MODEL_2', 'llm.openrouterModel2'))) {
    $value = [Environment]::GetEnvironmentVariable($pair[0])
    if ($value) { $modelArgs += @('--set-string', "$($pair[1])=$value") }
}

Write-Host '3/5 helm upgrade --install (creates or restores replicas, keeps PVC and generated Secrets)'
Invoke-Helm (@('upgrade', '--install', $Release, $Chart, '-n', $Namespace, '--create-namespace',
    '--set', "images.registry=$Registry", '--set', "images.tag=$ImageTag",
    '--set', "networkPolicy.kubeApiCidrs={$cidrs}", '--wait', '--timeout', '10m') + $modelArgs)

Write-Host '4/5 Health'
foreach ($kind in @('statefulset/cloudrca-postgres', 'deployment/cloudrca-api', 'deployment/cloudrca-worker', 'deployment/cloudrca-web')) {
    Invoke-Kube @('-n', $Namespace, 'rollout', 'status', $kind, '--timeout=5m')
}
$elapsed = [int]((Get-Date) - $started).TotalMinutes
Write-Host "Up in about $elapsed min."
Write-Host "Login: email and password are in Secret cloudrca-login (see docs/k8s-runbook.md, 'Đăng nhập')."

if (-not $NoPortForward) {
    Write-Host "5/5 Port-forward http://localhost:$LocalPort (Ctrl+C stops only the tunnel)"
    while ($true) {
        kubectl --context $Context -n $Namespace port-forward svc/cloudrca-web "${LocalPort}:3000"
        Write-Warning 'Tunnel dropped; reconnecting in 3 s'
        Start-Sleep -Seconds 3
    }
}
