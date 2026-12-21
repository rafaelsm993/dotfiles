import configparser
import importlib.util
import json
from pathlib import Path
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'apps/screen-themes'

class ScreenThemes(unittest.TestCase):
    def builder(self):
        path = APP / 'build.py'
        self.assertTrue(path.is_file(), 'screen-theme builder is missing')
        spec = importlib.util.spec_from_file_location('screen_theme_build', path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_catalog_and_both_greeter_views(self):
        module = self.builder()
        catalog = json.loads((APP / 'catalog.json').read_text())
        self.assertEqual([x['id'] for x in catalog], ['anime-sea', 'moon-wreck', 'berserk', 'rei'])
        for item in catalog:
            self.assertTrue((ROOT / item['source']).is_file())
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string(module.render('asset.png'))
            for section in ('LockScreen', 'LoginScreen'):
                self.assertEqual(parser[section]['background'], '"asset.png"')
            self.assertEqual(parser['General']['background-fill-mode'], '"fill"')
            self.assertNotIn('Autologin', parser.sections())

    def test_overlay_preserves_unknown_upstream_fields(self):
        module = self.builder()
        result = module.compose('[General]\nscale=1.0\n[Future]\nnew-option=keep\n', 'art.jpg')
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(result)
        self.assertEqual(parser['Future']['new-option'], 'keep')
        self.assertEqual(parser['General']['scale'], '1.0')
        self.assertEqual(parser['LoginScreen']['background'], '"art.jpg"')

    def test_login_input_is_readable_on_an_ultrawide(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(self.builder().render('asset.png'))
        entry = parser['LoginScreen.LoginArea.PasswordInput']
        self.assertGreaterEqual(entry.getint('height', fallback=0), 44)
        self.assertGreaterEqual(entry.getint('font-size', fallback=0), 16)
        self.assertGreaterEqual(entry.getint('width', fallback=0), 300)

    def upstream_fixture(self, root):
        upstream = root / 'upstream'
        (upstream / 'configs').mkdir(parents=True)
        (upstream / 'components').mkdir()
        (upstream / 'Main.qml').write_text('import QtQuick\nItem {}\n')
        (upstream / 'configs/rei.conf').write_text(
            '[General]\nscale = 1.0\nanimated-background-placeholder = rei.png\n'
            '[LockScreen]\nbackground = "rei.mp4"\nblur = 32\n'
            '[LoginScreen]\nbackground = "rei.mp4"\nblur = 0\n'
            '[LoginScreen.LoginArea]\nposition = "center"\n')
        (upstream / 'metadata.desktop').write_text(
            '[SddmGreeterTheme]\nName=Silent\nConfigFile=configs/rei.conf\n')
        (upstream / 'install.sh').write_text('must not be installed')
        (upstream / '.git').mkdir()
        return upstream

    def test_missing_upstream_does_not_publish_a_theme(self):
        module = self.builder()
        self.assertTrue(callable(getattr(module, 'stage', None)), 'staging is missing')
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory) / 'stage'
            with self.assertRaises(FileNotFoundError):
                module.stage(ROOT, Path(directory) / 'missing-upstream', stage)
            self.assertFalse(stage.exists())

    def test_stage_preserves_upstream_and_has_only_local_assets(self):
        module = self.builder()
        self.assertTrue(callable(getattr(module, 'stage', None)), 'staging is missing')
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            upstream = self.upstream_fixture(directory)
            before = (upstream / 'metadata.desktop').read_bytes()
            destination = module.stage(ROOT, upstream, directory / 'stage')
            for preset, extension in (('anime-sea', '.png'), ('moon-wreck', '.png'), ('berserk', '.jpg'), ('rei', '.png')):
                target = destination / ('silent-dotfiles-' + preset)
                self.assertTrue((target / 'Main.qml').is_file())
                self.assertTrue((target / 'backgrounds' / ('asset' + extension)).is_file())
                self.assertFalse((target / '.git').exists())
                self.assertFalse((target / 'install.sh').exists())
                metadata = configparser.ConfigParser()
                metadata.read(target / 'metadata.desktop')
                self.assertEqual(metadata['SddmGreeterTheme']['ConfigFile'], 'configs/dotfiles.conf')
                self.assertEqual(metadata['SddmGreeterTheme'].get('Screenshot'), 'backgrounds/asset' + extension)
                self.assertFalse(any(p.is_symlink() for p in target.rglob('*')))
            self.assertEqual((upstream / 'metadata.desktop').read_bytes(), before)
            rei = destination / 'silent-dotfiles-rei'
            self.assertTrue((rei / 'backgrounds/asset.mp4').is_file(), 'the ultrawide clip is installed')
            config = configparser.ConfigParser(interpolation=None)
            config.read(rei / 'configs/dotfiles.conf')
            self.assertEqual(config['LoginScreen']['background'], '"asset.mp4"')
            self.assertEqual(config['LockScreen']['background'], '"asset.mp4"')
            self.assertEqual(config['General']['animated-background-placeholder'], '"asset.png"')
            self.assertEqual(config['LockScreen']['blur'], '32', 'upstream look is kept')
            self.assertEqual(config['LoginScreen.LoginArea']['position'], '"center"', 'no dotfiles overlay')

    def test_missing_art_does_not_publish_a_theme(self):
        module = self.builder()
        self.assertTrue(callable(getattr(module, 'stage', None)), 'staging is missing')
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            upstream = self.upstream_fixture(directory)
            repo = directory / 'repo'
            (repo / 'apps/screen-themes').mkdir(parents=True)
            catalog = [{'id': item, 'label': item, 'source': 'missing.png'} for item in module.IDS]
            (repo / 'apps/screen-themes/catalog.json').write_text(json.dumps(catalog))
            destination = directory / 'stage'
            with self.assertRaises(FileNotFoundError):
                module.stage(repo, upstream, destination)
            self.assertFalse(destination.exists())
import os
import shutil

class ScreenThemeRootHelper(unittest.TestCase):
    def setUp(self):
        source = ROOT / 'scripts/login-theme-select'
        self.assertTrue(source.is_file(), 'root selector is missing')
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.themes = self.root / 'themes'
        self.config = self.root / 'conf'
        self.bin = self.root / 'bin'
        self.config.mkdir()
        self.bin.mkdir()
        identity = self.bin / 'id'
        identity.write_text('#!/bin/sh\nprintf "%s\\n" "$TEST_UID"\n')
        identity.chmod(0o755)
        script = source.read_text().replace('/usr/share/sddm/themes', str(self.themes))
        script = script.replace('/etc/sddm.conf.d', str(self.config))
        script = script.replace('/run/lock/dotfiles-login-theme.lock', str(self.root / 'lock'))
        self.script = self.root / 'helper'
        self.script.write_text(script)
        for preset in ('anime-sea', 'moon-wreck', 'berserk', 'rei'):
            folder = self.themes / ('silent-dotfiles-' + preset)
            (folder / 'configs').mkdir(parents=True)
            (folder / '.dotfiles-managed').write_text('fixture-pin')
            (folder / 'Main.qml').write_text('fixture')
            (folder / 'configs/dotfiles.conf').write_text('fixture')
        self.selected = self.config / '90-dotfiles-screen-theme.conf'
        self.selected.write_text('[Theme]\nCurrent=before\n')

    def invoke(self, args, uid='0'):
        env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'], TEST_UID=uid)
        return subprocess.run(['/bin/sh', str(self.script), *args], env=env,
                              text=True, capture_output=True)

    def test_nonroot_and_invalid_inputs_do_not_change_config(self):
        before = self.selected.read_bytes()
        for args, uid in [(['anime-sea'], '1000'), (['../x'], '0'),
                          (['anime-sea;touch injected'], '0'), ([], '0'),
                          (['anime-sea', 'extra'], '0')]:
            self.assertNotEqual(self.invoke(args, uid).returncode, 0)
            self.assertEqual(self.selected.read_bytes(), before)

    def test_allowlisted_selection_has_exact_bytes_and_mode(self):
        result = self.invoke(['anime-sea'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.selected.read_text(), '[Theme]\nCurrent=silent-dotfiles-anime-sea\n')
        self.assertEqual(self.selected.stat().st_mode & 0o777, 0o644)
        self.assertEqual(list(self.config.glob('.dotfiles-theme.*')), [])

    def test_rei_is_allowlisted(self):
        result = self.invoke(['rei'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.selected.read_text(), '[Theme]\nCurrent=silent-dotfiles-rei\n')

    def test_incomplete_theme_is_rejected_without_changing_selection(self):
        marker = self.themes / 'silent-dotfiles-berserk/.dotfiles-managed'
        marker.unlink()
        before = self.selected.read_bytes()
        self.assertNotEqual(self.invoke(['berserk']).returncode, 0)
        self.assertEqual(self.selected.read_bytes(), before)

import subprocess
# Append to tests/python/test_screen_themes.py; these imports are standard library.
from contextlib import redirect_stderr
import io
from unittest.mock import patch
import subprocess

class ControllerFixture(unittest.TestCase):
    """Loads app.py against a temporary theme root and selection file."""

    def setUp(self):
        path = APP / 'app.py'
        self.assertTrue(path.is_file(), 'screen-theme controller is missing')
        spec = importlib.util.spec_from_file_location('screen_theme_controller', path)
        assert spec is not None and spec.loader is not None
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.module.THEME_ROOT = self.root / 'themes'
        self.module.SELECTED = self.root / '90-selected.conf'
        self.module.SYSTEM_CONFIG = self.root / 'main-config'
        self.old = '/old-lock.png'
        notice = patch.object(self.module, 'inform', create=True)
        self.inform = notice.start()
        self.addCleanup(notice.stop)
        for item in self.module.CATALOG:
            target = self.module.theme_dir(item['id']) / 'backgrounds'
            target.mkdir(parents=True)
            (target / ('asset' + Path(item['source']).suffix.lower())).write_bytes(b'fixture')

    def fake_run(self, args, **kwargs):
        if args[0] == 'pkexec':
            self.module.SELECTED.write_text('[Theme]\nCurrent=silent-dotfiles-' + args[-1] + '\n')
        return subprocess.CompletedProcess(args, 0, '')

class ScreenThemeController(ControllerFixture):
    def test_invalid_id_has_no_process_side_effect(self):
        with patch.object(self.module, 'run') as runner:
            with self.assertRaises(ValueError):
                self.module.apply_theme('../escape')
        runner.assert_not_called()

    def test_picker_cancel_has_no_write(self):
        self.assertTrue(callable(getattr(self.module, 'pick', None)), 'native picker is missing')
        with patch.object(self.module, 'run', return_value=subprocess.CompletedProcess([], 0, '')) as runner:
            self.assertEqual(self.module.pick(), 0)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(runner.call_args.args[0][:2], ['noctalia', 'dmenu'])

    def test_picker_escape_exit_is_not_an_error(self):
        with patch.object(self.module, 'run', side_effect=subprocess.CalledProcessError(1, 'dmenu')):
            self.assertEqual(self.module.pick(), 0)

    def test_cancelled_authorization_never_changes_user_wallpaper(self):
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value') as setter, \
             patch.object(self.module, 'run', side_effect=subprocess.CalledProcessError(126, 'pkexec')):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.apply_theme('anime-sea')
        setter.assert_not_called()

    def test_success_requires_both_readbacks_and_fixed_privilege_argv(self):
        asset = str(self.module.theme_dir('anime-sea') / 'backgrounds/asset.png')
        with patch.object(self.module, 'get_value', side_effect=[self.old, asset]), \
             patch.object(self.module, 'set_value') as setter, \
             patch.object(self.module, 'run', side_effect=self.fake_run) as runner:
            self.assertEqual(self.module.apply_theme('anime-sea'), 0)
        setter.assert_called_once_with('lockscreen.wallpaper', asset)
        runner.assert_called_once_with(['pkexec', self.module.HELPER, 'anime-sea'])

    def test_failed_lock_update_is_reported_as_partial(self):
        error = io.StringIO()
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value', side_effect=RuntimeError('fixture failure')), \
             patch.object(self.module, 'run', side_effect=self.fake_run), redirect_stderr(error):
            self.assertEqual(self.module.apply_theme('anime-sea'), 1)
        self.assertIn('Login theme changed; lock screen update/verification failed', self.inform.call_args.args[0])
        self.assertEqual(self.module.system_selection(), 'silent-dotfiles-anime-sea')

    def test_wrong_wallpaper_readback_never_reports_success(self):
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value'), \
             patch.object(self.module, 'run', side_effect=self.fake_run), redirect_stderr(io.StringIO()):
            self.assertEqual(self.module.apply_theme('anime-sea'), 1)

    def test_preview_and_editor_never_use_privilege_or_lock(self):
        with patch.object(self.module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as runner:
            self.assertEqual(self.module.preview('anime-sea'), 0)
        args = runner.call_args.args[0]
        self.assertEqual(args[:2], ['sddm-greeter-qt6', '--test-mode'])
        self.assertNotIn('shell', runner.call_args.kwargs)
        with patch.object(self.module, 'run') as runner:
            self.assertEqual(self.module.dispatch('layout'), 0)
        runner.assert_called_once_with(['noctalia', 'msg', 'lockscreen-widgets-edit'])

    def test_values_are_toml_quoted_without_a_shell(self):
        with patch.object(self.module, 'run') as runner:
            self.module.set_value('lockscreen.wallpaper', '/path with spaces/art.png')
        argv = runner.call_args.args[0]
        self.assertEqual(json.loads(argv[-1]), '/path with spaces/art.png')
        self.assertEqual(argv[:4], ['noctalia', 'msg', 'config-set', 'lockscreen.wallpaper'])

    def test_verified_change_gives_visible_feedback(self):
        asset = str(self.module.theme_dir('anime-sea') / 'backgrounds/asset.png')
        with patch.object(self.module, 'get_value', side_effect=[self.old, asset]), \
             patch.object(self.module, 'set_value'), \
             patch.object(self.module, 'run', side_effect=self.fake_run):
            self.assertEqual(self.module.apply_theme('anime-sea'), 0)
        self.inform.assert_called_once()
        self.assertIn('anime-sea', self.inform.call_args.args[0])

    def test_later_system_override_never_reports_success(self):
        (self.root / '99-override.conf').write_text('[Theme]\nCurrent=foreign\n')
        asset = str(self.module.theme_dir('anime-sea') / 'backgrounds/asset.png')
        with patch.object(self.module, 'get_value', side_effect=[self.old, asset]), \
             patch.object(self.module, 'set_value'), \
             patch.object(self.module, 'run', side_effect=self.fake_run):
            self.assertEqual(self.module.apply_theme('anime-sea'), 1)
        self.assertTrue(self.inform.call_args.kwargs['critical'])

    def test_preview_disables_only_its_inherited_mangohud_layer(self):
        with patch.dict(os.environ, {'MANGOHUD': '1'}):
            with patch.object(self.module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as runner:
                self.module.preview('anime-sea')
            self.assertEqual(os.environ['MANGOHUD'], '1')
        self.assertEqual(runner.call_args.kwargs['env'].get('DISABLE_MANGOHUD'), '1')

class UpstreamPresets(ControllerFixture):
    PIN = '8ba4a082409a65465b7221903e91cd4205cceb9c'

    def setUp(self):
        super().setUp()
        self.module.CACHE = self.root / 'cache'
        core = self.module.THEME_ROOT / 'silent-dotfiles-core'
        (core / 'configs').mkdir(parents=True)
        (core / 'components').mkdir()
        (core / 'backgrounds').mkdir()
        (core / 'Main.qml').write_text('fixture')
        (core / '.dotfiles-managed').write_text(self.PIN + '\n')
        (core / 'metadata.desktop').write_text(
            '[SddmGreeterTheme]\nName=Silent\nMainScript=Main.qml\nConfigFile=configs/default.conf\n'
            '# ConfigFile=configs/ken.conf\n')
        (core / 'configs/ken.conf').write_text(
            '[General]\nanimated-background-placeholder = ken.png\n'
            '[LockScreen]\nbackground = "ken.mp4"\n[LoginScreen]\nbackground = "ken.mp4"\n')
        (core / 'configs/nord.conf').write_text('[LockScreen]\nbackground = ""\n[LoginScreen]\nbackground =\n')
        (core / 'configs/Bad Name.conf').write_text('')
        self.fetched = []

        def download(url, target):
            self.fetched.append(url)
            target.write_bytes(b'fixture')
        fetch = patch.object(self.module, 'download', side_effect=download, create=True)
        fetch.start()
        self.addCleanup(fetch.stop)

    def preview_dir(self, name):
        with patch.object(self.module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as runner:
            self.assertEqual(self.module.preview(name), 0)
        args = runner.call_args.args[0]
        self.assertEqual(args[:2], ['sddm-greeter-qt6', '--test-mode'])
        self.assertEqual(runner.call_args.kwargs['env'].get('DISABLE_MANGOHUD'), '1')
        return Path(args[args.index('--theme') + 1])

    def test_list_shows_dotfiles_presets_then_upstream_configs(self):
        output = io.StringIO()
        with patch('sys.stdout', output):
            self.assertEqual(self.module.dispatch('list'), 0)
        ids = [line.split('\t')[0] for line in output.getvalue().splitlines()]
        self.assertEqual(ids, ['anime-sea', 'moon-wreck', 'berserk', 'rei', 'ken', 'nord'])

    def test_upstream_preview_selects_its_config_with_only_its_backgrounds(self):
        theme = self.preview_dir('ken')
        metadata = configparser.ConfigParser(interpolation=None)
        metadata.read(theme / 'metadata.desktop')
        self.assertEqual(metadata['SddmGreeterTheme']['ConfigFile'], 'configs/ken.conf')
        self.assertEqual((theme / 'Main.qml').read_text(), 'fixture')
        self.assertTrue((theme / 'backgrounds/ken.mp4').is_file())
        self.assertTrue((theme / 'backgrounds/ken.png').is_file())
        base = 'https://raw.githubusercontent.com/uiriansan/SilentSDDM/' + self.PIN + '/backgrounds/'
        self.assertEqual(sorted(self.fetched), [base + 'ken.mp4', base + 'ken.png'])
        self.assertFalse((self.module.THEME_ROOT / 'silent-dotfiles-core/backgrounds/ken.mp4').exists(),
                         'the installed theme is never modified')

    def test_backgrounds_are_cached_and_empty_values_use_the_default(self):
        self.preview_dir('nord')
        self.preview_dir('nord')
        self.assertEqual([url.rsplit('/', 1)[1] for url in self.fetched], ['default.jpg'])

    def test_upstream_presets_are_preview_only(self):
        with patch.object(self.module, 'run') as runner:
            with self.assertRaisesRegex(ValueError, 'preview only'):
                self.module.apply_theme('ken')
        runner.assert_not_called()

    def test_unknown_or_unsafe_names_are_rejected_before_any_work(self):
        for name in ('missing', '../ken', 'Bad Name'):
            with self.assertRaises(ValueError):
                self.module.preview(name)
        self.assertEqual(self.fetched, [])

class NativeLockVisuals(unittest.TestCase):
    def test_fresh_lock_default_is_the_installed_anime_artwork(self):
        data = tomllib.loads((ROOT / 'config/desktop/noctalia/.config/noctalia/lockscreen.toml').read_text())
        self.assertEqual(data['lockscreen'].get('wallpaper'),
                         '/usr/share/sddm/themes/silent-dotfiles-anime-sea/backgrounds/asset.png')

    def test_visual_defaults_do_not_modify_authentication(self):
        path = ROOT / 'config/desktop/noctalia/.config/noctalia/lockscreen.toml'
        self.assertTrue(path.is_file(), 'native lock visuals are missing')
        data = tomllib.loads(path.read_text())
        self.assertEqual(set(data), {'lockscreen'})
        self.assertEqual(set(data['lockscreen']), {
            'blurred_desktop', 'blur_intensity', 'tint_intensity',
            'tint_color', 'transition', 'transition_duration', 'wallpaper',
        })
        self.assertFalse(data['lockscreen']['blurred_desktop'])
        self.assertEqual(data['lockscreen']['transition'], ['fade'])
        hypr = (ROOT / 'config/desktop/hypr/.config/hypr/hyprland.lua').read_text()
        self.assertIn('hl.bind(mainMod .. " + Escape",      hl.dsp.exec_cmd(os.getenv("HOME") .. "/.local/bin/dotfiles-lock"))', hypr)
        self.assertIn('allow_session_lock_restore = true', hypr)
class ScreenThemeLauncher(unittest.TestCase):
    def test_stowed_wrapper_lists_presets_without_display_or_session_path(self):
        wrapper = ROOT / 'config/desktop/screen-themes/.local/bin/dotfiles-screen-theme'
        self.assertTrue(wrapper.is_file(), 'screen-theme launcher is missing')
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / '.local/bin').mkdir(parents=True)
            link = home / '.local/bin/dotfiles-screen-theme'
            link.symlink_to(wrapper)
            env = dict(os.environ, HOME=str(home), PATH='/usr/bin:/bin')
            env.pop('DISPLAY', None)
            env.pop('WAYLAND_DISPLAY', None)
            result = subprocess.run([str(link), 'list'], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([line.split('\t')[0] for line in result.stdout.splitlines()][:4],
                             ['anime-sea', 'moon-wreck', 'berserk', 'rei'])
        entry = ROOT / 'config/desktop/screen-themes/.local/share/applications/dotfiles-screen-themes.desktop'
        result = subprocess.run(['desktop-file-validate', str(entry)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('HOME/.local/bin/dotfiles-screen-theme', entry.read_text())