"""Task composition tests; all host commands are injected, never installers."""
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BOOTSTRAP = Path(__file__).resolve().parents[2] / 'scripts/bootstrap'
sys.path.insert(0, str(BOOTSTRAP))


class TaskTests(unittest.TestCase):
    def test_selected_phases_and_real_package_readback(self):
        tasks = importlib.import_module('setup_tasks')
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            data = dict(profile='desktop', selection=['package:pacman:fish'], screen_theme='rei', tasks={}, cleanup_confirmed=False)
            # config:shell/mise is in the catalog but not selected: its step (mise) is skipped.
            items = [dict(id='package:pacman:fish', phase='packages', source='scripts/packages.txt', source_row='fish'),
                     dict(id='config:shell/mise', phase='stow', source='scripts/bootstrap/profiles.fish', source_row='shell/mise')]
            calls = []
            def probe(argv):
                calls.append(argv)
                return 1
            with patch.object(tasks, 'catalog', return_value=items), patch.object(tasks, 'backend_inputs', return_value={'phases':['packages','mise','projects','loginactivate','verify']}):
                built = tasks.build_tasks(repo, data, repo/'selection.json', probe_backend=probe)
            self.assertEqual([t.id for t in built], ['packages','verify'])
            self.assertEqual(built[0].command, ('fish',str(repo/'bootstrap.fish'),'--profile','desktop','--selection',str(repo/'selection.json'),'--only','packages','--screen-theme','rei'))
            self.assertFalse(built[0].verify())
            self.assertIn(('pacman','-Q','--','fish'),calls)
            self.assertEqual(built[0].auth.command, ('sudo','-v'))
            self.assertEqual(built[0].depends, ())

    def fixture(self, phases, entries):
        tasks = importlib.import_module('setup_tasks')
        self.enterContext(patch.dict(os.environ, {'SSH_AUTH_SOCK':'fixture-agent'}))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        repo = Path(temporary.name)
        home = repo/'home'
        home.mkdir()
        data = dict(profile='desktop', selection=[x[0] for x in entries], screen_theme='rei', tasks={}, cleanup_confirmed=True)
        items = [dict(id=i, phase=p, source=s, source_row=row) for i,p,s,row in entries]
        calls = []
        codes = {}
        def probe(argv):
            calls.append(argv)
            return codes.get(tuple(argv), 1)
        with patch.object(tasks, 'catalog', return_value=items), patch.object(tasks, 'backend_inputs', return_value={'phases':phases}):
            built = tasks.build_tasks(repo, data, repo/'selection.json', probe_backend=probe, home=home, system_root=repo/'system')
        return tasks, repo, home, data, {t.id:t for t in built}, calls, codes

    def test_flatpak_target_and_mise_actual_tools_not_installer_exit(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['flatpak','mise'], [
            ('app:flatpak:org.example.App','flatpak','scripts/flatpak.txt','org.example.App'),
            ('config:shell/mise','stow','scripts/bootstrap/profiles.fish','shell/mise')])
        config = repo/'config/shell/mise/.config/mise/config.toml'
        config.parent.mkdir(parents=True)
        config.write_text('[tools]\nnode="latest"\njava="temurin-21"\n')
        self.assertFalse(built['flatpak'].verify())
        codes[('flatpak','info','--user','org.example.App')] = 0
        self.assertTrue(built['flatpak'].verify())
        self.assertFalse(built['mise'].verify())
        for tool in ('node','java'):
            codes[('mise','where',tool)] = 0
        self.assertTrue(built['mise'].verify())
        codes[('mise','where','java')] = 1
        self.assertFalse(built['mise'].verify())

    def test_stow_requires_file_symlinks_ignores_bytecode(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['stow'], [
            ('config:shell/fish','stow','scripts/bootstrap/profiles.fish','shell/fish')])
        source = repo/'config/shell/fish/.config/fish/config.fish'
        source.parent.mkdir(parents=True)
        source.write_text('managed')
        cache = source.parent/'__pycache__'
        cache.mkdir()
        (cache/'x.pyc').write_text('ignored')
        dest = home/'.config/fish/config.fish'
        dest.parent.mkdir(parents=True)
        dest.write_text('managed')
        self.assertFalse(built['stow'].verify())
        dest.unlink()
        dest.symlink_to(source)
        self.assertTrue(built['stow'].verify())
        items = [dict(id='config:shell/fish',phase='stow',source='scripts/bootstrap/profiles.fish',source_row='shell/fish')]
        with patch.object(tasks,'catalog',return_value=items), patch.object(tasks,'backend_inputs',return_value={'phases':['stow']}):
            rebuilt = tasks.build_tasks(repo,data,repo/'selection.json',probe_backend=lambda argv: 1,home=home)
        self.assertIn(str(source.relative_to(repo)),rebuilt[0].inputs)

    def test_owner_missing_from_this_profile_does_not_skip_the_step(self):
        # mise is owned by config:shell/mise, rust by package:pacman:rustup: neither is in the windows catalog.
        tasks, repo, home, data, built, calls, codes = self.fixture(['mise', 'rust', 'verify'], [
            ('package:winget:jdx.mise', 'winget', 'scripts/winget-dev.txt', 'jdx.mise')])
        self.assertEqual(sorted(built), ['mise', 'rust', 'verify'])

    def test_public_projects_and_your_repos_need_no_runner_auth_gate(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['projects','repos'], [
            ('feature:projects','projects','',''),('project:a','projects','scripts/projects.txt','a|owner/a||'),
            ('feature:repos','repos','','')])
        self.assertIsNone(built['projects'].auth, 'public HTTPS clones need no account')
        self.assertIsNone(built['repos'].auth, 'the repos phase guides its own GitHub sign-in')

    def test_project_checkout_and_prep_marker_rechecked(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['projects'], [
            ('feature:projects','projects','',''),
            ('project:private','projects','scripts/projects.txt','private|owner/private|node=22|npm ci')])
        checkout = home/'Projects/private'
        checkout.mkdir(parents=True)
        codes[('git','-C',str(checkout),'rev-parse','--is-inside-work-tree')] = 0
        self.assertFalse(built['projects'].verify())
        (checkout/'mise.local.toml').write_text('[tools]\nnode="22"\n')
        marker = checkout/'.git/info/bootstrap-prepared'
        marker.parent.mkdir(parents=True)
        marker.touch()
        codes[('mise','-C',str(checkout),'where','node@22')] = 0
        self.assertTrue(built['projects'].verify())
        marker.unlink()
        self.assertFalse(built['projects'].verify())

    def test_login_files_effective_config_and_no_activation_without_selection(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['login','loginactivate'], [
            ('config:desktop/screen-themes','stow','scripts/bootstrap/profiles.fish','desktop/screen-themes')])
        self.assertNotIn('loginactivate',built)
        self.assertFalse(built['login'].verify())
        root = repo/'system'
        for name in ('core','anime-sea','moon-wreck','berserk','rei'):
            folder = root/'usr/share/sddm/themes'/('silent-dotfiles-'+name)
            folder.mkdir(parents=True)
            (folder/'Main.qml').write_text('qml')
            (folder/'.dotfiles-managed').touch()
            if name != 'core':
                (folder/'configs').mkdir()
                (folder/'configs/dotfiles.conf').write_text('config')
                (folder/'backgrounds').mkdir()
                (folder/'backgrounds'/('asset.jpg' if name == 'berserk' else 'asset.png')).write_text('art')
            if name == 'rei':
                (folder/'backgrounds/asset.mp4').write_text('video')
        selector = repo/'scripts/login-theme-select'
        selector.parent.mkdir(exist_ok=True)
        selector.write_text('selector')
        installed = root/'usr/local/libexec/dotfiles-login-theme-select'
        installed.parent.mkdir(parents=True)
        installed.write_text('selector')
        installed.chmod(0o755)
        conf = root/'etc/sddm.conf.d'
        conf.mkdir(parents=True)
        (conf/'90-dotfiles-screen-theme.conf').write_text('[Theme]\nCurrent=silent-dotfiles-rei\n')
        (conf/'80-dotfiles-silent.conf').write_text('[General]\nInputMethod=qtvirtualkeyboard\nGreeterEnvironment=QML2_IMPORT_PATH=/usr/share/sddm/themes/silent-dotfiles-core/components/,QT_IM_MODULE=qtvirtualkeyboard\n')
        self.assertTrue(built['login'].verify())
        (conf/'99-override.conf').write_text('[Theme]\nCurrent=other\n')
        self.assertFalse(built['login'].verify())

    def test_cleanup_and_conservative_resume_do_not_accept_receipts(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['prune','herdr'], [
            ('feature:cleanup','prune','',''),
            ('remove:firefox','prune','scripts/remove-desktop.txt','firefox'),
            ('config:terminal/herdr','stow','scripts/bootstrap/profiles.fish','terminal/herdr')])
        self.assertTrue(built['prune'].cleanup)
        codes[('pacman','-V')] = 0
        codes[('pacman','-Q','--','firefox')] = 1
        self.assertTrue(built['prune'].verify())
        codes[('pacman','-Q','--','firefox')] = 127
        self.assertFalse(built['prune'].verify())
        codes[('herdr','--version')] = 0
        codes[('herdr','config','check')] = 0
        self.assertTrue(built['herdr'].verify())
        data['tasks']['herdr'] = {'status':'done'}
        self.assertFalse(built['herdr'].verify())
        data['tasks']['herdr']['status'] = 'running'
        self.assertTrue(built['herdr'].verify())

    def test_every_task_fails_closed_with_missing_installation(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(list(importlib.import_module('setup_tasks').MODULES), [
            ('package:pacman:fish','packages','scripts/packages.txt','fish'),
            ('package:winget:Git.Git','winget','scripts/winget-dev.txt','Git.Git'),
            ('package:aur:example','aur','scripts/aur.txt','example'),
            ('app:flatpak:example','flatpak','scripts/flatpak.txt','example'),
            ('app:appimage:Example','appimage','scripts/appimages.txt','Example|o/r|.AppImage'),
            ('tool:npm:example','npm','scripts/npm-globals.txt','example'),
            ('tool:sf:example','sfplugins','scripts/sf-plugins.txt','example'),
            ('config:shell/mise','stow','scripts/bootstrap/profiles.fish','shell/mise'),
            ('config:terminal/herdr','stow','scripts/bootstrap/profiles.fish','terminal/herdr'),
            ('config:shell/fish','stow','scripts/bootstrap/profiles.fish','shell/fish'),
            ('config:desktop/screen-themes','stow','scripts/bootstrap/profiles.fish','desktop/screen-themes'),
            ('config:apps/obs','stow','scripts/bootstrap/profiles.fish','apps/obs'),
            ('config:apps/vivaldi','stow','scripts/bootstrap/profiles.fish','apps/vivaldi'),
            ('package:pacman:rustup','packages','scripts/packages.txt','rustup'),
            ('feature:projects','projects','',''),
            ('project:example','projects','scripts/projects.txt','example|o/r||'),
            ('feature:hermes','hermes','',''),
            ('feature:loginactivate','loginactivate','',''),
            ('feature:cleanup','prune','',''),
            ('remove:firefox','prune','scripts/remove-desktop.txt','firefox')])
        manifest = repo/'scripts/apps-drive.conf'
        manifest.parent.mkdir(exist_ok=True)
        manifest.write_text('LABEL=FILES|/mnt/FILES|btrfs|defaults|Apps\n')
        codes[('findfs','LABEL=FILES')] = 127
        with patch.object(tasks.shutil,'which',return_value=None):
            for identifier,task in built.items():
                if identifier == 'obs':
                    continue  # never-opened OBS: nothing to configure (test_obs_waits_for_first_launch)
                with self.subTest(phase=identifier):
                    self.assertFalse(task.verify())
        self.assertFalse(any('restart' in argv for argv in calls))

    def test_obs_waits_for_first_launch_then_must_be_configured(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['obs'], [
            ('config:apps/obs','stow','scripts/bootstrap/profiles.fish','apps/obs'),
            ('app:flatpak:com.obsproject.Studio','flatpak','scripts/flatpak.txt','com.obsproject.Studio')])
        root = home/'.var/app/com.obsproject.Studio/config/obs-studio'
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('DOTFILES_OBS_CONFIG_ROOT', None)
            self.assertTrue(built['obs'].verify(), 'OBS never opened: nothing to configure yet, not a failure')
            root.mkdir(parents=True)
            (root/'user.ini').write_text('[General]\n')
            check = ('/usr/bin/python3','-B',str(repo/'apps/obs/configure.py'),'--check','--config-root',str(root))
            self.assertFalse(built['obs'].verify(), 'opened but unconfigured OBS must run the phase')
            codes[check] = 0
            self.assertTrue(built['obs'].verify())

    def test_unknown_backend_phase_is_rejected_before_execution(self):
        with self.assertRaisesRegex(importlib.import_module('setup_tasks').StateError,'unmapped'):
            self.fixture(['new-unverified-phase'],[])

    def test_sudo_is_not_prompted_when_selected_packages_already_exist(self):
        tasks,repo,home,data,built,calls,codes = self.fixture(['packages'],[
            ('package:pacman:fish','packages','scripts/packages.txt','fish')])
        codes[('pacman','-Q','--','fish')] = 0
        self.assertTrue(built['packages'].auth.probe())
        self.assertNotIn(('sudo','-n','-v'),calls)
        codes[('pacman','-Q','--','fish')] = 1
        self.assertFalse(built['packages'].auth.probe())
        self.assertIn(('sudo','-n','-v'),calls)

    def test_login_artwork_fingerprint_comes_from_authoritative_catalog(self):
        tasks, repo, home, data, built, calls, codes = self.fixture(['login'],[
            ('config:desktop/screen-themes','stow','scripts/bootstrap/profiles.fish','desktop/screen-themes')])
        source = repo/'config/desktop/wallpapers/.local/share/backgrounds/rei.png'
        source.parent.mkdir(parents=True)
        source.write_text('art')
        screen = repo/'apps/screen-themes/catalog.json'
        screen.parent.mkdir(parents=True)
        screen.write_text(json.dumps([{'id':'rei','source':str(source.relative_to(repo))}]))
        items = [dict(id='config:desktop/screen-themes',phase='stow',source='scripts/bootstrap/profiles.fish',source_row='desktop/screen-themes')]
        with patch.object(tasks,'catalog',return_value=items),patch.object(tasks,'backend_inputs',return_value={'phases':['login']}):
            task = tasks.build_tasks(repo,data,repo/'selection.json')[0]
        self.assertIn(str(source.relative_to(repo)),task.inputs)
        self.assertIn('apps/screen-themes/catalog.json',task.inputs)

    def test_measured_groups_require_registered_but_not_current_membership(self):
        tasks = importlib.import_module('setup_tasks')
        data = dict(profile='desktop',tasks={'services':{'status':'done'}},selection=['package:pacman:docker'])
        with patch.object(tasks.grp, 'getgrnam', return_value=type('Group',(),{'gr_gid':44,'gr_mem':['fixture']})()), patch.object(tasks.os,'getgroups',return_value=[1]), patch.object(tasks.getpass,'getuser',return_value='fixture'):
            requirements = tasks.session_requirements(data)
            self.assertIn('groups',requirements)
            self.assertFalse(requirements['groups']())
            with patch.object(tasks.os,'getgroups',return_value=[1,44]):
                self.assertTrue(requirements['groups']())
        self.assertEqual(tasks.session_requirements(dict(data,profile='wsl')), {})


if __name__ == '__main__':
    unittest.main()