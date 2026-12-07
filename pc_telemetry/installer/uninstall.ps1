<#
.SYNOPSIS
  Removes the agent service and the idle-helper task. Keeps the config, logs and
  any unsent data in C:\ProgramData\LabTwinAgent unless -RemoveData is given.
#>
param(
    [string]$Python = "python",
    [string]$InstallDir = "$env:ProgramFiles\LabTwinAgent",
    [switch]$RemoveData
)
$ErrorActionPreference = "Stop"
if (Get-Service LabTwinAgent -ErrorAction SilentlyContinue) {
    Stop-Service LabTwinAgent -ErrorAction SilentlyContinue
    & $Python (Join-Path $InstallDir "labtwin_service.py") remove
}
Unregister-ScheduledTask -TaskName "LabTwinIdleHelper" -Confirm:$false -ErrorAction SilentlyContinue
Get-Process pythonw -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*agent idle-helper*" } | Stop-Process -Force -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $InstallDir -ErrorAction SilentlyContinue
if ($RemoveData) { Remove-Item -Recurse -Force (Join-Path $env:ProgramData "LabTwinAgent") }
Write-Host "Uninstalled."
