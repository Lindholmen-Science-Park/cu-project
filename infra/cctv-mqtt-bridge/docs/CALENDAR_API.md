# Frölunda home-game calendar API

This is the first, non-ML event-context iteration. The 2026–27 SHL and CHL home schedule is fetched once, reviewed, normalized and stored in a dedicated DynamoDB table. Runtime traffic never calls SHL or CHL.

## Manual one-off import

The importer is pinned to the current public API schemas and season identifiers. It defaults to a dry run:

```bash
cd infra/cctv-mqtt-bridge
./import-calendar.py > /tmp/frolunda-calendar.json
```

Review the file, especially count, home team, start times and venue. After Terraform has been applied, upload with:

```bash
./import-calendar.py \
  --api-base "$(cd terraform && terraform output -raw api_endpoint)" \
  --token "$(cd terraform && terraform output -raw ingest_token)"
```

The upload performs a fresh fetch. If exact dry-run/upload equivalence is required, add an approved file-input workflow before production; do not upload an unreviewed result. Do not schedule this script. Re-review its URLs, identifiers and mappings next season.

Sources:

- CHL `live-events.json`, filtered to `teams.home.name == "Frölunda Gothenburg"`.
- SHL schedule endpoint, scoped to Frölunda (`087a-087aTQv9u`) and `gamePlace=home`; the importer verifies the home-team UUID again.

## `GET /calendar`

Public, non-personal event metadata in ascending start-time order. Optional query parameters are `from` and `until` (inclusive ISO-8601 timestamps with timezone) and `competition` (`SHL` or `CHL`).

```text
GET /calendar?from=2026-09-24T00:00:00%2B02:00&until=2026-09-24T23:59:59%2B02:00
```

Each game contains `id`, `competition`, `startsAt` in UTC, `homeTeam`, `awayTeam`, `venue`, `status`, `sourceUrl`, `importedAt` and an optional `score`.

## `POST /calendar/import`

Administrative endpoint requiring the existing ingest Bearer token or `x-api-key`. It accepts at most 100 normalized games. Writes are idempotent for the same start time, competition and ID. It does not delete old records, so a corrected start time creates a second record; remove the obsolete DynamoDB item through a separately reviewed administrative operation.

The calendar table has point-in-time recovery and no automatic TTL. Calendar data is non-personal, but its retention and reuse remain subject to the project agreement and source terms.
