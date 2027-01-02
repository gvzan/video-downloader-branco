"""Brave Native Messaging relay. Only local framed JSON; no credential files or logs."""
from __future__ import annotations
import json
import os
import socket
import sys
import threading
from brave_bridge import BridgeError, descriptor_path, encode_frame, read_frame, _close_socket


def main():
    if sys.platform.startswith("win"):
        import msvcrt
        msvcrt.setmode(0, os.O_BINARY)
        msvcrt.setmode(1, os.O_BINARY)
    stop = threading.Event()
    lock = threading.Lock()
    output_lock = threading.Lock()
    current = None

    def output(message):
        data = memoryview(encode_frame(message))
        with output_lock:
            while data:
                count = os.write(1, data)
                if count <= 0:
                    raise EOFError()
                data = data[count:]

    def browser_reader():
        nonlocal current
        try:
            while not stop.is_set():
                message = read_frame(lambda n: os.read(0, n))
                if message.get("type") not in ("session_result", "diagnostic_result"):
                    continue
                with lock:
                    sock = current
                if sock is not None:
                    try:
                        sock.sendall(encode_frame(message))
                    except OSError:
                        _close_socket(sock)
        except (OSError, EOFError, BridgeError):
            pass
        finally:
            stop.set()
            with lock:
                _close_socket(current)

    threading.Thread(target=browser_reader, daemon=True).start()
    waiting = False
    while not stop.is_set():
        conn = None
        try:
            data = json.loads(descriptor_path().read_text(encoding="utf-8"))
            port, token = data.get("port"), data.get("token")
            if not isinstance(port, int) or not 1 <= port <= 65535 or not isinstance(token, str) or len(token) != 64:
                raise BridgeError("Conexão local inválida")
            conn = socket.create_connection(("127.0.0.1", port), timeout=3)
            conn.sendall(encode_frame({"type": "hello", "token": token}))
            if read_frame(conn.recv).get("type") != "hello_ok":
                raise BridgeError("Conexão local inválida")
            conn.settimeout(None)
            with lock:
                current = conn
            output({"type": "bridge_status", "status": "connected"})
            waiting = False
            while not stop.is_set():
                request = read_frame(conn.recv)
                if request.get("type") in ("session_request", "diagnostic_request"):
                    output(request)
        except (OSError, EOFError, BridgeError, ValueError, AttributeError):
            if not waiting and not stop.is_set():
                try:
                    output({"type": "bridge_status", "status": "waiting"})
                    waiting = True
                except (OSError, EOFError, BridgeError):
                    stop.set()
        finally:
            with lock:
                if current is conn:
                    current = None
            _close_socket(conn)
        stop.wait(1)


if __name__ == "__main__":
    main()
