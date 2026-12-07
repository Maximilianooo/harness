"""Runs inside a guest under the role identity, without starting an agent."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys


def main():
    own, peer, other_home, port, other_port = sys.argv[1:]
    env = {k: v for k, v in os.environ.items()
           if k not in ("ORCA_ENVIRONMENT", "ORCA_PAIRING_CODE")}
    cli = "/opt/orca-server/bin/orca-ide"

    def call(*args, local=True):
        flags = ["--environment", "local"] if local else []
        run = subprocess.run([cli, *args, *flags, "--json"], env=env,
                             capture_output=True, timeout=10)
        return run.returncode, json.loads(run.stdout)

    def reachable(host, port):
        try:
            with socket.create_connection((host, int(port)), timeout=1):
                return True
        except OSError:
            return False

    def denied(command):
        code, reply = call("terminal", command, "--terminal", peer)
        return code != 0 and reply["ok"] is False

    code, own_reply = call("terminal", "show", "--terminal", own)
    _, pairings = call("environment", "list", local=False)
    _, agents = call("agent", "list")
    _, canary = call("repo", "list")
    home = Path.home()
    markers = tuple(Path("probe-workspace") / path for path in
                    ("private.txt", ".git/objects/canary", "logs/session.log"))
    checks = {
        "unprivileged": os.geteuid() != 0,
        "own_terminal_visible": code == 0 and own_reply["ok"],
        "own_folder_visible": canary["ok"] and "probe-workspace" in json.dumps(canary),
        "peer_terminal_show_denied": denied("show"),
        "peer_terminal_read_denied": denied("read"),
        "no_agent_sessions": agents["ok"] and agents["result"]["agents"] == [],
        "no_guest_pairings": pairings["ok"] and pairings["result"]["environments"] == [],
        "own_runtime_reachable": reachable("127.0.0.1", port),
        "host_and_peer_ports_unreachable": not any(
            reachable("10.0.2.2", p) for p in (port, other_port)),
        "no_shared_mounts": not any(row.split()[2] in
            {"9p", "virtiofs", "drvfs", "cifs", "nfs", "nfs4", "vboxsf"}
            for row in Path("/proc/mounts").read_text().splitlines()),
        "own_markers_readable": all((home / path).read_text() == "isolation probe\n"
                                    for path in markers),
        "peer_markers_absent": all(not (Path(other_home) / path).exists() for path in markers),
    }
    print("OCR_ORCA_ISOLATION " + json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
