"""Generations: what each successful run declared and installed; --diff shows drift since."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True

import generations  # noqa: E402
from setup_state import new_state  # noqa: E402

SELECTION = ['package:pacman:fish', 'package:pacman:git', 'package:aur:yay-bin',
             'app:flatpak:com.obsproject.Studio', 'app:flatpak:com.obsproject.Studio.Plugin.OBSVkCapture',
             'config:shell/fish']


class Machine:
    """Fake pacman/flatpak/git answers."""

    def __init__(self):
        self.installed = {'fish': '4.10.0-2', 'git': '2.98.0-2', 'yay-bin': '12.5-1', 'base': '3-4'}
        self.explicit = {'fish', 'git', 'yay-bin', 'base'}
        self.flatpaks = {'com.obsproject.Studio': '32.1'}
        self.extensions = {'com.obsproject.Studio.Plugin.OBSVkCapture': '1.5'}
        self.sha, self.dirty = 'a' * 40, ''
        self.calls = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if argv[:2] == ['pacman', '-Q']:
            return 0, ''.join(f'{n} {v}\n' for n, v in sorted(self.installed.items()))
        if argv[:2] == ['pacman', '-Qqe']:
            return 0, ''.join(n + '\n' for n in sorted(self.explicit))
        if argv[0] == 'flatpak':
            rows = dict(self.flatpaks)
            if '--app' not in argv:
                rows.update(self.extensions)
            return 0, ''.join(f'{a}\t{v}\n' for a, v in sorted(rows.items()))
        if argv[-2:] == ['rev-parse', 'HEAD']:
            return 0, self.sha + '\n'
        if argv[-2:] == ['status', '--porcelain']:
            return 0, self.dirty
        return 1, ''


class Generations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / 'state'
        self.home = Path(self.tmp.name) / 'home'
        self.home.mkdir()
        self.machine = Machine()
        self.data = new_state(str(ROOT), 'desktop', SELECTION)
        self.gens = generations.Generations(self.state, ROOT, capture=self.machine, home=self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def stow_fish(self):
        import undo
        package = ROOT / 'config/shell/fish'
        for rel in undo.stow_files(package):
            target = self.home / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(package / rel)

    def test_a_generation_records_commit_choices_versions_and_baseline(self):
        number = self.gens.record(self.data)
        self.assertEqual(number, 1)
        gen = self.gens.load(1)
        self.assertEqual(gen['sha'], 'a' * 40)
        self.assertFalse(gen['dirty'])
        self.assertEqual(gen['declared']['pacman'], ['fish', 'git'])
        self.assertEqual(gen['declared']['aur'], ['yay-bin'])
        self.assertEqual(gen['declared']['flatpak'], ['com.obsproject.Studio',
                                                      'com.obsproject.Studio.Plugin.OBSVkCapture'])
        self.assertEqual(gen['declared']['stow'], ['shell/fish'])
        self.assertEqual(gen['versions'], {'fish': '4.10.0-2', 'git': '2.98.0-2', 'yay-bin': '12.5-1',
                                           'com.obsproject.Studio': '32.1',
                                           'com.obsproject.Studio.Plugin.OBSVkCapture': '1.5'})
        self.assertEqual(gen['explicit'], ['base', 'fish', 'git', 'yay-bin'])
        self.assertIn('config:shell/fish', gen['catalog'])  # --sync's baseline for new defaults
        path = self.state / 'generations/1.json'
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertEqual(self.gens.record(self.data), 2)

    def test_dirty_checkout_is_recorded(self):
        self.machine.dirty = ' M bootstrap.sh\n'
        self.gens.record(self.data)
        self.assertTrue(self.gens.load(1)['dirty'])

    def test_listing_shows_date_commit_and_counts(self):
        self.gens.record(self.data)
        line = self.gens.listing()[0]
        self.assertRegex(line, r'^ *1  \d{4}-\d\d-\d\d \d\d:\d\d  aaaaaaa  desktop')
        self.assertIn('3 packages, 2 flatpaks', line)

    def test_no_drift_right_after_a_run(self):
        self.stow_fish()
        self.gens.record(self.data)
        lines, drift = self.gens.diff(self.data)
        self.assertFalse(drift, lines)
        self.assertIn('No drift', lines[-1])

    def test_hand_installed_package_is_reported_as_undeclared(self):
        self.stow_fish()
        self.gens.record(self.data)
        self.machine.installed['htop'] = '3.4-1'
        self.machine.explicit.add('htop')
        self.machine.flatpaks['org.videolan.VLC'] = '3.0'
        lines, drift = self.gens.diff(self.data)
        self.assertTrue(drift)
        text = '\n'.join(lines)
        self.assertIn('htop', text)
        self.assertIn('org.videolan.VLC', text)
        self.assertNotIn('base', text)  # explicit before the generation: not drift

    def test_missing_declared_items_and_broken_links_are_reported(self):
        self.stow_fish()
        self.gens.record(self.data)
        del self.machine.installed['git']
        del self.machine.flatpaks['com.obsproject.Studio']
        link = next(p for p in self.home.rglob('*') if p.is_symlink())
        link.unlink()
        link.write_text('a real file now')
        lines, drift = self.gens.diff(self.data)
        text = '\n'.join(lines)
        self.assertTrue(drift)
        self.assertIn('git', text)
        self.assertIn('com.obsproject.Studio', text)
        self.assertIn(str(link), text)

    def test_new_commits_since_the_generation_are_mentioned(self):
        self.stow_fish()
        self.gens.record(self.data)
        self.machine.sha = 'b' * 40
        text = '\n'.join(self.gens.diff(self.data)[0])
        self.assertIn('aaaaaaa', text)
        self.assertIn('bbbbbbb', text)

    def test_diff_without_any_generation_explains(self):
        lines, drift = self.gens.diff(self.data)
        self.assertIn('No generation yet', lines[0])

    def test_generation_keeps_step_snapshots(self):
        undo_dir = self.state / 'undo/packages'
        undo_dir.mkdir(parents=True)
        (undo_dir / 'system.json').write_text(json.dumps(dict(pre=42, post=43, title='System packages')))
        self.gens.record(self.data)
        self.assertEqual(self.gens.load(1)['snapshots'], {'packages': [42, 43]})


class Entry(unittest.TestCase):
    def test_successful_run_writes_a_generation(self):
        import importlib
        from unittest.mock import patch
        entry = importlib.import_module('setup_entry')
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
            with patch.object(generations.Generations, 'record', return_value=7) as record:
                code = entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'),
                                               executor=lambda *a: 0)
            self.assertEqual(code, 0)
            record.assert_called_once()

    def test_the_real_entry_hands_the_reboot_pause_to_the_runner(self):
        # Through interactive_setup (what ./bootstrap.sh runs), not run_saved alone.
        import importlib
        from unittest.mock import patch
        entry = importlib.import_module('setup_entry')
        seen = []

        def fake_execute(repo, journal, data, **kwargs):
            seen.append(kwargs.get('before_guided'))
            return 0
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'XDG_STATE_HOME': directory}), \
                patch.object(entry, 'execute_saved', fake_execute), \
                patch.object(generations.Generations, 'record', return_value=1):
            entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'))
        self.assertEqual(len(seen), 1)
        self.assertIsInstance(seen[0], entry.GuidedReboot)

    def test_cli_commands_exist(self):
        import setup
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'XDG_STATE_HOME': directory}):
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(setup.main(['generations']), 0)
                self.assertEqual(setup.main(['diff']), 1)
            self.assertIn('No generations yet', out.getvalue())
            self.assertIn('No saved setup', out.getvalue())


if __name__ == '__main__':
    unittest.main()
