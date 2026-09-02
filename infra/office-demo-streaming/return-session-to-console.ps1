# Move THIS RDP session to the local console (tscon /dest:console), then ask
# the Kit supervisor to recycle. Prefer this over the RDP Disconnect button.
# If access denied, re-launches elevated.

$ErrorActionPreference = "Continue"
$ScriptDir = $PSScriptRoot
$Handoff = Join-Path $ScriptDir "on-rdp-disconnect-handoff.ps1"

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

Write-Host ""
Write-Host "Handing RDP session to local console (GPU stays alive for Kit stream)..."
Write-Host "Your RDP window should close; Kit/Vite keep running."
Write-Host ""

if (-not (Test-IsAdmin)) {
    Write-Host "Not elevated - re-launching as Administrator..."
    $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    try {
        Start-Process -FilePath "powershell.exe" -ArgumentList $arg -Verb RunAs -Wait
        exit $LASTEXITCODE
    } catch {
        Write-Host "ERROR: UAC elevation cancelled or failed."
        exit 1
    }
}

& $Handoff -IncludeActiveRdp
exit $LASTEXITCODE
