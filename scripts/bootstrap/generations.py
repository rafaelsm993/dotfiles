"""Generations: a record of each successful setup run, and drift against the newest one.

A generation stores the dotfiles commit (and whether the checkout was dirty),
the profile and selection, what that selection declares (pacman/AUR packages,
flatpaks, AppImages, stowed configs), the installed versions of the declared
packages and apps, the explicitly installed pacman packages and all flatpak apps
at that moment (the baseline for "installed by hand since"), and each step's
snapper snapshot pair. Arch is rolling: versions are recorded for diagnosis,
never pinned or reinstalled.

Store: <state>/generations/<n>.json (folder 0700, files 0600).
"""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess

KINDS = (('package:pacman:', 'pacman'), ('package:aur:', 'aur'), ('app:flatpak:', 'flatpak'),
         ('app:appimage:', 'appimage'), ('config:', 'stow'))
SHOW = 15


def _capture(argv):
    try:
        done = subprocess.run(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ''
    return done.returncode, done.stdout


def declared(selection):
    found = {kind: [] for _, kind in KINDS}
    for ident in selection:
        for prefix, kind in KINDS:
            if ident.startswith(prefix):
                found[kind].append(ident.removeprefix(prefix))
    return {kind: sorted(names) for kind, names in found.items()}


class Generations:
    def __init__(self, state_root, repo, *, capture=_capture, home=None):
        self.state = Path(state_root)
        self.root = self.state / 'generations'
        self.repo = Path(repo)
        self.capture = capture
        self.home = Path(home or Path.home())

    # --- reading the machine ----------------------------------------------
    def _pacman(self):
        code, out = self.capture(['pacman', '-Q'])
        return dict(line.split(None, 1) for line in out.splitlines() if ' ' in line) if code == 0 else {}

    def _explicit(self):
        code, out = self.capture(['pacman', '-Qqe'])
        return set(out.split()) if code == 0 else set()

    def _flatpaks(self, apps_only=True):
        """Apps only for the "installed by hand" baseline; with extensions/plugins for declared checks."""
        code, out = self.capture(['flatpak', 'list', *(['--app'] if apps_only else []),
                                  '--columns=application,version'])
        if code != 0:
            return {}
        rows = (line.split('\t') for line in out.splitlines() if line.strip())
        return {row[0].strip(): (row[1].strip() if len(row) > 1 else '') for row in rows}

    def _git(self, *args):
        code, out = self.capture(['git', '-C', str(self.repo), *args])
        return out if code == 0 else None

    def _catalog(self, profile):
        """Every item the lists offered at this commit: --sync adds only defaults that are newer."""
        from setup import catalog
        try:
            return sorted(item['id'] for item in catalog(self.repo, profile))
        except (OSError, ValueError):
            return []

    def _snapshots(self):
        found = {}
        for path in sorted((self.state / 'undo').glob('*/system.json')):
            try:
                data = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if 'pre' in data and 'post' in data:
                found[path.parent.name] = [data['pre'], data['post']]
        return found

    def _stow_problems(self, packages):
        problems = []
        from undo import stow_files
        for package in packages:
            base = self.repo / 'config' / package
            for rel in stow_files(base):
                target = self.home / rel
                if not target.is_symlink() or target.resolve() != (base / rel).resolve():
                    problems.append(str(target))
        return problems

    # --- generations --------------------------------------------------------
    def numbers(self):
        if not self.root.is_dir():
            return []
        return sorted(int(p.stem) for p in self.root.glob('*.json') if p.stem.isdigit())

    def load(self, number):
        return json.loads((self.root / f'{number}.json').read_text())

    def latest(self):
        numbers = self.numbers()
        return self.load(numbers[-1]) if numbers else None

    def record(self, data):
        wanted = declared(data['selection'])
        pacman, flatpaks, every = self._pacman(), self._flatpaks(), self._flatpaks(apps_only=False)
        versions = {n: pacman[n] for n in wanted['pacman'] + wanted['aur'] if n in pacman}
        versions.update({a: every[a] for a in wanted['flatpak'] if a in every})
        number = (self.numbers() or [0])[-1] + 1
        sha = (self._git('rev-parse', 'HEAD') or '').strip()
        generation = dict(number=number, date=datetime.now().isoformat(timespec='seconds'),
                          sha=sha, dirty=bool((self._git('status', '--porcelain') or '').strip()),
                          profile=data['profile'], selection=sorted(data['selection']), declared=wanted,
                          versions=versions, explicit=sorted(self._explicit()), flatpaks=sorted(flatpaks),
                          snapshots=self._snapshots(), catalog=self._catalog(data['profile']))
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        path = self.root / f'{number}.json'
        tmp = self.root / f'.{number}.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as handle:
            json.dump(generation, handle, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return number

    def listing(self):
        lines = []
        for number in self.numbers():
            gen = self.load(number)
            d = gen['declared']
            packages, apps = len(d['pacman']) + len(d['aur']), len(d['flatpak'])
            when = gen['date'].replace('T', ' ')[:16]
            sha = (gen['sha'][:7] or 'no-git') + ('+dirty' if gen['dirty'] else '')
            lines.append(f"{number:>3}  {when}  {sha}  {gen['profile']}  "
                         f"{packages} packages, {apps} flatpak{'s' if apps != 1 else ''}, {len(d['stow'])} configs")
        return lines

    def diff(self, data):
        """(lines, drift): what the saved selection declares vs. this machine, since the newest generation."""
        gen = self.latest()
        if gen is None:
            return ['No generation yet: a generation is written after the first fully successful setup run.'], False
        wanted = declared(data['selection'])
        pacman, explicit, flatpaks = self._pacman(), self._explicit(), self._flatpaks()
        every = self._flatpaks(apps_only=False)
        sections = []

        def section(title, names):
            if names:
                shown = [f'    {n}' for n in sorted(names)[:SHOW]]
                if len(names) > SHOW:
                    shown.append(f'    ... and {len(names) - SHOW} more')
                sections.append([f'  {title} ({len(names)}):'] + shown)
        section('Declared but not installed', [n for n in wanted['pacman'] + wanted['aur'] if n not in pacman] +
                [a for a in wanted['flatpak'] if a not in every])
        section('Config links missing or not pointing into the repo', self._stow_problems(wanted['stow']))
        section(f"Installed by hand since generation {gen['number']} (not declared)",
                sorted(explicit - set(gen['explicit']) - set(wanted['pacman']) - set(wanted['aur'])) +
                sorted(set(flatpaks) - set(gen['flatpaks']) - set(wanted['flatpak'])))
        head = [f"Compared with generation {gen['number']} ({gen['date'].replace('T', ' ')[:16]}, "
                f"commit {gen['sha'][:7] or 'unknown'}):"]
        sha = (self._git('rev-parse', 'HEAD') or '').strip()
        if sha and gen['sha'] and sha != gen['sha']:
            head.append(f"  The dotfiles moved from {gen['sha'][:7]} to {sha[:7]}: "
                        'run ./bootstrap.sh --resume to apply the changes.')
        if not sections:
            return head + ['No drift: everything declared is installed and linked.'], False
        return head + [line for block in sections for line in block], True
