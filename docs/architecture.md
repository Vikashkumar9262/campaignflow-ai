# Architecture and design decisions

```mermaid
flowchart LR
    UI[React / Chart.js] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> AI[Optional LLM API]
    API --> SG[Optional SendGrid sandbox validation]
    API --> Q[Redis / Celery]
    B[Celery Beat] --> Q
    Q --> W[Campaign worker]
    W --> DB
    W -. best effort .-> K[Kafka event mirror]
    K --> C[Event log consumer]
    API -. inline cloud demo .-> DB
```

## Execution model
Draft -> scheduled or queued -> running -> completed. `running` is an internal transaction state: the public API normally sees queued/scheduled then completed. A conditional database update claims a due campaign, then creates one unique message per campaign and opted-in customer. The transaction commits all simulated results and campaign state together. A repeated worker task cannot duplicate message rows. A failed transaction is rolled back and remains eligible for a later scan. No real emails are sent. A/B assignment uses a stable hash of campaign and customer IDs. Simulation rates are intentionally different by variant to demonstrate analysis, not to estimate real behavior.

Celery Beat scans every 15 seconds. Render inline mode has no always-on scheduling and requires a manual Process due campaigns action. Kafka publishes a best-effort event mirror after commit; it is not a reliable outbox or analytics source. SQL is the source of truth. For production add a transactional outbox, event IDs/deduplication, retries, webhook verification, a real email delivery provider, suppression list, signed unsubscribe links, tenant RBAC, audit logs, secrets rotation, rate limiting, and proper migrations (Alembic).

## Metrics
- Delivery rate = delivered / attempted.
- Open rate = opened / delivered.
- Click rate = clicked / delivered.
- Conversion rate = converted / delivered.
- All rates are percentages; no denominator returns zero for UI convenience.
- Two-sided pooled two-proportion z test compares simulated open rates, returning no p-value if expected counts are below five. A significant result on simulated data is not real marketing evidence.
- CSV is compatible with Power BI; there is no embedded Power BI license or report.

## Security
Single shared operator token for a private portfolio demo. Store it server-side; enter it manually at the frontend, never put it in VITE_* variables. Browser session storage is used for convenience, not production-grade authentication. All business routes require the token. CORS allowlist is not authentication. Fixed Jinja template escapes inputs; only two literal placeholders are substituted. The iframe is sandboxed. No provider keys are exposed in the browser. SendGrid sandbox validates a payload with a synthetic recipient only. Use synthetic data and avoid uploading actual customer lists.
