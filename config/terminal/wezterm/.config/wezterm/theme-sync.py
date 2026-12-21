"""Propagate the effective palette WezTerm publishes to the prompt, Hermes and Yazi.

WezTerm decides between the live Noctalia palette and Tokyo Night and writes
the result to $XDG_RUNTIME_DIR/dotfiles-palette.json. This helper only applies
that result; see integrations/theme/README.md.
"""

import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SKINS = {'noctalia': 'noctalia-sync', 'tokyo': 'tokyo-night-sync'}
# Skins this helper may replace. Any other skin is the user's own choice.
MANAGED = {'', 'default', *SKINS.values()}
ROLES = ('surface', 'on_surface', 'primary', 'secondary', 'error')


def luminance(color):
    def linear(pair):
        value = int(pair, 16) / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return sum(weight * linear(color[i:i + 2]) for weight, i in zip((0.2126, 0.7152, 0.0722), (1, 3, 5)))


def contrast(fg, bg):
    a, b = luminance(fg), luminance(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def readable(fg, bg):
    """`fg` if it reads on `bg`; else `fg` lightened (dark bg) or darkened (light bg) just
    enough to read, so it stays the palette's hue instead of becoming plain white/black."""
    if contrast(fg, bg) >= 4.5:
        return fg
    target = 0 if luminance(bg) > 0.179 else 255
    channels = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    for step in range(1, 21):
        mixed = '#' + ''.join(f'{round(c + (target - c) * step / 20):02x}' for c in channels)
        if contrast(mixed, bg) >= 4.5:
            return mixed
    return '#000000' if target == 0 else '#ffffff'


def render(palette):
    if palette.get('mode') not in SKINS or not all(
        re.fullmatch(r'#[0-9a-fA-F]{6}', str(palette.get(role))) for role in ROLES
    ):
        raise ValueError('palette does not contain the required roles')
    surface = palette['surface']
    text, accent, secondary, error = (readable(palette[role], surface) for role in ROLES[1:])
    dark = luminance(surface) < luminance(text)
    if palette['mode'] == 'tokyo':
        good, warn = '#9ece6a', '#e0af68'
    else:
        good, warn = ('#8de3ad', '#ffd28a') if dark else ('#17623d', '#7c4600')
    good, warn = readable(good, surface), readable(warn, surface)
    colors = {
        'ui_accent': accent, 'banner_accent': accent, 'banner_title': accent,
        'banner_text': text, 'ui_text': text, 'ui_primary': text, 'ui_label': accent,
        'banner_dim': secondary, 'banner_border': secondary, 'ui_border': secondary,
        'ui_tool': accent, 'ui_thinking': secondary, 'ui_ok': good, 'ui_warn': warn,
        'ui_error': error, 'prompt': accent, 'input_rule': secondary,
        'response_border': accent, 'status_bar_bg': surface, 'status_bar_strong': accent,
        'status_bar_dim': secondary, 'status_bar_text': text, 'status_bar_good': good,
        'status_bar_warn': warn, 'status_bar_bad': error, 'status_bar_critical': error,
        'session_label': accent, 'session_border': secondary, 'syntax_keyword': accent,
        'syntax_string': good, 'syntax_number': warn, 'syntax_comment': secondary,
    }
    description = 'Follows the local Noctalia palette' if palette['mode'] == 'noctalia' else 'Tokyo Night fallback'
    # Omit background on purpose: WezTerm owns the terminal background and opacity.
    return json.dumps({'name': SKINS[palette['mode']], 'description': description, 'colors': colors}, indent=2) + '\n'


TOKYO_PROMPT = {'frame': '#7aa2f7', 'info': '#bb9af7', 'vcs': '#7dcfff', 'path': '#9ece6a',
                'icon': '#c0caf5', 'highlight': '#e0af68', 'error': '#f7768e'}


def prompt_colors(palette):
    """Oh My Posh roles (config/shell/fish/.config/fish/tokyo.omp.json), readable on the surface."""
    if palette.get('mode') == 'tokyo':
        return dict(TOKYO_PROMPT)
    skin = json.loads(render(palette))['colors']
    return {'frame': skin['ui_accent'], 'info': skin['ui_thinking'], 'vcs': readable(palette['secondary'], palette['surface']),
            'path': skin['ui_ok'], 'icon': skin['ui_text'], 'highlight': skin['ui_warn'], 'error': skin['ui_error']}


def sync_prompt(palette_path):
    """Fish re-exports these before each prompt when the file changes."""
    text = ''.join(f'{role}={color}\n' for role, color in prompt_colors(json.loads(palette_path.read_text())).items())
    target = palette_path.parent / 'dotfiles-prompt.env'
    if target.exists() and target.read_text() == text:
        return
    with tempfile.NamedTemporaryFile(mode='w', dir=target.parent, delete=False) as output:
        output.write(text)
    os.replace(output.name, target)


def sync_hermes(palette_path):
    launcher = Path.home() / '.local/bin/hermes'
    hermes = str(launcher) if os.access(launcher, os.X_OK) else shutil.which('hermes')
    if not hermes:
        return
    profile = os.environ.get('DOTFILES_HERMES_PROFILE')
    command = [hermes, '-p', profile] if profile else [hermes]

    def config(*args):
        return subprocess.check_output([*command, 'config', *args], text=True, timeout=15).strip()

    # Queue events from different windows; read the palette after acquiring the
    # lock so an old event cannot undo a newer one.
    with palette_path.with_suffix('.hermes.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = config('get', 'display.skin')
        if current not in MANAGED:
            return
        palette = json.loads(palette_path.read_text())
        rendered, skin = render(palette), SKINS[palette['mode']]
        target = Path(config('path')).parent / 'skins' / f'{skin}.yaml'
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not target.exists() or target.read_text() != rendered:
            with tempfile.NamedTemporaryFile(mode='w', dir=target.parent, delete=False) as output:
                output.write(rendered)
            os.replace(output.name, target)
        if current != skin:
            config('set', 'display.skin', skin)


def reload_yazi():
    # Fails when no Yazi is running; that is fine.
    if shutil.which('ya'):
        subprocess.run(['ya', 'emit-to', '0', 'app:theme'], capture_output=True, timeout=5, check=False)


def sync_yazi(palette_path, reload=reload_yazi):
    """Select Noctalia's generated flavor, or Yazi's default (terminal colours).

    Noctalia's own template writes the same selector value in Noctalia mode, so
    the two writers never disagree; this only adds the no-shell fallback.
    """
    config_home = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    theme = config_home / 'yazi/theme.toml'
    if not theme.is_file():
        return
    flavor = 'noctalia' if json.loads(palette_path.read_text()).get('mode') == 'noctalia' else ''
    if flavor and not (theme.parent / 'flavors/noctalia.yazi/flavor.toml').is_file():
        flavor = ''
    text = theme.read_text()
    updated = re.sub(r'(?m)^(dark|light)\s*=\s*"(?:noctalia)?"[ \t]*$', lambda m: f'{m.group(1)} = "{flavor}"', text)
    if updated == text:
        return
    with theme.open('w') as output:  # write through a symlink, never replace it
        output.write(updated)
    reload()


if __name__ == '__main__':
    failures = []
    for step in (sync_prompt, sync_hermes, sync_yazi):
        try:
            step(Path(sys.argv[1]))
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            failures.append(f'{step.__name__}: {error}')
    if failures:
        sys.exit('theme sync: ' + '; '.join(failures))