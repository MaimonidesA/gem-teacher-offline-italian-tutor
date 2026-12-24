# Run with Windows PowerShell 5.1. Uses a fake Docker command only.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$RepoPath = Split-Path -Parent $PSScriptRoot
$WindowsPowerShell = Join-Path $PSHOME 'powershell.exe'
if (-not (Test-Path -LiteralPath $WindowsPowerShell)) {
    throw 'Run this test with Windows PowerShell 5.1 on Windows.'
}
$ParseErrors = $null
$Tokens = $null
[void][System.Management.Automation.Language.Parser]::ParseFile(
    (Join-Path $PSScriptRoot 'portable.ps1'), [ref]$Tokens, [ref]$ParseErrors)
if ($ParseErrors.Count -gt 0) { throw ($ParseErrors | Out-String) }

$TestPath = Join-Path ([System.IO.Path]::GetTempPath()) ('parliamo-launcher-' + [guid]::NewGuid().ToString('N'))
$CopyPath = Join-Path $TestPath 'repository with spaces'
$ToolsPath = Join-Path $TestPath 'fake tools'
$ScriptsPath = Join-Path $CopyPath 'scripts'
$LogPath = Join-Path $TestPath 'docker.jsonl'
$EnvironmentLogPath = Join-Path $TestPath 'docker-environment.jsonl'
$SavedEnvironment = @{}
$EnvironmentNames = @('PATH', 'FAKE_DOCKER_LOG', 'FAKE_IMAGE_EXIT', 'FAKE_CHECK_EXIT',
    'FAKE_DAEMON_EXIT', 'FAKE_SETUP_EXIT', 'FAKE_READING_EXIT', 'FAKE_COMPOSE_EXIT', 'FAKE_OS',
    'FAKE_DOCKER_ENV_LOG', 'FAKE_CPUS', 'FAKE_CPUS_EXIT',
    'FAKE_COMPOSE_VERSION', 'PARLIAMO_PHONE_HOST', 'FAKE_WIFI_IP', 'FAKE_WIRED_IP',
    'PARLIAMO_DEFAULT_MODEL_CPUS', 'PARLIAMO_DEFAULT_APP_CPUS',
    'PARLIAMO_MODEL_CPUS', 'PARLIAMO_APP_CPUS', 'PARLIAMO_NUM_THREADS')
foreach ($Name in $EnvironmentNames) {
    $SavedEnvironment[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process')
}
$script:Checks = 0

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw $Message }
    $script:Checks += 1
}

function Has-Call {
    param($Calls, [string]$Token, [string]$Last = '')
    foreach ($Call in $Calls) {
        if (($Call -contains $Token) -and (($Last -eq '') -or ($Call[-1] -eq $Last))) { return $true }
    }
    return $false
}

function Assert-StartSequence {
    param($Calls, [string]$Expected)
    $Setup = 'compose --project-name gemma-teacher-portable --file compose.yaml --profile setup run --rm --no-deps setup'
    $Steps = foreach ($Call in $Calls) {
        if ($Call -contains 'run') {
            if (($Call -join ' ') -ne "$Setup $($Call[-1])") { throw "Unexpected setup call: $Call" }
            $Call[-1]
        } elseif ($Call -contains 'up') {
            $Call[-1]
        }
    }
    Assert-True (($Steps -join ' ') -eq $Expected) "Expected $Expected, got $Steps"
}

function Invoke-TestLauncher {
    param([string[]]$Arguments = @(),
          [ValidateSet('start_windows.cmd', 'start_phone.cmd', 'update_windows.cmd', 'stop_windows.cmd', 'prepare_hpmor_audio.cmd')][string]$Launcher)
    $ErrorActionPreference = 'Continue'
    if (Test-Path -LiteralPath $LogPath) { Remove-Item -LiteralPath $LogPath }
    if (Test-Path -LiteralPath $EnvironmentLogPath) { Remove-Item -LiteralPath $EnvironmentLogPath }
    if ($Launcher) {
        # Exercise the actual double-click entry points. No stdin for PAUSE on errors.
        Push-Location -LiteralPath $CopyPath
        try {
            $Output = & $env:ComSpec /d /c "call $Launcher -NoBrowser <nul" 2>&1 | Out-String
        } finally { Pop-Location }
    } else {
        $Output = & $WindowsPowerShell -NoLogo -NoProfile -ExecutionPolicy Bypass -File (Join-Path $ScriptsPath 'portable.ps1') -NoBrowser @Arguments 2>&1 | Out-String
    }
    $Code = $LASTEXITCODE
    $Calls = @()
    if (Test-Path -LiteralPath $LogPath) {
        foreach ($Line in (Get-Content -LiteralPath $LogPath)) {
            $Calls += ,(ConvertFrom-Json -InputObject $Line)
        }
    }
    $Limits = $null
    if (Test-Path -LiteralPath $EnvironmentLogPath) {
        $Limits = ConvertFrom-Json -InputObject (Get-Content -LiteralPath $EnvironmentLogPath | Select-Object -Last 1)
    }
    return [pscustomobject]@{ Code = $Code; Output = $Output; Calls = $Calls; Limits = $Limits }
}

try {
    New-Item -ItemType Directory -Path $ScriptsPath, $ToolsPath -Force | Out-Null
    # Override only network enumeration in the disposable launcher copy.
    $FakeNetwork = @'
function Get-NetAdapter {
    param([switch]$Physical)
    if (-not $Physical) { throw 'Phone discovery must exclude virtual adapters.' }
    [pscustomobject]@{InterfaceIndex = 5; InterfaceType = 6; Status = 'Up'}
    [pscustomobject]@{InterfaceIndex = 6; InterfaceType = 71; Status = 'Up'}
    [pscustomobject]@{InterfaceIndex = 7; InterfaceType = 71; Status = 'Disconnected'}
}
function Get-NetIPAddress {
    param($AddressFamily, $AddressState)
    if ($AddressFamily -ne 'IPv4' -or $AddressState -ne 'Preferred') { throw 'Wrong address filter.' }
    [pscustomobject]@{InterfaceIndex = 5; IPAddress = $env:FAKE_WIRED_IP; SkipAsSource = $false}
    [pscustomobject]@{InterfaceIndex = 6; IPAddress = $env:FAKE_WIFI_IP; SkipAsSource = $false}
    [pscustomobject]@{InterfaceIndex = 6; IPAddress = '192.168.10.11'; SkipAsSource = $true}
    [pscustomobject]@{InterfaceIndex = 7; IPAddress = '10.0.0.100'; SkipAsSource = $false}
    [pscustomobject]@{InterfaceIndex = 8; IPAddress = '172.17.0.1'; SkipAsSource = $false}
}
'@
    $LauncherText = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'portable.ps1') -Raw
    $LauncherText = $LauncherText.Replace('function Get-PhoneAddress {', $FakeNetwork + "`r`nfunction Get-PhoneAddress {")
    Set-Content -LiteralPath (Join-Path $ScriptsPath 'portable.ps1') -Value $LauncherText -Encoding Ascii
    foreach ($Launcher in @('start_windows.cmd', 'start_phone.cmd', 'update_windows.cmd', 'stop_windows.cmd', 'prepare_hpmor_audio.cmd')) {
        Copy-Item -LiteralPath (Join-Path $RepoPath $Launcher) -Destination $CopyPath
    }
    $env:FAKE_DOCKER_LOG = $LogPath
    $env:FAKE_DOCKER_ENV_LOG = $EnvironmentLogPath
    $env:FAKE_CPUS = '8'
    $env:FAKE_CPUS_EXIT = '0'
    $env:FAKE_COMPOSE_VERSION = '2.32.4'
    # GitHub's Windows image installs docker.exe in System32. PowerShell is
    # invoked by absolute path; .cmd execution uses the absolute COMSPEC path.
    # Keeping System32 on PATH would accidentally test the runner's real Docker.
    $env:PATH = $ToolsPath + ';' + $PSHOME
    Assert-True (-not (Get-Command docker -ErrorAction SilentlyContinue)) 'The missing-Docker fixture must not find a host Docker command.'
    $Run = Invoke-TestLauncher
    Assert-True ($Run.Code -ne 0) ('Missing Docker must fail: ' + $Run.Output)
    Assert-True ($Run.Output -match 'docker.com/products/docker-desktop') ('Missing Docker must explain installation: ' + $Run.Output)

    Set-Content -LiteralPath (Join-Path $ToolsPath 'docker.cmd') -Encoding Ascii -Value @'
@echo off
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0fake-docker.ps1" %*
exit /b %errorlevel%
'@
    Set-Content -LiteralPath (Join-Path $ToolsPath 'fake-docker.ps1') -Encoding Ascii -Value @'
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$CommandArgs)
Add-Content -LiteralPath $env:FAKE_DOCKER_LOG -Encoding Ascii -Value (ConvertTo-Json -InputObject @($CommandArgs) -Compress)
if ($CommandArgs[0] -eq 'compose' -and $CommandArgs[1] -ne 'version') {
    $Limits = @{
        ModelDefault = $env:PARLIAMO_DEFAULT_MODEL_CPUS
        AppDefault = $env:PARLIAMO_DEFAULT_APP_CPUS
        ModelOverride = $env:PARLIAMO_MODEL_CPUS
        AppOverride = $env:PARLIAMO_APP_CPUS
        ThreadsOverride = $env:PARLIAMO_NUM_THREADS
        PhoneHost = $env:PARLIAMO_PHONE_HOST
    }
    Add-Content -LiteralPath $env:FAKE_DOCKER_ENV_LOG -Encoding Ascii -Value (ConvertTo-Json -InputObject $Limits -Compress)
}
if ($CommandArgs[0] -eq 'info') {
    if ($CommandArgs[-1] -eq '{{.NCPU}}') {
        Write-Output $env:FAKE_CPUS
        if ($env:FAKE_CPUS_EXIT) { exit ([int]$env:FAKE_CPUS_EXIT) }; exit 0
    }
    if ($env:FAKE_OS) { Write-Output $env:FAKE_OS } else { Write-Output 'linux' }
    if ($env:FAKE_DAEMON_EXIT) { exit ([int]$env:FAKE_DAEMON_EXIT) }; exit 0
}
if ($CommandArgs[0] -eq 'image') {
    if ($env:FAKE_IMAGE_EXIT) { exit ([int]$env:FAKE_IMAGE_EXIT) }; exit 0
}
if ($CommandArgs[0] -eq 'compose' -and $CommandArgs[1] -eq 'version') {
    if ($CommandArgs -contains '--short') { Write-Output $env:FAKE_COMPOSE_VERSION }
    if ($env:FAKE_COMPOSE_EXIT) { exit ([int]$env:FAKE_COMPOSE_EXIT) }; exit 0
}
if ($CommandArgs[-1] -eq 'check') {
    if ($env:FAKE_CHECK_EXIT) { exit ([int]$env:FAKE_CHECK_EXIT) }; exit 0
}
if ($CommandArgs[-1] -eq 'setup') {
    Write-Output 'Preparing voices and model'
    if ($env:FAKE_SETUP_EXIT) { exit ([int]$env:FAKE_SETUP_EXIT) }; exit 0
}
if ($CommandArgs[-1] -eq 'reading') {
    if ($env:FAKE_READING_EXIT) { exit ([int]$env:FAKE_READING_EXIT) }; exit 0
}
if ($CommandArgs -contains 'exec' -and $env:FAKE_AUDIO_EXIT) { exit ([int]$env:FAKE_AUDIO_EXIT) }
if ($CommandArgs -contains 'port') { Write-Output '127.0.0.1:19876' }
exit 0
'@

    Assert-True ((Get-Command docker).Source -eq (Join-Path $ToolsPath 'docker.cmd')) 'The launcher fixture must resolve only the fake Docker command.'

    $env:FAKE_IMAGE_EXIT = '1'
    $env:FAKE_CHECK_EXIT = '1'
    $Run = Invoke-TestLauncher -Launcher start_windows.cmd
    Assert-True ($Run.Code -eq 0) ('Fresh setup failed: ' + $Run.Output)
    Assert-StartSequence $Run.Calls 'ollama check setup app'
    Assert-True (Has-Call -Calls $Run.Calls -Token 'build' -Last 'app') 'Fresh setup must build its own image.'
    Assert-True (Has-Call -Calls $Run.Calls -Token 'run' -Last 'setup') 'Fresh setup must prepare missing assets.'
    Assert-True ($Run.Output -match 'Ready: http://127.0.0.1:19876') 'Launcher must use the actual published port.'
    foreach ($Call in $Run.Calls) {
        if ($Call -contains '--project-name') {
            Assert-True ($Call[2] -eq 'gemma-teacher-portable') 'Every lifecycle call must use the isolated stable project.'
        }
    }

    $env:FAKE_IMAGE_EXIT = '0'
    $Run = Invoke-TestLauncher -Launcher update_windows.cmd
    Assert-True ($Run.Code -eq 0) ('Repair during update failed: ' + $Run.Output)
    Assert-StartSequence $Run.Calls 'ollama check setup app'

    $env:FAKE_CHECK_EXIT = '0'
    $Run = Invoke-TestLauncher -Launcher start_windows.cmd
    Assert-True ($Run.Code -eq 0) ('Cached start failed: ' + $Run.Output)
    Assert-StartSequence $Run.Calls 'ollama check app'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'build')) 'Cached start must not rebuild.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'run' -Last 'setup')) 'Cached start must not download assets.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'pull')) 'Cached start must not pull images.'

    $Run = Invoke-TestLauncher -Launcher update_windows.cmd
    Assert-True ($Run.Code -eq 0) ('Update wrapper failed: ' + $Run.Output)
    Assert-True (Has-Call -Calls $Run.Calls -Token 'build' -Last 'app') 'The update wrapper must rebuild the app.'
    Assert-StartSequence $Run.Calls 'ollama check reading app'

    $env:FAKE_READING_EXIT = '8'
    $Run = Invoke-TestLauncher -Launcher update_windows.cmd
    Assert-True ($Run.Code -ne 0) 'The update wrapper must propagate a reading setup failure.'
    Assert-StartSequence $Run.Calls 'ollama check reading'
    Assert-True ($Run.Output -notmatch 'Ready:') 'Failed reading setup must not claim readiness.'
    $env:FAKE_READING_EXIT = '0'

    $Run = Invoke-TestLauncher -Launcher prepare_hpmor_audio.cmd
    Assert-True ($Run.Code -eq 0) ('Audio shortcut failed: ' + $Run.Output)
    Assert-True ($Run.Calls.Count -eq 1) 'Audio preparation should only use the running app.'
    $ExpectedAudio = 'compose --project-name gemma-teacher-portable --file compose.yaml exec -T app python -u scripts/prepare_story_audio.py --book hpmor --voice nicola --workers 1'
    Assert-True (($Run.Calls[0] -join ' ') -eq $ExpectedAudio) 'Prepare all six books with Nicola and one worker.'
    $env:FAKE_AUDIO_EXIT = '7'
    $Run = Invoke-TestLauncher -Launcher prepare_hpmor_audio.cmd
    Assert-True ($Run.Code -eq 7) 'An interrupted audio job must report failure.'
    $env:FAKE_AUDIO_EXIT = '0'

    foreach ($Case in @(@('1', '1', '1'), @('2', '1', '2'), @('3', '1', '2'),
                        @('4', '2', '2'), @('6', '3', '2'), @('8', '4', '2'), @('24', '4', '2'))) {
        $env:FAKE_CPUS = $Case[0]
        $Run = Invoke-TestLauncher
        Assert-True ($Run.Code -eq 0) ('CPU sizing launch failed: ' + $Run.Output)
        Assert-True ($Run.Limits.ModelDefault -eq $Case[1]) ('Incorrect model default for ' + $Case[0] + ' Docker CPUs.')
        Assert-True ($Run.Limits.AppDefault -eq $Case[2]) ('Incorrect app default for ' + $Case[0] + ' Docker CPUs.')
    }
    $SettingsPath = Join-Path $CopyPath '.env'
    Set-Content -LiteralPath $SettingsPath -Encoding Ascii -Value "PARLIAMO_MODEL_CPUS=1.5`nPARLIAMO_APP_CPUS=1`nPARLIAMO_NUM_THREADS=2"
    $Settings = Get-Content -LiteralPath $SettingsPath -Raw
    $env:PARLIAMO_MODEL_CPUS = '3'
    $env:PARLIAMO_APP_CPUS = '1.25'
    $env:PARLIAMO_NUM_THREADS = '3'
    foreach ($Case in @(@('', '0'), @('unknown', '0'), @('0', '0'), @('-1', '0'), @('2.5', '0'), @('8', '1'))) {
        $env:FAKE_CPUS = $Case[0]
        $env:FAKE_CPUS_EXIT = $Case[1]
        $Run = Invoke-TestLauncher
        Assert-True ($Run.Code -eq 0) ('CPU fallback launch failed: ' + $Run.Output)
        Assert-True ($Run.Limits.ModelDefault -eq '1' -and $Run.Limits.AppDefault -eq '1') 'Invalid or missing CPU counts must use conservative defaults.'
        Assert-True ($Run.Limits.ModelOverride -eq '3' -and $Run.Limits.AppOverride -eq '1.25' -and $Run.Limits.ThreadsOverride -eq '3') 'CPU discovery must preserve explicit environment overrides.'
        Assert-True ((Get-Content -LiteralPath $SettingsPath -Raw) -eq $Settings) 'CPU discovery must preserve the .env file.'
    }
    $env:FAKE_CPUS = '8'
    $env:FAKE_CPUS_EXIT = '0'

    $PhonePath = Join-Path $CopyPath '.portable-phone'
    $env:FAKE_WIFI_IP = '192.168.0.11'
    $env:FAKE_WIRED_IP = '10.0.0.12'
    $Run = Invoke-TestLauncher -Launcher start_phone.cmd
    Assert-True ($Run.Code -eq 0) ('Phone shortcut failed: ' + $Run.Output)
    Assert-True ($Run.Limits.PhoneHost -eq '192.168.0.11') 'Phone shortcut should select active physical Wi-Fi.'
    Assert-True ($Run.Output.Contains('http://127.0.0.1:19876/?phone=1')) 'Phone shortcut must open the QR panel.'
    Assert-True ($Run.Output.Contains('http://192.168.0.11:19876/reader/install/')) 'Phone shortcut must print the installer link.'
    $env:FAKE_WIFI_IP = '169.254.1.1'
    $Run = Invoke-TestLauncher -Launcher start_phone.cmd
    Assert-True ($Run.Code -eq 0 -and $Run.Limits.PhoneHost -eq '10.0.0.12') 'Phone shortcut must recheck the address and allow Ethernet.'
    $env:FAKE_WIRED_IP = '203.0.113.8'
    $Run = Invoke-TestLauncher -Launcher start_phone.cmd
    Assert-True ($Run.Code -ne 0 -and $Run.Calls.Count -eq 0 -and $Run.Output.Contains('-PhoneHost')) 'Unsafe automatic sharing should stop before Docker and explain the manual alternative.'
    Assert-True ((Get-Content -LiteralPath $PhonePath -Raw).Trim() -eq '10.0.0.12') 'Failed detection must preserve the previous setting.'
    $Run = Invoke-TestLauncher -Arguments @('-PhoneSetup', '-PhoneHost', '10.10.10.8')
    Assert-True ($Run.Code -eq 0 -and $Run.Limits.PhoneHost -eq '10.10.10.8') 'Manual phone selection should override discovery.'
    $Run = Invoke-TestLauncher -Arguments @('-PhoneSetup', '-ComputerOnly')
    Assert-True ($Run.Code -ne 0 -and $Run.Calls.Count -eq 0) 'Conflicting phone shortcut options must stop before Docker.'
    $Run = Invoke-TestLauncher -Arguments @('-PhoneHost', '192.168.1.20', '-Gpu')
    Assert-True ($Run.Code -eq 0) ('Phone setup failed: ' + $Run.Output)
    Assert-True (Has-Call -Calls $Run.Calls -Token 'compose.phone.yaml') 'Phone sharing must use the dedicated override.'
    Assert-True ($Run.Limits.PhoneHost -eq '192.168.1.20') 'Compose must receive the private phone address.'
    Assert-True ((Get-Content -LiteralPath $PhonePath -Raw).Trim() -eq '192.168.1.20') 'Phone choice must be remembered.'
    Assert-True ($Run.Output -match 'http://192.168.1.20:19876/phone.html') 'Phone setup must show the actual published port.'
    $Run = Invoke-TestLauncher -Arguments @('-Update')
    Assert-True ($Run.Code -eq 0 -and (Has-Call -Calls $Run.Calls -Token 'compose.phone.yaml')) 'Updates must retain phone sharing.'
    Assert-True (Has-Call -Calls $Run.Calls -Token 'compose.gpu.yaml') 'Phone sharing must preserve GPU selection.'
    $Run = Invoke-TestLauncher -Arguments @('-Action', 'Stop')
    Assert-True ($Run.Code -eq 0 -and (Has-Call -Calls $Run.Calls -Token 'compose.phone.yaml')) 'Stop must use the remembered phone configuration.'
    $env:FAKE_COMPOSE_VERSION = '2.23.0'
    $Run = Invoke-TestLauncher -Arguments @('-ComputerOnly')
    Assert-True ($Run.Code -eq 0) ('Disabling phone sharing failed: ' + $Run.Output)
    Assert-True (-not (Test-Path -LiteralPath $PhonePath)) 'ComputerOnly must remove the saved phone choice.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'compose.phone.yaml')) 'ComputerOnly must omit phone ports.'
    Assert-True (-not $Run.Limits.PhoneHost) 'ComputerOnly must clear the inherited phone address.'
    Assert-True ((Get-Content -LiteralPath $SettingsPath -Raw) -eq $Settings) 'Phone flags must preserve .env settings.'

    $env:FAKE_COMPOSE_VERSION = '2.24.4'
    foreach ($Address in @('10.0.0.2', '172.16.0.2', '172.31.255.2', '192.168.1.20')) {
        $Run = Invoke-TestLauncher -Arguments @('-PhoneHost', $Address)
        Assert-True ($Run.Code -eq 0) ('Private address rejected: ' + $Address + ' ' + $Run.Output)
        Assert-True ($Run.Limits.PhoneHost -eq $Address) 'Compose must receive the selected private address.'
    }
    foreach ($Address in @('', '8.8.8.8', '127.0.0.1', '172.15.1.2', '172.32.1.2', '169.254.1.2',
                           '192.169.1.2', '192.168.256.2', '192.168.1', '::1', '192.168.01.2', '192.168.1.2/24')) {
        $Run = Invoke-TestLauncher -Arguments @('-PhoneHost', $Address)
        Assert-True ($Run.Code -ne 0) ('Invalid phone address accepted: ' + $Address)
        Assert-True ($Run.Calls.Count -eq 0) 'Invalid phone addresses must be rejected before Docker calls.'
        Assert-True ((Get-Content -LiteralPath $PhonePath -Raw).Trim() -eq '192.168.1.20') 'Invalid flags must preserve the saved phone choice.'
    }
    $Run = Invoke-TestLauncher -Arguments @('-PhoneHost', '192.168.1.20', '-ComputerOnly')
    Assert-True ($Run.Code -ne 0 -and $Run.Calls.Count -eq 0) 'Conflicting phone flags must fail before Docker calls.'
    Set-Content -LiteralPath $PhonePath -Value '8.8.8.8' -Encoding Ascii
    $Run = Invoke-TestLauncher
    Assert-True ($Run.Code -ne 0 -and $Run.Calls.Count -eq 0) 'Invalid saved phone addresses must be rejected.'
    $Run = Invoke-TestLauncher -Arguments @('-ComputerOnly')
    Assert-True ($Run.Code -eq 0 -and -not (Test-Path -LiteralPath $PhonePath)) 'ComputerOnly must recover from an invalid saved phone address.'
    foreach ($Version in @('2.24.3', '2.23.9', '1.29.2', '', 'unknown')) {
        $env:FAKE_COMPOSE_VERSION = $Version
        $Run = Invoke-TestLauncher -Arguments @('-PhoneHost', '192.168.1.20')
        Assert-True ($Run.Code -ne 0 -and $Run.Output -match '2.24.4') 'Unsupported Compose must explain the phone version requirement.'
        Assert-True (-not (Test-Path -LiteralPath $PhonePath)) 'Unsupported Compose must not save phone mode.'
        Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'up')) 'Unsupported Compose must not start containers.'
    }
    $env:FAKE_COMPOSE_VERSION = '2.32.4'

    $Run = Invoke-TestLauncher -Arguments @('-Update')
    Assert-True ($Run.Code -eq 0) ('Update failed: ' + $Run.Output)
    Assert-True (Has-Call -Calls $Run.Calls -Token 'build' -Last 'app') 'Explicit update must build new app code.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'down')) 'Update must preserve saved data.'

    $Run = Invoke-TestLauncher -Arguments @('-Gpu')
    Assert-True ($Run.Code -eq 0) ('GPU selection failed: ' + $Run.Output)
    Assert-True (Has-Call -Calls $Run.Calls -Token 'compose.gpu.yaml') 'GPU selection must use GPU override.'
    $Run = Invoke-TestLauncher
    Assert-True (Has-Call -Calls $Run.Calls -Token 'compose.gpu.yaml') 'GPU selection must be remembered.'
    $Run = Invoke-TestLauncher -Arguments @('-Cpu')
    Assert-True ($Run.Code -eq 0) ('CPU selection failed: ' + $Run.Output)
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'compose.gpu.yaml')) 'CPU selection must remove GPU override.'

    $Run = Invoke-TestLauncher -Launcher stop_windows.cmd
    Assert-True ($Run.Code -eq 0) ('Stop failed: ' + $Run.Output)
    Assert-True (Has-Call -Calls $Run.Calls -Token 'stop') 'Stop must stop this compose project.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'down')) 'Stop must retain containers for backup and quick restart.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token '--volumes')) 'Stop must keep volumes.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'prune')) 'Stop must never prune shared Docker resources.'

    $env:FAKE_CHECK_EXIT = '1'
    $env:FAKE_SETUP_EXIT = '8'
    $Run = Invoke-TestLauncher
    Assert-True ($Run.Code -ne 0) 'Failed setup must fail the launcher.'
    Assert-True (-not (Has-Call -Calls $Run.Calls -Token 'up' -Last 'app')) 'Failed setup must not start the app.'
    Assert-True ($Run.Output -notmatch 'Ready:') 'Failed setup must not claim readiness.'
    $env:FAKE_CHECK_EXIT = '0'
    $env:FAKE_SETUP_EXIT = '0'

    $env:FAKE_DAEMON_EXIT = '1'
    $Run = Invoke-TestLauncher
    Assert-True ($Run.Code -ne 0 -and $Run.Output -match 'Open Docker Desktop') 'Stopped Docker must explain how to start it.'
    $env:FAKE_DAEMON_EXIT = '0'
    $env:FAKE_OS = 'windows'
    $Run = Invoke-TestLauncher
    Assert-True ($Run.Code -ne 0 -and $Run.Output -match 'switch to Linux containers') 'Windows containers must explain the Linux container requirement.'

    Write-Host "Windows PowerShell 5.1 launcher checks passed: $script:Checks assertions. No real Docker commands ran."
} finally {
    foreach ($Name in $EnvironmentNames) {
        [Environment]::SetEnvironmentVariable($Name, $SavedEnvironment[$Name], 'Process')
    }
    if (Test-Path -LiteralPath $TestPath) { Remove-Item -LiteralPath $TestPath -Recurse -Force }
}
