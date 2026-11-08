"""Git-index checks. Errors deny the operation; diagnostics never print content."""
import ast
import json
from pathlib import PurePosixPath
import re
import subprocess
import sys


class Denied(Exception):
    def __init__(self, code, path=None):
        self.code, self.path = code, path


def git(*args):
    result = subprocess.run(['git', *args], capture_output=True, check=False)
    if result.returncode:
        raise Denied('GIT_CHECK_FAILED')
    return result.stdout


def paths(raw):
    return [p.decode('utf-8', errors='strict') for p in raw.split(b'\0') if p]


def secret_path(path):
    parts = PurePosixPath(path).parts
    name = parts[-1].lower()
    return (name == '.env' or name.startswith('.env.')
            or name.endswith(('.pem', '.key')) or 'secrets' in [p.lower() for p in parts])


def private_path(path):
    return secret_path(path) or PurePosixPath(path).parts[0] in {
        'task_cards', 'sessions', 'workspace', '.harness-runs'}


def secret_content(data):
    # Narrow detectors, not a comprehensive DLP scanner.
    return bool(re.search(
        rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'
        rb'|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36,}\b', data))


def unsafe_config(data):
    try:
        import yaml
    except ImportError as exc:
        raise Denied('DEPENDENCY_MISSING_PYYAML') from exc
    try:
        documents = list(yaml.safe_load_all(data))
    except (yaml.YAMLError, UnicodeError) as exc:
        raise Denied('CONFIG_PARSE_FAILED') from exc
    flags, visited = set(), set()

    def visit(value):
        if not isinstance(value, (dict, list)) or id(value) in visited:
            return
        visited.add(id(value))
        if isinstance(value, dict):
            flags.update(k for k, v in value.items()
                         if k in {'external', 'confidential'} and v is True)
            for v in value.values():
                visit(v)
        else:
            for v in value:
                visit(v)
    for doc in documents:
        visit(doc)
    return flags == {'external', 'confidential'}


def heavy_import(data):
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError) as exc:
        raise Denied('PYTHON_PARSE_FAILED') from exc
    heavy = {'torch', 'tensorflow', 'cupy', 'numba'}

    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return False
        if isinstance(node, ast.Import):
            return any(a.name.split('.')[0] in heavy for a in node.names)
        if isinstance(node, ast.ImportFrom):
            return node.level == 0 and (node.module or '').split('.')[0] in heavy
        return any(visit(child) for child in ast.iter_child_nodes(node))
    return visit(tree)


def pre_commit():
    changed = paths(git('diff', '--cached', '--name-only', '-z', '--diff-filter=ACMRT'))
    all_changed = paths(git('diff', '--cached', '--name-only', '-z'))
    contracts = [p for p in all_changed if p.startswith(('src/contracts/', 'schema/'))
                 or p == 'models.py']
    if contracts and 'SPEC.md' not in changed:
        raise Denied('CONTRACT_WITHOUT_SPEC_BUMP')
    for path in changed:
        if secret_path(path):
            raise Denied('SECRET_IN_GIT', path)
        data = git('show', ':' + path)
        if secret_content(data):
            raise Denied('SECRET_CONTENT_IN_GIT', path)
        if path.startswith('configs/') and unsafe_config(data):
            raise Denied('CONFIDENTIAL_EXTERNAL_CONFLICT', path)
        if path.startswith('src/') and path.endswith('.py') and heavy_import(data):
            raise Denied('MODULE_LEVEL_HEAVY_IMPORT', path)


def pushed_commits(lines):
    commits = set()
    for line in lines:
        fields = line.split()
        if len(fields) != 4:
            raise Denied('INVALID_PUSH_INPUT')
        _, local, _, remote = fields
        if not all(re.fullmatch(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}', s)
                   for s in (local, remote)):
            raise Denied('INVALID_PUSH_SHA')
        if set(local) == {'0'}:
            continue
        revision = local
        if set(remote) != {'0'}:
            git('cat-file', '-e', remote)
            revision = remote + '..' + local
        commits.update(git('rev-list', revision).decode().splitlines())
    return commits


def pre_push(lines, smoke=None):
    commits = pushed_commits(lines)
    for commit in commits:
        changed = paths(git('diff-tree', '--root', '-m', '-r', '--no-commit-id',
                            '--name-only', '-z', '--diff-filter=ACMRT', commit))
        for path in changed:
            if private_path(path):
                raise Denied('LAPTOP_ONLY_PATHS_IN_HISTORY', path)
            if secret_content(git('show', commit + ':' + path)):
                raise Denied('SECRET_CONTENT_IN_HISTORY', path)
    if commits:
        # Adapt this command to the target project's smoke suite.
        command = [sys.executable, '-m', 'pytest', 'tests/test_smoke.py', '-q', '--no-header']
        result = smoke(command) if smoke else subprocess.run(command, timeout=120)
        if result.returncode:
            raise Denied('SMOKE_FAILED')


def main():
    try:
        if sys.argv[1:] == ['pre-commit']:
            pre_commit()
        elif sys.argv[1:] == ['pre-push']:
            pre_push(sys.stdin)
        else:
            raise Denied('INVALID_HOOK_ARGUMENT')
    except (Denied, OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'verdict': 'DENY', 'code': getattr(exc, 'code', 'CHECK_ERROR'),
                          'path': getattr(exc, 'path', None), 'owner': 'orchestrator',
                          'resume': 'resolve the reported check failure and retry'}),
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
