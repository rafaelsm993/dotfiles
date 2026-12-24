import importlib.util
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WIN = ROOT / 'windows'
U = '{urn:schemas-microsoft-com:unattend}'
X = '{https://schneegans.de/windows/unattend-generator/}'
SCRIPTS = 'C:\\Windows\\Setup\\Scripts\\'


def load():
    spec = importlib.util.spec_from_file_location('build_unattend', WIN / 'build_unattend.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rows(name):
    lines = (WIN / name).read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith('#')]


class Unattend(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.vm = ET.fromstring(self.mod.render('ana', 's3cret<&', 'vm').encode())

    def test_answer_file_has_the_three_passes_and_short_commands(self):
        self.assertEqual([s.get('pass') for s in self.vm.findall(U + 'settings')],
                         ['windowsPE', 'specialize', 'oobeSystem'])
        for path in self.vm.iter(U + 'Path'):
            self.assertLessEqual(len(path.text), 259, path.text)  # Setup's limit for RunSynchronous
        self.assertEqual([c.text for c in self.vm.iter(U + 'CommandLine')],
                         [r'powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Windows\Setup\Scripts\first-logon.ps1'])

    def test_scripts_are_embedded_from_the_repo_files(self):
        files = {node.get('path'): node.text for node in self.vm.iter(X + 'File')}
        self.assertEqual(sorted(files), sorted(SCRIPTS + name for name in self.mod.EMBEDDED))
        for name in self.mod.EMBEDDED:
            self.assertEqual(files[SCRIPTS + name], (WIN / name).read_text(), name)
        self.assertEqual(self.vm.find(f'{X}Extensions/{X}ExtractScript').text, (WIN / 'extract.ps1').read_text())

    def test_vm_wipes_disk_0_but_a_pc_install_asks_which_disk(self):
        self.assertEqual(self.vm.find(f'.//{U}Disk/{U}WillWipeDisk').text, 'true')
        self.assertEqual(self.vm.find(f'.//{U}InstallTo/{U}DiskID').text, '0')
        pc = ET.fromstring(self.mod.render('ana', 'pw', 'pc').encode())
        self.assertIsNone(pc.find(f'.//{U}DiskConfiguration'))
        self.assertIsNone(pc.find(f'.//{U}InstallTo'))
        self.assertEqual(pc.find(f'.//{U}OSImage/{U}WillShowUI').text, 'Always')

    def test_the_password_lives_only_in_the_rendered_file(self):
        found = [v.text for v in self.vm.iter(U + 'Value') if v.text == 's3cret<&']
        self.assertEqual(len(found), 2)  # the account and its one automatic sign-in
        template = (WIN / 'autounattend.template.xml').read_text()
        self.assertEqual(re.findall(r'<Password><Value>([^<]*)</Value>', template), ['{{PASSWORD}}'] * 2)
        with self.assertRaises(ValueError):
            self.mod.render('ana', '', 'vm')

    def test_the_built_answer_file_is_private(self):
        with tempfile.TemporaryDirectory() as out:
            answer = self.mod.build(out, 'ana', 'pw', 'vm')
            self.assertEqual(stat.S_IMODE(answer.stat().st_mode), 0o600)

    def test_a_wim_over_4_gib_is_split_into_swm_parts(self):
        calls = []
        with tempfile.TemporaryDirectory() as tree:
            wim = Path(tree) / 'sources' / 'install.wim'
            wim.parent.mkdir()
            with open(wim, 'wb') as stream:
                stream.truncate(4 * 1024 ** 3)  # sparse: no real disk space
            self.assertTrue(self.mod.split_wim(tree, run=lambda argv, **kw: calls.append(argv)))
            self.assertFalse(wim.exists())
            small = Path(tree) / 'sources' / 'install.wim'
            small.write_bytes(b'wim')
            self.assertFalse(self.mod.split_wim(tree, run=lambda argv, **kw: calls.append(argv)))
        self.assertEqual(calls, [['wimlib-imagex', 'split', str(wim), str(wim.with_suffix('.swm')), '3800']])

    @unittest.skipUnless(shutil.which('xorriso') and shutil.which('7z'), 'needs xorriso and 7z')
    def test_the_merged_iso_has_the_answer_file_and_boots_without_a_key_press(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            src = work / 'src'
            (src / 'boot').mkdir(parents=True)
            (src / 'efi/microsoft/boot').mkdir(parents=True)
            (src / 'sources').mkdir()
            (src / 'boot/etfsboot.com').write_bytes(bytes(4096))
            (src / 'efi/microsoft/boot/efisys_noprompt.bin').write_bytes(bytes(1474560))
            (src / 'sources/install.wim').write_bytes(b'wim')
            source = work / 'Win11.iso'
            subprocess.run(['xorriso', '-as', 'mkisofs', '-quiet', '-J', '-r', '-o', str(source), str(src)], check=True)
            out = work / 'out'
            answer = self.mod.build(out, 'ana', 'pw', 'vm')
            image = self.mod.merge(source, out, answer)
            self.assertEqual(image, out / 'win11-unattended.iso')
            self.assertEqual(stat.S_IMODE(image.stat().st_mode), 0o600)  # holds the password
            self.assertFalse((out / '.win11-build').exists())
            listing = subprocess.run(['xorriso', '-indev', str(image), '-ls', '/', '/sources'],
                                     capture_output=True, text=True, check=True).stdout
            self.assertIn('autounattend.xml', listing)
            self.assertIn('install.wim', listing)
            boot = subprocess.run(['xorriso', '-indev', str(image), '-report_el_torito', 'plain'],
                                  capture_output=True, text=True, check=True)
            self.assertIn('efisys_noprompt.bin', boot.stdout + boot.stderr)


class Lists(unittest.TestCase):
    def test_store_essentials_are_never_removed(self):
        removed = set(rows('remove-appx.txt'))
        keep = {'Microsoft.DesktopAppInstaller', 'Microsoft.WindowsStore', 'Microsoft.WindowsTerminal',
                'Microsoft.SecHealthUI', 'Microsoft.GamingApp', 'Microsoft.XboxIdentityProvider'}
        self.assertFalse(keep & removed)
        self.assertIn('Microsoft.BingNews', removed)

    def test_apps_are_the_chosen_winget_ids(self):
        self.assertEqual(rows('apps.txt'), ['wez.wezterm', 'DEVCOM.JetBrainsMonoNerdFont', 'Vivaldi.Vivaldi',
                                            'Bitwarden.Bitwarden', 'Obsidian.Obsidian', 'Discord.Discord',
                                            'Spotify.Spotify', 'Valve.Steam'])

    def test_wsl_init_is_posix_sh_with_unix_line_ends(self):
        self.assertNotIn(b'\r', (WIN / 'wsl-init.sh').read_bytes())
        subprocess.run(['sh', '-n', str(WIN / 'wsl-init.sh')], check=True)

    def test_wsl_install_runs_the_same_one_line_start_as_linux(self):
        url = re.search(r'https://raw\.githubusercontent\.com/\S+/get\.sh', (ROOT / 'get.sh').read_text()).group(0)
        self.assertIn(url, (WIN / 'install-wsl.ps1').read_text())

    def test_windows_10_feel_tweaks_are_all_applied(self):
        logon = (WIN / 'first-logon.ps1').read_text()
        for marker in ('86ca1aa0-34aa-4e8b-a509-50c905bae2a2', "'TaskbarAl' 0",       # classic menu, left
                       "'HideFileExt' 0", "'Hidden' 1", "'LaunchTo' 1",                  # Explorer
                       "'MouseSpeed' '0'", "StickyKeys' 'Flags' '506'", "'AppCaptureEnabled' 0",  # gaming
                       "'RotatingLockScreenOverlayEnabled' 0", "'ScoobeSystemSettingEnabled' 0"):  # nags
            self.assertIn(marker, logon)
        machine = (WIN / 'specialize.ps1').read_text()
        self.assertIn("'AllowGameDVR' 0", machine)
        self.assertIn("'HiberbootEnabled' 0", machine)

    def test_registry_writes_never_recreate_an_existing_key(self):
        # New-Item -Force on an existing key empties it (e.g. all of Control Panel\Mouse).
        for name in ('specialize.ps1', 'first-logon.ps1'):
            text = (WIN / name).read_text()
            self.assertIn("if (-not (Test-Path -LiteralPath $path)) { New-Item -Path $path -Force | Out-Null }", text)
            self.assertEqual(text.count('New-Item -Path'), 1, name)


if __name__ == '__main__':
    unittest.main()
