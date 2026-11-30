[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Bundle,
    [Parameter(Mandatory)] [string] $ReportDirectory,
    [switch] $RequireCleanOffline
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$package = (Resolve-Path -LiteralPath $Bundle).Path
$exe = Join-Path $package 'AirBoard.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw 'AirBoard.exe is missing from the package directory.'
}
if (Test-Path -LiteralPath $ReportDirectory) {
    throw 'Choose a fresh report directory.'
}
$report = (New-Item -ItemType Directory -Path $ReportDirectory).FullName

$installKeys = @(
    'HKLM:\SOFTWARE\Python\PythonCore',
    'HKLM:\SOFTWARE\WOW6432Node\Python\PythonCore',
    'HKCU:\SOFTWARE\Python\PythonCore'
)
$python = @($installKeys | Where-Object { Test-Path -LiteralPath $_ })
$python += @(Get-Command python.exe, py.exe -All -ErrorAction SilentlyContinue |
    Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\*' })
$python += @(Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python" -Directory -ErrorAction SilentlyContinue)
$adapters = @(Get-NetAdapter | Where-Object { $_.Status -eq 'Up' })
$defaultRoutes = @(Get-NetRoute | Where-Object {
    $_.DestinationPrefix -in @('0.0.0.0/0', '::/0')
})
$system = Get-CimInstance Win32_OperatingSystem
$architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
if ($RequireCleanOffline) {
    if ($architecture -ne 'X64' -or [int]$system.BuildNumber -lt 22000 -or $system.ProductType -ne 1) {
        throw 'The clean-machine check requires a Windows 11 x64 client.'
    }
    if ($python.Count) {
        throw 'An external Python installation was detected.'
    }
    if ($adapters.Count -or $defaultRoutes.Count) {
        throw 'The clean-machine check requires disconnected network adapters and no default route.'
    }
}

function Invoke-AirBoard {
    param([Parameter(Mandatory)] [string[]] $Arguments)
    $launch = @{
        FilePath = $exe
        WorkingDirectory = $report
        ArgumentList = $Arguments
        WindowStyle = 'Hidden'
        PassThru = $true
    }
    $child = Start-Process @launch
    try {
        if (!$child.WaitForExit(45000)) {
            & "$env:SystemRoot\System32\taskkill.exe" /PID $child.Id /T /F | Out-Null
            throw 'The packaged application did not exit within the verification deadline.'
        }
        if ($child.ExitCode -ne 0) {
            throw "AirBoard verification exited with code $($child.ExitCode)."
        }
    } finally {
        $child.Dispose()
    }
}

$changedEnvironment = @(
    'PATH', 'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV', 'LOCALAPPDATA',
    'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'MPLCONFIGDIR'
)
$before = @{}
foreach ($item in $changedEnvironment) {
    $before[$item] = [Environment]::GetEnvironmentVariable($item, 'Process')
}
try {
    $env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
    foreach ($item in 'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH') {
        [Environment]::SetEnvironmentVariable($item, $null, 'Process')
    }
    # Verify default user storage without changing the operator's real configuration.
    $env:LOCALAPPDATA = (New-Item -ItemType Directory -Path (Join-Path $report 'profile')).FullName
    $env:MPLCONFIGDIR = (New-Item -ItemType Directory -Path (Join-Path $report 'matplotlib')).FullName
    Invoke-AirBoard -Arguments @('--smoke-test')
    $smokeLog = Join-Path $env:LOCALAPPDATA 'AirBoard\logs\airboard.jsonl'
    if (!(Select-String -LiteralPath $smokeLog -Pattern 'application.started' -Quiet) -or
        !(Select-String -LiteralPath $smokeLog -Pattern 'application.stopped' -Quiet)) {
        throw 'The packaged window did not log startup and shutdown in its user data directory.'
    }
    $workspace = (New-Item -ItemType Directory -Path (Join-Path $report 'workspace')).FullName
    Invoke-AirBoard -Arguments @('--workspace', ('"{0}"' -f $workspace), '--verify-bundle')
    $checked = Get-Content -LiteralPath (Join-Path $workspace 'package-check.json') -Raw |
        ConvertFrom-Json
    if ($checked.result -ne 'passed' -or $checked.checks.native_cv -ne 'passed' -or
        $checked.checks.projects_and_export -ne 'passed' -or
        $checked.checks.spawned_cpu_model -ne 'passed') {
        throw 'The executable did not pass its native, project and worker checks.'
    }
} finally {
    foreach ($item in $changedEnvironment) {
        [Environment]::SetEnvironmentVariable($item, $before[$item], 'Process')
    }
}

[ordered]@{
    result = 'passed'
    validation = $(if ($RequireCleanOffline) {'clean-offline'} else {'build-host'})
    os = $system.Caption
    build = [int]$system.BuildNumber
    architecture = [string]$architecture
    python_detected = [bool]$python.Count
    active_network_adapters = $adapters.Count
    default_routes = $defaultRoutes.Count
    executable_sha256 = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    native_window_and_user_storage = 'passed'
    checks = $checked.checks
} | ConvertTo-Json -Depth 4 | Tee-Object -FilePath (Join-Path $report 'validation.json')
