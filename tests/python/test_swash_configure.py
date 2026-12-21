import configparser
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


class SwashConfig(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('swash_config', ROOT / 'apps/swash/configure.py')
        assert spec is not None and spec.loader is not None
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / 'config/swash/settings.ini'
        self.marker = self.home / 'state/dotfiles/swash-migration.json'

    def apply(self, **kwargs):
        return self.module.configure(self.config, self.marker, running=False, **kwargs)

    def read(self):
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(self.config)
        return ini

    def test_fresh_config_sets_supported_color_width_and_clipboard(self):
        self.assertEqual(self.apply(), 'configured')
        ini = self.read()
        self.assertFalse(ini.getboolean('preferences', 'auto_copy_latest_change'))
        self.assertEqual(ini['state']['tool_color_arrow'], 'rgb(255,0,0)')
        self.assertEqual(ini['state']['tool_width_arrow'], '1')
        self.assertNotIn('tool_width_text', ini['state'])
        self.assertTrue(self.marker.is_file())
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)


    def seed(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_text('[preferences]\nwindow_background_opacity=0.8\nclose_after_copy=true\n[state]\ntool_width_text=24\nactive_tool=arrow\n')

    def test_existing_preferences_preserved_and_backed_up(self):
        self.seed()
        before = self.config.read_bytes()
        self.apply()
        self.assertEqual(self.read()['preferences']['window_background_opacity'], '0.8')
        self.assertEqual(self.read()['state']['tool_width_text'], '24')
        self.assertEqual(self.config.with_suffix('.ini.before-swash-migration').read_bytes(), before)

    def test_upgrade_changes_clipboard_policy_not_user_annotation_preferences(self):
        import json
        self.seed()
        self.marker.parent.mkdir(parents=True)
        self.marker.write_text(json.dumps({'version': 1}))
        self.config.write_text(self.config.read_text() + 'tool_color_arrow=rgb(0,0,0)\ntool_width_arrow=7\n')
        self.apply()
        ini = self.read()
        self.assertFalse(ini.getboolean('preferences', 'auto_copy_latest_change'))
        self.assertEqual(ini['state']['tool_color_arrow'], 'rgb(0,0,0)')
        self.assertEqual(ini['state']['tool_width_arrow'], '7')
        self.assertEqual(json.loads(self.marker.read_text())['version'], 2)

    def test_rerun_keeps_user_edits(self):
        self.apply()
        self.config.write_text(self.config.read_text().replace('rgb(255,0,0)', 'rgb(0,0,0)'))
        before = self.config.read_bytes()
        self.assertEqual(self.apply(), 'unchanged')
        self.assertEqual(self.config.read_bytes(), before)

    def test_running_swash_defers_without_writing(self):
        self.assertEqual(self.module.configure(self.config, self.marker, running=True), 'deferred')
        self.assertFalse(self.config.exists())
        self.assertFalse(self.marker.exists())

    def test_malformed_ini_never_gets_a_marker(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_text('malformed')
        with self.assertRaises(configparser.Error):
            self.apply()
        self.assertEqual(self.config.read_text(), 'malformed')
        self.assertFalse(self.marker.exists())

    def test_atomic_failure_preserves_original(self):
        self.seed()
        before = self.config.read_bytes()
        with patch.object(self.module.os, 'replace', side_effect=OSError('fixture')):
            with self.assertRaises(OSError):
                self.apply()
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(self.marker.exists())

    def test_force_preserves_first_backup(self):
        self.seed()
        before = self.config.read_bytes()
        self.apply()
        self.apply(force=True)
        self.assertEqual(self.config.with_suffix('.ini.before-swash-migration').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
