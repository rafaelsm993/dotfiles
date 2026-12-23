"""Real fish phase tasks and bounded read-only installation probes.

Broad phases listed in RERUN_PHASES deliberately run again on every resume:
probes establish their essential postconditions, not every optional side effect.
No installer return code, journal receipt or unconditional True is a verifier.
The caller validates/writes the selection file before calling build_tasks.
"""
import configparser
import getpass
import grp
import json
import os
from pathlib import Path
import pwd
import shutil
import tomllib

from setup import catalog, backend_inputs, read_rows
from setup_state import Auth, Task, StateError, sudo_auth, ssh_auth, quiet_probe

# The existing backends contain conditional migrations/integrations and graceful
# skips. Re-run these rather than pretending a partial probe is exhaustive.
RERUN_PHASES = frozenset(('appsdrive', 'services', 'desktop', 'herdr', 'git', 'hermes'))
MODULES = dict(packages='packages', aur='packages', appsdrive='storage',
               flatpak='applications', appimage='applications', stow='dotfiles',
               wslconf='dotfiles', mise='runtimes', npm='runtimes', rust='runtimes',
               sfplugins='salesforce', omp='shell', herdr='shell', shell='shell',
               git='shell', services='desktop', vmguest='desktop', desktop='desktop', obs='obs',
               vivaldi='vivaldi', prune='prune', login='login', loginactivate='login',
               projects='projects', hermes='hermes', verify='verify')
OWNERS = dict(mise='config:shell/mise', omp='config:shell/fish',
              herdr='config:terminal/herdr', rust='package:pacman:rustup',
              login='config:desktop/screen-themes', obs='config:apps/obs',
              vivaldi='config:apps/vivaldi', hermes='feature:hermes',
              loginactivate='feature:loginactivate', vmguest='feature:vmguest')
DEPENDENCIES = dict(aur=('packages',), appsdrive=('packages',),
                    flatpak=('packages','appsdrive'), appimage=('appsdrive',),
                    mise=('stow',), npm=('mise',), sfplugins=('mise',),
                    omp=('stow',), herdr=('stow','npm'), rust=('packages',),
                    services=('packages',), vmguest=('packages',), desktop=('stow',), obs=('flatpak','stow'),
                    vivaldi=('stow',), login=('stow',), loginactivate=('login',),
                    projects=('git','mise'), hermes=('stow',),
                    prune=('desktop','appimage','flatpak','vivaldi'))


def _safe(check):
    """Unavailable/corrupt installation means not verified, not a crash."""
    def verify():
        try:
            return bool(check())
        except (OSError, ValueError, KeyError, configparser.Error):
            return False
    return verify


def _ini(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read(path, encoding='utf-8-sig')
    return parser


def _payload(repo, entries):
    for entry in entries:
        base = repo/'config'/entry
        if not base.is_dir():
            raise FileNotFoundError(base)
        for path in sorted(base.rglob('*')):
            rel = path.relative_to(base)
            if '__pycache__' in rel.parts or path.suffix in ('.pyc','.pyo') or path.name in ('.stow-local-ignore','.gitignore'):
                continue
            if path.is_file() or path.is_symlink():
                yield path, rel


def _links(repo, home, entries):
    for source, rel in _payload(repo, entries):
        dest = home/rel
        if not dest.is_symlink() or dest.resolve() != source.resolve():
            return False
    return True


def _drive(repo, probe):
    rows = read_rows(repo/'scripts/apps-drive.conf')
    if not rows:
        return None, None
    fields = rows[0].split('|')
    mount = Path(fields[1])
    return (mount, mount/fields[4]) if probe(('mountpoint','-q',str(mount))) == 0 else (None,None)


def _login(repo, root, theme):
    for name in ('core','anime-sea','moon-wreck','berserk','rei'):
        folder = root/'usr/share/sddm/themes'/('silent-dotfiles-'+name)
        if folder.is_symlink() or not (folder/'.dotfiles-managed').is_file() or not (folder/'Main.qml').is_file():
            return False
        if name != 'core':
            extension = 'jpg' if name == 'berserk' else 'png'
            for path in (folder/'configs/dotfiles.conf',folder/'backgrounds'/('asset.'+extension)):
                if not path.is_file() or not path.stat().st_size:
                    return False
        if name == 'rei' and not (folder/'backgrounds/asset.mp4').is_file():
            return False
    selector = root/'usr/local/libexec/dotfiles-login-theme-select'
    if not os.access(selector,os.X_OK) or selector.read_bytes() != (repo/'scripts/login-theme-select').read_bytes():
        return False
    selection = _ini(root/'etc/sddm.conf.d/90-dotfiles-screen-theme.conf')
    wanted = 'silent-dotfiles-'+theme
    if selection.get('Theme','Current',fallback='') != wanted:
        return False
    effective = configparser.ConfigParser(interpolation=None,strict=False)
    files = (sorted((root/'usr/lib/sddm/sddm.conf.d').glob('*.conf')) +
             sorted((root/'etc/sddm.conf.d').glob('*.conf')) + [root/'etc/sddm.conf'])
    effective.read([str(p) for p in files])
    return (effective.get('Theme','Current',fallback='') == wanted and
            effective.get('General','InputMethod',fallback='') == 'qtvirtualkeyboard' and
            'silent-dotfiles-core/components/' in effective.get('General','GreeterEnvironment',fallback=''))


def _projects(repo, home, rows, probe):
    mount, _ = _drive(repo,probe)
    root = mount/'Projects' if mount else home/'Projects'
    for row in rows:
        fields = row.split('|')
        directory = root/fields[0]
        # Exact skip used by phase_projects: the running dotfiles checkout is
        # deliberately NOT cloned/prepared elsewhere.
        if fields[0] == repo.name and repo.resolve() != directory.resolve():
            directory = repo
            if probe(('git','-C',str(directory),'rev-parse','--is-inside-work-tree')) != 0:
                return False
            continue
        if probe(('git','-C',str(directory),'rev-parse','--is-inside-work-tree')) != 0:
            return False
        if fields[2]:
            tools = dict(token.split('=',1) for token in fields[2].split())
            if tomllib.loads((directory/'mise.local.toml').read_text()).get('tools') != tools:
                return False
            for tool, version in tools.items():
                if probe(('mise','-C',str(directory),'where',tool+'@'+version)) != 0:
                    return False
        if fields[3] and not (directory/'.git/info/bootstrap-prepared').is_file():
            return False
        if len(fields) > 4:
            for worktree in fields[4].split():
                name, branch = worktree.split('=',1)
                if probe(('git','-C',str(root/name),'rev-parse','--is-inside-work-tree')) != 0:
                    return False
                if probe(('git','-C',str(root/name),'show-ref','--verify','refs/heads/'+branch)) != 0:
                    return False
    return True


def _verifier(phase, repo, home, root, data, rows, configs, command, probe):
    def ok(*argv):
        return probe(tuple(argv)) == 0

    def fish(script, *args):
        return ok('fish','-c',script,'--',*args)

    def check():
        if phase in ('packages','aur'):
            return all(ok('pacman','-Q','--',row) for row in rows)
        if phase == 'prune':
            # Missing pacman itself must not masquerade as all packages absent.
            return ok('pacman','-V') and all(probe(('pacman','-Q','--',row)) == 1 for row in rows)
        if phase == 'stow':
            return _links(repo,home,configs)
        if phase == 'mise':
            tools = tomllib.loads((repo/'config/shell/mise/.config/mise/config.toml').read_text())['tools']
            return bool(tools) and all(ok('mise','where',tool) for tool in tools)
        if phase == 'flatpak':
            _, apps = _drive(repo,probe)
            target = '--installation=apps-drive' if apps and ok('flatpak','--installation=apps-drive','remotes') else '--user'
            return all(ok('flatpak','info',target,row) for row in rows)
        if phase == 'appimage':
            _, apps = _drive(repo,probe)
            folder = apps/'AppImages' if apps else home/'.local/share/applications'
            for row in rows:
                name, _, suffix, *_ = row.split('|')
                candidates = [folder/(name+'.AppImage'), *folder.glob(name+'*'+suffix), *folder.glob(name.lower()+'*'+suffix)]
                launcher = _ini(home/'.local/share/applications'/(name.lower()+'.desktop'))
                executable = launcher.get('Desktop Entry','TryExec',fallback='')
                if not any(p.is_file() and os.access(p,os.X_OK) and str(p) == executable for p in candidates):
                    return False
                if '"'+executable+'"' not in launcher.get('Desktop Entry','Exec',fallback=''):
                    return False
            return True
        if phase == 'npm':
            return all(ok('mise','exec','--','npm','ls','-g','--depth=0',row) for row in rows)
        if phase == 'sfplugins':
            return all(fish('contains -- $argv[1] (mise exec -- sf plugins --json | jq -r ".[].name")',row) for row in rows)
        if phase == 'rust':
            return ok('rustup','run','stable','rustc','--version') and ok('rustup','run','stable','cargo','--version')
        if phase == 'omp':
            return ok(str(home/'.local/bin/oh-my-posh'),'version') or ok('oh-my-posh','version')
        if phase == 'herdr':
            return ok('herdr','--version') and ok('herdr','config','check')
        if phase == 'shell':
            fishpath = shutil.which('fish')
            return bool(fishpath) and Path(pwd.getpwuid(os.getuid()).pw_shell).resolve() == Path(fishpath).resolve()
        if phase == 'wslconf':
            template = (repo/'scripts/wsl.conf.template').read_text().replace('__USER__',getpass.getuser())
            return (root/'etc/wsl.conf').read_text() == template
        if phase in ('login','loginactivate'):
            ready = _login(repo,root,data['screen_theme'])
            return ready and (phase != 'loginactivate' or
                             ((root/'etc/systemd/system/display-manager.service').resolve().name == 'sddm.service' and
                              ok('systemctl','is-enabled','--quiet','sddm.service')))
        if phase == 'projects':
            return _projects(repo,home,rows,probe)
        if phase == 'git':
            return (fish('test (git config --global init.defaultBranch) = main; and test (git config --global core.autocrlf) = input; and test (git config --global url.git@github.com:.pushInsteadOf) = https://github.com/') and
                    ok('ssh-keygen','-F','github.com','-f',str(home/'.ssh/known_hosts')))
        if phase == 'services':
            for rule in ('70-aula-f75-he.rules','70-rapoo-vt7.rules'):
                if (repo/'scripts/udev'/rule).read_bytes() != (root/'etc/udev/rules.d'/rule).read_bytes():
                    return False
            units = ['virtlogd.socket'] + ['virt'+driver+'d'+suffix+'.socket' for driver in ('qemu','network','nodedev','storage','interface','secret') for suffix in ('','-ro','-admin')]
            return all(ok('systemctl','is-enabled','--quiet',unit) for unit in units) and all(getpass.getuser() in grp.getgrnam(g).gr_mem for g in ('libvirt','docker'))
        if phase == 'vmguest':
            # The firewall rule needs root to read; the reachable sshd is the essential postcondition.
            return (all(ok('pacman','-Q',name) for name in ('openssh','qemu-guest-agent','spice-vdagent')) and
                    ok('systemctl','is-enabled','--quiet','sshd') and ok('systemctl','is-active','--quiet','sshd'))
        if phase == 'appsdrive':
            mount, apps = _drive(repo,probe)
            if not mount:
                declared = read_rows(repo/'scripts/apps-drive.conf')
                return not declared or probe(('findfs',declared[0].split('|')[0])) == 1
            conf = _ini(root/'etc/flatpak/installations.d/apps-drive.conf')
            return (conf.get('Installation "apps-drive"','Path',fallback='') == str(apps/'flatpak') and
                    all((p).is_dir() for p in (apps/'AppImages',apps/'flatpak',mount/'Projects',mount/'Backups')) and
                    ok('flatpak','--installation=apps-drive','remotes'))
        if phase == 'desktop':
            chosen = set(data['selection'])
            if 'config:apps/swash' in chosen:
                statehome = Path(os.environ.get('XDG_STATE_HOME',home/'.local/state'))
                confhome = Path(os.environ.get('XDG_CONFIG_HOME',home/'.config'))
                # The migration intentionally permits later local edits; version
                # plus an extant preferences file proves the migration occurred.
                import json
                if json.loads((statehome/'dotfiles/swash-migration.json').read_text()).get('version') != 2 or not (confhome/'swash/settings.ini').is_file():
                    return False
            if 'config:desktop/gtk' in chosen:
                for key,value in (('gtk-theme','adw-gtk3-dark'),('color-scheme','prefer-dark'),('cursor-theme','Bibata-Modern-Ice'),('cursor-size','24')):
                    if not fish('test (gsettings get org.gnome.desktop.interface $argv[1] | string trim -c "\\\'") = $argv[2]',key,value):
                        return False
                if 'Inherits=Bibata-Modern-Ice' not in (home/'.icons/default/index.theme').read_text():
                    return False
            for row in read_rows(repo/'scripts/mimeapps-desktop.txt'):
                desktop, mimes = row.split('|',1)
                if not all(fish('test (xdg-mime query default $argv[1]) = $argv[2]',mime,desktop) for mime in mimes.split()):
                    return False
            return ok('xdg-user-dirs-update','--help')
        if phase == 'obs':
            # Do not read OBS websocket credentials. Minimal new read-only probe
            # must live next to configure.py to avoid duplicating its policy.
            config = os.environ.get('DOTFILES_OBS_CONFIG_ROOT',str(home/'.var/app/com.obsproject.Studio/config/obs-studio'))
            if not (Path(config)/'user.ini').is_file():
                # Never opened: OBS writes its config on first launch, and the phase
                # only edits an existing one. Every resume re-probes this, so once
                # OBS has been opened the phase runs and must pass the check.
                return True
            return ok('/usr/bin/python3','-B',str(repo/'apps/obs/configure.py'),'--check','--config-root',config)
        if phase == 'vivaldi':
            return (ok('/usr/bin/python3','-B',str(repo/'apps/vivaldi/look.py'),'check','--profile',os.environ.get('DOTFILES_VIVALDI_PROFILE',str(home/'.config/vivaldi/Default'))) and
                    ok('systemctl','--user','is-enabled','--quiet','dotfiles-vivaldi-look.timer'))
        if phase == 'hermes':
            # Run under the same explicit base home as the backend; never inspect
            # account stores, imports, or profile secrets in the task builder.
            return ok('env','HERMES_HOME='+str(home/'.hermes'),'hermes','--version') and fish('test (env HERMES_HOME=$argv[1] hermes config get display.interface) = cli',str(home/'.hermes'))
        if phase == 'verify':
            # This is the existing authoritative read-only selected verifier,
            # NOT re-running an installer and accepting its return code.
            return probe(command) == 0
        raise StateError('unmapped bootstrap phase: '+phase)

    actual = _safe(check)
    if phase not in RERUN_PHASES:
        return actual
    def conservative():
        # Runner records running BEFORE execution and verifies afterward. A
        # completed broad task is never reused; its idempotent backend reruns.
        return data.get('tasks',{}).get(phase,{}).get('status') != 'done' and actual()
    return conservative


def build_tasks(repo, data, selection_file, *, probe_backend=quiet_probe, home=None, system_root='/'):
    """Return ordered Tasks, without mutation, network access or authentication.

    Injectable probe/home/system_root support isolated tests. Selection is
    validated by setup.export_selection at the entry boundary. loginactivate
    is included ONLY for its explicit, default-off feature selection.
    """
    repo, home, root = Path(repo).resolve(), Path(home) if home is not None else Path.home(), Path(system_root)
    selected = set(data['selection'])
    items = [item for item in catalog(repo,data['profile']) if item['id'] in selected]
    phases = backend_inputs(repo,data['profile'])['phases']
    result = []
    for phase in phases:
        if phase not in MODULES:
            raise StateError('unmapped bootstrap phase: '+phase)
        own = [item for item in items if item['phase'] == phase]
        if phase in ('packages','aur','flatpak','appimage','npm','sfplugins','stow') and not own:
            continue
        owner = OWNERS.get(phase)
        if owner and owner not in selected:
            continue
        if phase == 'projects' and ('feature:projects' not in selected or not any(x['id'].startswith('project:') for x in own)):
            continue
        if phase == 'prune' and ('feature:cleanup' not in selected or not data.get('cleanup_confirmed') or not any(x['id'].startswith('remove:') for x in own)):
            continue
        command = ('fish',str(repo/'bootstrap.fish'),'--profile',data['profile'],
                   '--selection',str(selection_file),'--only',phase,'--screen-theme',data['screen_theme'])
        rows = tuple(x['source_row'] for x in own if x['source_row'])
        configs = tuple(x['source_row'] for x in items if x['id'].startswith('config:'))
        relevant = own[:]
        if owner:
            relevant += [x for x in items if x['id'] == owner]
        if phase in ('desktop','verify','git','services','appsdrive'):
            relevant += [x for x in items if x['id'].startswith(('config:','package:pacman:'))]
        if phase == 'verify':
            relevant = items
        inputs = {'bootstrap.fish','scripts/lib.fish', 'scripts/bootstrap/cli.fish',
                  'scripts/bootstrap/run.fish','scripts/bootstrap/profiles.fish',
                  'scripts/bootstrap/selection.fish','scripts/bootstrap/setup_tasks.py',
                  'scripts/bootstrap/phases/'+MODULES[phase]+'.fish'}
        inputs.update(x['source'] for x in relevant if x['source'])
        if phase in ('stow','verify'):
            try:
                inputs.update(str(p.relative_to(repo)) for p,_ in _payload(repo,configs))
            except FileNotFoundError:
                pass  # Verifier fails closed; absent payload isn't a done task.
        extra = dict(mise=('config/shell/mise/.config/mise/config.toml',),
                     wslconf=('scripts/wsl.conf.template',),
                     appsdrive=('scripts/apps-drive.conf',), appimage=('scripts/apps-drive.conf',),
                     flatpak=('scripts/apps-drive.conf',), projects=('scripts/apps-drive.conf',),
                     desktop=('apps/swash/configure.py','scripts/mimeapps-desktop.txt'),
                     services=('scripts/udev/70-aula-f75-he.rules','scripts/udev/70-rapoo-vt7.rules'),
                     login=('scripts/login-theme-select','scripts/bootstrap/defaults.json','apps/screen-themes/build.py'),
                     loginactivate=('scripts/login-theme-select','scripts/bootstrap/defaults.json','apps/screen-themes/build.py'),
                     obs=('apps/obs/configure.py',), vivaldi=('apps/vivaldi/look.py',))
        inputs.update(extra.get(phase,()))
        if phase == 'vivaldi':
            inputs.update(str(p.relative_to(repo)) for p in (repo/'apps/vivaldi/look-and-feel').rglob('*') if p.is_file())
        if phase in ('login','loginactivate'):
            theme_catalog = repo/'apps/screen-themes/catalog.json'
            inputs.add('apps/screen-themes/catalog.json')
            if theme_catalog.is_file():
                for entry in json.loads(theme_catalog.read_text()):
                    for key in ('source','video'):
                        if key in entry:
                            asset = repo/entry[key]
                            asset.resolve().relative_to(repo)
                            inputs.add(str(asset.relative_to(repo)))
        auth = None
        if phase in ('packages','aur'):
            def package_auth(rows=rows):
                return all(probe_backend(('pacman','-Q','--',row)) == 0 for row in rows) or sudo_auth(probe_backend=probe_backend).probe()
            auth = Auth(package_auth,('sudo','-v'))
        elif phase in ('appsdrive','services','vmguest','prune','login','loginactivate','wslconf'):
            auth = sudo_auth(probe_backend=probe_backend)
        elif phase in ('flatpak','obs','shell'):
            # Dynamic: the drive/ufw/shells state can change during earlier tasks.
            def need_sudo(phase=phase):
                if phase == 'flatpak':
                    _, apps = _drive(repo,probe_backend)
                    needed = apps is not None and probe_backend(('flatpak','--installation=apps-drive','remotes')) == 0
                elif phase == 'obs':
                    needed = shutil.which('ufw') is not None
                else:
                    path = shutil.which('fish')
                    needed = bool(path) and path not in (root/'etc/shells').read_text().splitlines()
                return not needed or sudo_auth(probe_backend=probe_backend).probe()
            auth = Auth(_safe(need_sudo),('sudo','-v'))
        elif phase == 'projects':
            public = home/'.ssh/id_ed25519_github.pub'
            remotes = tuple('git@github.com:'+row.split('|')[1]+'.git' for row in rows)
            def agent_probe(argv):
                runtime = os.environ.get('XDG_RUNTIME_DIR')
                if not os.environ.get('SSH_AUTH_SOCK') and runtime:
                    return probe_backend(('env','SSH_AUTH_SOCK='+runtime+'/ssh-agent.socket',*argv))
                return probe_backend(argv)
            def project_probe():
                return all(ssh_auth(public,remote,probe_backend=agent_probe).probe() for remote in remotes)
            # Do not decide at build time: git phase can restore the key later.
            # Its child-only exported SSH_AUTH_SOCK cannot update this Python
            # parent, so use the same socket fallback explicitly for auth too.
            auth = Auth(project_probe,('fish','-c',
                        'set -q SSH_AUTH_SOCK; or set -gx SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket; exec ssh-add $argv[1]',
                        '--',str(public.with_suffix(''))))
        seen = {task.id for task in result}
        depends = tuple(x for x in DEPENDENCIES.get(phase,()) if x in seen)
        if phase == 'verify':
            depends = tuple(task.id for task in result)
        result.append(Task(phase,command,_verifier(phase,repo,home,root,data,rows,configs,command,probe_backend),
                           inputs=tuple(sorted(inputs)),selection=tuple(sorted({x['id'] for x in relevant})),
                           depends=depends,auth=auth,cleanup=phase == 'prune'))
    return result


def session_requirements(data):
    """Named LIVE probes for measured login requirements, never force a login.

    Register these as Runner(probes=...). After services completes, call again;
    if a returned probe is false, request_checkpoint('login', next_task,
    condition=name). Preserve the original checkpoint on resume. WSL has no
    logind requirement; wsl.conf consumption needs explicit Windows shutdown,
    not an invented Linux login/reboot. No reboot is inferred by this helper.
    """
    if data['profile'] != 'desktop' or data.get('tasks',{}).get('services',{}).get('status') != 'done':
        return {}
    names = [name for name in ('libvirt','docker') if 'package:pacman:'+name in data['selection']]
    if not names:
        return {}
    def registered_groups():
        return [grp.getgrnam(name).gr_gid for name in names if getpass.getuser() in grp.getgrnam(name).gr_mem]
    def groups_ready():
        try:
            wanted = registered_groups()
            return len(wanted) == len(names) and set(wanted) <= (set(os.getgroups()) | {os.getgid()})
        except KeyError:
            return False
    # Only a measured persistent membership absent from the process is a login
    # requirement. Missing persistent groups need rerunning services instead.
    try:
        if len(registered_groups()) != len(names):
            return {}
    except KeyError:
        return {}
    return {'groups':groups_ready}
