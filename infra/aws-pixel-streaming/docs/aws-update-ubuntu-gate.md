# AWS update Ubuntu gate

Development happens on Windows. The repo is pulled on this Linux machine before any AWS change. GPU workers are Ubuntu (`g6e.xlarge`, default `eu-north-1`, account `208107894154`). A successful `startstream.bat` on Windows does not prove the worker boots.

Do this on every AWS update. Do not launch a GPU instance just to write or refresh this document.

This Linux workstation is staging only. Its stream is not always running, and an agent must never start it. The user tests staging by hand with `./startstream_office_demo_supervised.sh` from the repo root. Do not run that script, `startstream.sh`, or `startstream.bat`. AWS pixel streaming is production. Never use this machine together with the broker: do not launch a session onto it, and do not leave its Kit stream up while a broker worker is running. After the user confirms a change works here, update production AMIs as a separate step. This machine is not part of that AMI.

## What an update is

| Kind | What changes | Live proof |
|---|---|---|
| Terraform / Lambda / CloudFront | No new AMI | Gate A, then `terraform plan`. No GPU instance. |
| `worker-config/` only | S3 object, applied on the next boot | Gate A, upload to the artifact bucket, start a new session. A worker that is already running does not pick it up. |
| App, asset, or AMI | New AMI in both regions, then the broker | Gate A, then Gate B on the free update machine. The end user is not on the new version until that AMI is what both regions launch. |

A pull on this workstation is not the update. When the change is something an end user sees or does, the same update covers every piece that serves it. Stop only when that piece does not apply.

- Web UI: viewer bundle and landing page on CloudFront.
- Session behavior: broker and cleanup Lambdas, and the API route.
- Worker boot script: `worker-config/` in the artifact bucket, then the running workers. The next boot reads that bucket. The script baked in an old AMI is not enough.
- Kit app or assets, including a sky or scene file: mirror `source/` and `exts/` onto the free update machine, reload Kit to `scene.loaded`, create the AMI from that loaded disk, copy it to the other region, point the broker and cleanup at both ids, and replace warm workers that still run the previous image.

One region, the repo alone, or the viewer alone is not done. An already-running worker does not pick up a new AMI. Nucleus is still the A/B/C question below. Do not mirror it on C.

User-data in `templates/worker-user-data.sh.tftpl` syncs `s3://<artifact-bucket>/worker-config/` on every boot and starts the stream as `ubuntu`. AMIs are immutable. An already-running worker keeps the AMI it booted.

Chatterbox and large Whisper stay off on the Kit GPU. User-data masks `goteverse-speech`. CPU Piper and Faster Whisper small run as `goteverse-speech-cpu` on port 8088, which CloudFront `/speech/v1` uses.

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

Do not create the AMI at this point. The update machine stays reserved for the user test. See the next section.

## Sign-in on this machine

AWS CLI v2 lives at `~/.local/bin/aws` when installed for this workstation. Do not commit credentials, `terraform.tfvars`, or `worker.env`.

```bash
export PATH="$HOME/.local/bin:$PATH"
aws login --region eu-north-1
aws sts get-caller-identity
```

Before an update, read tagged GPU workers in both regions. Historical region `eu-central-1` stays in the sweep even when the live region is `eu-north-1`. If any are up, confirm at least one is free and use that one as the update machine. See the next section.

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

## Update machine

When an update is about to start, list running workers first. Do not launch a GPU instance just to write this document.

A worker is free when it is running, its `WorkerRole` tag is `warm`, and its session row in `accesscity-pixel-streaming-poc-sessions` (`eu-north-1`) has `sessionType=warm`, `status=ready`, `workerStatus=ready`, and no `connectionToken`. `assigned` and `sessionType=user` are in use. The `SessionId` tag on a warm worker is that warm row's own id, not a user assignment.

- No workers up: say so. An app or AMI update still follows Gate B; do not treat an empty account as a reason to skip the free-worker check next time.
- Workers are up and none are free: stop. Do not push the update onto an assigned or user worker.
- At least one is free: that worker is the update machine. If more than one is free, prefer `eu-north-1` and leave the others for viewers. Confirm the chosen worker is still free immediately before the copy. A new viewer session can claim any ready warm worker. Do not turn the update machine into an `assigned` user session.

This staging machine is the source of truth for the application and the assets. After a change is tested here, the update machine is brought to that same state. Files that exist only on the worker are deleted. A partial copy that leaves old assets in place is not an update.

Mirror these trees, including deletes:

- `kit-app-template-main/source/` → `/opt/goteverse/app/source/`
- `kit-app-template-main/source/extensions/` → `/opt/goteverse/app/exts/` (Kit loads `exts/`, not `source/extensions/`)

Do not delete the worker Kit runtime (`/opt/goteverse/app/_build`, `/opt/goteverse/app/kit`) as part of that mirror. This workstation's `_build` is not the worker runtime.

`source/data/nucleus/` is gitignored. This staging machine is not connected to Nucleus, so that folder is not refreshed by the git pull. On the worker it is `/opt/goteverse/app/source/data/nucleus/`. It is part of the same mirror, deletes included, but only after the user confirms the copy on this machine.

Before the Nucleus mirror, ask whether the assets on this machine are current. Accept only:

- **A)** nothing to update
- **B)** the update has been done on this machine
- **C)** the update has not been done

A or B: mirror `source/data/nucleus/` onto the worker and delete files the staging tree no longer has. C: stop. Do not upload and do not delete on the worker. Wait until the assets on this machine have been updated. Do not send a stale tree to AWS.

## Hold the update machine and test

After the mirror, Kit on the update machine must reach `scene.loaded` (and `AgentService ready`, not `OFFLINE (missing credentials)`). Then keep that machine reserved. Do not return it to the warm pool and do not let the landing page claim it.

The broker claims any warm row with `status=ready` and `workerStatus=ready`. Cleanup releases a warm `connectionToken` about 3 minutes after `reservedAt` (`worker_claim_timeout_minutes`). Hold the machine like this:

- `sessionType` stays `warm` and `status` stays `ready`, so the viewer lease can authorize.
- Set `workerStatus` to `reserved` so `POST /sessions` will not claim it.
- Set `connectionToken` and `sessionGeneration`.
- Set `reservedAt` several hours ahead so the 3-minute claim release does not fire during the test.

Give the user the viewer URL, not the landing page. The landing page claims some other free warm worker. The viewer host is the stream-viewer CloudFront domain (currently `https://d2tcey236vdo2q.cloudfront.net/`). Query: `server` (the worker public IP), `signalingPort`, `mediaPort`, `sessionId`, `generation`, `connectionToken`.

If Kit recycles before the user confirms, the supervisor clears the token and marks the row ready again. Put the reservation back. Do not hand the machine to the pool.

Wait until the user says the stream works. Do not create the AMI before that.

## AMI from the loaded machine

Create the AMI from this reserved update machine after Kit has already opened the stage. That disk holds the warmed Kit caches, so the next boot is as short as a snapshot can make it. Do not bake the AMI from a cold instance that has never loaded the scene. GPU memory is not in the image. `create-image --no-reboot` keeps the loaded machine up; the boot-time win is the caches already written on the root volume.

When the AMI is available:

1. Set `worker_ami_id` in `terraform.tfvars` (gitignored; do not commit it or `worker.env`).
2. `terraform apply` so the launch template, broker, and landing page hand out this image.
3. Replace warm workers that still run the previous image. An already-running worker does not pick up the new AMI. New landing-page sessions must boot the new image.

Do not register this staging workstation with the broker.
