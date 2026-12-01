#!/usr/bin/env python3
"""Stateless key-value store TCP server (ENPM631 Week 12).

The key-value data lives in Redis, not in this process, so any replica
can serve any client. Each reply is prefixed with this replica's server-id.

Line-based text protocol (same commands as Week 11), one command per line:
    HELLO <name>        -> [<id>] WELCOME <name>
    SET <key> <value>   -> [<id>] OK
    GET <key>           -> [<id>] VALUE <value>  |  [<id>] NOT_FOUND
    DEL <key>           -> [<id>] DELETED        |  [<id>] NOT_FOUND
    KEYS                -> [<id>] KEYS <k1> <k2> ...
    QUIT                -> [<id>] BYE  (server closes the connection)

Server-id: command-line argument if given, else $HOSTNAME (the Pod name in
Kubernetes), else a random string.
Store:     Redis at $REDIS_HOST:$REDIS_PORT (default redis:6379).
"""
import os
import socket
import sys
import threading
import uuid

import redis

HOST = os.environ.get("KV_HOST", "0.0.0.0")
PORT = int(os.environ.get("KV_PORT", "5050"))
REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
PREFIX = "kv:"  # namespace for our keys inside Redis

SERVER_ID = (sys.argv[1] if len(sys.argv) > 1 else None) \
    or os.environ.get("HOSTNAME") \
    or "kv-" + uuid.uuid4().hex[:8]

# Thread-safe client with a connection pool; connects lazily on first use.
store = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True,
                    socket_connect_timeout=3, socket_timeout=3)


def log(msg):
    print(msg, flush=True)


def handle(cmd_line, name):
    """Return (reply, name). All data access goes to Redis."""
    parts = cmd_line.split(" ", 2)
    cmd = parts[0].upper()

    if cmd == "HELLO" and len(parts) >= 2:
        return f"WELCOME {parts[1]}", parts[1]
    if cmd == "QUIT":
        return "BYE", name
    try:
        if cmd == "SET" and len(parts) == 3:
            store.set(PREFIX + parts[1], parts[2])
            return "OK", name
        if cmd == "GET" and len(parts) == 2:
            value = store.get(PREFIX + parts[1])
            return (f"VALUE {value}" if value is not None else "NOT_FOUND"), name
        if cmd == "DEL" and len(parts) == 2:
            return ("DELETED" if store.delete(PREFIX + parts[1]) else "NOT_FOUND"), name
        if cmd == "KEYS" and len(parts) == 1:
            keys = sorted(k[len(PREFIX):] for k in store.scan_iter(PREFIX + "*"))
            return f"KEYS {' '.join(keys)}".rstrip(), name
    except redis.RedisError as exc:
        log(f"[{name}] store error: {exc}")
        return "ERR store unavailable", name
    return "ERR usage: SET <key> <value> | GET <key> | DEL <key> | KEYS | QUIT", name


def serve_client(conn, addr):
    name = f"{addr[0]}:{addr[1]}"
    active = False  # stay quiet for bare connect/close probes (readiness checks)
    with conn, conn.makefile("r", encoding="utf-8") as rfile:
        for line in rfile:
            line = line.strip()
            if not line:
                continue
            if not active:
                log(f"[+] connection from {addr[0]}:{addr[1]}")
                active = True
            reply, name = handle(line, name)
            log(f"[{name}] {line} -> {reply}")
            conn.sendall(f"[{SERVER_ID}] {reply}\n".encode("utf-8"))
            if reply == "BYE":
                break
    if active:
        log(f"[-] {name} disconnected")


def main():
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
