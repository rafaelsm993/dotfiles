"""Exercise the POSIX entry point without invoking any installer."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Shim(unittest.TestCase):
    def test_dry_run_never_installs_missing_prerequisites(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / 'bin'
            commands.mkdir()
            for name, source in {
                'pacman': '#!/bin/sh\nexit 1\n',
                'sudo': '#!/bin/sh\nprintf sudo-called > "$PROBE"\nexit 99\n',
                'fish': '#!/bin/sh\nprintf "%s\\n" "$@"\n',
            }.items():
                target = commands / name
                target.write_text(source)
                target.chmod(0o755)
            marker = root / 'sudo'
            result = subprocess.run(['/bin/sh', str(ROOT / 'bootstrap.sh'), '--dry-run'],
                                    env=dict(os.environ, PATH=str(commands) + ':/usr/bin:/bin', PROBE=str(marker)),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(marker.exists(), 'dry-run must not install prerequisites')
            self.assertIn('--dry-run', result.stdout)

    def test_default_non_terminal_refuses_before_installing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / 'bin'
            commands.mkdir()
            for name in ('pacman', 'sudo'):
                target = commands / name
                target.write_text('#!/bin/sh\nprintf called > "$PROBE"\nexit 99\n')
                target.chmod(0o755)
            marker = root / 'mutated'
            result = subprocess.run(['/bin/sh', str(ROOT / 'bootstrap.sh')],
                                    env=dict(os.environ, PATH=str(commands) + ':/usr/bin:/bin', PROBE=str(marker)),
                                    stdin=subprocess.DEVNULL, text=True, capture_output=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn('--non-interactive', result.stderr)
            self.assertFalse(marker.exists())

    def test_msys2_skips_the_arch_check_and_pacman_prerequisites(self):
        # Native Windows: windows/bootstrap.ps1 already installed fish + python; no sudo, no stow there.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / 'bin'
            commands.mkdir()
            for name, source in {
                'uname': '#!/bin/sh\necho Msys\n',
                'pacman': '#!/bin/sh\nprintf pacman-called > "$PROBE"\nexit 99\n',
                'sudo': '#!/bin/sh\nprintf sudo-called > "$PROBE"\nexit 99\n',
                'fish': '#!/bin/sh\nprintf "%s\\n" "$@"\n',
            }.items():
                target = commands / name
                target.write_text(source)
                target.chmod(0o755)
            marker = root / 'mutated'
            result = subprocess.run(['/bin/sh', str(ROOT / 'bootstrap.sh'), '--non-interactive', '--only', 'winget'],
                                    env=dict(os.environ, PATH=str(commands) + ':/usr/bin:/bin', PROBE=str(marker)),
                                    stdin=subprocess.DEVNULL, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('targets Arch Linux', result.stderr)
            self.assertFalse(marker.exists(), 'MSYS2 must not run pacman/sudo from the shim')
            self.assertIn('winget', result.stdout)

    def test_status_does_not_run_pacman_or_create_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            commands = root / 'bin'
            commands.mkdir()
            target = commands / 'pacman'
            target.write_text('#!/bin/sh\nprintf called > "$PROBE"\nexit 99\n')
            target.chmod(0o755)
            blocked = commands / 'sudo'
            blocked.write_text('#!/bin/sh\nexit 99\n')
            blocked.chmod(0o755)
            marker = root / 'pacman'
            state = root / 'state'
            result = subprocess.run(['/bin/sh', str(ROOT / 'bootstrap.sh'), '--status'],
                                    env=dict(os.environ, PATH=str(commands) + ':/usr/bin:/bin',
                                             PROBE=str(marker), XDG_STATE_HOME=str(state)),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('No saved setup', result.stdout)
            self.assertFalse(marker.exists())
            self.assertFalse(state.exists())


if __name__ == '__main__':
    unittest.main()
