"""Migrate supported screenshot preferences into Swash once, preserving later edits."""
import configparser
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


COLORS = ('brush', 'arrow', 'rectangle', 'circle', 'line', 'text', 'numbering')
WIDTHS = ('brush', 'arrow', 'rectangle', 'circle', 'line')


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def configure(config, marker, *, running=False, force=False):
    version = json.loads(marker.read_text()).get('version', 0) if marker.is_file() else 0
    if version == 2 and config.is_file() and not force:
        return 'unchanged'
    if running:
        return 'deferred'
    ini = configparser.ConfigParser(interpolation=None)
    ini.optionxform = lambda optionstr: optionstr
    if config.exists():
        ini.read_string(config.read_text())
        backup = config.with_suffix('.ini.before-swash-migration')
        if not backup.exists():
            descriptor = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(config.read_bytes())
    for section in ('preferences', 'state'):
        if not ini.has_section(section):
            ini.add_section(section)
    ini['preferences']['auto_copy_latest_change'] = 'false'
    if version == 0 or force:
        for tool in COLORS:
            ini['state']['tool_color_' + tool] = 'rgb(255,0,0)'
        for tool in WIDTHS:
            ini['state']['tool_width_' + tool] = '1'
    output = io.StringIO()
    ini.write(output)
    atomic_write(config, output.getvalue())
    atomic_write(marker, json.dumps({'version': 2}) + '\n')
    return 'configured'


def main():
    config = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'swash/settings.ini'
    marker = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'dotfiles/swash-migration.json'
    running = subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', 'swash'], stdout=subprocess.DEVNULL).returncode == 0
    try:
        result = configure(config, marker, running=running)
    except (OSError, ValueError, configparser.Error) as error:
        print(f'Swash settings: {error}', file=sys.stderr)
        return 1
    print('Swash settings: ' + result)
    if result == 'deferred':
        print('Close Swash, then rerun: ./bootstrap.fish --only desktop', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
