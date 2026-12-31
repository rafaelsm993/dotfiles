#!/usr/bin/python3
"""Your GitHub repositories, over your SSH key (no tokens, no passwords).

1. Check that GitHub accepts ~/.ssh/id_ed25519_github (`ssh -T git@github.com`).
2. Clone the repos you picked on your last machine (remembered on the FILES
   drive) with `git clone git@github.com:...`. No sign-in.
3. Menu: Done, add more by name (owner/repo, or just repo for your own), or list
   them all to pick from. Only the list needs GitHub CLI's browser sign-in,
   because GitHub doesn't list private repos over SSH.

Nothing about the user's private repos is stored in this public repository.
Exit codes: 0 done or skipped, 1 failure (retry), 130 closed without deciding.
"""
import argparse
import curses
import json
import os
import re
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import setup_ui  # noqa: E402  (palette, vim menu keys)

SIGNIN = ('To list all your repositories (private ones too), GitHub CLI signs in once in the browser: '
          'a one-time code is shown, you approve it on github.com. Cloning still uses your SSH key.')
NAME = re.compile(r'[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)?')
GREETING = re.compile(r'Hi ([A-Za-z0-9-]+)!')


def _run(argv, **kwargs):
    return subprocess.run(list(argv), text=True, **kwargs)


def decision_path(state):
    return Path(state) / 'github-repos.json'


def decided(state):
    return decision_path(state).is_file()


def verified(state, probe):
    try:
        data = json.loads(decision_path(state).read_text())
    except (OSError, ValueError):
        return False
    return all(probe(folder) for folder in data.get('cloned', []))


def _decide(state, cloned, skipped=False):
    path = decision_path(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'skipped': skipped, 'cloned': [str(p) for p in cloned]}) + '\n')


def known_repos(projects_txt):
    rows = [line.strip() for line in Path(projects_txt).read_text().splitlines()
            if line.strip() and not line.lstrip().startswith('#')]
    return {row.split('|')[1] for row in rows if len(row.split('|')) > 1}


def row_label(repo):
    text = repo['nameWithOwner'] + ('  (private)' if repo.get('isPrivate') else '')
    return text + ('  - ' + repo['description'] if repo.get('description') else '')


class PickerModel:
    """Filled background = selected. j/k g/G move, Space toggles, Enter/l clone, q/Esc/h close."""

    def __init__(self, rows, preselected):
        self.rows, self.cursor = rows, 0
        self.selected = {r['nameWithOwner'] for r in rows if r['nameWithOwner'] in preselected}

    def chosen(self):
        return [r['nameWithOwner'] for r in self.rows if r['nameWithOwner'] in self.selected]

    def key(self, key):
        if key == 'SPACE' and self.rows:
            name = self.rows[self.cursor]['nameWithOwner']
            self.selected ^= {name}
            return None
        cursor, choice = setup_ui.menu_key(key, self.cursor, max(1, len(self.rows)))
        self.cursor = cursor
        if choice == 'save':
            return 'cancel'
        if choice is not None:
            return self.chosen()
        return None


def _picker_screen(screen, model):
    setup_ui.apply_palette(screen, setup_ui.load_palette())
    screen.keypad(True)
    names = {curses.KEY_DOWN: 'DOWN', curses.KEY_UP: 'UP', curses.KEY_ENTER: 'ENTER',
             '\n': 'ENTER', '\r': 'ENTER', '\x1b': 'ESC', ' ': 'SPACE'}
    header = 'Pick the repositories to clone (selected = filled). Already cloned ones are kept as they are.'
    footer = 'j/k move | g/G top/bottom | Space select | Enter clone selected | q close without deciding'
    while True:
        height, width = screen.getmaxyx()
        screen.erase()
        budget = max(1, height - 3)
        offset = max(0, model.cursor - budget + 1)
        for y, text, attr in [(0, header, setup_ui.THEME['header'])] + [
                (y, row['label'], (setup_ui.THEME['selected'] if row['nameWithOwner'] in model.selected
                                   else setup_ui.THEME['normal']) | (curses.A_BOLD | curses.A_UNDERLINE
                                                                     if i == model.cursor else 0))
                for y, (i, row) in enumerate(list(enumerate(model.rows))[offset:offset + budget], 2)] + [
                (height - 1, footer, setup_ui.THEME['footer'])]:
            try:
                screen.addnstr(y, 0, text.ljust(max(1, width - 1)), max(1, width - 1), attr)
            except curses.error:
                pass
        screen.refresh()
        pressed = screen.get_wch()
        result = model.key(names.get(pressed, pressed))
        if result is not None:
            return result


def curses_picker(rows, preselected):
    if not rows:
        print('No other repositories on your GitHub account.')
        return []
    try:
        result = curses.wrapper(_picker_screen, PickerModel(rows, preselected))
    except (KeyboardInterrupt, curses.error):
        return None
    return None if result == 'cancel' else result


def curses_menu(text, options):
    try:
        return curses.wrapper(setup_ui._action_menu, text, options)
    except (KeyboardInterrupt, curses.error):
        return 'save'


KEY = Path.home() / '.ssh/id_ed25519_github'


def github_user(cmd):
    """Your GitHub user name when GitHub accepts the SSH key, else None."""
    result = cmd(['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', 'git@github.com'],
                 capture_output=True)
    found = GREETING.search((result.stdout or '') + (result.stderr or ''))
    return found.group(1) if found else None


def _clone(cmd, root, name):
    folder = root / name.split('/')[1]
    if (folder / '.git').is_dir():
        print(f'  ok {name} already at {folder}')
    else:
        print(f'==> cloning {name}')
        if cmd(['git', 'clone', f'git@github.com:{name}.git', str(folder)]).returncode != 0:
            return None
    # A lockfile pins the dependencies (tramontina-sf: Jest, mocks' runtime, lint): install them exactly,
    # once. node_modules present = done, also when it is a worktree link to the main clone.
    if (folder / 'package-lock.json').is_file() and not (folder / 'node_modules').exists():
        print(f'==> npm ci in {folder}')
        if cmd(['npm', 'ci'], cwd=str(folder)).returncode != 0:
            print(f'  npm ci failed in {folder}: run it there by hand, then ./bootstrap.sh --resume')
            return None
    return folder


def _signed_in(cmd, menu):
    if cmd(['gh', 'auth', 'status', '--hostname', 'github.com'], capture_output=True).returncode == 0:
        return True
    if menu(SIGNIN, [('signin', 'Sign in with GitHub in the browser'), ('back', 'Back')]) != 'signin':
        return False
    # --skip-ssh-key: gh would otherwise make ~/.ssh/id_ed25519, which ~/.ssh/config never uses.
    cmd(['gh', 'auth', 'login', '--hostname', 'github.com', '--git-protocol', 'ssh', '--skip-ssh-key', '--web'])
    if cmd(['gh', 'auth', 'status', '--hostname', 'github.com'], capture_output=True).returncode != 0:
        print('GitHub sign-in did not finish; back to the menu.')
        return False
    return True


def _listed(cmd, known):
    listing = cmd(['gh', 'repo', 'list', '--limit', '1000', '--json',
                   'nameWithOwner,name,isPrivate,description'], capture_output=True)
    if listing.returncode != 0:
        print('Could not list your repositories (network?).')
        return None
    skip = known_repos(known)
    return [dict(r, label=row_label(r)) for r in sorted(json.loads(listing.stdout or '[]'),
                                                         key=lambda r: r['nameWithOwner'].lower())
            if r['nameWithOwner'] not in skip]


def run(*, root, known, state, remember, cmd=_run, menu=curses_menu, picker=curses_picker, key=KEY, ask=input):
    root, remember = Path(root), Path(remember)
    if not Path(key).is_file():
        print(f'No GitHub SSH key at {key}: nothing cloned.\n'
              'Add or create it with: ./bootstrap.fish --only git\n'
              'Then choose Retry here, or run ./bootstrap.sh --resume.')
        return 1
    user = github_user(cmd)
    if user is None:
        print(f'GitHub does not accept {key} yet (or no network).\n'
              f'Add {key}.pub at https://github.com/settings/ssh/new, then choose Retry.')
        return 1
    picks = remember.read_text().split() if remember.is_file() else []
    root.mkdir(parents=True, exist_ok=True)
    cloned, failed = [], []
    for name in picks:
        folder = _clone(cmd, root, name)
        (cloned.append(folder) if folder else failed.append(name))

    def save():
        remember.parent.mkdir(parents=True, exist_ok=True)
        remember.write_text(''.join(name + '\n' for name in picks))

    while True:
        ready = f'{len(cloned)} ready in {root}.' if cloned else 'None cloned yet.'
        done = 'Done' if picks else 'Skip: none now (later: ./bootstrap.sh --resume)'
        choice = menu(f'Your GitHub repositories, over your SSH key as {user}. {ready}',
                      [('done', done), ('type', 'Add repos by name (no sign-in)'),
                       ('list', 'List all my repos to pick from (signs in to GitHub CLI once)')])
        if choice == 'done':
            break
        new = []
        if choice == 'type':
            print(f'Type a repo name (yours, {user}) or owner/repo; empty line when done.')
            while (line := ask('  repo: ').strip()):
                if not NAME.fullmatch(line):
                    print(f'  not a repo name: {line}')
                    continue
                new.append(line if '/' in line else f'{user}/{line}')
        elif choice == 'list':
            rows = _listed(cmd, known) if _signed_in(cmd, menu) else None
            if rows is not None:
                new = picker(rows, set(picks)) or []
        else:
            save()
            print('Closed; resume asks again.')
            return 130
        for name in new:
            if name in picks:
                continue
            folder = _clone(cmd, root, name)
            if folder:
                picks.append(name)
                cloned.append(folder)
            else:
                print(f'  could not clone {name}: check the name, and that your key can read it')
    save()
    if failed:
        print('Clone failed: ' + ', '.join(failed) + '. Choose Retry.')
        return 1
    _decide(state, cloned, skipped=not picks)
    print(f'{len(cloned)} repositories ready in {root}.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', required=True, type=Path, help='where to clone (FILES/Projects or ~/Projects)')
    parser.add_argument('--known', required=True, type=Path, help='scripts/projects.txt (already cloned by default)')
    parser.add_argument('--remember', type=Path, help='where the picks are kept (the FILES drive survives a reinstall)')
    args = parser.parse_args(argv)
    state = Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'dotfiles/bootstrap'
    remember = args.remember or state / 'repos.txt'
    try:
        return run(root=args.root, known=args.known, state=state, remember=remember)
    except KeyboardInterrupt:
        print('\nInterrupted; nothing decided. Resume asks again.')
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
