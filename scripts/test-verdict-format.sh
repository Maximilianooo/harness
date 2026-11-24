#!/usr/bin/env bash
set -eu
if command -v py >/dev/null 2>&1; then python=(py -3); else python=(python3); fi
exec "${python[@]}" -B - "$@" <<'PY'
import re
import sys
from pathlib import Path

import yaml

SHA = r"[0-9a-f]{40}"


def validate(report, expected):
    lines = report.splitlines()
    verdicts = [line for line in lines if line.startswith("VERDICT:")]
    if len(verdicts) != 1 or not re.fullmatch(r"VERDICT: (PASS|REWORK|BLOCKED)", verdicts[0]):
        return "VERDICT"
    evidence = re.search(r"^EVIDENCE:[ \t]*\n(?:[ \t]*\n)*- [^\n:]+:[ \t]*\S[^\n]*$", report, re.M)
    if not evidence:
        return "EVIDENCE"

    identities = re.findall(r"^(?:CANDIDATE: |- candidate(?:_sha)?: )([^\n]+)((?:\n [^\n]*)*)", report, re.M)
    if len(identities) != 1:
        return "candidate count"
    value, block = identities[0]
    value = value.removeprefix("`").removesuffix("`")
    if re.fullmatch(SHA, expected):
        if value.removeprefix("sha:") != expected or block:
            return "candidate SHA"
    else:
        if value != "fingerprint" or expected != "CANDIDATE: fingerprint" + block:
            return "candidate fingerprint"
        fields = yaml.safe_load(block)
        if not isinstance(fields, dict) or set(fields) != {"base_sha", "head_sha", "status", "diff_hash", "untracked"}:
            return "fingerprint fields"
        if not all(re.fullmatch(SHA, str(fields[key])) for key in ("base_sha", "head_sha", "diff_hash")):
            return "fingerprint hash"
        if fields["status"] is not None and not isinstance(fields["status"], str):
            return "fingerprint status"
        entries = fields["untracked"]
        if entries is not None and (not isinstance(entries, list) or not all(
            isinstance(entry, dict) and len(entry) == 1 and re.fullmatch(SHA, str(next(iter(entry.values()))))
            for entry in entries
        )):
            return "fingerprint manifest"


def case(name, expected, actual):
    if actual != expected:
        sys.exit(f"FAIL {name}: expected {expected!r}, got {actual!r}")
    print(f"PASS {name}")


if len(sys.argv) == 3:
    path, identity = sys.argv[1:]
    try:
        expected = identity if re.fullmatch(SHA, identity) else Path(identity).read_text(encoding="utf-8").rstrip("\n")
        case(path, None, validate(Path(path).read_text(encoding="utf-8"), expected))
    except (OSError, ValueError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL {path}: {exc}")
elif len(sys.argv) == 1:
    sha = "a" * 40
    body = "\nVERDICT: PASS\nEVIDENCE:\n- AC1: observed exit 0\n"
    report = "CANDIDATE: sha:" + sha + body
    for verdict in ("PASS", "REWORK", "BLOCKED"):
        case("accept-" + verdict, None, validate(report.replace("PASS", verdict), sha))
    case("invalid-verdict", "VERDICT", validate(report.replace("PASS", "OK"), sha))
    case("empty-evidence", "EVIDENCE", validate(report.split("- AC1")[0], sha))
    case("stale-sha", "candidate SHA", validate(report, "b" * 40))
    fingerprint = f"CANDIDATE: fingerprint\n  base_sha: {sha}\n  head_sha: {sha}\n  status: |-\n    ?? file\n  diff_hash: {sha}\n  untracked:\n    - file: {sha}"
    case("valid-fingerprint", None, validate(fingerprint + body, fingerprint))
    case("changed-manifest", "candidate fingerprint", validate(fingerprint + body, fingerprint[:-1] + "b"))
else:
    sys.exit("usage: test-verdict-format.sh [REPORT FULL_SHA|FINGERPRINT_FILE]")
PY
