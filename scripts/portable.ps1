# Start the teacher with Docker Desktop. It runs in the PowerShell that every Windows has; nothing else is needed.
# Only plain ASCII here: Windows PowerShell 5.1 would misread anything else.
[CmdletBinding()]
param(
    [ValidateSet('Start', 'Stop', 'Status', 'Logs')][string]$Action = 'Start',
    [switch]$Update,            # after downloading a newer version
    [switch]$Gpu, [switch]$Cpu, # use an NVIDIA graphics card, or not any more
    [switch]$PhoneSetup,        # let the phones on the home Wi-Fi in
    [string]$PhoneHost,         # the address of this computer on the Wi-Fi, if it cannot be found
    [switch]$ComputerOnly,      # keep phones out again
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

function Get-DockerAnswer([string[]]$Words) {   # nothing if Docker refuses
    $ErrorActionPreference = 'Continue'         # Windows PowerShell takes every warning of a program for an error
    $Answer = & docker @Words 2>$null
    if ($LASTEXITCODE -eq 0) { "$Answer".Trim() }
}

function Invoke-Compose([string[]]$Words) {
    $ErrorActionPreference = 'Continue'
    & docker @script:Files @Words
    if ($LASTEXITCODE -ne 0) { throw 'Docker could not finish. Read the message above, then try again.' }
}

function Test-HomeAddress([string]$Address) {
    $Part = '(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
    $Address -match "\A(10\.$Part|172\.(1[6-9]|2[0-9]|3[01])|192\.168)\.$Part\.$Part\z"
}

function Get-OwnAddress {       # Wi-Fi (71) first, then cable (6), without the virtual networks of Docker, WSL and VPNs
    foreach ($Kind in 71, 6) {
        $Adapters = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and $_.InterfaceType -eq $Kind } | ForEach-Object { $_.InterfaceIndex })
        $Found = @(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | ForEach-Object {
            if ($Adapters -contains $_.InterfaceIndex -and -not $_.SkipAsSource -and (Test-HomeAddress $_.IPAddress)) { $_.IPAddress } })
        if ($Found.Count -eq 1) { return $Found[0] }
        if ($Found.Count) { break }
    }
    throw 'The address of this computer on the home network could not be found. Give it yourself, for example: .\start_phone.cmd -PhoneHost 192.168.1.20'
}

function Get-Choice([string]$Name) {
    if (Test-Path -LiteralPath $Name) { "$(Get-Content -LiteralPath $Name -Raw)".Trim() } else { '' }
}

function Set-Choice([string]$Name, [string]$Value) {    # for the next start
    if ($Value) { Set-Content -LiteralPath $Name -Value $Value -Encoding Ascii }
    elseif (Test-Path -LiteralPath $Name) { Remove-Item -LiteralPath $Name -Force }
}

try {
    Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
    $Mode = Get-Choice '.portable-mode'
    $Phone = Get-Choice '.portable-phone'
    if ($Gpu) { $Mode = 'nvidia' } elseif ($Cpu) { $Mode = '' }
    if ($ComputerOnly) { $Phone = '' }
    elseif ($PSBoundParameters.ContainsKey('PhoneHost')) {
        if (-not (Test-HomeAddress $PhoneHost)) { throw '-PhoneHost needs an address such as 192.168.1.20.' }
        $Phone = $PhoneHost
    }
    elseif ($PhoneSetup) { $Phone = Get-OwnAddress }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker Desktop is not installed. Get it from https://www.docker.com/products/docker-desktop/ and choose WSL 2. Then try again.'
    }
    $System = Get-DockerAnswer 'info', '--format', '{{.OSType}} {{.NCPU}}'
    $Desktop = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    if (-not $System -and (Test-Path -LiteralPath $Desktop)) {
        Write-Host 'Opening Docker Desktop. This can take a minute...'
        Start-Process -FilePath $Desktop
        for ($Try = 0; $Try -lt 60 -and -not $System; $Try++) {
            Start-Sleep -Seconds 3
            $System = Get-DockerAnswer 'info', '--format', '{{.OSType}} {{.NCPU}}'
        }
    }
    if (-not $System) { throw 'Docker Desktop is not running. Open it, wait until its engine runs, then try again.' }
    if ($System -notmatch '^linux (\d+)$') {
        throw 'Docker Desktop is set to Windows containers. In the menu of its icon near the clock choose "Switch to Linux containers", then try again.'
    }
    $Cpus = [int]$Matches[1]
    if ($Phone) {
        $Version = (Get-DockerAnswer 'compose', 'version', '--short') -replace '^v?([0-9.]+).*$', '$1' -as [version]
        if ($Version -and $Version -lt [version]'2.24.4') { throw 'Phones need Docker Compose 2.24.4 or newer. Update Docker Desktop, or use -ComputerOnly.' }
    }

    # Half of the processor for the model, so that the computer stays usable. Limits in a file named .env go first.
    $env:PARLIAMO_PHONE_HOST = $Phone
    $env:PARLIAMO_DEFAULT_MODEL_CPUS = [Math]::Max(1, [Math]::Min(8, [Math]::Floor($Cpus / 2)))
    $env:PARLIAMO_DEFAULT_APP_CPUS = [Math]::Min(2, $Cpus)
    $script:Files = @('compose', '--project-name', 'gemma-teacher-portable', '--file', 'compose.yaml')
    if ($Mode -eq 'nvidia') { $script:Files += '--file', 'compose.gpu.yaml' }
    if ($Phone) { $script:Files += '--file', 'compose.phone.yaml' }
    $Setup = '--profile', 'setup', 'run', '--rm', '--no-deps', 'setup'

    switch ($Action) {
        'Stop' { Invoke-Compose 'stop'; Write-Host 'The teacher is stopped. Everything you learned is saved.'; exit 0 }
        'Status' { Invoke-Compose 'ps'; exit 0 }
        'Logs' { Invoke-Compose 'logs', '--tail', '80', '--follow', 'app', 'ollama'; exit 0 }
    }
    Set-Choice '.portable-mode' $Mode
    Set-Choice '.portable-phone' $Phone

    if ($Update -or $null -eq (Get-DockerAnswer 'image', 'inspect', 'parliamo-portable:local')) {
        Write-Host 'Preparing the program...'
        Invoke-Compose 'build', 'app'
    }
    Invoke-Compose 'up', '--detach', '--wait', '--wait-timeout', '180', 'ollama'
    $Complete = $false
    if (-not $Update) { try { Invoke-Compose ($Setup + 'check'); $Complete = $true } catch { Write-Host '' } }
    if (-not $Complete) {
        Write-Host 'Downloading the teacher and its voices. The first time this is several GB: keep this window open.'
        Invoke-Compose ($Setup + 'setup')
    }
    Invoke-Compose 'up', '--detach', '--no-build', '--pull', 'never', '--no-deps', '--wait', '--wait-timeout', '180', 'app'

    $Port = "$(Invoke-Compose 'port', 'app', '8765')".Trim().Split(':')[-1]
    $Url = "http://127.0.0.1:$Port"
    Write-Host "`nReady: $Url`nTo stop: double-click stop_windows.cmd"
    if ($Phone) { Write-Host "On a phone in the same Wi-Fi: http://${Phone}:$Port/phone.html" }
    if (-not $NoBrowser) { Start-Process $(if ($PhoneSetup) { "$Url/phone.html" } else { $Url }) }
    exit 0
} catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Everything you learned is safe. More: start_windows.cmd -Action Logs'
    exit 1
}
