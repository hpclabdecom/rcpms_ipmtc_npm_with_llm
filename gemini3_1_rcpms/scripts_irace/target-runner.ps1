$ErrorActionPreference = "Stop"

if ($args.Count -lt 4) {
    Write-Error "Usage: target-runner <config_id> <instance_id> <seed> <instance> [params...]"
    exit 1
}
$configurationId = $args[0]
$instanceId      = $args[1]
$seed            = $args[2]
$instance        = $args[3]
$candidateArgs   = @()
if ($args.Count -gt 4) { $candidateArgs = $args[4..($args.Count - 1)] }

$projectRoot = $env:PROJECT_ROOT
if ([string]::IsNullOrWhiteSpace($projectRoot)) {
    $projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
}
[Environment]::CurrentDirectory = $projectRoot
Set-Location -LiteralPath $projectRoot

$pythonExe = $env:PYTHON_EXE
if ([string]::IsNullOrWhiteSpace($pythonExe)) { $pythonExe = "python" }

$timeLimit = $env:IRACE_RCPMS_TIME_LIMIT
if ([string]::IsNullOrWhiteSpace($timeLimit)) { $timeLimit = "300" }
$workers = $env:IRACE_RCPMS_WORKERS
if ([string]::IsNullOrWhiteSpace($workers)) { $workers = "1" }

$runner = Join-Path $projectRoot "code/gemini_irace_runner.py"
if (-not (Test-Path $runner)) {
    Write-Error "Target runner script not found: $runner"
    exit 1
}

$solverArgs = @($runner, "--instance", $instance, "--seed", $seed,
                "--time-limit", $timeLimit, "--workers", $workers)  + $candidateArgs

$output = & $pythonExe @solverArgs 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error "Solver failed: config=$configurationId instanceId=$instanceId instance=$instance seed=$seed. Output: $output"
    exit 1
}
$text = ($output | Out-String).Trim()
$matches = [regex]::Matches($text, "-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
if ($matches.Count -eq 0) {
    Write-Error "Could not extract a numeric cost from: $text"
    exit 1
}
Write-Output $matches[$matches.Count - 1].Value

