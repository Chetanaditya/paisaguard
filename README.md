# paisaguard
A multilingual AI-powered financial intelligence agent that helps Indian consumers compare offers, detect unnecessary charges and eliminate recurring financial waste. Powered by Sarvam AI.

## Public-demo protection settings

All limits are process-local, reset on every process restart, and count operations — they are **not exact monetary caps**. Cached or idempotent responses spend no new allowance; failed paid attempts stay counted; paid calls are never automatically retried.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `PAID_BUDGET_TOTAL_CALLS` | `100` | Lifetime paid operations per process across Document AI submission, LLM extraction, translation and TTS. `0` disables paid calls. |
| `PAID_BUDGET_WINDOW_CALLS` | `30` | Paid operations allowed per rolling budget window. `0` disables paid calls. |
| `PAID_BUDGET_WINDOW_SECONDS` | `60` | Rolling budget window length in seconds. |
| `PAID_MAX_CONCURRENCY` | `2` | Maximum simultaneous paid upstream operations across all clients. |
| `RATE_LIMIT_MAX_REQUESTS` | `60` | Per-client requests allowed per window on paid-capable routes (`analyze` and `explanation`). |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Per-client rate-limit window in seconds. |
| `TRUSTED_PROXY_CIDRS` | `127.0.0.1/32,::1/128` | Direct peers allowed to supply `X-Forwarded-For`. Empty trusts no forwarded headers. Arbitrary forwarded headers are ignored from untrusted peers. |
| `MAX_REQUEST_BYTES` | `33554432` (32 MiB) | Request-body cap enforced before multipart parsing, including chunked bodies without `Content-Length`. Allows valid 30 MiB three-statement uploads. |

Health checks, recalculation, simulation, recommendations, cancellation assistance and navigation are not rate-limited or charged against paid budgets. Limit responses use the standard sanitized error envelope with `429` (`paid_budget_exhausted`, `paid_concurrency_limit`, `rate_limit_exceeded`) or `413` (`request_too_large`).
