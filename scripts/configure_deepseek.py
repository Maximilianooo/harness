"""Prepare/install scoped Codex profiles; never edit config.toml or store a key."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tomllib
import uuid

SOURCE = Path(__file__).resolve().parents[1] / 'config/deepseek'


def payloads(target, source=SOURCE):
    catalog_path = target / 'harness-deepseek/models.json'
    catalog = json.loads((source / 'models.json').read_text(encoding='utf-8'))
    if {m['slug'] for m in catalog['models']} != {'deepseek-flash', 'deepseek-v4-pro'}:
        raise ValueError('Catalog must contain both requested DeepSeek models')
    result = {catalog_path: (json.dumps(catalog, indent=2) + '\n').encode()}
    for name, slug in [('flash', 'deepseek-flash'), ('pro', 'deepseek-v4-pro')]:
        template = (source / (name + '.config.toml')).read_text(encoding='utf-8')
        text = template.replace('"__CATALOG_PATH__"', json.dumps(catalog_path.as_posix()))
        data = tomllib.loads(text)
        assert data['model'] == slug and data['model_provider'] == 'deepseek'
        assert data['model_providers']['deepseek']['env_key'] == 'DEEPSEEK_API_KEY'
        result[target / ('harness-deepseek-' + name + '.config.toml')] = text.encode()
    return result


def install(files, target):
    # Validate all payloads before writes. Back up only our own existing files.
    for path in files:
        if not path.resolve().is_relative_to(target.resolve()) or path.is_symlink():
            raise ValueError('Unsafe installation target')
    backup = target / 'harness-deepseek-backups' / (
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8])
    changed = []
    for path, data in files.items():
        if path.exists() and path.read_bytes() == data:
            continue
        if path.exists():
            destination = backup / path.relative_to(target)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        changed.append(str(path))
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True, help='Existing Codex user directory')
    parser.add_argument('--install', action='store_true', help='Otherwise show a no-write plan')
    args = parser.parse_args()
    try:
        target = args.target.resolve()
        if not target.is_dir():
            raise ValueError('Target Codex user directory does not exist')
        files = payloads(target)
        print(json.dumps({'action': 'install' if args.install else 'plan',
            'files': [{'path': str(p), 'sha256': hashlib.sha256(data).hexdigest()} for p, data in files.items()],
            'default_config_unchanged': True}, indent=2))
        if args.install:
            print(json.dumps({'installed': install(files, target)}, indent=2))
    except (ValueError, OSError) as exc:
        print('SETUP_FAILED: ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
