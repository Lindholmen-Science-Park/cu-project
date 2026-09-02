# Remove demo firewall rules created by open-demo-ports.ps1 (run as Administrator).

$ErrorActionPreference = "Continue"

Remove-NetFirewallRule -DisplayName "Goteverse Kit WebRTC UDP 47998" -ErrorAction SilentlyContinue
Remove-NetFirewallRule -DisplayName "Goteverse Kit WebRTC UDP" -ErrorAction SilentlyContinue
Remove-NetFirewallRule -DisplayName "Goteverse Kit WebRTC TCP" -ErrorAction SilentlyContinue

Write-Host "Removed Goteverse Kit WebRTC firewall rules (if present)."
Write-Host "Also close office-edge UDP DNAT (47998 and/or 49100-49200) when the demo ends."
