# Creates or updates the Secret "cloudrca-llm" in cloudrca-app from the local .env.
# Only GROQ_API_KEY, OPENROUTER_API_KEY, OPENROUTER_API_KEY_2 and GEMINI_API_KEY (or
# GOOGLE_API_KEY, stored as GEMINI_API_KEY) are copied. Values are never printed; the
# temporary file is deleted at the end.
param([string]$EnvFile = '')
. "$PSScriptRoot\common.ps1"
if (-not $EnvFile) { $EnvFile = Join-Path $RepoRoot '.env' }
if (-not (Test-Path $EnvFile)) { $EnvFile = Join-Path (Split-Path $RepoRoot -Parent) '.env' }
if (-not (Test-Path $EnvFile)) { throw "No .env found; pass -EnvFile <path>" }

$allowed = @('GROQ_API_KEY', 'OPENROUTER_API_KEY', 'OPENROUTER_API_KEY_2', 'GEMINI_API_KEY', 'GOOGLE_API_KEY')
$values = @{}
foreach ($line in Get-Content -Encoding UTF8 $EnvFile) {
    $text = $line.Trim()
    if (-not $text -or $text.StartsWith('#')) { continue }
    if ($text.StartsWith('export ')) { $text = $text.Substring(7).TrimStart() }
    $key, $value = $text.Split('=', 2)
    $key = $key.Trim()
    if ($allowed -notcontains $key -or $null -eq $value) { continue }
    $value = $value.Trim().Trim('"').Trim("'")
    if ($value) { $values[$key] = $value }
}
if ($values.ContainsKey('GOOGLE_API_KEY')) {
    if (-not $values.ContainsKey('GEMINI_API_KEY')) { $values['GEMINI_API_KEY'] = $values['GOOGLE_API_KEY'] }
    $values.Remove('GOOGLE_API_KEY')
}
if ($values.Count -eq 0) { throw 'No LLM key found in the .env file' }

$tmp = [System.IO.Path]::GetTempFileName()
try {
    $lines = $values.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }
    [System.IO.File]::WriteAllLines($tmp, [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
    Invoke-Kube @('create', 'namespace', $Namespace, '--dry-run=client', '-o', 'yaml') | kubectl --context $Context apply -f - | Out-Null
    $yaml = Invoke-Kube @('-n', $Namespace, 'create', 'secret', 'generic', 'cloudrca-llm', "--from-env-file=$tmp", '--dry-run=client', '-o', 'yaml')
    $yaml | kubectl --context $Context apply -f - | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'kubectl apply of the Secret failed' }
    Write-Host "Secret cloudrca-llm updated in $Namespace with keys: $(($values.Keys | Sort-Object) -join ', ')"
} finally {
    Remove-Item -Force $tmp -ErrorAction SilentlyContinue
}
