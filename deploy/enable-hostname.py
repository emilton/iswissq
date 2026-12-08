#!/usr/bin/env python3
"""One-time administrator step: add an isolated nginx host. No other routes change."""
import os
import shutil
import subprocess
from pathlib import Path

if os.geteuid() != 0:
    raise SystemExit("Run this one-time hostname step with sudo.")
source = Path(__file__).with_name("iswissq.nginx.conf")
target = Path("/etc/nginx/sites-available/iswissq")
link = Path("/etc/nginx/sites-enabled/iswissq")
if target.exists() or link.exists():
    raise SystemExit("An iswissq route already exists. Review it before replacing it.")
shutil.copyfile(source, target)
link.symlink_to(target)
try:
    subprocess.run(["nginx", "-t"], check=True)
    subprocess.run(["systemctl", "reload", "nginx"], check=True)
except BaseException:
    link.unlink(missing_ok=True)
    target.unlink(missing_ok=True)
    raise
print("nginx now serves http://iswissq/ without redirecting its hostname.")
print("Add a DNS rewrite for iswissq to this server's LAN address on both home DNS resolvers.")
