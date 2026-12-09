#!/usr/bin/env bash
# Load the locally built image into the Docker Desktop Kubernetes (kind) node.
# The node runs its own containerd, so images from `docker build` are not visible
# to the cluster until imported. Needed because deployment.yaml uses imagePullPolicy: Never.
#
# Usage: ./load-image.sh [image] [node]   (default image bhaumik/kvstore:3.0)
set -euo pipefail

IMAGE="${1:-bhaumik/kvstore:3.0}"
NODE="${2:-desktop-control-plane}"

if ! docker exec "${NODE}" true 2>/dev/null; then
  echo "Node container '${NODE}' not reachable with docker exec."
  echo "On Docker Desktop's older kubeadm mode the cluster shares Docker's image store,"
  echo "so no load is needed. Otherwise pass your node name: ./load-image.sh ${IMAGE} <node>"
  exit 0
fi

echo "Loading ${IMAGE} into node ${NODE} ..."
docker save --platform linux/amd64 "${IMAGE}" \
  | docker exec -i "${NODE}" ctr -n k8s.io images import -

echo "Images on the node:"
docker exec "${NODE}" crictl images | grep -E "IMAGE|${IMAGE%%:*}"
