"""Build native SilentSDDM variants in an unprivileged staging directory."""
import argparse
import configparser
import io
import json
import os
import re
from pathlib import Path
import shutil

PIN = '8ba4a082409a65465b7221903e91cd4205cceb9c'
IDS = ('anime-sea', 'moon-wreck', 'berserk', 'rei')
OVERLAY = {
    'General': {'background-fill-mode': '"fill"', 'enable-animations': 'true'},
    'LockScreen': {'blur': '0', 'brightness': '-0.12', 'saturation': '0.0', 'input-keystroke': 'false'},
    'LockScreen.Clock': {'position': '"center-left"', 'color': '"#c0caf5"'},
    'LockScreen.Date': {'color': '"#c0caf5"'},
    'LoginScreen': {'blur': '0', 'brightness': '-0.12', 'saturation': '0.0'},
    'LoginScreen.LoginArea': {'position': '"left"', 'margin': '72'},
    'LoginScreen.LoginArea.PasswordInput': {
        'width': '320', 'height': '44', 'font-size': '16',
        'background-color': '"#1a1b26"', 'background-opacity': '0.92',
        'content-color': '"#c0caf5"', 'border-color': '"#7aa2f7"',
    },
    'LoginScreen.LoginArea.LoginButton': {
        'active-background-color': '"#7aa2f7"', 'active-content-color': '"#1a1b26"',
    },
    'LoginScreen.LoginArea.WarningMessage': {'error-color': '"#f7768e"'},
}

def compose(base, asset):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(base)
    for section, values in OVERLAY.items():
        if not parser.has_section(section):
            parser.add_section(section)
        parser[section].update(values)
    for section in ('LockScreen', 'LoginScreen'):
        parser[section]['background'] = json.dumps(asset)
        parser[section]['use-background-color'] = 'false'
    parser['General']['animated-background-placeholder'] = '""'
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()

def retarget(base, image, video):
    """Keep an upstream preset's look; only point its backgrounds at our ultrawide artwork."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(base)
    for section in ('General', 'LockScreen', 'LoginScreen'):
        if not parser.has_section(section):
            parser.add_section(section)
    for section in ('LockScreen', 'LoginScreen'):
        parser[section]['background'] = json.dumps(video)
    parser['General']['animated-background-placeholder'] = json.dumps(image)
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()

def render(asset):
    return compose('', asset)
def stage(repo, upstream, destination):
    repo, upstream, destination = map(Path, (repo, upstream, destination))
    base_config = (upstream / 'configs/rei.conf').read_text()
    metadata = (upstream / 'metadata.desktop').read_text()
    catalog = json.loads((repo / 'apps/screen-themes/catalog.json').read_text())
    if tuple(item['id'] for item in catalog) != IDS:
        raise ValueError('unexpected screen-theme catalog')
    for item in catalog:
        if 'config' in item and not re.fullmatch(r'[a-z0-9-]+', item['config']):
            raise ValueError('unsafe upstream config name')
        for key in ('source', 'video'):
            if key not in item:
                continue
            source = (repo / item[key]).resolve()
            source.relative_to(repo.resolve())
            if not source.is_file():
                raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    core = destination / 'silent-dotfiles-core'
    shutil.copytree(upstream, core, ignore=shutil.ignore_patterns(
        '.git', '.github', 'backgrounds', 'docs', 'install.sh', 'test.sh'))
    (core / 'backgrounds').mkdir()
    (core / '.dotfiles-managed').write_text(PIN + '\n')
    for item in catalog:
        target = destination / ('silent-dotfiles-' + item['id'])
        shutil.copytree(core, target, copy_function=os.link)
        asset = 'asset' + Path(item['source']).suffix.lower()
        shutil.copyfile(repo / item['source'], target / 'backgrounds' / asset)
        if 'config' in item:
            video = 'asset' + Path(item['video']).suffix.lower()
            shutil.copyfile(repo / item['video'], target / 'backgrounds' / video)
            base = (upstream / 'configs' / (item['config'] + '.conf')).read_text()
            (target / 'configs/dotfiles.conf').write_text(retarget(base, asset, video))
        else:
            (target / 'configs/dotfiles.conf').write_text(compose(base_config, asset))
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = lambda optionstr: optionstr
        parser.read_string(metadata)
        parser['SddmGreeterTheme']['Name'] = 'Silent — ' + item['label']
        parser['SddmGreeterTheme']['ConfigFile'] = 'configs/dotfiles.conf'
        parser['SddmGreeterTheme']['Screenshot'] = 'backgrounds/' + asset
        # Break the hardlink before modifying metadata belonging to one variant.
        (target / 'metadata.desktop').unlink()
        with (target / 'metadata.desktop').open('w') as handle:
            parser.write(handle)
    return destination

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--upstream', required=True, type=Path)
    parser.add_argument('--stage', required=True, type=Path)
    args = parser.parse_args()
    stage(args.repo, args.upstream, args.stage)
