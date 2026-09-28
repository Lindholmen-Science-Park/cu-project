# Match-day prediction flow

**Status:** designed, not yet operational  
**Iteration:** deterministic baseline before ML

The deployed calendar is the first input to this flow. It does not itself produce predictions.

## Current implementation state

1. **Live CCTV ingest:** operational; sampled raw events are stored in DynamoDB.
2. **Frölunda match calendar:** operational; `GET /calendar` returns normalized SHL/CHL home games.
3. **Anonymous historical aggregates:** not implemented.
4. **Baseline forecast computation:** not implemented.
5. **`GET /venue/forecast`:** contract implemented; returns `insufficient_data` until a validated baseline exists.
6. **Web Twin forecast view:** implemented as a separate Live/Forecast mode; no arrival/entrance recommendation yet.

The Web Twin may show live observations and match context, but must not label either as a prediction.

## First non-ML flow

```text
sampled CCTV events
  → private 15-minute aggregator
  → zone × time aggregates with k<5 suppression
  → join to match calendar by local date and match phase
  → median/percentile baseline from comparable past home games
  → GET /venue/forecast
  → Web Twin arrival-window and entrance alternatives
```

Match phase is calculated relative to puck drop, for example `T-180…T-120`, `T-120…T-60`, `T-60…T-15`, match, and post-match. SHL and CHL remain separate comparison groups until evidence supports combining them.

For each approved zone and 15-minute bucket, the baseline should return a congestion band, occupancy range, queue-time range where measurable, numeric LEQ range, sample size, coverage and freshness. It must return `insufficient_data` instead of estimating when coverage or comparable-match count is below an approved threshold.

No entrance recommendation can be implemented reliably before cameras are mapped to physical zones and entrances. Until then, the first useful output is an arena-level match-day activity profile rather than route advice.

## Next implementation slice

1. Configure camera serial → physical zone mappings.
2. Build the private allow-list aggregator and 15-minute history table.
3. Backfill only retained data that passes the approved schema and suppression rules.
4. Implement a deterministic median/p10–p90 baseline grouped by competition, zone and match phase.
5. Expose fixed forecast buckets through `/venue/forecast`.
6. Add entrance/route ranking only after entrance-zone mappings and queue measurements exist.

Promotion criteria, retention and privacy gates are defined in [`PRIVACY_DATA_GOVERNANCE.md`](PRIVACY_DATA_GOVERNANCE.md).
