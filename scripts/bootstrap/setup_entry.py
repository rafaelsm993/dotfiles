"""Interactive lifecycle connecting reviewed selections to the existing backend."""
import configparser
import json
import os
from pathlib import Path
import tempfile

from setup import catalog, drive_report_for, export_selection, resolve
from setup_state import Journal, Runner, StateError, new_state, quiet_probe, terminal_backend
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
    if executor is None:
        executor = execute_saved
    journal = Journal()
    with journal.locked():
        saved = journal.load(repo)
        if resume and saved is None:
            raise StateError('No saved setup; run ./bootstrap.sh to choose your installation.')
        if resume:
            # Reopen the saved choices on the page you left; nothing runs until Start.
            profile = saved['profile']
            machine = 'vm' if 'feature:vmguest' in saved['selection'] else ('wsl' if profile == 'wsl' else 'pc')
        review = resume
        run_saved = False
        while True:
            if not run_saved:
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
            run_saved = True
            try:
                code = executor(repo, journal, saved)
            except KeyboardInterrupt:
                code = 130  # Ctrl+C between steps; the journal already holds the progress
            if code == 0:
                print('Selected setup verified. No session transition was performed.')
                return 0
            if code == 1:
                task = next((name for name, value in saved['tasks'].items()
                             if value['status'] == 'failed'), 'installation')
                action = failure(task)
                if action == 'retry':
                    continue
                if action == 'back':
                    profile = saved['profile']
                    run_saved = False
                    continue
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
            return code


def execute_saved(repo, journal, data, *, task_builder=None, backend=terminal_backend):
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
    journal.save(data)
    return Runner(journal, data, backend=backend).run(tasks)
