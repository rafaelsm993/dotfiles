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

    def test_resume_adds_required_rows_that_are_newer_than_the_saved_selection(self):
        # Fresh VM, 2026-12-30: Python.Python.3.13 joined winget-dev.txt (required) after the wizard ran,
        # and --resume died with "required: package:winget:Python.Python.3.13" before any step.
        entry = importlib.import_module('setup_entry')
        new = 'package:winget:Python.Python.3.13'
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
                journal = Journal()
                full = setup.resolve(setup.catalog(ROOT, 'windows'), {})['selected']
                with journal.locked():
                    journal.save(new_state(ROOT, 'windows', [i for i in full if i != new]))
                ran = []
                def execute(repo, locked, saved):
                    ran.append(saved['selection'])
                    return 0
                self.assertEqual(entry.interactive_setup(ROOT, 'desktop', resume=True,
                                                        wizard=lambda model: model.decision('start'),
                                                        executor=execute), 0)
                self.assertIn(new, ran[0])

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



class RebootOffer(unittest.TestCase):
    """After a step that only applies after a reboot ran: ask, reboot on yes, continue at the next login."""

    def run_saved(self, code, ran, *, yes, failure='save'):
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')
        saved = new_state(ROOT, 'desktop', [])
        asked, rebooted, out = [], [], []

        def execute(repo, locked, data):
            for step in ran:
                data['tasks'][step] = dict(status='done', attempts=1)
            if code == 1:
                data['tasks']['repos'] = dict(status='failed', attempts=1)
            return code

        def offer(*args, **kwargs):
            return entry.offer_reboot(*args, ask=lambda q: asked.append(q) or yes,
                                      reboot=lambda: rebooted.append(True), out=out.append, **kwargs)
        with journal.locked():
            result = entry.run_saved(ROOT, journal, saved, executor=execute,
                                     failure=lambda *a, **k: failure, reboot_offer=offer)
        self.marker = journal.root / 'resume-at-login'
        return result, asked, rebooted, '\n'.join(out)

    def test_no_reboot_step_ran_means_no_question(self):
        _, asked, rebooted, _ = self.run_saved(0, ['packages'], yes=True)
        self.assertEqual((asked, rebooted), ([], []))

    def test_finished_run_reboots_on_yes_without_a_login_resume(self):
        _, asked, rebooted, text = self.run_saved(0, ['services', 'shell'], yes=True)
        self.assertEqual(len(asked), 1)
        self.assertEqual(rebooted, [True])
        self.assertIn('groups', text)
        self.assertFalse(self.marker.exists())

    def test_steps_left_arm_a_one_shot_resume_at_the_next_login(self):
        result, _, rebooted, text = self.run_saved(1, ['loginactivate'], yes=True)
        self.assertEqual(rebooted, [True])
        self.assertEqual(self.marker.read_text().strip(), str(ROOT))
        self.assertEqual(self.marker.stat().st_mode & 0o777, 0o600)
        self.assertIn('continues the setup', text)

    def test_saying_no_says_what_waits_for_the_reboot_and_how_to_continue(self):
        _, _, rebooted, text = self.run_saved(1, ['services'], yes=False)
        self.assertEqual(rebooted, [])
        self.assertFalse(self.marker.exists())
        self.assertIn('./bootstrap.sh --resume', text)

    def test_reboot_offer_gets_the_path_after_the_move(self):
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')
        seen = []
        with journal.locked():
            entry.run_saved(ROOT, journal, new_state(ROOT, 'desktop', []), executor=lambda *a: 1,
                            failure=lambda *a, **k: 'save', relocate=lambda *a: Path('/mnt/FILES/Projects/dotfiles'),
                            reboot_offer=lambda repo, *a, **k: seen.append(repo))
        self.assertEqual(seen, [Path('/mnt/FILES/Projects/dotfiles')])

    def test_a_failed_run_never_moves_the_dotfiles(self):
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')
        moved = []
        with journal.locked():
            entry.run_saved(ROOT, journal, new_state(ROOT, 'desktop', []), executor=lambda *a: 1,
                            failure=lambda *a, **k: 'save', relocate=lambda *a: moved.append(a) or ROOT,
                            reboot_offer=lambda *a, **k: None)
        self.assertEqual(moved, [])

    def test_skipped_guided_steps_are_named_with_how_to_do_them_later(self):
        import contextlib, io
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')

        def execute(repo, locked, data):
            data['tasks']['hermes'] = dict(status='pending', attempts=0, error='skipped')
            return 0
        out = io.StringIO()
        with journal.locked(), contextlib.redirect_stdout(out):
            entry.run_saved(ROOT, journal, new_state(ROOT, 'desktop', []), executor=execute,
                            relocate=lambda repo, *a: repo, reboot_offer=lambda *a, **k: None)
        self.assertIn('Skipped for now: Hermes Agent', out.getvalue())
        self.assertIn('./bootstrap.sh --resume', out.getvalue())

    def test_reboot_comes_before_the_guided_steps_and_continues_after_login(self):
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')
        saved = new_state(ROOT, 'desktop', [])
        saved['tasks']['services'] = dict(status='done', attempts=1)
        asked, rebooted, out = [], [], []

        def offer(*args, **kwargs):
            return entry.offer_reboot(*args, ask=lambda q: asked.append(q) or True,
                                      reboot=lambda: rebooted.append(True), out=out.append, **kwargs)
        hook = entry.GuidedReboot(ROOT, journal, saved, before={'services': 0}, offer=offer)
        with journal.locked():
            self.assertFalse(hook())                 # stop: the machine is rebooting
        self.assertEqual(rebooted, [True])
        self.assertTrue((journal.root / 'resume-at-login').is_file())
        self.assertIn('desktop', '\n'.join(out))
        self.assertTrue(hook.asked)

    def test_rebooting_moves_the_dotfiles_to_the_drive_first_and_resumes_there(self):
        entry = importlib.import_module('setup_entry')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        journal = Journal(Path(directory.name) / 'state')
        drive = Path(directory.name) / 'FILES/Projects/dotfiles'
        drive.mkdir(parents=True)
        saved = new_state(ROOT, 'desktop', [])
        saved['tasks']['services'] = dict(status='done', attempts=1)
        moved, order = [], []

        def relocate(repo, journal, saved):
            moved.append(repo)
            order.append('move')
            return drive

        def offer(*args, **kwargs):
            return entry.offer_reboot(*args, ask=lambda q: True, reboot=lambda: order.append('reboot'),
                                      out=lambda line: None, **kwargs)
        hook = entry.GuidedReboot(ROOT, journal, saved, before={'services': 0}, offer=offer, relocate=relocate)
        with journal.locked():
            self.assertFalse(hook())
        self.assertEqual(order, ['move', 'reboot'])
        self.assertEqual((journal.root / 'resume-at-login').read_text().strip(), str(drive.resolve()))

    def test_declining_the_reboot_leaves_the_dotfiles_where_they_are(self):
        entry = importlib.import_module('setup_entry')
        saved = new_state(ROOT, 'desktop', [])
        saved['tasks']['services'] = dict(status='done', attempts=1)

        def offer(*args, **kwargs):
            return entry.offer_reboot(*args, ask=lambda q: False, reboot=lambda: self.fail('rebooted'),
                                      out=lambda line: None, **kwargs)
        hook = entry.GuidedReboot(ROOT, None, saved, before={'services': 0}, offer=offer,
                                  relocate=lambda *a: self.fail('moved without a reboot'))
        self.assertTrue(hook())

    def test_no_reboot_reason_means_the_guided_steps_just_start(self):
        entry = importlib.import_module('setup_entry')
        saved = new_state(ROOT, 'desktop', [])
        saved['tasks']['services'] = dict(status='done', attempts=1)
        hook = entry.GuidedReboot(ROOT, None, saved, before={'services': 1},
                                  offer=lambda *a, **k: self.fail('asked without a reason'))
        self.assertTrue(hook())
        self.assertFalse(hook.asked)

    def test_interrupt_asks_nothing(self):
        _, asked, _, _ = self.run_saved(130, ['services'], yes=True)
        self.assertEqual(asked, [])

    def test_login_resume_script_is_one_shot_and_hyprland_runs_it_at_start(self):
        script = ROOT / 'config/desktop/hypr/.local/bin/dotfiles-resume-at-login'
        self.assertTrue(os.access(script, os.X_OK))
        text = script.read_text()
        self.assertIn('rm -f "$marker"', text)
        self.assertLess(text.index('rm -f "$marker"'), text.index('exec '))
        lua = (ROOT / 'config/desktop/hypr/.config/hypr/hyprland.lua').read_text()
        start = lua[lua.index('hl.on("hyprland.start"'):]
        self.assertIn('dotfiles-resume-at-login', start[:start.index('end)')])


class MoveToDrive(unittest.TestCase):
    """A clone in the home folder moves to <FILES>/Projects/dotfiles once the drive mounts at boot."""

    def setUp(self):
        self.entry = importlib.import_module('setup_entry')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.home, self.mnt = base / 'home', base / 'mnt'
        self.old = self.home / 'Projects/dotfiles'
        (self.old / 'config/shell/foo/.config/foo').mkdir(parents=True)
        (self.old / 'config/shell/foo/.config/foo/a.conf').write_text('a')
        (self.old / 'bootstrap.sh').write_text('#!/bin/sh\n')
        (self.mnt / 'Projects').mkdir(parents=True)
        link = self.home / '.config/foo/a.conf'
        link.parent.mkdir(parents=True)
        link.symlink_to(os.path.relpath(self.old / 'config/shell/foo/.config/foo/a.conf', link.parent))
        self.link = link
        self.journal = Journal(base / 'state')
        self.saved = new_state(self.old, 'desktop', [])
        self.saved['tasks'] = dict(appsdrive=dict(status='done', attempts=1))

    def tasks(self, repo, data, target):
        return [Task('appsdrive', ('fish', str(Path(repo) / 'bootstrap.fish')), selection=(),
                     verify=lambda: True, inputs=('bootstrap.sh',))]

    def move(self, mounted=True):
        from setup_state import fingerprint
        self.saved['tasks']['appsdrive']['fingerprint'] = fingerprint(self.tasks(self.old, None, None)[0], self.old)
        out = []
        with self.journal.locked():
            self.journal.save(self.saved)
            repo = self.entry.move_to_drive(self.old, self.journal, self.saved, home=self.home, mount=self.mnt,
                                            mounted=lambda path: mounted, task_builder=self.tasks, out=out.append)
        return repo, '\n'.join(out)

    def test_moves_relinks_and_keeps_finished_steps_done(self):
        from setup_state import fingerprint
        repo, text = self.move()
        new = (self.mnt / 'Projects/dotfiles').resolve()
        self.assertEqual(Path(repo).resolve(), new)
        self.assertTrue((new / 'bootstrap.sh').is_file())
        self.assertTrue(self.old.is_symlink())            # old path still works for anything that saved it
        self.assertEqual(self.old.resolve(), new)
        self.assertEqual(self.link.resolve(), new / 'config/shell/foo/.config/foo/a.conf')
        # Points straight at the drive, not through the compatibility link.
        target = os.path.normpath(os.path.join(self.link.parent, os.readlink(self.link)))
        self.assertTrue(target.startswith(str(new) + '/'), target)
        loaded = self.journal.load(new)
        self.assertEqual(loaded['repo'], str(new))
        self.assertEqual(loaded['tasks']['appsdrive']['fingerprint'], fingerprint(self.tasks(new, None, None)[0], new))
        self.assertIn(str(new), text)

    def test_stays_put_until_the_drive_mounts_at_boot(self):
        self.saved['tasks']['appsdrive']['status'] = 'pending'
        repo, _ = self.move()
        self.assertEqual(repo, self.old)
        self.assertFalse(self.old.is_symlink())

    def test_stays_put_when_the_drive_is_not_mounted(self):
        repo, _ = self.move(mounted=False)
        self.assertEqual(repo, self.old)

    def test_a_copy_already_on_the_drive_is_never_overwritten(self):
        (self.mnt / 'Projects/dotfiles').mkdir()
        repo, text = self.move()
        self.assertEqual(repo, self.old)
        self.assertEqual(list((self.mnt / 'Projects/dotfiles').iterdir()), [])
        self.assertIn('already', text)

if __name__ == '__main__':
    unittest.main()
