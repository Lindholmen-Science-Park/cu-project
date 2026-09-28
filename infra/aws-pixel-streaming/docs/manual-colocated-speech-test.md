# Manual one-GPU co-location test

Prove that Kit streaming and the speech stack can share one existing worker AMI
and one L40S. Do not use the broker, launch-template user-data, CloudFront, or
Lambda@Edge for this test.

## Why not the launch template

The worker launch template injects `templates/worker-user-data.sh.tftpl`. That
script starts the stream supervisor and writes DynamoDB. A manual GPU test
should launch the **same AMI** with empty user-data so Kit is started by hand
and cleanup cannot see a broker session.

## Launch

Use the current worker AMI, `g6e.xlarge`, the worker IAM instance profile (S3
`worker.env` if Kit needs it), a subnet, and a security group that allows SSH
from your IP. Tag the instance `Workload=manual-speech-colocation` so it is
obvious in the console. Stop or terminate it when the test is done; on-demand
`g6e.xlarge` in `eu-north-1` is about `1.97 USD/hour`.

SSH in and confirm the AMI already has Kit:

```bash
nvidia-smi
test -x /opt/goteverse/start-streaming.sh
ls /opt/goteverse/app
```

## Copy speech onto the instance

From the repo root on your machine (exclude venvs and model caches):

```bash
rsync -az --exclude '.venv*' --exclude model-cache --exclude .cache --exclude tmp \
  speech-services/ ubuntu@<public-ip>:/opt/goteverse/speech-services/
```

On the instance:

```bash
cd /opt/goteverse/speech-services
chmod +x scripts/bootstrap_colocated_worker.sh scripts/start_colocated_speech.sh
./scripts/bootstrap_colocated_worker.sh
```

First bootstrap downloads CUDA PyTorch wheels and pinned Whisper/Chatterbox
weights. That can take a long time and several tens of gigabytes of disk. The
worker root volume default is 256 GB.

## Start Kit, then speech

Record GPU memory before Kit:

```bash
nvidia-smi --query-gpu=memory.used,memory.free --format=csv
```

Start Kit the same way as the AMI checklist, without the supervisor:

```bash
sudo rm -f /var/log/goteverse-streaming.log
set -a
[ -f /opt/goteverse/config/worker.env ] && . /opt/goteverse/config/worker.env
set +a
cd /opt/goteverse/app
nohup /opt/goteverse/start-streaming.sh >/var/log/goteverse-streaming.log 2>&1 &
```

Wait until the log shows stage-core ready / `scene.loaded`, then snapshot GPU
again. In a second SSH session:

```bash
cd /opt/goteverse/speech-services
./scripts/start_colocated_speech.sh
```

Pass is `GET http://127.0.0.1:8088/speech/v1/health/ready` returning `200` while
Kit is still up. Then:

```bash
curl -sS http://127.0.0.1:8088/speech/v1/capabilities
uv run python scripts/tts_smoke.py --text "Hello from Goteverse." --language en-US --format wav --output reports/local/tts-smoke.wav
nvidia-smi
grep -Ei 'cuda|oom|device-lost' /var/log/goteverse-streaming.log || true
```

Keep Kit moving (or at least encoding) while TTS/STT run. Record peak GPU
memory. If host RAM is the limit, retry on `g6e.2xlarge` (same single L40S).

## Out of scope for this test

- Broker `authorize`, CloudFront `/speech/v1`, worker TLS proxy on 8088
- systemd units, baking a new AMI, browser Listen/mic through the hosted viewer

Keep the speech stack under systemd so it is not tied to an SSH/SSM session:

```bash
sudo cp systemd/goteverse-speech.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now goteverse-speech
```

Soak while Kit is running (8 TTS rounds, 60 s apart):

```bash
sudo ./scripts/colocated_soak.sh 8 60
cat /tmp/speech-kit-soak.jsonl
```

Kit and speech do not call each other. The first co-location test is: one L40S,
Kit encoding, speech loopback on `127.0.0.1:8088`, TTS/STT succeeding without
CUDA OOM. CloudFront/broker wiring comes after that stays up.

If co-location is stable, bake the speech tree, venvs, model dirs, and the
systemd unit into a new AMI later. If CUDA OOM or stream stutter fails the
30-minute gate in `docs/speech-service-deployment-plan.md`, stop here and do
not wire speech into session ready.
