"""Native Noctalia picker for installed login/lock artwork; no privileged writes.

Besides the dotfiles artwork presets, every SilentSDDM config shipped with the installed
theme (configs/*.conf, e.g. `rei`) can be listed and previewed. Those are preview only: the
privileged selection helper accepts the dotfiles presets alone.
"""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request

IDS = ('anime-sea', 'moon-wreck', 'berserk', 'rei')
THEME_ROOT = Path('/usr/share/sddm/themes')
SELECTED = Path('/etc/sddm.conf.d/90-dotfiles-screen-theme.conf')
SYSTEM_CONFIG = Path('/etc/sddm.conf')
HELPER = '/usr/local/libexec/dotfiles-login-theme-select'
CATALOG = json.loads((Path(__file__).parent / 'catalog.json').read_text())
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'dotfiles/screen-themes'
UPSTREAM_BACKGROUND = 'https://raw.githubusercontent.com/uiriansan/SilentSDDM/{pin}/backgrounds/{name}'
SAFE_NAME = re.compile(r'[a-z0-9][a-z0-9-]*\Z')

def inform(message, critical=False):
    print(message, file=sys.stderr if critical else sys.stdout)
    try:
        subprocess.run(['notify-send', '-a', 'Login & Lock Themes', '-u',
                        'critical' if critical else 'normal', 'Login & Lock Themes', message],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass  # Notification availability must not turn an applied theme into a failure.

def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs)

def get_value(path):
    return tomllib.loads('value = ' + run(['noctalia', 'msg', 'config-get', path]).stdout)['value']

def set_value(path, value):
    run(['noctalia', 'msg', 'config-set', path, json.dumps(value)])

def theme_dir(preset):
    if preset not in IDS:
        raise ValueError('unknown screen-theme preset')
    return THEME_ROOT / ('silent-dotfiles-' + preset)

def core_dir():
    return THEME_ROOT / 'silent-dotfiles-core'

def upstream_presets():
    """SilentSDDM configs shipped with the installed (pinned) theme, e.g. 'rei'."""
    names = (path.stem for path in (core_dir() / 'configs').glob('*.conf'))
    return sorted(name for name in names if SAFE_NAME.match(name) and name not in IDS)

def download(url, target):
    with urllib.request.urlopen(url, timeout=60) as response:
        partial = target.with_name(target.name + '.part')
        partial.write_bytes(response.read())
        partial.replace(target)

def upstream_backgrounds(config):
    """File names in backgrounds/ that a SilentSDDM config displays (default.jpg when unset)."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(config)
    names = {parser.get(section, 'background', fallback='').strip('"') or 'default.jpg'
             for section in ('LockScreen', 'LoginScreen')}
    names.add(parser.get('General', 'animated-background-placeholder', fallback='').strip('"'))
    names.discard('')
    if any(Path(name).name != name or name.startswith('.') for name in names):
        raise ValueError('config names a background outside backgrounds/')
    return sorted(names)

def upstream_theme(name):
    """Unprivileged preview copy of the installed theme with only its config switched.

    Upstream artwork is not installed (the bootstrap sparse checkout skips it), so the
    backgrounds this config uses are fetched once from the installed pin and cached.
    """
    if name not in upstream_presets():
        raise ValueError('unknown screen-theme preset: ' + name)
    core = core_dir()
    pin = (core / '.dotfiles-managed').read_text().strip()
    if not re.fullmatch(r'[0-9a-f]{40}', pin):
        raise ValueError('installed SilentSDDM pin is unreadable')
    backgrounds = CACHE / 'backgrounds' / pin
    backgrounds.mkdir(parents=True, exist_ok=True)
    wanted = upstream_backgrounds((core / 'configs' / (name + '.conf')).read_text())
    for background in wanted:
        if not (backgrounds / background).is_file():
            download(UPSTREAM_BACKGROUND.format(pin=pin, name=background), backgrounds / background)
    theme = CACHE / 'preview' / name
    shutil.rmtree(theme, ignore_errors=True)
    theme.mkdir(parents=True)
    for entry in core.iterdir():
        if entry.name not in ('metadata.desktop', 'backgrounds'):
            (theme / entry.name).symlink_to(entry)
    (theme / 'backgrounds').mkdir()
    for background in wanted:
        (theme / 'backgrounds' / background).symlink_to(backgrounds / background)
    metadata = configparser.ConfigParser(interpolation=None)
    metadata.optionxform = lambda optionstr: optionstr
    metadata.read_string((core / 'metadata.desktop').read_text())
    metadata['SddmGreeterTheme']['ConfigFile'] = 'configs/' + name + '.conf'
    with (theme / 'metadata.desktop').open('w') as handle:
        metadata.write(handle)
    return theme

def system_selection():
    parser = configparser.ConfigParser(interpolation=None)
    parser.read([str(path) for path in sorted(SELECTED.parent.glob("*.conf"))] + [str(SYSTEM_CONFIG)])
    return parser.get('Theme', 'Current', fallback='')

def apply_theme(preset):
    if preset in upstream_presets():
        raise ValueError(preset + ' is a SilentSDDM config: preview only (apply accepts ' + ', '.join(IDS) + ')')
    directory = theme_dir(preset)
    item = next(item for item in CATALOG if item['id'] == preset)
    asset = directory / 'backgrounds' / ('asset' + Path(item['source']).suffix.lower())
    if not asset.is_file():
        raise FileNotFoundError(asset)
    get_value('lockscreen.wallpaper')  # Fail before privilege escalation if the shell is unavailable.
    run(['pkexec', HELPER, preset])  # Cancellation exits without touching user preferences.
    try:
        set_value('lockscreen.wallpaper', str(asset))
        if get_value('lockscreen.wallpaper') != str(asset):
            raise RuntimeError('native wallpaper readback differs')
        if system_selection() != 'silent-dotfiles-' + preset:
            raise RuntimeError('system theme readback differs')
    except (subprocess.CalledProcessError, OSError, ValueError, RuntimeError) as error:
        inform('Login theme changed; lock screen update/verification failed: ' + str(error), critical=True)
        return 1
    inform('Theme selected: ' + preset + '. Lock wallpaper is saved; login uses it at the next greeter.')
    return 0

def preview(preset):
    directory = theme_dir(preset) if preset in IDS else upstream_theme(preset)
    env = dict(os.environ, QT_IM_MODULE='qtvirtualkeyboard', DISABLE_MANGOHUD='1',
               QML2_IMPORT_PATH=str(THEME_ROOT / 'silent-dotfiles-core/components'))
    return subprocess.run(['sddm-greeter-qt6', '--test-mode', '--theme', str(directory)],
                          env=env, check=True).returncode

def pick():
    actions = {item['label']: ('apply', item['id']) for item in CATALOG}
    actions.update({'Edit lock layout…': ('layout', None), 'Lock screen settings…': ('settings', None)})
    try:
        result = run(['noctalia', 'dmenu', '-p', 'Login & Lock Themes (login is system-wide)'],
                     input='\n'.join(actions) + '\n')
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return 0  # User dismissed the chooser.
        raise
    chosen = result.stdout.strip()
    if not chosen:
        return 0
    if chosen not in actions:
        raise ValueError('picker returned an unknown action')
    action, preset = actions[chosen]
    return dispatch(action, preset)

def dispatch(action, preset=None):
    if action == 'pick':
        return pick()
    if action == 'list':
        for item in CATALOG:
            print(item['id'] + '\t' + item['label'])
        for name in upstream_presets():
            print(name + '\tSilentSDDM: ' + name + ' (preview only)')
        return 0
    if action == 'apply':
        return apply_theme(preset)
    if action == 'preview':
        return preview(preset)
    if action == 'layout':
        run(['noctalia', 'msg', 'lockscreen-widgets-edit'])
        return 0
    if action == 'settings':
        run(['noctalia', 'msg', 'settings-open'])
        return 0
    raise ValueError('unknown action')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='pick',
                        choices=('pick', 'list', 'apply', 'preview', 'layout', 'settings'))
    parser.add_argument('preset', nargs='?', metavar='preset', choices=IDS + tuple(upstream_presets()),
                        help='an ID from `list` (SilentSDDM configs are preview only)')
    args = parser.parse_args()
    if args.action in ('apply', 'preview') and args.preset is None:
        parser.error('apply/preview requires a preset ID')
    try:
        return dispatch(args.action, args.preset)
    except (subprocess.CalledProcessError, OSError, ValueError) as error:
        inform('Theme selection failed: ' + str(error), critical=True)
        return 1

if __name__ == '__main__':
    sys.exit(main())
