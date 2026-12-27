#!/usr/bin/python3
"""Selection catalog for the existing fish bootstrap; commands here are read-only."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# Where the setup runs decides the profile; a test VM is a desktop plus guest tools.
MACHINES = {'pc': 'desktop', 'vm': 'desktop', 'wsl': 'wsl', 'windows': 'windows'}


def _virt():
    try:
        return subprocess.run(['systemd-detect-virt', '--vm'], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ''


def with_local_bin(path, home):
    """Installers (herdr, oh-my-posh) drop binaries in ~/.local/bin, which a fresh
    shell may not have on PATH yet; the wizard's checks must still find them."""
    local = str(Path(home) / '.local/bin')
    parts = [p for p in path.split(':') if p]
    return ':'.join(parts if local in parts else [local] + parts)


def _output(argv):
    try:
        return subprocess.run(list(argv), capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ''


def drive_report(row, *, by_label=Path('/dev/disk/by-label'), run=_output,
                 writable=lambda path: os.access(path, os.W_OK)):
    """(state, sentence) for the FILES drive declared in scripts/apps-drive.conf.
    Read-only: lsblk/findmnt need no root. States: absent, wrong-fs, unmounted,
    elsewhere, readonly, ok."""
    source, mount, fstype, _, apps = row.split('|')[:5]
    label = source.split('=', 1)[1]
    device = Path(by_label) / label
    if not device.exists():
        return 'absent', f'No {label} drive: apps and projects go to your home folder.'
    found = run(('lsblk', '-no', 'FSTYPE', str(device))).splitlines()
    found = found[0].strip() if found else ''
    if found != fstype:
        return 'wrong-fs', f'{label} drive is {found or "unformatted"}, expected {fstype}: it will NOT be used.'
    targets = [line.strip() for line in run(('findmnt', '-no', 'TARGET', '-S', source)).splitlines() if line.strip()]
    if mount not in targets:
        if targets:
            return 'elsewhere', f'{label} drive is mounted at {", ".join(targets)}, not {mount}: unmount it first.'
        return 'unmounted', f'{label} drive found ({fstype}), not mounted yet: the setup mounts it at {mount}.'
    if not writable(mount):
        return 'readonly', f'{label} drive at {mount} is read-only: apps and projects can\'t be installed there.'
    missing = [name for name in ('Projects', apps, 'Backups') if not Path(mount, name).is_dir()]
    note = f'; {", ".join(missing)} will be created by the setup' if missing else ''
    return 'ok', f'{label} drive OK: {fstype} at {mount}, writable{note}.'


def drive_report_for(repo):
    rows = read_rows(Path(repo) / 'scripts/apps-drive.conf')
    return drive_report(rows[0]) if rows else ('absent', 'No data drive declared.')


def detect_machine(version_file=Path('/proc/version'), *, virt=_virt):
    try:
        text = Path(version_file).read_text()
    except OSError:
        text = ''
    if 'microsoft' in text.lower():
        return 'wsl'
    if re.match(r'(MSYS|MINGW64|UCRT64|CYGWIN)_NT', text, re.I):
        return 'windows'   # before virt(): MSYS2 has no systemd-detect-virt
    return 'vm' if virt() not in ('', 'none') else 'pc'


def read_rows(path):
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith('#')]


def backend_inputs(repo, profile):
    if profile not in registry.PROFILES:
        raise ValueError('unknown profile: ' + profile)
    result = subprocess.run(['fish', str(repo / 'bootstrap.fish'), '--profile', profile,
                             '--print-catalog-inputs'], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def catalog(repo, profile):
    repo = Path(repo)
    backend = backend_inputs(repo, profile)
    result = []

    def add(identifier, phase, source='', row='', *, required=False, default=True, requires=()):
        if any(ord(c) < 32 for c in identifier + row):
            raise ValueError('control character in catalog input')
        existing = next((item for item in result if item['id'] == identifier), None)
        if existing:
            if existing['source_row'] != row:
                raise ValueError('conflicting duplicate catalog ID: ' + identifier)
            return  # Shared/profile manifests may declare the same dependency.
        result.append(dict(id=identifier, label=identifier.split(':', 1)[-1], kind=identifier.split(':')[0],
                           profile=profile, default=default, required=required, requires=list(requires),
                           phase=phase, source=source, source_row=row))

    for kind, prefix, phase in [('packages', 'package:pacman:', 'packages'),
                                 ('winget-dev', 'package:winget:', 'winget'),
                                 ('aur', 'package:aur:', 'aur'),
                                 ('flatpak', 'app:flatpak:', 'flatpak'),
                                 ('appimages', 'app:appimage:', 'appimage'),
                                 ('npm-globals', 'tool:npm:', 'npm'),
                                 ('sf-plugins', 'tool:sf:', 'sfplugins')]:
        for name in (kind + '.txt', kind + '-' + profile + '.txt'):
            if phase not in backend['phases']:
                continue
            for row in read_rows(repo / 'scripts' / name):
                key = row.split('|')[0]
                if kind == 'appimages' and len(row.split('|')) < 3:
                    raise ValueError('malformed AppImage row: scripts/' + name + ': ' + row)
                add(prefix + key, phase, 'scripts/' + name, row,
                    required=(kind in ('packages', 'winget-dev')))
    for entry in backend['configs']:
        add('config:' + entry, 'stow', 'scripts/bootstrap/profiles.fish', entry)
    if 'projects' in backend['phases']:
        add('feature:projects', 'projects')
        for row in read_rows(repo / 'scripts/projects.txt'):
            if len(row.split('|')) < 4:
                raise ValueError('malformed project row: ' + row)
            add('project:' + row.split('|')[0], 'projects', 'scripts/projects.txt', row,
                requires=('feature:projects',))
    if 'repos' in backend['phases']:
        add('feature:repos', 'repos')
    if profile == 'desktop':
        add('feature:cleanup', 'prune')
        for row in read_rows(repo / 'scripts/remove-desktop.txt'):
            add('remove:' + row, 'prune', 'scripts/remove-desktop.txt', row, requires=('feature:cleanup',))
        for feature in ('loginactivate', 'vmguest'):
            add('feature:' + feature, feature, default=False)
    if 'hermes' in backend['phases']:
        add('feature:hermes', 'hermes', default=False)
    # Only proven independent application packages are optional here. Shared
    # desktop/service dependencies stay required until their phase is split.
    optional_native = {'vivaldi', 'vivaldi-ffmpeg-codecs', 'vlc', 'vlc-plugins-all'}
    owners = {
        'package:pacman:vivaldi-ffmpeg-codecs': ('package:pacman:vivaldi',),
        'package:pacman:vlc-plugins-all': ('package:pacman:vlc',),
        'config:apps/vivaldi': ('package:pacman:vivaldi',),
        'config:apps/obs': ('app:flatpak:com.obsproject.Studio',),
        'config:apps/bruno': ('app:appimage:Bruno',),
        'app:flatpak:com.obsproject.Studio.Plugin.OBSVkCapture': ('app:flatpak:com.obsproject.Studio',),
        'feature:loginactivate': ('config:desktop/screen-themes',),
    }
    for item in result:
        if item['id'] in {'package:pacman:' + name for name in optional_native}:
            item['required'] = False
        dependencies = owners.get(item['id'], ())
        if item['id'].startswith(('tool:npm:', 'tool:sf:')):
            dependencies += ('config:shell/mise',)
        item['requires'].extend(dependencies)
    ids_here = {item['id'] for item in result}
    for item in result:
        # Only what this profile has: on windows mise is a winget row, there is no config:shell/mise.
        item['requires'] = [r for r in item['requires'] if r in ids_here]
    ids = [item['id'] for item in result]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate catalog IDs; check source manifests')
    return sorted(result, key=lambda item: item['id'])


def resolve(items, choices):
    by_id = {item['id']: item for item in items}
    unknown = set(choices) - set(by_id)
    if unknown:
        raise ValueError('unknown selection: ' + ', '.join(sorted(unknown)))
    for identifier, selected in choices.items():
        if not isinstance(selected, bool):
            raise ValueError('selection values must be booleans')
        if not selected and by_id[identifier]['required']:
            raise ValueError('required: ' + identifier)
    # Validate the entire graph first; order must never affect closure or termination.
    visiting, visited = set(), set()

    def validate(identifier):
        if identifier in visiting:
            raise ValueError('dependency cycle: ' + identifier)
        if identifier in visited:
            return
        visiting.add(identifier)
        for dependency in by_id[identifier]['requires']:
            if dependency not in by_id:
                raise ValueError('unknown dependency: ' + dependency)
            validate(dependency)
        visiting.remove(identifier)
        visited.add(identifier)

    for identifier in by_id:
        validate(identifier)
    blocked = {identifier for identifier, enabled in choices.items() if not enabled}
    while True:
        expanded = blocked | {item['id'] for item in items if blocked.intersection(item['requires'])}
        if expanded == blocked:
            break
        blocked = expanded
    for identifier in blocked:
        if by_id[identifier]['required']:
            raise ValueError('required dependency disabled: ' + identifier)
    selected = {item['id'] for item in items
                if choices.get(item['id'], item['default']) and item['id'] not in blocked}
    pending = list(selected)
    while pending:
        for dependency in by_id[pending.pop()]['requires']:
            if dependency not in selected:
                selected.add(dependency)
                pending.append(dependency)
    return {'schema': 1, 'selected': sorted(selected)}


def export_selection(repo, profile, path):
    payload = json.loads(Path(path).read_text())
    if payload.get('schema') != 1 or payload.get('repo') != str(Path(repo).resolve()) or payload.get('profile') != profile:
        raise ValueError('selection schema, repository or profile mismatch')
    items = catalog(repo, profile)
    ids = payload.get('selected')
    if not isinstance(ids, list) or any(not isinstance(x, str) for x in ids):
        raise ValueError('invalid selected item list')
    valid = {item['id'] for item in items}
    if set(ids) - valid:
        raise ValueError('unknown selection IDs')
    checked = resolve(items, {identifier: identifier in ids for identifier in valid})
    if checked['selected'] != sorted(set(ids)):
        raise ValueError('selection is missing dependencies')
    confirmed = payload.get('cleanup_confirmed', False)
    if not isinstance(confirmed, bool):
        raise ValueError('cleanup confirmation must be a boolean')
    output = []
    for item in items:
        if item['id'] not in ids:
            continue
        if item['kind'] == 'remove' and not confirmed:
            continue
        output.append('ID\t' + item['id'])
        if item['kind'] == 'config':
            output.append('STOW\t' + item['source_row'])
        if item['source'].startswith('scripts/') and item['source_row']:
            kind = item['source'].split('/')[-1].removesuffix('.txt')
            if kind.endswith('-' + profile) and item['kind'] != 'remove':
                kind = kind[:-(len(profile) + 1)]
            output.append(kind + '\t' + item['source_row'])
    return '\n'.join(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('catalog', 'resolve', 'export', 'status', 'reset', 'wizard', 'resume', 'undo',
                                            'diff', 'generations', 'sync'))
    parser.add_argument('step', nargs='?', help='undo: the step to undo (omit to list)')
    parser.add_argument('--confirm-reset', action='store_true', help='explicitly delete progress only, never installed files')
    parser.add_argument('--profile', choices=registry.PROFILES)
    parser.add_argument('--machine', choices=tuple(MACHINES))
    parser.add_argument('--selection', type=Path)
    args = parser.parse_args(argv)
    if args.machine is None:
        detected = detect_machine()
        # An explicit --profile that contradicts detection wins (e.g. preview wsl on a PC).
        args.machine = detected if args.profile in (None, MACHINES[detected]) else (
            args.profile if args.profile in ('wsl', 'windows') else 'pc')
    if args.profile is None:
        args.profile = MACHINES[args.machine]
    try:
        if args.command in ('wizard', 'resume'):
            if not sys.stdin.isatty() or not sys.stdout.isatty():
                parser.error('interactive setup requires a terminal; use bootstrap.fish for noninteractive automation')
            os.environ['PATH'] = with_local_bin(os.environ.get('PATH', ''), Path.home())
            from setup_entry import interactive_setup
            return interactive_setup(ROOT, args.profile, resume=args.command == 'resume', machine=args.machine)
        if args.command == 'sync':
            os.environ['PATH'] = with_local_bin(os.environ.get('PATH', ''), Path.home())
            import sync
            return sync.run(ROOT)
        if args.command in ('diff', 'generations'):
            from generations import Generations
            from setup_state import Journal
            journal = Journal()
            gens = Generations(journal.root, ROOT)
            if args.command == 'generations':
                lines = gens.listing()
                print('\n'.join(lines) if lines else 'No generations yet.')
                return 0
            saved = journal.load(ROOT)
            if saved is None:
                print('No saved setup: run ./bootstrap.sh first.')
                return 1
            lines, drift = gens.diff(saved)
            print('\n'.join(lines))
            return 0
        if args.command == 'undo':
            import undo
            from setup_state import Journal
            journal = Journal()
            with journal.locked():
                saved = journal.load(ROOT)
                store = undo.Store(journal.root / 'undo')
                if args.step is None:
                    steps = sorted(p.name for p in store.root.iterdir()) if store.root.is_dir() else []
                    steps = [s for s in steps if store.available(s)]
                    print('Steps you can undo: ' + (', '.join(steps) if steps else 'none'))
                    print('Usage: ./bootstrap.sh --undo STEP')
                    return 0
                if saved is None:
                    print('No saved setup.')
                    return 1
                return 0 if undo.undo_step(journal, saved, args.step) else 1
        if args.command in ('status', 'reset'):
            from setup_state import Journal
            journal = Journal()
            if args.command == 'status':
                saved = journal.load(ROOT)
                if saved is None:
                    print('No saved setup.')
                else:
                    print(json.dumps(saved, indent=2, sort_keys=True))
                return 0
            if not args.confirm_reset:
                parser.error('reset requires --confirm-reset; installed files are never removed')
            with journal.locked():
                journal.reset(confirmed=True)
            print('Setup progress reset; installed files were not changed.')
            return 0
        if args.command == 'export':
            if args.selection is None:
                parser.error('export requires --selection')
            print(export_selection(ROOT, args.profile, args.selection))
            return 0
        items = catalog(ROOT, args.profile)
        if args.command == 'catalog':
            output = items
        else:
            if args.selection is None:
                parser.error('resolve requires --selection')
            output = resolve(items, json.loads(args.selection.read_text()))
            output.update(repo=str(ROOT), profile=args.profile)
        print(json.dumps(output, indent=2))
        return 0
    except KeyboardInterrupt:
        print('\nInterrupted. Progress saved; pick up where you left off with ./bootstrap.sh --resume',
              file=sys.stderr)
        return 130
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
