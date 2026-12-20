"""VLC is the declared desktop media player, applied through the existing MIME phase."""
import configparser
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
CORE = {'video/mp4', 'video/x-matroska', 'video/webm', 'audio/mpeg', 'audio/flac', 'audio/ogg'}


def entries(name):
    lines = (ROOT / 'scripts' / name).read_text().splitlines()
    return [line.split('#', 1)[0].strip() for line in lines if line.split('#', 1)[0].strip()]


def mime_defaults():
    defaults = {}
    for line in entries('mimeapps-desktop.txt'):
        app, mimes = line.split('|', 1)
        for mime in mimes.split():
            defaults.setdefault(mime, []).append(app)
    return defaults


class MediaPlayerDefault(unittest.TestCase):
    def test_vlc_is_bootstrapped_on_desktop(self):
        self.assertIn('vlc', entries('packages-desktop.txt'))

    def test_every_desktop_package_resolves_in_sync_db(self):
        if shutil.which('pacman') is None:
            self.skipTest('pacman unavailable')
        names = entries('packages-desktop.txt')
        result = subprocess.run(['pacman', '-Si', '--', *names], capture_output=True, text=True)
        unknown = re.findall(r"package '([^']+)' was not found", result.stderr)
        self.assertEqual(unknown, [])

    def test_vlc_owns_common_audio_and_video_types(self):
        defaults = mime_defaults()
        for mime in CORE:
            self.assertEqual(defaults.get(mime), ['vlc.desktop'], mime)

    def test_no_type_has_two_competing_defaults(self):
        self.assertEqual({m: a for m, a in mime_defaults().items() if len(a) > 1}, {})

    def test_declared_types_are_ones_vlc_actually_handles(self):
        desktop = Path('/usr/share/applications/vlc.desktop')
        if not desktop.is_file():
            self.skipTest('vlc not installed on this host yet')
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(desktop)
        handled = set(filter(None, parser['Desktop Entry']['MimeType'].split(';')))
        declared = {m for m, apps in mime_defaults().items() if apps == ['vlc.desktop']}
        self.assertEqual(declared - handled, set())


if __name__ == '__main__':
    unittest.main()
