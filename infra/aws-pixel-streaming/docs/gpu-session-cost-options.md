# GPU Session Cost Options

The current PoC uses `g6e.xlarge` in `eu-north-1` with `max_concurrent_sessions = 3`. Public pricing references list on-demand `g6e.xlarge` in Stockholm at about `1.974 USD/hour`; re-check AWS pricing before making a budget decision.

The main estimates focus on GPU runtime because that is the dominant variable cost. A separate baseline estimate for the supporting AWS services is included at the end.

## Option 1: Cold Start Per Session

- User experience: first user waits for a fresh EC2 boot and app startup, currently up to about 10 minutes.
- Cost behavior: cheapest idle state because workers terminate after the idle timeout.
- Rough GPU formula: `sessions * (boot_minutes + active_minutes + idle_timeout_minutes) / 60 * 1.974`.
- Best fit: low-traffic PoC where cost is more important than first-user latency.

With the current `worker_idle_timeout_minutes = 10`, a 30-minute session with a 10-minute cold start costs roughly:

```text
(10 + 30 + 10) / 60 * 1.974 = 1.65 USD per session
```

## Option 2: Longer Warm Idle Window

- User experience: first user still waits, but follow-up users can connect in seconds while the worker remains warm.
- Cost behavior: each idle worker can cost up to `1.974 USD` per extra warm hour.
- Current local PoC setting: `worker_idle_timeout_minutes = 60`.
- Best fit: demos, scheduled testing, and periods where several users are expected close together.

For one worker kept warm for an extra 60 minutes after a session:

```text
60 / 60 * 1.974 = 1.97 USD extra maximum per idle worker
```

For three warm idle workers:

```text
3 * 1.974 = 5.92 USD/hour
```

## Option 3: Scheduled Warm Capacity

- User experience: predictable demo hours can start quickly if at least one worker is already running.
- Cost behavior: bounded by schedule instead of 24/7 runtime.
- Best fit: public demo windows, stakeholder reviews, and events.

The implemented warm pool keeps one spare worker ready during the configured office/demo window. When a user claims that ready worker, the broker immediately starts reconciliation so another spare begins booting in the background. If the next user arrives before that spare is ready, the broker assigns the already-warming worker instead of launching extra capacity. The steady target is therefore active user sessions plus one warm spare, capped by `max_concurrent_sessions`.

Example for one warm worker during office/demo hours:

```text
8 hours/day * 22 days/month * 1.974 = 347.42 USD/month
```

For three workers during the same window:

```text
3 * 347.42 = 1042.27 USD/month
```

## Option 4: Always-On Warm Capacity

- User experience: best first-user latency.
- Cost behavior: highest predictable cost.
- Best fit: production only if usage justifies the baseline spend.

One always-on worker:

```text
730 hours/month * 1.974 = 1441.02 USD/month
```

Three always-on workers:

```text
3 * 1441.02 = 4323.06 USD/month
```

## Recommendation For Johan

Use the longer warm idle window immediately for demos, then decide whether to add scheduled warm capacity for known testing windows. Keep full 24/7 always-on GPU capacity as a deliberate budget decision, not the default PoC behavior.

The other important non-cost factor is regional GPU availability. If `eu-north-1` is capacity constrained during peak hours, keeping at least one worker warm before important demos may be more reliable than requesting fresh G6e capacity exactly when users arrive.

## Supporting AWS Baseline Costs

These are the additional PoC infrastructure costs on top of the GPU runtime. They are small compared with always-on GPU capacity and mostly do not change based on whether the system allows 1 or 100 potential GPU sessions, but some still scale with actual traffic, storage volume, logs, or running workers.

Rough monthly baseline for a light PoC:

```text
S3 landing/viewer/artifacts storage:          ~1-10 USD/month
CloudFront requests and data transfer:        ~1-25 USD/month for light traffic
API Gateway HTTP API requests:                ~0-5 USD/month for PoC traffic
Lambda broker and cleanup executions:         ~0-5 USD/month
DynamoDB PAY_PER_REQUEST session table:       ~0-5 USD/month
CloudWatch logs and metrics:                  ~1-20 USD/month, depending on log volume
AWS Budgets, public ACM certificate:          ~0 USD/month
```

Expected fixed-ish baseline:

```text
Light PoC traffic:      ~5-30 USD/month
Moderate demo traffic:  ~30-100 USD/month
```

Not fully fixed:

- CloudFront data transfer grows with the amount of viewer/landing-page traffic and downloaded assets.
- CloudWatch can grow quickly if worker or application logs are verbose.
- Public IPv4 and EBS costs are mostly tied to actual worker instances. With the current launch template the worker root EBS volume is deleted on termination, so stopped-to-zero sessions do not leave long-running worker EBS volumes behind.
- NAT Gateway is not part of the current design, which avoids a common fixed AWS cost of roughly tens of USD per month per gateway.

For Johan's decision, a practical total estimate is therefore:

```text
Monthly total ~= GPU worker runtime + 5-100 USD supporting AWS baseline
```
