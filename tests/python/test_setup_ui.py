"""Pure reducers and actual PTY interaction; never executes bootstrap."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest
import json
import pty
import select
import signal
import subprocess
import termios
import time
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[2] / 'scripts/bootstrap/setup_ui.py'
spec = importlib.util.spec_from_file_location('setup_ui', MODULE)
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


def items():
    def item(identifier, kind, **kwargs):
        return dict(id=identifier, label=identifier, kind=kind, default=True,
                    required=False, requires=[], **kwargs)
    # package:git: an optional tool, so Platform has a choice and is not skipped.
    result = [item('package:fish', 'package'), item('package:git', 'package'), item('app:browser', 'app'),
              item('config:shell/fish', 'config'), item('feature:projects', 'feature'),
              item('project:first', 'project'), item('feature:cleanup', 'feature'),
              item('remove:old', 'remove'), item('feature:hermes', 'feature')]
    result[0]['required'] = True
    next(x for x in result if x['id'] == 'project:first')['requires'] = ['feature:projects']
    result[-1]['default'] = False
    return result


def resolve(catalog, choices):
    selected = {x['id'] for x in catalog if choices.get(x['id'], x['default'])}
    for x in catalog:
        if any(dep not in selected for dep in x['requires']):
            selected.discard(x['id'])
    return {'selected': sorted(selected)}


class ModelTests(unittest.TestCase):
    def model(self):
        return ui.WizardModel(items(), resolve, repo='/repo', profile='desktop')

    def test_defaults_toggle_required_and_projects_parent(self):
        model = self.model()
        self.assertIn('project:first', model.selected())
        self.assertIn('remove:old', model.selected())
        self.assertNotIn('feature:hermes', model.selected())
        self.assertFalse(model.cleanup_confirmed)
        model.toggle('package:fish')
        self.assertIn('package:fish', model.selected())
        model.toggle('feature:projects')
        self.assertNotIn('project:first', model.selected())
        self.assertIn('feature:projects', model.explanation('project:first'))
        model.toggle('feature:projects')
        self.assertIn('project:first', model.selected())

    def test_navigation_review_cleanup_and_no_install_on_save(self):
        model = self.model()
        model.toggle('app:browser')
        model.key('ENTER')
        model.key('ESC')
        self.assertNotIn('app:browser', model.selected())
        self.assertEqual(model.page, 0)
        model.page = 5
        model.toggle('theme:berserk')
        self.assertEqual(model.screen_theme, 'berserk')
        self.assertTrue(model.is_selected('theme:berserk'))
        self.assertFalse(model.is_selected('theme:rei'))
        model.page = 6
        model.toggle('action:confirm-cleanup')
        self.assertTrue(model.cleanup_confirmed)
        model.toggle('remove:old')
        self.assertFalse(model.cleanup_confirmed)
        self.assertEqual(model.key('q')['action'], 'save')
        model.page = 7
        model.cursor = 0
        result = model.key('ENTER')
        self.assertEqual(result['action'], 'start')
        self.assertEqual(result['selected'], sorted(model.selected()))
        self.assertFalse(result['cleanup_confirmed'])
        self.assertEqual(result['screen_theme'], 'berserk')

    def test_config_expansion_and_profile_catalog_recomputed(self):
        model = self.model()
        model.page = 3
        self.assertIn('group:shell', [row['id'] for row in model.rows()])
        self.assertNotIn('config:shell/fish', [row['id'] for row in model.rows()])
        model.key('RIGHT')
        self.assertIn('config:shell/fish', [row['id'] for row in model.rows()])
        model.change_profile('wsl', lambda profile: items()[:1])
        self.assertEqual(model.profile, 'wsl')
        self.assertEqual(model.selected(), {'package:fish'})
        self.assertEqual(model.page, 0)

    def test_filled_rows_distinct_focus_and_narrow_resize(self):
        class Screen:
            def __init__(self, width):
                self.width = width
                self.writes = []
            def getmaxyx(self):
                return (18, self.width)
            def erase(self):
                self.writes.clear()
            def addnstr(self, y, x, text, count, attr=0):
                self.writes.append((y, x, text[:count], attr))
            def refresh(self):
                pass
        model = self.model()
        model.page = 2
        screen = Screen(80)
        ui.render(screen, model)
        selected = [x for x in screen.writes if 'app:browser' in x[2]]
        self.assertTrue(selected)
        self.assertTrue(selected[0][3] & ui.curses.A_REVERSE)
        self.assertTrue(selected[0][3] & ui.curses.A_BOLD)
        self.assertNotIn('[x]', ''.join(x[2] for x in screen.writes))
        screen.width = 14
        ui.render(screen, model)
        self.assertTrue(all(len(x[2]) < 14 for x in screen.writes))

    def test_existing_run_resume_and_profile_choice_are_explicit(self):
        model = ui.WizardModel(items(), resolve, repo='/repo', profile='desktop',
                               existing_run=True, catalog_loader=lambda profile: items()[:1])
        self.assertIsNone(model.key('ENTER'))  # Resume opens the saved choices on Review
        self.assertEqual(model.page, len(ui.PAGES) - 1)
        model.page = model.cursor = 0
        profiles = [row['id'] for row in model.rows()]
        self.assertIn('machine:wsl', profiles)
        model.cursor = profiles.index('machine:wsl')
        model.key('SPACE')
        self.assertEqual(model.profile, 'wsl')
        self.assertEqual(model.selected(), {'package:fish'})
        self.assertFalse(model.cleanup_confirmed)

    def test_narrow_rows_wrap_and_all_footer_controls_remain_visible(self):
        class Screen:
            def __init__(self):
                self.lines = []
            def getmaxyx(self):
                return (30, 18)
            def erase(self):
                self.lines.clear()
            def addnstr(self, y, x, text, count, attr=0):
                self.lines.append(text[:count])
            def refresh(self):
                pass
        model = self.model()
        model.page = 4
        screen = Screen()
        ui.render(screen, model)
        text = '\n'.join(screen.lines)
        self.assertIn('Space', text)
        self.assertIn('Enter', text)
        self.assertIn('Esc', text)
        self.assertIn('q save/exit', ' '.join(text.split()))
        self.assertIn('projects', text)

    def test_failure_and_checkpoint_choices_do_not_execute_commands(self):
        class Screen:
            def __init__(self, keys):
                self.keys = iter(keys)
            def keypad(self, value):
                pass
            def getmaxyx(self):
                return (24, 80)
            def erase(self):
                pass
            def addnstr(self, *args):
                pass
            def refresh(self):
                pass
            def get_wch(self):
                return next(self.keys)
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen([ui.curses.KEY_DOWN, '\n']), *args)):
            self.assertEqual(ui.failure_action('projects'), 'back')
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen(['q']), *args)):
            self.assertEqual(ui.checkpoint_action('Mount FILES, then manually resume'), 'save')

    def test_a_terminal_reply_is_not_an_esc_press(self):
        # herdr pane on Windows, 2026-12-30: a cursor-position reply (ESC [ 12 ; 1 R) reached the guided menu,
        # its ESC read as "save and exit", and the run stopped at "Interrupted" with ";1R" left on the prompt.
        class Screen:
            def __init__(self, bursts):
                self.bursts, self.waiting = [list(b) for b in bursts], False
            def keypad(self, value):
                pass
            def getmaxyx(self):
                return (24, 80)
            def erase(self):
                pass
            def addnstr(self, *args):
                pass
            def refresh(self):
                pass
            def timeout(self, ms):
                self.waiting = ms >= 0
            def get_wch(self):
                # Bytes of one burst arrive together; a timed read past the burst finds nothing.
                if self.bursts and not self.bursts[0]:
                    self.bursts.pop(0)
                    if self.waiting:
                        raise ui.curses.error('no input')
                return self.bursts[0].pop(0)
        reply = ['\x1b', '[', '1', '2', ';', '1', 'R']
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen([reply, ['\n']]), *args)):
            self.assertEqual(ui.checkpoint_action('Next step'), 'continue')
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen([['\x1b']]), *args)):
            self.assertEqual(ui.checkpoint_action('Next step'), 'save')    # a real Esc still saves

    def test_failure_screen_shows_the_last_log_lines_above_the_menu(self):
        drawn = []

        class Screen:
            def keypad(self, value):
                pass
            def getmaxyx(self):
                return (30, 80)
            def erase(self):
                drawn.clear()
            def addnstr(self, y, x, text, *args):
                drawn.append((y, text))
            def refresh(self):
                pass
            def get_wch(self):
                return 'q'
        lines = [f'line {n}' for n in range(21, 31)]
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen(), *args)):
            self.assertEqual(ui.failure_action('flatpak', title='Flatpak apps', lines=lines,
                                               log='/s/logs/flatpak.log'), 'save')
        rows = dict(drawn)
        text = [rows[y] for y in sorted(rows)]
        self.assertIn('Step failed: Flatpak apps (flatpak)', text[0])
        self.assertTrue(any('/s/logs/flatpak.log' in t for t in text))
        retry = next(i for i, t in enumerate(text) if t.startswith('Retry'))
        self.assertEqual([t.strip() for t in text if t.strip().startswith('line ')], lines)
        self.assertLess(max(i for i, t in enumerate(text) if t.strip().startswith('line ')), retry)
        self.assertTrue(any('./bootstrap.sh --resume' in t for t in text[retry:]))
        self.assertFalse(any(t.startswith('Undo') for t in text))
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen(), *args)):
            ui.failure_action('flatpak', title='Flatpak apps', lines=lines, undo=True)
        text = [t for _, t in sorted(dict(drawn).items())]
        self.assertTrue(any(t.startswith('Undo this step') and './bootstrap.sh --undo flatpak' in t for t in text))

    def test_failure_screen_fits_a_small_terminal_keeping_the_menu(self):
        drawn = []

        class Screen:
            def keypad(self, value):
                pass
            def getmaxyx(self):
                return (12, 60)
            def erase(self):
                drawn.clear()
            def addnstr(self, y, x, text, *args):
                self.check = (y, text)
                drawn.append(text)
            def refresh(self):
                pass
            def get_wch(self):
                return 'q'
        with patch.object(ui.curses, 'wrapper', side_effect=lambda fn, *args: fn(Screen(), *args)):
            ui.failure_action('aur', title='AUR packages', lines=[f'l{n}' for n in range(40)])
        self.assertTrue(any(t.startswith('Save and exit') for t in drawn))
        self.assertIn('l39', [t.strip() for t in drawn])


class TerminalTests(unittest.TestCase):
    def launch(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        script = (f'import sys,json;sys.path.insert(0,{str(Path(__file__).parent)!r});'
                  'import test_setup_ui as t;'
                  'm=t.ui.WizardModel(t.items(),t.resolve,repo="/repo",profile="desktop");'
                  'result=t.ui.run_wizard(m);print("RESULT="+json.dumps(result),flush=True)')
        process = subprocess.Popen([sys.executable, '-B', '-c', script], stdin=slave, stdout=slave,
                                   stderr=slave, env=dict(os.environ, TERM='xterm'))
        def cleanup():
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        self.addCleanup(cleanup)
        return process, master, slave, original

    def read_until(self, master, text):
        data = b''
        deadline = time.monotonic() + 7
        while text not in data and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                data += os.read(master, 65536)
        self.assertIn(text, data)
        return data

    def test_real_enter_space_escape_and_terminal_restore(self):
        process, master, slave, original = self.launch()
        self.read_until(master, b'Welcome')
        os.write(master, b'\n\n ')
        self.read_until(master, b'app:browser')
        os.write(master, b'\x1b')
        self.read_until(master, b'Platform and tools')
        os.write(master, b'\nq')
        output = self.read_until(master, b'RESULT=')
        process.wait(timeout=5)
        self.assertEqual(process.returncode, 0)
        line = output.split(b'RESULT=', 1)[1].split(b'\r\n', 1)[0]
        result = json.loads(line)
        self.assertEqual(result['action'], 'save')
        self.assertNotIn('app:browser', result['selected'])
        self.assertEqual(termios.tcgetattr(slave), original)

    def test_real_sigint_restores_terminal_without_start(self):
        process, master, slave, original = self.launch()
        self.read_until(master, b'Welcome')
        process.send_signal(signal.SIGINT)
        output = self.read_until(master, b'RESULT=')
        process.wait(timeout=5)
        result = json.loads(output.split(b'RESULT=', 1)[1].split(b'\r\n', 1)[0])
        self.assertEqual(result['action'], 'save')
        self.assertTrue(result['interrupted'])
        self.assertEqual(termios.tcgetattr(slave), original)

    def test_removal_page_asks_pacman_once_per_package_not_per_keypress(self):
        asked = []
        model = ui.WizardModel(items(), resolve, repo='/repo', profile='desktop',
                               installed=lambda name: asked.append(name) or True)
        model.page = 6
        for _ in range(20):
            model.rows()
        self.assertEqual(asked, ['old'])

    def test_missing_terminal_is_actionable_not_installation(self):
        model = ui.WizardModel(items(), resolve, repo='/repo', profile='desktop')
        with patch.dict(os.environ, {'TERM': ''}):
            with self.assertRaises(ui.UIUnavailable):
                ui.run_wizard(model)


if __name__ == '__main__':
    unittest.main()
