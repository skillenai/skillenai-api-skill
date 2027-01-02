# Data Products rate limits and credits

## Request limits

Each API key has a separate sliding 60-second window for each tier. Public requests without a key can be limited by IP address. These defaults apply to Data Products routes on `api.skillenai.com`.

| Tier | Requests per minute on the Free plan | Example routes |
| --- | ---: | --- |
| READ | 300 | `/v1/catalog`, `/v1/version`, `/v1/datasets` |
| SEARCH | 60 | `/v1/jobs/search`, `/v1/resolution/entities` |
| ANALYTICS | 20 | `/v1/analytics/counts`, `/v1/analytics/skills-by-role` |
| QUERY | 10 | `/v1/query/sql`, `/v1/query/athena`, `/v1/query/graph`, `/v1/query/search` |

Multiply the base limit by 1 for Free, 5 for Plus, 25 for Pro or 100 for Max. A custom key limit takes precedence. For example, a Plus key normally allows 50 QUERY requests per minute. Separate concurrency limits can still apply.

Use `X-RateLimit-Limit` and `X-RateLimit-Remaining` when present to pace requests. These count requests, not credits. The service can also return `X-Plan-Tier` and `X-RateLimit-Policy`.

## Credits

Keys on the same organization share its credit balance. Even a read can cost credits. Confirm costs and obtain approval before spending. Use anonymous `searchCatalog` and `getDataset` for free Open Data downloads. Filtered Data Products reads require a key and can still require a positive balance even when the query costs zero credits.

A charged response can include these headers.

```http
X-Credits-Used: 1
X-Credits-Remaining: 4832
```

Missing headers do not establish that a request was free or failed. Check usage and the balance in the [dashboard](https://skillenai.com/dashboard).

## Errors and retries

- **429 Too Many Requests** means a rate or concurrency limit may have been reached. When present, `Retry-After` is an HTTP response header giving the delay in seconds. For example, `Retry-After: 8` means wait at least eight seconds before another eligible request.
- **402 Payment Required** means the request cannot proceed with the available credits. Check usage, balance and plan with the account owner. Never purchase credits automatically.
- **401 Unauthorized** means the credential is missing or invalid. Check the intended service and key without sharing the secret.

Only retry anonymous JSON reads automatically. The [Python client](https://github.com/skillenai/skillenai-python/blob/main/docs/python-client.md) retries once on 429, 502, 503 or 504. It waits one second if the header is absent and skips the retry if the header is outside its accepted range of 0–5 whole seconds.

Never automatically repeat an authenticated, paid or mutating request, a file transfer or a request with an uncertain outcome. A wait time does not grant approval. After a timeout or interrupted response, check saved state and usage with the owner before deciding whether another request is needed. Follow the [operation guide](agent-operations.md#credits-and-recovery) for approval and idempotency.
