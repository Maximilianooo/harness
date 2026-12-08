#!/usr/bin/env python3
"""Role-bound host-side Unix socket for the offline command bridge."""
import argparse
import hmac
import json
import os
from pathlib import Path
import socketserver
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
LIMIT = 540000
ACTIONS = {"brief", "contract", "read-base", "edit", "baseline", "diff-check",
           "focused", "smoke", "report", "deliver"}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("implementation", "test"))
    parser.add_argument("binding", type=Path)
    parser.add_argument("socket", type=Path)
    parser.add_argument("token_file", type=Path)
    args = parser.parse_args()
    binding = json.loads(args.binding.read_bytes())
    token = args.token_file.read_text().strip()
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        raise SystemExit("invalid channel token")
    if args.token_file.stat().st_mode & 0o077:
        raise SystemExit("channel token must be private")

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(4)
            try:
                line = self.rfile.readline(LIMIT + 1)
                if len(line) > LIMIT:
                    raise ValueError("request too large")
                request = json.loads(line)
                offered = request.get("token")
                if not isinstance(offered, str) or not hmac.compare_digest(offered, token):
                    raise ValueError("authentication failed")
                if request.get("dispatch") != binding["dispatch"]:
                    raise ValueError("dispatch mismatch")
                action = request.get("action")
                if action not in ACTIONS:
                    raise ValueError("action not available")
                call = [sys.executable, str(ROOT/"bridge.py"), args.role, action,
                        "--binding", str(args.binding)]
                if action == "read-base" or (action == "edit" and "path" in request):
                    path = request.get("path")
                    if not isinstance(path, str) or not path or len(path) > 400:
                        raise ValueError("invalid input path")
                    call += ["--path=" + path]
                content = request.get("content", "") if action == "edit" else ""
                if not isinstance(content, str) or len(content.encode()) > 262144:
                    raise ValueError("invalid input")
                completed = subprocess.run(call, input=content.encode(), capture_output=True, timeout=145)
                reply = {"ok": completed.returncode == 0, "exit": completed.returncode,
                         "stdout": completed.stdout.decode(errors="replace"),
                         "stderr": completed.stderr.decode(errors="replace")}
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
                reply = {"ok": False, "error": str(error)}
            self.wfile.write(json.dumps(reply).encode() + b"\n")

    os.umask(0o077)
    with socketserver.UnixStreamServer(str(args.socket), Handler) as server:
        args.socket.chmod(0o600)
        server.serve_forever()

if __name__ == "__main__":
    main()
