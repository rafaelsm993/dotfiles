# Vivaldi look and feel in the dotfiles + fresh-install VM test — Implementation Plan

> **Execution rules.**
> - The agent never commits, pushes, runs `sudo`, or touches the host's live Vivaldi profile except to *read* it.
> - Never `git add -A`, `git stash` or `git checkout` in `/mnt/FILES/Projects/dotfiles`.
> - Every step says **where** it runs: **host** (this PC) or **VM** (`cachyos` guest, `user@192.168.122.110`). "User step" means the user types it (sudo password, GUI login).
> - TDD per task: write the test, run it and see it fail, implement, run it and see it pass.

**Goal:** A fresh CachyOS install gets the same Vivaldi look (theme, panels, toolbars, tabs, layouts, shortcuts) from the dotfiles bootstrap, never copying passwords, cookies, history, sessions, bookmarks or the Sync login. This is proven on the `cachyos` VM.

**Architecture:**
- `apps/vivaldi/look.py` does three things with an allowlist of UI settings:
  - `export` writes them from a profile's `Preferences` into `apps/vivaldi/look-and-feel/`.
  - `restore` deep-merges them back.
  - `check` diffs them.
- A new desktop bootstrap phase `vivaldi` (after `obs`) runs `restore`. It is modelled on the existing `obs` phase: skip while the app is running, idempotent.
- A marker file in the profile makes reruns keep later local changes. The repo copy is only re-applied after a new `export`.
- **Automatic export (user decision):** a systemd user timer runs `export --auto` 2 min after login and then every 15 min. It keeps the repo copy current without any manual step; the user still reviews and commits it.
  - `--auto` only exports from a profile that carries the marker (written by `export` and `restore`). A brand-new install can never overwrite the repo copy with Vivaldi's default look before the bootstrap restored it.
  - `export` rewrites files only when their content changed, so an unchanged look leaves `git status` clean.
- The timer, its service and a `dotfiles-vivaldi-look` wrapper live in a new stow package `vivaldi/`, enabled by the `vivaldi` phase.
- **Decisions from the user:** pinned tabs are out of scope ("forget about it"). The old backup `/mnt/FILES/Backups/vivaldi/` is deleted once the repo copy exists and matches it (Task 3).

**Stack:** Python 3 stdlib, fish bootstrap (`scripts/bootstrap/`), `unittest` + `tests/run.fish`, libvirt VM `cachyos` with `tests/vm-snap.fish` save states.

---

## Current context (probed 2026-12-20 17:30, read-only)

- **Source data.** `/mnt/FILES/Backups/vivaldi/look-and-feel/` holds the look-only export made this session:
  - `look-and-feel.json` and `VivaldiThumbnails/MCD6TDLTOR4ZPG66LNZGVS7ALB6L27FB.gif` (5.0 MB, the "Pokemon room" theme background).
  - Its secret scan (`token|password|cookie|secret|@|<account username>`) found 0 hits.
  - The only URLs in it are `vivaldi.com`/`vivaldi.net` hosts (built-in web panels), so it is safe for the **public** repo.
- **Allowlist** (from the user's live `Default/Preferences`; see skill reference `app-settings-backup.md`):
  - `vivaldi.{address_bar, appearance, auto_hide, chained_commands, dashboard, layouts, panels, settings, startpage, status_bar, tabs, theme, themes, toolbars}`
  - `vivaldi.system.desktop_theme_color`
  - `account_values.vivaldi` minus `bookmarks` and `startup` (usage stats)
  - `browser.theme`
  - `Preferences` also holds `vivaldi.vivaldi_account.refresh_token`, so a raw copy of `Preferences` is never acceptable.
- **Theme images:** a user theme's `backgroundImage` of the form `chrome://vivaldi-data/thumbnail/<id>` is the file `Default/VivaldiThumbnails/<id>`.
- **Keyboard shortcuts:** only `account_values.vivaldi.keyboard.shortcuts.alt_opens_menu = true` is customised; there is no `vivaldi.actions` key, so everything else is default. Nothing more to export.
- **Process name:** the running browser is `vivaldi-bin` (`pgrep -l vivaldi`). Vivaldi rewrites `Preferences` on exit, so restore only while it is closed.
- **Bootstrap:**
  - `bootstrap.fish` line 19 sources phase files in a fixed list.
  - `scripts/bootstrap/profiles.fish` sets the desktop `PHASES` (`… desktop obs prune login …`).
  - `run CMD` prints `would run: CMD` in `--dry-run`.
  - The `obs` phase (`scripts/bootstrap/phases/obs.fish` + `apps/obs/configure.py`) is the pattern to copy.
  - Vivaldi itself is installed by the packages phase (`scripts/packages-desktop.txt` lines 73–74: `vivaldi`, `vivaldi-ffmpeg-codecs`).
- **Tests:**
  - `tests/test_bootstrap.fish` → `test_stable_profile_sequences` asserts the exact desktop phase list. It must gain `vivaldi`.
  - The Python suite runs via `tests/run_all.sh` line 28 (`unittest discover -s tests/python`).
- **Repo hygiene:** the worktree is clean at `fd1390d`. That commit tracked 8 `__pycache__/*.pyc` files (`git ls-files | grep __pycache__`). New tests must not create more: set `sys.dont_write_bytecode = True` before loading modules (see Q3).
- **VM:**
  - `virsh -c qemu:///system list --all` → `cachyos shut off`.
  - Save states in `/mnt/FILES/VMs/snapshots/cachyos/`: `post-instal` (untouched install), `test-ready` (fresh install + SSH key + stand-in FILES disk; the documented start point of every test run), `run2-projects`.
  - Guest login shell is fish, so run bash snippets as `ssh vm bash -s < script.sh`.
  - Drive Hyprland over SSH with `HYPRLAND_INSTANCE_SIGNATURE=$(command ls -t /run/user/$(id -u)/hypr | head -1)`.

## Commands

- **G (gate, host):** `cd /mnt/FILES/Projects/dotfiles && ./tests/run_all.sh > "$TMPDIR/gate.log" 2>&1; echo GATE_EXIT=$?; grep -aoE 'Ran [0-9]+ tests|# pass [0-9]+, fail [0-9]+' "$TMPDIR/gate.log"`
  - Baseline: `GATE_EXIT=0`, `Ran 187 tests`, `# pass 37, fail 0`.
- **P (Vivaldi tests, host):** `cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -m unittest tests.python.test_vivaldi_look 2>&1 | tail -3`
- **B (bootstrap tests, host):** `cd /mnt/FILES/Projects/dotfiles && fish tests/run.fish 2>&1 | tail -3`

---

## Part 1 — In the repo (host)

### Task 1: tests for `look.py` — RED

**Create:** `tests/python/test_vivaldi_look.py`

```python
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
            'system': {'desktop_theme_color': 1, 'search_engine': 'private'},
            'vivaldi_account': {'username': 'fixtureuser', 'refresh_token': 'SECRET-REFRESH'},
            'geolocation': {'list': ['private']},
            'startup': {'active_days': [1, 2]},
        },
        'account_values': {'vivaldi': {
            'keyboard': {'shortcuts': {'alt_opens_menu': True}},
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
        self.assertEqual(sorted(look), ['account_values', 'browser', 'vivaldi'])
        self.assertEqual(sorted(look['vivaldi']), ['panels', 'system', 'tabs', 'theme', 'themes'])
        self.assertEqual(look['vivaldi']['system'], {'desktop_theme_color': 1})
        self.assertEqual(look['account_values'], {'vivaldi': {'keyboard': {'shortcuts': {'alt_opens_menu': True}}}})
        self.assertEqual(look['browser'], {'theme': {'saved_local_theme': 'CAAQAEgB'}})
        for private in ('SECRET-REFRESH', 'fixtureuser', 'geolocation', 'deleted_partners', 'active_days', 'password', 'window_placement'):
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
        (self.profile / 'VivaldiThumbnails' / IMAGE).unlink()
        self.assertEqual(self.module.restore(self.profile, self.data), 'restored')
        prefs = self.prefs()
        self.assertEqual(prefs['vivaldi']['tabs'], {'bar': {'position': 'left'}})
        self.assertEqual(prefs['vivaldi']['themes']['user'][0]['name'], 'Fixture')
        self.assertEqual(prefs['vivaldi']['vivaldi_account']['refresh_token'], 'SECRET-REFRESH')
        self.assertEqual(prefs['vivaldi']['system']['search_engine'], 'private')
        self.assertTrue((self.profile / 'Preferences.before-look-restore').is_file())
        self.assertTrue((self.profile / 'VivaldiThumbnails' / IMAGE).is_file())
        self.assertEqual(self.module.differences(self.module.load_look(self.data), prefs), [])

    def test_restore_seeds_a_profile_vivaldi_has_never_opened(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.assertEqual(self.module.restore(fresh, self.data), 'restored')
        self.assertEqual(json.loads((fresh / 'Preferences').read_text()), self.module.load_look(self.data))
        self.assertTrue((fresh / 'VivaldiThumbnails' / IMAGE).is_file())
        self.assertFalse((fresh / 'Preferences.before-look-restore').exists())

    def test_rerun_keeps_local_changes_until_a_new_export_or_force(self):
        self.module.export(self.profile, self.data)
        self.module.restore(self.profile, self.data)
        changed = self.prefs()
        changed['vivaldi']['tabs'] = {'bar': {'position': 'bottom'}}
        self.write_prefs(changed)
        self.assertEqual(self.module.restore(self.profile, self.data), 'unchanged since the last restore - keeping local changes')
        self.assertEqual(self.prefs()['vivaldi']['tabs'], {'bar': {'position': 'bottom'}})
        self.assertEqual(self.module.restore(self.profile, self.data, force=True), 'restored')
        self.assertEqual(self.prefs()['vivaldi']['tabs'], {'bar': {'position': 'left'}})

    def test_backup_of_the_original_preferences_is_never_overwritten(self):
        self.module.export(self.profile, self.data)
        original = (self.profile / 'Preferences').read_text()
        self.module.restore(self.profile, self.data)
        self.module.restore(self.profile, self.data, force=True)
        self.assertEqual((self.profile / 'Preferences.before-look-restore').read_text(), original)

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
```

Run **P**. Expected RED: `FAILED (errors=11)`, each a `FileNotFoundError` for `apps/vivaldi/look.py`.

### Task 2: `look.py` — GREEN

**Create:** `apps/vivaldi/look.py`

```python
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
LOOK_KEYS = ('address_bar', 'appearance', 'auto_hide', 'chained_commands', 'dashboard', 'layouts', 'panels',
             'settings', 'startpage', 'status_bar', 'tabs', 'theme', 'themes', 'toolbars')
ACCOUNT_SKIP = ('bookmarks', 'startup')  # bookmark bookkeeping and usage statistics
FORBIDDEN = re.compile(r'token|password|cookie|secret|@', re.IGNORECASE)
THUMBNAIL = re.compile(r'^chrome://vivaldi-data/thumbnail/([A-Za-z0-9._-]+)$')


def look_of(prefs):
    """The allowlisted look-and-feel subset of a Preferences dict."""
    vivaldi = prefs.get('vivaldi', {})
    look = {'vivaldi': {key: vivaldi[key] for key in LOOK_KEYS if key in vivaldi}}
    color = vivaldi.get('system', {}).get('desktop_theme_color')
    if color is not None:
        look['vivaldi']['system'] = {'desktop_theme_color': color}
    account = {key: value for key, value in prefs.get('account_values', {}).get('vivaldi', {}).items()
               if key not in ACCOUNT_SKIP}
    if account:
        look['account_values'] = {'vivaldi': account}
    theme = prefs.get('browser', {}).get('theme')
    if theme is not None:
        look['browser'] = {'theme': theme}
    return look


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
        elif key not in have or have[key] != value:
            found.append(here)
    return found


def restore(profile, data, force=False):
    look = load_look(data)
    stamp = stamp_of((data / SETTINGS).read_bytes())
    marker = profile / MARKER
    if not force and marker.is_file() and marker.read_text().strip() == stamp:
        return 'unchanged since the last restore - keeping local changes'
    path = profile / 'Preferences'
    profile.mkdir(parents=True, exist_ok=True)
    prefs = {}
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
        found = differences(load_look(args.data), json.loads((args.profile / 'Preferences').read_text()))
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
```

Run **P** → 10 `LookAndFeel` tests pass and `CommittedExport` errors with `FileNotFoundError … apps/vivaldi/look-and-feel/look-and-feel.json`. That is correct: there is no data yet (Task 3).

### Task 3: put the real export into the repo (host, read-only on the live profile)

1. `cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -B apps/vivaldi/look.py export`
   - Expected: `exported Vivaldi look and feel to /mnt/FILES/Projects/dotfiles/apps/vivaldi/look-and-feel`. It reads `Preferences` and copies the theme image; Vivaldi may stay open.
2. `ls -la apps/vivaldi/look-and-feel apps/vivaldi/look-and-feel/VivaldiThumbnails`
   - Expected: `look-and-feel.json` and `MCD6TDLTOR4ZPG66LNZGVS7ALB6L27FB.gif` (~5.0 MB).
3. `/usr/bin/python3 -c "import json; a=json.load(open('apps/vivaldi/look-and-feel/look-and-feel.json')); b=json.load(open('/mnt/FILES/Backups/vivaldi/look-and-feel/look-and-feel.json')); print('same-as-backup' if a==b else 'DIFFERENT')"`
   - Expected: `same-as-backup`. If it prints `DIFFERENT`, the user changed his look since the earlier backup. Report that instead of "fixing" it: the repo copy is the newer one.
4. `/usr/bin/python3 -B apps/vivaldi/look.py check`
   - Expected: `Vivaldi look and feel matches …` with exit 0.
5. `grep -ciE 'token|password|cookie|secret|kanoah|@' apps/vivaldi/look-and-feel/look-and-feel.json`
   - Expected: `0`.
6. Run **P** → `Ran 11 tests` `OK`.
7. `find apps/vivaldi -name __pycache__`
   - Expected: no output.
8. `ls -la ~/.config/vivaldi/Default/.dotfiles-look-and-feel`
   - Expected: the marker exists (step 1 wrote it), so the timer may export from this profile.
9. Only if step 3 printed `same-as-backup` (the repo now holds everything the old backup had): `rm -r /mnt/FILES/Backups/vivaldi`
   - Expected: `ls /mnt/FILES/Backups/vivaldi` → `No such file or directory`. User decision: delete the old backup once it is no longer needed. If step 3 printed `DIFFERENT`, keep it and ask.

### Task 4: bootstrap phase — RED

**Modify:** `tests/test_bootstrap.fish`.

(a) Add after `test_obs_phase_waits_for_first_obs_launch`:

```fish
function test_vivaldi_look_is_restored_by_bootstrap
    set -l root (mktemp -d -t dotfiles-vivaldi.XXXXXXXX)
    set -l out (env DOTFILES_VIVALDI_PROFILE=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only vivaldi 2>&1)
    rm -rf $root
    assert_contains 'Phase: Vivaldi look and feel' $out; or return 1
    assert_contains "apps/vivaldi/look.py restore --profile $root" $out; or return 1
    assert_contains 'systemctl --user enable --now dotfiles-vivaldi-look.timer' $out; or return 1
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'stowed vivaldi' $out
end
```

(b) In `test_stable_profile_sequences`, change the desktop line to:

```fish
    assert_contains 'Phases (desktop): packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services desktop obs vivaldi prune login loginactivate shell git projects hermes verify' $out
```

Run **B** → expect 2 failures (`test_vivaldi_look_is_restored_by_bootstrap`: `--only vivaldi` is rejected as an invalid phase; `test_stable_profile_sequences`).

### Task 5: bootstrap phase — GREEN

**Create:** `scripts/bootstrap/phases/vivaldi.fish`

```fish
# Vivaldi look and feel (theme, panels, toolbars, tabs, layouts, shortcuts) from
# apps/vivaldi/look-and-feel. Passwords, cookies, history and the Sync login are
# never touched. Applied once per export: later local tweaks survive re-runs.
function phase_vivaldi
    log_info "Phase: Vivaldi look and feel"
    set -l profile $HOME/.config/vivaldi/Default
    set -q DOTFILES_VIVALDI_PROFILE; and set profile $DOTFILES_VIVALDI_PROFILE
    if test $DOTFILES_DRY_RUN -eq 0; and pgrep -x vivaldi-bin >/dev/null
        log_warn "Vivaldi is running (it rewrites its settings on exit) - close it, then run: ./bootstrap.fish --profile desktop --only vivaldi"
        return 0
    end
    run /usr/bin/python3 -B $REPO_ROOT/apps/vivaldi/look.py restore --profile $profile; or return 1
    # Keep the repo copy current (export --auto every 15 min; see vivaldi/.config/systemd/user).
    run systemctl --user enable --now dotfiles-vivaldi-look.timer
end
```

**Create the stow package `vivaldi/`:**

`vivaldi/.local/bin/dotfiles-vivaldi-look` (mode 0755), the same wrapper pattern as `screen-themes/.local/bin/dotfiles-lock`:

```sh
#!/bin/sh
# Vivaldi look and feel: export | restore | check (see apps/vivaldi/look.py).
self=$(readlink -f -- "$0") || exit 1
repo=$(dirname -- "$(dirname -- "$(dirname -- "$(dirname -- "$self")")")")
exec /usr/bin/python3 -B "$repo/apps/vivaldi/look.py" "$@"
```

`vivaldi/.config/systemd/user/dotfiles-vivaldi-look.service`:

```ini
[Unit]
Description=Save Vivaldi's look and feel into the dotfiles repo

[Service]
Type=oneshot
ExecStart=%h/.local/bin/dotfiles-vivaldi-look export --auto
```

`vivaldi/.config/systemd/user/dotfiles-vivaldi-look.timer`:

```ini
[Unit]
Description=Save Vivaldi's look and feel into the dotfiles repo every 15 minutes

[Timer]
OnStartupSec=2min
OnUnitActiveSec=15min

[Install]
WantedBy=timers.target
```

**Modify:** `scripts/bootstrap/profiles.fish`, desktop `STOW_PACKAGES`: append `vivaldi` after `obs`:

```fish
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr yazi hermes-live wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs keymap-sheet screen-themes obs vivaldi
```

**Modify:** `bootstrap.fish` line 19: add `vivaldi` after `obs`:

```fish
for phase in packages storage applications dotfiles runtimes salesforce desktop obs vivaldi prune login shell projects hermes verify
```

**Modify:** `scripts/bootstrap/profiles.fish`, desktop `PHASES` line: insert `vivaldi` after `obs`:

```fish
            set -g PHASES packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services desktop obs vivaldi prune login loginactivate shell git projects hermes verify
```

Lint: `fish --no-execute scripts/bootstrap/phases/vivaldi.fish && fish_indent --check scripts/bootstrap/phases/vivaldi.fish` → no output, exit 0.

Stow and enable on the host (agent):
1. `cd /mnt/FILES/Projects/dotfiles && stow -n -v --target=/home/user vivaldi`
   - Expected: `LINK` lines for the wrapper and both units, and no `CONFLICT`.
2. `stow -v --target=/home/user vivaldi && systemctl --user daemon-reload && systemctl --user enable --now dotfiles-vivaldi-look.timer`
3. `systemctl --user start dotfiles-vivaldi-look.service && systemctl --user status dotfiles-vivaldi-look.service --no-pager | tail -3`
   - Expected: `exported Vivaldi look and feel to …` and `Deactivated successfully`.
4. `git -C /mnt/FILES/Projects/dotfiles status --short apps/vivaldi`
   - Expected: the same as after Task 3 (untracked until committed; no modified file if the look did not change).
5. `systemctl --user list-timers dotfiles-vivaldi-look.timer --no-pager`
   - Expected: one row with a NEXT time within 15 min.

Run **B** → all pass (count = previous + 1). Then run **G** → `GATE_EXIT=0`, `Ran 198 tests` (187 + 11), `# pass 38, fail 0`.

### Task 6: docs

**Modify:** `docs/FRESH-INSTALL-DESKTOP.md`. Insert this section directly above `## Re-running later`:

```markdown
## Vivaldi look and feel

The `vivaldi` phase applies `apps/vivaldi/look-and-feel` (theme with its background image,
panels, toolbars, tabs, layouts, shortcuts) to `~/.config/vivaldi/Default`. It works before
Vivaldi's first launch and skips while Vivaldi is open (close it, then
`./bootstrap.fish --profile desktop --only vivaldi`). Passwords, cookies, history, bookmarks
and the Vivaldi account are never copied: sign in to Vivaldi Sync yourself.

- Your current look is saved into the repo automatically (`dotfiles-vivaldi-look.timer`: 2 min
  after login, then every 15 min). It only writes when the look changed; review and commit
  `apps/vivaldi/look-and-feel` like any other change. Run it now: `dotfiles-vivaldi-look export`.
- Compare the live browser with the repo copy: `dotfiles-vivaldi-look check`.
- Re-apply the repo copy over local tweaks (Vivaldi closed): `dotfiles-vivaldi-look restore --force`.
- The first restore keeps your previous settings file as `Preferences.before-look-restore`.
```

Run **G** again → `GATE_EXIT=0`. `git diff --check` → no output.

**Checkpoint (user commit, host):**
```
git -C /mnt/FILES/Projects/dotfiles add apps/vivaldi/look.py apps/vivaldi/look-and-feel vivaldi tests/python/test_vivaldi_look.py tests/test_bootstrap.fish scripts/bootstrap/phases/vivaldi.fish bootstrap.fish scripts/bootstrap/profiles.fish docs/FRESH-INSTALL-DESKTOP.md
```
Then `git -C /mnt/FILES/Projects/dotfiles commit -m "Restore Vivaldi look and feel from the dotfiles"`.

---

## Part 2 — Fresh-install test on the `cachyos` VM

Start point: the `test-ready` save state, a fresh CachyOS with SSH and the stand-in FILES disk. Vivaldi is installed only by hand in this run, so the test covers this feature without a multi-hour full bootstrap. A full from-zero run is optional (V9).

### V1 (user, host): revert to the fresh install

1. `sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish revert test-ready`
   - Expected: lines ending in `@ test-ready` per disk; the VM stays off.

### V2 (agent, host): boot and sync the repo

1. `printf 'virsh -c qemu:///system start cachyos\n' > $TMPDIR/start.sh && echo "bash $TMPDIR/start.sh" | newgrp libvirt`
   - Expected: `Domain 'cachyos' started`.
2. Poll `ssh -o BatchMode=yes -o ConnectTimeout=3 user@192.168.122.110 true` every 5 s for up to 2 min. Expected: exit 0.
3. `ssh user@192.168.122.110 findmnt -no TARGET /mnt/FILES`
   - Expected: `/mnt/FILES`. If it is empty, stop and ask the user to mount the stand-in disk the way `test-ready` documents; don't guess the device.
4. `rsync -a --delete --exclude .hermes/ --exclude __pycache__/ /mnt/FILES/Projects/dotfiles/ user@192.168.122.110:/mnt/FILES/Projects/dotfiles/`
   - This syncs rather than clones, because Part 1 may not be pushed yet.
5. `ssh user@192.168.122.110 'test -d ~/.config/vivaldi; echo $status'`
   - Expected: `1` (no Vivaldi profile at all, which is what "fresh" means here).

### V3 (user, VM terminal): install Vivaldi, log into Hyprland

1. `sudo pacman -S --needed vivaldi vivaldi-ffmpeg-codecs`
   - Expected: `vivaldi-…` installed. This is what the bootstrap packages phase would do.
2. Log into the Hyprland session in the virt-manager console if it isn't already shown. The browser test needs a GUI session.

### V4 (user, host): checkpoint "Vivaldi installed, never opened"

1. `sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish save vivaldi-fresh`
   - Expected: `saved … @ vivaldi-fresh` per disk; the VM restarts. Log into Hyprland again in the console.

### V5 (agent): scenario A — restore before Vivaldi's first launch

The agent prepares a helper script `$TMPDIR/vm-vivaldi.sh`, run as `ssh user@192.168.122.110 bash -s < $TMPDIR/vm-vivaldi.sh <action>`:

```bash
#!/bin/bash
# Drive Vivaldi in the VM's Hyprland session: open | close | state
set -u
export HYPRLAND_INSTANCE_SIGNATURE=$(command ls -t /run/user/$(id -u)/hypr | head -1)
case "${1:-state}" in
  open)
    hyprctl dispatch 'hl.dsp.exec_cmd("vivaldi-stable")'
    for _ in $(seq 30); do pgrep -x vivaldi-bin >/dev/null && break; sleep 1; done
    sleep 8; echo "open: $(pgrep -cx vivaldi-bin) processes" ;;
  close)
    pkill -TERM -x vivaldi-bin
    for _ in $(seq 30); do pgrep -x vivaldi-bin >/dev/null || break; sleep 1; done
    pgrep -x vivaldi-bin >/dev/null && echo "close: STILL RUNNING" || echo "close: closed" ;;
  state)
    pgrep -x vivaldi-bin >/dev/null && echo running || echo closed ;;
esac
```

`ssh … bash -s` with arguments: use `ssh user@192.168.122.110 bash -s -- open < $TMPDIR/vm-vivaldi.sh`.

1. `ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and fish bootstrap.fish --profile desktop --only stow --only vivaldi < /dev/null'`
   - Expected: `stowed vivaldi`, `Phase: Vivaldi look and feel`, `Vivaldi look and feel: restored`, `Bootstrap complete.` The stow phase links every desktop package into the disposable VM, which is what a real bootstrap does; the `vivaldi` phase needs its own timer unit linked.
   - If preflight prompts for sudo, stop and hand this exact command to the user to type in the VM terminal.
2. `ssh user@192.168.122.110 'ls -la ~/.config/vivaldi/Default/Preferences ~/.config/vivaldi/Default/VivaldiThumbnails/'`
   - Expected: `Preferences` plus `MCD6TDLTOR4ZPG66LNZGVS7ALB6L27FB.gif`.
3. `ssh user@192.168.122.110 bash -s -- open < $TMPDIR/vm-vivaldi.sh`
   - Then `virsh -c qemu:///system screenshot cachyos $TMPDIR/vm-vivaldi-A.png` (via `newgrp libvirt` like V2) and load it.
   - Also screenshot the host Vivaldi for comparison, read-only: `hyprctl clients -j` → the `vivaldi-stable` window's `at`/`size` → `grim -g "x,y wxh" $TMPDIR/host-vivaldi.png`.
   - Expected: same theme colours, the Pokemon-room background on the start page, tab bar on the same side at the same width, same panel icons and toolbar layout.
   - A first-run welcome page in the VM is acceptable. The **theme and layout around it** are what must match.
4. `ssh user@192.168.122.110 bash -s -- close < $TMPDIR/vm-vivaldi.sh` → `close: closed`.
5. `ssh user@192.168.122.110 'python3 -B /mnt/FILES/Projects/dotfiles/apps/vivaldi/look.py check'`
   - Expected: `Vivaldi look and feel matches …`, exit 0.
   - **This is the key proof:** Vivaldi's first run kept the pre-seeded settings and wrote them back on exit.
   - **If it prints `differs:` lines, go to Decision D1.**
6. Open again (step 3 command), take a screenshot (`vm-vivaldi-A2.png`) → still identical. Then close.
7. `ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and fish bootstrap.fish --profile desktop --only vivaldi < /dev/null'`
   - Expected: `unchanged since the last restore - keeping local changes`, which proves the rerun is idempotent.
8. Auto-export guard: `ssh user@192.168.122.110 'systemctl --user is-enabled dotfiles-vivaldi-look.timer; systemctl --user start dotfiles-vivaldi-look.service; cd /mnt/FILES/Projects/dotfiles; and git status --short apps/vivaldi'`
   - Expected: `enabled`, then no output from `git status` (the VM's look equals the repo copy, so nothing is rewritten).
9. Privacy check: `ssh user@192.168.122.110 "grep -lE 'refresh_token|kanoah' ~/.config/vivaldi/Default/Preferences; echo \$status"`
   - Expected: `1` (no account data came across; the browser was never signed in).

### V6 (user, host): back to "installed, never opened"

1. `sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish revert vivaldi-fresh`, then the agent starts the VM (V2 step 1–2), and the user logs into Hyprland.

### V7 (agent): scenario B — existing profile, plus the running guard

1. `open` (helper). Then run the phase **while Vivaldi is open**:
   - `ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and fish bootstrap.fish --profile desktop --only vivaldi < /dev/null'`
   - Expected: `warn Vivaldi is running … close it, then run: …`, and `~/.config/vivaldi/Default/.dotfiles-look-and-feel` does **not** exist.
2. `close` → `close: closed`. Run the phase again → `Vivaldi look and feel: restored`.
   - `ssh user@192.168.122.110 'ls ~/.config/vivaldi/Default/Preferences.before-look-restore'` → the file exists.
3. `open`, screenshot `vm-vivaldi-B.png` → matches the host like A. Then `close`, and `look.py check` → exit 0.

### V8: decision D1 (only if V5 step 5 failed)

If Vivaldi's first run discarded pre-seeded settings, use the OBS approach instead: no restore before the first launch.

1. **Test first.** In `tests/python/test_vivaldi_look.py`, replace `test_restore_seeds_a_profile_vivaldi_has_never_opened` with:

```python
    def test_restore_waits_for_vivaldis_first_launch(self):
        self.module.export(self.profile, self.data)
        fresh = self.dir / 'fresh/Default'
        self.assertEqual(self.module.restore(fresh, self.data), 'no profile yet')
        self.assertFalse(fresh.exists())
```

2. In `restore()`, directly after `path = profile / 'Preferences'`, add:

```python
    if not path.is_file():
        return 'no profile yet'
```

3. In `phase_vivaldi`, before the `pgrep` check, add:

```fish
    if not test -f $profile/Preferences
        log_skip "Vivaldi has no profile yet - open and close it once, then run: ./bootstrap.fish --profile desktop --only vivaldi"
        return 0
    end
```

   Also add `touch $root/Preferences` before the bootstrap call in `test_vivaldi_look_is_restored_by_bootstrap`, plus a test that `--only vivaldi` with an empty root contains `open and close it once`.

4. Update the docs sentence "It works before Vivaldi's first launch" to "Open and close Vivaldi once first".
5. Rerun **P**, **B** and **G**, then repeat V4 → V5, with step 1 run after one `open`/`close`.

### V9 (optional, user + agent): full from-zero acceptance

Only after the Part 1 commit is pushed (`git rev-parse HEAD origin/main` equal on the host):
1. Revert `test-ready`.
2. Clone from GitHub in the VM and run `./bootstrap.sh` (the user's run; long, and sudo prompts recur).
3. Re-login, then repeat V5 steps 3–5.

This proves the packages phase installs Vivaldi before the `vivaldi` phase, and that the public repo carries the export.

### V10 (user, host, optional cleanup)

`sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish delete vivaldi-fresh` (VM shut off first). Keep `test-ready`.

---

## Risks, tradeoffs, open questions

- **Public repo:** the export (themes, panel layout, Vivaldi's built-in web panels) and a 5 MB GIF become public and permanent in git history. The secret scan is enforced by a test (`CommittedExport`) on every gate run.
- **Pre-seeding a never-opened profile** relies on Chromium keeping an existing `Preferences` on first run. V5 step 5 proves or disproves this. D1 is the fully specified fallback.
- **Protected prefs:** Chromium signs some prefs in `Secure Preferences`. None of the allowlisted keys are known to be protected; if one were, Vivaldi would silently reset it. `look.py check` after a real launch (V5.5, V7.3) catches that.
- **Overwriting tweaks:** restore applies an export only once (marker = SHA-256 of `look-and-feel.json`). Re-running the bootstrap on the host after changing the theme keeps the change. A newer `export` or `--force` re-applies.
- **Vivaldi updates** may rename pref keys; then `check` shows `differs:` and a new `export` is needed.
- **Automatic export dirties the repo:** whenever you change the look, `apps/vivaldi/look-and-feel` shows up in `git status` until you commit it. That is intended: nothing is committed or pushed for you.
- **Pinned tabs:** not included (user decision). They hold private work URLs and would need session-file surgery.
- **Q3 (repo hygiene, not part of this plan):** commit `fd1390d` tracked 8 `__pycache__/*.pyc` files, including inside the stowed `obs/.local/bin/__pycache__/`. Fix: `git rm --cached` those paths and add `__pycache__/` to `.gitignore`. This needs your OK as a separate change.
