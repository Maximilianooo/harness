import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


h = load('harness', ROOT / 'scripts/harness.py')
hooks = load('hook_policy', ROOT / 'templates/hooks/hook_policy.py')


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='harness-test-')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.repo = self.home / 'project'
        self.repo.mkdir()
        self.env = patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': os.devnull,
            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_COUNT': '1',
            'GIT_CONFIG_KEY_0': 'core.excludesFile', 'GIT_CONFIG_VALUE_0': os.devnull})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Harness test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'core.autocrlf', 'false')
        self.put('SPEC.md', '**Revision:** 1.0.0\n\nBehavior is specified here.\n')
        self.put('AGENTS.md', 'Trusted fixture policy.\n')
        self.put('src/app.py', 'value = 1\n')
        self.put('tests/test_app.py', 'assert True\n')
        self.commit()
        self.base = self.git('rev-parse', 'HEAD').strip()
        self.task = self.home / 'task.yaml'
        self.card = {'task_id': 'T-001', 'base_sha': self.base, 'spec_revision': '1.0.0',
            'purpose': 'Change value', 'risk_tier': 'T2', 'governing_requirements': ['SPEC.md#1'],
            'allowed_write_paths': ['src/app.py'], 'forbidden_paths': ['tests/**', 'SPEC.md', 'AGENTS.md'],
            'context_paths': {'implementation-worker': ['src/app.py']}}
        self.save_card()

    def save_card(self):
        self.task.write_text(yaml.safe_dump(self.card), encoding='utf-8')

    def put(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def git(self, *args):
        r = subprocess.run(['git', '-C', str(self.repo), *args], capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        return r.stdout

    def commit(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')

    def hook(self):
        with patch.object(hooks, 'git', lambda *args: h.git(self.repo, *args)):
            hooks.pre_commit()

    def prepared(self, role='verifier'):
        return h.prepare(self.repo, self.task, role, None, ROOT / 'templates/model-routing.yaml')

    def result(self, role='implementation-worker', changes=None):
        card, model, bound, context, diff = self.prepared(role)
        return card, bound, {**bound, 'decision': 'PASS', 'summary': 'fixture',
                             'evidence': [], 'changes': changes or []}


class HookTests(RepoTest):
    def test_heavy_import_denied(self):
        for source in ['import torch\n', 'from tensorflow import keras\n', 'if True:\n    import cupy\n']:
            self.put('src/app.py', source)
            self.git('add', '.')
            with self.assertRaisesRegex(hooks.Denied, '') as caught:
                self.hook()
            self.assertEqual(caught.exception.code, 'MODULE_LEVEL_HEAVY_IMPORT')

    def test_local_import_allowed(self):
        self.put('src/app.py', 'def f():\n    import torch\n')
        self.git('add', '.')
        self.hook()

    def test_contract_cannot_use_agents_as_spec(self):
        self.put('src/contracts/api.py', 'value = 1\n')
        self.put('AGENTS.md', 'changed\n')
        self.git('add', '.')
        with self.assertRaises(hooks.Denied) as caught:
            self.hook()
        self.assertEqual(caught.exception.code, 'CONTRACT_WITHOUT_SPEC_BUMP')

    def test_contract_with_spec_allowed(self):
        self.put('schema/api.json', '{}\n')
        self.put('SPEC.md', '**Revision:** 1.1.0\n')
        self.git('add', '.')
        self.hook()

    def test_staged_config_checked_not_worktree(self):
        self.put('configs/a.yaml', 'external: true\nconfidential: true\n')
        self.git('add', '.')
        self.put('configs/a.yaml', 'external: false\nconfidential: true\n')
        with self.assertRaises(hooks.Denied):
            self.hook()

    def test_dirty_config_does_not_block_safe_index(self):
        self.put('configs/a.yaml', 'external: false\nconfidential: true\n')
        self.git('add', '.')
        self.put('configs/a.yaml', 'external: true\nconfidential: true\n')
        self.hook()

    def test_spaces_preserved(self):
        self.put('configs/a b.yaml', 'external: true\nconfidential: true\n')
        self.git('add', '.')
        with self.assertRaises(hooks.Denied):
            self.hook()

    def test_env_nested_denied(self):
        self.put('app/.env', 'fixture=only\n')
        self.git('add', '.')
        with self.assertRaises(hooks.Denied):
            self.hook()

    def test_removing_secret_allowed(self):
        self.put('.env', 'fixture=only\n')
        self.commit()
        self.git('rm', '.env')
        self.hook()

    def test_private_key_in_source_denied(self):
        self.put('src/app.py', 'key = "-----BEGIN ' + 'PRIVATE KEY-----"\n')
        self.git('add', '.')
        with self.assertRaises(hooks.Denied) as caught:
            self.hook()
        self.assertEqual(caught.exception.code, 'SECRET_CONTENT_IN_GIT')

    def test_invalid_config_fails_closed(self):
        self.put('configs/a.yaml', 'bad: [\n')
        self.git('add', '.')
        with self.assertRaises(hooks.Denied):
            self.hook()

    def test_git_failure_fails_closed(self):
        with patch.object(hooks.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaises(hooks.Denied):
                hooks.git('status')

    def test_push_ignores_unrelated_branch(self):
        main = self.git('branch', '--show-current').strip()
        self.git('checkout', '-qb', 'private')
        self.put('sessions/local.md', 'local\n')
        self.commit()
        self.git('checkout', '-q', main)
        with patch.object(hooks, 'git', lambda *args: h.git(self.repo, *args)):
            hooks.pre_push([f'refs/heads/main {self.base} refs/heads/main {"0" * 40}'],
                           smoke=lambda _: subprocess.CompletedProcess([], 0))

    def test_push_detects_secret_even_after_deletion(self):
        self.put('sessions/local.md', 'local\n')
        self.commit()
        self.git('rm', 'sessions/local.md')
        self.commit()
        head = self.git('rev-parse', 'HEAD').strip()
        with patch.object(hooks, 'git', lambda *args: h.git(self.repo, *args)):
            with self.assertRaises(hooks.Denied):
                hooks.pre_push([f'refs/heads/main {head} refs/heads/main {self.base}'])

    def test_push_deletion_skips_smoke(self):
        with patch.object(hooks, 'git', lambda *args: h.git(self.repo, *args)):
            hooks.pre_push([f'refs/heads/main {"0" * 40} refs/heads/main {self.base}'],
                           smoke=lambda _: self.fail('No smoke for deletion'))


class LauncherTests(RepoTest):
    def test_assignments_all_roles(self):
        self.card['risk_tier'] = 'T3'
        self.save_card()
        models = yaml.safe_load((ROOT / 'templates/model-routing.yaml').read_text())['roles']
        for role, expected in models.items():
            with self.subTest(role=role):
                _, model, bound, _, _ = self.prepared(role)
                self.assertEqual(model['model'], expected['model'])
                self.assertEqual(bound['candidate_sha'], self.base)
        self.assertEqual(self.prepared('test-worker')[1]['reasoning_effort'], 'high')

    def test_dirty_repo_denied(self):
        self.put('untracked.txt', 'x\n')
        with self.assertRaises(h.Invalid):
            self.prepared()

    def test_wrong_spec_revision_denied(self):
        self.card['spec_revision'] = 'wrong'
        self.save_card()
        with self.assertRaises(h.Invalid):
            self.prepared()

    def test_test_worker_cannot_read_implementation(self):
        self.card['context_paths']['test-worker'] = ['src/app.py']
        self.save_card()
        with self.assertRaises(h.Invalid):
            self.prepared('test-worker')

    def test_test_worker_does_not_receive_diff(self):
        self.put('src/app.py', 'value = 2\n')
        self.commit()
        _, _, _, files, diff = self.prepared('test-worker')
        self.assertNotIn('src/app.py', files)
        self.assertEqual(diff, '')

    def test_readonly_role_edits_denied(self):
        card, bound, result = self.result('gate-checker', [{'path': 'src/app.py', 'content': 'value=2\n'}])
        with self.assertRaises(h.Invalid):
            h.validate(result, bound, card)

    def test_edited_sha_and_extra_fields_denied(self):
        card, bound, result = self.result()
        result['candidate_sha'] = 'f' * 40
        with self.assertRaises(h.Invalid):
            h.validate(result, bound, card)
        result['candidate_sha'] = bound['candidate_sha']
        result['surprise'] = True
        with self.assertRaises(h.Invalid):
            h.validate(result, bound, card)

    def test_paths_denied_before_apply(self):
        for name in ['../outside', 'src/../../outside', 'tests/test_app.py', '.git/config',
                     '.codex/config.toml', 'src/NUL.txt', 'src/a:stream', 'src/.env', 'src/app.py.']:
            with self.subTest(path=name):
                card, bound, result = self.result(changes=[{'path': name, 'content': 'x\n'}])
                with self.assertRaises(h.Invalid):
                    h.validate(result, bound, card)

    def test_apply_validated_edit(self):
        card, bound, result = self.result(changes=[{'path': 'src/app.py', 'content': 'value = 2\n'}])
        digest = h.apply_result(self.repo, result, bound, card)
        self.assertEqual(len(digest), 64)
        self.assertEqual((self.repo / 'src/app.py').read_text(), 'value = 2\n')
        self.assertEqual(self.git('diff', '--name-only').strip(), 'src/app.py')

    def test_stale_apply_rejected(self):
        card, bound, result = self.result(changes=[{'path': 'src/app.py', 'content': 'value = 2\n'}])
        self.put('other.txt', 'x\n')
        self.commit()
        with self.assertRaisesRegex(h.Invalid, 'STALE'):
            h.apply_result(self.repo, result, bound, card)

    def test_duplicate_case_paths_denied(self):
        card, bound, result = self.result(changes=[{'path': 'src/app.py', 'content': 'x\n'},
                                                   {'path': 'src/APP.py', 'content': 'y\n'}])
        with self.assertRaises(h.Invalid):
            h.validate(result, bound, card)

    def test_empty_file_creation(self):
        self.card['allowed_write_paths'].append('src/__init__.py')
        self.save_card()
        card, bound, result = self.result(changes=[{'path': 'src/__init__.py', 'content': ''}])
        h.apply_result(self.repo, result, bound, card)
        self.assertEqual((self.repo / 'src/__init__.py').read_bytes(), b'')

    def test_concurrency_budget_and_release(self):
        runs = self.home / 'runs'
        with h.run_slot(runs, 1, 'first'):
            with self.assertRaisesRegex(h.Invalid, 'CONCURRENCY'):
                with h.run_slot(runs, 1, 'second'):
                    self.fail('Lease limit must hold')
        with h.run_slot(runs, 1, 'third'):
            pass

    def test_process_exit_zero_does_not_imply_valid_response(self):
        def fake(cmd, prompt, folder, timeout):
            (folder / 'response.json').write_text('{}')
            return 0
        with patch.object(h, 'execute', fake), patch.object(h.shutil, 'which', return_value=sys.executable), redirect_stdout(io.StringIO()) as out:
            code = h.main(['run', '--repo', str(self.repo), '--task', str(self.task), '--role', 'verifier',
                           '--runs-dir', str(self.home / 'runs')])
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(out.getvalue())['status'], 'INVALID_OR_FAILED')

    def test_existing_apply_lock_denied(self):
        card, bound, result = self.result(changes=[{'path': 'src/app.py', 'content': 'value = 2\n'}])
        with h.repo_lock(self.repo):
            with self.assertRaises(h.Invalid):
                h.apply_result(self.repo, result, bound, card)

    def test_commands_have_readonly_and_no_secrets(self):
        _, model, _, _, _ = self.prepared('verifier')
        cmd = h.command(model, self.home, self.home / 'out', self.home / 'schema')
        self.assertEqual(cmd[cmd.index('--sandbox') + 1], 'read-only')
        self.assertIn('features.shell_tool=false', cmd)
        self.assertIn('agents.enabled=false', cmd)
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', cmd)

    def test_deepseek_requires_catalog(self):
        _, model, _, _, _ = self.prepared('brief')
        with self.assertRaises(h.Invalid):
            h.command(model, self.home, self.home / 'out', self.home / 'schema')
        catalog = self.home / 'models.json'
        catalog.write_text(json.dumps({'models': [{'slug': 'deepseek-flash',
            'supported_reasoning_levels': [{'effort': 'high'}]}]}))
        cmd = h.command(model, self.home, self.home / 'out', self.home / 'schema', catalog)
        self.assertIn('model_provider=deepseek', cmd)
        self.assertIn('model_providers.deepseek.env_key="DEEPSEEK_API_KEY"', cmd)

    def test_plan_does_not_invoke_model(self):
        with patch.object(h, 'execute', side_effect=AssertionError('must not call')), redirect_stdout(io.StringIO()) as out:
            code = h.main(['plan', '--repo', str(self.repo), '--task', str(self.task), '--role', 'orchestrator',
                           '--runs-dir', str(self.home / 'runs')])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())['model']['model'], 'gpt-6-sol')
        self.assertFalse((self.home / 'runs').exists())

    def test_offline_full_run_with_fake_codex_process(self):
        fake = self.home / 'fake_codex.py'
        fake.write_text('''import sys,json,pathlib
args=sys.argv
prompt=json.load(sys.stdin)
bound=prompt['binding']
result={**bound,'decision':'PASS','summary':'offline fixture','evidence':[],'changes':[]}
pathlib.Path(args[args.index('--output-last-message')+1]).write_text(json.dumps(result))
print(json.dumps({'type':'thread.started','thread_id':'fake'}))
''')
        real_execute = h.execute
        with patch.object(h, 'execute', lambda cmd, prompt, folder, timeout:
                          real_execute([sys.executable, str(fake), *cmd[1:]], prompt, folder, timeout)), \
             patch.object(h.shutil, 'which', return_value=sys.executable), redirect_stdout(io.StringIO()) as out:
            code = h.main(['run', '--repo', str(self.repo), '--task', str(self.task), '--role', 'verifier',
                           '--runs-dir', str(self.home / 'runs')])
        self.assertEqual(code, 0)
        folder = Path(json.loads(out.getvalue())['run_dir'])
        self.assertEqual(json.loads((folder / 'run.json').read_text())['status'], 'VALIDATED')
        self.assertTrue((folder / 'events.jsonl').read_text())
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_timeout_kills_process(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            h.execute([sys.executable, '-c', 'import time; time.sleep(10)'], '', self.home, 0.1)

    def test_gates_baseline_candidate_and_boundary(self):
        self.put('src/app.py', 'value = 2\n')
        self.commit()
        card, _, bound, _, _ = self.prepared('gate-checker')
        checks = self.home / 'checks.json'
        checks.write_text(json.dumps({'build': [[sys.executable, '-c', 'import ast; ast.parse(open("src/app.py").read())']],
                                      'tests': [[sys.executable, '-c', 'exec(open("src/app.py").read()); assert value == 2']]}))
        evidence = h.collect_gates(self.repo, bound, card, checks, self.home / 'gates', 10)
        self.assertEqual(evidence['decision'], 'PASS')
        self.assertEqual(evidence['checks'][1]['exit_code'], 1)
        self.assertEqual(evidence['checks'][3]['exit_code'], 0)
        self.assertEqual(self.git('status', '--porcelain'), '')
        enriched = h.evidence_with_logs(evidence, self.home / 'gates/evidence.json')
        self.assertIn('AssertionError', enriched['checks'][1]['stdout_stderr'])
        Path(evidence['checks'][1]['log']).write_text('tampered')
        with self.assertRaisesRegex(h.Invalid, 'hash mismatch'):
            h.evidence_with_logs(evidence, self.home / 'gates/evidence.json')

    def test_gate_regression_rework_and_baseline_failure_blocked(self):
        card, _, bound, _, _ = self.prepared('gate-checker')
        checks = self.home / 'checks.json'
        checks.write_text(json.dumps({'build': [[sys.executable, '-c', 'pass']],
                                     'tests': [[sys.executable, '-c', 'raise SystemExit(1)']]}))
        self.assertEqual(h.collect_gates(self.repo, bound, card, checks, self.home / 'blocked', 10)['decision'], 'BLOCKED')
        self.put('outside.txt', 'out of scope\n')
        self.commit()
        card, _, bound, _, _ = self.prepared('gate-checker')
        self.assertEqual(h.collect_gates(self.repo, bound, card, checks, self.home / 'rework', 10)['decision'], 'REWORK')


if __name__ == '__main__':
    unittest.main()
