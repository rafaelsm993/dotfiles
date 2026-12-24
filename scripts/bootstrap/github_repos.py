#!/usr/bin/python3
"""Your GitHub repositories, for anyone running these dotfiles.

1. If GitHub CLI isn't signed in, explain why and offer the browser sign-in
   (`gh auth login --web`, which also creates/uploads an SSH key for git push),
   or Skip.
2. List the signed-in user's own repos (private included) that the public
   scripts/projects.txt doesn't already clone, and let them pick.
3. Clone the picks with `gh repo clone`; remember them (on the FILES drive when
   mounted) so the next machine starts with the same repos selected.

Nothing about the user's private repos is stored in this public repository.
Exit codes: 0 done or skipped, 1 failure (retry), 130 closed without deciding.
"""
import argparse
import curses
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import setup_ui  # noqa: E402  (palette, vim menu keys)

EXPLANATION = (
    'Your GitHub repositories: to download your repos (including private ones), sign in to GitHub. '
    'This uses GitHub\'s own login: a one-time code is shown, the browser opens, you approve. '
    'This setup never sees your password. GitHub CLI then offers to create and upload an SSH key '
    'for this machine, so git push works too.'
)
OPTIONS = [('signin', 'Sign in with GitHub in the browser (recommended)'),
           ('skip', 'Skip: clone nothing now (later: ./bootstrap.sh --resume)')]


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


def run(*, root, known, state, remember, gh=_run, menu=curses_menu, picker=curses_picker, key=KEY):
    root, remember = Path(root), Path(remember)
    if gh(['gh', 'auth', 'status', '--hostname', 'github.com'], capture_output=True).returncode != 0:
        choice = menu(EXPLANATION, OPTIONS)
        if choice == 'skip':
            _decide(state, [], skipped=True)
            print('Skipped your GitHub repositories. Later: ./bootstrap.sh --resume')
            return 0
        if choice != 'signin':
            return 130
        # --skip-ssh-key: gh would otherwise make ~/.ssh/id_ed25519, which ~/.ssh/config
        # never uses (it pins id_ed25519_github), so every clone failed.
        gh(['gh', 'auth', 'login', '--hostname', 'github.com', '--git-protocol', 'ssh', '--skip-ssh-key', '--web'])
        if gh(['gh', 'auth', 'status', '--hostname', 'github.com'], capture_output=True).returncode != 0:
            print('GitHub sign-in did not finish. Choose Retry to try again, or Skip next time.')
            return 1
    if not Path(key).is_file():
        # Clones go over SSH with this key: stop now, not after picking and failing every clone.
        print(f'No GitHub SSH key at {key}: nothing cloned.\n'
              'Import yours (any file name, e.g. from a USB stick): ./bootstrap.fish --only git\n'
              'Then choose Retry here, or run ./bootstrap.sh --resume.')
        return 1
    listing = gh(['gh', 'repo', 'list', '--limit', '1000', '--json',
                  'nameWithOwner,name,isPrivate,description'], capture_output=True)
    if listing.returncode != 0:
        print('Could not list your repositories (network?). Choose Retry.')
        return 1
    skip = known_repos(known)
    rows = [dict(r, label=row_label(r)) for r in sorted(json.loads(listing.stdout or '[]'),
                                                        key=lambda r: r['nameWithOwner'].lower())
            if r['nameWithOwner'] not in skip]
    remembered = set(remember.read_text().split()) if remember.is_file() else set()
    chosen = picker(rows, remembered)
    if chosen is None:
        print('Closed without choosing; nothing cloned. Resume asks again.')
        return 130
    by_name = {r['nameWithOwner']: r for r in rows}
    root.mkdir(parents=True, exist_ok=True)
    cloned, failed = [], []
    for name in chosen:
        folder = root / by_name[name]['name']
        if (folder / '.git').is_dir():
            print(f'skip {name}: already at {folder}')
        elif gh(['gh', 'repo', 'clone', name, str(folder)]).returncode != 0:
            failed.append(name)
            continue
        cloned.append(folder)
    remember.parent.mkdir(parents=True, exist_ok=True)
    remember.write_text(''.join(name + '\n' for name in chosen))
    if failed:
        print('Clone failed: ' + ', '.join(failed) + '. Choose Retry.')
        return 1
    _decide(state, cloned)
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
