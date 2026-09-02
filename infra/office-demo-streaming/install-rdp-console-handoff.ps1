# One-time admin install: on RDP RemoteDisconnect, hand session to console +
# request Kit recycle (so plain Disconnect no longer kills office demo stream).
#
# Run elevated from repo:
#   powershell -ExecutionPolicy Bypass -File infra\office-demo-streaming\install-rdp-console-handoff.ps1
#
# Uninstall:
#   powershell -ExecutionPolicy Bypass -File infra\office-demo-streaming\install-rdp-console-handoff.ps1 -Uninstall

param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$TaskName = "GoteverseOfficeDemoRdpConsoleHandoff"
$Script = Join-Path $PSScriptRoot "on-rdp-disconnect-handoff.ps1"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "ERROR: Run this script as Administrator (elevated PowerShell)."
    exit 1
}

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

if ($Uninstall) {
    Write-Host "Removed scheduled task '$TaskName'."
    exit 0
}

if (-not (Test-Path $Script)) {
    throw "Missing $Script"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""

# RemoteDisconnect = 4 (MSFT_TaskSessionStateChangeTrigger)
$triggerClass = Get-CimClass -ClassName MSFT_TaskSessionStateChangeTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
$trigger = $triggerClass | New-CimInstance -ClientOnly
$trigger.StateChange = 4
$trigger.Enabled = $true

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

$taskPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $taskPrincipal `
    -Description "Goteverse office demo: on RDP disconnect, tscon session to console and request Kit recycle for NVENC/WebRTC." `
    -Force | Out-Null

Write-Host "Installed scheduled task '$TaskName' (SYSTEM, RemoteDisconnect)."
Write-Host "Plain RDP Disconnect should now hand off to console; keep startstream_office_demo_supervised.bat running so Kit recycles."
Write-Host "Log: infra\office-demo-streaming\logs\rdp-handoff.log"
Write-Host "Uninstall: re-run this script with -Uninstall"
