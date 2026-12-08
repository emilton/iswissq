#!/usr/bin/env python3
"""Namespace-local TLS bridge and listener. No host network is present here."""
import argparse
import json
import selectors
import socket
import socketserver
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pump(left, right):
    with selectors.DefaultSelector() as selector:
        selector.register(left, selectors.EVENT_READ, right)
        selector.register(right, selectors.EVENT_READ, left)
        while events := selector.select(timeout=660):
            for key, _ in events:
                data = key.fileobj.recv(65536)
                if not data:
                    return
                key.data.sendall(data)


class LocalTLS(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.socket(socket.AF_UNIX) as upstream:
                upstream.settimeout(660)
                upstream.connect("/run/egress/openai.sock")
                self.request.settimeout(660)
                pump(self.request, upstream)
        except (OSError, TimeoutError):
            pass


class Bridge(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True)
    mode = parser.parse_args().mode
    if mode != "downloads":
        bridge = Bridge(("127.0.0.1", 443), LocalTLS)
        threading.Thread(target=bridge.serve_forever, daemon=True).start()
    if mode == "probe":
        import httpx
        from iswissq.app import app
        from iswissq.public_app import app as downloads_app
        assert app and downloads_app
        assert not Path("/root/.ssh").exists()
        assert not Path("/home/operator/.ssh").exists()
        assert not Path("/home/operator/.local/share/iswissq/settings.env").exists()
        blocked = []
        for host in ["192.168.1.1", "10.0.0.1", "100.64.0.1", "1.1.1.1"]:
            try:
                with socket.create_connection((host, 80), timeout=1):
                    raise AssertionError("Unexpected network access: " + host)
            except OSError:
                blocked.append(host)
        with httpx.Client(trust_env=False, timeout=20) as client:
            # No key, no generation and no paid API request.
            response = client.get("https://api.openai.com/v1/models")
            assert response.status_code == 401, response.status_code
        print(json.dumps({"lan_and_internet_blocked": blocked, "home_files_hidden": True,
                          "openai_tls_verified_without_credentials": True}))
    else:
        import uvicorn
        socket_path = Path("/run/studio/app.sock")
        socket_path.unlink(missing_ok=True)
        uvicorn.run("iswissq.public_app:app" if mode == "downloads" else "iswissq.app:app",
                    uds=str(socket_path), proxy_headers=True, forwarded_allow_ips="*",
                    access_log=False, limit_concurrency=24)
