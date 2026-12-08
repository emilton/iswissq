#!/usr/bin/env python3
"""Install an isolated native service without changing other home-server services."""
from __future__ import annotations

import argparse
import datetime
import json
import getpass
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import venv
from pathlib import Path


def run(*command):
    subprocess.run(command, check=True)


def install(prefix, source, bind, port, set_password=False):
    password = getpass.getpass("Site password: ") if set_password else None
    if password is not None and not 8 <= len(password) <= 256:
        raise SystemExit("Use a password between 8 and 256 characters.")
    if sys.version_info < (3, 12):
        raise SystemExit("Use Python 3.12 or newer.")
    prefix.mkdir(parents=True, exist_ok=True)
    prefix.chmod(0o700)
    release_id = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    release = prefix / "releases" / release_id
    release.mkdir(parents=True)
    for name in ["iswissq", "web", "deploy", "scripts", "requirements.lock", "requirements.txt", "README.md"]:
        item = source / name
        if item.is_dir():
            shutil.copytree(item, release / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copyfile(item, release / name)
    environment = prefix / ".venv"
    if not (environment / "bin/python").exists():
        venv.EnvBuilder(with_pip=False).create(environment)
    python = str(environment / "bin/python")
    if subprocess.run([python, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        bootstrap = prefix / ".pip-bootstrap.pyz"
        with urllib.request.urlopen("https://bootstrap.pypa.io/pip/pip.pyz", timeout=60) as response:
            data = response.read(20 * 1024 * 1024 + 1)
        if len(data) > 20 * 1024 * 1024:
            raise SystemExit("Unexpected pip bootstrap size")
        bootstrap.write_bytes(data)
        try:
            run(python, str(bootstrap), "install", "pip==26.2.2")
        finally:
            bootstrap.unlink(missing_ok=True)
    run(str(environment / "bin/python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--only-binary=:all:", "--no-compile", "-r", str(release / "requirements.lock"))
    for name in ["data", "print-folder"]:
        (prefix / name).mkdir(exist_ok=True)
        (prefix / name).chmod(0o700)
    config = prefix / "settings.env"
    if not config.exists():
        config.write_text("# Optional rendering connections. Keep this file private.\n# OPENAI_API_KEY=\nISWISSQ_OPENAI_MODEL=gpt-image-2\n# ISWISSQ_LOCAL_AI_URL=http://your-local-worker:7860\n# ISWISSQ_LOCAL_AI_TOKEN=\nISWISSQ_MAX_PIXELS=80000000\nISWISSQ_WORKER_MEMORY_MB=3072\n")
        config.chmod(0o600)
    if password is not None:
        sys.path.insert(0, str(source))
        from iswissq.auth import password_hash
        lines = [line for line in config.read_text().splitlines() if not line.startswith("ISWISSQ_PASSWORD_HASH=")]
        lines.append("ISWISSQ_PASSWORD_HASH=" + password_hash(password))
        config.write_text("\n".join(lines) + "\n")
        password = None
    config.chmod(0o600)
    if not any(line.startswith("ISWISSQ_PASSWORD_HASH=") for line in config.read_text().splitlines()):
        raise SystemExit("Run with --set-password to protect this site before installing.")
    current = prefix / "current"
    previous = current.resolve() if current.is_symlink() else None
    temporary = prefix / ".next"
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(release)
    temporary.replace(current)
    unit = f"""[Unit]
Description=iSwissQ private art and relief preparation
After=network.target

[Service]
Type=simple
WorkingDirectory={current}
Environment=ISWISSQ_DATA={prefix / 'data'}
Environment=ISWISSQ_EXPORTS={prefix / 'print-folder'}
Environment=OPENBLAS_NUM_THREADS=1
Environment=OMP_NUM_THREADS=2
EnvironmentFile=-{config}
ExecStart={environment / 'bin/python'} -m uvicorn iswissq.app:app --host {bind} --port {port}
Restart=on-failure
RestartSec=5
TimeoutStopSec=15
KillMode=control-group
Nice=10
MemoryHigh=2G
MemoryMax=3G
CPUQuota=150%
NoNewPrivileges=yes
UMask=0077

[Install]
WantedBy=default.target
"""
    unit_path = Path.home() / ".config/systemd/user/iswissq.service"
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(unit)
    cleanup_unit = f"""[Unit]
Description=Delete iSwissQ projects older than 30 days

[Service]
Type=oneshot
WorkingDirectory={current}
Environment=ISWISSQ_DATA={prefix / 'data'}
Environment=ISWISSQ_EXPORTS={prefix / 'print-folder'}
ExecStart={environment / 'bin/python'} -m iswissq.cleanup
NoNewPrivileges=yes
UMask=0077
Nice=15
"""
    cleanup_timer = """[Unit]
Description=Daily iSwissQ project cleanup

[Timer]
OnCalendar=*-*-* 03:15:00 UTC
Persistent=true
Unit=iswissq-cleanup.service

[Install]
WantedBy=timers.target
"""
    (unit_path.parent / "iswissq-cleanup.service").write_text(cleanup_unit)
    (unit_path.parent / "iswissq-cleanup.timer").write_text(cleanup_timer)
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--now", "iswissq.service")
    run("systemctl", "--user", "restart", "iswissq.service")
    run("systemctl", "--user", "enable", "--now", "iswissq-cleanup.timer")
    check_host = "127.0.0.1" if bind in {"0.0.0.0", "127.0.0.1"} else bind
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"http://{check_host}:{port}/api/health", timeout=2) as response:
                if response.status == 200 and json.loads(response.read()).get("app") == "iSwissQ":
                    if (unit_path.parent / "iswissq-public.service").exists():
                        run("systemctl", "--user", "restart", "iswissq-public.service")
                    print(f"Installed and healthy: {release}\nPrint folder: {prefix / 'print-folder'}\nBackend: http://{check_host}:{port}")
                    return
        except OSError:
            time.sleep(.5)
    if previous:
        current.unlink()
        current.symlink_to(previous)
        run("systemctl", "--user", "restart", "iswissq.service")
    raise SystemExit("Health check failed. Previous release restored when available; inspect journalctl --user -u iswissq.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", type=Path, default=Path.home() / ".local/share/iswissq")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8793)
    parser.add_argument("--set-password", action="store_true", help="Prompt privately and store a salted password hash")
    args = parser.parse_args()
    install(args.prefix.expanduser().resolve(), Path(__file__).resolve().parents[1], args.bind, args.port, args.set_password)
