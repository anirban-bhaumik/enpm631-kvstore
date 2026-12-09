#!/usr/bin/env python3
"""Load-generating client for the KV store (ENPM631 Final Project).

Runs forever (as a Kubernetes Deployment). Every iteration opens a NEW TCP
connection to the server Service, so the Service can spread the load over
all server replicas, then:
    HELLO <name>
    INCR hits                 shared counter in Redis (proves shared state)
    SET last:<name> <n>       remember the last iteration of this client
    BURN <ms>                 ask the server to run its CPU loop
    QUIT
and logs which server-id answered.

Settings (environment variables):
    SERVER_HOST  (default kvserver)   SERVER_PORT (default 5050)
    BURN_MS      (default 100)        PAUSE_MS    (default 200)
    LOG_EVERY    (default 1)          print one line every N iterations
    CLIENT_NAME  (default $HOSTNAME)
"""
import os
import socket
import time

HOST = os.environ.get("SERVER_HOST", "kvserver")
PORT = int(os.environ.get("SERVER_PORT", "5050"))
BURN_MS = int(os.environ.get("BURN_MS", "100"))
PAUSE_MS = int(os.environ.get("PAUSE_MS", "200"))
LOG_EVERY = max(1, int(os.environ.get("LOG_EVERY", "1")))
NAME = os.environ.get("CLIENT_NAME") or os.environ.get("HOSTNAME", "loadclient")


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


def one_round(i):
    with socket.create_connection((HOST, PORT), timeout=10) as sock, \
            sock.makefile("r", encoding="utf-8") as rfile:
        def send(line):
            sock.sendall((line + "\n").encode("utf-8"))
            reply = rfile.readline().rstrip("\n")
            if not reply:
                raise ConnectionError("server closed the connection")
            return reply

        hello = send(f"HELLO {NAME}")
        server_id = hello[1:hello.index("]")] if hello.startswith("[") else "?"
        hits = send("INCR hits").rsplit(" ", 1)[-1]
        send(f"SET last:{NAME} {i}")
        burned = send(f"BURN {BURN_MS}")
        send("QUIT")
        return server_id, hits, burned


def main():
    log(f"load client {NAME} -> {HOST}:{PORT}, BURN {BURN_MS} ms, pause {PAUSE_MS} ms")
    i = 0
    while True:
        i += 1
        try:
            server_id, hits, burned = one_round(i)
            if i % LOG_EVERY == 0:
                log(f"#{i} served by {server_id}  hits={hits}  {burned.split('] ', 1)[-1]}")
        except OSError as exc:  # server not ready yet, Pod restarting, etc.
            log(f"#{i} error: {exc}")
            time.sleep(1)
        time.sleep(PAUSE_MS / 1000.0)


if __name__ == "__main__":
    main()
