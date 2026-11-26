"""Git-index checks. Errors deny the operation; diagnostics never print content."""
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


class Denied(Exception):
    def __init__(self, code, path=None):
        self.code, self.path = code, path


def git(*args):
    result = subprocess.run(['git', *args], capture_output=True, check=False,
                            env={**os.environ, 'GIT_NO_LAZY_FETCH': '1'})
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


def team_repo(url):
    if '://' in url:
        target = urlsplit(url)
        if target.scheme not in {'https', 'http', 'ssh', 'git', 'git+ssh', 'ssh+git'} or target.hostname != 'github.com':
            return None
        path = unquote(target.path)
    else:
        match = re.fullmatch(r'(?:[^/@:]+@)?github\.com:(.+)', url, re.I)
        if not match:
            return None
        path = match[1]
    parts = posixpath.normpath('/' + path.lstrip('/')).strip('/').lower().split('/')
    if len(parts) == 2 and parts[0] == 'data-satanism':
        return parts[1].removesuffix('.git')
    return None


def marker_path(repo, sha):
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+', repo) or repo in {'.', '..'}:
        raise Denied('INVALID_REPO')
    if not re.fullmatch(r'(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})', sha) or set(sha) == {'0'}:
        raise Denied('INVALID_PUSH_SHA')
    root = Path(git('rev-parse', '--show-toplevel').decode().rstrip('\r\n')).resolve()
    marker = root / '.harness-orca' / 'approvals' / f'push-{repo.lower()}-{sha.lower()}.granted'
    if marker.resolve() != marker:
        raise Denied('INVALID_APPROVAL_PATH')
    return marker


def valid_reason(reason):
    return 1 <= len(reason) <= 160 and reason == reason.strip() and reason.isprintable()


def approve_push(repo, sha, reason):
    marker = marker_path(repo, sha)
    if not valid_reason(reason):
        raise Denied('INVALID_APPROVAL_REASON')
    marker.parent.mkdir(parents=True, exist_ok=True)
    with marker.open('x', encoding='utf-8') as stream:
        stream.write(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ ') + reason + '\n')


def require_approval(repo, sha):
    marker = marker_path(repo, sha)
    if not marker.is_file():
        raise Denied('PUSH_APPROVAL_REQUIRED', marker.name)
    with marker.open('rb') as stream:
        line = stream.read(1024).decode('utf-8')
    match = re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) ([^\r\n]+)(?:\r?\n)?', line)
    if not match or not valid_reason(match[2]):
        raise Denied('INVALID_PUSH_APPROVAL', marker.name)
    try:
        datetime.strptime(match[1], '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise Denied('INVALID_PUSH_APPROVAL', marker.name)


def destination_main(url):
    if url:
        try:
            if git('remote', 'get-url', '--all', 'origin').splitlines() == [url.encode()]:
                return git('rev-parse', '--verify', 'refs/remotes/origin/main^{commit}').decode().strip()
        except Denied:
            pass  # Without a destination snapshot, scan the full new-branch history.


def pushed_commits(lines, repo=None, main=None):
    commits = set()
    for line in lines:
        fields = line.split()
        if len(fields) != 4:
            raise Denied('INVALID_PUSH_INPUT')
        _, local, _, remote = fields
        if not all(re.fullmatch(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}', s)
                   for s in (local, remote)):
            raise Denied('INVALID_PUSH_SHA')
        deleting = set(local) == {'0'}
        if repo is not None:
            require_approval(repo, remote if deleting else local)
        if deleting:
            continue
        revision = local
        if set(remote) != {'0'}:
            git('cat-file', '-e', remote)
            revision = remote + '..' + local
        elif main:
            base = git('merge-base', main, local).decode().strip()
            revision = base + '..' + local
        commits.update(git('rev-list', revision).decode().splitlines())
    return commits


def pre_push(lines, smoke=None, url=''):
    main = destination_main(url)
    commits = pushed_commits(lines, team_repo(url), main)
    tracked = set(paths(git('ls-tree', '-r', '--name-only', '-z', main))) if main and commits else set()
    for commit in commits:
        changed = paths(git('diff-tree', '--root', '-m', '-r', '--no-commit-id',
                            '--name-only', '-z', '--diff-filter=ACMRT', commit))
        for path in changed:
            if path.lower().startswith('.harness-orca/approvals/'):
                raise Denied('LAPTOP_ONLY_PATHS_IN_HISTORY', path)
            if path not in tracked:
                if PurePosixPath(path).parts[0] in {'task_cards', 'sessions', 'workspace', '.harness-runs'}:
                    raise Denied('LAPTOP_ONLY_PATHS_IN_HISTORY', path)
                if secret_path(path):
                    raise Denied('SECRET_IN_GIT', path)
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
        elif sys.argv[1:2] == ['pre-push'] and len(sys.argv) == 3:
            pre_push(sys.stdin, url=sys.argv[2])
        elif sys.argv[1:2] == ['approve-push'] and len(sys.argv) == 5:
            approve_push(*sys.argv[2:])
        else:
            raise Denied('INVALID_HOOK_ARGUMENT')
    except (Denied, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'verdict': 'DENY', 'code': getattr(exc, 'code', 'CHECK_ERROR'),
                          'path': getattr(exc, 'path', None), 'owner': 'orchestrator',
                          'resume': 'resolve the reported check failure and retry'}),
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
