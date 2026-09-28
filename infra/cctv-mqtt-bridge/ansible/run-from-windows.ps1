<#
.SYNOPSIS
  From Windows, copy this package to Ubuntu over SSH (username + password) and run Ansible there.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\run-from-windows.ps1
#>
[CmdletBinding()]
param(
    [string]$UbuntuHost,
    [string]$UbuntuUser,
    [string]$UbuntuPassword
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Read-WindowsEnv {
    $path = Join-Path $PSScriptRoot "windows.env"
    if (-not (Test-Path $path)) { return }
    Get-Content -Path $path | ForEach-Object {
        $line = $_.Trim()
        if ($line -eq "" -or $line.StartsWith("#")) { return }
        $parts = $line.Split("=", 2)
        if ($parts.Count -ne 2) { return }
        $name = $parts[0].Trim()
        $value = $parts[1].Trim()
        switch ($name) {
            "UBUNTU_HOST" { if (-not $script:UbuntuHost) { $script:UbuntuHost = $value } }
            "UBUNTU_USER" { if (-not $script:UbuntuUser) { $script:UbuntuUser = $value } }
            "UBUNTU_PASSWORD" { if (-not $script:UbuntuPassword) { $script:UbuntuPassword = $value } }
        }
    }
}

function Ensure-PoshSsh {
    if (Get-Module -ListAvailable -Name Posh-SSH) {
        Import-Module Posh-SSH -Force
        return
    }
    Write-Host "Installing Posh-SSH (CurrentUser) for username/password SSH..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Force -Scope CurrentUser | Out-Null
    Set-PSRepository -Name PSGallery -InstallationPolicy Trusted
    Install-Module -Name Posh-SSH -Scope CurrentUser -Force -AllowClobber
    Import-Module Posh-SSH -Force
}

function New-UnixZip {
    param(
        [string]$SourceDir,
        [string]$ZipPath
    )
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    $archive = [System.IO.Compression.ZipFile]::Open($ZipPath, "Create")
    try {
        $root = (Resolve-Path $SourceDir).Path.TrimEnd("\", "/")
        Get-ChildItem -Path $root -Recurse -File | ForEach-Object {
            $rel = $_.FullName.Substring($root.Length).TrimStart("\", "/").Replace("\", "/")
            $entry = $archive.CreateEntry($rel, [System.IO.Compression.CompressionLevel]::Optimal)
            $entryStream = $entry.Open()
            try {
                $fileStream = [System.IO.File]::OpenRead($_.FullName)
                try {
                    $fileStream.CopyTo($entryStream)
                }
                finally {
                    $fileStream.Dispose()
                }
            }
            finally {
                $entryStream.Dispose()
            }
        }
    }
    finally {
        $archive.Dispose()
    }
}

function Upload-FileToUbuntu {
    param(
        [string]$ComputerName,
        $Credential,
        [string]$LocalFile,
        [string]$RemotePath
    )

    foreach ($cmd in @("Set-SCPItem", "Set-SFTPItem", "Set-SFTPFile", "Set-SCPFile")) {
        if (Get-Command $cmd -ErrorAction SilentlyContinue) {
            Write-Host "Uploading with $cmd ..."
            switch ($cmd) {
                "Set-SCPItem" {
                    $destDir = ($RemotePath -replace '/[^/]+$', '')
                    if ([string]::IsNullOrWhiteSpace($destDir)) { $destDir = "/" }
                    Set-SCPItem -ComputerName $ComputerName -Credential $Credential -Path $LocalFile -Destination $destDir -AcceptKey
                    return
                }
                "Set-SFTPItem" {
                    $destDir = ($RemotePath -replace '/[^/]+$', '')
                    if ([string]::IsNullOrWhiteSpace($destDir)) { $destDir = "/" }
                    Set-SFTPItem -ComputerName $ComputerName -Credential $Credential -Path $LocalFile -Destination $destDir -AcceptKey
                    return
                }
                "Set-SFTPFile" { Set-SFTPFile -ComputerName $ComputerName -Credential $Credential -LocalFile $LocalFile -RemotePath $RemotePath -AcceptKey; return }
                "Set-SCPFile" { Set-SCPFile -ComputerName $ComputerName -Credential $Credential -LocalFile $LocalFile -RemotePath $RemotePath -AcceptKey; return }
            }
        }
    }

    Write-Host "Uploading with SSH.NET SFTP ..."
    $password = $Credential.GetNetworkCredential().Password
    $authMethod = New-Object Renci.SshNet.PasswordAuthenticationMethod($Credential.UserName, $password)
    $connectionInfo = New-Object Renci.SshNet.ConnectionInfo($ComputerName, 22, $Credential.UserName, $authMethod)
    $sftp = New-Object Renci.SshNet.SftpClient($connectionInfo)
    try {
        $sftp.Connect()
        $stream = [System.IO.File]::OpenRead($LocalFile)
        try {
            $sftp.UploadFile($stream, $RemotePath, $true)
        }
        finally {
            $stream.Dispose()
        }
    }
    finally {
        if ($sftp.IsConnected) { $sftp.Disconnect() }
        $sftp.Dispose()
    }
}

function Get-SshNetClient {
    param($SshSession)
    foreach ($name in @("Session", "SshClient", "Client")) {
        $value = $SshSession.$name
        if ($value -and $value.GetType().FullName -match "SshClient") {
            return $value
        }
    }
    return $SshSession.Session
}

function Invoke-RemoteSudoWithTty {
    param(
        $SshSession,
        [string]$Password,
        [string]$RemoteScript,
        [int]$TimeoutSec = 600
    )

    $stream = $null
    if (Get-Command New-SSHShellStream -ErrorAction SilentlyContinue) {
        $stream = New-SSHShellStream -SSHSession $SshSession
    }
    else {
        $client = Get-SshNetClient -SshSession $SshSession
        $stream = $client.CreateShellStream("xterm", 160, 48, 0, 0, 65536)
    }

    $output = New-Object System.Text.StringBuilder
    $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
    $sentPassword = $false
    $exitCode = $null

    Start-Sleep -Milliseconds 400
    if ($stream.DataAvailable) { [void]$output.Append($stream.Read()) }

    $stream.WriteLine("sudo env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a NEEDRESTART_SUSPEND=1 bash $RemoteScript" + '; echo __GOTEVERSE_DONE_$?__')

    $lastBeat = [datetime]::UtcNow
    while ([datetime]::UtcNow -lt $deadline) {
        $chunk = ""
        try {
            $expect = $stream.GetType().GetMethod("Expect", [Type[]]@([timespan]))
            if ($expect) {
                $chunk = [string]$expect.Invoke($stream, @([TimeSpan]::FromSeconds(4)))
            }
            else {
                Start-Sleep -Milliseconds 300
                $hasData = $true
                try { if ($null -ne $stream.DataAvailable) { $hasData = [bool]$stream.DataAvailable } } catch { $hasData = $true }
                if ($hasData) { $chunk = [string]$stream.Read() }
            }
        }
        catch {
            Start-Sleep -Milliseconds 300
            try { $chunk = [string]$stream.Read() } catch { $chunk = "" }
        }
        if ($chunk) {
            [void]$output.Append($chunk)
            Write-Host -NoNewline $chunk
            $lastBeat = [datetime]::UtcNow
        }
        elseif (([datetime]::UtcNow - $lastBeat).TotalSeconds -ge 30) {
            Write-Host "[goteverse] still waiting on Ubuntu..."
            $lastBeat = [datetime]::UtcNow
        }
        $text = $output.ToString()
        if (-not $sentPassword -and ($text -match '(?i)password for|\[sudo\] password')) {
            $stream.WriteLine($Password)
            $sentPassword = $true
        }
        if ($text -match '(?i)Which services should be restarted|Daemons using outdated|Pending kernel upgrade') {
            $stream.WriteLine("q")
            Start-Sleep -Milliseconds 200
            $stream.WriteLine("")
        }
        if ($text -match '__GOTEVERSE_DONE_(\d+)__') {
            $exitCode = [int]$Matches[1]
            break
        }
    }

    if ($null -eq $exitCode) {
        $visible = $output.ToString()
        if ($Password) { $visible = $visible.Replace($Password, "********") }
        Write-Host $visible
        throw "Ubuntu install timed out waiting for sudo/Ansible to finish."
    }
    return $exitCode
}

if (-not (Test-Path (Join-Path $PSScriptRoot "secrets.yml"))) {
    throw "Missing secrets.yml. Ask Aki for the filled Windows package."
}

if (-not (Test-Path (Join-Path $PSScriptRoot "windows.env"))) {
    Copy-Item (Join-Path $PSScriptRoot "windows.env.example") (Join-Path $PSScriptRoot "windows.env")
    Write-Host "Edit windows.env: set UBUNTU_USER and UBUNTU_PASSWORD, then run this script again."
    exit 1
}

Read-WindowsEnv

if ([string]::IsNullOrWhiteSpace($UbuntuHost) -or $UbuntuHost -eq "YOUR_UBUNTU_HOST") {
    throw "Set UBUNTU_HOST in windows.env."
}
if ([string]::IsNullOrWhiteSpace($UbuntuUser) -or $UbuntuUser -eq "YOUR_SSH_USER") {
    throw "Set UBUNTU_USER in windows.env."
}
if ([string]::IsNullOrWhiteSpace($UbuntuPassword) -or $UbuntuPassword -eq "YOUR_SSH_PASSWORD") {
    throw "Set UBUNTU_PASSWORD in windows.env."
}

Ensure-PoshSsh

$secure = ConvertTo-SecureString $UbuntuPassword -AsPlainText -Force
$cred = New-Object System.Management.Automation.PSCredential ($UbuntuUser, $secure)
$remoteDir = "/tmp/goteverse-cctv-mqtt"
$remoteZip = "/tmp/goteverse-cctv-mqtt-package.zip"
$localZip = Join-Path $env:TEMP "goteverse-cctv-mqtt-package.zip"

$stage = Join-Path $env:TEMP "goteverse-cctv-mqtt-stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Path $stage | Out-Null
foreach ($item in @(
    "ansible.cfg",
    "playbook.yml",
    "secrets.yml",
    "inventory.local.ini",
    "bootstrap-on-ubuntu.sh",
    "files",
    "templates"
)) {
    Copy-Item -Recurse -Force (Join-Path $PSScriptRoot $item) (Join-Path $stage $item)
}
if (Test-Path $localZip) { Remove-Item -Force $localZip }
New-UnixZip -SourceDir $stage -ZipPath $localZip

Write-Host "Connecting to $UbuntuUser@$UbuntuHost ..."
try { Get-SSHSession | Remove-SSHSession | Out-Null } catch { }
$session = New-SSHSession -ComputerName $UbuntuHost -Credential $cred -AcceptKey -ErrorAction Stop
try {
    $prep = Invoke-SSHCommand -SSHSession $session -Command "rm -rf $remoteDir $remoteZip && mkdir -p $remoteDir"
    if ($prep.ExitStatus -ne 0) { throw "Failed to create $remoteDir : $($prep.Error)" }

    Write-Host "Uploading install package..."
    Upload-FileToUbuntu -ComputerName $UbuntuHost -Credential $cred -LocalFile $localZip -RemotePath $remoteZip

    $unpack = Invoke-SSHCommand -SSHSession $session -Command "python3 -m zipfile -e $remoteZip $remoteDir && find $remoteDir -type f -print"
    Write-Host ($unpack.Output -join "`n")
    if ($unpack.ExitStatus -ne 0) { throw "Failed to unpack on Ubuntu: $($unpack.Error)$($unpack.Output)" }

    Write-Host "Installing on Ubuntu (Ansible runs there, TTY for sudo)..."
    $installExit = Invoke-RemoteSudoWithTty -SshSession $session -Password $UbuntuPassword -RemoteScript "$remoteDir/bootstrap-on-ubuntu.sh" -TimeoutSec 1800
    if ($installExit -ne 0) { throw "Ubuntu install failed (exit $installExit)." }
}
finally {
    if ($session) { Remove-SSHSession -SSHSession $session | Out-Null }
}

Write-Host "Finished. On Ubuntu: sudo journalctl -u goteverse-mqtt-forwarder -f"
