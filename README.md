# sre-lab

SRE Lab is a learning-focussed lab to experiment and explore with k8s locally.

## Stack

- Runs on OrbStack's single-node Kubernetes cluster.
- Deploys an nginx Deployment (2 replicas) and a Service into the `sre-lab` namespace.

## Run it

### Prerequisites

- OrbStack with k8s enabled
- `kubectl` installed
  - Optionally set the default k8s namespace:  
    `kubectl config set-context --current --namespace=sre-lab`

### Deploy

- `kubectl apply -f ./k8s`

### Reach it

- `kubectl port-forward svc/nginx 8080:80 -n sre-lab`

### Tear down

- `kubectl delete -f k8s`
