"""herdr worktree-setup plugin: a new worktree gets the untracked tooling of
its source checkout (copied) and the shared heavy folders (linked)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'apps/herdr-worktree-setup'
SCRIPT = PLUGIN / 'setup.py'


def event(source, worktree, name):
    tree = {'repo_name': name, 'repo_root': str(source), 'checkout_path': str(worktree),
            'is_linked_worktree': True}
    return json.dumps({'event': 'worktree_created', 'data': {
        'type': 'worktree_created', 'workspace': {'workspace_id': 'w9', 'worktree': tree},
        'worktree': {'path': str(worktree), 'branch': 'feature/x', 'is_linked_worktree': True}}})


class WorktreeSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.tmp / 'tramontina-sf'
        self.tree = self.tmp / 'worktrees/tramontina-sf/feature-x'
        for path in (self.source / 'force-app', self.source / 'jest-mocks/lightning',
                     self.source / 'node_modules/jest', self.source / '.sf/orgs/x', self.tree / 'force-app'):
            path.mkdir(parents=True)
        (self.source / 'sfdx-project.json').write_text('{"packageDirectories": []}')
        (self.source / 'jest-mocks/lightning/navigation.js').write_text('export default {}')
        (self.source / '.sf/config.json').write_text('{"target-org": "dev"}')
        (self.source / '.sf/orgs/x/tracking.json').write_text('{}')
        self.rules = self.tmp / 'rules.toml'
        self.rules.write_text('[repos.tramontina-sf]\n'
                              'copy = ["sfdx-project.json", "jest-mocks", ".sf/config.json", "missing.json"]\n'
                              'link = ["node_modules"]\n')

    def run_plugin(self, payload, **env):
        environ = dict(os.environ, HERDR_PLUGIN_EVENT='worktree.created', HERDR_PLUGIN_EVENT_JSON=payload,
                       DOTFILES_WORKTREE_RULES=str(self.rules), **env)
        return subprocess.run([sys.executable, str(SCRIPT)], env=environ, capture_output=True, text=True)

    def test_new_worktree_gets_copies_and_links(self):
        result = self.run_plugin(event(self.source, self.tree, 'tramontina-sf'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.tree / 'sfdx-project.json').read_text(), '{"packageDirectories": []}')
        self.assertFalse((self.tree / 'sfdx-project.json').is_symlink())
        self.assertTrue((self.tree / 'jest-mocks/lightning/navigation.js').is_file())
        self.assertEqual((self.tree / '.sf/config.json').read_text(), '{"target-org": "dev"}')
        # Source tracking stays per checkout: only the config file is copied.
        self.assertFalse((self.tree / '.sf/orgs').exists())
        self.assertTrue((self.tree / 'node_modules').is_symlink())
        self.assertEqual((self.tree / 'node_modules').resolve(), (self.source / 'node_modules').resolve())
        self.assertIn('missing.json', result.stdout)  # reported, not fatal

    def test_existing_files_in_the_worktree_are_never_overwritten(self):
        (self.tree / 'sfdx-project.json').write_text('branch version')
        self.assertEqual(self.run_plugin(event(self.source, self.tree, 'tramontina-sf')).returncode, 0)
        self.assertEqual((self.tree / 'sfdx-project.json').read_text(), 'branch version')

    def test_running_twice_is_harmless(self):
        payload = event(self.source, self.tree, 'tramontina-sf')
        self.assertEqual(self.run_plugin(payload).returncode, 0)
        self.assertEqual(self.run_plugin(payload).returncode, 0)
        self.assertTrue((self.tree / 'node_modules').is_symlink())

    def test_repos_without_rules_are_left_alone(self):
        other = self.tmp / 'other-wt'
        other.mkdir()
        result = self.run_plugin(event(self.source, other, 'some-other-repo'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(other.iterdir()), [])

    def test_main_checkout_is_never_touched(self):
        payload = json.loads(event(self.source, self.source, 'tramontina-sf'))
        payload['data']['workspace']['worktree']['is_linked_worktree'] = False
        before = sorted(p.name for p in self.source.iterdir())
        self.assertEqual(self.run_plugin(json.dumps(payload)).returncode, 0)
        self.assertEqual(sorted(p.name for p in self.source.iterdir()), before)

    def test_entries_cannot_escape_the_checkouts(self):
        self.rules.write_text('[repos.tramontina-sf]\ncopy = ["../escape", "/etc/passwd"]\n')
        result = self.run_plugin(event(self.source, self.tree, 'tramontina-sf'))
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.tmp / 'worktrees/tramontina-sf/escape').exists())
        self.assertIn('unsafe', result.stderr)

    def test_manual_action_uses_the_focused_workspace(self):
        context = json.dumps({'worktree': {'repo_name': 'tramontina-sf', 'repo_root': str(self.source),
                                           'checkout_path': str(self.tree), 'is_linked_worktree': True}})
        environ = dict(os.environ, HERDR_PLUGIN_ACTION_ID='setup', HERDR_PLUGIN_CONTEXT_JSON=context,
                       DOTFILES_WORKTREE_RULES=str(self.rules))
        environ.pop('HERDR_PLUGIN_EVENT_JSON', None)
        result = subprocess.run([sys.executable, str(SCRIPT)], env=environ, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.tree / 'node_modules').is_symlink())

    def test_manifest_hooks_creation_and_offers_a_manual_action(self):
        manifest = tomllib.loads((PLUGIN / 'herdr-plugin.toml').read_text())
        self.assertEqual(manifest['id'], 'dotfiles.worktree-setup')
        setup_hooks = [e['on'] for e in manifest['events'] if e['command'] == ['python3', 'setup.py'] and e['platforms'] == ['linux']]
        self.assertEqual(setup_hooks, ['worktree.created'])
        self.assertEqual(manifest['actions'][0]['id'], 'setup')

    def test_tramontina_rules_cover_the_untracked_project_files(self):
        rules = tomllib.loads((PLUGIN / 'rules.toml').read_text())['repos']['tramontina-sf']
        for name in ('sfdx-project.json', 'package.json', 'jest.config.js', 'jest-mocks',
                     'eslint.config.js', '.forceignore', '.sf/config.json'):
            self.assertIn(name, rules['copy'])
        self.assertEqual(rules['link'], ['node_modules'])


if __name__ == '__main__':
    unittest.main()
