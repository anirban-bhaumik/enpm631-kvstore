# ENPM631 Final Project – A Stateless Key-Value Store That Scales Itself

**Theme: key-value store (`GET` / `SET` / `DEL`)**, written in Python (confirmed with the professor), deployed on Kubernetes with **one Helm chart**.

- A TCP server keeps **no state in its own Pod**: all data lives in **Redis**, so any server replica can serve any client.
- A **load-client Deployment** asks the server to run a **CPU loop** ("fake work", the `BURN` command).
- A **Horizontal Pod Autoscaler (HPA)** scales the server from **1 to 5 replicas** when CPU rises above 50% of its request, and back down when the load stops.
- Image: **`bhaumik/kvstore:3.0`** (pinned tag). Helm package: **`kvstore-0.1.0.tgz`**.

Earlier steps are kept as git tags: `week11` (TCP server + Docker Compose) and `week12` (stateless on Kubernetes with Redis).

## Contents of the submission

| Path | What it is |
|---|---|
| `server.py` | TCP server: one thread per connection, server-id on every reply, data in Redis, `BURN` CPU loop, fast exit on SIGTERM |
| `client.py` | Headless client: `python3 client.py <host> <port> <name> "CMD" ...` (interactive if no commands) |
| `loadgen.py` | Load client run by the client Deployment: reconnects every round and sends `INCR`, `SET`, `BURN` |
| `requirements.txt` | `redis==5.2.1` |
| `Dockerfile` | One image (`python:3.12-slim`) with the server, client and load client |
| `load-image.sh` | Loads the locally built image into the Docker Desktop Kubernetes node |
| `chart/kvstore/` | The Helm chart source (Chart.yaml, values.yaml, templates/) |
| `kvstore-0.1.0.tgz` | The packaged Helm chart (`helm package chart/kvstore`) |
| `k8s/kvstore-rendered.yaml` | All objects the chart creates, as plain YAML (`helm template`), for reference |
| `deployment.yaml`, `service.yaml` | Week 12 plain manifests (server + Redis, NodePort), updated to image 3.0 |
| `compose.yaml` | Optional plain-Docker run |
| `demo/final/` | Screenshots and logs of the final test run (`demo/week12/` and the files directly in `demo/` are from the earlier steps) |
| `PROMPTS.md` | The AI prompts used |

## Protocol

Plain text over TCP, one command per line, one reply per line. **Every reply starts with the server-id** (the Pod name) of the replica that handled it, e.g. `[kvstore-server-5584978c86-xbmll] VALUE blue`.

| Command | Reply (after `[server-id] `) |
|---|---|
| `HELLO <name>` | `WELCOME <name>` (sent automatically by the clients) |
| `SET <key> <value>` | `OK` |
| `GET <key>` | `VALUE <value>` or `NOT_FOUND` |
| `DEL <key>` | `DELETED` or `NOT_FOUND` |
| `INCR <key>` | `VALUE <n>`: atomic counter in Redis, shared by all replicas |
| `KEYS` | `KEYS <key1> <key2> ...` |
| `BURN <ms>` | `BURNED <ms>`: runs the CPU loop for that many milliseconds (max 5000) |
| `QUIT` | `BYE`, then the server closes the connection |

If Redis is unreachable the server replies `ERR store unavailable` instead of crashing.

## How the application is stateless

- **In the server Pod:** only the listening socket and one thread per open TCP connection. Nothing a client needs on its next connection.
- **In Redis** (Deployment + ClusterIP Service `kvstore-redis`): every key, stored as `kv:<key>`, including the shared counter `hits`. `INCR` is atomic, so replicas never overwrite each other.
- So a key written through one Pod is read through any other, and a Pod the HPA adds a second ago serves all existing data. No `sessionAffinity`, no per-Pod volume.
- Proof in the demo: every load client increments the same counter `hits`. Its values interleave in one rising sequence across clients and server Pods (see `demo/final/10-client-logs-3-clients.png`).

## How the scaling works (the CPU loop)

- **Fake work:** `BURN <ms>` makes the server hash in a tight loop (SHA-256) for that many milliseconds, so CPU use is predictable.
- **Load client** (`loadgen.py`, one Pod per `client.replicaCount`): in a loop it opens a **new TCP connection** to the Service `kvstore-server`, sends `HELLO`, `INCR hits`, `SET last:<client> <n>`, `BURN 100`, `QUIT`, then waits 400 ms. Reconnecting each round lets the Service spread the load over every server replica, including new ones. It logs one line every 5 rounds: `#25 served by <server-id>  hits=N  BURNED 100`.
- **HPA** (`autoscaling/v2`): target 50% average CPU of the server's request (`cpu: 100m`, limit `250m`), 1 to 5 replicas, scale-down stabilization 60 s (Kubernetes default is 300 s).
- **HPA rather than VPA:** scaling out with more Pods works because the server is stateless. VPA resizes a single Pod (often by restarting it), is not installed on Docker Desktop, and conflicts with an HPA on the same CPU metric.

All of these are values in `chart/kvstore/values.yaml` (`server.resources`, `autoscaling.*`, `client.replicaCount`, `client.burnMs`, `client.pauseMs`).

## Environment used

Ubuntu (Dell laptop, 4 cores, 8 GB RAM), Docker Desktop with Kubernetes enabled (kind provisioner, one node `desktop-control-plane`, Kubernetes v1.36, about 4 CPUs and 1.9 GB for the cluster), kubectl v1.35 (`sudo snap install kubectl --classic`), **Helm v4.3.3** (`sudo snap install helm --classic`; the chart is `apiVersion: v2`, which Helm 3 also reads), Python 3.12.

All commands are run from the repository root.

## Step-by-step: run it

### 1. Cluster and tools

```bash
kubectl config use-context docker-desktop
kubectl get nodes            # one node, Ready
helm version
```

### 2. Install metrics-server (needed by the HPA)

Docker Desktop does not include it. Install it with Helm and let it trust the kubelet's certificate:

```bash
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo update
helm install metrics-server metrics-server/metrics-server -n kube-system --set 'args={--kubelet-insecure-tls}'
kubectl -n kube-system rollout status deploy/metrics-server
kubectl top nodes            # wait ~60 s; must show CPU and memory
```

Skip this step if `kubectl top nodes` already works on your cluster. Until it works the HPA shows `<unknown>/50%` and does not scale.

### 3. Build the image and load it into the cluster

```bash
docker build -t bhaumik/kvstore:3.0 .
./load-image.sh
```

The chart uses `imagePullPolicy: Never`. Docker Desktop's Kubernetes (kind mode) runs its own containerd inside the node and does not see images from `docker build`; without this step the Pods show `ErrImageNeverPull`. `load-image.sh` runs `docker save --platform linux/amd64 bhaumik/kvstore:3.0 | docker exec -i desktop-control-plane ctr -n k8s.io images import -` and lists the image on the node (about 20–60 s). On Docker Desktop's older kubeadm mode the cluster shares Docker's images; the script detects that and skips the load. Another node name: `./load-image.sh bhaumik/kvstore:3.0 <node>`.

### 4. Install the Helm chart

The packaged chart is included. To check and rebuild it from source:

```bash
helm lint chart/kvstore                 # 1 chart(s) linted, 0 chart(s) failed
helm package chart/kvstore              # writes kvstore-0.1.0.tgz
helm template kvstore chart/kvstore > k8s/kvstore-rendered.yaml   # optional: see the plain YAML
```

Install it with the load switched **off**, so the server starts at 1 replica:

```bash
helm install kvstore ./kvstore-0.1.0.tgz --set client.replicaCount=0
kubectl get pods,svc,hpa
```

Expected: `kvstore-server-…` (1 Pod) and `kvstore-redis-…` Running; Services `kvstore-server` (ClusterIP 5050) and `kvstore-redis` (ClusterIP 6379); HPA `kvstore-server` with `cpu: 1%/50%`, 1 replica (`<unknown>` for the first minute).

(Without `--set client.replicaCount=0` the chart starts one load client right away and the HPA scales up on its own.)

### 5. Show the application running and client–server communication

```bash
kubectl run kvcheck --rm -i --restart=Never --image=bhaumik/kvstore:3.0 --image-pull-policy=Never -- sh -c 'sleep 2; python client.py kvstore-server 5050 alice "SET color blue" "GET color" "INCR hits" "KEYS"'
kubectl logs deploy/kvstore-server | tail -8
```

The client runs **inside the cluster** and connects to the Service name `kvstore-server` (on my Docker Desktop a NodePort is not reachable from the laptop, and a `kubectl port-forward` pins every connection to one Pod, which would hide the load-balancing). The client prints each reply with the server-id; the server log shows the same commands. (`sleep 2` lets `kubectl` attach before the short run ends.)

### 6. Scale up under load

Terminal 1:
```bash
kubectl get hpa kvstore-server --watch
```

Terminal 2: turn the load on (3 load clients), then follow them:
```bash
helm upgrade kvstore ./kvstore-0.1.0.tgz --reuse-values --set client.replicaCount=3
kubectl logs -f -l app.kubernetes.io/component=client --prefix --max-log-requests=3
```

Expected: TARGETS rises well above 50% and REPLICAS climbs from 1 to 5 within 1–2 minutes. The client logs show requests served by several different server Pods, and one shared `hits` count rising across all clients.

### 7. Show shared state across replicas (while 3–5 server Pods run)

```bash
kubectl run kvcheck --rm -i --restart=Never --image=bhaumik/kvstore:3.0 --image-pull-policy=Never -- sh -c 'sleep 2; for i in 1 2 3 4 5 6; do python client.py kvstore-server 5050 check$i "GET color" "GET hits"; done'
```

Each run is a new connection, so the answers come from different server Pods, yet all return `VALUE blue` (set in step 5) and a `hits` value that keeps growing.

### 8. Scale down

Terminal 2 (Ctrl+C the logs first):
```bash
helm upgrade kvstore ./kvstore-0.1.0.tgz --reuse-values --set client.replicaCount=0
```

Terminal 1: TARGETS falls to about 1%; after the 60-second stabilization window REPLICAS goes back to 1 (about 2 minutes in total). Then:

```bash
kubectl describe hpa kvstore-server | tail -8      # HPA events: New size … reason …
helm history kvstore
```

### 9. Clean up

```bash
helm uninstall kvstore
# optional: helm uninstall metrics-server -n kube-system
```

## Results of my test run (December 8, 2026)

| Load | HPA CPU vs 50% target | Server replicas |
|---|---|---|
| 1 load client | 37–48% | 1 → 2 |
| 3 load clients (`helm upgrade`, revision 2) | 102–117% | 2 → 5 in about 17 s |
| 0 load clients (revision 3) | 5% → 1% | 5 → 4 → 1 about 2 minutes after the load stopped |

HPA events (`demo/final/hpa-describe.txt`): `New size: 2` and `New size: 5; reason: cpu resource utilization (percentage of request) above target`, then `New size: 4` and `New size: 1; reason: All metrics below target`. The client logs show three clients served by server Pods `-xbmll`, `-jccx5` and `-dxshr`, with `hits` values from all of them in one interleaved sequence (577, 587, 588, 592, 602, …). Screenshots: `demo/final/01-…` to `13-…`.

## Notes

- The server handles SIGTERM, so Pods removed by the HPA or `kubectl delete` stop in about a second instead of after the 30-second grace period.
- Redis runs as one Pod without a persistent volume: the data survives server Pods coming and going, but not a restart of the Redis Pod.
- `deployment.yaml` / `service.yaml` (Week 12) still work on their own (`kubectl apply -f deployment.yaml -f service.yaml`), but the Helm chart is the way to run the final project.
- Values can be changed at install time, e.g. `--set autoscaling.maxReplicas=8`, `--set client.burnMs=200`, `--set service.type=NodePort`.

## AI usage

I used Claude (Anthropic) in a claude.ai Project for ENPM631 to plan the work and generate the code, the Helm chart, `load-image.sh`, the slides and this README. I ran every command myself on my Ubuntu machine and checked the output at each step; the logs and screenshots in `demo/` come from those runs. My prompts are listed in [PROMPTS.md](PROMPTS.md).
