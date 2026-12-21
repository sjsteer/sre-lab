# SRE / cloud native learning plan

Context for a guidance thread. Written 2026-12-21.

## The app

Anything with an **API, a database and background work**: those three give the interesting failure modes
(dependency outages, slow queries, queue backlogs, retries, duplicate work). Ideas:

- URL shortener: API + Postgres, a worker aggregating click events from a queue.
- Notes/todo API with a worker sending fake reminders.
- Job API: client submits a job, a worker does slow fake work, the client polls for the result.

Keep the app code small. Add a tiny load generator so there is always traffic to observe.

## Stages

Each stage ends with something working you can demo, followed by a production check.

### 0. Cluster

Local Kubernetes (OrbStack, kind or k3d). `kubectl` basics, contexts, namespaces. Deploy nginx with a Deployment and Service and `curl` it.

- **Production check:** managed control plane (AKS/EKS/GKE), multiple nodes across availability zones, separate
  system and user node pools, cluster autoscaler, version upgrades on a schedule. A single local node can't show you
  node failure, zone loss or scheduling pressure.

### 1. One instrumented service

API with `/healthz`, `/readyz`, `/metrics`. Container runs non-root with a read-only filesystem. Hand-written
Deployment and Service with probes, requests and limits.

- **Production check:** images in a registry (ACR) with immutable tags or digests, vulnerability scanning, often
  signing. Pod Security Standards enforced by admission (Azure Policy / Kyverno / Gatekeeper), not by convention.
  PodDisruptionBudgets, topology spread across zones, HorizontalPodAutoscaler. Ingress or Gateway API with TLS
  from cert-manager. Graceful shutdown tested, not assumed.

### 2. Prometheus and Grafana, by hand

Plain manifests, no Helm, so you see every part. Scrape the service; learn `rate`, `sum by`, `histogram_quantile`.
Dashboard with request rate, errors and p95 latency.

- **Production check:** usually `kube-prometheus-stack` (Prometheus Operator, ServiceMonitors, Alertmanager,
  node-exporter, default dashboards) or a managed service (Azure Managed Prometheus and Grafana). Prometheus runs
  as an HA pair with persistent storage; long-term retention and global queries via Thanos, Mimir or remote-write.
  Cardinality is budgeted and monitored. Grafana has SSO and dashboards are provisioned from git.

### 3. The rest of the app

Database (PVC, Secret), a queue, a worker, the load generator. Dependency metrics, timeouts, retries with backoff,
idempotent processing.

- **Production check:** databases are usually managed (Azure Database for PostgreSQL) or run by an operator
  (CloudNativePG) as a StatefulSet, with backups, point-in-time restore and tested restores. A single-replica
  Deployment with `Recreate` is fine for learning, wrong for real data. Redis as a queue loses work on failure
  unless configured for it; production queues are often a managed broker (Service Bus, SQS) or Kafka/RabbitMQ with
  dead-letter queues. Connection pooling (PgBouncer), migrations as a separate, versioned step.

### 4. Terraform the platform

Namespaces, service accounts, RBAC, quotas and NetworkPolicies starting from default-deny.

- **Production check:** remote state (Azure Storage, S3) with locking, never local state. Plan and apply run in
  CI with review, not from a laptop. Separate state per environment. Terraform usually provisions the cluster and
  cloud resources; in-cluster objects are more often managed by GitOps than by the Terraform `kubernetes`
  provider, which struggles with CRDs and drift. Secrets come from a vault (Key Vault via External Secrets Operator
  or the CSI driver) using workload identity, not Kubernetes Secrets written by Terraform.

### 5. SLOs and alerts

Write SLOs first, then rules, then `promtool test rules` in CI.

- **Production check:** alert on **error-budget burn rate** over multiple windows (Google SRE Workbook,
  "Alerting on SLOs"), not raw thresholds over short windows, which page too often or too late. Alertmanager with
  routing, grouping, inhibition and silences to PagerDuty/Opsgenie/Teams. Every paging alert has a runbook link.
  Page only on symptoms users feel; causes go to tickets or dashboards. Tools like Sloth or Pyrra generate the rules.

### 6. Logs and traces

Structured JSON logs with a request or trace ID, collected by an agent (Alloy, Fluent Bit) into Loki. Then
OpenTelemetry tracing into Tempo or Jaeger.

- **Production check:** OpenTelemetry SDKs plus a Collector as the standard pipeline, with sampling. Log retention
  and cost controls, PII scrubbing, low-cardinality labels in Loki. Exemplars linking metrics to traces.

### 7. Delivery

CI (GitHub Actions): tests, lint, `terraform validate`, `promtool`, image build and scan. Then GitOps with Argo CD or
Flux.

- **Production check:** multiple environments with promotion between them, progressive delivery (canary or
  blue/green via Argo Rollouts or Flagger) gated on SLO metrics, automated rollback.

### 8. Game days

Break things on purpose: kill the database, slow a dependency, fill the queue, delete a pod mid-request, exhaust a
quota. Predict what each alert and dashboard will show before you run it. Write a short blameless postmortem each time.

- **Production check:** chaos tooling (Chaos Mesh, LitmusChaos, Azure Chaos Studio) run on a schedule against
  staging, on-call rotations, incident roles, and postmortems with tracked action items.

### Then: the cloud

Rebuild on AKS with Terraform: remote state, ACR, workload identity, Key Vault, managed Postgres, Azure Managed
Prometheus and Grafana. Compare cost, effort and failure modes with the local version.

## Core ideas to get right

- **Prometheus pulls.** Services expose current values at `/metrics`; Prometheus scrapes them. A dead target shows up
  as `up == 0`. Counters only go up; `rate()` handles resets. Push (App Insights, OTLP) is the other model.
- **Instrumentation:** label routes by template, never raw paths (cardinality). Initialise counters at 0. Choose
  histogram buckets that include your SLO thresholds. Measure from the user's side too, not only inside the service.
- **Alerts are expressions over series.** Use `absent()` for series that disappear entirely.
- **Liveness ≠ readiness.** Liveness failing restarts the pod; readiness failing removes it from the Service. Never
  make readiness depend on a shared dependency, or one outage removes every pod at once.
- **Least privilege everywhere:** no API tokens for pods that don't need them, default-deny network, non-root
  containers.

## Azure mapping

| Cloud native                       | Azure                                                  |
| ---------------------------------- | ------------------------------------------------------ |
| Prometheus, PromQL                 | Azure Monitor Managed Prometheus; Metrics with KQL     |
| Loki                               | Log Analytics                                          |
| Grafana                            | Azure Managed Grafana / Workbooks                      |
| Alertmanager                       | Action groups, alert processing rules                  |
| kube-state-metrics, node-exporter  | Container Insights                                     |
| Deployment / Service               | App Service instance count / internal LB + private DNS |
| ServiceAccount + workload identity | Managed identity                                       |
| External Secrets / CSI driver      | Key Vault references                                   |
| NetworkPolicy                      | NSGs                                                   |
| Terraform                          | Bicep / ARM                                            |
| Argo CD / Flux                     | AKS GitOps extension (Flux)                            |
| Chaos Mesh                         | Azure Chaos Studio                                     |

## Reference: `~/Projects/gameday`

An AI-built order platform on local Kubernetes, made as a game-day experiment. Useful as a pattern library; compare
after building a stage, never before. Read it critically: it was built for short, local drills.

**Worth copying:** least-privilege RBAC and default-deny NetworkPolicies in Terraform; hardened pod specs; the
readiness-probe reasoning in `services/deploy/base/api.yaml`; SLO table → alerts → `promtool` tests;
a customer-side SLI from the load generator; `absent()` alerts for silent outages; metric naming and buckets in
`services/lib/metrics.js`.

**Not production patterns:** single-replica Prometheus with ephemeral storage and no Alertmanager; a `file_sd`
discovery workaround instead of ServiceMonitors; Postgres and Redis as single-replica Deployments; secrets as
Kubernetes Secrets from Terraform; local Terraform state; `render.sh | kubectl apply` instead of GitOps; locally
built images with no registry; 1-minute threshold alerts tuned for drills; anonymous Grafana; no ingress, TLS,
autoscaling, PodDisruptionBudgets or CI.

## Habits

- Write a short contract (components, ports, metric names, SLOs) before building.
- Build by hand before reaching for Helm or operators; then adopt them and understand what they do.
- Small commits with real messages: the history is the portfolio.
- Keep a learning log of what broke, why, and what production would do instead.
- Keep a "production gaps" list in the README: knowing your shortcuts is what interviewers test.
