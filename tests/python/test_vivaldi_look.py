"""apps/vivaldi/look.py: Vivaldi look and feel only - never passwords, cookies, history or the Sync login."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep __pycache__ out of apps/vivaldi
ROOT = Path(__file__).resolve().parents[2]
IMAGE = 'ABCDEF.gif'


def load():
    spec = importlib.util.spec_from_file_location('vivaldi_look', ROOT / 'apps/vivaldi/look.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def preferences():
    return {
        'vivaldi': {
            'themes': {'user': [{'id': 't1', 'name': 'Fixture', 'backgroundImage': 'chrome://vivaldi-data/thumbnail/' + IMAGE}]},
            'theme': {'schedule': {'o_s': {'dark': 't1', 'light': 'Vivaldi1'}}},
            'tabs': {'bar': {'position': 'left'}},
            'panels': {'position': 'left'},
            'context_dialogs': {'seen': ['auto_hide']},
            'layouts': {'saved': [{'id': 'l1', 'tabBar': 'top', 'timestamp': 1797788933473.0}]},
            'system': {'desktop_theme_color': 1, 'search_engine': 'private'},
            'vivaldi_account': {'username': 'fixtureuser', 'refresh_token': 'SECRET-REFRESH'},
            'geolocation': {'list': ['private']},
            'startup': {'active_days': [1, 2]},
        },
        'account_values': {'vivaldi': {
            'keyboard': {'shortcuts': {'alt_opens_menu': True}},
            'tabs': {'bar': {'width': 260}},
            'bookmarks': {'deleted_partners': ['private']},
            'startup': {'active_days': [3]},
        }},
        'browser': {'theme': {'saved_local_theme': 'CAAQAEgB'}, 'window_placement': {'left': 1}},
        'profile': {'password_manager_enabled': True},
    }


class LookAndFeel(unittest.TestCase):
    def setUp(self):
        self.module = load()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)
        self.profile = self.dir / 'Default'
        (self.profile / 'VivaldiThumbnails').mkdir(parents=True)
        (self.profile / 'VivaldiThumbnails' / IMAGE).write_bytes(b'GIF89a fixture')
        self.write_prefs(preferences())
        self.data = self.dir / 'data'

    def write_prefs(self, prefs):
        (self.profile / 'Preferences').write_text(json.dumps(prefs))

    def prefs(self):
        return json.loads((self.profile / 'Preferences').read_text())

    def test_export_keeps_only_the_look_and_feel_allowlist(self):
        self.module.export(self.profile, self.data)
        text = (self.data / 'look-and-feel.json').read_text()
        look = json.loads(text)
        # One local layer: a browser that is not signed in to Sync drops account_values.
        self.assertEqual(sorted(look), ['vivaldi'])
        self.assertEqual(sorted(look['vivaldi']), ['context_dialogs', 'keyboard', 'layouts', 'panels', 'system', 'tabs', 'theme', 'themes'])
        self.assertEqual(look['vivaldi']['system'], {'desktop_theme_color': 1})
        self.assertEqual(look['vivaldi']['keyboard'], {'shortcuts': {'alt_opens_menu': True}})
        self.assertEqual(look['vivaldi']['tabs'], {'bar': {'position': 'left', 'width': 260}})  # account layer wins
        for private in ('SECRET-REFRESH', 'fixtureuser', 'geolocation', 'deleted_partners', 'active_days', 'password',
                        'window_placement', 'saved_local_theme', 'timestamp'):
            self.assertNotIn(private, text)
        self.assertEqual((self.data / 'VivaldiThumbnails' / IMAGE).read_bytes(), b'GIF89a fixture')

    def test_export_refuses_anything_that_looks_private(self):
        prefs = preferences()
        prefs['vivaldi']['panels']['web'] = {'url': 'https://example.com/?token=abc'}
        self.write_prefs(prefs)
        with self.assertRaises(ValueError):
            self.module.export(self.profile, self.data)
        self.assertFalse((self.data / 'look-and-feel.json').exists())

    def test_restore_merges_the_look_and_keeps_the_account(self):
        self.module.export(self.profile, self.data)
        mine = preferences()
        mine['vivaldi']['tabs'] = {'bar': {'position': 'top'}}
        mine['vivaldi']['themes'] = {'user': []}
        self.write_prefs(mine)
        (self.profile / '.dotfiles-look-and-feel').unlink()  # another machine: never exported or restored
        (self.profile / 'VivaldiThumbnails' / IMAGE).unlink()
        self.assertEqual(self.module.restore(self.profile, self.data), 'restored')
        prefs = self.prefs()
        self.assertEqual(prefs['vivaldi']['tabs'], {'bar': {'position': 'left', 'width': 260}})
        self.assertEqual(prefs['vivaldi']['themes']['user'][0]['name'], 'Fixture')
        self.assertEqual(prefs['vivaldi']['vivaldi_account']['refresh_token'], 'SECRET-REFRESH')
        self.assertEqual(prefs['vivaldi']['system']['search_engine'], 'private')
        self.assertTrue((self.profile / 'Preferences.before-look-restore').is_file())
        self.assertTrue((self.profile / 'VivaldiThumbnails' / IMAGE).is_file())
        self.assertEqual(self.module.mismatches(self.module.load_look(self.data), prefs), [])

    def test_restore_seeds_a_profile_vivaldi_has_never_opened(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.assertEqual(self.module.restore(fresh, self.data), 'restored')
        self.assertEqual(self.module.mismatches(self.module.load_look(self.data), json.loads((fresh / 'Preferences').read_text())), [])
        self.assertTrue((fresh / 'VivaldiThumbnails' / IMAGE).is_file())
        self.assertFalse((fresh / 'Preferences.before-look-restore').exists())

    def test_fresh_profile_skips_the_welcome_wizard_that_would_override_the_layout(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.module.restore(fresh, self.data)
        vivaldi = json.loads((fresh / 'Preferences').read_text())['vivaldi']
        self.assertIs(vivaldi['startup']['has_seen_welcome_page'], True)
        self.assertEqual(vivaldi['startup']['has_seen_feature'], 1)  # what actually stops the wizard
        for page in ('layouts', 'import_data', 'a11y_settings', 'mail_setup'):
            self.assertIn(page, vivaldi['welcome']['read_pages'])
        self.assertEqual(self.module.mismatches(self.module.load_look(self.data), {'vivaldi': vivaldi}), [])

    def test_used_profile_keeps_its_own_welcome_state(self):
        self.module.export(self.profile, self.data)
        mine = self.prefs()
        mine['vivaldi']['welcome'] = {'read_pages': ['intro']}
        self.write_prefs(mine)
        (self.profile / '.dotfiles-look-and-feel').unlink()
        self.module.restore(self.profile, self.data)
        self.assertEqual(self.prefs()['vivaldi']['welcome'], {'read_pages': ['intro']})
        self.assertNotIn('has_seen_welcome_page', self.prefs()['vivaldi'].get('startup', {}))

    def test_rerun_keeps_local_changes_until_a_new_export_or_force(self):
        self.module.export(self.profile, self.data)
        self.module.restore(self.profile, self.data)
        changed = self.prefs()
        changed['vivaldi']['tabs'] = {'bar': {'position': 'bottom'}}
        self.write_prefs(changed)
        self.assertEqual(self.module.restore(self.profile, self.data), 'unchanged since the last restore - keeping local changes')
        self.assertEqual(self.prefs()['vivaldi']['tabs'], {'bar': {'position': 'bottom'}})
        self.assertEqual(self.module.restore(self.profile, self.data, force=True), 'restored')
        self.assertEqual(self.prefs()['vivaldi']['tabs'], {'bar': {'position': 'left', 'width': 260}})

    def test_backup_of_the_original_preferences_is_never_overwritten(self):
        self.module.export(self.profile, self.data)
        original = (self.profile / 'Preferences').read_text()
        self.module.restore(self.profile, self.data)
        self.module.restore(self.profile, self.data, force=True)
        self.assertEqual((self.profile / 'Preferences.before-look-restore').read_text(), original)

    def test_account_layer_settings_land_in_the_local_layer_of_a_fresh_profile(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.module.restore(fresh, self.data)
        prefs = json.loads((fresh / 'Preferences').read_text())
        self.assertNotIn('account_values', prefs)
        self.assertEqual(prefs['vivaldi']['keyboard'], {'shortcuts': {'alt_opens_menu': True}})

    def test_export_restore_export_round_trip_is_identical(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.module.restore(fresh, self.data)
        again = self.dir / 'again'
        self.module.export(fresh, again)
        self.assertEqual((again / 'look-and-feel.json').read_text(), (self.data / 'look-and-feel.json').read_text())

    def test_layout_timestamps_are_not_exported_or_compared(self):
        self.module.export(self.profile, self.data)
        restamped = self.prefs()
        restamped['vivaldi']['layouts']['saved'][0]['timestamp'] = 1797800206926.0
        self.assertEqual(self.module.mismatches(self.module.load_look(self.data), restamped), [])
        restamped['vivaldi']['layouts']['saved'][0]['tabBar'] = 'left'
        self.assertEqual(self.module.mismatches(self.module.load_look(self.data), restamped), ['vivaldi.layouts.saved'])

    def test_restore_refuses_while_vivaldi_is_running(self):
        self.module.export(self.profile, self.data)
        before = (self.profile / 'Preferences').read_text()
        with mock.patch.object(self.module, 'running', return_value=True):
            code = self.module.main(['restore', '--profile', str(self.profile), '--data', str(self.data)])
        self.assertEqual(code, 1)
        self.assertEqual((self.profile / 'Preferences').read_text(), before)

    def test_check_reports_each_setting_that_differs(self):
        self.module.export(self.profile, self.data)
        args = ['check', '--profile', str(self.profile), '--data', str(self.data)]
        self.assertEqual(self.module.main(args), 0)
        changed = self.prefs()
        changed['vivaldi']['tabs']['bar']['position'] = 'top'
        self.write_prefs(changed)
        with mock.patch('builtins.print') as printed:
            self.assertEqual(self.module.main(args), 1)
        printed.assert_any_call('differs: vivaldi.tabs.bar.position')


    def test_export_leaves_unchanged_files_alone(self):
        self.module.export(self.profile, self.data)
        files = [self.data / 'look-and-feel.json', self.data / 'VivaldiThumbnails' / IMAGE]
        before = [path.stat().st_mtime_ns for path in files]
        self.module.export(self.profile, self.data)
        self.assertEqual([path.stat().st_mtime_ns for path in files], before)

    def test_auto_export_only_from_a_restored_or_exported_profile(self):
        fresh = self.dir / 'fresh/Default'
        fresh.mkdir(parents=True)
        (fresh / 'Preferences').write_text(json.dumps({'vivaldi': {'tabs': {'bar': {'position': 'top'}}}}))
        self.module.export(self.profile, self.data)
        saved = (self.data / 'look-and-feel.json').read_text()
        code = self.module.main(['export', '--auto', '--profile', str(fresh), '--data', str(self.data)])
        self.assertEqual(code, 0)
        self.assertEqual((self.data / 'look-and-feel.json').read_text(), saved)
        self.module.restore(fresh, self.data)
        changed = json.loads((fresh / 'Preferences').read_text())
        changed['vivaldi']['tabs'] = {'bar': {'position': 'bottom'}}
        (fresh / 'Preferences').write_text(json.dumps(changed))
        self.module.main(['export', '--auto', '--profile', str(fresh), '--data', str(self.data)])
        self.assertEqual(self.module.load_look(self.data)['vivaldi']['tabs'], {'bar': {'position': 'bottom'}})
        self.assertEqual(self.module.restore(fresh, self.data), 'unchanged since the last restore - keeping local changes')


class CommittedExport(unittest.TestCase):
    """The repo is public: the committed export must stay look-and-feel only."""

    def test_committed_export_is_clean_and_complete(self):
        module = load()
        data = ROOT / 'apps/vivaldi/look-and-feel'
        module.assert_clean((data / 'look-and-feel.json').read_text(), '')
        for name in module.images_of(module.load_look(data)):
            self.assertTrue((data / 'VivaldiThumbnails' / name).is_file(), name)


if __name__ == '__main__':
    unittest.main()
