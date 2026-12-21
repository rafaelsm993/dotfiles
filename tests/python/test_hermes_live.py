"""hermes-live: the classic Hermes CLI repaints when its skin changes."""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
loader = importlib.machinery.SourceFileLoader('hermes_live', str(ROOT / 'config/agents/hermes-live/.local/bin/hermes-live'))
spec = importlib.util.spec_from_loader('hermes_live', loader)
assert spec
hermes_live = importlib.util.module_from_spec(spec)
loader.exec_module(hermes_live)


class FakeHermes:
    """Stands in for Hermes' skin engine and a running classic CLI."""

    def __init__(self, home):
        self.active_name = 'noctalia-sync'
        self.home, self.name, self.applied, self.accent_resets, self.repaints = home, 'noctalia-sync', [], 0, 0

    def skin_path(self, name):
        return self.home / 'skins' / f'{name}.yaml'

    def write(self, name, text):
        path = self.skin_path(name)
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        os.utime(path, ns=(time.time_ns(), time.time_ns()))

    def engine(self):
        return types.SimpleNamespace(
            configured=lambda: self.name,
            active=lambda: self.active_name,
            skin_file=self.skin_path,
            set_active_skin=self.applied.append,
            reset_accent=self.reset_accent,
            repaint=self.repaint,
        )

    def reset_accent(self):
        self.accent_resets += 1

    def repaint(self):
        self.repaints += 1
        return True


class SkinWatcherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hermes = FakeHermes(Path(self.tmp.name))
        self.hermes.write('noctalia-sync', 'a')
        self.watcher = hermes_live.SkinWatcher(self.hermes.engine())

    def tearDown(self):
        self.tmp.cleanup()

    def test_nothing_happens_without_a_change(self):
        self.assertFalse(self.watcher.check())
        self.assertEqual(self.hermes.applied, [])

    def test_new_palette_in_the_same_skin_repaints(self):
        self.hermes.write('noctalia-sync', 'b')
        self.assertTrue(self.watcher.check())
        self.assertEqual(self.hermes.applied, ['noctalia-sync'])
        self.assertEqual((self.hermes.accent_resets, self.hermes.repaints), (1, 1))
        self.assertFalse(self.watcher.check(), 'one repaint per change')

    def test_switch_to_another_skin_repaints(self):
        self.hermes.write('tokyo-night-sync', 'c')
        self.hermes.name = 'tokyo-night-sync'
        self.assertTrue(self.watcher.check())
        self.assertEqual(self.hermes.applied, ['tokyo-night-sync'])

    def test_errors_never_reach_the_session(self):
        def broken():
            raise RuntimeError('config is being rewritten')

        engine = self.hermes.engine()
        engine.configured = broken
        self.assertFalse(hermes_live.SkinWatcher(engine).check())


    def test_startup_applies_the_configured_skin(self):
        self.hermes.active_name = 'default'
        self.assertTrue(self.watcher.sync_on_start())
        self.assertEqual(self.hermes.applied, ['noctalia-sync'])
        self.assertEqual((self.hermes.accent_resets, self.hermes.repaints), (1, 1))

    def test_startup_leaves_a_matching_skin_alone(self):
        self.assertFalse(self.watcher.sync_on_start())
        self.assertEqual(self.hermes.applied, [])


class StartupOrderTest(unittest.TestCase):
    """Hermes' cli module reads config and skin at import; profile resolution must run first."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'hermes_cli').mkdir()
        (root / 'hermes_bootstrap.py').write_text('')
        (root / 'hermes_constants.py').write_text("def get_default_hermes_root():\n    return '/hermes-root'\n")
        (root / 'hermes_cli/__init__.py').write_text('')
        (root / 'hermes_cli/main.py').write_text(
            "import os\nos.environ['HERMES_HOME'] = '/hermes-root/profiles/work'\n\ndef main():\n    return 0\n")
        (root / 'cli.py').write_text(
            "import os\nHOME_AT_IMPORT = os.environ['HERMES_HOME']\n\n"
            "class HermesCLI:\n"
            "    def _get_extra_tui_widgets(self):\n        return []\n\n"
            "    def _apply_tui_skin_style(self):\n        return True\n")
        self.saved = (hermes_live.HERMES_ROOT, list(sys.path), list(sys.argv), os.environ.get('HERMES_HOME'))
        hermes_live.HERMES_ROOT = root
        os.environ.pop('HERMES_HOME', None)

    def tearDown(self):
        hermes_live.HERMES_ROOT, path, argv, home = self.saved
        sys.path[:] = path
        sys.argv[:] = argv
        if home is None:
            os.environ.pop('HERMES_HOME', None)
        else:
            os.environ['HERMES_HOME'] = home
        for name in ('cli', 'hermes_bootstrap', 'hermes_constants', 'hermes_cli', 'hermes_cli.main'):
            sys.modules.pop(name, None)
        if hasattr(sys, '_hermes_pin_default_home'):
            del sys._hermes_pin_default_home
        self.tmp.cleanup()

    def test_cli_is_imported_after_profile_resolution(self):
        hermes_live.prepare_hermes()
        import cli
        self.assertEqual(cli.HOME_AT_IMPORT, '/hermes-root/profiles/work')

if __name__ == '__main__':
    unittest.main()