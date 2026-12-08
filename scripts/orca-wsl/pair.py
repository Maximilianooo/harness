#!/usr/bin/env python3
"""Install client launchers and start a paired isolated native Orca dispatch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from offline import offline_command
from settings import ROLES, Settings

def setup(settings):
    bin_dir = settings.state/"bin"
    bin_dir.mkdir(mode=0o700, exist_ok=True)
    for role, name in ROLES.items():
        client = settings.roles[role]["client"]
        settings.path(client["binary"]).resolve(strict=True)
        launcher = bin_dir/name
        command = shlex.join([sys.executable, "-I", str(ROOT/"client.py"), role])
        launcher.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
        launcher.chmod(0o700)
    print(bin_dir)

def preflight(settings):
    import bridge
    for role in ROLES:
        bridge.verified_inputs(role)
        bridge.verify_base(role)
        if bridge.git(role, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError(f"{role}: BASE workspace is dirty")
        bridge.base_entries(role, pin_modes=True)
        bridge.candidate_snapshot(role)
        peer = next(name for name in ROLES if name != role)
        check = """import os, socket, sys
from pathlib import Path
assert {l.split(':',1)[0].strip() for l in open('/proc/net/dev').readlines()[2:]} == {'lo'}
assert not any(Path(p).exists() for p in (sys.argv[1], sys.argv[2], '/profile', '/channel', '/role-channel'))
assert os.access('/evidence', os.W_OK)
assert not os.access('/work', os.W_OK)
assert not any(k.lower().endswith('_proxy') for k in os.environ)
with socket.socket() as sock:
    sock.settimeout(1)
    assert sock.connect_ex(('1.1.1.1',443)) != 0
"""
        subprocess.run(offline_command(settings,role,["python","-I","-B","-c",check,str(settings.workspace(peer)),
                                                  str(settings.evidence(peer))],evidence=True),check=True)
        print(f"{role}: BASE, card, contract and offline boundary verified")

def start(settings, run):
    import bridge
    preflight(settings)
    channels = {}
    for role in ROLES:
        state = settings.role_state(role)
        state.mkdir(mode=0o700, exist_ok=True)
        if (state/"active-channel").exists():
            raise ValueError(f"{role}: existing launch reservation")
        channel = Path(tempfile.mkdtemp(prefix="mcp-",dir=state))
        if len(bytes(channel/"role.sock")) >= 104:
            raise ValueError("state path is too long for a Unix socket")
        (channel/"role").write_text(role+"\n")
        channels[role] = channel
    dispatches = {}
    bindings = {}

    def launch(role):
        channel = channels[role]
        card = settings.path(settings.roles[role]["card"])
        response = bridge.orca("worker-start","--run",run,"--worktree",f"path:{settings.workspace(role)}",
                               "--agent",ROLES[role],"--task-title",settings.roles[role]["title"],
                               "--spec-file",str(card),"--keep-open","--timeout-ms","30000")
        (channel/"start.json").write_text(json.dumps(response,indent=2)+"\n")
        dispatches[role] = response["dispatchId"]
        if response["state"]!="ready" or response["launch"]["effective"]["agent"]!=ROLES[role]:
            raise ValueError(f"{role}: worker was not ready in the requested client")
        terminal, = [e["id"] for e in response["effects"] if e["kind"]=="terminal" and e.get("role")=="agent"]
        binding=dict(run=response["runId"],task=response["taskId"],dispatch=response["dispatchId"],terminal=terminal)
        if binding["run"]!=run:
            raise ValueError("worker started in a different run")
        bridge.bind(role,binding)
        return binding

    try:
        for role,channel in channels.items():
            with (settings.role_state(role)/"active-channel").open("x") as pointer:
                pointer.write(str(channel)+"\n")
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs={role:pool.submit(launch,role) for role in ROLES}
            bindings={role:job.result() for role,job in jobs.items()}
        for role,channel in channels.items():
            bridge.atomic(channel/"binding.json",(json.dumps(bindings[role])+"\n").encode())
            bridge.atomic(channel/"token",(secrets.token_hex(32)+"\n").encode())
    except BaseException:
        for dispatch in dispatches.values():
            try:
                bridge.orca("worker-stop","--dispatch",dispatch)
            except (OSError,ValueError,subprocess.SubprocessError) as error:
                print(f"Could not stop {dispatch}: {error}",file=sys.stderr)
        print("Launch failed. Reservations retained for reconciliation with Orca.",file=sys.stderr)
        raise
    print(json.dumps(bindings,indent=2))

def release(settings):
    import bridge
    for role in ROLES:
        pointer=settings.role_state(role)/"active-channel"
        channel=Path(pointer.read_text().strip())
        binding=json.loads((channel/"binding.json").read_text())
        d=bridge.orca("dispatch-show","--task",binding["task"])["dispatch"]
        if d["id"]!=binding["dispatch"] or d["status"] in {"dispatched","queued","running"}:
            raise ValueError(f"{role}: exact dispatch must be settled before release")
        bridge.orca("worker-release","--dispatch",binding["dispatch"])
        (channel/"token").unlink(missing_ok=True)
        pointer.unlink()
        print(f"{role}: terminal released and channel revoked")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("setup","preflight","start","release"))
    parser.add_argument("--run")
    args=parser.parse_args()
    settings=Settings()
    if args.action=="start":
        if not args.run:
            parser.error("start requires --run")
        start(settings,args.run)
    else:
        {"setup":setup,"preflight":preflight,"release":release}[args.action](settings)

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        print(str(error),file=sys.stderr)
        sys.exit(1)
