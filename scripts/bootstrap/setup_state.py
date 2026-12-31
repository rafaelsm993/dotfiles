"""Private resumable bootstrap journal and phase runner (stdlib only).

The caller owns catalog/resolution. Hold Journal.locked() across load, run and
save. Commands inherit the real terminal; credentials are never collected. The
journal holds no child output: per-step logs live apart (setup_logs.py, 0600).
Resume is manual: ./bootstrap.sh --resume.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile
from dataclasses import dataclass
import hashlib
import shutil
import subprocess
from typing import Callable
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from registry import PROFILES  # noqa: E402  one list of profiles for the whole bootstrap


class StateError(ValueError):
    """Recoverable journal error; never replace the journal on this error."""


def validate_state(data):
    """Strict metadata-only schema: rejects arbitrary logs/secrets/error messages."""
    fields = {'schema', 'repo', 'profile', 'selection', 'screen_theme', 'tasks', 'checkpoint', 'cleanup_confirmed'}
    def text(value):
        return isinstance(value, str) and bool(value) and not any(ord(c) < 32 or ord(c) == 127 for c in value)
    if (not isinstance(data, dict) or set(data) - {'wizard_page'} != fields or
            type(data.get('schema')) is not int or data['schema'] != 1):
        raise StateError('corrupt or unsupported journal schema; preserve it and explicitly reset after review')
    page = data.get('wizard_page', 0)
    if type(page) is not int or not 0 <= page < 16:
        raise StateError('invalid journal wizard page')
    if not text(data['repo']) or not Path(data['repo']).is_absolute() or data['profile'] not in PROFILES:
        raise StateError('invalid journal repository or profile')
    if (not isinstance(data['selection'], list) or not all(text(x) for x in data['selection']) or
            data['screen_theme'] not in ('rei', 'anime-sea', 'moon-wreck', 'berserk') or
            type(data['cleanup_confirmed']) is not bool or not isinstance(data['tasks'], dict)):
        raise StateError('invalid journal selection, theme or task map')
    errors = (None, 'backend-failed', 'verification-failed', 'interrupted',
              'execution-error', 'authentication-required', 'input-changed', 'undone', 'skipped')
    for identifier, record in data['tasks'].items():
        if (not text(identifier) or not isinstance(record, dict) or
                set(record) - {'status', 'attempts', 'fingerprint', 'error'} or
                record.get('status') not in ('pending', 'running', 'done', 'failed', 'blocked') or
                type(record.get('attempts')) is not int or record['attempts'] < 0 or
                record.get('error') not in errors):
            raise StateError('invalid journal task metadata')
        fp = record.get('fingerprint')
        if fp is not None and (not isinstance(fp, str) or len(fp) != 64 or any(c not in '0123456789abcdef' for c in fp)):
            raise StateError('invalid journal input fingerprint')
    cp = data['checkpoint']
    if cp is not None:
        if not isinstance(cp, dict) or not text(cp.get('task')):
            raise StateError('invalid journal checkpoint')
        if cp.get('kind') == 'auth':
            if set(cp) != {'kind', 'task'}:
                raise StateError('invalid auth checkpoint')
        elif cp.get('kind') in ('login', 'reboot'):
            if (set(cp) != {'kind', 'task', 'condition', 'identity'} or
                    not isinstance(cp['identity'], dict) or set(cp['identity']) != {'boot', 'session'} or
                    not all(isinstance(x, str) for x in cp['identity'].values()) or
                    (cp['kind'] == 'login' and not text(cp['condition'])) or
                    (cp['kind'] == 'reboot' and cp['condition'] is not None)):
                raise StateError('invalid session checkpoint')
        else:
            raise StateError('unknown checkpoint kind')
    return data


def new_state(repo, profile, selection, screen_theme='rei'):
    return dict(schema=1, repo=str(Path(repo).resolve()), profile=profile,
                selection=sorted(set(selection)), screen_theme=screen_theme,
                tasks={}, checkpoint=None, cleanup_confirmed=False)


class Journal:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else Path(
            os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))
        ) / 'dotfiles/bootstrap'
        self.path = self.root / 'journal.json'
        self._locked = False

    @contextmanager
    def locked(self):
        if self._locked:
            raise StateError('journal lock is already held by this runner')
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_uid != os.getuid():
            raise StateError('state directory must be owned by the current user, not a symlink')
        self.root.chmod(0o700)
        fd = os.open(self.root / 'run.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise StateError('another bootstrap runner holds the journal lock') from error
            self._locked = True
            yield self
        finally:
            self._locked = False
            os.close(fd)

    def load(self, repo=None):
        if self.path.is_symlink():
            raise StateError('journal must not be a symlink')
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError) as error:
            raise StateError('corrupt journal; preserve it and explicitly reset after review') from error
        validate_state(data)
        if repo is not None and (data.get('repo') != str(Path(repo).resolve()) or not Path(repo).is_dir()):
            raise StateError('repository moved or unavailable: mount FILES and resume; reattach explicitly after review')
        return data

    def reset(self, *, confirmed=False):
        if not self._locked or not confirmed:
            raise StateError('reset requires lock and explicit confirmation; only the journal is removed')
        self.path.unlink(missing_ok=True)

    def save(self, data):
        if not self._locked:
            raise StateError('journal writes require the runner lock')
        validate_state(data)
        fd, name = tempfile.mkstemp(prefix='.journal-', dir=self.root)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(data, stream, indent=2, sort_keys=True)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)


@dataclass(frozen=True)
class Auth:
    """Live non-prompting probe and optional TTY authentication command.

    No command means a manual account step: save/exit until probe succeeds.
    Attach only to selected phases needing that account, never globally.
    """
    probe: Callable[[], bool]
    command: tuple = ()


@dataclass(frozen=True)
class Task:
    """One existing fish phase. verify MUST probe actual installation, not state.

    inputs are repo-relative files relevant to this task; selection contains only
    this task's resolved IDs. No credentials or credential paths belong here.
    """
    id: str
    command: tuple
    verify: Callable[[], bool]
    inputs: tuple = ()
    selection: tuple = ()
    depends: tuple = ()
    auth: Auth | None = None
    cleanup: bool = False
    guided: bool = False  # offered with Next / Skip after the system steps (backend.offer)


def fingerprint(task, repo):
    digest = hashlib.sha256()
    digest.update(json.dumps([str(Path(repo).resolve()), task.id, task.command,
                              sorted(task.selection), task.depends], sort_keys=True).encode())
    for name in sorted(task.inputs):
        path = Path(repo) / name
        digest.update(str(name).encode() + b'\0')
        digest.update(path.read_bytes())
    return digest.hexdigest()


def terminal_backend(argv):
    """No pipes, shell, output logs, password collection or detached process."""
    return subprocess.run(list(argv), check=False).returncode


def windows_path():
    """Windows (MSYS2) only: this PATH plus the Machine+User entries winget added since start.

    MSYS2 copies PATH once at start, so a tool winget installed during this run is otherwise
    missing (run.fish's _windows_refresh_path does the same for each fish step). None elsewhere.
    """
    if not sys.platform.startswith(('msys', 'cygwin')):
        return None
    try:
        shell = shutil.which('powershell.exe') or '/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
        win = subprocess.run([shell, '-NoProfile', '-Command',
                              "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + "
                              "[Environment]::GetEnvironmentVariable('Path','User')"],
                             capture_output=True, text=True, timeout=15, check=False).stdout
        dirs = [d for d in os.environ.get('PATH', '').split(':') if d]
        for entry in filter(None, (e.strip() for e in win.split(';'))):
            posix = subprocess.run([shutil.which('cygpath') or '/usr/bin/cygpath', '-u', '--', entry], capture_output=True, text=True,
                                   timeout=5, check=False).stdout.strip()
            if posix and posix not in dirs:
                dirs.append(posix)
        return ':'.join(dirs)
    except (OSError, subprocess.TimeoutExpired):
        return None


def quiet_probe(argv, *, timeout=15):
    """Bounded no-prompt probe; discard all output rather than retaining logs."""
    for attempt in (1, 2):
        try:
            return subprocess.run(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=timeout, check=False,
                                  env=dict(os.environ, GIT_TERMINAL_PROMPT='0')).returncode
        except subprocess.TimeoutExpired:
            return 124
        except OSError:
            # A command winget installed after this process started: re-read PATH once, retry.
            fresh = windows_path() if attempt == 1 else None
            if not fresh or fresh == os.environ.get('PATH'):
                return 127
            os.environ['PATH'] = fresh


def sudo_auth(*, probe_backend=quiet_probe):
    return Auth(lambda: probe_backend(('sudo', '-n', '-v')) == 0, ('sudo', '-v'))


def ssh_auth(public_key, remote, *, probe_backend=quiet_probe):
    """Require THIS public key in the agent and access to the selected GitHub repo.

    ssh-add -T asks the agent to prove possession (wrong/empty agents fail).
    Missing keys require manual restore/registration; no generation/device flow.
    An SSH greeting is never treated as proof of private repository access.
    """
    public_key = Path(public_key)
    if (not isinstance(remote, str) or not remote.startswith('git@github.com:') or
            any(c.isspace() or ord(c) < 32 for c in remote) or
            not remote.removeprefix('git@github.com:') or public_key.suffix != '.pub'):
        raise StateError('SSH auth requires a .pub key path and a git@github.com:owner/repo remote')
    def probe():
        return (public_key.is_file() and probe_backend(('ssh-add', '-T', str(public_key))) == 0 and
                probe_backend(('git', '-c', 'core.sshCommand=ssh -o BatchMode=yes -o ConnectTimeout=10',
                               'ls-remote', remote)) == 0)
    command = ('ssh-add', str(public_key.with_suffix(''))) if public_key.is_file() else ()
    return Auth(probe, command)


def session_identity():
    """Absent logind identity intentionally fails closed for login checkpoints."""
    return {'boot': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            'session': os.environ.get('XDG_SESSION_ID', '')}


class Runner:
    def __init__(self, journal, data, *, backend=terminal_backend,
                 identity=session_identity, probes=None, guard=None, before_guided=None):
        self.guard = guard  # undo recorder: before(task)/after(task) around each step
        # Called once before the first guided step runs; False stops the run with 23
        # (rebooting: the guided steps continue after the next login).
        self.before_guided = before_guided
        self.journal = journal
        self.data = data
        self.backend = backend
        self.identity = identity
        self.probes = probes or {}

    def request_checkpoint(self, kind, task_id, *, condition=None, confirmed=False):
        """Record a measured session requirement; never log out/reboot ourselves.

        Login requires a named live consumer-condition probe. Reboot requires
        explicit user consent. The caller must NOT request an existing checkpoint
        anew on resume: run() revalidates its original saved identity.
        """
        if kind not in ('login', 'reboot') or (kind == 'login' and condition not in self.probes):
            raise StateError('login needs a known condition; checkpoint kind must be login or reboot')
        if kind == 'reboot' and not confirmed:
            return
        self.data['checkpoint'] = dict(kind=kind, task=task_id, condition=condition,
                                       identity=self.identity())
        self.journal.save(self.data)

    def _checkpoint_status(self):
        checkpoint = self.data['checkpoint']
        if not checkpoint or checkpoint['kind'] == 'auth':
            return 0
        old, now = checkpoint['identity'], self.identity()
        if checkpoint['kind'] == 'reboot':
            ready = bool(now['boot']) and old['boot'] != now['boot']
            code = 22
        else:
            probe = self.probes.get(checkpoint['condition'])
            ready = (bool(now['session']) and old['session'] != now['session'] and
                     probe is not None and probe())
            code = 21
        if not ready:
            return code
        self.data['checkpoint'] = None
        self.journal.save(self.data)
        return 0

    def run(self, tasks):
        validate_state(self.data)
        if not Path(self.data['repo']).is_dir():
            raise StateError('repository unavailable: mount FILES and manually run ./bootstrap.sh --resume')
        tasks = list(tasks)
        seen = set()
        for task in tasks:
            if (not callable(task.verify) or not task.command or
                    not all(isinstance(arg, str) and not any(ord(c) < 32 for c in arg) for arg in task.command)):
                raise StateError('each task requires a real verifier and explicit safe command arguments')
            if task.id in seen or not set(task.depends) <= seen:
                raise StateError('tasks must have unique IDs in dependency order')
            seen.add(task.id)
        checkpoint_code = self._checkpoint_status()
        if checkpoint_code:
            return checkpoint_code
        if any(task.cleanup for task in tasks) and self.data.get('cleanup_confirmed') is not True:
            return 2
        fingerprints = {task.id: fingerprint(task, self.data['repo']) for task in tasks}
        # A step whose own inputs changed runs again. Steps that depend on it keep
        # their done mark but are re-checked below (verify() runs for every done
        # step, on every run), and run again only if that check fails. So a crash
        # after a prerequisite re-ran can't leave a broken dependent marked done.
        for task in tasks:
            record = self.data['tasks'].setdefault(task.id, dict(status='pending', attempts=0))
            if record.get('fingerprint') != fingerprints[task.id] or record['status'] != 'done':
                record.update(status='pending', error='input-changed')
        self.journal.save(self.data)
        # Guided steps (GitHub, repos, Hermes) come last; Skip leaves one pending for
        # --resume, and steps that need a skipped one are skipped with it.
        guided = [task.id for task in tasks if task.guided]
        skipped = set()
        paused = False
        for index, task in enumerate(tasks):
            record = self.data['tasks'][task.id]
            current = fingerprints[task.id]
            try:
                reusable = (record.get('fingerprint') == current and
                            record['status'] == 'done' and task.verify())
                if reusable:
                    continue
                offer = getattr(self.backend, 'offer', None)
                if task.guided and not paused and not set(task.depends) & skipped:
                    paused = True
                    if self.before_guided is not None and not self.before_guided():
                        return 23
                if set(task.depends) & skipped or (
                        task.guided and callable(offer) and not offer(task, guided.index(task.id) + 1, guided)):
                    skipped.add(task.id)
                    record.update(status='pending', error='skipped')
                    self.journal.save(self.data)
                    continue
                announce = getattr(self.backend, 'step', None)
                if callable(announce):
                    announce(task, index + 1, len(tasks))
                if task.auth is not None:
                    self.data['checkpoint'] = dict(kind='auth', task=task.id)
                    record.update(status='blocked', error='authentication-required')
                    self.journal.save(self.data)
                    if not task.auth.probe():
                        # The password prompt goes to the real terminal, never into a step log.
                        ask = getattr(self.backend, 'auth', self.backend)
                        if not task.auth.command or ask(task.auth.command) != 0 or not task.auth.probe():
                            return 20
                    self.data['checkpoint'] = None
                record.update(fingerprint=current, status='running', error=None)
                record['attempts'] += 1
                self.journal.save(self.data)
                if self.guard is not None:
                    self.guard.before(task)
                try:
                    code = self.backend(task.command)
                finally:
                    if self.guard is not None:
                        self.guard.after(task)
                if code in (-2, 130):
                    raise KeyboardInterrupt()
                verified = code == 0 and task.verify()
                if not verified:
                    record.update(status='failed', error='backend-failed' if code else 'verification-failed')
                    self.journal.save(self.data)
                    return 1
                record.update(status='done', error=None)
                self.journal.save(self.data)
            except KeyboardInterrupt:
                record.update(status='pending', error='interrupted')
                self.journal.save(self.data)
                return 130
            except Exception:
                # Never serialize exception messages, argv, subprocess output or tracebacks.
                record.update(status='failed', error='execution-error')
                self.journal.save(self.data)
                return 1
        if self.data['checkpoint'] and self.data['checkpoint']['kind'] == 'auth':
            # All still-selected tasks verified; an old account task may have
            # been removed when the user went Back to choices.
            self.data['checkpoint'] = None
            self.journal.save(self.data)
        return 0
