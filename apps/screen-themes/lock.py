"""Lock the session with the animated Rei lock when the Rei login preset is selected.

usage: dotfiles-lock [--preview]
The Rei lock must report DOTFILES_LOCK_SECURE (every screen covered) within a few
seconds; otherwise it is killed and Noctalia's native lock is used, so a broken
Rei lock never leaves the session unlocked. --preview opens it in a normal window
(a real password check, never a lock).
"""
import argparse
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import time

SELECTION = Path('/etc/sddm.conf.d/90-dotfiles-screen-theme.conf')
THEMES = Path('/usr/share/sddm/themes')
CONFIG = Path.home() / '.config/quickshell/dotfiles-lock'
LOG = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'dotfiles/dotfiles-lock.log'
NOCTALIA = ['noctalia', 'msg', 'session', 'lock']
SECURE = b'DOTFILES_LOCK_SECURE'
TIMEOUT = 5.0


def selected_theme():
    try:
        lines = SELECTION.read_text().splitlines()
    except OSError:
        return None
    values = [line.split('=', 1)[1].strip() for line in lines if line.startswith('Current=')]
    return values[-1] if values else None


def rei_theme():
    """The installed Rei theme, or None when the Rei lock must not be used."""
    if selected_theme() != 'silent-dotfiles-rei' or not shutil.which('qs'):
        return None
    theme = THEMES / 'silent-dotfiles-rei'
    if not (theme / 'backgrounds/asset.mp4').is_file() or not (CONFIG / 'shell.qml').is_file():
        return None
    return theme


def command(theme, preview):
    env = dict(os.environ, DOTFILES_LOCK_THEME=str(theme), DOTFILES_LOCK_PREVIEW='1' if preview else '0',
               DISABLE_MANGOHUD='1')  # MangoHud's Vulkan layer crashes FFmpeg here; a crashed lock is a dead screen.
    return ['qs', '--no-duplicate', '-p', str(CONFIG)], env


def wait_secure(proc, log, timeout):
    """Read the locker's output until it reports a secure lock, exits, or time runs out."""
    deadline = time.monotonic() + timeout
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ)
    seen = b''
    while (left := deadline - time.monotonic()) > 0:
        if not selector.select(left):
            break
        chunk = os.read(proc.stdout.fileno(), 4096)
        if not chunk:
            break
        log.write(chunk)
        seen = (seen + chunk)[-4096:]
        if SECURE in seen:
            return True
    return False


def lock(theme, timeout=TIMEOUT):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    argv, env = command(theme, preview=False)
    with LOG.open('wb') as log:
        proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if wait_secure(proc, log, timeout):
            # Keep draining until unlock so the locker never blocks on a full pipe.
            while chunk := os.read(proc.stdout.fileno(), 4096):
                log.write(chunk)
            return proc.wait()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        log.write(b'dotfiles-lock: Rei lock not secure; using the Noctalia lock\n')
    return subprocess.run(NOCTALIA).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--preview', action='store_true', help='open the lock in a window; never locks')
    args = parser.parse_args(argv)
    theme = rei_theme()
    if args.preview:
        if theme is None:
            print('dotfiles-lock: the Rei lock needs the rei preset, quickshell and its config', file=sys.stderr)
            return 1
        argv_, env = command(theme, preview=True)
        return subprocess.run(argv_, env=env).returncode
    if theme is None:
        return subprocess.run(NOCTALIA).returncode
    return lock(theme)


if __name__ == '__main__':
    sys.exit(main())
