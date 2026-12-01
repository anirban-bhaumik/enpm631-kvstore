# ENPM631 – TCP Key-Value Store (Week 12: stateless on Kubernetes)

**Theme 2: Key-value store (`GET` / `SET` / `DEL`)**, written in Python (confirmed with the professor).

Week 12 goal: the server is a **stateless** Kubernetes Service. Any server Pod can handle any client, and the demo below shows it with commands, not just a claim.

- Image: **`bhaumik/kvstore:2.0`** (pinned tag, no `:latest`).
- Kubernetes: Docker Desktop Kubernetes, context **`docker-desktop`**.
- `kvserver` Deployment + **NodePort** Service on port 5050 (nodePort 30050).
- Week 11 version (in-memory, Docker Compose only) is preserved under the git tag `week11`.

## How state is kept out of the server process

**Redis.** The server keeps no data between requests. Every `SET` / `GET` / `DEL` / `KEYS` goes over TCP to a Redis instance that all replicas share (Deployment `redis`, ClusterIP Service `redis`, keys stored as `kv:<key>`). A server Pod holds only its listening socket and the TCP connections of the clients it is currently serving.

So a `SET` handled by one Pod is visible to a `GET` handled by any other Pod, and a Pod that is deleted or newly started loses or misses nothing. `sessionAffinity` is **not** used.

Redis itself runs as a single Pod without a persistent volume, so the stored keys survive server Pods coming and going, but not a restart of the Redis Pod (not required for this assignment).

## Files

| File | Purpose |
|---|---|
| `server.py` | TCP server: one new thread per accepted connection; server-id printed at startup and prefixed to every reply; data in Redis |
| `client.py` | Headless client: `host port username "CMD" ...`, prints each reply and the server-id, then exits (interactive if no commands) |
| `requirements.txt` | `redis==5.2.1` (Python Redis client) |
| `Dockerfile` | Server image from `python:3.12-slim`; also contains `client.py` |
| `load-image.sh` | Loads the locally built image into the Docker Desktop Kubernetes node |
| `deployment.yaml` | `kvserver` Deployment (replicas 1, cpu request 100m, `imagePullPolicy: Never`) and `redis` Deployment |
| `service.yaml` | `kvserver` **NodePort** Service (5050 → nodePort 30050) and `redis` ClusterIP Service |
| `compose.yaml` | Optional local run with plain Docker (server + Redis + two headless clients) |
| `demo/week12/` | Logs and screenshots of the demo below |
| `PROMPTS.md` | AI prompts used |

## Protocol

Plain text over TCP, one command per line, one reply per line. **Every reply starts with the server-id** of the replica that handled it, e.g. `[kvserver-58b5bd6565-rvk2t] VALUE blue`.

| Command | Reply (after `[server-id] `) |
|---|---|
| `HELLO <name>` | `WELCOME <name>` (sent automatically by the client) |
| `SET <key> <value>` | `OK` |
| `GET <key>` | `VALUE <value>` or `NOT_FOUND` |
| `DEL <key>` | `DELETED` or `NOT_FOUND` |
| `KEYS` | `KEYS <key1> <key2> ...` |
| `QUIT` | `BYE`, then the server closes the connection |

Anything else returns `ERR usage: ...`; if Redis is unreachable the server replies `ERR store unavailable` instead of crashing.

**Server-id:** a command-line argument if given, otherwise `$HOSTNAME` (the Pod name in Kubernetes), otherwise a random string. Printed at startup as `server-id: <id>`.

## Client usage

```bash
python3 client.py <host> <port> <username> "SET color blue" "GET color"
```
One TCP connection per run: sends the commands, prints each reply, prints `server-id: <id>`, sends `QUIT`, exits. No keyboard input. (Run it with no commands for an interactive session.)

## Environment used

Ubuntu (Dell laptop, 4 cores, 8 GB RAM), Docker Desktop with Kubernetes enabled (kind provisioner, node `desktop-control-plane`, Kubernetes v1.36), kubectl v1.35 (`sudo snap install kubectl --classic`), Python 3.12.

All commands are run from the repository root.

## Step 0 – Build and load the image

```bash
kubectl config use-context docker-desktop
docker build -t bhaumik/kvstore:2.0 .
./load-image.sh
```

Docker Desktop Kubernetes (kind mode) runs its own containerd inside the node, so it does not see images built with `docker build`. Because the Deployment uses `imagePullPolicy: Never`, skipping this step gives `ErrImageNeverPull`. `load-image.sh` does:

```bash
docker save --platform linux/amd64 bhaumik/kvstore:2.0 | docker exec -i desktop-control-plane ctr -n k8s.io images import -
```

It takes about 30–60 seconds and ends by listing `docker.io/bhaumik/kvstore 2.0` on the node. (On Docker Desktop's older kubeadm mode the cluster shares Docker's images; the script detects that and skips the load.)

## Step 1 – Apply (order: Deployments, then Services, one command)

```bash
kubectl apply -f deployment.yaml -f service.yaml
kubectl get pods -w        # wait until kvserver-… and redis-… are both 1/1 Running, then Ctrl+C
kubectl get svc            # kvserver NodePort 5050:30050/TCP, redis ClusterIP 6379/TCP
```

The first apply downloads `redis:7.4-alpine`, so the `redis` Pod may show `ContainerCreating` for up to a minute.

## A. One replica

**Connecting from the laptop.** Try the NodePort first:

```bash
python3 client.py localhost 30050 alice "SET color blue"
```

On my Docker Desktop (Linux, kind mode) the NodePort is **not** reachable from the laptop (`Connection refused` on `localhost:30050`; the node IP times out). In that case use port-forward, in a second terminal, and connect to `localhost:5050`. The Service object is still NodePort.

```bash
kubectl port-forward deploy/kvserver 5050:5050      # second terminal; leave running
```

Below, use port **30050** if the NodePort worked, otherwise **5050**.

**A1 – run the client once (must show a server-id):**

```bash
kubectl logs deploy/kvserver | head -2
python3 client.py localhost 5050 alice "SET color blue" "SET course ENPM631" "GET color"
```

**A2 – several clients at the same time (all show the same server-id):**

```bash
( for i in 1 2 3 4 5; do python3 client.py localhost 5050 user$i "GET course" & done; wait )
```

What I saw (`demo/week12/A1-one-client.log`, `A2-concurrent.log`): startup log `server-id: kvserver-58b5bd6565-rvk2t` and `store: redis at redis:6379`; every reply prefixed with that id; the five parallel clients finished in mixed order, all got `VALUE ENPM631`, and all five printed `server-id: kvserver-58b5bd6565-rvk2t`.

Stop the port-forward (Ctrl+C) before Part B: a port-forward is pinned to **one** Pod, so it would hide the load-balancing.

## B. Stateless / any replica

**Scale to three and wait until all are Ready:**

```bash
kubectl scale deploy/kvserver --replicas=3
kubectl rollout status deploy/kvserver
kubectl get pods -o wide
```

**B1 – ten clients in a row, a new connection each time.**

Because the NodePort is not reachable from my laptop and a port-forward always hits one Pod, the clients run **inside the cluster** (same image, same `client.py`) and connect to the **Service name `kvserver`**, so every new TCP connection is load-balanced by the Service. Five clients write keys, then five other clients read them back:

```bash
kubectl run kvclient --rm -i --restart=Never --image=bhaumik/kvstore:2.0 --image-pull-policy=Never -- sh -c 'sleep 2; for i in 1 2 3 4 5; do python client.py kvserver 5050 writer$i "SET item$i value$i"; done; for i in 1 2 3 4 5; do python client.py kvserver 5050 reader$i "GET item$i" "GET color"; done' | tee demo/week12/B1-ten-clients.log
grep "server-id" demo/week12/B1-ten-clients.log | sort | uniq -c
```

(The `sleep 2` gives `kubectl` time to attach to the client Pod's output; without it, very short runs can finish before their output is shown.)

If the NodePort **does** work on your machine, the same check from the laptop is:

```bash
for i in 1 2 3 4 5; do python3 client.py localhost 30050 writer$i "SET item$i value$i"; done
for i in 1 2 3 4 5; do python3 client.py localhost 30050 reader$i "GET item$i" "GET color"; done
```

What I saw (`demo/week12/B1-ten-clients.log`): **all three replicas answered** (6 × `-rvk2t`, 2 × `-6mm26`, 2 × `-ll4vc`), and every read was correct regardless of which Pod handled the write, for example:

- `item1` set on `-ll4vc`, read on `-rvk2t` → `VALUE value1`
- `item3` set on `-ll4vc`, read on `-6mm26` → `VALUE value3`
- `item5` set on `-rvk2t`, read on `-6mm26` → `VALUE value5`
- `color` set in Part A (only `-rvk2t` existed), read on the new Pod `-6mm26` → `VALUE blue`

**B2 – delete one replica; the next clients still work:**

```bash
kubectl get pods                                   # pick one kvserver Pod
kubectl delete pod <one-kvserver-pod> --wait=false
kubectl get pods                                   # that Pod Terminating, a replacement starting
kubectl run kvclient --rm -i --restart=Never --image=bhaumik/kvstore:2.0 --image-pull-policy=Never -- sh -c 'sleep 2; for i in 1 2 3; do python client.py kvserver 5050 after$i "GET item1" "KEYS"; done' | tee demo/week12/B2-after-delete.log
kubectl get pods
```

What I saw (`demo/week12/B2-after-delete.log`): deleted `-6mm26`; the clients were answered by `-45p84` and by `-q7g4g`, a replacement Pod that was only seconds old. All returned `VALUE value1` and `KEYS color course item1 item2 item3 item4 item5`, so a freshly started Pod serves all existing data.

Note: the server does not handle `SIGTERM`, so a deleted Pod stays `Terminating` for Kubernetes' default 30-second grace period before it is stopped. The demo is unaffected (the Pod is removed from the Service immediately); `--wait=false` just returns the prompt right away.

## Clean up

```bash
kubectl delete -f service.yaml -f deployment.yaml
```

## Optional: local run with Docker Compose

```bash
docker compose up -d && sleep 10 && docker compose logs
docker compose down
```

Starts Redis, the server (port 5050 published) and two headless clients (`alice` sets keys, `bob` reads them) on a user-defined network, using the service names `kvserver` and `redis`.

## AI usage

I used Claude (Anthropic) in a claude.ai Project for ENPM631 to plan the work and generate the code, manifests, `load-image.sh` and this README. I ran every command myself on my Ubuntu machine and checked the output at each step; the logs and screenshots in `demo/week12/` come from those runs. My prompts are listed in [PROMPTS.md](PROMPTS.md).
