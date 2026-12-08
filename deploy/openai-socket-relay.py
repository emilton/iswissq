#!/usr/bin/env python3
"""Fixed-destination byte relay; TLS and credentials stay inside the studio."""
import ipaddress
import os
import selectors
import socket
import socketserver
import threading
from pathlib import Path

slots = threading.BoundedSemaphore(4)


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        if not slots.acquire(blocking=False):
            return
        try:
            addresses = socket.getaddrinfo("api.openai.com", 443, type=socket.SOCK_STREAM)
            upstream = None
            for family, kind, protocol, _, address in addresses:
                if not ipaddress.ip_address(address[0]).is_global:
                    continue
                candidate = socket.socket(family, kind, protocol)
                candidate.settimeout(20)
                try:
                    candidate.connect(address)
                    upstream = candidate
                    break
                except OSError:
                    candidate.close()
            if upstream is None:
                return
            with upstream, selectors.DefaultSelector() as selector:
                upstream.settimeout(660)
                self.request.settimeout(660)
                selector.register(upstream, selectors.EVENT_READ, self.request)
                selector.register(self.request, selectors.EVENT_READ, upstream)
                transferred = 0
                while events := selector.select(timeout=660):
                    for key, _ in events:
                        data = key.fileobj.recv(65536)
                        if not data:
                            return
                        transferred += len(data)
                        if transferred > 192 * 1024 * 1024:
                            return
                        key.data.sendall(data)
        except (OSError, TimeoutError):
            pass
        finally:
            slots.release()


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    target = Path(os.environ["RUNTIME_DIRECTORY"]) / "openai.sock"
    target.unlink(missing_ok=True)
    with Server(str(target), Relay) as server:
        target.chmod(0o600)
        server.serve_forever()
