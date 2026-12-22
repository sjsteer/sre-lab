# Service contract

## Components

| Component | Stage | Purpose                                                    | Talks to                      |
| --------- | ----- | ---------------------------------------------------------- | ----------------------------- |
| Jobs API  | 1     | Accepts jobs, runs fake work in-process, serves job status | Nothing yet (in-memory store) |
| Postgres  | 3     | Durable job store                                          |                               |
| Queue     | 3     | Hands jobs from the API to the worker                      |                               |
| Worker    | 3     | Runs jobs outside the API process                          | Queue, Postgres               |

### Job

A client submits a job and polls for its result
([asynchronous request-reply](https://learn.microsoft.com/azure/architecture/patterns/async-request-reply)).

- Input: `name`, `duration_ms` (how long the fake work takes), `should_fail` (whether it ends in `failed`)
- Server-set: `id` (UUIDv7), `status`, `created_at`, `finished_at`, `error`
- States: `queued → running → succeeded | failed`

## Endpoints

### Business

Code-first: FastAPI generates the spec. Request and response schemas live there, not here.

### Operational

Not in the OpenAPI spec. Excluded from SLIs.

| Path       | Caller                  | Checks                                                        | Failure means                                  |
| ---------- | ----------------------- | ------------------------------------------------------------- | ---------------------------------------------- |
| `/livez`   | kubelet liveness probe  | Process and event loop respond                                | Kubelet restarts the container                 |
| `/readyz`  | kubelet readiness probe | Startup finished. Never shared dependencies (Postgres, queue) | Pod removed from Service endpoints, no traffic |
| `/metrics` | Prometheus (stage 2)    | n/a                                                           | Scrape fails, `up == 0`                        |

## Ports

| Port | Purpose                                 | Exposed via Service? |
| ---- | --------------------------------------- | -------------------- |
| 8000 | Entry point for the FastAPI Job Service | Yes                  |

## Metrics

| Name | Type | Labels | Buckets / notes |
| ---- | ---- | ------ | --------------- |

## SLOs

| SLI | Measured where | Target | Window |
| --- | -------------- | ------ | ------ |

## Open questions

- In-memory store: jobs are lost on restart, and with 2+ replicas a poll can hit a pod that doesn't have the job. Fixed by Postgres in stage 3.
- What happens to a running job when the pod gets SIGTERM?
- Duplicate jobs when a client retries `POST /jobs`: idempotency keys (stage 3).
- Probe requests in access logs and request metrics: filter them out (stages 2 and 6).
- Should `/metrics` be on a separate port from the API?
- OpenAPI spec is exported by hand; no CI drift check until stage 7.
