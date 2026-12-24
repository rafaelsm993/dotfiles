"""Undo the last run of one bootstrap step.

System steps (system = true in modules.toml) get a snapper pre/post snapshot
pair; undo is `sudo snapper -c root undochange PRE..POST`, which restores files
in / only (it doesn't stop/start services or touch /home or the FILES drive).
Home steps (home = [...]) get a manifest: the watched paths are inventoried and
their files copied before the step, inventoried again after it, and undo puts
back only what the step changed. Anything edited after the step is kept and
reported, never overwritten. Store: <state>/undo/<step>/, folders 0700, files 0600.
"""
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

MAX_BYTES = 50 * 1024 * 1024
MAX_FILES = 5000
SNAPPER = ('sudo', 'snapper', '-c', 'root')


class TooLarge(Exception):
    pass


def _capture(argv):
    """stdout captured for the snapshot number; sudo still prompts on the terminal."""
    try:
        done = subprocess.run(list(argv), stdout=subprocess.PIPE, text=True, check=False)
    except OSError:
        return 127, ''
    return done.returncode, done.stdout


def state(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    if os.path.islink(path):
        return ['link', os.readlink(path)]
    if os.path.isdir(path):
        return ['dir']
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return ['file', digest.hexdigest(), info.st_mode & 0o7777]


def scan(specs):
    """specs: (path or glob, recursive). Literal paths are recorded even when missing."""
    found = {}
    for pattern, recursive in specs:
        paths = glob.glob(pattern) if glob.has_magic(pattern) else [pattern]
        for path in paths:
            found[path] = state(path)
            if recursive and found[path] == ['dir']:
                for top, dirs, files in os.walk(path):
                    for name in dirs + files:
                        full = os.path.join(top, name)
                        found[full] = state(full)
                    if len(found) > MAX_FILES:
                        raise TooLarge(f'{path} has more than {MAX_FILES} files')
    return found


# GNU Stow's built-in ignore list (no package has a .stow-local-ignore), plus the
# --ignore patterns phases/dotfiles.fish passes. Matched against each path part.
STOW_IGNORE = re.compile(r'RCS|.+,v|CVS|\.#.+|\.cvsignore|\.svn|_darcs|\.hg|\.git|\.gitignore|\.gitmodules|'
                         r'.+~|#.*#|__pycache__|.+\.py[co]')
STOW_IGNORE_TOP = re.compile(r'README.*|LICENSE.*|COPYING')
# Files the app rewrites at runtime: seeded once, never linked (STOW_IGNORE_ARGS in scripts/lib.fish).
APP_OWNED = re.compile(r'^\.local/state/noctalia/(settings|state)\.toml$')


def stow_files(package):
    """Files stow links for one package, relative to the package folder."""
    package, found = Path(package), []
    for top, dirs, files in os.walk(package):
        rel_top = Path(top).relative_to(package)
        dirs[:] = sorted(d for d in dirs if not STOW_IGNORE.fullmatch(d))
        for name in sorted(files):
            if (STOW_IGNORE.fullmatch(name) or (rel_top == Path('.') and STOW_IGNORE_TOP.fullmatch(name)) or
                    APP_OWNED.search(str(rel_top / name))):
                continue
            found.append(rel_top / name)
    return found


def stow_specs(targets, home):
    """Each linked file, the '.pre-stow.*' backup stow may leave, and every folder up to home."""
    home, specs, folders = str(home), [], set()
    for target in targets:
        specs += [(target, False), (glob.escape(target) + '.pre-stow.*', False)]
        parent = os.path.dirname(target)
        while parent.startswith(home + os.sep) and parent != home:
            folders.add(parent)
            parent = os.path.dirname(parent)
    return specs + [(folder, False) for folder in sorted(folders)]


class Store:
    def __init__(self, root, *, capture=_capture):
        self.root = Path(root)
        self.capture = capture

    def _dir(self, step, *parts):
        path = self.root.joinpath(step, *parts)
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = path
        while True:
            os.chmod(folder, 0o700)
            if folder == self.root:
                return path
            folder = folder.parent

    def _write(self, step, name, data):
        path = self._dir(step) / name
        tmp = path.with_suffix('.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as handle:
            json.dump(data, handle, indent=1, sort_keys=True)
        os.replace(tmp, path)

    def _read(self, step, name):
        try:
            return json.loads((self.root / step / name).read_text())
        except (OSError, ValueError):
            return None

    def clear(self, step):
        shutil.rmtree(self.root / step, ignore_errors=True)

    # --- system (snapper) -------------------------------------------------
    def snapper_ready(self):
        code, out = self.capture(['snapper', '--csvout', '--no-headers', 'list-configs'])
        return code == 0 and any(line.split(',')[0].strip() == 'root' for line in out.splitlines())

    def system_before(self, step, title):
        if not self.snapper_ready():
            self._write(step, 'system.json', dict(note='System undo unavailable: no snapper root config. '
                                                       'Use a VM snapshot or the boot menu.'))
            return
        code, out = self.capture([*SNAPPER, 'create', '--type', 'pre', '--print-number',
                                  '--cleanup-algorithm', 'number', '--description', 'dotfiles: ' + title])
        if code == 0 and out.strip().isdigit():
            self._write(step, 'system.json', dict(pre=int(out.strip()), title=title))
        else:
            self._write(step, 'system.json', dict(note='System undo unavailable: the snapshot before the step failed.'))

    def system_after(self, step, title):
        data = self._read(step, 'system.json') or {}
        if 'pre' not in data:
            return
        code, out = self.capture([*SNAPPER, 'create', '--type', 'post', '--print-number',
                                  '--cleanup-algorithm', 'number', '--description', 'dotfiles: ' + title,
                                  '--pre-number', str(data['pre'])])
        if code == 0 and out.strip().isdigit():
            data['post'] = int(out.strip())
        else:
            data = dict(note='System undo unavailable: the snapshot after the step failed.')
        self._write(step, 'system.json', data)

    def system_command(self, step):
        data = self._read(step, 'system.json') or {}
        if 'pre' in data and 'post' in data:
            return [*SNAPPER, 'undochange', f"{data['pre']}..{data['post']}"]
        return None

    # --- home (manifest) --------------------------------------------------
    def home_before(self, step, specs):
        files = self._dir(step, 'files')
        try:
            before, total = scan(specs), 0
            for index, (path, current) in enumerate(sorted(before.items())):
                if current and current[0] == 'file':
                    total += os.path.getsize(path)
                    if total > MAX_BYTES:
                        raise TooLarge(f'more than {MAX_BYTES // (1024 * 1024)} MB to copy')
                    copy = files / str(index)
                    shutil.copyfile(path, copy)
                    os.chmod(copy, 0o600)
                    current.append(str(index))
        except TooLarge as error:
            shutil.rmtree(files, ignore_errors=True)
            self._write(step, 'home.json', dict(note=f'Home undo unavailable: watched files are too large ({error}).'))
            return
        self._write(step, 'home.json', dict(before=before))

    def home_after(self, step, specs):
        data = self._read(step, 'home.json') or {}
        if 'before' not in data:
            return
        before = data['before']
        try:
            after = scan(specs)
        except TooLarge as error:
            self._write(step, 'home.json', dict(note=f'Home undo unavailable: {error}.'))
            return
        for path in before:
            after.setdefault(path, state(path))
        changes = {}
        for path in set(before) | set(after):
            old = before.get(path)
            if (old[:3] if old else None) != after.get(path):
                changes[path] = dict(before=old, after=after.get(path))
        keep = {c['before'][3] for c in changes.values() if c['before'] and c['before'][0] == 'file'}
        files = self.root / step / 'files'
        for copy in files.iterdir():
            if copy.name not in keep:
                copy.unlink()
        self._write(step, 'home.json', dict(changes=changes))

    def undo_home(self, step):
        changes = (self._read(step, 'home.json') or {}).get('changes', {})
        done, folders = [], []
        for path in sorted(changes, key=lambda p: p.count(os.sep)):
            old, new = changes[path]['before'], changes[path]['after']
            if state(path) != new:
                done.append(('kept', path + ' (changed after the step)'))
                continue
            if new == ['dir']:
                folders.append(path)  # removed last, only if empty
                continue
            if new is not None:
                os.unlink(path)
            if old is None:
                done.append(('removed', path))
            elif old[0] == 'dir':
                os.makedirs(path, exist_ok=True)
                done.append(('restored', path))
            elif old[0] == 'link':
                os.symlink(old[1], path)
                done.append(('restored', path))
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copyfile(self.root / step / 'files' / old[3], path)
                os.chmod(path, old[2])
                done.append(('restored', path))
        for path in sorted(folders, key=lambda p: -p.count(os.sep)):
            try:
                os.rmdir(path)
                done.append(('removed', path))
            except OSError:
                done.append(('kept', path + ' (folder has other files)'))
        return done

    # --- both ---------------------------------------------------------------
    def describe(self, step):
        system = self._read(step, 'system.json') or {}
        home = self._read(step, 'home.json') or {}
        notes = [d['note'] for d in (system, home) if 'note' in d]
        return dict(system=self.system_command(step) is not None, home=bool(home.get('changes')),
                    changes=sorted(home.get('changes', {})), notes=notes)

    def available(self, step):
        info = self.describe(step)
        return info['system'] or info['home']

    def undo(self, step, *, run, out=print):
        """Run the system undo first; touch home files only if it succeeded."""
        command = self.system_command(step)
        if command:
            out('System files: ' + ' '.join(command))
            if run(command) != 0:
                out('System undo failed; nothing else was changed. The snapshots are kept.')
                return False
        for action, path in self.undo_home(step):
            out(f'  {action}: {path}')
        self.clear(step)
        return True


def _ask(question):
    try:
        return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')
    except EOFError:
        return False


def undo_step(journal, data, step, *, run=None, confirm=_ask, out=print, reg=None):
    """Explain, confirm, undo the step's last run, then mark it to run again. Hold journal.locked()."""
    import registry
    from setup_state import terminal_backend
    reg = reg or registry.load()
    store = Store(journal.root / 'undo')
    info = store.describe(step)
    known = reg.steps.get(step)
    out(f'Undo: {known.title if known else step} ({step})')
    if not (info['system'] or info['home']):
        out('  Nothing recorded to undo for this step.')
        for note in info['notes']:
            out('  ' + note)
        return False
    if info['system']:
        out('  System files changed by the step go back to the snapshot before it:')
        out('    ' + ' '.join(store.system_command(step)))
    if info['home']:
        out(f"  {len(info['changes'])} file(s) in your home folder go back to how they were:")
        for path in info['changes'][:20]:
            out('    ' + path)
        if len(info['changes']) > 20:
            out(f"    ... and {len(info['changes']) - 20} more")
    for note in info['notes'] + ([known.undo_note] if known and known.undo_note else []):
        out('  Not undone: ' + note)
    tasks = data.get('tasks', {})
    later, frontier = [], {step}
    for ident in reg.order:
        if set(reg.steps[ident].depends) & frontier:
            frontier.add(ident)
            if tasks.get(ident, {}).get('status') == 'done':
                later.append(ident)
    if later:
        out('  Later steps that need it stay installed and run again on the next --resume: ' + ', '.join(later))
    if not confirm('Undo this step?'):
        out('Nothing changed.')
        return False
    if not store.undo(step, run=run or terminal_backend, out=out):
        return False
    record = tasks.setdefault(step, dict(status='pending', attempts=0))
    record.update(status='pending', error='undone')
    record.pop('fingerprint', None)
    journal.save(data)
    out('Undone. Run ./bootstrap.sh --resume to install it again, or untick it in the wizard.')
    return True


class Guard:
    """Runner hook: record undo data around every step that declares system or home effects."""

    def __init__(self, root, repo, *, reg=None, home=None, out=None, store=None):
        import registry
        self.store = store or Store(root)
        self.repo = Path(repo)
        self.reg = reg or registry.load()
        self.home = Path(home or Path.home())
        self.out = out or sys.stdout

    def _step(self, task):
        return self.reg.steps.get(task.id)

    def specs(self, task):
        step = self._step(task)
        if step is None or not step.home:
            return []
        if step.home == ('@stow',):
            targets = []
            for ident in task.selection:
                if not ident.startswith('config:'):
                    continue
                package = self.repo / 'config' / ident.removeprefix('config:')
                targets += [str(self.home / rel) for rel in stow_files(package)]
            return stow_specs(targets, self.home)
        # A trailing / watches the whole folder; otherwise only that file or folder itself.
        return [(str(self.home / p.removeprefix('~/').rstrip('/')), p.endswith('/')) for p in step.home]

    def before(self, task):
        step = self._step(task)
        if step is None or not (step.system or step.home):
            return
        self.store.clear(task.id)
        try:
            if step.system:
                self.store.system_before(task.id, step.title)
            if step.home:
                self.store.home_before(task.id, self.specs(task))
        except Exception as error:  # undo data is a bonus; never block the step
            self.out.write(f'   (undo for this step unavailable: {type(error).__name__})\n')

    def after(self, task):
        step = self._step(task)
        if step is None or not (step.system or step.home):
            return
        try:
            if step.system:
                self.store.system_after(task.id, step.title)
            if step.home:
                self.store.home_after(task.id, self.specs(task))
        except Exception as error:
            self.out.write(f'   (undo for this step unavailable: {type(error).__name__})\n')
