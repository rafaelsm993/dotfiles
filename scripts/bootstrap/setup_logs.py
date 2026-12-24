"""Per-step header and private log, with the step's output still live on screen.

A step's output goes through a pseudo-terminal (so colours and progress bars
stay) and is copied both to the screen and to <state>/logs/<step>.log (mode
0600, last 3 runs kept). Its keyboard is still the real terminal, and it stays
in our terminal session: sudo caches the password per session, so it asks once
for the whole setup, and sudo/ssh prompts read the real keyboard. Typed
passwords never reach the log (they aren't echoed through the pseudo-terminal).
Steps marked interactive in modules.toml (the repos picker and GitHub sign-in)
run straight on the terminal, without a log.
"""
import errno
import fcntl
import os
from pathlib import Path
import subprocess
import re
import select
import signal
import sys
import termios

KEEP = 3
ANSI = re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-Za-z]|\x1b[=>78DEHMc]')


def log_path(root, step):
    return Path(root) / f'{step}.log'


def tail(root, step, count=15):
    """Last readable lines of a step's newest log: no colours, progress bars at their final state."""
    try:
        with open(log_path(root, step), 'rb') as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 65536))
            raw = handle.read()
    except OSError:
        return []
    lines = []
    for line in ANSI.sub(b'', raw).decode('utf-8', 'replace').split('\n'):
        line = line.rstrip('\r').rsplit('\r', 1)[-1].rstrip()
        if line:
            lines.append(line)
    return lines[-count:]


def _titles():
    return {s.id: (s.title, s.why) for s in _steps().values()}


def _steps():
    try:
        import registry
        return registry.load().steps
    except (ImportError, OSError, ValueError):
        return {}


def _menu(text, options):
    import curses
    import setup_ui
    try:
        return curses.wrapper(setup_ui._action_menu, text, options)
    except curses.error:
        return 'save'


def _primary():
    try:
        from setup_ui import load_palette
        red, green, blue = (int(load_palette()['primary'][i:i + 2], 16) for i in (1, 3, 5))
        return f'\x1b[1;38;2;{red};{green};{blue}m'
    except Exception:
        return '\x1b[1m'


class StepLog:
    """Backend for Runner: step() announces the next task, calling it runs argv."""

    def __init__(self, root, *, out=None, screen=None, menu=None):
        self.root = Path(root)
        self.menu = menu or _menu
        self.introduced = False
        self.out = out or sys.stdout
        self.screen = screen or (lambda data: os.write(sys.stdout.fileno(), data))
        steps = _steps()
        self.titles = {s.id: (s.title, s.why) for s in steps.values()}
        self.interactive = {s.id for s in steps.values() if s.interactive}
        self.current = None

    def tail(self, step, count=15):
        return tail(self.root, step, count)

    def offer(self, task, position, guided):
        """Guided steps: the first one lists them all, each asks Next / Skip. q stops the run (resume later)."""
        if not self.introduced:
            self.introduced = True
            lines = ['', 'System setup finished. Now, one at a time:']
            lines += [f'  {n}. {self.titles.get(ident, (ident, ""))[0]}' for n, ident in enumerate(guided, 1)]
            self.out.write('\n'.join(lines) + '\n\n')
            self.out.flush()
        title, why = self.titles.get(task.id, (task.id, ''))
        choice = self.menu(f'Step {position} of {len(guided)}: {title}. {why}',
                           [('next', 'Next: do it now'), ('skip', 'Skip for now (./bootstrap.sh --resume offers it again)')])
        if choice == 'save':
            raise KeyboardInterrupt()
        return choice == 'next'

    def step(self, task, index, total):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        path = log_path(self.root, task.id)
        for n in range(KEEP - 1, 0, -1):
            older = path if n == 1 else self.root / f'{task.id}.{n - 1}.log'
            if older.exists():
                os.replace(older, self.root / f'{task.id}.{n}.log')
        self.current = path
        title, why = self.titles.get(task.id, (task.id, ''))
        tty_out = hasattr(self.out, 'isatty') and self.out.isatty()
        start, end = (_primary(), '\x1b[0m') if tty_out else ('', '')
        head = f'── Step {index}/{total}: {title} '
        lines = [f'\n{start}{head}{"─" * max(4, 60 - len(head))}{end}']
        if why:
            lines.append(f'   {why}')
        if task.id in self.interactive:
            self.current = None
            lines.append('   Runs straight in this terminal (no log).')
        else:
            lines.append(f'   Log: {path}')
        self.out.write('\n'.join(lines) + '\n\n')
        self.out.flush()

    def auth(self, argv):
        """Password prompts (sudo -v) talk to the real terminal and never go to a log."""
        from setup_state import terminal_backend
        return terminal_backend(argv)

    def __call__(self, argv):
        if self.current is None:
            from setup_state import terminal_backend
            return terminal_backend(argv)
        fd = os.open(self.current, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_CLOEXEC, 0o600)
        try:
            return _run_on_pty(list(argv), lambda data: (os.write(fd, data), self.screen(data)))
        finally:
            os.close(fd)


def _run_on_pty(argv, copy):
    """Run argv with stdout/stderr on a new pseudo-terminal and copy what it prints.

    No new session: the step keeps our controlling terminal and process group, so
    sudo reuses the password typed for this setup, /dev/tty prompts (sudo, ssh)
    and stdin read the real keyboard, and Ctrl+C reaches the step directly.
    """
    try:
        master, slave = os.openpty()
    except OSError:
        return 127
    try:
        size = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b'\0' * 8)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, size)
    except (OSError, ValueError, AttributeError):
        pass

    def resize(*_):
        try:
            size = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b'\0' * 8)
            fcntl.ioctl(master, termios.TIOCSWINSZ, size)
        except (OSError, ValueError):
            pass
    try:
        process = subprocess.Popen(list(argv), stdout=slave, stderr=slave, close_fds=True)
    except OSError:
        os.close(master)
        return 127
    finally:
        os.close(slave)
    old_winch = signal.signal(signal.SIGWINCH, resize)
    try:
        while True:
            try:
                ready, _, _ = select.select([master], [], [])
            except InterruptedError:
                continue
            try:
                data = os.read(master, 65536)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                data = b''
            if not data:
                break
            copy(data)
    except KeyboardInterrupt:
        try:
            process.send_signal(signal.SIGINT)
        except OSError:
            pass
    finally:
        signal.signal(signal.SIGWINCH, old_winch)
        os.close(master)
    while True:
        try:
            code = process.wait()
            break
        except KeyboardInterrupt:
            continue
    return 128 - code if code < 0 else code
