# Hand off disconnected RDP sessions to the local console (tscon /dest:console)
# and request a Kit recycle. Intended to run elevated (Scheduled Task / SYSTEM)
# on RemoteDisconnect — plain RDP Disconnect otherwise kills NVENC for Kit.
#
# Also safe to run manually as admin after an accidental Disconnect.
# Interactive leave: return-session-to-console.ps1 calls this with -IncludeActiveRdp.

param(
    [string]$LogDir = "",
    [switch]$SkipRecycleRequest,
    [switch]$IncludeActiveRdp
)

$ErrorActionPreference = "Continue"

if (-not $LogDir) {
    $LogDir = Join-Path $PSScriptRoot "logs"
}
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$HandoffLog = Join-Path $LogDir "rdp-handoff.log"
$RecycleFlag = Join-Path $LogDir "recycle-request.flag"

function Write-Handoff {
    param([string]$Message)
    $line = "{0:u} {1}" -f (Get-Date).ToUniversalTime(), $Message
    Add-Content -Path $HandoffLog -Value $line -ErrorAction SilentlyContinue
    Write-Host $line
}

$tscon = Join-Path $env:WINDIR "System32\tscon.exe"
if (-not (Test-Path $tscon)) {
    Write-Handoff "ERROR: tscon.exe missing"
    exit 1
}

Write-Handoff "Handoff start (IncludeActiveRdp=$IncludeActiveRdp)"

$targets = New-Object System.Collections.Generic.HashSet[int]

try {
    $rows = & query.exe session 2>$null
    foreach ($row in $rows) {
        if ($row -match "services|Listen|\bConn\b") { continue }
        $nums = [regex]::Matches($row, "\d+") | ForEach-Object { [int]$_.Value }
        if ($nums.Count -lt 1) { continue }
        $sid = $nums[0]
        if ($sid -le 0 -or $sid -ge 65536) { continue }

        $isDisc = $row -match "\bDisc\b"
        $isActiveRdp = $IncludeActiveRdp -and ($row -match "rdp-tcp") -and ($row -match "\bActive\b")
        if ($isDisc -or $isActiveRdp) {
            [void]$targets.Add($sid)
        }
    }
} catch {
    Write-Handoff "query session failed: $($_.Exception.Message)"
}

if ($IncludeActiveRdp) {
    $sid = [System.Diagnostics.Process]::GetCurrentProcess().SessionId
    if ($sid -gt 0) { [void]$targets.Add([int]$sid) }
}

# Always include Kit's session if it is Disc (or when forcing active handoff).
Get-CimInstance Win32_Process -Filter "Name = 'kit.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match "younite\.usd_viewer_streaming" } |
    ForEach-Object {
        $sid = [int]$_.SessionId
        if ($sid -le 0) { return }
        if ($IncludeActiveRdp) {
            [void]$targets.Add($sid)
            return
        }
        try {
            $rows = & query.exe session 2>$null
            foreach ($row in $rows) {
                if ($row -match ("\s" + $sid + "\s") -and $row -match "\bDisc\b") {
                    [void]$targets.Add($sid)
                }
            }
        } catch { }
    }

Write-Handoff ("Target session ids: " + (($targets | Sort-Object) -join ","))

if ($targets.Count -eq 0) {
    Write-Handoff "No Disc/target sessions found"
    if (-not $SkipRecycleRequest) {
        Set-Content -Path $RecycleFlag -Value ("reason=rdp-disconnect-no-session`r`nutc={0:u}" -f (Get-Date).ToUniversalTime()) -Encoding UTF8
    }
    exit 3
}

$ok = 0
foreach ($sid in ($targets | Sort-Object)) {
    Write-Handoff "tscon $sid /dest:console"
    $null = cmd /c "`"$tscon`" $sid /dest:console >nul 2>&1"
    if ($LASTEXITCODE -eq 0) {
        $ok++
        Write-Handoff "tscon $sid OK"
    } else {
        Write-Handoff "tscon $sid failed exit=$LASTEXITCODE"
    }
}

if (-not $SkipRecycleRequest) {
    $payload = @"
reason=rdp-disconnect-handoff
utc={0:u}
sessions={1}
"@ -f (Get-Date).ToUniversalTime(), (($targets | Sort-Object) -join ",")
    Set-Content -Path $RecycleFlag -Value $payload -Encoding UTF8
    Write-Handoff "Wrote recycle request: $RecycleFlag"
}

if ($ok -gt 0) { exit 0 }
exit 2
