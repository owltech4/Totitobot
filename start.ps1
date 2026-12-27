$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & python serve.py @args
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
