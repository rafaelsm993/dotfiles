"""Each step announces itself and keeps a private log while its output stays on screen."""
import io
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True

import setup_logs  # noqa: E402
from setup_state import Task  # noqa: E402


def task(ident):
    return Task(ident, ('true',), lambda: True)


class StepLogs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'logs'
        self.screen = io.BytesIO()
        self.out = io.StringIO()
        self.log = setup_logs.StepLog(self.root, out=self.out, screen=self.screen.write)

    def tearDown(self):
        self.tmp.cleanup()

    def test_output_reaches_the_screen_and_a_private_log(self):
        self.log.step(task('flatpak'), 3, 27)
        code = self.log(('sh', '-c', 'printf "\\033[31mred\\033[0m\\n"; seq 1 30; exit 3'))
        self.assertEqual(code, 3)
        self.assertIn(b'30', self.screen.getvalue())
        path = self.root / 'flatpak.log'
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o700)
        self.assertEqual(self.log.tail('flatpak', 10), [str(n) for n in range(21, 31)])
        self.assertIn('red', self.log.tail('flatpak', 40))

    def test_header_shows_registry_title_why_and_log_path(self):
        self.log.step(task('flatpak'), 3, 27)
        text = self.out.getvalue()
        self.assertIn('Step 3/27: Flatpak apps', text)
        self.assertIn('Installs the Flatpak apps', text)
        self.assertIn(str(self.root / 'flatpak.log'), text)

    def test_only_the_last_three_runs_are_kept(self):
        for run in range(5):
            self.log.step(task('stow'), 1, 1)
            self.log(('sh', '-c', f'echo run{run}'))
        names = sorted(p.name for p in self.root.iterdir())
        self.assertEqual(names, ['stow.1.log', 'stow.2.log', 'stow.log'])
        self.assertEqual(self.log.tail('stow'), ['run4'])
        self.assertEqual((self.root / 'stow.2.log').read_text().split(), ['run2'])
        for path in self.root.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_ctrl_c_in_the_step_reports_an_interrupt(self):
        self.log.step(task('npm'), 1, 1)
        self.assertEqual(self.log(('sh', '-c', 'kill -INT $$')), 130)

    def test_a_step_stays_in_the_callers_terminal_session(self):
        # sudo caches the password per terminal session: a step in its own session
        # asked for it again in every system step, and --resume's sudo -v never stuck.
        self.log.step(task('packages'), 1, 1)
        self.assertEqual(self.log(('sh', '-c', 'test -t 1 && set -- $(ps -o sid= -p $$) && echo "sid=$1"')), 0)
        self.assertEqual(self.log.tail('packages'), [f'sid={os.getsid(0)}'])

    def test_interactive_steps_run_straight_on_the_terminal_without_a_log(self):
        # repos draws a curses picker and runs the GitHub sign-in: it needs the real terminal.
        self.log.step(task('repos'), 1, 1)
        self.assertEqual(self.log(('sh', '-c', 'exit 0')), 0)
        self.assertFalse((self.root / 'repos.log').exists())
        self.assertIn('no log', self.out.getvalue())

    def test_auth_commands_run_on_the_real_terminal_not_the_log(self):
        self.log.step(task('packages'), 1, 1)
        self.assertEqual(self.log.auth(('sh', '-c', 'echo prompt-here')), 0)
        self.assertEqual(self.log.tail('packages'), [])

    def test_missing_program_is_a_failure_not_a_crash(self):
        self.log.step(task('npm'), 1, 1)
        self.assertEqual(self.log(('/nonexistent/program',)), 127)

    def test_progress_bars_keep_only_their_final_state(self):
        self.log.step(task('aur'), 1, 1)
        self.log(('sh', '-c', 'printf "10%%\\r50%%\\r100%% done\\n"'))
        self.assertEqual(self.log.tail('aur'), ['100% done'])

    def test_unknown_step_has_no_lines(self):
        self.assertEqual(self.log.tail('never-ran'), [])


class RunnerAuth(unittest.TestCase):
    def test_runner_sends_the_auth_command_to_backend_auth(self):
        import setup_state as state
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            journal = state.Journal(repo)
            data = state.new_state(repo, 'desktop', [])
            ok = [False]
            calls = []

            class Backend:
                def step(self, task, index, total):
                    pass

                def auth(self, argv):
                    calls.append(('auth', argv))
                    ok[0] = True
                    return 0

                def __call__(self, argv):
                    calls.append(('run', argv))
                    return 0
            auth = state.Auth(lambda: ok[0], ('sudo', '-v'))
            with journal.locked():
                runner = state.Runner(journal, data, backend=Backend())
                self.assertEqual(runner.run([state.Task('packages', ('fake',), lambda: True, auth=auth)]), 0)
            self.assertEqual(calls, [('auth', ('sudo', '-v')), ('run', ('fake',))])


class RunnerAnnouncesSteps(unittest.TestCase):
    def test_runner_tells_the_backend_which_step_runs(self):
        from setup_state import Journal, Runner, new_state
        seen = []

        class Backend:
            def step(self, current, index, total):
                seen.append((current.id, index, total))

            def __call__(self, argv):
                return 0
        with tempfile.TemporaryDirectory() as tmp:
            journal = Journal(Path(tmp) / 'state')
            data = new_state(str(ROOT), 'desktop', ['config:shell/fish'])
            tasks = [Task('a', ('true',), lambda: True), Task('b', ('true',), lambda: True, depends=('a',))]
            with journal.locked():
                self.assertEqual(Runner(journal, data, backend=Backend()).run(tasks), 0)
        self.assertEqual(seen, [('a', 1, 2), ('b', 2, 2)])


class NoSecretsInLogs(unittest.TestCase):
    def test_phases_never_print_tokens_or_passwords(self):
        pattern = re.compile(r'\b(echo|printf|log_\w+)\b[^\n]*\$\w*(TOKEN|SECRET|PASSWORD|PASS)\w*', re.I)
        for path in (ROOT / 'scripts/bootstrap/phases').glob('*.fish'):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                self.assertIsNone(pattern.search(line), f'{path.name}:{number}: {line.strip()}')



class GuidedOffer(unittest.TestCase):
    def offer(self, ident, position, answer='next', first=True):
        menus, out = [], io.StringIO()
        log = setup_logs.StepLog(tempfile.mkdtemp(), out=out,
                                 menu=lambda text, options: menus.append((text, options)) or answer)
        if not first:
            log.introduced = True
        task = Task(ident, ('true',), lambda: True, guided=True)
        result = log.offer(task, position, ['git', 'repos', 'hermes'])
        return result, menus, out.getvalue()

    def test_first_guided_step_announces_the_whole_sequence(self):
        _, _, text = self.offer('git', 1)
        self.assertIn('System setup finished', text)
        self.assertIn('1. GitHub key and git identity', text)
        self.assertIn('3. Hermes Agent', text)

    def test_each_step_says_where_you_are_and_offers_next_or_skip(self):
        result, menus, text = self.offer('repos', 2, first=False)
        self.assertTrue(result)
        self.assertNotIn('System setup finished', text)
        self.assertIn('Step 2 of 3: Your GitHub repositories', menus[0][0])
        self.assertEqual([key for key, _ in menus[0][1]], ['next', 'skip'])

    def test_skip_returns_false_and_q_interrupts(self):
        self.assertFalse(self.offer('hermes', 3, 'skip')[0])
        with self.assertRaises(KeyboardInterrupt):
            self.offer('hermes', 3, 'save')

if __name__ == '__main__':
    unittest.main()
