"""Back up and restore Vivaldi's look and feel: themes, panels, toolbars, tabs, layouts, shortcuts.

usage: look.py export|restore|check [--profile DIR] [--data DIR] [--force] [--auto]
Only an allowlist of UI settings leaves the profile. Passwords, cookies,
history, sessions, bookmarks and the Vivaldi account/Sync login never do.
restore applies the repo copy once per export, so later local tweaks survive
re-running the bootstrap; --force applies it again anyway. export --auto (the
systemd timer) only exports from a profile that was restored or exported before,
so a fresh install never overwrites the repo copy with Vivaldi's defaults.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

PROFILE = Path.home() / '.config/vivaldi/Default'
DATA = Path(__file__).resolve().parent / 'look-and-feel'
SETTINGS = 'look-and-feel.json'
IMAGES = 'VivaldiThumbnails'
MARKER = '.dotfiles-look-and-feel'
BACKUP = 'Preferences.before-look-restore'
# vivaldi.* settings that make up the look and feel. Some live in the Sync account
# layer on a signed-in profile and in the local layer elsewhere; both are read.
LOOK_KEYS = ('address_bar', 'appearance', 'auto_hide', 'chained_commands', 'context_dialogs', 'dashboard', 'downloads', 'keyboard',
             'layouts', 'mail', 'notes', 'panels', 'quick_commands', 'sessions', 'settings', 'startpage',
             'status_bar', 'tabs', 'theme', 'themes', 'toolbars', 'translate', 'webpages', 'workspaces')
ACCOUNT_SKIP = ('bookmarks', 'startup')  # bookmark bookkeeping and usage statistics
# A never-opened profile would start Vivaldi's welcome wizard, whose layout page
# overrides the restored tab bar and stacking. Vivaldi 8.3 opens it until
# startup.has_seen_feature reaches the newest welcome feature (1 = mail), and then
# at the first page missing from read_pages (page keys from its bundle.js).
# Seeded on fresh profiles only; a used profile keeps its own state.
WELCOME_PAGES = ['intro', 'a11y_settings', 'account', 'control', 'import_data', 'tracker_and_ad', 'layouts',
                 'personalize', 'panel_internal', 'panel_apps', 'welcome_feature_amount', 'mail_setup']
WELCOME_SEEN = {'vivaldi': {
    'startup': {'has_seen_welcome_page': True, 'has_seen_feature': 1},
    'welcome': {'read_pages': WELCOME_PAGES, 'seen_pages': WELCOME_PAGES},
}}
VOLATILE = ('timestamp',)  # Vivaldi re-stamps a layout every time it applies it
FORBIDDEN = re.compile(r'token|password|cookie|secret|@', re.IGNORECASE)
THUMBNAIL = re.compile(r'^chrome://vivaldi-data/thumbnail/([A-Za-z0-9._-]+)$')


def without_volatile(value):
    if isinstance(value, dict):
        return {key: without_volatile(item) for key, item in value.items() if key not in VOLATILE}
    if isinstance(value, list):
        return [without_volatile(item) for item in value]
    return value


def account_layer(prefs):
    return {key: value for key, value in prefs.get('account_values', {}).get('vivaldi', {}).items()
            if key not in ACCOUNT_SKIP}


def effective(prefs):
    """Vivaldi settings as the browser applies them: the Sync account layer overrides the local one."""
    vivaldi = copy.deepcopy(prefs.get('vivaldi', {}))
    merge(vivaldi, account_layer(prefs))
    return vivaldi


def look_of(prefs):
    """The allowlisted look-and-feel subset of a Preferences dict, as one local layer.

    A browser that is not signed in to Sync drops account_values, so account-layer
    settings are exported (and restored) as ordinary local settings.
    """
    vivaldi = effective(prefs)
    look = {key: vivaldi[key] for key in LOOK_KEYS if key in vivaldi}
    color = vivaldi.get('system', {}).get('desktop_theme_color')
    if color is not None:
        look['system'] = {'desktop_theme_color': color}
    return {'vivaldi': without_volatile(look)}


def images_of(look):
    """File names of the theme background images a look refers to."""
    names = []
    for theme in look.get('vivaldi', {}).get('themes', {}).get('user', []):
        match = THUMBNAIL.match(theme.get('backgroundImage', ''))
        if match:
            names.append(match.group(1))
    return names


def assert_clean(text, username):
    hits = {match.group(0).lower() for match in FORBIDDEN.finditer(text)}
    if username and username.lower() in text.lower():
        hits.add('account username')
    if hits:
        raise ValueError('refusing to export private-looking data: ' + ', '.join(sorted(hits)))


def load_look(data):
    return json.loads((data / SETTINGS).read_text())


def write_if_changed(path, content):
    if not path.is_file() or path.read_bytes() != content:
        path.write_bytes(content)


def stamp_of(text):
    return hashlib.sha256(text).hexdigest()


def export(profile, data):
    prefs = json.loads((profile / 'Preferences').read_text())
    look = look_of(prefs)
    text = (json.dumps(look, indent=1, sort_keys=True) + '\n').encode()
    assert_clean(text.decode(), prefs.get('vivaldi', {}).get('vivaldi_account', {}).get('username', ''))
    images = data / IMAGES
    images.mkdir(parents=True, exist_ok=True)
    wanted = images_of(look)
    for old in images.iterdir():
        if old.name not in wanted:
            old.unlink()
    for name in wanted:
        write_if_changed(images / name, (profile / IMAGES / name).read_bytes())
    write_if_changed(data / SETTINGS, text)
    # This profile now matches the export: a later restore of it is a no-op.
    (profile / MARKER).write_text(stamp_of(text) + '\n')
    return look


def merge(target, source):
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


def differences(want, have, path=''):
    """Dotted paths of every allowlisted setting whose value differs in `have`."""
    found = []
    for key, value in want.items():
        here = path + '.' + key if path else key
        if isinstance(value, dict) and isinstance(have.get(key), dict):
            found += differences(value, have[key], here)
        elif key not in have or without_volatile(have[key]) != value:
            found.append(here)
    return found


def mismatches(look, prefs):
    """Exported settings whose effective value in a Preferences dict differs."""
    return differences(look, {'vivaldi': effective(prefs)})


def restore(profile, data, force=False):
    look = load_look(data)
    stamp = stamp_of((data / SETTINGS).read_bytes())
    marker = profile / MARKER
    if not force and marker.is_file() and marker.read_text().strip() == stamp:
        return 'unchanged since the last restore - keeping local changes'
    path = profile / 'Preferences'
    profile.mkdir(parents=True, exist_ok=True)
    prefs = copy.deepcopy(WELCOME_SEEN)
    if path.is_file():
        prefs = json.loads(path.read_text())
        if not (profile / BACKUP).exists():  # keep the very first, pre-dotfiles copy
            shutil.copy2(path, profile / BACKUP)
    merge(prefs, look)
    temporary = profile / 'Preferences.dotfiles-tmp'
    temporary.write_text(json.dumps(prefs, separators=(',', ':')))
    temporary.replace(path)
    (profile / IMAGES).mkdir(exist_ok=True)
    for name in images_of(look):
        shutil.copy2(data / IMAGES / name, profile / IMAGES / name)
    marker.write_text(stamp + '\n')
    return 'restored'


def running():
    return subprocess.run(['pgrep', '-x', 'vivaldi-bin'], capture_output=True).returncode == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('export', 'restore', 'check'))
    parser.add_argument('--profile', type=Path, default=PROFILE, help='Vivaldi profile dir (default: %(default)s)')
    parser.add_argument('--data', type=Path, default=DATA, help='export dir (default: %(default)s)')
    parser.add_argument('--force', action='store_true', help='restore even if this export was applied before')
    parser.add_argument('--auto', action='store_true', help='export only from a restored/exported profile (timer)')
    args = parser.parse_args(argv)
    if args.action == 'export':
        if args.auto and not (args.profile / MARKER).is_file():
            print('skip: this Vivaldi profile was never restored from the dotfiles')
            return 0
        export(args.profile, args.data)
        print('exported Vivaldi look and feel to', args.data)
        return 0
    if args.action == 'check':
        found = mismatches(load_look(args.data), json.loads((args.profile / 'Preferences').read_text()))
        for path in found:
            print('differs: ' + path)
        if not found:
            print('Vivaldi look and feel matches', args.data)
        return 1 if found else 0
    if running():
        print('Vivaldi is running (it rewrites its settings on exit) - close it first', file=sys.stderr)
        return 1
    print('Vivaldi look and feel:', restore(args.profile, args.data, force=args.force))
    return 0


if __name__ == '__main__':
    sys.exit(main())
