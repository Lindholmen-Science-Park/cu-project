# Open Kit WebRTC ports for an office internet demo (run as Administrator).
# Pair with office-edge UDP DNAT 49100-49200 → this machine.

$ErrorActionPreference = "Stop"

New-NetFirewallRule `
  -DisplayName "Goteverse Kit WebRTC UDP" `
  -Direction Inbound `
  -Protocol UDP `
  -LocalPort 49100-49200 `
  -Action Allow `
  -Profile Any `
  -ErrorAction SilentlyContinue | Out-Null

New-NetFirewallRule `
  -DisplayName "Goteverse Kit WebRTC TCP" `
  -Direction Inbound `
  -Protocol TCP `
  -LocalPort 49100 `
  -Action Allow `
  -Profile Any `
  -ErrorAction SilentlyContinue | Out-Null

Write-Host "Opened inbound UDP 49100-49200 and TCP 49100 (Goteverse Kit WebRTC)."
Write-Host "Remember: office edge must DNAT UDP 49100-49200 to this host's LAN IP."
Write-Host "Close with .\close-demo-ports.ps1 after the demo."
