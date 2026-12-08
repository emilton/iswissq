#!/usr/bin/env python3
"""Run either listener with only its artwork files and Unix sockets visible."""
import argparse
import os
from pathlib import Path


def command(prefix, mode, runtime):
    prefix = Path(prefix)
    source = prefix / "current"
    args = ["/usr/bin/bwrap", "--unshare-all", "--uid", "0", "--gid", "0",
            "--die-with-parent", "--new-session", "--cap-drop", "ALL"]
    if mode != "downloads":
        # This capability exists only in the new user/network namespaces.
        args += ["--cap-add", "CAP_NET_BIND_SERVICE"]
    for path in ["/usr", "/lib", "/lib64"]:
        if Path(path).exists():
            args += ["--ro-bind", path, path]
    args += ["--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
             "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
             "--dir", "/home/studio", "--ro-bind", str(source), str(source),
             "--ro-bind", str(prefix / ".venv"), str(prefix / ".venv"),
             "--bind", str(prefix / "data"), str(prefix / "data"),
             "--ro-bind" if mode == "downloads" else "--bind",
             str(prefix / "print-folder"), str(prefix / "print-folder"),
             "--bind", str(runtime), "/run/studio"]
    for path in ["/etc/ssl/certs", "/etc/localtime"]:
        if Path(path).exists():
            args += ["--ro-bind", path, path]
    if mode != "downloads":
        args += ["--ro-bind", str(prefix / "sandbox-hosts"), "/etc/hosts",
                 "--ro-bind", str(prefix / "sandbox-nsswitch"), "/etc/nsswitch.conf",
                 "--ro-bind", os.environ["ISWISSQ_EGRESS_RUNTIME"], "/run/egress"]
    args += ["--chdir", str(source), str(prefix / ".venv/bin/python"),
             str(source / "deploy/studio-sandbox-inner.py"), "--mode", mode]
    return args


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["studio", "downloads", "probe"], required=True)
    options = parser.parse_args()
    prefix = Path.home() / ".local/share/iswissq"
    # Forward only the existing app configuration; no desktop/SSH credentials.
    env = {k: v for k, v in os.environ.items() if k.startswith("ISWISSQ_") or k in {
        "OPENAI_API_KEY", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"}}
    env.update(PATH="/usr/bin:/bin", HOME="/home/studio", PYTHONUNBUFFERED="1",
               PYTHONDONTWRITEBYTECODE="1")
    if options.mode == "downloads":
        for key in ["OPENAI_API_KEY", "ISWISSQ_PASSWORD_HASH", "ISWISSQ_LOCAL_AI_TOKEN", "ISWISSQ_LOCAL_AI_URL"]:
            env.pop(key, None)
    elif env.get("ISWISSQ_LOCAL_AI_URL"):
        raise SystemExit("Public sandbox does not permit a LAN AI worker. No service was started.")
    os.execve("/usr/bin/bwrap", command(prefix, options.mode, os.environ["RUNTIME_DIRECTORY"]), env)
