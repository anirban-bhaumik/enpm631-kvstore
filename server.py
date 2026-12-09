#!/usr/bin/env python3
"""Stateless key-value store TCP server (ENPM631 Final Project).

The key-value data lives in Redis, not in this process, so any replica
can serve any client. Each reply is prefixed with this replica's server-id.

Line-based text protocol, one command per line:
    HELLO <name>        -> [<id>] WELCOME <name>
    SET <key> <value>   -> [<id>] OK
    GET <key>           -> [<id>] VALUE <value>  |  [<id>] NOT_FOUND
    DEL <key>           -> [<id>] DELETED        |  [<id>] NOT_FOUND
    INCR <key>          -> [<id>] VALUE <n>      (atomic counter shared by all replicas)
    KEYS                -> [<id>] KEYS <k1> <k2> ...
    BURN <ms>           -> [<id>] BURNED <ms>    (CPU loop: keeps this replica busy for <ms> ms)
    QUIT                -> [<id>] BYE  (server closes the connection)

Server-id: command-line argument if given, else $HOSTNAME (the Pod name in
Kubernetes), else a random string.
Store:     Redis at $REDIS_HOST:$REDIS_PORT (default redis:6379).
"""
import hashlib
import os
import signal
import socket
import sys
import threading
import time
import uuid

import redis

HOST = os.environ.get("KV_HOST", "0.0.0.0")
PORT = int(os.environ.get("KV_PORT", "5050"))
REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
MAX_BURN_MS = int(os.environ.get("MAX_BURN_MS", "5000"))
QUIET = os.environ.get("QUIET_LOG", "") == "1"  # log only connect/disconnect, not every command
PREFIX = "kv:"  # namespace for our keys inside Redis

SERVER_ID = (sys.argv[1] if len(sys.argv) > 1 else None) \
    or os.environ.get("HOSTNAME") \
    or "kv-" + uuid.uuid4().hex[:8]

# Thread-safe client with a connection pool; connects lazily on first use.
store = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True,
                    socket_connect_timeout=3, socket_timeout=3)


def log(msg):
    print(msg, flush=True)


def burn_cpu(ms):
    """The CPU loop: hash in a tight loop until <ms> milliseconds have passed."""
    end = time.perf_counter() + ms / 1000.0
    data = b"enpm631"
    while time.perf_counter() < end:
        data = hashlib.sha256(data).digest()


def handle(cmd_line, name):
    """Return (reply, name). All data access goes to Redis."""
    parts = cmd_line.split(" ", 2)
    cmd = parts[0].upper()

    if cmd == "HELLO" and len(parts) >= 2:
        return f"WELCOME {parts[1]}", parts[1]
    if cmd == "QUIT":
        return "BYE", name
    if cmd == "BURN" and len(parts) == 2 and parts[1].isdigit():
        ms = min(int(parts[1]), MAX_BURN_MS)
        burn_cpu(ms)
        return f"BURNED {ms}", name
    try:
        if cmd == "SET" and len(parts) == 3:
            store.set(PREFIX + parts[1], parts[2])
            return "OK", name
        if cmd == "GET" and len(parts) == 2:
            value = store.get(PREFIX + parts[1])
            return (f"VALUE {value}" if value is not None else "NOT_FOUND"), name
        if cmd == "DEL" and len(parts) == 2:
            return ("DELETED" if store.delete(PREFIX + parts[1]) else "NOT_FOUND"), name
        if cmd == "INCR" and len(parts) == 2:
            return f"VALUE {store.incr(PREFIX + parts[1])}", name
        if cmd == "KEYS" and len(parts) == 1:
            keys = sorted(k[len(PREFIX):] for k in store.scan_iter(PREFIX + "*"))
            return f"KEYS {' '.join(keys)}".rstrip(), name
    except redis.RedisError as exc:
        log(f"[{name}] store error: {exc}")
        return "ERR store unavailable", name
    return ("ERR usage: SET <key> <value> | GET <key> | DEL <key> | INCR <key> | "
            "KEYS | BURN <ms> | QUIT"), name


def serve_client(conn, addr):
    name = f"{addr[0]}:{addr[1]}"
    active = False  # stay quiet for bare connect/close probes (readiness checks)
    with conn, conn.makefile("r", encoding="utf-8") as rfile:
        for line in rfile:
            line = line.strip()
            if not line:
                continue
            if not active:
                if not QUIET:
                    log(f"[+] connection from {addr[0]}:{addr[1]}")
                active = True
            reply, name = handle(line, name)
            if not QUIET:
                log(f"[{name}] {line} -> {reply}")
            conn.sendall(f"[{SERVER_ID}] {reply}\n".encode("utf-8"))
            if reply == "BYE":
                break
    if active and not QUIET:
        log(f"[-] {name} disconnected")


def on_sigterm(signum, frame):
    # Kubernetes sends SIGTERM when it removes a Pod (scale-down, delete, rollout).
    # Exit right away instead of waiting for the 30-second grace period.
    log(f"server-id {SERVER_ID}: SIGTERM received, shutting down")
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, on_sigterm)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    log(f"server-id: {SERVER_ID}")
    log(f"KV server listening on {HOST}:{PORT}, store: redis at {REDIS_HOST}:{REDIS_PORT}")
    try:
        while True:
            conn, addr = srv.accept()  # new socket per client ...
            threading.Thread(target=serve_client, args=(conn, addr), daemon=True).start()  # ... and a new thread
    except KeyboardInterrupt:
        log("shutting down")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
