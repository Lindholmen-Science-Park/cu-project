# AWS update Ubuntu gate

Development happens on Windows. The repo is pulled on this Linux machine before any AWS change. GPU workers are Ubuntu (`g6e.xlarge`, default `eu-north-1`, account `208107894154`). A successful `startstream.bat` on Windows does not prove the worker boots.

Do this on every AWS update. Do not launch a GPU instance just to write or refresh this document.

This Linux workstation is staging only. Its stream is not always running, and an agent must never start it. The user tests staging by hand with `./startstream_office_demo_supervised.sh` from the repo root. Do not run that script, `startstream.sh`, or `startstream.bat`. AWS pixel streaming is production. Never use this machine together with the broker: do not launch a session onto it, and do not leave its Kit stream up while a broker worker is running. After the user confirms a change works here, update production AMIs as a separate step. This machine is not part of that AMI.

## What an update is

| Kind | What changes | Live proof |
|---|---|---|
| Terraform / Lambda / CloudFront | No new AMI | Gate A, then `terraform plan`. No GPU instance. |
| `worker-config/` only | S3 object, applied on the next boot | Gate A, upload to the artifact bucket, start a new session. A worker that is already running does not pick it up. |
| App or AMI | New AMI, then `worker_ami_id` | Gate A, then Gate B on Ubuntu. Only then create the AMI, apply, and `POST /sessions`. |

User-data in `templates/worker-user-data.sh.tftpl` syncs `s3://<artifact-bucket>/worker-config/` on every boot and starts the stream as `ubuntu`. AMIs are immutable. An already-running worker keeps the AMI it booted.

Colocated speech stays off on the Kit GPU. User-data masks `goteverse-speech`.

## Gate A — every pull on this Linux machine

Before the AWS change, for files the worker executes (`infra/aws-pixel-streaming/**/*.sh`, `templates/*.sh.tftpl`, `worker-config/*.py`):

- Line endings are LF. The repo already forces this in `.gitattributes` (`* text=auto eol=lf`). Reject CRLF if a Windows checkout reintroduced it.
- `bash -n` on the shell scripts. `python3 -m py_compile` on the patch scripts.
- No `D:\` paths, no `startstream.bat` assumption, and no Windows `py` launcher on the worker path. Derive Python paths from `__file__`.

This machine does not replace Gate B. It does not have the worker NVIDIA / Kit stack.

```bash
# From the repo root, after git pull.
find infra/aws-pixel-streaming -type f \( -name '*.sh' -o -name '*.tftpl' -o -name '*.py' \) -print0 \
  | xargs -0 -r grep -l $'\r' && echo "CRLF found" || echo "LF ok"
bash -n infra/aws-pixel-streaming/worker-config/stream-supervisor.sh
python3 -m py_compile infra/aws-pixel-streaming/worker-config/patch-start-streaming-public-ip.py \
  infra/aws-pixel-streaming/worker-config/patch-find-data-dir.py
grep -RIn --include='*.sh' --include='*.py' --include='*.tftpl' -E 'D:\\|startstream\.bat|\\bpy -' infra/aws-pixel-streaming || echo "no Windows-only worker paths"
```

## Gate B — app or AMI update

Use the current production worker AMI, `g6e.xlarge`, in `eu-north-1`. On-demand price is about 1.97 USD/hour. Tag the instance so it is obvious in the console, and stop or terminate it when the smoke test ends. Cleanup terminates a tagged worker with no live session after a short grace (a few minutes) and in any case after `worker_max_lifetime_minutes` (default 8 hours).

On the instance:

```bash
nvidia-smi
test -x /opt/goteverse/start-streaming.sh
grep -n "younite.ai_agent_extension" /opt/goteverse/app/source/apps/younite.usd_viewer_streaming_base.kit
grep -n "younite.usd_viewer_streaming_base.kit" /opt/goteverse/start-streaming.sh
```

Start Kit the same way as the AMI checklist in `../README.md`, then confirm the log. Expected lines include `API client targeting ...` and `AgentService ready ... ONLINE`. If the log says `OFFLINE (missing credentials)`, fix `worker.env` in S3 or `/opt/goteverse/config/worker.env` before creating the AMI.

Only after that:

1. Create a new AMI from the patched instance.
2. Set `worker_ami_id` in `terraform.tfvars` (gitignored; do not commit it or `worker.env`).
3. `terraform apply`.
4. Start a fresh session (`POST /sessions` or the landing page).
5. Terminate the build/test instance.

Existing sessions and already-running workers do not pick up the new AMI.

## Sign-in on this machine

AWS CLI v2 lives at `~/.local/bin/aws` when installed for this workstation. Do not commit credentials, `terraform.tfvars`, or `worker.env`.

```bash
export PATH="$HOME/.local/bin:$PATH"
aws login --region eu-north-1
aws sts get-caller-identity
```

Before an update, read tagged GPU workers. Historical region `eu-central-1` stays in the sweep even when the live region is `eu-north-1`.

```bash
for region in eu-north-1 eu-central-1; do
  echo "=== $region"
  aws ec2 describe-instances --region "$region" \
    --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" \
              "Name=tag:Workload,Values=pixel-streaming" \
    --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Type:InstanceType,Launch:LaunchTime,Name:Tags[?Key==`Name`]|[0].Value}' \
    --output table
done
```

Also check the public broker, which reports DynamoDB sessions rather than raw EC2:

```bash
curl -sS https://8zejta5u5l.execute-api.eu-north-1.amazonaws.com/availability
```
