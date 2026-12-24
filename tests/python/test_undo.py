"""Undo the last run of one step: snapper pre/post for system steps, a file manifest for home steps."""
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True

import registry  # noqa: E402
import undo  # noqa: E402
from setup_state import Journal, Runner, Task, new_state  # noqa: E402


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / 'home'
        self.home.mkdir()
        self.store = undo.Store(Path(self.tmp.name) / 'undo')

    def tearDown(self):
        self.tmp.cleanup()

    def specs(self):
        return [(str(self.home / 'a.conf'), False), (str(self.home / 'd'), True), (str(self.home / 'new.conf'), False)]

    def test_restores_changed_and_removes_created_files(self):
        (self.home / 'a.conf').write_text('mine\n')
        (self.home / 'd').mkdir()
        (self.home / 'd/keep').write_text('k')
        self.store.home_before('desktop', self.specs())
        (self.home / 'a.conf').write_text('dotfiles\n')
        (self.home / 'd/added').write_text('x')
        (self.home / 'new.conf').write_text('n')
        self.store.home_after('desktop', self.specs())
        done = self.store.undo_home('desktop')
        self.assertEqual((self.home / 'a.conf').read_text(), 'mine\n')
        self.assertFalse((self.home / 'd/added').exists())
        self.assertFalse((self.home / 'new.conf').exists())
        self.assertEqual((self.home / 'd/keep').read_text(), 'k')
        self.assertEqual(sorted(a for a, _ in done), ['removed', 'removed', 'restored'])

    def test_a_file_edited_after_the_step_is_kept_and_reported(self):
        self.store.home_before('desktop', self.specs())
        (self.home / 'new.conf').write_text('from step')
        self.store.home_after('desktop', self.specs())
        (self.home / 'new.conf').write_text('you edited this later')
        done = self.store.undo_home('desktop')
        self.assertEqual((self.home / 'new.conf').read_text(), 'you edited this later')
        self.assertEqual(done, [('kept', str(self.home / 'new.conf') + ' (changed after the step)')])

    def test_stow_backup_and_link_are_reverted(self):
        target = self.home / '.config/fish/config.fish'
        target.parent.mkdir(parents=True)
        target.write_text('skel\n')
        repo_file = Path(self.tmp.name) / 'repo/config.fish'
        repo_file.parent.mkdir()
        repo_file.write_text('dotfiles\n')
        specs = undo.stow_specs([str(target)], self.home)
        self.store.home_before('stow', specs)
        target.rename(str(target) + '.pre-stow.20261223')
        target.symlink_to(repo_file)
        self.store.home_after('stow', specs)
        self.store.undo_home('stow')
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.read_text(), 'skel\n')
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_folders_the_step_created_go_only_when_empty(self):
        specs = undo.stow_specs([str(self.home / '.config/herdr/config.toml'),
                                 str(self.home / '.config/herdr/themes/a.toml')], self.home)
        self.store.home_before('stow', specs)
        (self.home / '.config/herdr/themes').mkdir(parents=True)
        (self.home / '.config/herdr/config.toml').write_text('c')
        (self.home / '.config/herdr/themes/a.toml').write_text('t')
        self.store.home_after('stow', specs)
        (self.home / '.config/herdr/session.json').write_text('runtime state')
        self.store.undo_home('stow')
        self.assertFalse((self.home / '.config/herdr/themes').exists())
        self.assertTrue((self.home / '.config/herdr/session.json').exists())
        self.assertFalse((self.home / '.config/herdr/config.toml').exists())

    def test_store_is_private(self):
        (self.home / 'a.conf').write_text('secret-ish\n')
        self.store.home_before('desktop', self.specs())
        for path in [self.store.root, *self.store.root.rglob('*')]:
            mode = stat.S_IMODE(path.stat().st_mode)
            self.assertEqual(mode, 0o700 if path.is_dir() else 0o600, path)

    def test_too_much_to_copy_means_no_home_undo_not_a_failed_step(self):
        (self.home / 'd').mkdir()
        (self.home / 'd/big').write_bytes(b'x' * 2048)
        with patch.object(undo, 'MAX_BYTES', 1024):
            self.store.home_before('desktop', self.specs())
            self.store.home_after('desktop', self.specs())
        info = self.store.describe('desktop')
        self.assertFalse(info['home'])
        self.assertIn('too large', info['notes'][0])

    def test_nothing_changed_means_nothing_to_undo(self):
        (self.home / 'a.conf').write_text('same')
        self.store.home_before('desktop', self.specs())
        self.store.home_after('desktop', self.specs())
        self.assertFalse(self.store.describe('desktop')['home'])
        self.assertEqual(list((self.store.root / 'desktop/files').iterdir()), [])


class System(unittest.TestCase):
    def test_snapper_pre_post_and_the_undo_command(self):
        calls = []

        def capture(argv):
            calls.append(list(argv))
            if argv == ['snapper', '--csvout', '--no-headers', 'list-configs']:
                return 0, 'root,/\n'  # real output on CachyOS (snapper 0.13.2)
            return 0, '42\n' if '--type' in argv and argv[argv.index('--type') + 1] == 'pre' else '43\n'
        with tempfile.TemporaryDirectory() as tmp:
            store = undo.Store(Path(tmp), capture=capture)
            store.system_before('packages', 'System packages')
            store.system_after('packages', 'System packages')
            self.assertEqual(calls[1], ['sudo', 'snapper', '-c', 'root', 'create', '--type', 'pre', '--print-number',
                                        '--cleanup-algorithm', 'number', '--description', 'dotfiles: System packages'])
            self.assertEqual(calls[2][-2:], ['--pre-number', '42'])
            self.assertEqual(store.system_command('packages'),
                             ['sudo', 'snapper', '-c', 'root', 'undochange', '42..43'])
            self.assertTrue(store.describe('packages')['system'])

    def test_snapper_check_against_this_machine(self):
        import shutil
        if not shutil.which('snapper'):
            self.skipTest('snapper not installed')
        code, out = undo._capture(['snapper', '--csvout', '--no-headers', 'list-configs'])
        if code != 0 or 'root' not in out:
            self.skipTest('no snapper root config here')
        self.assertTrue(undo.Store('/nonexistent').snapper_ready())

    def test_without_snapper_the_step_still_runs_and_says_why(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = undo.Store(Path(tmp), capture=lambda argv: (1, ''))
            store.system_before('packages', 'System packages')
            store.system_after('packages', 'System packages')
            info = store.describe('packages')
            self.assertFalse(info['system'])
            self.assertIn('no snapper', info['notes'][0])

    def test_failed_home_undo_never_runs_after_a_failed_system_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = undo.Store(Path(tmp), capture=lambda argv: (0, 'root,/\n' if 'list-configs' in argv else '7\n'))
            store.system_before('obs', 'OBS')
            store.system_after('obs', 'OBS')
            with patch.object(store, 'undo_home') as home:
                self.assertFalse(store.undo('obs', run=lambda argv: 1, out=lambda *a: None))
                home.assert_not_called()


class Guard(unittest.TestCase):
    def test_runner_records_undo_even_when_the_step_fails(self):
        seen = []

        class Recorder:
            def before(self, task):
                seen.append(('before', task.id))

            def after(self, task):
                seen.append(('after', task.id))
        with tempfile.TemporaryDirectory() as tmp:
            journal = Journal(Path(tmp) / 'state')
            data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
            with journal.locked():
                code = Runner(journal, data, backend=lambda argv: 1, guard=Recorder()).run(
                    [Task('a', ('false',), lambda: True)])
        self.assertEqual(code, 1)
        self.assertEqual(seen, [('before', 'a'), ('after', 'a')])


class UndoFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'XDG_STATE_HOME': self.tmp.name})
        self.env.start()
        self.home = Path(self.tmp.name) / 'home'
        self.home.mkdir()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def record_desktop_change(self, journal):
        store = undo.Store(journal.root / 'undo')
        specs = [(str(self.home / 'mimeapps.list'), False)]
        store.home_before('desktop', specs)
        (self.home / 'mimeapps.list').write_text('dotfiles')
        store.home_after('desktop', specs)
        return store

    def test_undo_step_reverts_and_marks_the_step_to_run_again(self):
        journal = Journal()
        data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
        data['tasks'] = {'desktop': dict(status='done', attempts=1), 'prune': dict(status='done', attempts=1)}
        lines = []
        with journal.locked():
            self.record_desktop_change(journal)
            journal.save(data)
            ok = undo.undo_step(journal, data, 'desktop', run=lambda argv: 0, confirm=lambda q: True, out=lines.append)
        self.assertTrue(ok)
        self.assertFalse((self.home / 'mimeapps.list').exists())
        self.assertEqual(journal.load(ROOT)['tasks']['desktop'], dict(status='pending', attempts=1, error='undone'))
        text = '\n'.join(lines)
        self.assertIn('Desktop settings', text)
        self.assertIn('gsettings', text)  # the undo_note
        self.assertIn('prune', text)      # done steps that depend on it are named

    def test_saying_no_changes_nothing(self):
        journal = Journal()
        data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
        data['tasks'] = {'desktop': dict(status='done', attempts=1)}
        with journal.locked():
            self.record_desktop_change(journal)
            self.assertFalse(undo.undo_step(journal, data, 'desktop', run=lambda argv: 0,
                                            confirm=lambda q: False, out=lambda *a: None))
        self.assertEqual((self.home / 'mimeapps.list').read_text(), 'dotfiles')

    def test_failure_menu_offers_undo_then_shows_the_menu_again(self):
        import setup_entry
        answers, offered = iter(['undo', 'save']), []

        def execute(repo, journal, data):
            data['tasks']['desktop'] = dict(status='failed', attempts=1, error='backend-failed')
            self.record_desktop_change(journal)
            return 1

        def failure(task, **details):
            offered.append(details['undo'])
            return next(answers)
        with patch.object(undo, 'undo_step', return_value=True) as run_undo:
            setup_entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'),
                                          executor=execute, failure=failure)
        self.assertEqual(run_undo.call_args.args[2], 'desktop')
        self.assertEqual(offered[0], True)

    def test_cli_lists_and_undoes_a_step(self):
        import setup
        journal = Journal()
        data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
        data['tasks'] = {'desktop': dict(status='done', attempts=1)}
        with journal.locked():
            self.record_desktop_change(journal)
            journal.save(data)
        from io import StringIO
        from contextlib import redirect_stdout
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(setup.main(['undo']), 0)
        self.assertIn('desktop', out.getvalue())
        with redirect_stdout(StringIO()), patch('builtins.input', return_value='y'):
            self.assertEqual(setup.main(['undo', 'desktop']), 0)
        self.assertFalse((self.home / 'mimeapps.list').exists())
        with redirect_stdout(StringIO()):
            self.assertEqual(setup.main(['undo', 'desktop']), 1)  # nothing left to undo

    def test_real_runs_record_undo_data(self):
        import setup_entry
        seen = {}

        class FakeRunner:
            def __init__(self, journal, data, **kw):
                seen.update(kw)

            def run(self, tasks):
                return 0
        with patch.object(setup_entry, 'Runner', FakeRunner), \
                patch.object(setup_entry, 'export_selection', lambda *a: None):
            journal = Journal()
            data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
            with journal.locked():
                setup_entry.execute_saved(ROOT, journal, data, task_builder=lambda *a: [])
        self.assertIsInstance(seen['guard'], undo.Guard)


class Contract(unittest.TestCase):
    def setUp(self):
        self.reg = registry.load()

    def test_system_flag_matches_steps_that_use_sudo(self):
        for step in self.reg.steps.values():
            body = (ROOT / 'scripts/bootstrap/phases' / (step.backend + '.fish')).read_text()
            body = body.split('function phase_' + step.id + '\n', 1)[1].split('\nend\n', 1)[0]
            helpers = re.findall(r'^\s+(\w+)$', body, re.M)
            for name in helpers:  # one level of helper functions called on their own line
                match = re.search(r'^function ' + name + r'\b.*?\nend\n', (ROOT / 'scripts/bootstrap/phases' /
                                  (step.backend + '.fish')).read_text(), re.M | re.S)
                body += match.group(0) if match else ''
            self.assertEqual(step.system, 'sudo ' in body, step.id)

    def test_stow_files_follow_stows_ignore_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            for rel in ('.config/nvim/init.lua', '.config/nvim/.gitignore', 'README.md', '.config/x/README.md',
                        '.config/x/__pycache__/a.pyc', '.config/x/b.pyc', '.config/x/.git/HEAD', '.config/x/f~'):
                (package / rel).parent.mkdir(parents=True, exist_ok=True)
                (package / rel).write_text('')
            self.assertEqual([str(p) for p in undo.stow_files(package)],
                             ['.config/nvim/init.lua', '.config/x/README.md'])

    def test_only_paths_ending_in_a_slash_are_watched_recursively(self):
        guard = undo.Guard('/x', ROOT, reg=self.reg, home='/h')
        specs = dict(guard.specs(Task('desktop', ('true',), lambda: True)))
        self.assertIs(specs['/h/Pictures/Screenshots'], False)  # thousands of screenshots never get copied
        obs = dict(guard.specs(Task('obs', ('true',), lambda: True)))
        self.assertIs(obs['/h/.var/app/com.obsproject.Studio/config/obs-studio/basic'], True)

    def test_home_steps_watch_only_their_own_files(self):
        self.assertEqual(self.reg.step('stow').home, ('@stow',))
        for ident in ('desktop', 'obs', 'vivaldi', 'git'):
            self.assertTrue(self.reg.step(ident).home, ident)
            for path in self.reg.step(ident).home:
                self.assertTrue(path.startswith('~/'), path)
                self.assertNotIn('.ssh', path)



class AppOwnedFiles(unittest.TestCase):
    def test_noctalia_runtime_settings_are_not_stow_links(self):
        files = {str(p) for p in undo.stow_files(ROOT / 'config/desktop/noctalia')}
        self.assertNotIn('.local/state/noctalia/settings.toml', files)
        self.assertNotIn('.local/state/noctalia/state.toml', files)
        self.assertIn('.config/noctalia/config.toml', files)

    def test_stow_check_accepts_noctalia_owning_its_settings(self):
        import setup_tasks
        rels = {str(rel) for _, rel in setup_tasks._payload(ROOT, ['desktop/noctalia'])}
        self.assertNotIn('.local/state/noctalia/settings.toml', rels)
        self.assertIn('.config/noctalia/config.toml', rels)

    def test_fish_and_python_skip_the_same_files(self):
        lib = (ROOT / 'scripts/lib.fish').read_text()
        self.assertIn(undo.APP_OWNED.pattern, lib)

if __name__ == '__main__':
    unittest.main()
