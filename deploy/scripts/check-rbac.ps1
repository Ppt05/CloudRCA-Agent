# F11: checks what the worker ServiceAccount can and cannot do, with kubectl auth can-i --as.
# Exits 1 when any answer differs from the expectation.
. "$PSScriptRoot\common.ps1"
$sa = "system:serviceaccount:${Namespace}:cloudrca-worker"
$target = 'depgraph-lab'
$checks = @(
    @('yes', 'get', 'pods', $target), @('yes', 'list', 'pods', $target), @('yes', 'get', 'pods/log', $target),
    @('yes', 'list', 'events', $target), @('yes', 'list', 'deployments.apps', $target),
    @('no', 'get', 'secrets', $target), @('no', 'list', 'secrets', $target), @('no', 'get', 'secrets', $Namespace),
    @('no', 'list', 'configmaps', $target), @('no', 'create', 'pods/exec', $target), @('no', 'create', 'pods/portforward', $target),
    @('no', 'delete', 'pods', $target), @('no', 'patch', 'deployments.apps', $target), @('no', 'update', 'configmaps', $target),
    @('no', 'create', 'pods', $target), @('no', 'list', 'pods', 'kube-system'), @('no', 'list', 'secrets', '--all-namespaces')
)
$failed = 0
$ErrorActionPreference = 'Continue'   # kubectl prints 'no' with exit 1; judge by the answer
foreach ($c in $checks) {
    $expected, $verb, $resource, $ns = $c
    $scope = @(if ($ns -eq '--all-namespaces') { '--all-namespaces' } else { '-n'; $ns })
    $answer = (kubectl --context $Context auth can-i $verb $resource @scope --as $sa 2>$null | Select-Object -First 1)
    if (-not $answer) { $answer = 'no' }
    $ok = $answer.Trim() -eq $expected
    if (-not $ok) { $failed++ }
    '{0,-4} {1,-8} {2,-18} {3,-16} expected {4,-3} got {5}' -f ($(if ($ok) { 'OK' } else { 'FAIL' })), $verb, $resource, $ns, $expected, $answer.Trim()
}
if ($failed) { Write-Error "$failed check(s) differ"; exit 1 }
Write-Host 'F11: worker can read pods/logs/events in depgraph-lab, cannot read Secrets or change anything.'
exit 0
