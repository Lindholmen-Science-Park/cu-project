# Open Kit WebRTC ports for an office internet demo (run as Administrator).
# Pair with office-edge UDP DNAT:
#   - classic Omniverse media: UDP 47998 → this machine (default Kit streamPort)
#   - optional 491xx range: UDP 49100-49200 if YOUNITE_STREAM_MEDIA_PORT=49101

$ErrorActionPreference = "Stop"

New-NetFirewallRule `
  -DisplayName "Goteverse Kit WebRTC UDP 47998" `
  -Direction Inbound `
  -Protocol UDP `
  -LocalPort 47998 `
  -Action Allow `
  -Profile Any `
  -ErrorAction SilentlyContinue | Out-Null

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

Write-Host "Opened inbound UDP 47998, UDP 49100-49200, and TCP 49100 (Goteverse Kit WebRTC)."
Write-Host "Edge DNAT must match Kit media port (default 47998 unless YOUNITE_STREAM_MEDIA_PORT is set)."
Write-Host "Close with .\close-demo-ports.ps1 after the demo."
