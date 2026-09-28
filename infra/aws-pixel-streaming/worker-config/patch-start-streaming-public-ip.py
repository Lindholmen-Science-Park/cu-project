#!/usr/bin/env python3
"""Rewrite start-streaming.sh to use runtime PUBLIC_IPV4 (never a baked literal IP)."""
from pathlib import Path
import re

script_path = Path("/opt/goteverse/start-streaming.sh")
text = script_path.read_text(encoding="utf-8")
text = re.sub(
    r"(?m)^# Prefer runtime public IP from worker-runtime\.env; fall back to IMDS\.\n"
    r".*?"
    r"^  exit 1\n"
    r"^fi\n",
    "",
    text,
    count=1,
    flags=re.S,
)
endpoint = "--/app/livestream/publicEndpointAddress=${PUBLIC_IPV4}"
public_ip = "--/exts/omni.kit.livestream.app/primaryStream/publicIp=${PUBLIC_IPV4}"
text = re.sub(r"--/app/livestream/publicEndpointAddress=\S+", endpoint, text)
text = re.sub(
    r"--/exts/omni\.kit\.livestream\.app/primaryStream/publicIp=\S+",
    public_ip,
    text,
)
if "publicEndpointAddress=${PUBLIC_IPV4}" not in text:
    raise SystemExit("start-streaming.sh missing publicEndpointAddress after rewrite")
if "primaryStream/publicIp=${PUBLIC_IPV4}" not in text:
    raise SystemExit("start-streaming.sh missing primaryStream/publicIp after rewrite")
lines = text.splitlines()
insert_at = None
for idx, line in enumerate(lines):
    if "xvfb-run" in line or "younite.usd_viewer_streaming_base.kit" in line:
        insert_at = idx
        break
if insert_at is None:
    raise SystemExit("start-streaming.sh: cannot find kit launch line for PUBLIC_IPV4 inject")
block = """# Prefer runtime public IP from worker-runtime.env; fall back to IMDS.
PUBLIC_IPV4="${PUBLIC_IPV4:-}"
if [ -z "$PUBLIC_IPV4" ]; then
  TOKEN="$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 60" || true)"
  PUBLIC_IPV4="$(curl -sS -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4 || true)"
fi
if [ -z "$PUBLIC_IPV4" ]; then
  echo "PUBLIC_IPV4 unresolved; refusing to start Kit with a stale endpoint" >&2
  exit 1
fi"""
lines[insert_at:insert_at] = block.splitlines()
script_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
script_path.chmod(0o755)
print("rewrote start-streaming.sh public IP to ${PUBLIC_IPV4}")
