"""Entry integration uses isolated state and an injected, non-installing backend."""
import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
from setup_state import Journal, Task, new_state
import setup


class Entry(unittest.TestCase):
    def test_saved_selection_is_verified_before_backend_and_resumes(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / 'state')
            data = new_state(ROOT, 'desktop', setup.resolve(setup.catalog(ROOT, 'desktop'), {})['selected'])
            installed = Path(directory) / 'installed'
            calls = []

            def tasks(repo, saved, selection_file):
                self.assertIn('ID\tconfig:shell/fish', setup.export_selection(repo, saved['profile'], selection_file))
                return [Task('fake', ('fake-installer',), installed.exists)]

            def backend(argv):
                self.assertEqual(journal.load(ROOT)['tasks']['fake']['status'], 'running')
                calls.append(argv)
                installed.touch()
                return 0

            with journal.locked():
                self.assertEqual(entry.execute_saved(ROOT, journal, data, task_builder=tasks, backend=backend), 0)
                self.assertEqual(entry.execute_saved(ROOT, journal, journal.load(ROOT), task_builder=tasks, backend=backend), 0)
            self.assertEqual(len(calls), 1)
            self.assertEqual((journal.root / 'selection.json').stat().st_mode & 0o777, 0o600)

    def test_save_only_records_choices_without_running_backend(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
                def wizard(model):
                    return model.decision('save')
                def forbidden(*args, **kwargs):
                    self.fail('Save must not install anything')
                self.assertEqual(entry.interactive_setup(ROOT, 'desktop', wizard=wizard, executor=forbidden), 0)
                saved = Journal().load(ROOT)
                self.assertIn('feature:projects', saved['selection'])
                self.assertFalse(saved['cleanup_confirmed'])
                self.assertEqual(saved['tasks'], {})

    def test_resume_reopens_saved_profile_on_review_before_running(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
                journal = Journal()
                data = new_state(ROOT, 'wsl', setup.resolve(setup.catalog(ROOT, 'wsl'), {})['selected'])
                with journal.locked():
                    journal.save(data)
                def execute(repo, locked, saved):
                    self.assertEqual(saved['profile'], 'wsl')
                    self.assertTrue(locked._locked)
                    return 0
                def wizard(model):
                    self.assertEqual((model.profile, model.page), ('wsl', len(entry.PAGES) - 1))
                    return model.decision('start')
                self.assertEqual(entry.interactive_setup(ROOT, 'desktop', resume=True,
                                                        wizard=wizard, executor=execute), 0)

    def test_failed_action_retries_only_after_explicit_choice(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
                calls = []
                answers = []
                def execute(*args):
                    calls.append('execute')
                    return 1 if len(calls) == 1 else 0
                def failure(task, **details):
                    answers.append(task)
                    return 'retry'
                code = entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'),
                                               executor=execute, failure=failure)
                self.assertEqual(code, 0)
                self.assertEqual(len(calls), 2)
                self.assertEqual(len(answers), 1)

    def test_failure_screen_gets_the_step_title_and_log_tail(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
                seen = []

                def execute(repo, journal, data):
                    data['tasks']['flatpak'] = dict(status='failed', attempts=1, error='backend-failed')
                    logs = journal.root / 'logs'
                    logs.mkdir(mode=0o700)
                    (logs / 'flatpak.log').write_text('\n'.join(f'n{i}' for i in range(30)) + '\n')
                    return 1

                def failure(task, **details):
                    seen.append((task, details))
                    return 'save'
                entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'),
                                        executor=execute, failure=failure)
        task, details = seen[0]
        self.assertEqual(task, 'flatpak')
        self.assertEqual(details['title'], 'Flatpak apps')
        self.assertEqual(details['lines'][-1], 'n29')
        self.assertTrue(details['log'].endswith('logs/flatpak.log'))

    def test_existing_screen_preset_is_the_initial_wizard_choice(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'theme.conf'
            path.write_text('[Theme]\nCurrent=silent-dotfiles-berserk\n')
            self.assertEqual(entry.installed_screen_theme(path), 'berserk')
            path.write_text('[Theme]\nCurrent=foreign-theme\n')
            self.assertEqual(entry.installed_screen_theme(path), 'rei')

    def test_invalid_saved_selection_never_calls_backend(self):
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / 'state')
            data = new_state(ROOT, 'desktop', ['not-a-catalog-item'])
            def forbidden(*args, **kwargs):
                self.fail('invalid selection must not reach backend')
            with journal.locked():
                with self.assertRaisesRegex(ValueError, 'unknown'):
                    entry.execute_saved(ROOT, journal, data, task_builder=forbidden, backend=forbidden)


if __name__ == '__main__':
    unittest.main()
