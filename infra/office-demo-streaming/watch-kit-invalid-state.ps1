# Office demo: recycle Kit after viewer disconnect (with reconnect window) or INVALID_STATE.
#
# Watches Kit stdout/stderr (kit-stream.log) and the carb Kit log for:
#   Client disconnected from WebRTC server  → wait ReconnectWaitSec for reconnect
#   Client connected to WebRTC server       → cancel pending recycle (same session)
#   NVST_R_INVALID_STATE                    → recycle (ignored during reconnect window)
# Also recycles on RDP handoff flag / Kit session Disc.
#
# Does NOT rebuild the web app or restart Vite - only Kit.
#
# Usage (from repo root):
#   powershell -ExecutionPolicy Bypass -File infra\office-demo-streaming\watch-kit-invalid-state.ps1
# Or:
#   startstream_office_demo_supervised.bat [scene]
#
# Env (optional; defaults match startstream_office_demo.bat):
#   YOUNITE_STREAM_PUBLIC_IP, YOUNITE_STREAM_MEDIA_PORT, YOUNITE_H264_MAX_PROFILE
#   YOUNITE_SCENE_NAME, YOUNITE_SKIP_BUILD
#   YOUNITE_KIT_RECYCLE_GRACE_SEC       (default 90 - ignore INVALID_STATE during Kit boot)
#   YOUNITE_KIT_RECYCLE_COOLDOWN_SEC    (default 30 - gap after INVALID_STATE / RDP recycles)
#   YOUNITE_KIT_RECONNECT_WAIT_SEC      (default 30 - after viewer disconnect, allow return)
#   YOUNITE_VIEWER_SLOT_PORT            (default 5174 - single-viewer claim API for Vite proxy)

param(
    [string]$Scene = "",
    [string]$Pattern = "NVST_R_INVALID_STATE",
    [int]$GraceSec = 0,
    [int]$CooldownSec = 0,
    [int]$ReconnectWaitSec = 0
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$KitRoot = Join-Path $RepoRoot "kit-app-template-main"
$LogDir = Join-Path $PSScriptRoot "logs"
$KitLog = Join-Path $LogDir "kit-stream.log"
$SupervisorLog = Join-Path $LogDir "kit-supervisor.log"

$ClientDisconnectedPattern = "Client disconnected from WebRTC server"
$ClientConnectedPattern = "Client connected to WebRTC server"
$StageCoreLostPattern = "WebRTC connection lost"
$StageCoreEstablishedPattern = "WebRTC connection established"

if (-not (Test-Path $KitRoot)) {
    throw "kit-app-template-main not found at $KitRoot"
}
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# Defaults aligned with startstream_office_demo.bat
if (-not $env:YOUNITE_STREAM_PUBLIC_IP) { $env:YOUNITE_STREAM_PUBLIC_IP = "80.75.102.162" }
if (-not $env:YOUNITE_H264_MAX_PROFILE) { $env:YOUNITE_H264_MAX_PROFILE = "1" }
if (-not $env:YOUNITE_STREAM_MEDIA_PORT) { $env:YOUNITE_STREAM_MEDIA_PORT = "49101" }
if (-not $env:YOUNITE_SKIP_BUILD) { $env:YOUNITE_SKIP_BUILD = "1" }
if ($Scene) { $env:YOUNITE_SCENE_NAME = $Scene }
if (-not $env:YOUNITE_SCENE_NAME) { $env:YOUNITE_SCENE_NAME = "main_scene" }

if ($GraceSec -le 0) {
    if ($env:YOUNITE_KIT_RECYCLE_GRACE_SEC) { $GraceSec = [int]$env:YOUNITE_KIT_RECYCLE_GRACE_SEC }
    else { $GraceSec = 90 }
}
if ($CooldownSec -le 0) {
    if ($env:YOUNITE_KIT_RECYCLE_COOLDOWN_SEC) { $CooldownSec = [int]$env:YOUNITE_KIT_RECYCLE_COOLDOWN_SEC }
    else { $CooldownSec = 30 }
}
if ($ReconnectWaitSec -le 0) {
    if ($env:YOUNITE_KIT_RECONNECT_WAIT_SEC) { $ReconnectWaitSec = [int]$env:YOUNITE_KIT_RECONNECT_WAIT_SEC }
    else { $ReconnectWaitSec = 30 }
}

$ViewerSlotPort = 5174
if ($env:YOUNITE_VIEWER_SLOT_PORT -and $env:YOUNITE_VIEWER_SLOT_PORT -match '^\d+$') {
    $ViewerSlotPort = [int]$env:YOUNITE_VIEWER_SLOT_PORT
}
$ViewerSlotTtlSec = 90
$script:ViewerSlotState = @{
    HolderId      = $null
    LastHeartbeat = $null
}

function Write-Supervisor {
    param([string]$Message)
    $line = "{0:u} {1}" -f (Get-Date).ToUniversalTime(), $Message
    Write-Host $line
    Add-Content -Path $SupervisorLog -Value $line
}

function Get-ListeningPids {
    param([int]$Port)
    $pids = @()
    try {
        $rows = netstat -aon | Select-String ":$Port" | Select-String "LISTENING"
        foreach ($row in $rows) {
            $parts = ($row.ToString() -split "\s+") | Where-Object { $_ -ne "" }
            $procId = $parts[-1]
            if ($procId -match "^\d+$") { $pids += [int]$procId }
        }
    } catch { }
    return ($pids | Select-Object -Unique)
}

function Get-OfficeKitProcessIds {
    $ids = New-Object System.Collections.Generic.HashSet[int]
    foreach ($p in (Get-ListeningPids -Port 49100)) { [void]$ids.Add($p) }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            ($_.Name -eq "kit.exe" -and $_.CommandLine -match "younite\.usd_viewer_streaming") -or
            ($_.CommandLine -match "launch-kit-once\.bat") -or
            ($_.CommandLine -match "repo\.bat launch younite\.usd_viewer_streaming")
        } |
        ForEach-Object { [void]$ids.Add([int]$_.ProcessId) }
    return @($ids)
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    # Never kill the supervisor itself (or its parent console).
    if ($ProcessId -eq $PID) { return }
    try {
        $parentId = (Get-CimInstance Win32_Process -Filter "ProcessId = $PID" -ErrorAction SilentlyContinue).ParentProcessId
        if ($ProcessId -eq $parentId) { return }
    } catch { }

    # cmd swallows taskkill stderr so ErrorActionPreference=Stop cannot abort the loop
    # when a child is already exiting / access-denied ("could not be terminated").
    $null = cmd /c "taskkill /F /T /PID $ProcessId >nul 2>&1"
}

function Stop-OfficeKit {
    param(
        [System.Diagnostics.Process]$Launcher = $null,
        [int]$WaitSec = 45
    )
    Write-Supervisor "Stopping Kit fully before any new launch..."

    try {
        if ($null -ne $Launcher -and -not $Launcher.HasExited) {
            Stop-ProcessTree -ProcessId $Launcher.Id
        }

        # Plain startstream.bat titles the window; supervised uses --no-window / minimized bat.
        $null = cmd /c 'taskkill /FI "WINDOWTITLE eq USD Viewer Streaming*" /T /F >nul 2>&1'

        $targets = Get-OfficeKitProcessIds
        foreach ($procId in $targets) {
            Stop-ProcessTree -ProcessId $procId
        }

        $deadline = (Get-Date).AddSeconds($WaitSec)
        while ((Get-Date) -lt $deadline) {
            $left = Get-OfficeKitProcessIds
            $listening = Get-ListeningPids -Port 49100
            if ($left.Count -eq 0 -and $listening.Count -eq 0) {
                Write-Supervisor "Kit gone; port 49100 free."
                # Brief settle so TIME_WAIT / GPU teardown does not race the next launch.
                Start-Sleep -Seconds 2
                return $true
            }
            foreach ($procId in ($left + $listening | Select-Object -Unique)) {
                Stop-ProcessTree -ProcessId $procId
            }
            Start-Sleep -Milliseconds 500
        }

        $left = Get-OfficeKitProcessIds
        $listening = Get-ListeningPids -Port 49100
        Write-Supervisor "WARNING: Kit cleanup timed out after ${WaitSec}s (pids=$($left -join ','), listen49100=$($listening -join ','))"
        return $false
    } catch {
        Write-Supervisor "WARNING: Stop-OfficeKit error (continuing): $($_.Exception.Message)"
        return $false
    }
}

function Get-SceneUsda {
    $name = $env:YOUNITE_SCENE_NAME.Trim()
    if (-not $name.EndsWith(".usda")) { $name = "$name.usda" }
    return "./source/data/scenes/$name"
}

function Start-OfficeKit {
    $gone = Stop-OfficeKit -WaitSec 45
    if (-not $gone) {
        Write-Supervisor "Refusing to start Kit while previous instance may still be alive."
        return $null
    }

    # Fresh log per Kit life so old INVALID_STATE / disconnect lines cannot re-trigger.
    $header = "# Kit stream log started {0:u}" -f (Get-Date).ToUniversalTime()
    Set-Content -Path $KitLog -Value $header -Encoding UTF8

    $sceneArg = "--/app/auto_load_usd=$(Get-SceneUsda)"
    $publicIpArg = "--/exts/omni.kit.livestream.app/primaryStream/publicIp=$($env:YOUNITE_STREAM_PUBLIC_IP)"
    $mediaPortArg = "--/exts/omni.kit.livestream.app/primaryStream/streamPort=$($env:YOUNITE_STREAM_MEDIA_PORT)"
    $h264Arg = "--/video/maxH264Profile=$($env:YOUNITE_H264_MAX_PROFILE)"

    $inner = @(
        "call repo.bat launch younite.usd_viewer_streaming_dev.kit --",
        $sceneArg,
        $publicIpArg,
        $mediaPortArg,
        $h264Arg,
        "--no-window",
        "--enable-crash-reporter",
        "--enable-memory-monitoring",
        "--enable omni.ujitso.client",
        "--/rtx/hydra/geometrystreaming/enabled=true",
        "--/UJITSO/enabled=false",
        "--/persistent/UJITSO/geometry=false"
    ) -join " "

    # Capture kit/repo stdout+stderr into the watched log.
    $bat = Join-Path $LogDir "launch-kit-once.bat"
    @(
        "@echo off"
        "cd /d `"$KitRoot`""
        "$inner >> `"$KitLog`" 2>&1"
    ) | Set-Content -Path $bat -Encoding ASCII

    Write-Supervisor "Starting Kit (log=$KitLog)"
    Write-Supervisor "  publicIp=$($env:YOUNITE_STREAM_PUBLIC_IP) mediaPort=$($env:YOUNITE_STREAM_MEDIA_PORT) h264=$($env:YOUNITE_H264_MAX_PROFILE) scene=$($env:YOUNITE_SCENE_NAME)"

    $proc = Start-Process -FilePath $bat -PassThru -WindowStyle Minimized
    return $proc
}

function Clear-ViewerSlotState {
    param([string]$Reason = "")
    if ($script:ViewerSlotState.HolderId) {
        $msg = "Viewer slot released (was $($script:ViewerSlotState.HolderId))"
        if ($Reason) { $msg = "$msg - $Reason" }
        Write-Supervisor $msg
    }
    $script:ViewerSlotState.HolderId = $null
    $script:ViewerSlotState.LastHeartbeat = $null
}

function Test-ViewerSlotExpired {
    if (-not $script:ViewerSlotState.HolderId) { return $false }
    if ($null -eq $script:ViewerSlotState.LastHeartbeat) { return $true }
    return ((Get-Date) - $script:ViewerSlotState.LastHeartbeat).TotalSeconds -gt $ViewerSlotTtlSec
}

function Read-HttpBodyText {
    param([System.Net.HttpListenerRequest]$Request)
    if (-not $Request.HasEntityBody) { return "" }
    $reader = New-Object System.IO.StreamReader($Request.InputStream, $Request.ContentEncoding)
    try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
}

function Write-JsonResponse {
    param(
        [System.Net.HttpListenerResponse]$Response,
        [int]$StatusCode,
        [hashtable]$Body
    )
    $json = ($Body | ConvertTo-Json -Compress)
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $Response.StatusCode = $StatusCode
    $Response.ContentType = "application/json; charset=utf-8"
    $Response.Headers.Add("Cache-Control", "no-store")
    $Response.ContentLength64 = $bytes.Length
    $Response.OutputStream.Write($bytes, 0, $bytes.Length)
    $Response.OutputStream.Close()
}

function Start-ViewerSlotServer {
    param([int]$Port)
    $listener = New-Object System.Net.HttpListener
    $prefix = "http://127.0.0.1:$Port/"
    $listener.Prefixes.Add($prefix)
    try {
        $listener.Start()
        # BeginGetContext (not Pending+GetContext) — sync GetContext can wedge the
        # supervisor watch loop and leave phones on a blank black claim screen.
        $script:ViewerSlotAsyncResult = $listener.BeginGetContext($null, $null)
        Write-Supervisor "Viewer slot API listening on $prefix (TTL ${ViewerSlotTtlSec}s)"
        return $listener
    } catch {
        Write-Supervisor "WARNING: viewer slot API failed to bind $prefix - $($_.Exception.Message)"
        try { $listener.Close() } catch { }
        return $null
    }
}

function Handle-ViewerSlotContext {
    param([System.Net.HttpListenerContext]$Context)
    $req = $Context.Request
    $res = $Context.Response
    try {
        $path = $req.Url.AbsolutePath.TrimEnd('/')
        if (-not $path) { $path = "/" }
        $method = $req.HttpMethod.ToUpperInvariant()

        if ($method -eq "GET" -and ($path -eq "/viewer-slot" -or $path -eq "/")) {
            $occupied = [bool]$script:ViewerSlotState.HolderId
            Write-JsonResponse -Response $res -StatusCode 200 -Body @{
                occupied = $occupied
                holderId = $(if ($occupied) { $script:ViewerSlotState.HolderId } else { $null })
            }
            return
        }

        $bodyText = Read-HttpBodyText -Request $req
        $clientId = $null
        if ($bodyText) {
            try {
                $parsed = $bodyText | ConvertFrom-Json
                if ($parsed.clientId) { $clientId = [string]$parsed.clientId }
            } catch { }
        }

        if ($method -eq "POST" -and $path -eq "/viewer-slot/claim") {
            if (-not $clientId) {
                Write-JsonResponse -Response $res -StatusCode 400 -Body @{
                    ok = $false; error = "missing_client_id"
                }
                return
            }
            if (Test-ViewerSlotExpired) {
                Clear-ViewerSlotState -Reason "heartbeat TTL expired before claim"
            }
            $holder = $script:ViewerSlotState.HolderId
            if ($holder -and $holder -ne $clientId) {
                Write-Supervisor "Viewer slot claim denied (held by $holder, asked by $clientId)"
                Write-JsonResponse -Response $res -StatusCode 409 -Body @{
                    ok      = $false
                    error   = "user_already_assigned"
                    message = "A user is already assigned to this stream"
                }
                return
            }
            $script:ViewerSlotState.HolderId = $clientId
            $script:ViewerSlotState.LastHeartbeat = Get-Date
            if (-not $holder) {
                Write-Supervisor "Viewer slot claimed by $clientId"
            }
            Write-JsonResponse -Response $res -StatusCode 200 -Body @{
                ok = $true; clientId = $clientId; occupied = $true
            }
            return
        }

        if ($method -eq "POST" -and $path -eq "/viewer-slot/heartbeat") {
            if (-not $clientId -or $clientId -ne $script:ViewerSlotState.HolderId) {
                Write-JsonResponse -Response $res -StatusCode 409 -Body @{
                    ok = $false; error = "not_holder"
                }
                return
            }
            $script:ViewerSlotState.LastHeartbeat = Get-Date
            Write-JsonResponse -Response $res -StatusCode 200 -Body @{ ok = $true }
            return
        }

        if ($method -eq "POST" -and $path -eq "/viewer-slot/release") {
            if ($clientId -and $clientId -eq $script:ViewerSlotState.HolderId) {
                Clear-ViewerSlotState -Reason "client release"
            }
            Write-JsonResponse -Response $res -StatusCode 200 -Body @{ ok = $true }
            return
        }

        Write-JsonResponse -Response $res -StatusCode 404 -Body @{ ok = $false; error = "not_found" }
    } catch {
        try {
            Write-JsonResponse -Response $res -StatusCode 500 -Body @{
                ok = $false; error = "server_error"
            }
        } catch { }
    }
}

function Process-ViewerSlotRequests {
    param([System.Net.HttpListener]$Listener)
    if ($null -eq $Listener -or -not $Listener.IsListening) { return }

    if (Test-ViewerSlotExpired) {
        Clear-ViewerSlotState -Reason "heartbeat TTL expired"
    }

    # Non-blocking: only complete when a request is ready, then arm the next BeginGetContext.
    $maxPerTick = 8
    for ($i = 0; $i -lt $maxPerTick; $i++) {
        if ($null -eq $script:ViewerSlotAsyncResult) {
            try {
                $script:ViewerSlotAsyncResult = $Listener.BeginGetContext($null, $null)
            } catch {
                $script:ViewerSlotAsyncResult = $null
                return
            }
        }
        if (-not $script:ViewerSlotAsyncResult.IsCompleted) { return }

        $ctx = $null
        try {
            $ctx = $Listener.EndGetContext($script:ViewerSlotAsyncResult)
        } catch {
            $script:ViewerSlotAsyncResult = $null
            return
        }
        $script:ViewerSlotAsyncResult = $null
        if ($null -ne $ctx) {
            Handle-ViewerSlotContext -Context $ctx
        }
        try {
            $script:ViewerSlotAsyncResult = $Listener.BeginGetContext($null, $null)
        } catch {
            $script:ViewerSlotAsyncResult = $null
            return
        }
    }
}

function Test-RecycleRequestPending {
    return (Test-Path (Join-Path $LogDir "recycle-request.flag"))
}

function Clear-RecycleRequest {
    $flag = Join-Path $LogDir "recycle-request.flag"
    if (Test-Path $flag) {
        try { Remove-Item -Force $flag -ErrorAction SilentlyContinue } catch { }
    }
}

function Test-KitSessionDisconnected {
    $kitSessions = @()
    Get-CimInstance Win32_Process -Filter "Name = 'kit.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match "younite\.usd_viewer_streaming" } |
        ForEach-Object { $kitSessions += [int]$_.SessionId }
    if ($kitSessions.Count -eq 0) { return $false }

    try {
        $rows = & query.exe session 2>$null
        foreach ($sid in ($kitSessions | Select-Object -Unique)) {
            foreach ($row in $rows) {
                if ($row -match ("\s" + $sid + "\s") -and $row -match "\bDisc\b") {
                    return $true
                }
            }
        }
    } catch { }
    return $false
}

function Resolve-CarbKitLogPath {
    param([string]$StreamLogPath)
    # Only trust the path Kit printed into THIS run's stream log.
    # Falling back to "newest kit_*.log" races the previous session's file and
    # permanently misses Client connected/disconnected lines.
    if (-not (Test-Path $StreamLogPath)) { return $null }
    $found = $null
    foreach ($line in (Get-Content -Path $StreamLogPath -ErrorAction SilentlyContinue)) {
        if ($line -match "Logging to file:\s+'?([^']+\.log)'?") {
            $candidate = $Matches[1].Trim()
            if (Test-Path $candidate) { $found = $candidate }
        }
    }
    return $found
}

function Sync-CarbLogCursor {
    param(
        [hashtable]$Cursor,
        [string]$StreamLogPath
    )
    $resolved = Resolve-CarbKitLogPath -StreamLogPath $StreamLogPath
    if (-not $resolved) { return $Cursor }
    if ($Cursor.Path -eq $resolved) { return $Cursor }
    Write-Supervisor "Carb Kit log: $resolved"
    # New file for this Kit life — read from start so we do not miss early events.
    return @{ Path = $resolved; Offset = 0 }
}

function New-LogCursor {
    param([string]$Path)
    $offset = 0
    if ($Path -and (Test-Path $Path)) {
        $offset = (Get-Item $Path).Length
    }
    return @{ Path = $Path; Offset = $offset }
}

function Read-NewLogLines {
    param([hashtable]$Cursor)
    $lines = New-Object System.Collections.Generic.List[string]
    if (-not $Cursor.Path) { return $lines }
    if (-not (Test-Path $Cursor.Path)) { return $lines }

    $len = (Get-Item $Cursor.Path).Length
    if ($len -lt $Cursor.Offset) {
        $Cursor.Offset = 0
    }
    if ($len -le $Cursor.Offset) { return $lines }

    $encoding = [System.Text.Encoding]::UTF8
    $fs = [System.IO.File]::Open(
        $Cursor.Path,
        [System.IO.FileMode]::Open,
        [System.IO.FileAccess]::Read,
        [System.IO.FileShare]::ReadWrite
    )
    try {
        $null = $fs.Seek($Cursor.Offset, [System.IO.SeekOrigin]::Begin)
        $sr = New-Object System.IO.StreamReader($fs, $encoding, $true)
        try {
            while ($null -ne ($line = $sr.ReadLine())) {
                $lines.Add($line)
            }
            $Cursor.Offset = $fs.Position
        } finally {
            $sr.Dispose()
        }
    } finally {
        $fs.Dispose()
    }
    return $lines
}

function Test-LineClientDisconnected {
    param([string]$Line)
    return ($Line -match [regex]::Escape($ClientDisconnectedPattern)) -or
           ($Line -match [regex]::Escape($StageCoreLostPattern))
}

function Test-LineClientConnected {
    param([string]$Line)
    return ($Line -match [regex]::Escape($ClientConnectedPattern)) -or
           ($Line -match [regex]::Escape($StageCoreEstablishedPattern))
}

function Wait-ForRecycleTrigger {
    param(
        [System.Diagnostics.Process]$Process,
        [string]$StreamLogPath,
        [string]$MatchPattern,
        [datetime]$IgnoreUntil,
        [int]$ReconnectWait,
        [int]$StableSec = 12,
        [System.Net.HttpListener]$SlotListener = $null
    )

    $streamCursor = New-LogCursor -Path $StreamLogPath
    $carbCursor = @{ Path = $null; Offset = 0 }
    Write-Supervisor "Waiting for Kit carb log path (from stream log 'Logging to file')"

    # reconnectDeadline: after clean disconnect, allow return before recycling.
    # stableUntil: after signaling reconnect, require quiet period without BUSY/INVALID.
    # Early Client connected before scene.loaded is NORMAL (scene boot ~30-45s) — do not
    # treat it as a leftover-tab poison; clear the flag when scene becomes ready.
    $reconnectDeadline = $null
    $stableUntil = $null
    $hadClient = $false
    $sceneLoaded = $false
    $busyWhileHeld = 0

    while ($true) {
        Process-ViewerSlotRequests -Listener $SlotListener

        if ($Process.HasExited) {
            Write-Supervisor "Kit process exited (code=$($Process.ExitCode))"
            return @{ Reason = "exited"; Cooldown = $CooldownSec }
        }

        if (Test-RecycleRequestPending) {
            Write-Supervisor "Detected recycle-request.flag (RDP handoff)"
            Clear-RecycleRequest
            return @{ Reason = "rdp-handoff"; Cooldown = 0 }
        }

        if (Test-KitSessionDisconnected) {
            Write-Supervisor "Detected Kit session Disconnected (RDP Disc) - recycling after handoff window"
            Start-Sleep -Seconds 5
            Clear-RecycleRequest
            return @{ Reason = "rdp-disconnected"; Cooldown = $CooldownSec }
        }

        $carbCursor = Sync-CarbLogCursor -Cursor $carbCursor -StreamLogPath $StreamLogPath

        $newLines = @()
        $newLines += Read-NewLogLines -Cursor $streamCursor
        $newLines += Read-NewLogLines -Cursor $carbCursor

        foreach ($line in $newLines) {
            if ($line -match "scene\.loaded dispatched" -or $line -match "startup_timing: scene_loaded") {
                if (-not $sceneLoaded) {
                    $sceneLoaded = $true
                    Write-Supervisor "Scene loaded"
                    if ($hadClient) {
                        Write-Supervisor "Client already signaling (connected during scene load) - treating as active session"
                    }
                }
            }

            if ($line -match "poisoned NVST session") {
                Write-Supervisor "Detected: $line"
                return @{ Reason = "poisoned-nvst"; Cooldown = 0 }
            }

            if (Test-LineClientConnected $line) {
                if (-not $sceneLoaded) {
                    $hadClient = $true
                    Write-Supervisor "Early Client connected (before scene.loaded) - keep session; wait for scene ready"
                    continue
                }
                $hadClient = $true
                $busyWhileHeld = 0
                if ($null -ne $reconnectDeadline) {
                    $stableUntil = (Get-Date).AddSeconds($StableSec)
                    Write-Supervisor "Client signaling connected - requiring ${StableSec}s without BUSY/INVALID (until $($stableUntil.ToString('HH:mm:ss')))"
                }
                continue
            }

            if (Test-LineClientDisconnected $line) {
                if (-not $sceneLoaded) {
                    Write-Supervisor "Ignoring disconnect before scene.loaded"
                    continue
                }
                if (-not $hadClient) {
                    Write-Supervisor "Ignoring disconnect with no held client"
                    continue
                }
                $reconnectDeadline = (Get-Date).AddSeconds($ReconnectWait)
                $stableUntil = $null
                $busyWhileHeld = 0
                Write-Supervisor "Client disconnected - waiting ${ReconnectWait}s for stable return (until $($reconnectDeadline.ToString('HH:mm:ss')))"
                continue
            }

            $isBusy = $line -match "NVST_R_BUSY"
            $isInvalid = $line -match $MatchPattern

            if ($isBusy -or $isInvalid) {
                if ($null -ne $stableUntil) {
                    # Reconnect looked promising then failed — free the slot via recycle.
                    $busyLabel = if ($isBusy) { "BUSY" } else { "INVALID_STATE" }
                    Write-Supervisor "Reconnect unstable ($busyLabel) - recycling Kit immediately"
                    return @{ Reason = "client-reconnect-busy"; Cooldown = 0 }
                }
                if ($null -ne $reconnectDeadline) {
                    # Slot still draining after disconnect — keep waiting; do not recycle yet.
                    continue
                }
                if ($isBusy -and $hadClient -and $sceneLoaded) {
                    $busyWhileHeld++
                    # Second device hammering a held slot — recycle only after repeated BUSY.
                    if ($busyWhileHeld -ge 3) {
                        Write-Supervisor "Stuck NVST slot (BUSY while client held, count=$busyWhileHeld) - recycling"
                        return @{ Reason = "stuck-slot-busy"; Cooldown = 0 }
                    }
                    continue
                }
                if ($isInvalid) {
                    if ((Get-Date) -lt $IgnoreUntil) {
                        Write-Supervisor "Ignoring $MatchPattern during startup grace"
                        continue
                    }
                    Write-Supervisor "Detected: $line"
                    return @{ Reason = "matched"; Cooldown = $CooldownSec }
                }
                continue
            }
        }

        if ($null -ne $stableUntil -and (Get-Date) -ge $stableUntil) {
            Write-Supervisor "Client return stayed healthy for ${StableSec}s - keeping Kit session"
            $reconnectDeadline = $null
            $stableUntil = $null
        }

        if ($null -ne $reconnectDeadline -and $null -eq $stableUntil -and (Get-Date) -ge $reconnectDeadline) {
            Write-Supervisor "Reconnect window expired (${ReconnectWait}s) - recycling Kit immediately"
            return @{ Reason = "client-disconnect-timeout"; Cooldown = 0 }
        }

        Start-Sleep -Milliseconds 500
    }
}

Write-Supervisor "=== Office Kit recycle supervisor ==="
Write-Supervisor "Pattern=$Pattern grace=${GraceSec}s cooldown=${CooldownSec}s reconnectWait=${ReconnectWaitSec}s"
Write-Supervisor "Viewer disconnect: wait ${ReconnectWaitSec}s for reconnect, else recycle immediately"
Write-Supervisor "Also recycles on RDP handoff flag / Kit session Disc"
Write-Supervisor "Single-viewer claim API: http://127.0.0.1:${ViewerSlotPort}/viewer-slot"
Write-Supervisor "Ctrl+C stops the supervisor (Kit will also be stopped)."
Clear-RecycleRequest
Clear-ViewerSlotState -Reason "supervisor start"
$script:ViewerSlotAsyncResult = $null

$slotListener = Start-ViewerSlotServer -Port $ViewerSlotPort
$kitProc = $null
try {
    while ($true) {
        try {
            Process-ViewerSlotRequests -Listener $slotListener
            $kitProc = Start-OfficeKit
            if ($null -eq $kitProc) {
                Write-Supervisor "Retrying stop+start after ${CooldownSec}s..."
                Start-Sleep -Seconds $CooldownSec
                continue
            }
            $ignoreUntil = (Get-Date).AddSeconds($GraceSec)
            Write-Supervisor "Watching for viewer disconnect / $Pattern / RDP (grace until $($ignoreUntil.ToString('HH:mm:ss')))"

            $result = Wait-ForRecycleTrigger `
                -Process $kitProc `
                -StreamLogPath $KitLog `
                -MatchPattern $Pattern `
                -IgnoreUntil $ignoreUntil `
                -ReconnectWait $ReconnectWaitSec `
                -SlotListener $slotListener

            $waitSec = [int]$result.Cooldown
            Write-Supervisor "Recycle trigger: $($result.Reason) - stopping Kit fully, then cooldown ${waitSec}s"
            if ($result.Reason -eq "client-disconnect-timeout") {
                Clear-ViewerSlotState -Reason "viewer disconnect timeout"
            }
            Stop-OfficeKit -Launcher $kitProc -WaitSec 45 | Out-Null
            $kitProc = $null
            Clear-RecycleRequest
            if ($waitSec -gt 0) {
                $deadline = (Get-Date).AddSeconds($waitSec)
                while ((Get-Date) -lt $deadline) {
                    Process-ViewerSlotRequests -Listener $slotListener
                    Start-Sleep -Milliseconds 250
                }
            }
        } catch {
            # Keep the supervisor alive across transient kill/start failures.
            Write-Supervisor "ERROR in recycle loop (will retry): $($_.Exception.Message)"
            try { Stop-OfficeKit -Launcher $kitProc -WaitSec 45 | Out-Null } catch { }
            $kitProc = $null
            Clear-RecycleRequest
            Start-Sleep -Seconds $CooldownSec
        }
    }
} finally {
    Write-Supervisor "Supervisor stopping - cleaning up Kit"
    try { Stop-OfficeKit -Launcher $kitProc -WaitSec 45 | Out-Null } catch { }
    Clear-ViewerSlotState -Reason "supervisor stop"
    $script:ViewerSlotAsyncResult = $null
    if ($null -ne $slotListener) {
        try { $slotListener.Stop() } catch { }
        try { $slotListener.Close() } catch { }
    }
}
