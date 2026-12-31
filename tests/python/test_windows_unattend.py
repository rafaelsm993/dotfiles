import base64
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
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


    def test_vm_target_can_trust_the_hosts_ssh_key(self):
        # Test VMs only: the host runs checks over SSH. A real PC never gets an SSH server.
        key = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey host'
        vm = ET.fromstring(self.mod.render('user', 'pw', 'vm', ssh_pubkey=key))
        files = {f.get('path'): f.text for f in vm.iter(f'{X}File')}
        self.assertEqual(files[SCRIPTS + 'vm-ssh.key'], key + '\n')
        self.assertEqual(files[SCRIPTS + 'vm-ssh.ps1'], (WIN / 'vm-ssh.ps1').read_text())
        pc = ET.fromstring(self.mod.render('user', 'pw', 'pc', ssh_pubkey=key))
        self.assertFalse({SCRIPTS + 'vm-ssh.key', SCRIPTS + 'vm-ssh.ps1'} & {f.get('path') for f in pc.iter(f'{X}File')})
        script = (WIN / 'vm-ssh.ps1').read_text()
        for marker in ('OpenSSH.Server', 'administrators_authorized_keys', 'Set-Service sshd -StartupType Automatic',
                       'DefaultShell', '/inheritance:r',
                       # The capability is only InstallPending until a reboot: finish at the next boot.
                       'Register-ScheduledTask', '-AtStartup', 'Unregister-ScheduledTask',
                       # libvirt's network counts as "Public": open 22 on every profile (VM only).
                       'New-NetFirewallRule', '-LocalPort 22', '-Profile Any'):
            self.assertIn(marker, script)
        # Installing the OpenSSH capability during specialize hung setup at 58% (fresh install,
        # 2026-12-25): it runs at first logon, when Windows and its network are fully up.
        self.assertNotIn('vm-ssh.ps1', (WIN / 'specialize.ps1').read_text())
        logon = (WIN / 'first-logon.ps1').read_text()
        self.assertLess(logon.index(r'$dir\vm-ssh.ps1'), logon.index('winget.exe source update'))

    def test_developer_mode_never_recreates_the_appmodelunlock_key(self):
        # New-Item -Force on an existing registry key empties it (AppModelUnlock holds other policy values).
        for name in ('specialize.ps1', 'developer-mode.ps1'):
            self.assertNotIn("New-Item -Force 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AppModelUnlock'",
                             (WIN / name).read_text(), name)
            self.assertNotIn("New-Item -Force '$key'", (WIN / name).read_text(), name)

    def test_setup_no_longer_enables_wsl(self):
        special = (WIN / 'specialize.ps1').read_text()
        for feature in ('Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform'):
            self.assertNotIn(feature, special)


class Lists(unittest.TestCase):
    def test_windows_terminal_gets_a_fish_profile_in_tokyo_night(self):
        fragment = json.loads((ROOT / 'config/terminal/windows-terminal/dotfiles.json').read_text())
        profile = fragment['profiles'][0]
        self.assertEqual(profile['name'], 'Fish (dotfiles)')
        self.assertEqual(profile['guid'], '{9a0e6597-5e55-5cc8-b8aa-d697305da746}')
        self.assertEqual(profile['commandline'], 'C:\\msys64\\usr\\bin\\fish.exe -l')
        self.assertEqual(profile['font']['face'], 'JetBrainsMono Nerd Font')
        scheme = fragment['schemes'][0]
        self.assertEqual((profile['colorScheme'], scheme['name']), ('Tokyo Night', 'Tokyo Night'))
        colors = ('black red green yellow blue purple cyan white brightBlack brightRed brightGreen '
                  'brightYellow brightBlue brightPurple brightCyan brightWhite background foreground').split()
        self.assertFalse([c for c in colors if c not in scheme])   # fragments need the full colour table

    def test_herdr_config_is_linked_and_its_commands_run_under_cmd(self):
        rows = dict(tuple(part.strip() for part in line.split('|', 1))
                    for line in (ROOT / 'scripts/links-windows.txt').read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith('#'))
        # The file, not the folder: herdr writes its logs next to config.toml.
        self.assertEqual(rows['config/terminal/herdr/.config/herdr/config.toml'], '%APPDATA%/herdr/config.toml')
        toml = tomllib.loads((ROOT / 'config/terminal/herdr/.config/herdr/config.toml').read_text())
        commands = [k['command'] for k in toml['keys']['command']]
        # Windows runs key commands through cmd.exe /d /c, which has no `exec`.
        self.assertFalse([c for c in commands if c.startswith('exec ')], commands)


    def test_user_path_gets_msys2_and_local_bin_at_the_end(self):
        # herdr reads the Linux config as is: bare `fish` and `dotfiles-herdr-work` must resolve from
        # CreateProcessW and cmd.exe (fresh VM, 2026-12-30: "CreateProcessW fish … cannot find the file").
        ps = (WIN / 'user-path.ps1').read_text()
        self.assertIn(r"'C:\msys64\usr\bin'", ps)
        self.assertIn(r"Join-Path $env:USERPROFILE '.local\bin'", ps)
        self.assertIn("'DoNotExpandEnvironmentNames'", ps)     # keeps %USERPROFILE%-style entries as they are
        self.assertIn('-Type ExpandString', ps)
        self.assertIn('($parts + $missing)', ps)                # appended: Windows' own tools keep priority
        self.assertIn('SendMessageTimeout', ps)                 # new windows see the PATH without a sign-out

    def test_wizard_runs_from_cmd_like_on_linux(self):
        cmd = (WIN / 'bin/dotfiles-herdr-work.cmd').read_bytes().decode()
        self.assertEqual(cmd, '@py -3 "%USERPROFILE%\\Projects\\dotfiles\\config\\terminal\\herdr\\.local\\bin\\dotfiles-herdr-work" %*\r\n')
        rows = {}
        for line in (ROOT / 'scripts/links-windows.txt').read_text().splitlines():
            if line.strip() and not line.startswith('#'):
                src, dst = (part.strip() for part in line.split('|', 1))
                rows[src] = dst
        self.assertEqual(rows['windows/bin/dotfiles-herdr-work.cmd'], '%USERPROFILE%/.local/bin/dotfiles-herdr-work.cmd')
        self.assertEqual(rows['config/terminal/herdr/.local/bin/dotfiles-herdr-work'],
                         '%USERPROFILE%/.local/bin/dotfiles-herdr-work')   # fish's branch hook finds it there
    def test_windows_gets_developer_mode_for_config_symlinks(self):
        # MSYS=winsymlinks:nativestrict needs it: without it a normal (non-elevated) user cannot ln -s.
        marker = 'AllowDevelopmentWithoutDevLicense'
        self.assertIn(marker, (WIN / 'specialize.ps1').read_text())
        script = (WIN / 'developer-mode.ps1').read_text()
        for text in (marker, 'admin.ps1', 'Invoke-AsAdmin'):
            self.assertIn(text, script)

    def test_one_helper_asks_for_admin_rights(self):
        admin = (WIN / 'admin.ps1').read_text()
        for text in ('function Invoke-AsAdmin', '-Verb RunAs', 'WindowsBuiltInRole]::Administrator'):
            self.assertIn(text, admin)

    def test_ssh_agent_is_turned_on_once_and_survives_reboots(self):
        script = (WIN / 'ssh-agent.ps1').read_text()
        for text in ('admin.ps1', 'Invoke-AsAdmin', 'Set-Service ssh-agent -StartupType Automatic', 'Start-Service ssh-agent'):
            self.assertIn(text, script)

    def test_wezterm_on_windows_starts_msys2_fish(self):
        lua = (ROOT / 'config/terminal/wezterm/.config/wezterm/wezterm.lua').read_text()
        self.assertIn("config.default_prog = { 'C:/msys64/usr/bin/fish.exe', '-l' }", lua)
        self.assertIn("CHERE_INVOKING = '1'", lua)   # keep WezTerm's start folder
        self.assertIn("MSYS2_PATH_TYPE = 'inherit'", lua)   # Windows tools on fish's PATH
        self.assertNotIn("'wsl.exe'", lua)
        # Windows has TEMP/USERNAME, not TMPDIR/USER: the opacity file must still land somewhere real.
        self.assertIn("os.getenv 'TMPDIR' or os.getenv 'TEMP'", lua)
        self.assertIn("os.getenv 'USER' or os.getenv 'USERNAME'", lua)

    def test_a_windows_clone_keeps_lf_line_endings(self):
        # Git for Windows ships core.autocrlf=true: without this, fish/sh scripts check out with CRLF and
        # a trailing backslash no longer continues the line (fresh VM, 2026-12-25: lib.fish failed to parse).
        for path in ('scripts/lib.fish', 'bootstrap.sh', 'windows/bootstrap.ps1', 'config/shell/fish/.config/fish/config.fish'):
            out = subprocess.run(['git', '-C', str(ROOT), 'check-attr', 'eol', '--', path],
                                 capture_output=True, text=True, check=True).stdout
            self.assertTrue(out.strip().endswith('eol: lf'), out)

    def test_the_vm_drivers_install_without_a_trust_prompt(self):
        # spice-guest-tools.exe is unsigned, so trusting "its signer" trusted nothing and Windows asked
        # "install this device software? (Red Hat)" (fresh VM, 2026-12-28). Ship the drivers' cert instead:
        # the thumbprint the installed vioser/viostor/netkvm/balloon .cat files carry.
        self.assertIn('redhat-drivers.cer', load().EMBEDDED)
        pem = (WIN / 'redhat-drivers.cer').read_text()
        der = base64.b64decode(''.join(pem.strip().splitlines()[1:-1]))
        self.assertEqual(hashlib.sha1(der).hexdigest().upper(), '66ED6843B0F6DC9B636C6814E53A26983EF32B4E')
        logon = (WIN / 'first-logon.ps1').read_text()
        self.assertIn("redhat-drivers.cer", logon)
        self.assertIn("'TrustedPublisher', 'LocalMachine'", logon)
        self.assertNotIn('Get-AuthenticodeSignature $spice', logon)
        self.assertLess(logon.index('redhat-drivers.cer'), logon.index("Start-Process $spice"))

    def test_native_npm_modules_find_a_windows_python(self):
        # node-gyp only accepts a native Windows Python (MSYS2's doesn't count): without one the sf
        # plugin @ind-rcg/modeler-sfdx-cli-plugin failed "Could not find any Python" (fresh VM, 2026-12-30).
        ids = [l.strip() for l in (ROOT / 'scripts/winget-dev.txt').read_text().splitlines()
               if l.strip() and not l.startswith('#')]
        self.assertIn('Python.Python.3.13', ids)
        self.assertLess(ids.index('Python.Python.3.13'), ids.index('jdx.mise'))   # before sf plugins
        self.assertIn('case Python.Python.3.13; echo py',
                      (ROOT / 'scripts/bootstrap/phases/windows.fish').read_text())

    def test_a_click_in_the_first_logon_window_does_not_pause_it(self):
        # QuickEdit: one click in the console selects text and freezes the script until Esc
        # (fresh VM, 2026-12-28: the winget step sat paused). Off before any long step.
        logon = (WIN / 'first-logon.ps1').read_text()
        self.assertIn('SetConsoleMode', logon)
        self.assertIn('-bnot 0x40', logon)            # clear ENABLE_QUICK_EDIT_MODE
        self.assertIn('-bor 0x80', logon)             # ENABLE_EXTENDED_FLAGS, or the change is ignored
        self.assertLess(logon.index('SetConsoleMode'), logon.index('spice-guest-tools'))

    def test_first_logon_starts_the_native_bootstrap_not_wsl(self):
        # Native Windows replaces WSL: no Arch distro on a fresh install.
        logon = (WIN / 'first-logon.ps1').read_text()
        self.assertIn(r'$dir\bootstrap.ps1', logon)
        self.assertNotIn('install-wsl', logon)
        embedded = load().EMBEDDED
        self.assertIn('bootstrap.ps1', embedded)
        self.assertFalse({'install-wsl.ps1', 'wsl-init.sh'} & set(embedded))
        # The wizard needs a real terminal: WezTerm on a PC, Windows Terminal in a GPU-less VM.
        for marker in ("Manufacturer -match 'QEMU'", 'wt.exe', "'WezTerm\\wezterm.exe'"):
            self.assertIn(marker, logon)

    def test_rerunning_the_one_liner_updates_a_clean_clone(self):
        # Rerun on 2026-12-25 kept a stale clone (pre-.gitattributes, CRLF) and failed the same way again.
        ps = (WIN / 'bootstrap.ps1').read_text()
        self.assertIn('pull --ff-only', ps)
        self.assertIn('status --porcelain', ps)        # never touch a clone with local changes
        self.assertIn('-c core.autocrlf=false clone', ps)

    def test_windows_one_line_start_hands_off_to_the_same_bootstrap(self):
        ps = (WIN / 'bootstrap.ps1').read_text()
        for marker in ("'Git.Git', 'MSYS2.MSYS2'", "'MSYS2_PATH_TYPE', 'inherit', 'User'", 'winsymlinks:nativestrict',
                       'db_home: windows', 'pacman -S --needed --noconfirm fish python jq',
                       "Join-Path $env:USERPROFILE 'Projects\\dotfiles'", './bootstrap.sh'):
            self.assertIn(marker, ps)
        self.assertNotIn('\r', (WIN / 'bootstrap.ps1').read_bytes().decode())
        # MSYS2 runs its first-start setup (keyring, /dev, mtab) only when $HOME does not exist, which is
        # never true once HOME is set (Windows sshd sets it): run those scripts explicitly, first.
        self.assertLess(ps.index("& $bash -c 'for f in /etc/post-install/*.post; do . $f; done'"),
                        ps.index("pacman -Syu"))
        self.assertIn('etc\\pacman.d\\gnupg', ps)
        # irm | iex takes no arguments: automation (SSH checks, first logon) passes bootstrap.sh options here.
        self.assertIn('./bootstrap.sh $env:DOTFILES_BOOTSTRAP_ARGS', ps)
        # The bootstrap's own result is the script's result (a failed step must not look like success).
        self.assertTrue(ps.rstrip().endswith('exit $LASTEXITCODE'))


    def test_store_essentials_are_never_removed(self):
        removed = set(rows('remove-appx.txt'))
        keep = {'Microsoft.DesktopAppInstaller', 'Microsoft.WindowsStore', 'Microsoft.WindowsTerminal',
                'Microsoft.SecHealthUI', 'Microsoft.GamingApp', 'Microsoft.XboxIdentityProvider'}
        self.assertFalse(keep & removed)
        self.assertIn('Microsoft.BingNews', removed)

    def test_apps_are_the_chosen_winget_ids(self):
        self.assertEqual(rows('apps.txt'), ['wez.wezterm', 'DEVCOM.JetBrainsMonoNerdFont', 'Vivaldi.Vivaldi',
                                            'Bitwarden.Bitwarden', 'Obsidian.Obsidian', 'Discord.Discord',
                                            'Spotify.Spotify', 'Valve.Steam',
                                            'EpicGames.EpicGamesLauncher', 'Mozilla.Thunderbird',
                                            'Microsoft.PowerToys', 'RiotGames.LeagueOfLegends.BR'])

    def test_wsl_init_is_posix_sh_with_unix_line_ends(self):
        self.assertNotIn(b'\r', (WIN / 'wsl-init.sh').read_bytes())
        subprocess.run(['sh', '-n', str(WIN / 'wsl-init.sh')], check=True)

    def test_wsl_init_writes_the_bootstraps_own_wsl_conf(self):
        # A hand-written /etc/wsl.conf differs from the template, and the bootstrap's
        # wslconf step then refuses to touch it.
        init = (WIN / 'wsl-init.sh').read_text()
        self.assertTrue((ROOT / 'scripts/wsl.conf.template').is_file())
        self.assertIn('https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/scripts/wsl.conf.template', init)
        self.assertIn('s/__USER__/', init)
        self.assertNotIn('[boot]', init)

    def test_vms_get_the_spice_guest_tools_silently(self):
        logon = (WIN / 'first-logon.ps1').read_text()
        for marker in ("Manufacturer -match 'QEMU'",
                       'https://www.spice-space.org/download/windows/spice-guest-tools/spice-guest-tools-latest.exe',
                       "'TrustedPublisher', 'LocalMachine'", "-ArgumentList '/S' -Wait"):
            self.assertIn(marker, logon)

    def test_windows_terminal_opens_arch_with_the_nerd_font(self):
        wsl = (WIN / 'install-wsl.ps1').read_text()
        for marker in ("face = 'JetBrainsMono Nerd Font'", 'defaultProfile', 'commandline = "wsl.exe -d $distro --cd ~"',
                       "Start-Process wt.exe", "Manufacturer -match 'QEMU'", '-UseBasicParsing'):
            self.assertIn(marker, wsl)

    def test_powertoys_keybinds_mirror_the_hyprland_ones(self):
        # VK codes: Win 91, Shift 16, Alt 18; PowerToys stores a shortcut as 'mods;key'.
        keys = (WIN / 'keybinds.ps1').read_text()
        for original, meaning in (('91;32', 'Win+Space'), ('91;13', 'Win+Enter'), ('91;87', 'Win+W'),
                                  ('91;16;72', 'Win+Shift+H'), ('91;16;74', 'Win+Shift+J'),
                                  ('91;16;75', 'Win+Shift+K'), ('91;16;76', 'Win+Shift+L'),
                                  ('91;66', 'Win+B'), ('91;27', 'Win+Escape'), ('91;79', 'Win+O'),
                                  ('91;36', 'Win+Home'), ('91;16;86', 'Win+Shift+V'), ('91;16;70', 'Win+Shift+F')):
            self.assertIn(f"'{original}'", keys, meaning)
        for target in ("'91;18;32'", "'18;115'", "'91;37'", "'91;40'", "'91;38'", "'91;39'"):  # CmdPal, Alt+F4, snaps
            self.assertIn(target, keys)
        # Virtual desktops (Ctrl 17): Win+Ctrl+H/L previous/next, N new, W close
        for remap in ("'91;17;72'; to = '91;17;37'", "'91;17;76'; to = '91;17;39'",
                      "'91;17;78'; to = '91;17;68'", "'91;17;87'; to = '91;17;115'"):
            self.assertIn(remap, keys)
        self.assertIn('Keyboard Manager', keys)
        self.assertIn('LockWorkStation', keys)
        self.assertIn("Manufacturer -match 'QEMU'", keys)   # Win+Enter: WezTerm, or Windows Terminal in a VM
        self.assertIn('keybinds.ps1', load().EMBEDDED)
        self.assertIn('keybinds.ps1', (WIN / 'first-logon.ps1').read_text())
        self.assertIn('Microsoft.PowerToys', rows('apps.txt'))
        # PowerToys only remaps while it runs: it must start at every sign-in, not just once.
        self.assertIn(r"'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'", keys)
        self.assertIn("'PowerToys'", keys)

    def test_keyboard_manager_is_switched_on_even_on_a_fresh_powertoys(self):
        # A fresh PowerToys has no settings.json until its first start, so "turn Keyboard Manager on"
        # was skipped; PowerToys then wrote the module OFF (its default) and no shortcut worked
        # (fresh VM, 2026-12-30). Start it first, wait for the file, then switch the module on.
        keys = (WIN / 'keybinds.ps1').read_text()
        first_start = keys.index('Start-Process $powertoys')
        wait = keys.index('Test-Path $ptSettings', first_start)
        enable = keys.index("Add-Member 'Keyboard Manager' $true", wait)
        restart = keys.index('Start-Process $powertoys', enable)
        self.assertLess(first_start, restart)
        self.assertNotIn('if (Test-Path $ptSettings) {', keys)   # never skipped silently

    def test_wsl_install_runs_the_same_one_line_start_as_linux(self):
        url = re.search(r'https://raw\.githubusercontent\.com/\S+/get\.sh', (ROOT / 'get.sh').read_text()).group(0)
        self.assertIn(url, (WIN / 'install-wsl.ps1').read_text())

    def test_windows_10_feel_tweaks_are_all_applied(self):
        logon = (WIN / 'first-logon.ps1').read_text()
        for marker in ('86ca1aa0-34aa-4e8b-a509-50c905bae2a2', "'TaskbarAl' 0",       # classic menu, left
                       "'HideFileExt' 0", "'Hidden' 1", "'LaunchTo' 1",                  # Explorer
                       "'MouseSpeed' '0'", "StickyKeys' 'Flags' '506'", "'AppCaptureEnabled' 0",  # gaming
                       "'RotatingLockScreenOverlayEnabled' 0", "'ScoobeSystemSettingEnabled' 0",  # nags
                       "'AppsUseLightTheme' 0", "'SystemUsesLightTheme' 0",              # dark mode
                       "'SearchboxTaskbarMode' 0"):                                      # no taskbar search box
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


spec_wt = importlib.util.spec_from_file_location('wt_settings', WIN / 'wt-settings.py')


class WindowsTerminalSettings(unittest.TestCase):
    def setUp(self):
        self.wt = importlib.util.module_from_spec(spec_wt)
        spec_wt.loader.exec_module(self.wt)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'settings.json'

    def test_fish_becomes_default_and_ctrl_v_reaches_nvim_once(self):
        self.path.write_text(json.dumps({'defaultProfile': '{x}', 'profiles': {'list': []}}), encoding='utf-8')
        for _ in range(2):
            self.assertEqual(self.wt.main(str(self.path)), 0)
        data = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(data['defaultProfile'], '{9a0e6597-5e55-5cc8-b8aa-d697305da746}')
        # Windows Terminal docs: {"id": null, "keys": ...} unbinds a key.
        self.assertEqual(data['keybindings'], [{'id': None, 'keys': 'ctrl+v'}])
        self.assertEqual(data['profiles'], {'list': []})

    def test_missing_settings_is_left_for_later(self):
        self.assertEqual(self.wt.main(str(self.path)), 0)
        self.assertFalse(self.path.exists())

    def test_settings_with_comments_are_never_rewritten(self):
        text = '{\n  // mine\n  "defaultProfile": "{x}"\n}\n'
        self.path.write_text(text, encoding='utf-8')
        self.assertEqual(self.wt.main(str(self.path)), 0)
        self.assertEqual(self.path.read_text(encoding='utf-8'), text)


if __name__ == '__main__':
    unittest.main()
