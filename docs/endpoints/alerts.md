# Alerts Endpoints

User alerts run scheduled Data Products queries and can email new results. Manage alerts at `https://skillenai.com/api/backend`. The paths below are relative to this base. Use `https://api.skillenai.com` for direct Data Products queries.

## Authentication

Send the verified owner's API key in `X-API-Key` with `alerts:read`. Add `alerts:write` for changes. Previews, active delivery and immediate runs require all three grants (`alerts:read`, `alerts:write`, `alerts:spend`) and a separately approved spending limit. The key can manage its own alerts and must use the verified creator's email. For external OAuth or account-managed alerts, use [Alerts](https://skillenai.com/dashboard/alerts).

Use [the operation client](../agent-operations.md) to confirm each change, recipient, cadence and cost. Check `getAgentUsage` before spending. Both `previewAlert` and `runAlert` require a fresh UUID in `Idempotency-Key`. Supply it as `idempotency_key` alongside the request body or path parameters. Never retry automatically.

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/alerts/preview` | Run the query synchronously and render the would-be email without creating an alert or sending email. |
| POST | `/alerts` | Create a scheduled alert. |
| GET | `/alerts` | List the caller's alerts. |
| GET | `/alerts/{id}` | Read one alert, including `last_run_at` / `last_error`. |
| PATCH | `/alerts/{id}` | Partial update (name, schedule, query, delivery, active flag). |
| DELETE | `/alerts/{id}` | Delete an alert. |
| POST | `/alerts/{id}/run` | Trigger an ad-hoc run now (advances `next_run_at`). |

## Source query

Choose an eligible query from the [public schema](https://skillenai.com/openapi.json). For delegated alerts, Athena and analytics endpoints support preview only. Scheduled queries can consume credits even when no new rows are eligible for delivery.

```json
{
  "endpoint": "/v1/jobs/search",
  "payload": {
    "query": "machine learning engineer",
    "seniority": "senior",
    "min_salary": 180000,
    "size": 20
  }
}
```

For jobs, `size` limits the number of results. The optional `k` controls nearest neighbors. Seniority influences ranking and exclusions. The salary threshold boosts matching postings and can still return jobs with missing or lower pay.

## Delivery config

For agent delivery use the verified account email. The address below is illustrative.

```json
{
  "channel": "email",
  "target": "alerts@example.com"
}
```

## POST /alerts/preview

**A preview can spend credits.** It runs the query and records usage without creating a schedule or sending email. It skips delivery deduplication and personalization. Confirm the query and maximum cost before each preview.

For jobs search, check `getAgentUsage` for the current `alert_max_credits["/v1/jobs/search"]` and available budget. A preview can require headroom for the full 15-credit maximum even when it settles for less. The examples below show request bodies. Pass the preview's fresh idempotency key separately.

### Request

```json
{
  "name": "Senior ML jobs",
  "source_query": {
    "endpoint": "/v1/jobs/search",
    "payload": {"query": "machine learning engineer", "seniority": "senior", "size": 10}
  },
  "delivery_config": {"channel": "email", "target": "alerts@example.com"}
}
```

### Response (200)

This example abbreviates the job, rendered message and private links. Do not share preview links or recipient data.

```json
{
  "item_count": 1,
  "items": [{"id": "...", "title": "..."}],
  "rendered": {
    "subject": "Skillenai alert: 1 new result for Senior ML jobs",
    "html": "<!DOCTYPE html>...",
    "text": "Senior ML jobs...",
    "unsubscribe_url": "...",
    "manage_url": "..."
  },
  "credits": {
    "used": 15,
    "remaining": null,
    "formula": null
  }
}
```

For jobs search, `took_ms` measures search time in milliseconds. The query currently costs `min(2 + ceil(took_ms / 100), 15)` credits per successful query. At 2,700 ms the cap applies. The example settles for 15 credits. Latency varies, so multiplying a single preview cost by the number of runs can underestimate future usage.

For the daily schedule below, 30 runs at the current cap would cost at most **450 credits** (`15 × 30`) for the scheduled queries. Count previews and immediate runs separately. The paused example schedules no deliveries until activated.

Use settled usage receipts for reconciliation. The `credits` fields can be null. A missing `remaining` or `formula` does not mean the preview was free. Compare `credits.used` with `getAgentUsage` using the original UUID as `retry_id` before considering another request.

## POST /alerts

Finalize the alert. The response is an `AlertInfo` row.

### Request

```json
{
  "name": "Senior ML jobs",
  "source_query": {
    "endpoint": "/v1/jobs/search",
    "payload": {"query": "machine learning engineer", "seniority": "senior", "size": 10}
  },
  "delivery_config": {"channel": "email", "target": "alerts@example.com"},
  "schedule_cadence_seconds": 86400,
  "is_active": false
}
```

- `name` — optional label for the email subject.
- `schedule_cadence_seconds` — positive interval between runs, in seconds. Check the plan before requesting a cadence.
- `is_active` — defaults to true on the server. Always specify false to start paused. Confirm recurring delivery separately before activating.

### Response (201)

Same `AlertInfo` schema used by `GET /alerts/{id}` — includes `id`, `name`, `source_query`, `delivery_config`, `schedule_cadence_seconds`, `next_run_at`, `last_run_at`, `last_error`, `created_at`, `updated_at`.

## POST /alerts/{id}/run

Trigger an ad-hoc run. Returns immediately — the query runs asynchronously. Confirm delivery and schedule changes first. Acknowledgment confirms queueing only.

- Response is the updated `AlertInfo` with `next_run_at` advanced to `now + schedule_cadence_seconds`.
- `last_run_at` and `last_error` help track execution. Poll `GET /alerts/{id}` and reconcile the receipt separately. A successful query does not guarantee email delivery.
- After a 502 or timeout check next_run_at, receipts and last_error. The schedule may have advanced even if enqueueing failed.
- Returns `400` if `is_active` is `false`.

## GET /alerts, GET /alerts/{id}, PATCH /alerts/{id}, DELETE /alerts/{id}

Read the current alert first. PATCH requires at least one non-null change. Changing the cadence leaves `next_run_at` unchanged. Reactivation can make a run due immediately. Confirm the current query, recipient and recurring cost before activation. DELETE returns `204`.

## Error shape

### Example error envelope

```json
{"error": {"code": "unauthorized", "message": "...", "details": null}}
```

### Common cases

- `401 unauthorized` — missing or invalid API key.
- `402` requires budget or plan review.
- `403` requires checking ownership, grants and recipient eligibility.
- `400 bad_request` — unsupported delivery channel or paused run.
- `409` — alert busy or request conflict.
- `502 bad_gateway` — query or queueing failure. Check usage and the schedule before proceeding.
