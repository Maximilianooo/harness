#!/usr/bin/env bash
set -eu
if command -v py >/dev/null 2>&1; then python=(py -3); else python=(python3); fi
exec "${python[@]}" -B - "$@" <<'PY'
import re
import sys
from pathlib import Path

def validate(body, limited):
    sections = {}
    current = None
    fence = ""
    for line in body.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker and not fence:
            fence = marker[1]
        elif fence and re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + ",}[ \t]*", line):
            fence = ""
        elif not fence and line.startswith("## "):
            current = line[3:].strip()
            if current in sections:
                return current
            sections[current] = []
        elif current:
            sections[current].append(line)
    for name in ("Summary", "Problem", "Changes", "Verification"):
        if not any(line.strip() for line in sections.get(name, [])):
            return name
    if limited != ("Still rejected" in sections) or (limited and not any(
        line.strip() for line in sections["Still rejected"]
    )):
        return "Still rejected"


def case(name, expected, actual):
    if actual != expected:
        sys.exit(f"FAIL {name}: expected {expected!r}, got {actual!r}")
    print(f"PASS {name}")


if len(sys.argv) in (2, 3) and sys.argv[2:] in ([], ["--known-limitations"]):
    path = Path(sys.argv[1])
    try:
        case(str(path), None, validate(path.read_text(encoding="utf-8"), len(sys.argv) == 3))
    except (OSError, ValueError) as exc:
        sys.exit(f"FAIL {path}: {exc}")
elif len(sys.argv) == 1:
    body = "## Summary\nShow status.\n## Problem\nStatus is hidden.\n## Changes\nDisplay it.\n## Verification\nUI test passed."
    case("valid-pr", None, validate(body, False))
    for name in ("Summary", "Problem", "Changes", "Verification"):
        case("missing-" + name, name, validate(body.replace("## " + name, "## Other"), False))
    limited = body.replace("## Verification", "## Still rejected\nOffline mode.\n## Verification")
    case("documented-limit", None, validate(limited, True))
    case("missing-limit", "Still rejected", validate(body, True))
    case("unexpected-limit", "Still rejected", validate(limited, False))
else:
    sys.exit("usage: test-pr-body.sh [BODY.md [--known-limitations]]")
PY
