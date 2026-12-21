"""dotfiles-lock: animated Rei lock when the Rei preset is selected, Noctalia lock otherwise."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
QML = ROOT / 'config/desktop/screen-themes/.config/quickshell/dotfiles-lock'
FAKE_QS = '''#!/bin/sh
printf '%s\\n' "$*" > "$FAKE_DIR/qs-args"
env > "$FAKE_DIR/qs-env"
case "$FAKE_QS_MODE" in
  secure) echo "INFO qml: DOTFILES_LOCK_SECURE"; sleep 0.2 ;;
  crash) echo "ERROR qml: boom"; exit 1 ;;
  hang) sleep 30 ;;
esac
'''
FAKE_NOCTALIA = '#!/bin/sh\nprintf "%s\\n" "$*" >> "$FAKE_DIR/noctalia-calls"\n'


def load():
    spec = importlib.util.spec_from_file_location('dotfiles_lock', ROOT / 'apps/screen-themes/lock.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Launcher(unittest.TestCase):
    def setUp(self):
        self.module = load()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)
        bin_dir = self.dir / 'bin'
        bin_dir.mkdir()
        for name, body in (('qs', FAKE_QS), ('noctalia', FAKE_NOCTALIA)):
            (bin_dir / name).write_text(body)
            (bin_dir / name).chmod(0o755)
        self.theme = self.dir / 'themes/silent-dotfiles-rei'
        (self.theme / 'backgrounds').mkdir(parents=True)
        (self.theme / 'backgrounds/asset.mp4').write_bytes(b'fixture')
        config = self.dir / 'config'
        config.mkdir()
        (config / 'shell.qml').write_text('fixture')
        self.selection = self.dir / 'selection.conf'
        self.select('silent-dotfiles-rei')
        self.module.SELECTION = self.selection
        self.module.THEMES = self.dir / 'themes'
        self.module.CONFIG = config
        self.module.LOG = self.dir / 'lock.log'
        self.env = {'PATH': str(bin_dir) + ':' + os.environ['PATH'], 'FAKE_DIR': str(self.dir)}
        self.saved = {key: os.environ.get(key) for key in (*self.env, 'FAKE_QS_MODE')}
        os.environ.update(self.env)
        self.addCleanup(self.restore)

    def restore(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def select(self, theme):
        self.selection.write_text('[Theme]\nCurrent=' + theme + '\n')

    def noctalia_calls(self):
        path = self.dir / 'noctalia-calls'
        return path.read_text().splitlines() if path.exists() else []

    def test_rei_lock_is_used_only_for_the_rei_preset_with_assets(self):
        self.assertEqual(self.module.rei_theme(), self.theme)
        self.select('silent-dotfiles-anime-sea')
        self.assertIsNone(self.module.rei_theme())
        self.select('silent-dotfiles-rei')
        (self.theme / 'backgrounds/asset.mp4').unlink()
        self.assertIsNone(self.module.rei_theme())

    def test_secure_lock_never_calls_noctalia_and_runs_without_mangohud(self):
        os.environ['FAKE_QS_MODE'] = 'secure'
        self.assertEqual(self.module.lock(self.theme, timeout=3), 0)
        self.assertEqual(self.noctalia_calls(), [])
        env = (self.dir / 'qs-env').read_text().splitlines()
        self.assertIn('DISABLE_MANGOHUD=1', env)
        self.assertIn('DOTFILES_LOCK_THEME=' + str(self.theme), env)
        self.assertIn('DOTFILES_LOCK_PREVIEW=0', env)
        self.assertIn('-p ' + str(self.module.CONFIG), (self.dir / 'qs-args').read_text())

    def test_crashed_or_silent_rei_lock_falls_back_to_noctalia(self):
        for mode in ('crash', 'hang'):
            (self.dir / 'noctalia-calls').unlink(missing_ok=True)
            os.environ['FAKE_QS_MODE'] = mode
            self.module.lock(self.theme, timeout=0.5)
            self.assertEqual(self.noctalia_calls(), ['msg session lock'], mode)

    def test_main_uses_noctalia_when_rei_is_not_selected(self):
        self.select('silent-dotfiles-berserk')
        self.assertEqual(self.module.main([]), 0)
        self.assertEqual(self.noctalia_calls(), ['msg session lock'])
        self.assertFalse((self.dir / 'qs-args').exists())

    def test_preview_never_locks_and_never_falls_back(self):
        os.environ['FAKE_QS_MODE'] = 'crash'
        self.assertEqual(self.module.main(['--preview']), 1)
        self.assertIn('DOTFILES_LOCK_PREVIEW=1', (self.dir / 'qs-env').read_text().splitlines())
        self.assertEqual(self.noctalia_calls(), [])


@unittest.skipUnless(shutil.which('qs'), 'quickshell is not installed')
class QmlSmoke(unittest.TestCase):
    def test_preview_loads_without_qml_errors(self):
        assets = ROOT / 'apps/screen-themes/assets'
        with tempfile.TemporaryDirectory() as directory:
            theme = Path(directory) / 'silent-dotfiles-rei'
            (theme / 'backgrounds').mkdir(parents=True)
            shutil.copy(assets / 'rei-3440x1440.png', theme / 'backgrounds/asset.png')
            shutil.copy(assets / 'rei-3440x1440.mp4', theme / 'backgrounds/asset.mp4')
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen', DISABLE_MANGOHUD='1',
                       DOTFILES_LOCK_THEME=str(theme), DOTFILES_LOCK_PREVIEW='1', DOTFILES_LOCK_SMOKE='1')
            result = subprocess.run(['qs', '-p', str(QML)], env=env, text=True,
                                    capture_output=True, timeout=30)
        output = result.stdout + result.stderr
        self.assertIn('DOTFILES_LOCK_SMOKE_OK', output)
        for bad in ('ReferenceError', 'TypeError', 'is not a type', 'is not installed', 'Cannot assign'):
            self.assertNotIn(bad, output)


if __name__ == '__main__':
    unittest.main()
