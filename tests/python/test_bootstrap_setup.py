"""Installer selection tests; never invoke privileged installers."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def load():
    spec = importlib.util.spec_from_file_location('bootstrap_setup', ROOT / 'scripts/bootstrap/setup.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Catalog(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def test_catalog_uses_existing_manifest_rows_and_categories(self):
        items = self.module.catalog(ROOT, 'desktop')
        ids = [item['id'] for item in items]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertIn('config:apps/swash', ids)
        self.assertIn('project:sf-neovim-dx', ids)
        self.assertIn('feature:repos', ids)
        self.assertNotIn('package:pacman:flameshot', ids)
        self.assertIn('remove:flameshot', ids)
        project = next(item for item in items if item['id'] == 'project:tauri-app')
        self.assertEqual(project['source_row'], 'tauri-app|rafaelsm993/tauri-project||')  # no recipes
        self.assertTrue(project['default'])
        self.assertTrue(next(item for item in items if item['id'] == 'feature:projects')['default'])

    def test_wsl_catalog_excludes_desktop_items(self):
        ids = {item['id'] for item in self.module.catalog(ROOT, 'wsl')}
        self.assertNotIn('config:apps/swash', ids)
        self.assertNotIn('package:pacman:swash', ids)
        self.assertIn('config:shell/fish', ids)

    def test_unselected_projects_never_return_as_dependencies(self):
        items = self.module.catalog(ROOT, 'desktop')
        result = self.module.resolve(items, {'feature:projects': False})
        self.assertFalse(any(x.startswith('project:') for x in result['selected']))

    def test_unknown_selection_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unknown'):
            self.module.resolve(self.module.catalog(ROOT, 'desktop'), {'not-an-item': True})

    def test_backend_filters_selected_configs_and_projects(self):
        import json
        import subprocess
        items = self.module.catalog(ROOT, 'desktop')
        choices = {item['id']: False for item in items if item['kind'] == 'config' and item['id'] != 'config:shell/fish'}
        choices.update({'project:tauri-app': False, 'feature:cleanup': False})
        resolved = self.module.resolve(items, choices)
        resolved.update(repo=str(ROOT), profile='desktop')
        with tempfile.TemporaryDirectory() as directory:
            plan = Path(directory) / 'selection.json'
            plan.write_text(json.dumps(resolved))
            out = subprocess.run(['fish', str(ROOT / 'bootstrap.fish'), '--profile', 'desktop', '--selection', str(plan), '--only', 'stow', '--dry-run'], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn('stowed fish', out.stdout)
        self.assertNotIn('stowed nvim', out.stdout)
        self.assertNotIn('stowed swash', out.stdout)

    def test_cleanup_rows_require_explicit_confirmation(self):
        import json
        resolved = self.module.resolve(self.module.catalog(ROOT, 'desktop'), {})
        resolved.update(repo=str(ROOT), profile='desktop')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selection.json'
            path.write_text(json.dumps(resolved))
            self.assertNotIn('remove-desktop\t', self.module.export_selection(ROOT, 'desktop', path))
            resolved['cleanup_confirmed'] = True
            path.write_text(json.dumps(resolved))
            self.assertIn('remove-desktop\tflameshot', self.module.export_selection(ROOT, 'desktop', path))
            resolved['cleanup_confirmed'] = 'yes'
            path.write_text(json.dumps(resolved))
            with self.assertRaisesRegex(ValueError, 'confirmation'):
                self.module.export_selection(ROOT, 'desktop', path)

    def test_dependency_graph_rejects_cycles(self):
        items = [dict(id='a', default=True, required=False, requires=['b']),
                 dict(id='b', default=True, required=False, requires=['a'])]
        with self.assertRaisesRegex(ValueError, 'cycle'):
            self.module.resolve(items, {})

    def test_dependency_closure_propagates_disabled_ancestors(self):
        items = [dict(id='a', default=True, required=False, requires=['b']),
                 dict(id='b', default=True, required=False, requires=['c']),
                 dict(id='c', default=True, required=False, requires=[])]
        # A transitive consumer must not re-enable its disabled parent.
        self.assertEqual(self.module.resolve(items, {'c': False})['selected'], [])

    def test_status_is_read_only_when_no_journal_exists(self):
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'state'
            result = subprocess.run(['/usr/bin/python3', '-B', str(ROOT / 'scripts/bootstrap/setup.py'), 'status'],
                                    capture_output=True, text=True,
                                    env=dict(os.environ, XDG_STATE_HOME=str(state)))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('No saved setup', result.stdout)
            self.assertFalse(state.exists())

    def test_reset_requires_explicit_confirmation(self):
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'state'
            result = subprocess.run(['/usr/bin/python3', '-B', str(ROOT / 'scripts/bootstrap/setup.py'), 'reset'],
                                    capture_output=True, text=True,
                                    env=dict(os.environ, XDG_STATE_HOME=str(root)))
            self.assertEqual(result.returncode, 2)
            self.assertIn('--confirm-reset', result.stderr)
            self.assertFalse(root.exists())

    def test_catalog_dependencies_follow_application_owners(self):
        items = self.module.catalog(ROOT, 'desktop')
        by_id = {item['id']: item for item in items}
        self.assertFalse(by_id['package:pacman:vivaldi']['required'])
        self.assertIn('package:pacman:vivaldi', by_id['config:apps/vivaldi']['requires'])
        result = self.module.resolve(items, {'package:pacman:vivaldi': False, 'config:shell/mise': False})
        self.assertNotIn('config:apps/vivaldi', result['selected'])
        self.assertNotIn('package:pacman:vivaldi-ffmpeg-codecs', result['selected'])
        self.assertFalse(any(x.startswith(('tool:npm:', 'tool:sf:')) for x in result['selected']))
        self.assertIn('config:desktop/screen-themes', by_id['feature:loginactivate']['requires'])

    def test_wizard_rejects_non_terminal_without_creating_state(self):
        import os
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'state'
            result = subprocess.run(['/usr/bin/python3', '-B', str(ROOT / 'scripts/bootstrap/setup.py'), 'wizard'],
                                    capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                    env=dict(os.environ, XDG_STATE_HOME=str(root)))
            self.assertEqual(result.returncode, 2)
            self.assertIn('terminal', result.stderr)
            self.assertFalse(root.exists())

    def test_required_platform_cannot_be_deselected(self):
        with self.assertRaisesRegex(ValueError, 'required'):
            self.module.resolve(self.module.catalog(ROOT, 'desktop'), {'package:pacman:fish': False})


if __name__ == '__main__':
    unittest.main()
