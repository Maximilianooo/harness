"""Read immutable planning inputs. Invalid content raises ValueError, I/O raises OSError."""
import hashlib
import json
import re
from decimal import Decimal
from graphlib import TopologicalSorter
from pathlib import Path


ID = r"[A-Za-z0-9][A-Za-z0-9_-]*"
COLUMNS = ["ID пункта", "Результат", "Критерий приёмки", "Зависит от", "Риск", "Статус", "Вердикт"]
IDENTITY = ("run_id", "task_id", "session_id", "dispatch_id")


def cells(line):
    if not line.startswith("|") or not line.endswith("|"):
        raise ValueError("expected a pipe-delimited table row")
    return [cell.strip() for cell in line[1:-1].split("|")]


def read_plan(path):
    """Return snapshot metadata and items keyed by stable local ID, in document order."""
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").strip()
    separator = r"\n[ \t]*\n(?:[ \t]*\n)*"
    blocks = re.split(separator, text)
    if len(blocks) < 3:
        raise ValueError("incomplete plan")
    title = re.fullmatch(rf"# ({ID}) · Черновик плана", blocks[0])
    if not title:
        raise ValueError("invalid plan_id or heading")
    header = re.fullmatch(
        r"Задача владельца: (.+) Область — (.+) Редакция ([1-9][0-9]*), "
        r"статус draft\. Решение владельца ожидается\.", blocks[1])
    if not header or not all(value.strip() for value in header.groups()):
        raise ValueError("expected task, scope, positive revision, draft status and pending decision")
    lines = blocks[2].splitlines()
    if len(lines) < 2 or cells(lines[0]) != COLUMNS or cells(lines[1]) != ["---"] * len(COLUMNS):
        raise ValueError("invalid item table header")

    items = {}
    if any(re.search(r"^\s*\|", block, re.M) for block in blocks[3:]):
        raise ValueError("unexpected second table")
    for line in lines[2:]:
        item_id, outcome, criterion, deps, risk, status, verdict = cells(line)
        if not re.fullmatch(ID, item_id) or item_id in items:
            raise ValueError(f"invalid or duplicate item_id: {item_id}")
        for field, value in (("outcome", outcome), ("criterion", criterion), ("risk", risk)):
            if not value or value == "—":
                raise ValueError(f"{item_id}: missing {field}")
        if status != "draft" or verdict != "—":
            raise ValueError(f"{item_id}: expected draft status and empty verdict slot")
        dependencies = [] if deps == "—" else [dep.strip() for dep in deps.split(",")]
        items[item_id] = dict(outcome=outcome, criterion=criterion, dependencies=dependencies,
                              risk=risk, status=status, verdict=None)
    if not items:
        raise ValueError("plan requires at least one item")
    graph = {key: item["dependencies"] for key, item in items.items()}
    for key, dependencies in graph.items():
        for dep in dependencies:
            if dep not in items:
                raise ValueError(f"{key}: unknown dependency {dep!r}")
    TopologicalSorter(graph).prepare()
    tail = re.split(separator, text, maxsplit=3)[3:]
    sections = re.split(r"(?m)(?=^## )", tail[0]) if tail else []
    shared, item_text = [], {}
    for section in sections:
        scoped = re.fullmatch(rf"## Пункт ({ID})", section.partition("\n")[0])
        if not scoped:
            shared.append(section)
            continue
        key = scoped[1]
        if key not in items or key in item_text:
            raise ValueError(f"unknown or duplicate plan section: {key}")
        item_text[key] = section.rstrip("\n")
    return dict(plan_id=title[1], task=header[1], scope=header[2], revision=int(header[3]),
                status="draft", owner_decision=None, plan_sha256=hashlib.sha256(raw).hexdigest(),
                items=items, shared=shared, item_text=item_text)


def review_scope(plan, item_id):
    """Include the reviewed item, its transitive prerequisites and all shared text."""
    pending = [item_id]
    scope = {}
    while pending:
        key = pending.pop()
        if key not in scope:
            row = plan["items"][key]
            scope[key] = (row, plan["item_text"].get(key))
            pending.extend(row["dependencies"])
    return plan["task"], plan["scope"], plan["shared"], scope


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_verdict(path, plan, *, item_id, run_id, task_id, session_id, dispatch_id):
    """Bind one JSON report to a read_plan result and caller-supplied native receipt IDs."""
    report = json.loads(Path(path).read_bytes().decode("utf-8"), object_pairs_hook=unique_object,
                        parse_float=Decimal)
    binding = dict(plan_id=plan["plan_id"], revision=plan["revision"], plan_sha256=plan["plan_sha256"],
                   item_id=item_id, run_id=run_id, task_id=task_id, session_id=session_id,
                   dispatch_id=dispatch_id)
    if not isinstance(report, dict) or report.keys() != binding.keys() | {"verdict", "justification", "evidence"}:
        raise ValueError("unexpected or missing verdict fields")
    for key in (*IDENTITY, "plan_id", "item_id", "evidence", "justification"):
        if not isinstance(report[key], str) or not report[key].strip():
            raise ValueError(f"expected nonempty {key}")
    if report["verdict"] not in ("PASS", "FORK", "NEED_INFO", "BLOCKED"):
        raise ValueError("unknown verdict")
    if type(report["revision"]) not in (int, Decimal) or report["revision"] < 1:
        raise ValueError("invalid revision")
    digest = report["plan_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid plan_sha256")
    if item_id not in plan["items"]:
        raise ValueError("unknown item_id")
    for key, expected in binding.items():
        if report[key] != expected:
            raise ValueError(f"mismatched {key}")
    report["revision"] = plan["revision"]
    return report
