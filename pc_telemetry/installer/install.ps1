<#
.SYNOPSIS
  Installs the Lab Digital Twin agent on one lab PC as an auto-start Windows service.

.DESCRIPTION
  Run from an elevated PowerShell in the pc_telemetry folder:
      powershell -ExecutionPolicy Bypass -File installer\install.ps1 -ConfigFile configs\PC01.json

  Needs Python 3.11+ (64-bit) installed "for all users" (python.org installer,
  tick "Install for all users" and "Add to PATH"). pywin32 services do not
  work reliably from a per-user Python or a virtual environment.

  What it does:
    1. Copies the agent to C:\Program Files\LabTwinAgent.
    2. Installs psutil and pywin32 into that Python and registers pywin32.
    3. Copies the config to C:\ProgramData\LabTwinAgent\config.json, readable
       only by SYSTEM and Administrators (it holds the PC's API key).
    4. Installs the LabTwinAgent service: automatic start, restart on failure.
    5. Adds a logon task that starts the idle helper in each user's session.
#>
param(
    [Parameter(Mandatory = $true)][string]$ConfigFile,
    [string]$Python = "python",
    [string]$InstallDir = "$env:ProgramFiles\LabTwinAgent"
)
$ErrorActionPreference = "Stop"

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this script from an elevated (Administrator) PowerShell."
}

$source = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $env:ProgramData "LabTwinAgent"
$pythonExe = (& $Python -c "import sys; print(sys.executable)").Trim()
$version = (& $pythonExe -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
if ([version]$version -lt [version]"3.11") { throw "Python 3.11 or newer is required (found $version)." }
$pythonw = Join-Path (Split-Path $pythonExe) "pythonw.exe"

# Validate the config before touching anything.
$cfg = Get-Content $ConfigFile -Raw | ConvertFrom-Json
if ($cfg.api_key -like "PASTE*") { throw "Put the PC's API key (flask create-agent-key $($cfg.computer_id)) in $ConfigFile first." }

Write-Host "Stopping any previous install..."
if (Get-Service LabTwinAgent -ErrorAction SilentlyContinue) {
    Stop-Service LabTwinAgent -ErrorAction SilentlyContinue
    & $pythonExe (Join-Path $InstallDir "labtwin_service.py") remove | Out-Null
}

Write-Host "Copying files to $InstallDir..."
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Copy-Item -Recurse -Force (Join-Path $source "agent") $InstallDir
Copy-Item -Force (Join-Path $source "labtwin_service.py"), (Join-Path $source "requirements.txt") $InstallDir

Write-Host "Installing Python packages..."
& $pythonExe -m pip install --upgrade -r (Join-Path $InstallDir "requirements.txt")
if ($LASTEXITCODE) { throw "pip install failed." }
# Registers pywin32's DLLs so pythonservice.exe can start (module name since pywin32 307).
& $pythonExe -m pywin32_postinstall -install | Out-Null
if ($LASTEXITCODE) {
    & $pythonExe (Join-Path (Split-Path $pythonExe) "Scripts\pywin32_postinstall.py") -install | Out-Null
}

Write-Host "Writing config to $dataDir..."
New-Item -ItemType Directory -Force -Path $dataDir, (Join-Path $dataDir "idle"), (Join-Path $dataDir "logs") | Out-Null
$configPath = Join-Path $dataDir "config.json"
Copy-Item -Force $ConfigFile $configPath
# The API key is a secret: only SYSTEM and Administrators may read the config.
icacls $configPath /inheritance:r /grant:r "*S-1-5-18:F" "*S-1-5-32-544:F" | Out-Null
# Users' idle helpers write their idle seconds here (no other data).
icacls (Join-Path $dataDir "idle") /grant "*S-1-5-32-545:(OI)(CI)M" | Out-Null

Write-Host "Checking the config and the server connection..."
Push-Location $InstallDir
& $pythonExe -m agent check --config $configPath
$checkFailed = $LASTEXITCODE
Pop-Location
if ($checkFailed) { Write-Warning "The check failed (see above). The service is installed anyway and will keep retrying." }

Write-Host "Installing the service..."
& $pythonExe (Join-Path $InstallDir "labtwin_service.py") --startup auto install
if ($LASTEXITCODE) { throw "Service installation failed." }
# Restart after 5 s on the first two failures, after 60 s afterwards; reset the count daily.
sc.exe failure LabTwinAgent reset= 86400 actions= restart/5000/restart/5000/restart/60000 | Out-Null
sc.exe failureflag LabTwinAgent 1 | Out-Null
Start-Service LabTwinAgent

Write-Host "Registering the idle helper for every user at logon..."
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "-m agent idle-helper" -WorkingDirectory $InstallDir
$trigger = New-ScheduledTaskTrigger -AtLogOn
$taskPrincipal = New-ScheduledTaskPrincipal -GroupId "S-1-5-32-545" -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "LabTwinIdleHelper" -Action $action -Trigger $trigger `
    -Principal $taskPrincipal -Settings $settings -Force | Out-Null

Write-Host ""
Write-Host "Installed. Service status:" (Get-Service LabTwinAgent).Status
Write-Host "Logs: $dataDir\logs\agent.log"
Write-Host "Log off and on again (or reboot) so the idle helper starts in your session."
