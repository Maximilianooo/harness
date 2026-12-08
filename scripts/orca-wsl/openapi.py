#!/usr/bin/env python3
"""Compare frozen BASE and candidate OpenAPI exports using one offline Python."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from candidate import read_file
from offline import offline_python
from settings import ROLES, Settings, overlaps, relative_path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def regular(root, name):
    item = read_file(root, relative_path(name))
    if item is None:
        raise ValueError(f"{name}: required file missing")
    return item[0]


def run(command, log):
    completed = subprocess.run(command, capture_output=True, timeout=120)
    log.write_bytes(completed.stdout + completed.stderr)
    return completed


def comparison(settings, base, candidate, directory, lock, expected_lock_hash):
    snapshot = "contracts/openapi/ocr-service.openapi.json"
    if overlaps(base, candidate) or any(
        overlaps(repo, settings.workspace(role)) for repo in (base, candidate) for role in ROLES
    ) or any(
        overlaps(directory, path)
        for path in (base, candidate, settings.state,
                     *(settings.workspace(role) for role in ROLES),
                     *(settings.evidence(role) for role in ROLES),
                     *(settings.path(settings.roles[role]["client"]["profile"]) for role in ROLES))
    ):
        raise ValueError("gate inputs and evidence must be separate from role state")
    if sha(lock.read_bytes()) != expected_lock_hash:
        raise ValueError("offline dependency lock SHA-256 mismatch")
    for repo in (base, candidate):
        def git(*args):
            return subprocess.check_output(
                offline_python(settings) + ["--ro-bind", str(repo), "/work", "--chdir", "/work",
                                            "--", "git", *args], text=True)
        if git("rev-parse", "HEAD").strip() != settings.base:
            raise ValueError("joint inputs do not share the approved BASE")
        if git("diff", "--cached", "--name-only", settings.base):
            raise ValueError("joint input index differs from BASE")
        if repo == base and git("status", "--porcelain", "--untracked-files=all"):
            raise ValueError("BASE worktree is dirty")
        regular(repo, "scripts/export_openapi.py")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.stat().st_mode & 0o077:
        raise ValueError("gate evidence directory must be private")
    output = Path(tempfile.mkdtemp(prefix="openapi-", dir=directory))
    snapshot_equal = regular(base, snapshot) == regular(candidate, snapshot)
    common = offline_python(settings) + ["--ro-bind", str(base), "/base",
                                         "--ro-bind", str(candidate), "/candidate"]
    version = run(common + ["--", "/venv/bin/python", "-V"], output/"python-version.txt")
    if version.returncode:
        raise ValueError("offline Python version check failed")
    results = {}
    exports = {}
    for side in ("base", "candidate"):
        evidence = output/side
        evidence.mkdir(mode=0o700)
        sandbox = common + ["--bind", str(evidence), "/evidence", "--chdir", "/" + side,
                            "--", "/venv/bin/python", "-B", "scripts/export_openapi.py"]
        check = run(sandbox + ["--check"], output/f"{side}-check.log")
        export = run(sandbox + ["--output", "/evidence/openapi.json"], output/f"{side}-export.log")
        expected_stale = f"OpenAPI snapshot is stale: /{side}/{snapshot}".encode()
        # Permit a relative diagnostic from exporters using a relative default.
        stale = check.returncode == 1 and check.stderr.strip() in {
            expected_stale, f"OpenAPI snapshot is stale: {snapshot}".encode()
        } and not check.stdout.strip()
        results[side] = {"check_exit": check.returncode, "export_exit": export.returncode,
                         "check_kind": "pass" if check.returncode == 0 else "stale" if stale else "error"}
        if export.returncode == 0:
            try:
                content = regular(evidence, "openapi.json")
                if not isinstance(json.loads(content), dict):
                    raise ValueError("OpenAPI export is not a JSON object")
                exports[side] = content
            except (OSError, ValueError):
                results[side]["invalid_export"] = True
            else:
                results[side]["export_sha256"] = sha(content)
    exports_equal = len(exports) == 2 and exports["base"] == exports["candidate"]
    base_check, candidate_check = (results[side] for side in ("base", "candidate"))
    checks_match = base_check["check_kind"] == candidate_check["check_kind"] and base_check["check_kind"] != "error"
    report = dict(base=settings.base, dependency_lock_sha256=expected_lock_hash,
                  checked_in_snapshots_equal=snapshot_equal, fresh_exports_equal=exports_equal,
                  checks_match=checks_match, results=results,
                  passed=snapshot_equal and exports_equal and checks_match)
    (output/"result.json").write_text(json.dumps(report, indent=2) + "\n")
    return output/"result.json", report["passed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "candidate", "evidence", "lock"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--lock-sha256", required=True)
    args = parser.parse_args()
    path, passed = comparison(Settings(), args.base.resolve(strict=True),
                              args.candidate.resolve(strict=True), args.evidence.resolve(),
                              args.lock.resolve(strict=True), args.lock_sha256)
    print(path)
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(64)
