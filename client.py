#!/usr/bin/env python3
"""Key-value store TCP client (ENPM631 Week 12).

Headless:     python3 client.py <host> <port> <username> "SET color blue" "GET color"
              (one TCP connection; sends each command, prints each reply, prints
               which server-id answered, then exits; no keyboard input)
Interactive:  python3 client.py <host> <port> <username>

Every server reply starts with "[<server-id>]".
"""
import socket
import sys


def send(sock, rfile, line):
    sock.sendall((line + "\n").encode("utf-8"))
    reply = rfile.readline()
    if not reply:
        raise ConnectionError("server closed the connection")
    return reply.rstrip("\n")


def server_id(reply):
    return reply[1:reply.index("]")] if reply.startswith("[") and "]" in reply else "?"


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(2)
    host, port, name = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    commands = sys.argv[4:]

    try:
        sock = socket.create_connection((host, port), timeout=10)
    except OSError as exc:
        print(f"cannot connect to {host}:{port}: {exc}")
        sys.exit(1)

    with sock, sock.makefile("r", encoding="utf-8") as rfile:
        hello = send(sock, rfile, f"HELLO {name}")
        print(hello)

        if commands:  # headless mode
            for cmd in commands:
                print(f"> {cmd}")
                print(send(sock, rfile, cmd))
            send(sock, rfile, "QUIT")
            print(f"server-id: {server_id(hello)}")
            return

        sock.settimeout(None)  # interactive mode
        print("Commands: SET <key> <value> | GET <key> | DEL <key> | KEYS | QUIT")
        try:
            while True:
                line = input(f"{name}> ").strip()
                if not line:
                    continue
                reply = send(sock, rfile, line)
                print(reply)
                if reply.endswith(" BYE"):
                    break
        except (EOFError, KeyboardInterrupt):
            send(sock, rfile, "QUIT")
            print()


if __name__ == "__main__":
    main()
