# ShipSafe

A CI/CD pipeline that tests, builds and deploys a small FastAPI service to Kubernetes on every push to `main`, and **rolls back automatically** if the new release fails its health checks.

**Stack:** GitHub Actions, Docker, GitHub Container Registry (GHCR), Kubernetes (minikube), FastAPI, pytest

## How it works

```mermaid
flowchart LR
    A[git push to main] --> B[test: pytest]
    B --> C[build: Docker image tagged with commit SHA]
    C --> D[push image to GHCR]
    D --> E[deploy: kubectl apply on self-hosted runner]
    E --> F{rollout healthy within 90s?}
    F -- yes --> G[new version live]
    F -- no --> H[kubectl rollout undo: last good version restored]
```

1. **Test:** every push and pull request runs the pytest suite.
2. **Build:** on pushes to `main`, a Docker image is built and pushed to GHCR, tagged with the commit SHA.
3. **Deploy:** a self-hosted runner applies the Kubernetes manifests with that exact image.
4. **Verify:** the pipeline waits for the rollout. If it doesn't become healthy, `kubectl rollout undo` restores the previous version and the job fails.

## The app

| Endpoint | Purpose |
| --- | --- |
| `/` | Returns the running version (the commit SHA set at deploy time) |
| `/health` | Liveness probe |
| `/ready` | Readiness probe; returns 503 when `FAIL_READY=1` |

## Kubernetes setup

- Deployment with 2 replicas and a rolling update
- Readiness probe on `/ready` and liveness probe on `/health`
- `progressDeadlineSeconds: 60`, so a stuck rollout is detected
- Service exposing port 80 and forwarding to container port 8000

## Demo: a broken release is rolled back

I pushed a release with `FAIL_READY=1` on purpose, so the new pod could never become ready.

- The new pod stayed at `0/1` and never received traffic.
- The two healthy pods kept serving, so the app stayed up.
- `deploy` failed, `kubectl rollout undo` restored the last good version, and `curl` still returned the previous commit SHA.
- Reverting the commit deployed a healthy version again.

![Pipeline runs: failing PR, broken release rolled back, then the revert](docs/pipeline-runs.webp)

I also checked that a failing test blocks the pipeline: on a pull request with a broken test, `test` failed and `build` was skipped.


## Run it locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest

docker build -t shipsafe:local .
docker run --rm -p 8000:8000 shipsafe:local
curl http://localhost:8000/health
```

To run it on Kubernetes:

```bash
minikube start --driver=docker
SHA=$(git rev-parse HEAD)
sed -e "s|IMAGE_PLACEHOLDER|ghcr.io/sanjana00990/shipsafe:$SHA|" -e "s|VERSION_PLACEHOLDER|$SHA|" k8s/deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/service.yaml
kubectl port-forward svc/shipsafe 8080:80
```

## Design decisions

- **Images are tagged with the commit SHA** instead of `latest`, so every running pod can be traced to the exact commit that built it.
- **A self-hosted runner** is used because the cluster runs on my laptop and GitHub's hosted runners can't reach it. Because the repo is public, outside contributors' workflows require approval, and the deploy job only runs on pushes to `main`.
- **Readiness and liveness are separate**, so a pod that isn't ready stops receiving traffic without being restarted.

## What I'd change for production

- Require the `test` check to pass before merging, using a branch rule.
- Replace the self-hosted laptop runner with a cloud cluster and short-lived credentials.
- Add vulnerability scanning of the image (for example Trivy) before deployment.
- Add monitoring with Prometheus and Grafana, and autoscaling.
