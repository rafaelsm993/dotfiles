"""Isolated journal and runner tests: no live installers or authentication."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[2] / 'scripts/bootstrap/setup_state.py'
spec = importlib.util.spec_from_file_location('setup_state', MODULE)
state = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = state
spec.loader.exec_module(state)


class ProfileTests(unittest.TestCase):
    def test_every_registry_profile_can_be_saved(self):
        # Fresh Windows VM, 2026-12-25: Start crashed with "invalid journal repository or profile"
        # because the journal kept its own (desktop, wsl) list.
        for profile in ('desktop', 'wsl', 'windows'):
            state.validate_state(state.new_state('/r', profile, []))
        with self.assertRaises(state.StateError):
            state.validate_state(state.new_state('/r', 'mac', []))


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.journal = state.Journal(self.root / 'state')

    def test_private_atomic_journal_and_exclusive_lock(self):
        with self.journal.locked():
            data = state.new_state(self.repo, 'desktop', ['config:shell/fish'])
            self.journal.save(data)
            self.assertEqual(self.journal.load(self.repo), data)
            self.assertEqual(stat.S_IMODE(self.journal.root.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(self.journal.path.stat().st_mode), 0o600)
            with self.assertRaises(state.StateError):
                with state.Journal(self.journal.root).locked():
                    pass
            with patch.object(state.os, 'replace', side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    self.journal.save(dict(data, screen_theme='berserk'))
            self.assertEqual(self.journal.load(self.repo), data)
            self.assertEqual(sorted(p.name for p in self.journal.root.iterdir()), ['journal.json', 'run.lock'])

    def test_corrupt_unknown_moved_and_reset_are_safe(self):
        with self.journal.locked():
            self.journal.path.write_text('{broken')
            with self.assertRaises(state.StateError):
                self.journal.load(self.repo)
            self.assertEqual(self.journal.path.read_text(), '{broken')
            self.journal.path.write_text('{"schema": 999}')
            with self.assertRaises(state.StateError):
                self.journal.load(self.repo)
            data = state.new_state(self.repo, 'desktop', [])
            self.journal.save(data)
            with self.assertRaises(state.StateError):
                self.journal.load(self.root / 'moved')
            with self.assertRaises(state.StateError):
                self.journal.reset(confirmed=False)
            self.journal.reset(confirmed=True)
            self.assertIsNone(self.journal.load(self.repo))
            self.assertTrue(self.repo.is_dir())

    def test_runner_saves_running_and_preserves_success_on_failure(self):
        calls = []
        data = state.new_state(self.repo, 'desktop', [])
        def backend(argv):
            calls.append(argv)
            self.assertEqual(self.journal.load(self.repo)['tasks'][argv[-1]]['status'], 'running')
            return 9 if argv[-1] == 'second' else 0
        tasks = [state.Task(name, ('fake', name), verify=lambda: True,
                            depends=(() if name == 'first' else ('first',)))
                 for name in ('first', 'second')]
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=backend)
            self.assertEqual(runner.run(tasks), 1)
            self.assertEqual(data['tasks']['first']['status'], 'done')
            self.assertEqual(data['tasks']['second']['status'], 'failed')
            self.assertEqual(data['tasks']['second']['attempts'], 1)
            self.assertEqual(calls, [('fake', 'first'), ('fake', 'second')])
            resumed = state.Runner(self.journal, self.journal.load(self.repo), backend=lambda argv: calls.append(argv) or 0)
            self.assertEqual(resumed.run(tasks), 0)
            self.assertEqual(calls[-1], ('fake', 'second'))
            self.assertEqual(len(calls), 3)
            self.assertEqual(resumed.data['tasks']['second']['attempts'], 2)

    def test_drift_rechecks_dependents_and_reruns_only_failing_ones(self):
        (self.repo / 'a').write_text('old')
        b_ok = [True]
        tasks = [state.Task('a', ('fake', 'a'), lambda: True, inputs=('a',)),
                 state.Task('b', ('fake', 'b'), lambda: b_ok[0], depends=('a',)),
                 state.Task('c', ('fake', 'c'), lambda: True)]
        calls = []
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv[-1]) or 0)
            self.assertEqual(runner.run(tasks), 0)
            self.assertTrue(all(record['status'] == 'done' for record in data['tasks'].values()))
            (self.repo / 'a').write_text('dirty change')
            self.assertEqual(runner.run(tasks), 0)
            self.assertEqual(calls, ['a', 'b', 'c', 'a'])  # b still passes its check: kept done
            (self.repo / 'a').write_text('another change')
            b_ok[0] = False
            def backend(argv):
                calls.append(argv[-1])
                if argv[-1] == 'b':
                    b_ok[0] = True  # running b fixes it
                return 0
            runner.backend = backend
            self.assertEqual(runner.run(tasks), 0)
            self.assertEqual(calls, ['a', 'b', 'c', 'a', 'a', 'b'])  # b's check failed: re-run
            self.assertTrue(all(record['status'] == 'done' for record in data['tasks'].values()))

    def test_guided_steps_are_offered_in_order_and_skip_keeps_them_for_later(self):
        ids = ('git', 'repos', 'hermes')
        tasks = [state.Task('a', ('fake', 'a'), lambda: True),
                 state.Task('git', ('fake', 'git'), lambda: True, guided=True),
                 state.Task('repos', ('fake', 'repos'), lambda: True, depends=('git',), guided=True),
                 state.Task('hermes', ('fake', 'hermes'), lambda: True, guided=True),
                 state.Task('verify', ('fake', 'verify'), lambda: True)]

        class Backend:
            def __init__(self, skip):
                self.skip, self.calls, self.offers = skip, [], []

            def __call__(self, argv):
                self.calls.append(argv[-1])
                return 0

            def offer(self, task, position, guided):
                self.offers.append((task.id, position, tuple(guided)))
                return task.id not in self.skip
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            first = Backend({'git'})
            self.assertEqual(state.Runner(self.journal, data, backend=first).run(tasks), 0)
            # repos needs git: skipped with it, without asking.
            self.assertEqual(first.offers, [('git', 1, ids), ('hermes', 3, ids)])
            self.assertEqual(first.calls, ['a', 'hermes', 'verify'])
            for skipped in ('git', 'repos'):
                self.assertEqual((data['tasks'][skipped]['status'], data['tasks'][skipped]['error']), ('pending', 'skipped'))
            state.validate_state(data)
            later = Backend(set())
            self.assertEqual(state.Runner(self.journal, self.journal.load(self.repo), backend=later).run(tasks), 0)
            self.assertEqual(later.offers, [('git', 1, ids), ('repos', 2, ids)])
            self.assertEqual(later.calls, ['git', 'repos'])

    def test_reboot_pause_comes_once_right_before_the_first_guided_step(self):
        tasks = [state.Task('a', ('fake', 'a'), lambda: True),
                 state.Task('git', ('fake', 'git'), lambda: True, guided=True),
                 state.Task('hermes', ('fake', 'hermes'), lambda: True, guided=True)]
        events = []

        class Backend:
            def __call__(self, argv):
                events.append(argv[-1])
                return 0

            def offer(self, task, position, guided):
                events.append('offer ' + task.id)
                return True
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=Backend(),
                                  before_guided=lambda: events.append('pause') or False)
            self.assertEqual(runner.run(tasks), 23)   # rebooting: guided steps after the next login
            self.assertEqual(events, ['a', 'pause'])
            self.assertEqual(data['tasks']['git']['status'], 'pending')
            events.clear()
            runner.before_guided = lambda: events.append('pause') or True
            self.assertEqual(runner.run(tasks), 0)
            self.assertEqual(events, ['pause', 'offer git', 'git', 'offer hermes', 'hermes'])

    def test_a_failed_system_step_stops_before_any_guided_step(self):
        tasks = [state.Task('a', ('fake', 'a'), lambda: False),
                 state.Task('git', ('fake', 'git'), lambda: True, guided=True)]
        offers = []

        class Backend:
            def __call__(self, argv):
                return 0

            def offer(self, task, position, guided):
                offers.append(task.id)
                return True
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            self.assertEqual(state.Runner(self.journal, data, backend=Backend()).run(tasks), 1)
        self.assertEqual(offers, [])

    def test_interrupt_and_exception_are_sanitized_and_retried(self):
        data = state.new_state(self.repo, 'desktop', [])
        task = state.Task('a', ('fake', 'a'), lambda: True)
        def interrupted(argv):
            raise KeyboardInterrupt()
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=interrupted)
            self.assertEqual(runner.run([task]), 130)
            self.assertNotEqual(data['tasks']['a']['status'], 'done')
            def broken(argv):
                raise OSError('SECRET-RAW-ERROR')
            runner.backend = broken
            self.assertEqual(runner.run([task]), 1)
            self.assertNotIn('SECRET', self.journal.path.read_text())
            runner.backend = lambda argv: 0
            self.assertEqual(runner.run([task]), 0)
            self.assertEqual(data['tasks']['a']['attempts'], 3)

    def test_done_is_reprobed_and_zero_exit_needs_verification(self):
        data = state.new_state(self.repo, 'desktop', [])
        ready = [True]
        calls = []
        task = state.Task('a', ('fake',), lambda: ready[0])
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv) or 0)
            self.assertEqual(runner.run([task]), 0)
            ready[0] = False
            self.assertEqual(runner.run([task]), 1)
            self.assertEqual(len(calls), 2)
            self.assertEqual(data['tasks']['a']['error'], 'verification-failed')

    def test_invalid_graph_rejected_before_any_execution(self):
        tasks = [state.Task('a', ('fake',), lambda: True),
                 state.Task('b', ('fake',), lambda: True, depends=('missing',))]
        calls = []
        with self.journal.locked():
            runner = state.Runner(self.journal, state.new_state(self.repo, 'desktop', []),
                                  backend=lambda argv: calls.append(argv) or 0)
            with self.assertRaises(state.StateError):
                runner.run(tasks)
            self.assertEqual(calls, [])

    def test_auth_records_checkpoint_and_continues_only_after_live_probe(self):
        data = state.new_state(self.repo, 'desktop', [])
        unlocked = [False]
        calls = []
        def backend(argv):
            calls.append(argv)
            if argv == ('sudo', '-v'):
                self.assertEqual(self.journal.load(self.repo)['checkpoint']['kind'], 'auth')
                unlocked[0] = True
            return 0
        auth = state.Auth(lambda: unlocked[0], ('sudo', '-v'))
        task = state.Task('a', ('fake',), lambda: True, auth=auth)
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=backend)
            self.assertEqual(runner.run([task]), 0)
            self.assertEqual(calls, [('sudo', '-v'), ('fake',)])
            self.assertIsNone(data['checkpoint'])
            unlocked[0] = False
            data['tasks']['a']['status'] = 'pending'
            runner.backend = lambda argv: 1
            self.assertEqual(runner.run([task]), 20)
            self.assertEqual(data['tasks']['a']['status'], 'blocked')
            self.assertEqual(data['tasks']['a']['attempts'], 1)
            runner.backend = lambda argv: 0  # Enter/exit 0 is not proof of auth.
            self.assertEqual(runner.run([task]), 20)

    def test_session_and_reboot_checkpoints_require_real_change(self):
        data = state.new_state(self.repo, 'desktop', [])
        identity = {'boot': 'boot-a', 'session': 'login-a'}
        ready = [False]
        calls = []
        task = state.Task('a', ('fake',), lambda: True)
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv) or 0,
                                  identity=lambda: dict(identity), probes={'groups': lambda: ready[0]})
            runner.request_checkpoint('login', 'a', condition='groups')
            self.assertEqual(runner.run([task]), 21)
            ready[0] = True
            self.assertEqual(runner.run([task]), 21)
            identity['session'] = 'login-b'
            self.assertEqual(runner.run([task]), 0)
            runner.request_checkpoint('reboot', 'a', confirmed=False)
            self.assertIsNone(data['checkpoint'])
            runner.request_checkpoint('reboot', 'a', confirmed=True)
            self.assertEqual(runner.run([task]), 22)
            identity['boot'] = 'boot-b'
            self.assertEqual(runner.run([task]), 0)
            self.assertEqual(calls, [('fake',)])
            self.assertEqual(sorted(p.name for p in self.journal.root.iterdir()), ['journal.json', 'run.lock'])

    def test_cleanup_requires_separate_confirmation(self):
        data = state.new_state(self.repo, 'desktop', ['remove:firefox'])
        task = state.Task('prune', ('fake',), lambda: True, cleanup=True)
        calls = []
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv) or 0)
            self.assertEqual(runner.run([task]), 2)
            self.assertEqual(calls, [])
            data['cleanup_confirmed'] = True
            self.assertEqual(runner.run([task]), 0)

    def test_schema_rejects_unknown_secret_fields_and_corrupt_task_shape(self):
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            self.journal.save(data)
            bad = dict(data, password='never-write-this')
            with self.assertRaises(state.StateError):
                self.journal.save(bad)
            self.assertNotIn('never-write', self.journal.path.read_text())
            bad = dict(data, tasks={'a': {'status': 'done', 'attempts': -1}})
            self.journal.path.write_text(json.dumps(bad))
            with self.assertRaises(state.StateError):
                self.journal.load(self.repo)

    def test_dependent_is_rechecked_after_an_interrupt_and_runs_if_broken(self):
        (self.repo / 'a').write_text('old')
        calls, checked, b_ok = [], [], [True]

        def check_b():
            checked.append('b')
            return b_ok[0]
        data = state.new_state(self.repo, 'desktop', [])
        tasks = [state.Task('a', ('fake', 'a'), lambda: True, inputs=('a',)),
                 state.Task('b', ('fake', 'b'), check_b, depends=('a',))]
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv[-1]) or 0)
            self.assertEqual(runner.run(tasks), 0)
            (self.repo / 'a').write_text('new')
            def crash_after_a(payload):
                original_save(payload)
                if calls == ['a', 'b', 'a'] and payload['tasks']['a']['status'] == 'done':
                    raise SystemExit(99)
            original_save = self.journal.save
            with patch.object(self.journal, 'save', side_effect=crash_after_a):
                # Simulate a hard death after successful prerequisite save.
                with self.assertRaises(SystemExit):
                    runner.run(tasks)
            calls.clear()
            checked.clear()
            b_ok[0] = False  # the new prerequisite broke b; its check must catch that on resume

            def backend(argv):
                calls.append(argv[-1])
                b_ok[0] = True
                return 0
            resumed = state.Runner(self.journal, self.journal.load(self.repo), backend=backend)
            self.assertEqual(resumed.run(tasks), 0)
            self.assertIn('b', checked)
            self.assertEqual(calls, ['b'])

    def test_real_fake_backend_failure_resume_and_exact_argv(self):
        fake = self.root / 'fake-fish.py'
        log = self.root / 'argv.jsonl'
        flag = self.root / 'failed-once'
        fake.write_text('import json,pathlib,sys\n'
                        f'p=pathlib.Path({str(log)!r})\n'
                        'with p.open("a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n'
                        f'flag=pathlib.Path({str(flag)!r})\n'
                        'if sys.argv[-1]=="second" and not flag.exists():\n'
                        ' flag.touch();sys.exit(7)\n')
        tasks = [state.Task(name, (sys.executable, str(fake), '--profile', 'desktop', '--only', name),
                            lambda: True) for name in ('first', 'second')]
        with self.journal.locked():
            data = state.new_state(self.repo, 'desktop', [])
            self.assertEqual(state.Runner(self.journal, data).run(tasks), 1)
            self.assertEqual(state.Runner(self.journal, self.journal.load(self.repo)).run(tasks), 0)
        self.assertEqual([json.loads(x) for x in log.read_text().splitlines()],
                         [['--profile', 'desktop', '--only', name] for name in ('first', 'second', 'second')])

    def test_live_auth_helpers_are_injected_and_fail_closed(self):
        public = self.root / 'id_ed25519.pub'
        public.write_text('public-key-fixture')
        calls = []
        def probe(argv):
            calls.append(argv)
            return 0
        auth = state.ssh_auth(public, 'git@github.com:owner/private.git', probe_backend=probe)
        self.assertTrue(auth.probe())
        self.assertEqual(calls[0], ('ssh-add', '-T', str(public)))
        self.assertIn('BatchMode=yes', calls[1][2])
        self.assertEqual(calls[1][-2:], ('ls-remote', 'git@github.com:owner/private.git'))
        self.assertEqual(auth.command, ('ssh-add', str(public.with_suffix(''))))
        denied = state.ssh_auth(public, 'git@github.com:owner/private.git', probe_backend=lambda argv: 1)
        self.assertFalse(denied.probe())
        missing = state.ssh_auth(self.root / 'missing.pub', 'git@github.com:owner/private.git', probe_backend=probe)
        self.assertFalse(missing.probe())
        self.assertEqual(missing.command, ())
        self.assertEqual(state.sudo_auth(probe_backend=probe).command, ('sudo', '-v'))
        with self.assertRaises(state.StateError):
            state.ssh_auth(public, 'https://token@github.com/owner/private', probe_backend=probe)

    def test_terminal_backend_inherits_fds_and_quiet_probe_times_out(self):
        with patch.object(state.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(state.terminal_backend(('fake',)), 0)
            self.assertEqual(run.call_args.kwargs, {'check': False})
        with patch.object(state.subprocess, 'run', side_effect=subprocess.TimeoutExpired('fake', 1)):
            self.assertEqual(state.quiet_probe(('fake',)), 124)

    def test_probe_finds_a_tool_winget_installed_after_the_wizard_started(self):
        # Windows: MSYS2 copies PATH once, so the wizard's own PATH lacks WinGet\Links for tools the
        # winget step just installed; `mise where` hit OSError -> verification-failed although all
        # tools were there (fresh VM, 2026-12-30). On a miss, re-read the Windows PATH and retry once.
        calls = []
        def run(argv, **kw):
            calls.append(kw['env']['PATH'])
            if '/c/Users/u/AppData/Local/Microsoft/WinGet/Links' not in kw['env']['PATH']:
                raise FileNotFoundError(argv[0])
            return subprocess.CompletedProcess(argv, 0)
        fresh = '/usr/bin:/c/Users/u/AppData/Local/Microsoft/WinGet/Links'
        with patch.dict(state.os.environ, {'PATH': '/usr/bin'}), \
             patch.object(state.subprocess, 'run', side_effect=run), \
             patch.object(state, 'windows_path', return_value=fresh):
            self.assertEqual(state.quiet_probe(('mise', 'where', 'node')), 0)
            self.assertEqual(state.os.environ['PATH'], fresh)   # later probes and steps see it too
        self.assertEqual(len(calls), 2)
        with patch.dict(state.os.environ, {'PATH': '/usr/bin'}), \
             patch.object(state.subprocess, 'run', side_effect=FileNotFoundError('nope')), \
             patch.object(state, 'windows_path', return_value=None):   # Linux: nothing to re-read
            self.assertEqual(state.quiet_probe(('nope',)), 127)

    def test_missing_repo_and_invalid_task_stop_before_spawning(self):
        data = state.new_state(self.root / 'unmounted', 'desktop', [])
        calls = []
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv) or 0)
            with self.assertRaises(state.StateError):
                runner.run([state.Task('a', ('fake',), lambda: True)])
            self.assertFalse((self.root / 'unmounted').exists())
            runner.data = state.new_state(self.repo, 'desktop', [])
            with self.assertRaises(state.StateError):
                runner.run([state.Task('a', ('fake',), None)])
            self.assertEqual(calls, [])

    def test_child_sigint_exit_is_saved_as_interrupt(self):
        data = state.new_state(self.repo, 'desktop', [])
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: -2)
            self.assertEqual(runner.run([state.Task('a', ('fake',), lambda: True)]), 130)
            self.assertEqual(data['tasks']['a']['status'], 'pending')

    def test_nested_lock_refusal_does_not_lose_original_lock(self):
        with self.journal.locked():
            with self.assertRaises(state.StateError):
                with self.journal.locked():
                    pass
            self.journal.save(state.new_state(self.repo, 'desktop', []))

    def test_deselected_auth_task_clears_obsolete_checkpoint_without_prompt(self):
        data = state.new_state(self.repo, 'desktop', [])
        calls = []
        task = state.Task('projects', ('fake',), lambda: True, auth=state.Auth(lambda: False))
        with self.journal.locked():
            runner = state.Runner(self.journal, data, backend=lambda argv: calls.append(argv) or 0)
            self.assertEqual(runner.run([task]), 20)
            self.assertEqual(runner.run([]), 0)
            self.assertIsNone(data['checkpoint'])
            self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
