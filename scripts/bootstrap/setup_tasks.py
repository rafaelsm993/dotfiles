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

import registry
import undo
from setup import catalog, backend_inputs, read_rows
from setup_state import Auth, Task, StateError, sudo_auth, ssh_auth, quiet_probe

# Every step is declared once, in modules.toml (see registry.py).
_REGISTRY = registry.load()
# Backends with conditional migrations/integrations and graceful skips: re-run
# these rather than pretending a partial probe is exhaustive (rerun = true).
RERUN_PHASES = _REGISTRY.rerun()
MODULES = _REGISTRY.backends()
OWNERS = _REGISTRY.owners()
DEPENDENCIES = _REGISTRY.dependencies()
READS = dict(config='config:', packages='package:pacman:')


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
            if ('__pycache__' in rel.parts or path.suffix in ('.pyc','.pyo') or path.name in ('.stow-local-ignore','.gitignore')
                    or undo.APP_OWNED.search(str(rel))):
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


class Context:
    """What a verifier may look at. ok()/fish() are bounded, no-prompt probes."""

    def __init__(self, phase, repo, home, root, data, rows, configs, command, probe):
        self.phase, self.repo, self.home, self.root, self.data = phase, repo, home, root, data
        self.rows, self.configs, self.command, self.probe = rows, configs, command, probe

    def ok(self, *argv):
        return self.probe(tuple(argv)) == 0

    def fish(self, script, *args):
        return self.ok('fish', '-c', script, '--', *args)


# Verifiers that need logic, by step id. Steps whose check is just "these commands
# exit 0" declare verify / verify_each in modules.toml instead.
LOGIC = {}


def logic(*steps):
    def register(function):
        for step in steps:
            LOGIC[step] = function
        return function
    return register


@logic('links')
def _windows_links(c):
    # Same check the backend uses to skip: every row of links-windows.txt is a symlink into the repo.
    return c.fish('set -g REPO_ROOT $argv[1]; source $argv[1]/scripts/lib.fish; '
                  'source $argv[1]/scripts/bootstrap/phases/windows.fish; windows_links_ok', str(c.repo))


@logic('prune')
def _prune(c):
    # Missing pacman itself must not masquerade as all packages absent.
    return c.ok('pacman','-V') and all(c.probe(('pacman','-Q','--',row)) == 1 for row in c.rows)


@logic('stow')
def _stow(c):
    return _links(c.repo,c.home,c.configs)


@logic('mise')
def _mise(c):
    tools = tomllib.loads((c.repo/'config/shell/mise/.config/mise/config.toml').read_text())['tools']
    return bool(tools) and all(c.ok('mise','where',tool) for tool in tools)


@logic('flatpak')
def _flatpak(c):
    _, apps = _drive(c.repo,c.probe)
    target = '--installation=apps-drive' if apps and c.ok('flatpak','--installation=apps-drive','remotes') else '--user'
    return all(c.ok('flatpak','info',target,row) for row in c.rows)


@logic('appimage')
def _appimage(c):
    _, apps = _drive(c.repo,c.probe)
    folder = apps/'AppImages' if apps else c.home/'.local/share/applications'
    for row in c.rows:
        name, _, suffix, *_ = row.split('|')
        candidates = [folder/(name+'.AppImage'), *folder.glob(name+'*'+suffix), *folder.glob(name.lower()+'*'+suffix)]
        launcher = _ini(c.home/'.local/share/applications'/(name.lower()+'.desktop'))
        executable = launcher.get('Desktop Entry','TryExec',fallback='')
        if not any(p.is_file() and os.access(p,os.X_OK) and str(p) == executable for p in candidates):
            return False
        if '"'+executable+'"' not in launcher.get('Desktop Entry','Exec',fallback=''):
            return False
    return True


@logic('omp')
def _omp(c):
    # Either the user-local install or one on PATH: an "or", so not a declared check.
    return c.ok(str(c.home/'.local/bin/oh-my-posh'),'version') or c.ok('oh-my-posh','version')


@logic('shell')
def _shell(c):
    fishpath = shutil.which('fish')
    return bool(fishpath) and Path(pwd.getpwuid(os.getuid()).pw_shell).resolve() == Path(fishpath).resolve()


@logic('wslconf')
def _wslconf(c):
    template = (c.repo/'scripts/wsl.conf.template').read_text().replace('__USER__',getpass.getuser())
    return (c.root/'etc/wsl.conf').read_text() == template


@logic('login', 'loginactivate')
def _login_check(c):
    ready = _login(c.repo,c.root,c.data['screen_theme'])
    return ready and (c.phase != 'loginactivate' or
                      ((c.root/'etc/systemd/system/display-manager.service').resolve().name == 'sddm.service' and
                       c.ok('systemctl','is-enabled','--quiet','sddm.service')))


@logic('projects')
def _projects_check(c):
    return _projects(c.repo,c.home,c.rows,c.probe)


@logic('repos')
def _repos(c):
    # Decided (picked or skipped) and every picked repo is a git checkout.
    import github_repos
    state = Path(os.environ.get('XDG_STATE_HOME',str(c.home/'.local/state')))/'dotfiles/bootstrap'
    return (github_repos.verified(state, lambda folder: c.ok('git','-C',folder,'rev-parse','--is-inside-work-tree'))
            and github_repos.decided(state))


@logic('services')
def _services(c):
    for rule in ('70-aula-f75-he.rules','70-rapoo-vt7.rules'):
        if (c.repo/'scripts/udev'/rule).read_bytes() != (c.root/'etc/udev/rules.d'/rule).read_bytes():
            return False
    units = ['virtlogd.socket'] + ['virt'+driver+'d'+suffix+'.socket' for driver in ('qemu','network','nodedev','storage','interface','secret') for suffix in ('','-ro','-admin')]
    return all(c.ok('systemctl','is-enabled','--quiet',unit) for unit in units) and all(getpass.getuser() in grp.getgrnam(g).gr_mem for g in ('libvirt','docker'))


@logic('appsdrive')
def _appsdrive(c):
    mount, apps = _drive(c.repo,c.probe)
    if not mount:
        declared = read_rows(c.repo/'scripts/apps-drive.conf')
        return not declared or c.probe(('findfs',declared[0].split('|')[0])) == 1
    conf = _ini(c.root/'etc/flatpak/installations.d/apps-drive.conf')
    return (conf.get('Installation "apps-drive"','Path',fallback='') == str(apps/'flatpak') and
            all((p).is_dir() for p in (apps/'AppImages',apps/'flatpak',mount/'Projects',mount/'Backups')) and
            c.ok('flatpak','--installation=apps-drive','remotes'))


@logic('desktop')
def _desktop(c):
    chosen, home = set(c.data['selection']), c.home
    if 'config:apps/swash' in chosen:
        statehome = Path(os.environ.get('XDG_STATE_HOME',home/'.local/state'))
        confhome = Path(os.environ.get('XDG_CONFIG_HOME',home/'.config'))
        # The migration intentionally permits later local edits; version
        # plus an extant preferences file proves the migration occurred.
        if json.loads((statehome/'dotfiles/swash-migration.json').read_text()).get('version') != 2 or not (confhome/'swash/settings.ini').is_file():
            return False
    if 'config:desktop/gtk' in chosen:
        for key,value in (('gtk-theme','adw-gtk3-dark'),('color-scheme','prefer-dark'),('cursor-theme','Bibata-Modern-Ice'),('cursor-size','24')):
            if not c.fish('test (gsettings get org.gnome.desktop.interface $argv[1] | string trim -c "\\\'") = $argv[2]',key,value):
                return False
        if 'Inherits=Bibata-Modern-Ice' not in (home/'.icons/default/index.theme').read_text():
            return False
    for row in read_rows(c.repo/'scripts/mimeapps-desktop.txt'):
        desktop, mimes = row.split('|',1)
        if not all(c.fish('test (xdg-mime query default $argv[1]) = $argv[2]',mime,desktop) for mime in mimes.split()):
            return False
    return c.ok('xdg-user-dirs-update','--help')


@logic('obs')
def _obs(c):
    # Do not read OBS websocket credentials. Minimal new read-only probe
    # must live next to configure.py to avoid duplicating its policy.
    config = os.environ.get('DOTFILES_OBS_CONFIG_ROOT',str(c.home/'.var/app/com.obsproject.Studio/config/obs-studio'))
    if not (Path(config)/'user.ini').is_file():
        # Never opened: OBS writes its config on first launch, and the phase
        # only edits an existing one. Every resume re-probes this, so once
        # OBS has been opened the phase runs and must pass the check.
        return True
    return c.ok('/usr/bin/python3','-B',str(c.repo/'apps/obs/configure.py'),'--check','--config-root',config)


@logic('vivaldi')
def _vivaldi(c):
    return (c.ok('/usr/bin/python3','-B',str(c.repo/'apps/vivaldi/look.py'),'check','--profile',os.environ.get('DOTFILES_VIVALDI_PROFILE',str(c.home/'.config/vivaldi/Default'))) and
            c.ok('systemctl','--user','is-enabled','--quiet','dotfiles-vivaldi-look.timer'))


@logic('verify')
def _verify(c):
    # This is the existing authoritative read-only selected verifier,
    # NOT re-running an installer and accepting its return code.
    return c.probe(c.command) == 0


def _declared(step, c):
    """modules.toml verify (every command exits 0) and verify_each (once per selected row)."""
    def fill(argv, row=None):
        out = tuple(arg.replace('{home}', str(c.home)).replace('{repo}', str(c.repo)) for arg in argv)
        return out if row is None else tuple(arg.replace('{row}', row) for arg in out)
    return (all(c.probe(fill(argv)) == 0 for argv in step.verify) and
            all(c.probe(fill(step.verify_each, row)) == 0 for row in (c.rows if step.verify_each else ())))


def _verifier(phase, repo, home, root, data, rows, configs, command, probe):
    step = _REGISTRY.steps.get(phase)
    c = Context(phase, repo, home, root, data, rows, configs, command, probe)
    if phase in LOGIC:
        actual = _safe(lambda: LOGIC[phase](c))
    elif step is not None and (step.verify or step.verify_each):
        actual = _safe(lambda: _declared(step, c))
    else:
        raise StateError('unmapped bootstrap phase: '+phase)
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
    every = catalog(repo,data['profile'])
    # D12: an owner package/config this profile doesn't have (config:shell/mise on windows) gates nothing;
    # feature: owners are opt-in switches and always gate.
    known = {item['id'] for item in every}
    items = [item for item in every if item['id'] in selected]
    phases = backend_inputs(repo,data['profile'])['phases']
    result = []
    for phase in phases:
        if phase not in MODULES:
            raise StateError('unmapped bootstrap phase: '+phase)
        own = [item for item in items if item['phase'] == phase]
        if phase in ('packages','aur','flatpak','appimage','npm','sfplugins','stow') and not own:
            continue
        owner = OWNERS.get(phase)
        if owner and (owner in known or owner.startswith('feature:')) and owner not in selected:
            continue
        if phase == 'projects' and ('feature:projects' not in selected or not any(x['id'].startswith('project:') for x in own)):
            continue
        if phase == 'prune' and ('feature:cleanup' not in selected or not data.get('cleanup_confirmed') or not any(x['id'].startswith('remove:') for x in own)):
            continue
        command = ('fish',str(repo/'bootstrap.fish'),'--profile',data['profile'],
                   '--selection',str(selection_file),'--only',phase,'--screen-theme',data['screen_theme'])
        rows = tuple(x['source_row'] for x in own if x['source_row'])
        configs = tuple(x['source_row'] for x in items if x['id'].startswith('config:'))
        step = _REGISTRY.steps[phase]
        relevant = own[:]
        if owner:
            relevant += [x for x in items if x['id'] == owner]
        # reads: other parts of the selection this step consults (selected_item in its fish phase).
        if 'all' in step.reads:
            relevant = items
        elif step.reads:
            prefixes = tuple(READS[kind] for kind in step.reads)
            relevant += [x for x in items if x['id'].startswith(prefixes)]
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
        inputs.update(step.inputs)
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
        # projects: public HTTPS clones, no account. repos: the phase itself guides
        # the GitHub sign-in (github_repos.py), so neither needs a Runner auth gate.
        seen = {task.id for task in result}
        depends = tuple(x for x in DEPENDENCIES.get(phase,()) if x in seen)
        if phase == 'verify':
            # Not the guided steps: skipping Hermes must not skip the final check.
            depends = tuple(task.id for task in result if not task.guided)
        result.append(Task(phase,command,_verifier(phase,repo,home,root,data,rows,configs,command,probe_backend),
                           inputs=tuple(sorted(inputs)),selection=tuple(sorted({x['id'] for x in relevant})),
                           depends=depends,auth=auth,cleanup=phase == 'prune',guided=step.guided))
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
