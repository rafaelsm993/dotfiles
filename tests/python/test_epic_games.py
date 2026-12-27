"""Epic Games: the official launcher on both OSes (Epic's Linux AppImage, winget on Windows)."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
URL = 'https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage'


def rows(path):
    return [line.strip() for line in (ROOT / path).read_text().splitlines()
            if line.strip() and not line.strip().startswith('#')]


class EpicGames(unittest.TestCase):
    def test_linux_gets_the_official_appimage(self):
        epic = [r.split('|') for r in rows('scripts/appimages-desktop.txt') if r.startswith('EpicGamesLauncher|')]
        self.assertEqual(len(epic), 1)
        self.assertEqual(epic[0][1:4], [URL, '-x86_64.AppImage', 'Game'])

    def test_sign_in_link_returns_to_the_launcher(self):
        # Epic signs in through the browser, which hands back a com.epicgames.launcher:// link.
        self.assertIn('epicgameslauncher.desktop|x-scheme-handler/com.epicgames.launcher',
                      rows('scripts/mimeapps-desktop.txt'))

    def test_no_third_party_launcher(self):
        self.assertNotIn('com.heroicgameslauncher.hgl', rows('scripts/flatpak-desktop.txt'))
        self.assertNotIn('lutris', rows('scripts/packages-desktop.txt'))

    def test_windows_keeps_the_official_launcher(self):
        self.assertIn('EpicGames.EpicGamesLauncher', rows('windows/apps.txt'))


if __name__ == '__main__':
    unittest.main()
