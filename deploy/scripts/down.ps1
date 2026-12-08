# Turns a work session off without losing data: CloudRCA scaled to 0 (PostgreSQL shuts down
# cleanly, the PVC stays), then optionally the whole node pool to 0.
#   .\deploy\scripts\down.ps1                   # scale CloudRCA to 0 and the node pool to 0
#   .\deploy\scripts\down.ps1 -KeepNodes        # only CloudRCA to 0
# The node pool also runs the OTel Demo in depgraph-lab; its in-memory telemetry is lost at 0 nodes.
param([switch]$KeepNodes)
. "$PSScriptRoot\common.ps1"

Write-Host '1/3 Scale web, api, worker to 0'
Invoke-Kube @('-n', $Namespace, 'scale', 'deployment/cloudrca-web', 'deployment/cloudrca-api', 'deployment/cloudrca-worker', '--replicas=0')
Write-Host '2/3 Scale PostgreSQL to 0 (clean shutdown, PVC kept)'
Invoke-Kube @('-n', $Namespace, 'scale', 'statefulset/cloudrca-postgres', '--replicas=0')
Invoke-Kube @('-n', $Namespace, 'wait', '--for=delete', 'pod', '-l', 'app.kubernetes.io/component=postgres', '--timeout=3m')
Invoke-Kube @('-n', $Namespace, 'get', 'pvc')

if (-not $KeepNodes) {
    Write-Host "3/3 Node pool $NodePool -> 0 nodes"
    Invoke-Checked 'gcloud' @('container', 'clusters', 'resize', $Cluster, '--node-pool', $NodePool,
        '--num-nodes', '0', '--zone', $Zone, '--project', $Project, '--quiet')
}
Write-Host 'Down. Run up.ps1 to resume; incidents, reports and evidence stay on the PVC.'
