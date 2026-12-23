"""./bootstrap.sh --sync: bring this device up to the latest pushed dotfiles.

1. Refuse when unsafe: no upstream, uncommitted changes to tracked files, or a
   branch that diverged from its upstream. Nothing is stashed, merged or reset;
   exit 3 with the commands to look at it. (Untracked files don't block: git
   itself refuses a fast-forward that would overwrite one.)
2. git fetch, then git merge --ff-only @{u}.
3. Preview: the new commits, the steps that will re-run (the same fingerprint
   rule --resume uses, so the two can't disagree), new default items that get
   added, and packages another device dropped that are still installed here.
4. Ask: Start / Save and exit. Dropped packages are never removed by default:
   that takes its own menu row plus "Yes, really remove them", and goes through
   phases/prune.fish's pacman -Rp preflight.
5. Run through the normal Runner (logs, failure menu, undo, resume); a
   successful run records a new generation.

No timer or notifier: devices sync only when you run this.
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess

from setup_state import Journal, fingerprint, quiet_probe, terminal_backend

SHOW = 20


@dataclass
class Check:
    ok: bool
    lines: list = field(default_factory=list)
    behind: int = 0
    upstream: str = ''


def _git(repo, *args):
    try:
        done = subprocess.run(['git', '-C', str(repo), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, check=False)
    except OSError:
        return 127, ''
    return done.returncode, done.stdout


def check(repo):
    code, upstream = _git(repo, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}')
    if code != 0:
        return Check(False, ['This branch has no upstream to sync from; nothing was changed.',
                             'Set one with: git branch --set-upstream-to=origin/main'])
    upstream = upstream.strip()
    code, dirty = _git(repo, 'status', '--porcelain', '--untracked-files=no')
    if code != 0 or dirty.strip():
        rows = dirty.splitlines()
        return Check(False, ['Uncommitted changes in the dotfiles; nothing was changed:',
                             *['  ' + row for row in rows[:SHOW]],
                             *([f'  ... and {len(rows) - SHOW} more'] if len(rows) > SHOW else []),
                             'Commit or discard them first (see: git status), then run --sync again.'])
    try:  # stderr stays on the terminal: progress, and any sign-in prompt
        fetched = subprocess.run(['git', '-C', str(repo), 'fetch', '--quiet'], stdin=None, check=False).returncode
    except OSError:
        fetched = 127
    if fetched != 0:
        return Check(False, [f'Could not fetch {upstream}; nothing was changed. Check the network and try again.'])
    code, counts = _git(repo, 'rev-list', '--left-right', '--count', 'HEAD...@{u}')
    ahead, behind = (int(n) for n in counts.split()) if code == 0 else (0, 0)
    sha = _git(repo, 'rev-parse', '@{u}')[1].strip()
    if ahead and behind:
        return Check(False, [f'This checkout and {upstream} have diverged: {ahead} commit(s) here are not on it, '
                             f'and {behind} new on {upstream} are not here. Nothing was changed.',
                             'Look with: git log --oneline @{u}..HEAD and git log --oneline HEAD..@{u}',
                             'then rebase or merge yourself and run --sync again.'], behind, sha)
    lines = [f'{ahead} local commit(s) not pushed yet; they stay as they are.'] if ahead else []
    return Check(True, lines, behind, sha)


def fast_forward(repo):
    return subprocess.run(['git', '-C', str(repo), 'merge', '--ff-only', '--quiet', '@{u}'], check=False).returncode


def commits(repo, old, new):
    if not old or old == new:
        return []
    code, out = _git(repo, 'log', '--oneline', '--no-decorate', f'{old}..{new}')
    rows = out.splitlines() if code == 0 else []
    return rows[:SHOW] + ([f'... and {len(rows) - SHOW} more'] if len(rows) > SHOW else [])


def head(repo):
    return _git(repo, 'rev-parse', 'HEAD')[1].strip()


def installed(ident):
    for prefix in ('package:pacman:', 'package:aur:'):
        if ident.startswith(prefix):
            return quiet_probe(('pacman', '-Qq', '--', ident.removeprefix(prefix))) == 0
    if ident.startswith('app:flatpak:'):
        return quiet_probe(('flatpak', 'info', ident.removeprefix('app:flatpak:'))) == 0
    return False


def changed_steps(tasks, data, rerun=frozenset()):
    """(run, recheck): steps the Runner runs (not done, or inputs changed), and the done steps that
    depend on them, which it re-checks and runs only if their check fails. Same rule as --resume.
    rerun steps (modules.toml rerun = true) run again whenever anything runs at all."""
    run, recheck = [], []
    for task in tasks:
        record = data['tasks'].get(task.id) or {}
        if record.get('status') != 'done' or record.get('fingerprint') != fingerprint(task, data['repo']):
            run.append(task.id)
        elif set(task.depends) & set(run + recheck):
            recheck.append(task.id)
    if run:
        order = [task.id for task in tasks]
        run = [ident for ident in order if ident in run or ident in rerun]
        recheck = [ident for ident in recheck if ident not in rerun]
    return run, recheck


def plan(repo, data, items, baseline, *, task_builder, selection_file, installed=installed):
    """baseline: catalog IDs as of the last sync, so only new defaults are added."""
    from setup import resolve
    ids = {item['id'] for item in items}
    keep = {ident for ident in data['selection'] if ident in ids}
    added = sorted(item['id'] for item in items
                   if item['default'] and item['id'] not in baseline and item['id'] not in keep)
    want = keep | set(added)
    selection = resolve(items, {item['id']: item['required'] or item['id'] in want for item in items})['selected']
    gone = sorted(ident for ident in data['selection'] if ident not in ids)
    dropped = [i.split(':', 2)[2] for i in gone if i.startswith(('package:pacman:', 'package:aur:')) and installed(i)]
    apps = [i.split(':', 2)[2] for i in gone if i.startswith('app:flatpak:') and installed(i)]
    tasks = task_builder(Path(repo), dict(data, selection=selection), selection_file)
    import registry
    steps, recheck = changed_steps(tasks, dict(data, selection=selection), registry.load().rerun())
    return dict(selection=selection, added=added, dropped=dropped, dropped_apps=apps, steps=steps, recheck=recheck)


def remove_packages(repo, profile, names, *, backend=terminal_backend):
    """Same checks as the cleanup page's removals: phases/prune.fish with a private list."""
    root = Journal().root
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / 'sync-remove.txt'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as handle:
        handle.write(''.join(name + '\n' for name in names))
    try:
        return backend(('fish', str(Path(repo) / 'bootstrap.fish'), '--profile', profile, '--only', 'prune',
                        '--remove', str(path)))
    finally:
        path.unlink(missing_ok=True)


def _choose(title, options, body):
    import curses
    from setup_ui import _action_menu
    return curses.wrapper(_action_menu, title, options, body)


def run(repo, *, choose=_choose, execute=None, remove=remove_packages, out=print):
    import generations
    import registry
    from setup import catalog
    from setup_tasks import build_tasks
    repo = Path(repo)
    if execute is None:
        from setup_entry import run_saved
        execute = run_saved
    journal = Journal()
    with journal.locked():
        saved = journal.load(repo)
        if saved is None:
            out('No saved setup: run ./bootstrap.sh first.')
            return 1
        result = check(repo)
        for line in result.lines:
            out(line)
        if not result.ok:
            return 3
        gen = generations.Generations(journal.root, repo).latest()
        baseline = set(gen['catalog']) if gen and 'catalog' in gen else {
            item['id'] for item in catalog(repo, saved['profile'])}
        old = (gen or {}).get('sha') or head(repo)
        if result.behind:
            out(f'Fetching {result.behind} new commit(s)...')
            if fast_forward(repo) != 0:
                out('git refused the fast-forward (a local file would be overwritten?); nothing else was changed.')
                return 3
        new = result.upstream or head(repo)
        items = catalog(repo, saved['profile'])
        planned = plan(repo, saved, items, baseline, task_builder=build_tasks,
                       selection_file=journal.root / 'selection.json')
        news = commits(repo, old, new)
        if not (news or planned['steps'] or planned['added'] or planned['dropped'] or planned['dropped_apps']):
            out(f'Up to date at {new[:7]}: nothing to run.')
            return 0
        titles = {ident: step.title for ident, step in registry.load().steps.items()}
        body = []
        if news:
            body += [f'New commits since {old[:7]}:'] + ['  ' + row for row in news]
        if planned['steps']:
            body += ['Steps that will run again:'] + [f"  {titles.get(s, s)} ({s})" for s in planned['steps']]
        if planned.get('recheck'):
            body += ['Re-checked, and run only if the check fails:',
                     '  ' + ', '.join(planned['recheck'])]
        if planned['added']:
            body += ['New items that will be installed:'] + ['  ' + ident for ident in planned['added']]
        if planned['dropped']:
            body += ['Dropped on another device, still installed here (kept unless you choose to remove):']
            body += ['  ' + name for name in planned['dropped']]
        if planned['dropped_apps']:
            body += ['Flatpak apps dropped on another device (remove one with: flatpak uninstall APP):']
            body += ['  ' + name for name in planned['dropped_apps']]
        options = [('start', f"Start: run {len(planned['steps'])} step(s)")]
        can_remove = planned['dropped'] and saved['profile'] == 'desktop'
        if can_remove:
            options.append(('remove', f"Start, then remove the {len(planned['dropped'])} dropped package(s)"))
        options.append(('save', 'Save and exit: nothing runs now; --sync or --resume later'))
        for line in body:
            out(line)
        choice = choose(f'Sync to {new[:7]}', options, body)
        remove_now = False
        if choice == 'remove':
            remove_now = choose('Remove these packages? They were dropped from the lists on another device.',
                                [('yes', 'Yes, really remove them'), ('no', 'No, keep them')],
                                ['  ' + name for name in planned['dropped']]) == 'yes'
            choice = 'start'
        saved['selection'] = planned['selection']
        journal.save(saved)
        if choice != 'start':
            out('Saved. Nothing ran; run ./bootstrap.sh --sync or --resume when ready.')
            return 0
        code = execute(repo, journal, saved)
        if code == 'back':
            out('Change your choices with ./bootstrap.sh --resume; the sync is saved.')
            return 0
        if code != 0:
            if remove_now:
                out('The dropped packages were kept because a step did not finish.')
            return code
        if remove_now:
            return remove(repo, saved['profile'], planned['dropped'])
        return 0
