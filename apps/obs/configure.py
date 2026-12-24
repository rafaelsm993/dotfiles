#!/usr/bin/env python3
"""Configure Flatpak OBS for the Shift+Alt+F1/F2 binds (obs-replay).

- 20 s replay buffer (512 MB RAM cap); clips are named "Instant Replay <date>", recordings "Recording <date>".
- Hardware H.264 (VAAPI) on the GPU with the most VRAM, in Advanced output mode, when the machine has an
  AMD or Intel GPU; otherwise the current Simple-mode encoder is kept.
- obs-websocket enabled with a password (kept if one exists), config readable only by this user.

Run only while OBS is closed: OBS rewrites these files when it exits.
"""
import argparse
import contextlib
import io
import configparser
import json
import os
import secrets
from io import StringIO
from pathlib import Path

DEFAULT_ROOT = Path.home() / '.var/app/com.obsproject.Studio/config/obs-studio'
DEFAULT_DRM = Path('/sys/class/drm')
VAAPI_VENDORS = {'0x1002', '0x8086'}  # AMD, Intel
REPLAY_BUFFER = {'RecRB': 'true', 'RecRBTime': '20', 'RecRBSize': '512'}
FILENAME_FORMAT = 'Recording %CCYY-%MM-%DD %hh-%mm-%ss'
REPLAY_PREFIX = 'Instant Replay'
VAAPI_SETTINGS = {'rate_control': 'CBR', 'bitrate': 20000, 'keyint_sec': 2, 'profile': 100, 'bf': 0}


def load_ini(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=('=',))
    parser.optionxform = lambda optionstr: optionstr  # OBS keys are case-sensitive
    parser.read(path, encoding='utf-8-sig')
    return parser


def replace(path, text, mode=None):
    temp = path.with_name(path.name + '.dotfiles-tmp')
    temp.write_text(text, encoding='utf-8')
    if mode is not None:
        os.chmod(temp, mode)
    os.replace(temp, path)


def read_json(path):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def vaapi_device(drm_root):
    """/dev/dri/renderD* of the AMD/Intel GPU with the most VRAM, or None."""
    best = None
    for node in sorted(Path(drm_root).glob('renderD*')):
        try:
            vendor = (node / 'device/vendor').read_text().strip()
        except OSError:
            continue
        if vendor not in VAAPI_VENDORS:
            continue
        try:
            vram = int((node / 'device/mem_info_vram_total').read_text())
        except (OSError, ValueError):
            vram = 0
        if best is None or vram > best[0]:
            best = (vram, '/dev/dri/' + node.name)
    return best and best[1]


def configure(root, drm_root=DEFAULT_DRM):
    root = Path(root)
    profile = load_ini(root / 'user.ini').get('Basic', 'ProfileDir', fallback=None)
    profile_dir = root / 'basic/profiles' / str(profile)
    basic_path = profile_dir / 'basic.ini'
    if not profile or not basic_path.is_file():
        raise SystemExit(f'No OBS profile under {root}; launch OBS once, close it, then rerun')
    basic, changed = load_ini(basic_path), []

    def put(section, key, value):
        if not basic.has_section(section):
            basic.add_section(section)
        if basic.get(section, key, fallback=None) != value:
            basic.set(section, key, value)
            changed.append(f'{section}.{key}')

    put('Output', 'FilenameFormatting', FILENAME_FORMAT)
    put('SimpleOutput', 'RecRBPrefix', REPLAY_PREFIX)  # Advanced mode reads the prefix from here too
    for key, value in REPLAY_BUFFER.items():
        put('SimpleOutput', key, value)
        put('AdvOut', key, value)
    if basic.get('SimpleOutput', 'RecQuality', fallback='Small') == 'Lossless':  # Lossless has no replay buffer
        put('SimpleOutput', 'RecQuality', 'HQ')

    device = vaapi_device(drm_root)
    encoder_path = profile_dir / 'recordEncoder.json'
    if device:
        put('Output', 'Mode', 'Advanced')
        put('AdvOut', 'RecType', 'Standard')
        put('AdvOut', 'RecEncoder', 'ffmpeg_vaapi_tex')
        put('AdvOut', 'RecFilePath', basic.get('SimpleOutput', 'FilePath', fallback=str(Path.home() / 'Videos')))
        put('AdvOut', 'RecFormat2', basic.get('AdvOut', 'RecFormat2', fallback='hybrid_mp4'))
        current = read_json(encoder_path)
        wanted = dict(current, vaapi_device=device, **VAAPI_SETTINGS)
        if wanted != current:
            replace(encoder_path, json.dumps(wanted, indent=4) + '\n')
            changed.append('recordEncoder.json')
    else:
        print('warn: no AMD/Intel GPU for VAAPI; keeping the current Simple-mode encoder')

    if [item for item in changed if item != 'recordEncoder.json']:
        buffer = StringIO()
        basic.write(buffer, space_around_delimiters=False)
        replace(basic_path, buffer.getvalue())

    ws_path = root / 'plugin_config/obs-websocket/config.json'
    current = read_json(ws_path)
    wanted = dict(current, server_enabled=True, auth_required=True, server_port=current.get('server_port', 4455))
    if not current.get('server_password'):
        wanted['server_password'] = secrets.token_urlsafe(24)
    ws_path.parent.mkdir(parents=True, exist_ok=True)
    if wanted != current:
        replace(ws_path, json.dumps(wanted, indent=4) + '\n', mode=0o600)
        changed.append('obs-websocket')
    os.chmod(ws_path, 0o600)
    return changed


def check(root, drm_root=DEFAULT_DRM):
    """True when configure() would change nothing. Works on a copy: never writes the real config."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / 'obs-studio'
        shutil.copytree(root, copy, symlinks=True, ignore=shutil.ignore_patterns('logs', 'profiler_data', 'crashes'))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return configure(copy, drm_root) == []
        except SystemExit:
            return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--config-root', type=Path, default=DEFAULT_ROOT)
    parser.add_argument('--check', action='store_true', help='exit 0 when already configured, 1 otherwise; writes nothing')
    args = parser.parse_args()
    if args.check:
        return 0 if check(args.config_root) else 1
    changed = configure(args.config_root)
    print('OBS instant replay configured: ' + (', '.join(changed) if changed else 'already up to date'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
