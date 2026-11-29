param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $projectRoot
$env:TEMP = Join-Path $projectRoot '.tmp'
$env:TMP = $env:TEMP
$env:MPLCONFIGDIR = Join-Path $projectRoot '.cache\matplotlib'
New-Item -ItemType Directory -Force -Path $env:TEMP,(Join-Path $projectRoot '.cache') | Out-Null
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$interpreter = Join-Path $projectRoot '.venv\Scripts\python.exe'
& $interpreter -c "import sys,platform; assert sys.version_info[:2] == (3,12) and platform.system() == 'Windows' and platform.machine().lower() in ('amd64','x86_64'), 'Requires CPython 3.12 Windows x64'"
if ($LASTEXITCODE -ne 0) { throw 'Unsupported interpreter.' }
foreach ($lock in @('bootstrap', 'dev')) {
    & $interpreter -m pip --isolated install --index-url https://pypi.org/simple --cache-dir .cache/pip --disable-pip-version-check --require-hashes --only-binary=:all: -r "requirements/$lock.lock"
    if ($LASTEXITCODE -ne 0) { throw "Dependency install failed: $lock" }
}
# External packages are already hash-verified; only the local project is editable.
& $interpreter -m pip --isolated install --no-deps --no-build-isolation --cache-dir .cache/pip --disable-pip-version-check -e .
if ($LASTEXITCODE -ne 0) { throw 'Local project install failed.' }
& $interpreter -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Installed dependency consistency check failed.' }
