"""Guided fresh-machine setup: where am I installing (PC / VM / WSL), the
test-VM guest phase, and the one-line start that finds the FILES drive."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / 'scripts/bootstrap'
sys.path.insert(0, str(BOOT))
sys.dont_write_bytecode = True

import setup  # noqa: E402
import setup_tasks  # noqa: E402
import setup_ui  # noqa: E402


def fake_bin(root, scripts):
    folder = Path(root) / 'bin'
    folder.mkdir(exist_ok=True)
    for name, body in scripts.items():
        path = folder / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)
    return folder


class DetectMachine(unittest.TestCase):
    def detect(self, version, virt):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'version'
            path.write_text(version)
            return setup.detect_machine(path, virt=lambda: virt)

    def test_wsl_kernel_wins(self):
        self.assertEqual(self.detect('Linux 6.6 microsoft-standard-WSL2', 'none'), 'wsl')

    def test_hypervisor_means_vm(self):
        self.assertEqual(self.detect('Linux 7.3 cachyos', 'kvm'), 'vm')

    def test_bare_metal_is_pc(self):
        self.assertEqual(self.detect('Linux 7.3 cachyos', 'none'), 'pc')
        self.assertEqual(self.detect('Linux 7.3 cachyos', ''), 'pc')

    def test_machine_maps_to_profile(self):
        self.assertEqual(setup.MACHINES, {'pc': 'desktop', 'vm': 'desktop', 'wsl': 'wsl', 'windows': 'windows'})

    def test_msys2_is_windows(self):
        # MSYS2 has no systemd-detect-virt: windows must be decided before virt() runs.
        def no_virt():
            raise AssertionError('virt() called on windows')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'version'
            path.write_text('MSYS_NT-10.0-26300 version 3.6.5-22c95533.x86_64')
            self.assertEqual(setup.detect_machine(path, virt=no_virt), 'windows')

    def test_profile_flag_accepts_windows(self):
        self.assertIn('windows', setup.registry.PROFILES)


class WindowsCatalog(unittest.TestCase):
    def test_windows_lists_its_winget_tools_and_no_pacman(self):
        items = {item['id']: item for item in setup.catalog(ROOT, 'windows')}
        self.assertTrue(items['package:winget:Git.Git']['required'])
        self.assertEqual(items['package:winget:MSYS2.MSYS2']['phase'], 'winget')
        self.assertFalse([i for i in items if i.startswith('package:pacman:')])

    def test_windows_tools_need_nothing_the_windows_catalog_lacks(self):
        items = setup.catalog(ROOT, 'windows')
        ids = {i['id'] for i in items}
        self.assertTrue([i for i in items if i['id'].startswith('tool:npm:')], 'npm globals offered on windows')
        missing = {(i['id'], r) for i in items for r in i['requires'] if r not in ids}
        self.assertEqual(missing, set())

    def test_windows_offers_hermes_off_by_default(self):
        item = next(x for x in setup.catalog(ROOT, 'windows') if x['id'] == 'feature:hermes')
        self.assertFalse(item['default'])

    def test_tauri_prerequisites_are_always_installed(self):
        items = {i['id']: i for i in setup.catalog(ROOT, 'windows')}
        for name in ('Rustlang.Rustup', 'Microsoft.VisualStudio.2022.BuildTools', 'Microsoft.EdgeWebView2Runtime', 'Google.AndroidStudio'):
            self.assertTrue(items['package:winget:' + name]['required'], name)

    def test_windows_offers_public_projects_and_your_repos(self):
        ids = {item['id'] for item in setup.catalog(ROOT, 'windows')}
        for identifier in ('feature:projects', 'project:sf-neovim-dx', 'project:tauri-app', 'feature:repos'):
            self.assertIn(identifier, ids)


class VmGuestCatalog(unittest.TestCase):
    def test_desktop_offers_vm_guest_off_by_default(self):
        item = next(x for x in setup.catalog(ROOT, 'desktop') if x['id'] == 'feature:vmguest')
        self.assertFalse(item['default'])
        self.assertEqual(item['phase'], 'vmguest')

    def test_wsl_has_no_vm_guest(self):
        self.assertNotIn('feature:vmguest', {x['id'] for x in setup.catalog(ROOT, 'wsl')})

    def test_backend_knows_the_opt_in_phase(self):
        backend = setup.backend_inputs(ROOT, 'desktop')
        self.assertIn('vmguest', backend['phases'])
        self.assertIn('vmguest', backend['optins'])
        self.assertEqual(setup_tasks.MODULES['vmguest'], 'desktop')
        self.assertEqual(setup_tasks.OWNERS['vmguest'], 'feature:vmguest')


def catalog_items(profile):
    def item(identifier, **extra):
        return dict(id=identifier, label=identifier, kind=identifier.split(':')[0], default=True,
                    required=False, requires=[], **extra)
    rows = [item('package:fish'), item('config:shell/fish')]
    if profile == 'desktop':
        rows.append(dict(item('feature:vmguest'), default=False))
    return rows


def resolve(items, choices):
    return {'selected': [x['id'] for x in items if choices.get(x['id'], x['default'])]}


class MachinePage(unittest.TestCase):
    def model(self, machine='vm'):
        loaded = []
        model = setup_ui.WizardModel(catalog_items('desktop'), resolve, repo='/r', profile='desktop',
                                     machine=machine, catalog_loader=lambda p: loaded.append(p) or catalog_items(p))
        return model, loaded

    def test_first_page_asks_where_and_marks_detection(self):
        model, _ = self.model('vm')
        rows = {r['id']: r['label'] for r in model.rows()}
        self.assertIn('machine:pc', rows)
        self.assertIn('machine:wsl', rows)
        self.assertIn('(detected)', rows['machine:vm'])
        self.assertNotIn('(detected)', rows['machine:pc'])
        self.assertFalse(any(key.startswith('profile:') for key in rows))

    def test_detected_vm_preselects_guest_tools(self):
        model, _ = self.model('vm')
        self.assertIn('feature:vmguest', model.selected())
        self.assertTrue(model.is_selected('machine:vm'))

    def test_choosing_pc_drops_guest_tools_and_keeps_desktop(self):
        model, loaded = self.model('vm')
        model.toggle('machine:pc')
        self.assertEqual((model.machine, model.profile), ('pc', 'desktop'))
        self.assertNotIn('feature:vmguest', model.selected())
        self.assertEqual(loaded, [])

    def test_choosing_wsl_switches_catalog(self):
        model, loaded = self.model('pc')
        model.toggle('machine:wsl')
        self.assertEqual((model.machine, model.profile, loaded), ('wsl', 'wsl', ['wsl']))

    def test_windows_offers_only_itself(self):
        # Fresh VM, 2026-12-25: the wizard on MSYS2 listed only Linux machines; each one switched the
        # catalog to desktop/wsl steps, which can't run on Windows.
        loaded = []
        model = setup_ui.WizardModel(catalog_items('desktop'), resolve, repo='/r', profile='windows',
                                     machine='windows', catalog_loader=lambda p: loaded.append(p) or catalog_items(p))
        machines = [r for r in model.rows() if r['id'].startswith('machine:')]
        self.assertEqual([r['id'] for r in machines], ['machine:windows'])
        self.assertIn('(detected)', machines[0]['label'])
        self.assertTrue(model.is_selected('machine:windows'))
        model.toggle('machine:windows')
        self.assertEqual((model.machine, model.profile, loaded), ('windows', 'windows', []))

    def test_linux_never_offers_windows(self):
        model, _ = self.model('pc')
        self.assertNotIn('machine:windows', [r['id'] for r in model.rows()])

    def test_enter_on_machine_row_selects_it_and_decision_records_it(self):
        model, _ = self.model('pc')
        model.cursor = [r['id'] for r in model.rows()].index('machine:vm')
        self.assertIsNone(model.key('ENTER'))
        self.assertEqual(model.decision('save')['machine'], 'vm')
        self.assertIn('feature:vmguest', model.decision('save')['selected'])


class VimMotions(unittest.TestCase):
    def model(self):
        rows = [dict(id=f'package:p{i}', label=f'p{i}', kind='package', default=True, required=False, requires=[])
                for i in range(30)]
        rows += [dict(id='config:shell/fish', label='fish', kind='config', default=True, required=False, requires=[])]
        rows += [dict(id='app:a', label='a', kind='app', default=True, required=False, requires=[]),
                 dict(id='feature:projects', label='projects', kind='feature', default=True, required=False, requires=[])]
        model = setup_ui.WizardModel(rows, resolve, repo='/r', profile='desktop')
        model.page = 1
        return model

    def test_j_k_g_G_and_half_pages(self):
        model = self.model()
        model.key('j'); model.key('j'); model.key('k')
        self.assertEqual(model.cursor, 1)
        model.key('G')
        self.assertEqual(model.cursor, 29)
        model.key('g')
        self.assertEqual(model.cursor, 0)
        model.key('CTRL_D')
        self.assertEqual(model.cursor, 10)
        model.key('CTRL_U')
        self.assertEqual(model.cursor, 0)

    def test_l_next_page_h_previous(self):
        model = self.model()
        model.key('l')
        self.assertEqual(model.page, 2)
        model.key('h')
        self.assertEqual(model.page, 1)

    def test_o_toggles_a_group_and_h_l_always_change_page(self):
        model = self.model()
        model.page = 3
        self.assertEqual(model.rows()[0]['id'], 'group:shell')
        model.key('o')
        self.assertEqual((model.page, model.expanded), (3, {'shell'}))
        model.key('o')
        self.assertEqual((model.page, model.expanded), (3, set()))
        model.key('l')
        self.assertEqual((model.page, model.expanded), (4, set()))
        model.page, model.cursor = 3, 0
        model.key('h')
        self.assertEqual(model.page, 2)

    def test_o_does_nothing_on_a_normal_row(self):
        model = self.model()
        before = model.selected()
        model.key('o')
        self.assertEqual((model.page, model.selected()), (1, before))

    def test_menus_take_j_k_l(self):
        self.assertEqual(setup_ui.menu_key('j', 0, 3), (1, None))
        self.assertEqual(setup_ui.menu_key('k', 1, 3), (0, None))
        self.assertEqual(setup_ui.menu_key('G', 0, 3), (2, None))
        self.assertEqual(setup_ui.menu_key('l', 2, 3), (2, 2))
        self.assertEqual(setup_ui.menu_key('q', 1, 3), (1, 'save'))

    def test_footer_teaches_the_vim_keys(self):
        for text in ('j/k', 'g/G', 'h/l', 'Space', 'o open/close group'):
            self.assertIn(text, setup_ui.FOOTER)


class OnlyOptionalPackages(unittest.TestCase):
    def test_platform_page_lists_only_what_space_can_toggle(self):
        def item(identifier, required):
            return dict(id=identifier, label=identifier, kind=identifier.split(':')[0], default=True,
                        required=required, requires=[])
        rows = [item('package:pacman:fish', True), item('package:pacman:git', True),
                item('package:pacman:vlc', False), item('tool:npm:prettier', False)]
        model = setup_ui.WizardModel(rows, resolve, repo='/r', profile='desktop')
        model.page = 1
        ids = [r['id'] for r in model.rows()]
        self.assertEqual(ids[:2], ['package:pacman:vlc', 'tool:npm:prettier'])
        self.assertEqual(ids[2], 'info:required')
        self.assertIn('2 required packages', model.rows()[2]['label'])
        model.cursor = 2
        before = model.selected()
        model.key('SPACE')
        self.assertEqual(model.selected(), before)
        self.assertIn('package:pacman:fish', model.decision('start')['selected'])

    def test_real_desktop_catalog_hides_required_packages(self):
        model = setup_ui.WizardModel(setup.catalog(ROOT, 'desktop'), setup.resolve, repo=str(ROOT), profile='desktop')
        model.page = 1
        shown = [r for r in model.rows() if not r['id'].startswith('info:')]
        self.assertTrue(shown)
        self.assertFalse([r['id'] for r in shown if r['required']])


class WelcomeAndResumePage(unittest.TestCase):
    def model(self, **kw):
        return setup_ui.WizardModel(catalog_items('desktop'), resolve, repo='/r', profile='desktop',
                                    catalog_loader=catalog_items, **kw)

    def test_enter_or_l_on_a_machine_picks_it_and_moves_on(self):
        for key in ('ENTER', 'l'):
            model = self.model()
            ids = [r['id'] for r in model.rows()]
            model.cursor = ids.index('machine:vm')
            self.assertIsNone(model.key(key))
            self.assertEqual((model.machine, model.page), ('vm', 1), key)

    def test_quitting_remembers_the_page(self):
        model = self.model()
        model.page = 3
        self.assertEqual(model.key('q')['page'], 3)

    def test_resume_row_returns_to_the_saved_page(self):
        model = self.model(existing_run=True, resume_page=4)
        self.assertEqual(model.rows()[model.cursor]['id'], 'action:resume')
        model.key('ENTER')
        self.assertEqual(model.page, 4)

    def test_resume_flag_reopens_the_page_where_you_quit(self):
        import setup_entry
        from unittest.mock import patch as mock
        pages = []

        def quit_on_page_3(model):
            model.page = 3
            return model.key('q')

        def look(model):
            pages.append(model.page)
            return model.key('q')
        with tempfile.TemporaryDirectory() as tmp, mock.dict(os.environ, {'XDG_STATE_HOME': tmp}):
            setup_entry.interactive_setup(ROOT, 'desktop', wizard=quit_on_page_3)
            setup_entry.interactive_setup(ROOT, 'desktop', resume=True, wizard=look)
        self.assertEqual(pages, [3])


class CleanupPage(unittest.TestCase):
    def model(self, installed):
        def item(identifier, **extra):
            return dict(dict(id=identifier, label=identifier, kind=identifier.split(':')[0], default=True,
                             required=False, requires=[]), **extra)
        rows = [item('feature:cleanup'), item('remove:firefox', requires=['feature:cleanup']),
                item('remove:flameshot', requires=['feature:cleanup']),
                item('feature:hermes', default=False), item('feature:loginactivate', default=False)]
        model = setup_ui.WizardModel(rows, resolve, repo='/r', profile='desktop',
                                     installed=lambda name: name in installed)
        model.page = setup_ui.PAGES.index('Remove apps and extras')
        return model

    def test_only_installed_apps_are_offered_for_removal(self):
        ids = [r['id'] for r in self.model({'firefox'}).rows()]
        self.assertIn('remove:firefox', ids)
        self.assertNotIn('remove:flameshot', ids)

    def test_uninstalled_listed_apps_are_not_selected(self):
        decision = self.model({'firefox'}).decision('start')
        self.assertIn('remove:firefox', decision['selected'])
        self.assertNotIn('remove:flameshot', decision['selected'])

    def test_nothing_installed_says_so_and_hides_the_switches(self):
        rows = self.model(set()).rows()
        ids = [r['id'] for r in rows]
        self.assertNotIn('feature:cleanup', ids)
        self.assertNotIn('action:confirm-cleanup', ids)
        self.assertTrue(any('Nothing to remove' in r['label'] for r in rows))

    def test_every_row_says_what_it_does(self):
        labels = {r['id']: r['label'] for r in self.model({'firefox'}).rows()}
        self.assertIn('Vivaldi', labels['remove:firefox'])
        self.assertIn('backup', labels['feature:hermes'])
        self.assertIn('nothing is removed', labels['feature:hermes'])
        self.assertIn('login screen', labels['feature:loginactivate'])
        self.assertIn('personal files', labels['action:confirm-cleanup'])
        headers = [r['label'] for r in self.model({'firefox'}).rows() if r['id'].startswith('info:')]
        self.assertTrue(any(h.startswith('REMOVE') for h in headers))
        self.assertTrue(any(h.startswith('EXTRAS') for h in headers))

    def test_every_listed_removal_has_a_reason(self):
        for name in setup.read_rows(ROOT / 'scripts/remove-desktop.txt'):
            self.assertIn(name, setup_ui.REMOVAL_REASONS)


class WizardPalette(unittest.TestCase):
    EXPORT = 'local primary = "rgb(72981b)"\nlocal surface = "rgb(ecf7d4)"\nlocal on_surface = "rgb(1a1b18)"\n' \
             'local secondary = "rgb(35961d)"\nlocal error = "rgb(fd4663)"\n'

    def test_published_palette_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'dotfiles-palette.json').write_text(
                '{"mode":"noctalia","surface":"#101010","on_surface":"#eeeeee","primary":"#ff8800","secondary":"#00ff88","error":"#ff0000"}')
            palette = setup_ui.load_palette(runtime=tmp, home=tmp)
        self.assertEqual((palette['mode'], palette['primary']), ('noctalia', '#ff8800'))

    def test_live_noctalia_export_before_bootstrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.config/hypr').mkdir(parents=True)
            Path(tmp, '.config/hypr/noctalia.lua').write_text(self.EXPORT)
            Path(tmp, 'noctalia-wayland-0.sock').touch()
            palette = setup_ui.load_palette(runtime=tmp, home=tmp)
        self.assertEqual((palette['mode'], palette['primary'], palette['surface']), ('noctalia', '#72981b', '#ecf7d4'))

    def test_tokyo_night_without_a_running_noctalia(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '.config/hypr').mkdir(parents=True)
            Path(tmp, '.config/hypr/noctalia.lua').write_text(self.EXPORT)
            palette = setup_ui.load_palette(runtime=tmp, home=tmp)
        self.assertEqual(palette, setup_ui.TOKYO_NIGHT)

    def test_nearest_xterm_256_colour(self):
        self.assertEqual(setup_ui.xterm256('#000000'), 16)
        self.assertEqual(setup_ui.xterm256('#ffffff'), 231)
        self.assertEqual(setup_ui.xterm256('#ff0000'), 196)
        self.assertEqual(setup_ui.xterm256('#7aa2f7'), 111)


class ResumeOpensReview(unittest.TestCase):
    def test_resume_shows_the_review_page_with_saved_choices_then_runs(self):
        import setup_entry
        from setup_state import Journal, new_state
        from unittest.mock import patch as mock_env
        with tempfile.TemporaryDirectory() as tmp, mock_env.dict(os.environ, {'XDG_STATE_HOME': tmp}):
            items = setup.catalog(ROOT, 'desktop')
            chosen = setup.resolve(items, {'feature:vmguest': True})['selected']
            journal = Journal()
            with journal.locked():
                journal.save(new_state(ROOT, 'desktop', chosen))
            seen, ran = {}, []

            def wizard(model):
                seen.update(page=model.page, machine=model.machine, selected=model.selected())
                return model.decision('start')
            code = setup_entry.interactive_setup(ROOT, 'wsl', resume=True, wizard=wizard,
                                                 executor=lambda *a: ran.append(a[2]['profile']) or 0)
        self.assertEqual(code, 0)
        self.assertEqual(seen['page'], len(setup_ui.PAGES) - 1)
        self.assertEqual(seen['machine'], 'vm')
        self.assertEqual(seen['selected'], set(chosen))
        self.assertEqual(ran, ['desktop'])


class CtrlCAnywhere(unittest.TestCase):
    def test_interrupted_step_resumes_where_it_stopped(self):
        from setup_state import Journal, Runner, Task, new_state
        with tempfile.TemporaryDirectory() as tmp:
            done, interrupted = set(), []
            tasks = [Task(name, (name,), lambda name=name: name in done) for name in ('a', 'b', 'c')]

            def backend(argv):
                if argv[0] == 'b' and not interrupted:
                    interrupted.append(True)
                    raise KeyboardInterrupt
                done.add(argv[0])
                return 0
            journal = Journal(Path(tmp))
            with journal.locked():
                data = new_state(ROOT, 'desktop', ['package:pacman:fish'])
                self.assertEqual(Runner(journal, data, backend=backend).run(tasks), 130)
                saved = journal.load(ROOT)
                self.assertEqual(saved['tasks']['a']['status'], 'done')
                self.assertEqual((saved['tasks']['b']['status'], saved['tasks']['b']['error']), ('pending', 'interrupted'))
                self.assertEqual(Runner(journal, saved, backend=backend).run(tasks), 0)
            self.assertEqual(done, {'a', 'b', 'c'})

    def test_ctrl_c_outside_a_step_saves_and_exits_cleanly(self):
        import setup_entry
        from setup_state import Journal
        from unittest.mock import patch as mock
        with tempfile.TemporaryDirectory() as tmp, mock.dict(os.environ, {'XDG_STATE_HOME': tmp}):
            def executor(*args):
                raise KeyboardInterrupt  # e.g. while exporting the selection
            code = setup_entry.interactive_setup(ROOT, 'desktop', wizard=lambda m: m.decision('start'),
                                                 executor=executor)
            self.assertEqual(code, 130)
            self.assertIsNotNone(Journal().load(ROOT))
            ran = []
            code = setup_entry.interactive_setup(ROOT, 'desktop', resume=True, wizard=lambda m: m.decision('start'),
                                                 executor=lambda *a: ran.append(1) or 0)
            self.assertEqual((code, ran), (0, [1]))

    def test_main_never_prints_a_traceback_on_ctrl_c(self):
        import io
        from contextlib import redirect_stderr
        from unittest.mock import patch as mock
        import setup_entry
        err = io.StringIO()
        with mock.object(setup_entry, 'interactive_setup', side_effect=KeyboardInterrupt), \
                mock.object(sys.stdin, 'isatty', return_value=True), \
                mock.object(sys.stdout, 'isatty', return_value=True), redirect_stderr(err):
            code = setup.main(['wizard', '--machine', 'pc'])
        self.assertEqual(code, 130)
        self.assertIn('./bootstrap.sh --resume', err.getvalue())


class FilesDrive(unittest.TestCase):
    def report(self, *, present=True, fstype='btrfs', targets='', writable=True, folders=('Projects', 'Apps', 'Backups')):
        with tempfile.TemporaryDirectory() as tmp:
            labels = Path(tmp, 'by-label')
            labels.mkdir()
            if present:
                Path(labels, 'FILES').touch()
            mount = Path(tmp, 'mnt')
            mount.mkdir()
            for name in folders:
                (mount / name).mkdir()

            def run(argv):
                return {'lsblk': fstype, 'findmnt': targets.replace('MNT', str(mount))}[argv[0]]
            row = f'LABEL=FILES|{mount}|btrfs|rw|Apps'
            return setup.drive_report(row, by_label=labels, run=run,
                                      writable=lambda path: writable)

    def test_absent_drive_means_home_folder(self):
        state, text = self.report(present=False)
        self.assertEqual(state, 'absent')
        self.assertIn('home', text)

    def test_wrong_filesystem_is_refused(self):
        state, text = self.report(fstype='ext4')
        self.assertEqual(state, 'wrong-fs')
        self.assertIn('ext4', text)

    def test_unmounted_drive_will_be_mounted(self):
        self.assertEqual(self.report()[0], 'unmounted')

    def test_mounted_elsewhere_is_reported(self):
        state, text = self.report(targets='/run/media/user/FILES')
        self.assertEqual(state, 'elsewhere')
        self.assertIn('/run/media/user/FILES', text)

    def test_read_only_mount_is_reported(self):
        self.assertEqual(self.report(targets='MNT', writable=False)[0], 'readonly')

    def test_healthy_drive_lists_missing_folders(self):
        state, text = self.report(targets='MNT', folders=('Projects',))
        self.assertEqual(state, 'ok')
        self.assertIn('Apps', text)
        self.assertIn('created by the setup', text)

    def test_welcome_page_shows_the_drive_check(self):
        model = setup_ui.WizardModel(catalog_items('desktop'), resolve, repo='/r', profile='desktop',
                                     drive=('unmounted', 'FILES drive found, not mounted'))
        self.assertEqual(model.drive[0], 'unmounted')


class LocalBinOnPath(unittest.TestCase):
    def test_wizard_sees_tools_installed_into_local_bin(self):
        self.assertEqual(setup.with_local_bin('/usr/bin:/bin', '/home/u'), '/home/u/.local/bin:/usr/bin:/bin')
        self.assertEqual(setup.with_local_bin('/home/u/.local/bin:/usr/bin', '/home/u'), '/home/u/.local/bin:/usr/bin')


class VmGuestPhase(unittest.TestCase):
    def test_dry_run_opens_ssh_only_to_the_host_gateway(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = fake_bin(tmp, {
                'ip': 'echo "default via 192.168.122.1 dev enp1s0 proto dhcp src 192.168.122.110"',
                'systemctl': 'case "$*" in *ufw*) exit 0;; *) exit 1;; esac',
                'pacman': 'exit 1',
                'sudo': 'echo "sudo must not run in dry-run" >&2; exit 99',
            })
            script = (f'set -g REPO_ROOT {ROOT}; source {ROOT}/scripts/lib.fish; '
                      f'source {BOOT}/phases/desktop.fish; set -g DOTFILES_DRY_RUN 1; phase_vmguest')
            result = subprocess.run(['fish', '--no-config', '-c', script], text=True, capture_output=True,
                                    env=dict(os.environ, PATH=f'{folder}:/usr/bin:/bin'))
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertNotIn('must not run', out)
        self.assertIn('would run: sudo pacman -S --needed --noconfirm openssh qemu-guest-agent spice-vdagent', out)
        self.assertIn('would run: sudo systemctl enable --now sshd', out)
        self.assertIn('would run: sudo ufw allow from 192.168.122.1 to any port 22 proto tcp', out)


class GetScript(unittest.TestCase):
    """get.sh: curl ... | sh on a fresh install. Finds FILES or clones."""

    def run_get(self, *, drive, drive_repo, mounted=False, cloned=False, fstype='btrfs'):
        tmp = tempfile.mkdtemp()
        root = Path(tmp)
        log = root / 'log'
        labels = root / 'by-label'
        labels.mkdir()
        if drive:
            (labels / 'FILES').touch()
        mount = root / 'mnt'
        mount.mkdir()
        boot = '#!/bin/sh\necho "BOOTSTRAP $0 $*" >> "$LOG"\n'
        if drive_repo:
            repo = mount / 'Projects/dotfiles'
            repo.mkdir(parents=True)
            (repo / 'bootstrap.sh').write_text(boot)
        clone = root / 'home/Projects/dotfiles'
        folder = fake_bin(root, {
            'sudo': 'echo "sudo $*" >> "$LOG"; "$@"',
            'mount': 'echo "mount $*" >> "$LOG"; touch "$LOG.mounted"',
            'mountpoint': '[ -e "$LOG.mounted" ] && exit 0; exit ' + ('0' if mounted else '1'),
            'lsblk': f'echo {fstype}',
            'pacman': 'exit 0',
            'git': f'echo "git $*" >> "$LOG"; mkdir -p "$3"; printf \'{boot}\' > "$3/bootstrap.sh"',
        })
        env = dict(os.environ, PATH=f'{folder}:/usr/bin:/bin', LOG=str(log), HOME=str(root / 'home'),
                   DOTFILES_DEV_BY_LABEL=str(labels), DOTFILES_DRIVE_MOUNT=str(mount),
                   DOTFILES_TTY='/dev/null')
        result = subprocess.run(['/bin/sh', str(ROOT / 'get.sh'), '--resume'], text=True,
                                capture_output=True, env=env, stdin=subprocess.DEVNULL)
        return result, (log.read_text() if log.exists() else ''), mount, clone

    def test_unmounted_drive_is_mounted_then_its_repo_runs(self):
        result, log, mount, _ = self.run_get(drive=True, drive_repo=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'mount LABEL=FILES {mount}', log)
        self.assertIn(f'BOOTSTRAP {mount}/Projects/dotfiles/bootstrap.sh --resume', log)
        self.assertNotIn('git clone', log)

    def test_mounted_drive_is_not_remounted(self):
        result, log, mount, _ = self.run_get(drive=True, drive_repo=True, mounted=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('mount LABEL', log)
        self.assertIn(f'BOOTSTRAP {mount}/Projects/dotfiles/bootstrap.sh', log)

    def test_drive_with_the_wrong_filesystem_is_not_mounted(self):
        result, log, _, clone = self.run_get(drive=True, drive_repo=False, fstype='ntfs')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('mount LABEL', log)
        self.assertIn('ntfs', result.stdout + result.stderr)
        self.assertIn(f'BOOTSTRAP {clone}/bootstrap.sh', log)

    def test_no_drive_clones_from_github(self):
        result, log, _, clone = self.run_get(drive=False, drive_repo=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'git clone https://github.com/rafaelsm993/dotfiles.git {clone}', log)
        self.assertIn(f'BOOTSTRAP {clone}/bootstrap.sh --resume', log)
        self.assertNotIn('mount LABEL', log)


class EmptyPages(unittest.TestCase):
    """Only pages with something to choose: Welcome and Review always, the rest when they have a toggle."""

    def walk(self, model):
        seen = [model.page]
        while model.page < len(setup_ui.PAGES) - 1:
            model.key('l')
            seen.append(model.page)
        return [setup_ui.PAGES[page] for page in seen]

    def test_windows_walks_welcome_tools_projects_extras_review_and_back(self):
        # Platform and tools: the optional npm globals and sf plugins (winget tools are required, not choices).
        # Remove apps and extras: nothing to remove on windows, but the opt-in Hermes.
        model = setup_ui.WizardModel(setup.catalog(ROOT, 'windows'), resolve, repo='/r', profile='windows')
        self.assertEqual(self.walk(model), ['Welcome', 'Platform and tools', 'Projects', 'Remove apps and extras', 'Review'])
        model.key('h')
        self.assertEqual(setup_ui.PAGES[model.page], 'Remove apps and extras')
        model.key('h')
        self.assertEqual(setup_ui.PAGES[model.page], 'Projects')
        model.key('h')
        self.assertEqual(setup_ui.PAGES[model.page], 'Platform and tools')
        model.key('h')
        self.assertEqual(model.page, 0)

    def test_no_wallpaper_themes_off_the_desktop(self):
        for profile in ('windows', 'wsl'):
            model = setup_ui.WizardModel(setup.catalog(ROOT, profile), resolve, repo='/r', profile=profile)
            model.page = setup_ui.PAGES.index('Appearance')
            self.assertEqual(model.rows(), [], profile)

    def test_desktop_still_shows_every_page(self):
        model = setup_ui.WizardModel(setup.catalog(ROOT, 'desktop'), resolve, repo='/r', profile='desktop')
        self.assertEqual(self.walk(model), list(setup_ui.PAGES))


if __name__ == '__main__':
    unittest.main()
