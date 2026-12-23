"""./bootstrap.sh --sync: fast-forward only, preview, then re-run only what changed."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True

import sync  # noqa: E402
from setup_state import Journal, Task, fingerprint, new_state  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@t', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')


def git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], env=GIT_ENV, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout.strip()


class Repos(unittest.TestCase):
    """A bare origin, the device's clone, and a second clone that pushes 'from another device'."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origin, self.device, self.other = base / 'origin.git', base / 'device', base / 'other'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(self.origin)], env=GIT_ENV, check=True)
        subprocess.run(['git', 'clone', '-q', str(self.origin), str(self.other)], env=GIT_ENV, check=True,
                       stderr=subprocess.DEVNULL)
        git(self.other, 'checkout', '-q', '-b', 'main')
        (self.other / 'flatpak.txt').write_text('com.obsproject.Studio\n')
        (self.other / 'notes.txt').write_text('a\n')
        git(self.other, 'add', '.')
        git(self.other, 'commit', '-qm', 'first')
        git(self.other, 'push', '-q', 'origin', 'main')
        subprocess.run(['git', 'clone', '-q', str(self.origin), str(self.device)], env=GIT_ENV, check=True)
        self.env = patch.dict(os.environ, GIT_ENV)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def push(self, name, text, message='upstream change'):
        (self.other / name).write_text(text)
        git(self.other, 'add', name)
        git(self.other, 'commit', '-qm', message)
        git(self.other, 'push', '-q', 'origin', 'main')

    def test_dirty_worktree_stops_without_touching_files(self):
        self.push('flatpak.txt', 'org.videolan.VLC\n')
        (self.device / 'notes.txt').write_text('my local edit\n')
        before = git(self.device, 'rev-parse', 'HEAD')
        check = sync.check(self.device)
        self.assertFalse(check.ok)
        self.assertIn('notes.txt', '\n'.join(check.lines))
        self.assertEqual((self.device / 'notes.txt').read_text(), 'my local edit\n')
        self.assertEqual(git(self.device, 'rev-parse', 'HEAD'), before)

    def test_untracked_files_do_not_block(self):
        self.push('flatpak.txt', 'org.videolan.VLC\n')
        (self.device / 'scratch.log').write_text('x')
        check = sync.check(self.device)
        self.assertTrue(check.ok, check.lines)
        self.assertEqual(check.behind, 1)

    def test_diverged_branch_stops_with_ahead_behind_counts(self):
        self.push('flatpak.txt', 'org.videolan.VLC\n')
        (self.device / 'notes.txt').write_text('local commit\n')
        git(self.device, 'commit', '-qam', 'local')
        check = sync.check(self.device)
        self.assertFalse(check.ok)
        text = '\n'.join(check.lines)
        self.assertIn('1 commit(s) here', text)
        self.assertIn('1 new on', text)
        self.assertIn('git log --oneline HEAD..@{u}', text)

    def test_no_upstream_stops(self):
        git(self.device, 'checkout', '-q', '-b', 'local-only')
        check = sync.check(self.device)
        self.assertFalse(check.ok)
        self.assertIn('no upstream', '\n'.join(check.lines))

    def test_fast_forward_lists_the_new_commits(self):
        self.push('flatpak.txt', 'org.videolan.VLC\n', 'add VLC')
        check = sync.check(self.device)
        old = git(self.device, 'rev-parse', 'HEAD')
        self.assertEqual(sync.fast_forward(self.device), 0)
        self.assertEqual((self.device / 'flatpak.txt').read_text(), 'org.videolan.VLC\n')
        self.assertIn('add VLC', '\n'.join(sync.commits(self.device, old, check.upstream)))

    def test_up_to_date(self):
        check = sync.check(self.device)
        self.assertTrue(check.ok)
        self.assertEqual(check.behind, 0)


def item(ident, default=True, required=False, phase='flatpak'):
    return dict(id=ident, default=default, required=required, phase=phase, requires=(), source='flatpak.txt')


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / 'flatpak.txt').write_text('one\n')
        (self.repo / 'stow.txt').write_text('one\n')

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, repo, data, selection_file):
        return [Task('stow', ('stow',), lambda: True, inputs=('stow.txt',)),
                Task('flatpak', ('flatpak',), lambda: True, inputs=('flatpak.txt',)),
                Task('verify', ('verify',), lambda: True, depends=('stow', 'flatpak'))]

    def done(self, data):
        for task in self.tasks(self.repo, data, None):
            data['tasks'][task.id] = dict(status='done', attempts=1, fingerprint=fingerprint(task, self.repo))

    def plan(self, data, items, baseline, installed=lambda ident: False):
        return sync.plan(self.repo, data, items, baseline, task_builder=self.tasks,
                         selection_file=self.repo / 'selection.json', installed=installed)

    def test_only_changed_steps_rerun_and_their_dependents_are_rechecked(self):
        items = [item('app:flatpak:one')]
        data = new_state(str(self.repo), 'desktop', ['app:flatpak:one'])
        self.done(data)
        self.assertEqual(self.plan(data, items, {'app:flatpak:one'})['steps'], [])
        (self.repo / 'flatpak.txt').write_text('one\ntwo\n')
        planned = self.plan(data, items, {'app:flatpak:one'})
        self.assertEqual(planned['steps'], ['flatpak'])
        self.assertEqual(planned['recheck'], ['verify'])

    def test_steps_marked_rerun_join_any_run(self):
        tasks = self.tasks(self.repo, None, None)
        data = new_state(str(self.repo), 'desktop', [])
        self.done(data)
        self.assertEqual(sync.changed_steps(tasks, data, {'stow'}), ([], []))
        (self.repo / 'flatpak.txt').write_text('changed\n')
        self.assertEqual(sync.changed_steps(tasks, data, {'stow'}), (['stow', 'flatpak'], ['verify']))

    def test_new_default_items_are_added_new_optional_ones_are_not(self):
        items = [item('app:flatpak:one'), item('app:flatpak:new'), item('app:flatpak:opt', default=False),
                 item('app:flatpak:unticked')]
        data = new_state(str(self.repo), 'desktop', ['app:flatpak:one'])
        result = self.plan(data, items, {'app:flatpak:one', 'app:flatpak:unticked'})
        self.assertEqual(result['added'], ['app:flatpak:new'])
        self.assertEqual(result['selection'], ['app:flatpak:new', 'app:flatpak:one'])

    def test_dropped_package_is_offered_not_selected(self):
        items = [item('package:pacman:fish', phase='packages')]
        data = new_state(str(self.repo), 'desktop', ['package:pacman:fish', 'package:pacman:htop',
                                                     'package:pacman:gone', 'app:flatpak:old'])
        result = self.plan(data, items, {'package:pacman:fish', 'package:pacman:htop', 'package:pacman:gone'},
                           installed=lambda ident: ident in ('package:pacman:htop', 'app:flatpak:old'))
        self.assertEqual(result['selection'], ['package:pacman:fish'])
        self.assertEqual(result['dropped'], ['htop'])
        self.assertEqual(result['dropped_apps'], ['old'])


class Run(unittest.TestCase):
    """The whole command, with git, planning and execution injected."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'XDG_STATE_HOME': self.tmp.name})
        self.env.start()
        self.journal = Journal()
        data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
        with self.journal.locked():
            self.journal.save(data)
        self.ran, self.removed, self.pulled = [], [], []

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def sync(self, *, behind=1, steps=('flatpak',), dropped=(), answers=('start',), ok=True):
        answers = iter(answers)
        check = sync.Check(ok=ok, lines=['dirty: notes.txt'] if not ok else [], behind=behind, upstream='b' * 40)
        planned = dict(selection=['config:shell/fish'], added=[], dropped=list(dropped), dropped_apps=[],
                       steps=list(steps))
        with patch.object(sync, 'check', return_value=check), \
                patch.object(sync, 'fast_forward', side_effect=lambda repo: self.pulled.append(1) or 0), \
                patch.object(sync, 'commits', return_value=['bbbbbbb add VLC']), \
                patch.object(sync, 'plan', return_value=planned):
            return sync.run(ROOT, choose=lambda title, options, body: next(answers),
                            execute=lambda repo, journal, data: self.ran.append(data['selection']) or 0,
                            remove=lambda repo, profile, names: self.removed.append(names) or 0,
                            out=lambda *a: None)

    def test_unsafe_checkout_exits_3_and_pulls_nothing(self):
        self.assertEqual(self.sync(ok=False), 3)
        self.assertEqual((self.pulled, self.ran), ([], []))

    def test_start_runs_the_changed_steps(self):
        self.assertEqual(self.sync(), 0)
        self.assertEqual(self.pulled, [1])
        self.assertEqual(self.ran, [['config:shell/fish']])

    def test_save_and_exit_pulls_but_runs_nothing(self):
        self.assertEqual(self.sync(answers=('save',)), 0)
        self.assertEqual(self.ran, [])

    def test_no_changes_says_up_to_date_and_runs_nothing(self):
        with patch.object(sync, 'fast_forward') as ff:
            lines = []
            check = sync.Check(ok=True, lines=[], behind=0, upstream='a' * 40)
            planned = dict(selection=['config:shell/fish'], added=[], dropped=[], dropped_apps=[], steps=[])
            with patch.object(sync, 'check', return_value=check), patch.object(sync, 'plan', return_value=planned):
                code = sync.run(ROOT, choose=lambda *a: self.fail('nothing to ask'),
                                execute=lambda *a: self.fail('nothing to run'), out=lines.append)
            ff.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn('Up to date', '\n'.join(lines))

    def test_dropped_packages_need_two_explicit_choices(self):
        self.sync(dropped=['htop'], answers=('start',))
        self.assertEqual(self.removed, [])
        self.removed.clear()
        self.sync(dropped=['htop'], answers=('remove', 'no'))
        self.assertEqual(self.removed, [])
        self.sync(dropped=['htop'], answers=('remove', 'yes'))
        self.assertEqual(self.removed, [['htop']])

    def test_cli_and_shell_entry(self):
        import setup
        with patch.object(sync, 'run', return_value=0) as run:
            self.assertEqual(setup.main(['sync']), 0)
        run.assert_called_once()
        self.assertIn('--sync) shift; exec', (ROOT / 'bootstrap.sh').read_text())


class Remove(unittest.TestCase):
    def test_removal_goes_through_prune_with_a_private_list(self):
        seen = {}

        def backend(argv):
            path = Path(argv[argv.index('--remove') + 1])
            seen.update(argv=list(argv), text=path.read_text(), mode=oct(path.stat().st_mode & 0o777))
            return 0
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_STATE_HOME': tmp}):
            self.assertEqual(sync.remove_packages(ROOT, 'desktop', ['htop', 'gone'], backend=backend), 0)
        self.assertEqual(seen['argv'][:6], ['fish', str(ROOT / 'bootstrap.fish'), '--profile', 'desktop',
                                            '--only', 'prune'])
        self.assertEqual(seen['text'], 'htop\ngone\n')
        self.assertEqual(seen['mode'], '0o600')


if __name__ == '__main__':
    unittest.main()
