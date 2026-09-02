# Office demo: recycle Kit when NVST enters INVALID_STATE.
#
# Watches a Kit stdout/stderr log. On:
#   [Error] [omni.kit.livestream.webrtc.plugin] NVST Error: NVST_R_INVALID_STATE
# kills the USD Viewer Streaming session and starts a fresh Kit launch
# (same publicIp / media port / H.264 overrides as startstream_office_demo.bat).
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
#   YOUNITE_KIT_RECYCLE_GRACE_SEC    (default 90 - ignore matches during Kit boot)
#   YOUNITE_KIT_RECYCLE_COOLDOWN_SEC (default 30 - min gap between recycles)

param(
    [string]$Scene = "",
    [string]$Pattern = "NVST_R_INVALID_STATE",
    [int]$GraceSec = 0,
    [int]$CooldownSec = 0
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$KitRoot = Join-Path $RepoRoot "kit-app-template-main"
$LogDir = Join-Path $PSScriptRoot "logs"
$KitLog = Join-Path $LogDir "kit-stream.log"
$SupervisorLog = Join-Path $LogDir "kit-supervisor.log"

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

    # Fresh log per Kit life so old INVALID_STATE lines cannot re-trigger.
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

function Wait-ForPatternOrExit {
    param(
        [System.Diagnostics.Process]$Process,
        [string]$LogPath,
        [string]$MatchPattern,
        [datetime]$IgnoreUntil
    )

    $encoding = [System.Text.Encoding]::UTF8
    $offset = 0
    if (Test-Path $LogPath) {
        $offset = (Get-Item $LogPath).Length
    }

    while ($true) {
        if ($Process.HasExited) {
            Write-Supervisor "Kit process exited (code=$($Process.ExitCode))"
            return "exited"
        }

        if (Test-RecycleRequestPending) {
            Write-Supervisor "Detected recycle-request.flag (RDP handoff)"
            Clear-RecycleRequest
            return "rdp-handoff"
        }

        if (Test-KitSessionDisconnected) {
            Write-Supervisor "Detected Kit session Disconnected (RDP Disc) - recycling after handoff window"
            # Give the scheduled handoff a moment to tscon before we kill Kit.
            Start-Sleep -Seconds 5
            Clear-RecycleRequest
            return "rdp-disconnected"
        }

        if (-not (Test-Path $LogPath)) {
            Start-Sleep -Milliseconds 400
            continue
        }

        $len = (Get-Item $LogPath).Length
        if ($len -gt $offset) {
            $fs = [System.IO.File]::Open(
                $LogPath,
                [System.IO.FileMode]::Open,
                [System.IO.FileAccess]::Read,
                [System.IO.FileShare]::ReadWrite
            )
            try {
                $null = $fs.Seek($offset, [System.IO.SeekOrigin]::Begin)
                $sr = New-Object System.IO.StreamReader($fs, $encoding, $true)
                try {
                    while ($null -ne ($line = $sr.ReadLine())) {
                        if ($line -match $MatchPattern) {
                            if ((Get-Date) -lt $IgnoreUntil) {
                                Write-Supervisor "Ignoring $MatchPattern during startup grace"
                                continue
                            }
                            Write-Supervisor "Detected: $line"
                            return "matched"
                        }
                    }
                    $offset = $fs.Position
                } finally {
                    $sr.Dispose()
                }
            } finally {
                $fs.Dispose()
            }
        } elseif ($len -lt $offset) {
            $offset = $len
        }

        Start-Sleep -Milliseconds 500
    }
}

Write-Supervisor "=== Office Kit recycle supervisor ==="
Write-Supervisor "Pattern=$Pattern grace=${GraceSec}s cooldown=${CooldownSec}s"
Write-Supervisor "Also recycles on RDP handoff flag / Kit session Disc"
Write-Supervisor "Ctrl+C stops the supervisor (Kit will also be stopped)."
Clear-RecycleRequest

$kitProc = $null
try {
    while ($true) {
        try {
            $kitProc = Start-OfficeKit
            if ($null -eq $kitProc) {
                Write-Supervisor "Retrying stop+start after ${CooldownSec}s..."
                Start-Sleep -Seconds $CooldownSec
                continue
            }
            $ignoreUntil = (Get-Date).AddSeconds($GraceSec)
            Write-Supervisor "Watching for $Pattern / RDP disconnect (grace until $($ignoreUntil.ToString('HH:mm:ss')))"

            $reason = Wait-ForPatternOrExit -Process $kitProc -LogPath $KitLog -MatchPattern $Pattern -IgnoreUntil $ignoreUntil

            Write-Supervisor "Recycle trigger: $reason - stopping Kit fully, then cooldown ${CooldownSec}s"
            Stop-OfficeKit -Launcher $kitProc -WaitSec 45 | Out-Null
            $kitProc = $null
            Clear-RecycleRequest
            Start-Sleep -Seconds $CooldownSec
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
}
