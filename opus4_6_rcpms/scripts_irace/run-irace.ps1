$ErrorActionPreference = "Stop"

$rscript = Get-Command Rscript -ErrorAction SilentlyContinue |
           Select-Object -First 1 -ExpandProperty Source

if ([string]::IsNullOrWhiteSpace($rscript)) {
    $candidates = @(
        "C:\Program Files\R\R-4.4.0\bin\Rscript.exe",
        "C:\Program Files\R\R-4.3.0\bin\Rscript.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { $rscript = $c; break }
    }
}

if ([string]::IsNullOrWhiteSpace($rscript)) {
    throw "Rscript não encontrado. Instale o R ou adicione Rscript ao PATH."
}

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
Set-Location -LiteralPath $projectRoot
$env:PROJECT_ROOT = $projectRoot

if ([string]::IsNullOrWhiteSpace($env:IRACE_RCPMS_TIME_LIMIT)) {
    $env:IRACE_RCPMS_TIME_LIMIT = "300"
}
if ([string]::IsNullOrWhiteSpace($env:IRACE_RCPMS_WORKERS)) {
    $env:IRACE_RCPMS_WORKERS = "1"
}
if ([string]::IsNullOrWhiteSpace($env:IRACE_RCPMS_RECOVER)) {
    $env:IRACE_RCPMS_RECOVER = "auto"
}

& $rscript (Join-Path $PSScriptRoot "run-irace.R")

if ($LASTEXITCODE -ne 0) {
    throw "iRace terminou com código de saída $LASTEXITCODE"
}

