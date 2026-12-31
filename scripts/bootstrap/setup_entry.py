"""Interactive lifecycle connecting reviewed selections to the existing backend."""
import configparser
import json
import os
from pathlib import Path
import sys
import tempfile

from setup import catalog, drive_report_for, export_selection, resolve
import generations
import setup_logs
import undo
from setup_state import Journal, Runner, StateError, new_state, quiet_probe
from setup_ui import PAGES, WizardModel, checkpoint_action, failure_action, run_wizard


def installed_screen_theme(path=Path('/etc/sddm.conf.d/90-dotfiles-screen-theme.conf')):
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path)
        value = parser.get('Theme', 'Current', fallback='').removeprefix('silent-dotfiles-')
    except (OSError, configparser.Error):
        value = ''
    return value if value in ('rei', 'anime-sea', 'moon-wreck', 'berserk') else 'rei'


def pacman_installed(name):
    return quiet_probe(('pacman', '-Qq', '--', name)) == 0


def interactive_setup(repo, profile, *, resume=False, wizard=run_wizard, executor=None,
                      failure=failure_action, checkpoint=checkpoint_action, machine=None):
    """Review, then explicitly start or save. Resume never applies fresh defaults."""
    # executor=None: run_saved picks execute_saved with the reboot pause before the guided steps.
    journal = Journal()
    with journal.locked():
        saved = journal.load(repo)
        if saved is not None:
            # Required rows added to the repo after this selection was saved (a new winget package) join it:
            # nobody could have unticked them, and without them --resume stops at "required: <id>".
            have = set(saved['selection'])
            saved['selection'] = sorted(have | {item['id'] for item in catalog(repo, saved['profile'])
                                                if item['required']})
        if resume and saved is None:
            raise StateError('No saved setup; run ./bootstrap.sh to choose your installation.')
        if resume:
            # Reopen the saved choices on the page you left; nothing runs until Start.
            profile = saved['profile']
            machine = 'vm' if 'feature:vmguest' in saved['selection'] else (
                profile if profile in ('wsl', 'windows') else 'pc')
        review = resume
        while True:
            items = catalog(repo, profile)
            model = WizardModel(items, resolve, repo=repo, profile=profile,
                                screen_theme=installed_screen_theme(),
                                existing_run=saved is not None,
                                catalog_loader=lambda chosen: catalog(repo, chosen),
                                machine=machine, drive=drive_report_for(repo), installed=pacman_installed,
                                resume_page=(saved or {}).get('wizard_page'))
            if saved is not None and saved['profile'] == profile:
                model.choices = {item['id']: item['id'] in saved['selection'] for item in items}
                model.screen_theme = saved['screen_theme']
                model.cleanup_confirmed = saved.get('cleanup_confirmed', False)
            if review:
                model.page, review = model.resume_page, False
            decision = wizard(model)
            machine = decision.get('machine', machine)
            if decision['action'] == 'resume':
                if saved is None:
                    raise StateError('No saved setup to resume.')
            else:
                if decision['action'] not in ('save', 'start'):
                    raise StateError('Only an explicit Start decision authorizes installation.')
                data = new_state(repo, decision['profile'], decision['selected'], decision['screen_theme'])
                data['cleanup_confirmed'] = decision['cleanup_confirmed']
                data['wizard_page'] = decision.get('page', len(PAGES) - 1)
                if saved is not None and saved['profile'] == data['profile']:
                    data['tasks'] = saved['tasks']
                journal.save(data)
                saved = data
                if decision['action'] == 'save':
                    print('Choices saved. Resume manually with ./bootstrap.sh --resume')
                    return 0
            result = run_saved(repo, journal, saved, executor=executor, failure=failure, checkpoint=checkpoint)
            if result == 'back':
                profile = saved['profile']
                continue
            return result


RESUME_MARKER = 'resume-at-login'


def _drive_mount(repo):
    """Mount point from scripts/apps-drive.conf (LABEL=FILES|/mnt/FILES|...), or None."""
    try:
        lines = (Path(repo) / 'scripts/apps-drive.conf').read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        line = line.strip()
        if line and not line.startswith('#'):
            fields = line.split('|')
            return Path(fields[1]) if len(fields) > 1 and fields[1] else None
    return None


def move_to_drive(repo, journal, saved, *, home=None, mount=None, mounted=os.path.ismount,
                  task_builder=None, out=print):
    """Move a home-folder clone to <drive>/Projects/dotfiles, like the main PC has it.

    Only once the apps-drive step made the drive mount at boot: config links into an
    unmounted drive would break the desktop. Config links are pointed at the new place,
    the old path becomes a link to it (for anything that saved it), and finished steps
    stay done. Returns where the repo is now. Hold journal.locked().
    """
    import shutil
    from setup_state import fingerprint
    old = Path(repo)
    home = Path(home) if home is not None else Path.home()
    mount = Path(mount) if mount is not None else _drive_mount(old)
    if (saved['tasks'].get('appsdrive', {}).get('status') != 'done' or mount is None or not mounted(mount)
            or old.is_symlink()):
        return old
    old = old.resolve()
    if old.is_relative_to(mount.resolve()):
        return old
    target = mount / 'Projects' / old.name
    if target.exists() or target.is_symlink():
        out(f'{target} already exists: the dotfiles stay in {old}.')
        return old
    if task_builder is None:
        from setup_tasks import build_tasks
        task_builder = build_tasks
    selection = journal.root / 'selection.json'
    before = {task.id: (task, fingerprint(task, old)) for task in task_builder(old, saved, selection)}

    out(f'Moving the dotfiles to the {mount.name} drive: {target}')
    staging = target.with_name(f'.{target.name}.moving')
    try:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(old, staging, symlinks=True)
        os.rename(staging, target)
    except OSError as error:
        shutil.rmtree(staging, ignore_errors=True)
        out(f'Could not copy them ({error.strerror}): they stay in {old}.')
        return old
    new = target.resolve()

    # Config links: each file a stow package owns that points into the old clone.
    for package in sorted(p for p in (new / 'config').glob('*/*') if p.is_dir()):
        for rel in undo.stow_files(package):
            link = home / rel
            if not link.is_symlink():
                continue
            pointed = Path(os.path.normpath(link.parent / os.readlink(link)))
            if not pointed.is_relative_to(old):
                continue
            fresh = link.with_name(f'.{link.name}.relink')
            fresh.unlink(missing_ok=True)
            fresh.symlink_to(os.path.relpath(new / pointed.relative_to(old), link.parent))
            os.replace(fresh, link)

    after = {task.id: task for task in task_builder(new, saved, selection)}
    for ident, record in saved['tasks'].items():
        if ident in before and ident in after and record.get('fingerprint') == before[ident][1]:
            record['fingerprint'] = fingerprint(after[ident], new)
    saved['repo'] = str(new)
    journal.save(saved)

    parked = old.with_name(f'.{old.name}.moved')
    os.rename(old, parked)
    old.symlink_to(new)
    shutil.rmtree(parked, ignore_errors=True)
    out(f'Done. {old} now points there; resume with {new}/bootstrap.sh --resume.')
    return new


def _reboot():
    import subprocess
    return subprocess.call(['systemctl', 'reboot'])


def offer_reboot(repo, journal, reasons, *, left, guided=False, before_reboot=None, ask=undo._ask,
                 reboot=_reboot, out=print):
    """Steps whose changes only apply after a reboot ran: ask, and reboot only on an explicit yes.
    Returns True when rebooting.

    With steps still left, a one-shot marker makes the next login open a terminal that
    continues (config/desktop/hypr/.local/bin/dotfiles-resume-at-login, run by Hyprland at start).
    guided: asked before the GitHub/repos/Hermes steps, so they run on the finished desktop.
    """
    if not reasons:
        return False
    if guided:
        out('System setup finished. Reboot before the GitHub and Hermes steps: these take effect '
            'and the desktop starts with your look (Hyprland, Noctalia): ' + ', '.join(reasons) + '.')
    else:
        out('Reboot needed so these take effect: ' + ', '.join(reasons) + '.')
    if not ask('Reboot now?'):
        out('Reboot when you can' + ('; then run ./bootstrap.sh --resume to continue.' if left and not guided else '.'))
        return False
    if before_reboot is not None:
        repo = before_reboot()  # e.g. move the dotfiles to the drive; resume from where they are now
    if left:
        marker = journal.root / RESUME_MARKER
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(str(Path(repo).resolve()) + '\n')
        out('After you log in again, a terminal opens and continues the setup (./bootstrap.sh --resume).')
    reboot()
    return True


class GuidedReboot:
    """Runner.before_guided: offer the reboot before the guided steps when one is due."""

    def __init__(self, repo, journal, saved, *, before, offer=offer_reboot, relocate=None):
        self.repo, self.journal, self.saved, self.before, self.offer = repo, journal, saved, before, offer
        self.relocate = relocate  # on yes: dotfiles to the FILES drive, so the next login resumes there
        self.asked = False

    def __call__(self):
        reasons = _reboot_reasons(self.before, self.saved)
        if not reasons:
            return True
        self.asked = True
        move = None
        if self.relocate is not None:
            def move():
                return self.relocate(self.repo, self.journal, self.saved)
        return not self.offer(self.repo, self.journal, reasons, left=True, guided=True, before_reboot=move)


def _reboot_reasons(before, saved):
    import registry
    steps = registry.load().steps
    return [steps[ident].reboot for ident, record in saved['tasks'].items()
            if ident in steps and steps[ident].reboot and record.get('status') == 'done'
            and record.get('attempts', 0) > before.get(ident, 0)]


def run_saved(repo, journal, saved, *, executor=None, failure=failure_action, checkpoint=checkpoint_action,
              reboot_offer=None, relocate=None):
    """Run the saved selection; handle the failure, sign-in and session menus. Returns the exit code, or
    'back' when you chose to go back to your choices. Hold journal.locked()."""
    if reboot_offer is None:
        reboot_offer = offer_reboot
    if relocate is None:
        relocate = move_to_drive
    (journal.root / RESUME_MARKER).unlink(missing_ok=True)
    before = {ident: record.get('attempts', 0) for ident, record in saved['tasks'].items()}
    pause = GuidedReboot(repo, journal, saved, before=before, offer=reboot_offer, relocate=relocate)
    if executor is None or executor is execute_saved:
        def executor(repo, journal, data):
            return execute_saved(repo, journal, data, before_guided=pause)

    def finish(code):
        import registry
        titles = {s.id: s.title for s in registry.load().steps.values()}
        later = [titles.get(i, i) for i, record in saved['tasks'].items() if record.get('error') == 'skipped']
        if later and code != 130:
            print('Skipped for now: ' + ', '.join(later) + '. ./bootstrap.sh --resume offers them again.')
        if code == 0 and saved['profile'] == 'desktop':
            print('Left for you, when you need them:\n'
                  '  - Salesforce orgs: sf org login web --alias DEV\n'
                  '  - tauri-app: copy .env.example to .env and fill TMDB_API_KEY / RAWG_API_KEY\n'
                  '  - Android (optional): open Android Studio once to install the SDK into ~/Android/Sdk')
        if code != 130:
            # Only after a clean run: a failure means you are still fixing things here.
            where = relocate(repo, journal, saved) if code == 0 else repo
            if not pause.asked:
                reboot_offer(where, journal, _reboot_reasons(before, saved), left=code != 0)
        return code
    while True:
        try:
            code = executor(repo, journal, saved)
        except KeyboardInterrupt:
            code = 130  # Ctrl+C between steps; the journal already holds the progress
        if code == 23:
            return code  # rebooting; the guided steps continue after the next login
        if code == 0:
            number = generations.Generations(journal.root, repo).record(saved)
            print('Selected setup verified. No session transition was performed.')
            print(f'Saved as generation {number}: ./bootstrap.sh --generations lists them, '
                  '--diff shows what changed since.')
            return finish(0)
        if code == 1:
            task = next((name for name, value in saved['tasks'].items()
                         if value['status'] == 'failed'), 'installation')
            titles = setup_logs._titles()
            logs = journal.root / 'logs'
            while True:
                action = failure(task, title=titles.get(task, (task,))[0],
                                 lines=setup_logs.tail(logs, task),
                                 log=str(setup_logs.log_path(logs, task)),
                                 undo=undo.Store(journal.root / 'undo').available(task))
                if action != 'undo':
                    break
                undo.undo_step(journal, saved, task)
                if sys.stdin.isatty():
                    input('Press Enter to go back to the menu...')
            if action == 'retry':
                continue
            if action == 'back':
                return 'back'
        elif code in (20, 21, 22):
            message = {
                20: 'Authentication is still required. Restore/unlock the selected key or finish account sign-in; Continue re-probes access.',
                21: 'A new login session and the required effective permissions are still needed. Save, log in again, then run ./bootstrap.sh --resume.',
                22: 'A confirmed reboot is still pending. Save, reboot yourself, then run ./bootstrap.sh --resume.',
            }[code]
            if checkpoint(message) == 'continue':
                continue
        print(('Interrupted. ' if code == 130 else '') +
              'Progress saved. Resume manually with ./bootstrap.sh --resume')
        return finish(code)


def execute_saved(repo, journal, data, *, task_builder=None, backend=None, before_guided=None):
    """Hold journal.locked() while calling. Validate selections before any phase."""
    payload = dict(schema=1, repo=str(Path(repo).resolve()), profile=data['profile'],
                   selected=data['selection'], screen_theme=data['screen_theme'],
                   cleanup_confirmed=data['cleanup_confirmed'])
    # The selection is metadata only; create it atomically with private permissions.
    fd, name = tempfile.mkstemp(prefix='.selection-', dir=journal.root)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(payload, stream, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        export_selection(repo, data['profile'], name)
        target = journal.root / 'selection.json'
        os.replace(name, target)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    if task_builder is None:
        from setup_tasks import build_tasks
        task_builder = build_tasks
    tasks = task_builder(Path(repo), data, target)
    os.environ['DOTFILES_WIZARD'] = '1'  # steps print only their own work (scripts/bootstrap/run.fish)
    journal.save(data)
    guard = None
    if backend is None:
        backend = setup_logs.StepLog(journal.root / 'logs')
        guard = undo.Guard(journal.root / 'undo', repo)
    return Runner(journal, data, backend=backend, guard=guard, before_guided=before_guided).run(tasks)
