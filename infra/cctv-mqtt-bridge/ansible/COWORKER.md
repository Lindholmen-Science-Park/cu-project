# CCTV MQTT forwarder (Windows → Ubuntu)

This package installs a service on the **Ubuntu** machine that can see the Axis MQTT broker. You run it from **Windows**. You do not need AWS or Ansible on the PC.

SSH uses **username + password** (no key). Ansible runs on Ubuntu.

## You need

- Reachability to Ubuntu `10.1.116.246` (office LAN or VPN).
- That Ubuntu user’s password, and `sudo` with the same password.

## Run once

1. Unzip this folder.
2. Edit `windows.env` — host is already set. Fill only user and password:

```
UBUNTU_HOST=10.1.116.246
UBUNTU_USER=your_ubuntu_login
UBUNTU_PASSWORD=your_ubuntu_password
```

3. PowerShell:

```powershell
cd cctv-mqtt-forwarder-windows
powershell -ExecutionPolicy Bypass -File .\run-from-windows.ps1
```

The first run may install the `Posh-SSH` PowerShell module (CurrentUser). Then it copies the package and finishes the install on Ubuntu.

## Done when

Ansible output includes:

```
forwarder=active
aws_health={"ok": true}
mqtt_tcp=open
```

If `mqtt_tcp=blocked`, the install still succeeded. Intraservice must allow **this Ubuntu host → 10.2.201.10 TCP 1883**. Ping can work while 1883 is closed.

Logs on Ubuntu:

```text
sudo journalctl -u goteverse-mqtt-forwarder -f
```
