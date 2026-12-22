# Learning log

What broke, why, and what production does instead. Newest stage last.

## Stage 0: Cluster

### Wrong `apiVersion` on the Namespace

- Kubernetes exposes an API for managing objects and resources.
- `kubectl api-resources` lists all available resources, including `apiVersion`
  - When setting up the deployment, I accidentally used `apiVersion: apps/v1` for `kind: Namespace`. `Namespace` exists, but in the core group (`v1`), not in `apps`, so the API had no such kind.
- When working with the API, always check the specs through the CLI or the online documentation

### `replicas` under the pod spec

- a Deployment's spec and its pod template's spec are different types, and replicas only exists on the first.
- `kubectl explain deployment` can be used to query the schema before writing a deployment
- With kubectl's default strict validation the API rejected it (`unknown field "spec.template.spec.replicas"`) and nothing was created.
  - With `--validate=warn` or `--validate=false` the field is silently dropped and the Deployment gets the default of **1** replica. Older clients and some tools behave like this.
- Check with `kubectl apply --dry-run=server` before applying; production runs schema checks (`kubeconform --strict`) in CI.

### Deployment → ReplicaSet → Pod

- **Deployments** manage the rollout of a pod template and uses ReplicaSets to define the application workload.
  - When updated, it creates a new ReplicaSet and scales up, whilst scaling down the existing ReplicaSet.
- **ReplicaSets** maintain a set of Pods. It is commonly used to guarantee a number of identical application Pods.
- **Pods** are the smallest deployable unit. It contains one or more containers that share an IP address, network namespace and volumes, and are always scheduled together on one node.

### Service with no endpoints

- Initially I had defined the Service without the `metadata.namespace` attribute, so it went to the current context's namespace, `default`.
- A Service matches its selector against the labels of pods **in its own namespace**. A pod must carry every label in the selector. The pods were in `sre-lab`, so nothing matched and the Service had no endpoints, resulting in no connectivity.
  - `kubectl get endpointslices` showed empty IPs
- After adding the namespace, I set the selector to `app: sre-lab`: the namespace name instead of the pod label. Still no endpoints.
- To debug, compare the Service's selector with the pods' labels:
  - `kubectl get svc -n sre-lab -o wide` (the SELECTOR column)
  - `kubectl get pods -n sre-lab --show-labels`
- The fix was to add `metadata.namespace: sre-lab` to the Service and set its selector to the pod template's labels (`spec.template.metadata.labels`), the labels the pods actually carry. The Deployment's `matchLabels` happens to be the same here, but it is not what the Service matches.
- Why it matters: a silent failure. The apply succeeds, `kubectl get svc` looks normal, and nothing reports an error. Production catches it by checking endpoints after a deploy, alerting on zero available endpoints (kube-state-metrics), or a failing blackbox probe.

### Orphaned Services after renaming

- Renaming a Service, or moving it to a different namespace, in the manifest creates a new object; the old one stays, because kind + namespace + name is the identity and apply never deletes.
  - I ended up with three Services: `default/nginx-svc`, `sre-lab/nginx-svc` and `sre-lab/nginx`. Only the last one was in the repo.
  - Found them with `kubectl get svc -A`, then deleted the two strays by hand.
- Separate fact: a Deployment's `spec.selector` is immutable. Changing it is rejected with `field is immutable`; it does not create a new Deployment. Changing it means delete and recreate.
- Production fix: GitOps pruning. Argo CD and Flux track the objects they created and delete the ones removed from git.

### port-forward vs ClusterIP

- `kubectl port-forward svc/nginx` only uses the Service to pick **one pod** when it starts, then tunnels laptop → API server → kubelet → that pod. All traffic went to one pod.
  - If that pod is deleted the tunnel breaks; it does not move to another pod.
- In-cluster requests to the ClusterIP are balanced by kube-proxy (kernel rules on the node), which picks a pod **per connection**, at random. With 2 pods it looked like alternating.
- Because it balances per connection, not per request, long-lived connections (HTTP/2, gRPC) stick to one pod. Production uses an L7 proxy (service mesh, ingress/Gateway) or client-side balancing with a headless Service.
- Azure equivalent: a ClusterIP behaves like an internal Load Balancer (L4, per flow); Application Gateway / Front Door are the L7 options.
- port-forward goes through the API server and only needs `pods/portforward` RBAC, so it bypasses ingress, TLS and NetworkPolicies. Fine for reaching UIs while learning, wrong as the way a service is exposed.

### Logs follow the pods that existed at start

- After deleting a pod, the replacement looked like it was getting no traffic.
- `kubectl logs -f -l app=nginx-app` picks its pods when it starts and never adds new ones, so I was still following the deleted pod.
  - The pod logs showed the new pod had served 112 requests, and its IP was in the EndpointSlice.
- `kubectl logs svc/nginx` is no better: it follows a single pod behind the Service.
- `stern` follows pods as they appear. Production ships logs to a central store (Loki, Log Analytics) and queries by label, since a pod's logs disappear with it.
- Lesson: when something looks broken, check what the cluster says (endpoints, events) before trusting one view.

### Game day: delete a pod

- Prediction: _(add mine)_
- Ran a curl loop every 0.2s from a pod in the cluster against `http://nginx`, then deleted one nginx pod.
- The ReplicaSet created a replacement within seconds. Every request returned `200`.
- This does not prove deleting a pod is safe. On delete, removing the pod from the endpoints and sending SIGTERM happen in parallel; a request in that window can fail. At 5 requests/s I would rarely hit it.
- Production: `preStop` delay, tuned `terminationGracePeriodSeconds`, and shutdown tested under load (stage 3 load generator, stage 8 game days).

### Game day: scale to 0

- Prediction: _(add mine)_
- `kubectl scale deploy/nginx-app --replicas=0`. curl returned `000` (no HTTP response) straight away; the nginx logs went silent.
- The Service still existed with its ClusterIP and DNS name. The EndpointSlice was empty, and kube-proxy rejected the connections, so they failed fast instead of hanging.
- From the cluster's view nothing was wrong: 0 of 0 replicas ready, no crashing pods, no events. Only the client saw the outage.
- Restored with `kubectl apply -f k8s/` rather than scaling back by hand, so the repo stays the source of truth. GitOps would have reverted the scale to 0 as drift.
- Production would catch it with `absent()` on request metrics (series disappear rather than going to 0), alerts on zero available endpoints, and a client-side SLI.

### Game day: bad image rollout

- Prediction: _(add mine)_
- Set `image: nginx:9.99` (doesn't exist) and applied. The new pod went to `ImagePullBackOff`; both old pods kept running and curl stayed at `200`.
- Why the old pods survived: the default rolling update is `maxSurge: 25%`, `maxUnavailable: 25%`. With 2 replicas, surge rounds up to 1 and unavailable rounds down to 0, so it adds one new pod and waits for it to be Ready before removing an old one.
- The Deployment does not roll back on its own. After `progressDeadlineSeconds` (600s) it reports `ProgressDeadlineExceeded`, nothing more.
- This only stayed safe because the failure was obvious. With no readiness probe a pod is Ready as soon as it starts, so an image that started but returned errors would have replaced every old pod.
- Recovered with `kubectl rollout undo`, which uses the old ReplicaSet kept at 0 replicas, then `git checkout` and `kubectl diff -f k8s/` to confirm repo and cluster matched.
- Production: CI deploys by digest so a missing image never reaches the cluster, alerts on stuck rollouts (kube-state-metrics), and Argo Rollouts / Flagger roll back automatically on SLO metrics.

### Production check

- Everything runs on one OrbStack node that is control plane and worker at once, so I can't see node failure, zone loss or scheduling pressure.
  - Both replicas are on the same node, so 2 replicas protects against a pod dying, not a node dying.
- AKS would differ:
  - Managed control plane: Azure runs the API server and etcd, with an uptime SLA.
  - Nodes across availability zones, with topology spread so replicas land in different zones.
  - Separate system node pool (CoreDNS and other add-ons) and user node pools for workloads.
  - Cluster autoscaler adds nodes when pods can't be scheduled.
  - Kubernetes upgrades on a schedule (maintenance windows, auto-upgrade channels), with kubectl pinned to match.
