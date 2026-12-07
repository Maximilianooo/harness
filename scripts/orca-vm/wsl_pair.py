"""Provision and verify two independent, headless Orca guests in WSL2."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verified_file(path, digest):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    require(actual == digest, f"checksum mismatch: {path}")
    return path.resolve()


def seed(directory, guest, port, mac, bundle):
    stage = directory / "seed"
    stage.mkdir()
    subprocess.run(["cp", "--reflink=auto", bundle, stage / "orca-server.tar.gz"], check=True)
    home = f"/home/{guest}"
    unit = f"""[Unit]
After=network-online.target
Wants=network-online.target
[Service]
User={guest}
WorkingDirectory={home}
Environment=ORCA_SERVE_RUNTIME=orcad
ExecStart=/opt/orca-server/bin/orca-ide serve --bind 0.0.0.0 --port {port} --pairing-address 127.0.0.1 --refuse-public
Restart=on-failure
UMask=0077
StandardOutput=append:{home}/orca-server.log
StandardError=inherit
[Install]
WantedBy=multi-user.target
"""
    marker = ["install", "-D", "-o", guest, "-g", guest, "/opt/isolation-marker"]
    config = dict(
        hostname=guest, ssh_pwauth=False, disable_root=True,
        users=[dict(name=guest, shell="/bin/bash", lock_passwd=True)],
        write_files=[
            dict(path="/etc/systemd/system/ocr-orca.service", content=unit, permissions="0644"),
            dict(path="/opt/orca-isolation-probe.py", permissions="0644",
                 encoding="b64", content=base64.b64encode(
                     Path(__file__).with_name("wsl_pair_probe.py").read_bytes()).decode()),
            dict(path="/opt/isolation-marker", content="isolation probe\n"),
        ],
        runcmd=[
            ["mkdir", "-p", "/mnt/orca-seed", "/opt/orca-server"],
            ["mount", "-o", "ro", "/dev/disk/by-label/cidata", "/mnt/orca-seed"],
            ["tar", "-xzf", "/mnt/orca-seed/orca-server.tar.gz",
             "-C", "/opt/orca-server", "--strip-components=1"],
            ["umount", "/mnt/orca-seed"],
            *[marker + [f"{home}/probe-workspace/{name}"] for name in
              ("private.txt", ".git/objects/canary", "logs/session.log")],
            ["chown", "-R", f"{guest}:{guest}", f"{home}/probe-workspace"],
            ["systemctl", "daemon-reload"],
            ["systemctl", "enable", "--now", "ocr-orca.service"],
            ["sh", "-c", f"for i in $(seq 1 30); do grep -m1 'orca://pair?' "
             f"{home}/orca-server.log && exit 0; sleep 1; done; exit 1"],
        ],
    )
    (stage / "user-data").write_text("#cloud-config\n" + json.dumps(config), encoding="utf-8")
    (stage / "meta-data").write_text(
        f"instance-id: {guest}-fresh\nlocal-hostname: {guest}\n", encoding="utf-8")
    (stage / "network-config").write_text(
        f"version: 2\nethernets:\n  mgmt:\n    match:\n      macaddress: '{mac}'\n"
        "    dhcp4: true\n    dhcp6: false\n", encoding="utf-8")
    subprocess.run(["genisoimage", "-quiet", "-output", directory / "seed.iso",
                    "-volid", "cidata", "-joliet", "-rock", stage], check=True)


def qmp(directory, command):
    with socket.socket(socket.AF_UNIX) as channel:
        channel.settimeout(4)
        channel.connect(str(directory / "qmp.sock"))
        with channel.makefile("rwb") as stream:
            json.loads(stream.readline())
            for name in ("qmp_capabilities", command):
                stream.write(json.dumps({"execute": name}).encode() + b"\n")
                stream.flush()
                while True:
                    reply = json.loads(stream.readline())
                    if "event" not in reply:
                        require("return" in reply, f"QMP refused {name}")
                        break
    return reply["return"]


def create(root, guests, args):
    require(os.geteuid() != 0 and os.access("/dev/kvm", os.R_OK | os.W_OK),
            "run as an unprivileged WSL user with access to /dev/kvm")
    image = verified_file(args.image, args.image_sha256)
    bundle = verified_file(args.bundle, args.bundle_sha256)
    root.mkdir(mode=0o700)
    (root / "profile.json").write_text(json.dumps({
        "guests": guests, "image_sha256": args.image_sha256, "bundle_sha256": args.bundle_sha256
    }, indent=2) + "\n", encoding="utf-8")
    started = []
    try:
        for index, (guest, port) in enumerate(guests, 1):
            directory = root / guest
            directory.mkdir(mode=0o700)
            mac = f"52:54:00:67:68:{index:02x}"
            disk = directory / "system.qcow2"
            subprocess.run(["qemu-img", "convert", "-f", "qcow2", "-O", "qcow2", image, disk], check=True)
            subprocess.run(["qemu-img", "resize", disk, "16G"], check=True)
            seed(directory, guest, port, mac, bundle)
            subprocess.run([
                "qemu-system-x86_64", "-name", guest, "-accel", "kvm", "-cpu", "host",
                "-smp", "2", "-m", "2048", "-display", "none", "-monitor", "none",
                "-nic", f"user,restrict=on,ipv6=off,model=virtio-net-pci,mac={mac},"
                f"hostfwd=tcp:127.0.0.1:{port}-:{port}",
                "-drive", f"file={disk},if=virtio,format=qcow2",
                "-drive", f"file={directory / 'seed.iso'},if=virtio,format=raw,readonly=on",
                "-serial", f"file:{directory / 'serial.log'}",
                "-qmp", f"unix:{directory / 'qmp.sock'},server=on,wait=off",
                "-pidfile", str(directory / "qemu.pid"), "-daemonize",
            ], check=True)
            started.append(directory)
    except (OSError, ValueError, subprocess.SubprocessError):
        for directory in started:
            qmp(directory, "system_powerdown")
        raise


def orca(cli, *args, environment=None):
    flags = ["--environment", environment] if environment else []
    try:
        result = subprocess.run([cli, *args, *flags, "--json"], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise ValueError(f"Orca {' '.join(args[:2])} timed out") from None
    try:
        reply = json.loads(result.stdout)
    except ValueError:
        reply = {}
    error = reply.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    require(result.returncode == 0 and reply.get("ok") is True,
            f"Orca {' '.join(args[:2])} failed: {code or result.returncode}")
    return reply


def wait_for(read, reason, seconds=250):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = read()
        if result is not None:
            return result
        time.sleep(2)
    raise ValueError(reason)


def check_pair(root, guests, cli, connect):
    terminals = {}
    runtimes = {}
    evidence_path = root / "isolation.json"
    expected = {} if connect else {row["guest"]: row["runtime"]
                                   for row in json.loads(evidence_path.read_text())}
    try:
        for guest, _ in guests:
            directory = root / guest
            require(qmp(directory, "query-status")["running"]
                    and qmp(directory, "query-kvm")["enabled"], f"{guest} is not running under KVM")
            folder = f"/home/{guest}/probe-workspace"
            if connect:
                def pairing():
                    match = re.search(r"orca://pair\?[^\s\x1b]+",
                                      (directory / "serial.log").read_text(errors="replace"))
                    return match.group() if match else None
                code = wait_for(pairing, f"{guest}: Orca did not report a pairing link; inspect serial.log locally")
                orca(cli, "environment", "add", "--name", guest, "--pairing-code", code)
                orca(cli, "repo", "add", "--path", folder, "--kind", "folder", environment=guest)
            runtimes[guest] = orca(cli, "status", environment=guest)["_meta"]["runtimeId"]
            require(connect or runtimes[guest] == expected.get(guest), f"{guest}: Orca runtime changed")
            result = orca(cli, "terminal", "create", "--worktree", "path:" + folder,
                          "--title", "VM isolation probe", environment=guest)
            terminals[guest] = result["result"]["terminal"]["handle"]
        require(len(set(runtimes.values())) == 2, "expected two distinct Orca runtimes")
        evidence = []
        for (guest, port), (peer, peer_port) in (guests, guests[::-1]):
            handle = terminals[guest]
            command = (f"python3 /opt/orca-isolation-probe.py {handle} {terminals[peer]} "
                       f"/home/{peer} {port} {peer_port}")
            orca(cli, "terminal", "send", "--terminal", handle, "--text", command,
                 "--enter", environment=guest)
            def report():
                result = orca(cli, "terminal", "read", "--terminal", handle, environment=guest)
                lines = result["result"]["terminal"]["tail"]
                marker = "OCR_ORCA_ISOLATION "
                return next((json.loads(line[len(marker):]) for line in reversed(lines)
                             if line.startswith(marker)), None)
            checks = wait_for(report, f"{guest}: probe produced no report", seconds=45)
            evidence.append(dict(guest=guest, runtime=runtimes[guest], checks=checks))
        evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        require(all(row["checks"] and all(row["checks"].values()) for row in evidence),
                "isolation probe failed; inspect isolation.json")
    finally:
        for guest, handle in terminals.items():
            orca(cli, "terminal", "close", "--terminal", handle, environment=guest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    provision = commands.add_parser("create")
    provision.add_argument("--name", required=True)
    provision.add_argument("--port", type=int, required=True)
    provision.add_argument("--image", type=Path, required=True)
    provision.add_argument("--bundle", type=Path, required=True)
    provision.add_argument("--image-sha256", required=True)
    provision.add_argument("--bundle-sha256", required=True)
    commands.add_parser("connect-check").add_argument("--orca", required=True)
    commands.add_parser("check").add_argument("--orca", required=True)
    commands.add_parser("stop")
    args = parser.parse_args()
    os.umask(0o077)
    root = args.root.resolve()
    try:
        require(not root.is_relative_to(Path("/mnt")) and "," not in str(root),
                "use a directory on the WSL Linux filesystem")
        if args.action == "create":
            require(re.fullmatch(r"[a-z][a-z0-9-]{0,20}", args.name)
                    and 1024 <= args.port < 65535, "invalid profile name or port")
            create(root, [(args.name + "-writer", args.port),
                          (args.name + "-tester", args.port + 1)], args)
            print(root / "profile.json")
        else:
            guests = json.loads((root / "profile.json").read_text())["guests"]
            require(len(guests) == 2 and all(re.fullmatch(r"[a-z][a-z0-9-]{0,30}", guest)
                    and type(port) is int and 1024 <= port <= 65535 for guest, port in guests),
                    "invalid profile")
            if args.action == "stop":
                for guest, _ in guests:
                    directory = root / guest
                    if (directory / "qmp.sock").is_socket():
                        qmp(directory, "system_powerdown")
            else:
                check_pair(root, guests, args.orca, connect=args.action == "connect-check")
                print(root / "isolation.json")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"VM profile: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
