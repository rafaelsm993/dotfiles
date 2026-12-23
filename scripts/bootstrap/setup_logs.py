"""Per-step header and private log, with the step's output still live on screen.

Steps are interactive (sudo prompts, gh sign-in, yay), so they keep the real
terminal: the command runs on a pseudo-terminal whose output is copied both to
the screen and to <state>/logs/<step>.log (mode 0600, last 3 runs kept).
Typed input is forwarded to the step. Visible answers appear in the log exactly
as on screen; password prompts turn echo off, so a typed password never does.
"""
import errno
import fcntl
import os
from pathlib import Path
import pty
import re
import select
import signal
import sys
import termios
import tty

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
    try:
        import registry
        return {s.id: (s.title, s.why) for s in registry.load().steps.values()}
    except (ImportError, OSError, ValueError):
        return {}


def _primary():
    try:
        from setup_ui import load_palette
        red, green, blue = (int(load_palette()['primary'][i:i + 2], 16) for i in (1, 3, 5))
        return f'\x1b[1;38;2;{red};{green};{blue}m'
    except Exception:
        return '\x1b[1m'


class StepLog:
    """Backend for Runner: step() announces the next task, calling it runs argv."""

    def __init__(self, root, *, out=None, screen=None):
        self.root = Path(root)
        self.out = out or sys.stdout
        self.screen = screen or (lambda data: os.write(sys.stdout.fileno(), data))
        self.titles = _titles()
        self.current = None

    def tail(self, step, count=15):
        return tail(self.root, step, count)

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
        lines.append(f'   Log: {path}')
        self.out.write('\n'.join(lines) + '\n\n')
        self.out.flush()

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
    try:
        pid, master = pty.fork()
    except OSError:
        return 127
    if pid == 0:
        try:
            os.execvp(argv[0], argv)
        except OSError:
            os._exit(127)
    stdin = sys.stdin.fileno() if sys.stdin and sys.stdin.isatty() else None
    saved = termios.tcgetattr(stdin) if stdin is not None else None

    def resize(*_):
        try:
            size = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b'\0' * 8)
            fcntl.ioctl(master, termios.TIOCSWINSZ, size)
        except OSError:
            pass
    resize()
    old_winch = signal.signal(signal.SIGWINCH, resize)
    try:
        if saved is not None:
            tty.setraw(stdin)  # keys (incl. Ctrl+C) go to the step, not to us
        while True:
            try:
                ready, _, _ = select.select([master] + ([stdin] if stdin is not None else []), [], [])
            except InterruptedError:
                continue
            if master in ready:
                try:
                    data = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    data = b''
                if not data:
                    break
                copy(data)
            if stdin is not None and stdin in ready:
                data = os.read(stdin, 1024)
                if data:
                    os.write(master, data)
                else:
                    stdin = None
    except KeyboardInterrupt:
        os.kill(pid, signal.SIGINT)
    finally:
        if saved is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSAFLUSH, saved)
        signal.signal(signal.SIGWINCH, old_winch)
        os.close(master)
    _, status = os.waitpid(pid, 0)
    code = os.waitstatus_to_exitcode(status)
    return 128 - code if code < 0 else code
