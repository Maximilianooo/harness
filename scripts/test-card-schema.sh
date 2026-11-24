#!/usr/bin/env bash
set -eu
if command -v py >/dev/null 2>&1; then python=(py -3); else python=(python3); fi
exec "${python[@]}" -B - "$@" <<'PY'
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, "scripts")
from harness import Invalid, load_card


def validate(path):
    try:
        card, _ = load_card(path)
    except (Invalid, ValueError, OSError, yaml.YAMLError) as exc:
        return str(exc)
    if not isinstance(card["base_sha"], str) or not re.fullmatch("[0-9a-f]{40}", card["base_sha"]):
        return "base_sha"
    if not all(path.strip() for path in card["allowed_write_paths"]):
        return "allowed_write_paths"
    steps = card.get("verification")
    if not isinstance(steps, list) or not steps:
        return "verification"
    for step in steps:
        if not isinstance(step, dict) or not all(
            isinstance(step.get(key), str) and step[key].strip() for key in ("command", "expect")
        ):
            return "verification"


def case(name, expected, actual):
    if actual != expected:
        sys.exit(f"FAIL {name}: expected {expected!r}, got {actual!r}")
    print(f"PASS {name}")


if len(sys.argv) == 2:
    path = Path(sys.argv[1])
    case(str(path), None, validate(path))
elif len(sys.argv) == 1:
    import tempfile

    template = yaml.safe_load(Path("templates/task-card.yaml").read_bytes())
    template["base_sha"] = "a" * 40
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "card.yaml"
        def check(name, card, valid):
            path.write_text(yaml.safe_dump(card), encoding="utf-8")
            case(name, valid, validate(path) is None)

        check("valid-card", template, True)
        for field, bad in (("base_sha", "main"), ("allowed_write_paths", "src/"), ("verification", [{"command": "pytest"}])):
            check("missing-" + field, {k: v for k, v in template.items() if k != field}, False)
            check("invalid-" + field, {**template, field: bad}, False)
else:
    sys.exit("usage: test-card-schema.sh [CARD.yaml]")
PY
