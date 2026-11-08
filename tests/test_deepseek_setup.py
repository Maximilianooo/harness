import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('setup_deepseek', ROOT / 'scripts/configure_deepseek.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows PowerShell resolver test')
    def test_installed_codex_resolved_without_path(self):
        appdata = os.environ.get('LOCALAPPDATA')
        if not appdata or not list((Path(appdata) / 'OpenAI/Codex/bin').glob('*/codex.exe')):
            self.skipTest('No bundled Codex Desktop CLI installed')
        env = os.environ.copy()
        env['PATH'] = ''
        powershell = Path(os.environ.get('SYSTEMROOT', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        result = subprocess.run([str(powershell), '-NoProfile', '-File',
            str(ROOT / 'scripts/start-deepseek.ps1'), '-CheckInstallation'],
            env=env, capture_output=True, text=True, errors='replace', timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('codex-cli', result.stdout)

    def test_plan_contains_no_default_config_or_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = setup.payloads(Path(tmp))
            self.assertEqual(len(files), 3)
            self.assertNotIn(Path(tmp) / 'config.toml', files)
            for data in files.values():
                self.assertNotIn(b'experimental_bearer_token', data)
                self.assertNotIn(b'__CATALOG_PATH__', data)

    def test_profiles_select_correct_models(self):
        with tempfile.TemporaryDirectory(prefix='deepseek setup ') as tmp:
            target = Path(tmp)
            files = setup.payloads(target)
            for kind, model in [('flash', 'deepseek-flash'), ('pro', 'deepseek-v4-pro')]:
                data = tomllib.loads(files[target / ('harness-deepseek-' + kind + '.config.toml')].decode())
                self.assertEqual(data['model'], model)
                self.assertEqual(data['model_reasoning_effort'], 'high')
                self.assertEqual(data['model_providers']['deepseek']['env_key'], 'DEEPSEEK_API_KEY')
                self.assertEqual(Path(data['model_catalog_json']), target / 'harness-deepseek/models.json')

    def test_install_preserves_default_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            default = target / 'config.toml'
            original = b'model = "gpt-6.1-sol"\n# preserved byte for byte\n'
            default.write_bytes(original)
            files = setup.payloads(target)
            self.assertEqual(len(setup.install(files, target)), 3)
            self.assertEqual(default.read_bytes(), original)
            self.assertEqual(setup.install(files, target), [])
            self.assertEqual(len(json.loads((target / 'harness-deepseek/models.json').read_text())['models']), 2)

    def test_changed_own_profile_backed_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            profile = target / 'harness-deepseek-flash.config.toml'
            profile.write_text('original profile')
            setup.install(setup.payloads(target), target)
            backups = list((target / 'harness-deepseek-backups').glob('*/harness-deepseek-flash.config.toml'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(), 'original profile')

    def test_escaped_install_target_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'codex'
            target.mkdir()
            with self.assertRaises(ValueError):
                setup.install({Path(tmp) / 'outside': b'no'}, target)
            self.assertFalse((Path(tmp) / 'outside').exists())


if __name__ == '__main__':
    unittest.main()
