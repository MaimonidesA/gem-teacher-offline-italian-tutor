# Compatible with Windows PowerShell 5.1; no Python or Git installation needed.
[CmdletBinding()]
param(
    [ValidateSet('Start', 'Stop', 'Status', 'Logs')]
    [string]$Action = 'Start',
    [switch]$Update,
    [switch]$Gpu,
    [switch]$Cpu,
    [string]$PhoneHost,
    [switch]$PhoneSetup,
    [switch]$ComputerOnly,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

function Invoke-Compose {
    param([string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & docker @script:ComposeArgs @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose failed (exit $LASTEXITCODE). Read the message above, then retry."
    }
}

function Test-DockerCommand {
    param([string[]]$Arguments, [switch]$ShowOutput)
    $ErrorActionPreference = 'Continue'
    if ($ShowOutput) { & docker @Arguments | Out-Host }
    else { & docker @Arguments *> $null }
    return ($LASTEXITCODE -eq 0)
}

function Get-DockerOs {
    $ErrorActionPreference = 'Continue'
    $DockerOs = & docker info --format '{{.OSType}}' 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'Docker Desktop is not running. Open Docker Desktop, wait until its engine is running, then run this launcher again.'
    }
    return "$DockerOs".Trim()
}

function Set-DefaultCpuLimits {
    $ErrorActionPreference = 'Continue'
    $RawCount = & docker info --format '{{.NCPU}}' 2>$null
    $AvailableCpus = 1
    if ($LASTEXITCODE -eq 0 -and "$RawCount" -match '^[1-9][0-9]{0,4}$') {
        $AvailableCpus = [int]$RawCount
    }
    # Docker Desktop can expose fewer CPUs than Windows itself. Set fallbacks
    # only, so explicit Compose .env settings retain their normal precedence.
    $env:PARLIAMO_DEFAULT_MODEL_CPUS = [string][Math]::Max(1, [Math]::Min(4, [Math]::Floor($AvailableCpus / 2)))
    $env:PARLIAMO_DEFAULT_APP_CPUS = [string][Math]::Min(2, $AvailableCpus)
}

function Test-PrivateIpv4 {
    param([string]$Address)
    if ($Address -notmatch '^([0-9]{1,3}\.){3}[0-9]{1,3}$') { return $false }
    $Octets = $Address.Split('.')
    foreach ($Octet in $Octets) {
        if ($Octet -match '^0[0-9]' -or [int]$Octet -gt 255) { return $false }
    }
    return ([int]$Octets[0] -eq 10 -or
        ([int]$Octets[0] -eq 172 -and [int]$Octets[1] -ge 16 -and [int]$Octets[1] -le 31) -or
        ([int]$Octets[0] -eq 192 -and [int]$Octets[1] -eq 168))
}

function Get-PhoneAddress {
    # Interface types 71 and 6 are Wi-Fi and Ethernet. Ignore virtual adapters
    # such as Docker, WSL and VPNs even if they have private IP addresses.
    $Wifi = @()
    $Wired = @()
    $Addresses = Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred
    foreach ($Adapter in (Get-NetAdapter -Physical)) {
        if ($Adapter.Status -ne 'Up') { continue }
        foreach ($Entry in $Addresses) {
            if ($Entry.InterfaceIndex -ne $Adapter.InterfaceIndex -or $Entry.SkipAsSource) { continue }
            if (-not (Test-PrivateIpv4 -Address $Entry.IPAddress)) { continue }
            if ($Adapter.InterfaceType -eq 71) { $Wifi += $Entry.IPAddress }
            elseif ($Adapter.InterfaceType -eq 6) { $Wired += $Entry.IPAddress }
        }
    }
    if ($Wifi.Count -eq 1) { return $Wifi[0] }
    if ($Wifi.Count -eq 0 -and $Wired.Count -eq 1) { return $Wired[0] }
    throw 'Could not identify one private Wi-Fi or Ethernet address. Connect to your home Wi-Fi or specify your computer''s address, e.g. .\start_phone.cmd -PhoneHost 192.168.1.20'
}

function Assert-PhoneComposeVersion {
    $ErrorActionPreference = 'Continue'
    $Version = & docker compose version --short 2>$null
    $Supported = $false
    if ($LASTEXITCODE -eq 0 -and "$Version" -match '^v?([0-9]{1,4})\.([0-9]{1,4})\.([0-9]{1,4})([-+].*)?$') {
        $Major = [int]$Matches[1]; $Minor = [int]$Matches[2]; $Patch = [int]$Matches[3]
        $Supported = $Major -gt 2 -or ($Major -eq 2 -and ($Minor -gt 24 -or ($Minor -eq 24 -and $Patch -ge 4)))
    }
    if (-not $Supported) {
        throw 'Phone sharing requires Docker Compose 2.24.4 or newer. Update Docker Desktop, or use -ComputerOnly.'
    }
}

try {
    if ($Gpu -and $Cpu) { throw 'Choose either -Gpu or -Cpu.' }
    $PhoneSpecified = $PSBoundParameters.ContainsKey('PhoneHost')
    if (($PhoneSpecified -or $PhoneSetup) -and $ComputerOnly) { throw 'Choose either phone sharing or -ComputerOnly.' }
    $RepoPath = Split-Path -Parent $PSScriptRoot
    Set-Location -LiteralPath $RepoPath
    $PhonePath = Join-Path $RepoPath '.portable-phone'
    $SelectedPhone = ''
    if (-not $ComputerOnly) {
        if ($PhoneSpecified) { $SelectedPhone = $PhoneHost }
        elseif ($PhoneSetup) { $SelectedPhone = Get-PhoneAddress }
        elseif (Test-Path -LiteralPath $PhonePath) { $SelectedPhone = ([string](Get-Content -LiteralPath $PhonePath -Raw)).Trim() }
        if (($PhoneSpecified -or $SelectedPhone) -and -not (Test-PrivateIpv4 -Address $SelectedPhone)) {
            throw 'Phone sharing needs this computer''s private Wi-Fi IPv4 address: 10.x.x.x, 172.16-31.x.x or 192.168.x.x. Use -ComputerOnly to disable sharing.'
        }
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker Desktop is not installed. Install it from https://www.docker.com/products/docker-desktop/ (WSL 2 / Linux containers), restart Windows if requested, then open Docker Desktop and run this launcher again.'
    }
    if (-not (Test-DockerCommand -Arguments @('compose', 'version'))) {
        throw 'Docker Compose is unavailable. Update Docker Desktop, open it, then retry.'
    }
    if ((Get-DockerOs) -ne 'linux') {
        throw 'This app needs Linux containers. In Docker Desktop, switch to Linux containers, then retry.'
    }
    if ($SelectedPhone) { Assert-PhoneComposeVersion }
    $env:PARLIAMO_PHONE_HOST = $SelectedPhone
    Set-DefaultCpuLimits

    $ModePath = Join-Path $RepoPath '.portable-mode'
    $Mode = 'cpu'
    if (Test-Path -LiteralPath $ModePath) {
        $SavedMode = ([string](Get-Content -LiteralPath $ModePath -Raw)).Trim()
        if ($SavedMode -eq 'nvidia') { $Mode = 'nvidia' }
    }
    if ($Gpu) { $Mode = 'nvidia' }
    if ($Cpu) { $Mode = 'cpu' }
    $script:ComposeArgs = @('compose', '--project-name', 'gemma-teacher-portable', '--file', 'compose.yaml')
    if ($Mode -eq 'nvidia') { $script:ComposeArgs += @('--file', 'compose.gpu.yaml') }
    if ($SelectedPhone) { $script:ComposeArgs += @('--file', 'compose.phone.yaml') }
    if ($PhoneSpecified -or $PhoneSetup) {
        Set-Content -LiteralPath "$PhonePath.tmp" -Value $SelectedPhone -Encoding Ascii
        Move-Item -LiteralPath "$PhonePath.tmp" -Destination $PhonePath -Force
    } elseif ($ComputerOnly -and (Test-Path -LiteralPath $PhonePath)) {
        Remove-Item -LiteralPath $PhonePath
    }

    switch ($Action) {
        'Stop' {
            Invoke-Compose -Arguments @('stop')
            Write-Host 'Portable teacher stopped. Your lessons, voices and model are saved.'
            exit 0
        }
        'Status' { Invoke-Compose -Arguments @('ps'); exit 0 }
        'Logs' { Invoke-Compose -Arguments @('logs', '--tail', '80', '--follow', 'app', 'ollama'); exit 0 }
    }
    if ($Gpu -or $Cpu) {
        Set-Content -LiteralPath "$ModePath.tmp" -Value $Mode -Encoding Ascii
        Move-Item -LiteralPath "$ModePath.tmp" -Destination $ModePath -Force
    }
    Write-Host "Starting the portable teacher ($Mode)."
    if ($SelectedPhone) { Write-Host "Sharing the teacher with devices on your trusted home network ($SelectedPhone)." }
    Write-Host 'First setup can take several minutes and download several GB. Keep this window open.'
    $ImagePresent = Test-DockerCommand -Arguments @('image', 'inspect', 'parliamo-portable:local')
    if ($Update -or -not $ImagePresent) {
        Write-Host 'Building the app and its speech tools...'
        Invoke-Compose -Arguments @('build', 'app')
    }
    Invoke-Compose -Arguments @('up', '--detach', '--wait', '--wait-timeout', '180', 'ollama')
    $SetupRun = @('--profile', 'setup', 'run', '--rm', '--no-deps', 'setup')
    if (-not (Test-DockerCommand -Arguments ($script:ComposeArgs + $SetupRun + 'check') -ShowOutput)) {
        Write-Host 'Preparing the teacher model, voices and six HPMOR books in both Italian and English...'
        Invoke-Compose -Arguments ($SetupRun + 'setup')
    } elseif ($Update) {
        Write-Host 'Checking for missing books and voices...'
        Invoke-Compose -Arguments ($SetupRun + 'reading')
    }
    Invoke-Compose -Arguments @('up', '--detach', '--no-build', '--pull', 'never', '--no-deps', '--wait', '--wait-timeout', '180', 'app')
    $Published = Invoke-Compose -Arguments @('port', 'app', '8765')
    if ("$Published".Trim() -notmatch ':(\d+)$') {
        throw 'The app started, but its browser address could not be determined.'
    }
    $AppUrl = 'http://127.0.0.1:' + $Matches[1]
    if ($PhoneSetup) { $AppUrl += '/?phone=1' }
    Write-Host "`nReady: $AppUrl"
    Write-Host 'Stop when finished: double-click stop_windows.cmd.'
    if ($PhoneSetup) { Write-Host "Phone app on the same Wi-Fi: http://${SelectedPhone}:$($Matches[1])/reader/install/" }
    if ($SelectedPhone) { Write-Host "Phone setup on the same Wi-Fi: http://${SelectedPhone}:$($Matches[1])/phone.html" }
    if (-not $NoBrowser) {
        try { Start-Process $AppUrl }
        catch { Write-Host "Open $AppUrl in your browser to use the teacher." }
    }
    exit 0
} catch {
    Write-Host "`nCould not start the portable teacher: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Your saved lessons are retained. For details: start_windows.cmd -Action Logs'
    Write-Host 'To release the portable teacher memory: double-click stop_windows.cmd.'
    exit 1
}
