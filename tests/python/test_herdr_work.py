"""dotfiles-herdr-work: the herdr new-tab / new-workspace wizard. A tab is either a
plain folder or its own git worktree (own branch), so switching branch in one tab
never changes another tab's files."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'config/terminal/herdr/.local/bin/dotfiles-herdr-work'
HERDR_TOML = ROOT / 'config/terminal/herdr/.config/herdr/config.toml'


def load():
    sys.dont_write_bytecode = True  # no __pycache__ inside the stow package
    loader = importlib.machinery.SourceFileLoader('herdr_work', str(SCRIPT))
    spec = importlib.util.spec_from_loader('herdr_work', loader)
    assert spec
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


class FakeHerdr:
    """Records herdr calls; panes maps pane cwd per workspace."""

    def __init__(self, panes=None, labels=None):
        self.calls, self.panes, self.labels = [], panes or {}, labels or {}

    def pane_tabs(self, workspace=None):
        return [(cwd, self.labels.get(cwd, 'tab')) for cwd in self.pane_cwds(workspace)]

    def pane_cwds(self, workspace=None):
        if workspace:
            return list(self.panes.get(workspace, []))
        return [cwd for cwds in self.panes.values() for cwd in cwds]

    def tab_create(self, workspace, cwd, label):
        self.calls.append(('tab_create', workspace, str(cwd), label))

    def workspace_create(self, cwd, label):
        self.calls.append(('workspace_create', str(cwd), label))
        return 'w9:t1'

    def tab_rename(self, tab, label):
        self.calls.append(('tab_rename', tab, label))


class Script:
    """Answers prompts in order: choose() gets a label substring, ask() gets text (None = Esc)."""

    def __init__(self, *answers):
        self.answers, self.seen, self.messages = list(answers), [], []

    def choose(self, prompt, options):
        self.seen.append((prompt, list(options)))
        want = self.answers.pop(0)
        if want is None:
            return None
        matches = [i for i, option in enumerate(options) if want in option]
        assert matches, f'{want!r} not in {options}'
        return matches[0]

    def ask(self, prompt, default=''):
        self.seen.append((prompt, default))
        answer = self.answers.pop(0)
        return default if answer == '' else answer

    def say(self, message):
        self.messages.append(message)


class HerdrWork(unittest.TestCase):
    def setUp(self):
        self.work = load()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.tmp / 'tramontina-sf'
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        (self.repo / '.gitignore').write_text('/*\n!/force-app\n!.gitignore\n')
        (self.repo / 'force-app').mkdir()
        (self.repo / 'force-app/A.cls').write_text('a')
        git(self.repo, 'add', '.')
        git(self.repo, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init')
        git(self.repo, 'branch', 'tickets/OSF-2274')
        git(self.repo, 'switch', '-q', '-c', 'Intelipost-API')
        (self.repo / 'sfdx-project.json').write_text('{}')  # untracked tooling
        (self.repo / 'node_modules').mkdir()
        rules = self.tmp / 'rules.toml'
        rules.write_text('[repos.tramontina-sf]\ncopy = ["sfdx-project.json"]\nlink = ["node_modules"]\n')
        os.environ['DOTFILES_WORKTREE_RULES'] = str(rules)
        self.addCleanup(os.environ.pop, 'DOTFILES_WORKTREE_RULES', None)
        self.cgapp = self.tmp / 'tramontina-cgapp'
        self.cgapp.mkdir()


    def test_text_prompt_works_without_readline(self):
        # Windows Python has no readline: the wizard still asks, showing the default in brackets.
        import builtins
        real_import = builtins.__import__
        def no_readline(name, *a, **k):
            if name == 'readline':
                raise ModuleNotFoundError(name)
            return real_import(name, *a, **k)
        asked = []
        with unittest.mock.patch('builtins.__import__', no_readline), \
             unittest.mock.patch('builtins.input', lambda p: asked.append(p) or ''):
            self.assertEqual(self.work.Terminal().ask('Branch', 'main'), 'main')
        self.assertIn('[main]', asked[0])

    def test_picker_talks_utf8_to_fzf_on_every_os(self):
        # Windows Python defaults pipes to the ANSI code page: "Other folder…" reached fzf as "Other folder�".
        seen = {}
        def run(argv, **kwargs):
            seen.update(kwargs)
            return subprocess.CompletedProcess(argv, 1, '', '')
        with unittest.mock.patch.object(self.work.subprocess, 'run', run):
            self.work.Terminal().choose('T', ['Other folder…'])
        self.assertEqual(seen.get('encoding'), 'utf-8')

    def test_picker_shell_on_windows_is_msys2_sh(self):
        # Native fzf runs --with-shell through CreateProcess: use MSYS2's sh by its full path.
        with unittest.mock.patch.object(self.work.os, 'name', 'nt'):
            self.assertIn('--with-shell=C:/msys64/usr/bin/sh.exe -c', self.work.fzf_args('T'))
        self.assertIn('--with-shell=sh -c', self.work.fzf_args('T'))
    def run_tab(self, ui, herdr, cwd=None):
        return self.work.Wizard(herdr, ui).new_tab('w5', Path(cwd or self.repo))

    def test_own_branch_tab_gets_its_own_folder_and_leaves_the_other_tab_alone(self):
        herdr = FakeHerdr({'w5': [str(self.repo)]})  # INTELIPOST tab already uses the checkout
        ui = Script(str(self.repo), 'Own branch', 'tickets/OSF-2274', 'VISIT SEARCH')
        self.run_tab(ui, herdr)
        wt = self.tmp / 'tramontina-sf-worktrees/tickets-OSF-2274'
        self.assertEqual(herdr.calls, [('tab_create', 'w5', str(wt), 'VISIT SEARCH')])
        self.assertEqual(git(wt, 'branch', '--show-current'), 'tickets/OSF-2274')
        self.assertEqual(git(self.repo, 'branch', '--show-current'), 'Intelipost-API', 'other tab untouched')
        self.assertTrue((wt / 'sfdx-project.json').is_file() and (wt / 'node_modules').is_symlink(), 'tooling prepared')
        self.assertIn('Own branch', ui.seen[1][1][0], 'a checkout already open in this workspace defaults to its own branch')

    def test_new_branch_from_a_base(self):
        herdr = FakeHerdr({'w5': [str(self.repo)]})
        ui = Script(str(self.repo), 'Own branch', 'New branch', 'feature/x', 'main', '')
        self.run_tab(ui, herdr)
        wt = self.tmp / 'tramontina-sf-worktrees/feature-x'
        self.assertEqual(git(wt, 'branch', '--show-current'), 'feature/x')
        self.assertEqual(git(wt, 'rev-parse', 'HEAD'), git(self.repo, 'rev-parse', 'main'))
        self.assertEqual(herdr.calls[0][3], 'feature/x', 'tab named after the branch by default')

    def test_branch_already_in_a_folder_reuses_it(self):
        wt = self.tmp / 'tramontina-sf-worktrees/tickets-OSF-2274'
        git(self.repo, 'worktree', 'add', '-q', str(wt), 'tickets/OSF-2274')
        herdr = FakeHerdr({'w5': [str(self.repo)]})
        self.run_tab(Script(str(self.repo), 'Own branch', 'tickets/OSF-2274', 'VS'), herdr)
        self.assertEqual(herdr.calls, [('tab_create', 'w5', str(wt), 'VS')])
        self.assertEqual(len(git(self.repo, 'worktree', 'list').splitlines()), 2, 'no extra worktree')

    def test_branch_of_the_main_checkout_opens_the_main_folder(self):
        herdr = FakeHerdr({'w5': []})
        self.run_tab(Script(str(self.repo), 'Own branch', 'Intelipost-API', 'INTELIPOST'), herdr)
        self.assertEqual(herdr.calls, [('tab_create', 'w5', str(self.repo), 'INTELIPOST')])

    def test_branch_checked_out_in_a_folder_another_tab_uses_is_refused(self):
        git(self.repo, 'switch', '-q', 'tickets/OSF-2274')  # INTELIPOST's folder is on the wanted branch
        herdr = FakeHerdr({'w5': [str(self.repo)]}, labels={str(self.repo): 'INTELIPOST'})
        ui = Script(str(self.repo), 'Own branch', 'tickets/OSF-2274')
        self.run_tab(ui, herdr)
        self.assertEqual(herdr.calls, [], 'never silently shares the other tab\'s folder')
        self.assertIn('tickets/OSF-2274  (in tab INTELIPOST)', ui.seen[2][1])
        self.assertTrue(any('INTELIPOST' in m and 'git switch' in m for m in ui.messages), ui.messages)

    def test_sharing_a_folder_in_use_says_so(self):
        herdr = FakeHerdr({'w5': [str(self.repo)]}, labels={str(self.repo): 'INTELIPOST'})
        ui = Script(str(self.repo), 'Share', 'X')
        self.run_tab(ui, herdr)
        self.assertIn('Share with INTELIPOST (Intelipost-API): same files, a branch switch changes both', ui.seen[1][1])

    def test_share_folder_and_plain_folders(self):
        herdr = FakeHerdr({'w5': []})
        ui = Script(str(self.repo), 'Share this folder', '')
        self.run_tab(ui, herdr)
        self.assertIn('Share this folder (Intelipost-API)', ui.seen[1][1][0], 'unused checkout defaults to sharing it')
        self.assertEqual(herdr.calls[-1], ('tab_create', 'w5', str(self.repo), 'tramontina-sf'))
        self.run_tab(Script('Other folder', str(self.cgapp), 'CG APP'), herdr)
        self.assertEqual(herdr.calls[-1], ('tab_create', 'w5', str(self.cgapp), 'CG APP'), 'non-git folder: no branch question')

    def test_blank_terminal_is_first_and_asks_nothing_else(self):
        herdr = FakeHerdr({'w5': [str(self.repo)]})
        ui = Script('Blank terminal')
        self.run_tab(ui, herdr)
        self.assertTrue(ui.seen[0][1][0].startswith('+ Blank terminal'), ui.seen[0][1])
        self.assertEqual(herdr.calls, [('tab_create', 'w5', str(self.repo), None)], 'like the + button: default name')
        self.assertEqual(len(ui.seen), 1)

    def test_picker_is_vim_friendly(self):
        args = self.work.fzf_args('Folder')
        binds = ','.join(a.split('=', 1)[1] for a in args if a.startswith('--bind='))
        self.assertIn('--no-input', args, 'starts in normal mode: letters move, they do not filter')
        for bind in ('j:down', 'k:up', 'g:first', 'G:last', 'l:accept', 'q:abort', 'ctrl-d:half-page-down', 'ctrl-u:half-page-up'):
            self.assertIn(bind, binds)
        self.assertIn('/:show-input+unbind(', binds, '/ starts filtering, like vim search')
        self.assertIn('esc:transform:', binds, 'Esc leaves filtering first, then cancels')
        self.assertTrue(any(a.startswith('--with-shell=sh') for a in args), 'transform must not run under fish')

    def test_picker_options_are_accepted_by_real_fzf(self):
        # sanity: config is accepted by the real fzf (no "unknown action" errors)
        r = subprocess.run(['fzf', *self.work.fzf_args('T'), '--filter=b'], input='0\talpha\n1\tbeta\n', capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), '1\tbeta')

    def test_projects_are_the_git_repos_in_the_projects_folder(self):
        root = self.tmp / 'proj'
        for name, repo in (('b-private', True), ('a-public', True), ('notes', False), ('.hidden', True)):
            (root / name).mkdir(parents=True)
            if repo:
                (root / name / '.git').mkdir()
        self.assertEqual([p.name for p in self.work.default_projects(root)], ['a-public', 'b-private'])

    def test_folder_choices_list_current_dir_workspace_tabs_and_projects(self):
        herdr = FakeHerdr({'w5': [str(self.cgapp), str(self.repo / 'force-app')]})
        ui = Script(None)
        self.work.Wizard(herdr, ui, projects=[self.tmp / 'dotfiles']).new_tab('w5', self.cgapp)
        options = ui.seen[0][1]
        self.assertEqual(options[1], f'{self.cgapp}  (current)')
        self.assertIn(str(self.repo), options, 'repo root of another tab, not its subfolder')
        self.assertIn(str(self.tmp / 'dotfiles'), options)
        self.assertEqual(herdr.calls, [], 'Esc creates nothing')

    def test_new_workspace_named_work_with_first_tab(self):
        herdr = FakeHerdr()
        self.work.Wizard(herdr, Script('', 'Other folder', str(self.cgapp), 'CG APP')).new_workspace(self.repo)
        self.assertEqual(herdr.calls, [('workspace_create', str(self.cgapp), 'WORK'), ('tab_rename', 'w9:t1', 'CG APP')])

    def test_cancel_at_any_step_changes_nothing(self):
        herdr = FakeHerdr({'w5': [str(self.repo)]})
        for answers in ([str(self.repo), None], [str(self.repo), 'Own branch', None], [str(self.repo), 'Own branch', 'New branch', None]):
            self.run_tab(Script(*answers), herdr)
        self.assertEqual(herdr.calls, [])
        self.assertEqual(len(git(self.repo, 'worktree', 'list').splitlines()), 1)

    def test_remove_unused_branch_folders(self):
        clean = self.tmp / 'tramontina-sf-worktrees/clean'
        dirty = self.tmp / 'tramontina-sf-worktrees/dirty'
        busy = self.tmp / 'tramontina-sf-worktrees/busy'
        for path, branch in ((clean, 'c'), (dirty, 'd'), (busy, 'b')):
            git(self.repo, 'worktree', 'add', '-q', '-b', branch, str(path), 'main')
        (dirty / 'force-app/A.cls').write_text('changed')
        herdr = FakeHerdr({'w5': [str(self.repo)], 'w6': [str(busy / 'force-app')]})
        ui = Script(str(self.repo))
        options = self.work.Wizard(herdr, ui).removable(self.repo)
        self.assertEqual(sorted(p.name for p in options), ['clean', 'dirty'], 'folders open in any tab are not offered')
        self.work.Wizard(herdr, Script('clean')).remove_folders(self.repo)
        self.assertFalse(clean.exists())
        self.assertEqual(git(self.repo, 'branch', '--list', 'c').strip('* +'), 'c', 'branch kept, only the folder goes')
        ui = Script('dirty')
        self.work.Wizard(herdr, ui).remove_folders(self.repo)
        self.assertTrue(dirty.exists() and any('uncommitted' in m for m in ui.messages), ui.messages)


class FakeSidebar:
    """Workspaces with an active tab, panes per tab, and recorded metadata reports."""

    def __init__(self, workspaces, panes):
        self.ws, self.pane_rows, self.reports = workspaces, panes, []

    def workspaces(self):
        return [{'workspace_id': w, 'active_tab_id': t} for w, t in self.ws.items()]

    def panes(self, workspace):
        return [p for p in self.pane_rows if p['workspace_id'] == workspace]

    def pane_workspace(self, pane):
        return next(p['workspace_id'] for p in self.pane_rows if p['pane_id'] == pane)

    def report_metadata(self, workspace, tokens, clear):
        self.reports.append((workspace, tokens, sorted(clear)))


def pane(pid, tab, cwd, focused=False):
    return {'pane_id': pid, 'tab_id': tab, 'workspace_id': pid.split(':')[0], 'foreground_cwd': str(cwd), 'focused': focused}


class SidebarBranch(unittest.TestCase):
    """The Spaces sidebar shows the ACTIVE tab's branch ($branch), not the workspace root's."""

    def setUp(self):
        self.work = load()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.tmp / 'tramontina-sf'
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'Intelipost-API')
        git(self.repo, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'i')
        self.wt = self.tmp / 'wt'
        git(self.repo, 'worktree', 'add', '-q', '-b', 'tickets/OSF-2274', str(self.wt))
        self.plain = self.tmp / 'notes'
        self.plain.mkdir()
        self.rows = [pane('wF:p1', 'wF:t1', self.repo), pane('wF:p2', 'wF:t2', self.wt),
                     pane('wF:p3', 'wF:t3', self.plain)]

    def sync(self, active, **kw):
        herdr = FakeSidebar({'wF': active}, self.rows)
        self.work.sync_branch(herdr, **kw)
        return herdr.reports

    def test_active_tab_branch_is_reported(self):
        self.assertEqual(self.sync('wF:t2', workspace='wF'), [('wF', {'branch': 'tickets/OSF-2274'}, ['sync'])])
        self.assertEqual(self.sync('wF:t1', workspace='wF'), [('wF', {'branch': 'Intelipost-API'}, ['sync'])])

    def test_pane_event_resolves_its_workspace(self):
        self.assertEqual(self.sync('wF:t2', pane='wF:p2')[0][1], {'branch': 'tickets/OSF-2274'})

    def test_focused_pane_of_the_tab_wins(self):
        self.rows.append(pane('wF:p4', 'wF:t2', self.repo, focused=True))
        self.assertEqual(self.sync('wF:t2', workspace='wF')[0][1], {'branch': 'Intelipost-API'})

    def test_folder_without_git_clears_the_tokens(self):
        self.assertEqual(self.sync('wF:t3', workspace='wF'), [('wF', {}, ['branch', 'sync'])])

    def test_detached_head_shows_the_short_commit(self):
        git(self.wt, 'switch', '-q', '--detach')
        branch = self.sync('wF:t2', workspace='wF')[0][1]['branch']
        self.assertEqual(branch, git(self.wt, 'rev-parse', '--short', 'HEAD'))

    def test_ahead_behind_upstream(self):
        git(self.wt, 'branch', '-q', '--set-upstream-to', 'Intelipost-API')
        git(self.wt, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'x')
        self.assertEqual(self.sync('wF:t2', workspace='wF'), [('wF', {'branch': 'tickets/OSF-2274', 'sync': '↑1'}, [])])

    def test_startup_reports_every_workspace(self):
        herdr = FakeSidebar({'wF': 'wF:t1', 'wG': 'wG:t1'}, self.rows + [pane('wG:p1', 'wG:t1', self.wt)])
        self.work.sync_branch(herdr)
        self.assertEqual([r[0] for r in herdr.reports], ['wF', 'wG'])

    def test_event_payloads(self):
        self.assertEqual(self.work.event_target('{"data":{"type":"tab_focused","tab_id":"wF:t2","workspace_id":"wF"}}'),
                         {'workspace': 'wF'})
        self.assertEqual(self.work.event_target('{"data":{"type":"pane_focused","pane_id":"wF:p2","workspace_id":"wF"}}'),
                         {'workspace': 'wF'})
        self.assertEqual(self.work.event_target(''), {})

    def test_report_argv_matches_the_herdr_cli(self):
        herdr = self.work.Herdr()
        seen = []
        herdr.call = lambda *a: seen.append(a)
        herdr.report_metadata('wF', {'branch': 'tickets/OSF-2274'}, ['sync'])
        args = list(seen[0])
        self.assertEqual(args[:5], ['workspace', 'report-metadata', 'wF', '--source', 'dotfiles.branch'])
        self.assertEqual(args[5], '--seq')
        self.assertEqual(args[7:], ['--token', 'branch=tickets/OSF-2274', '--clear-token', 'sync'])

    def test_plugin_has_a_windows_twin_of_every_linux_command(self):
        # Windows has no python3 (only the Store stub): the same scripts run with the py launcher.
        manifest = tomllib.loads((ROOT / 'apps/herdr-worktree-setup/herdr-plugin.toml').read_text())
        self.assertEqual(manifest['platforms'], ['linux', 'windows'])
        for table in ('events', 'startup', 'actions'):
            linux = [i for i in manifest[table] if i['platforms'] == ['linux']]
            windows = [i for i in manifest[table] if i['platforms'] == ['windows']]
            self.assertEqual(len(linux) + len(windows), len(manifest[table]), table)   # every item says its OS
            self.assertEqual([i['command'][0] for i in linux], ['python3'] * len(linux), table)
            self.assertEqual([['py', '-3', *i['command'][1:]] for i in linux], [i['command'] for i in windows], table)
            self.assertEqual([i.get('on') for i in linux], [i.get('on') for i in windows], table)
        actions = {a['id']: a for a in manifest['actions']}
        self.assertEqual(actions['setup-windows']['title'], actions['setup']['title'])

    def test_fish_hook_runs_the_wizard_with_windows_python_on_msys2(self):
        hook = (ROOT / 'config/shell/fish/.config/fish/conf.d/herdr-branch.fish').read_text()
        self.assertIn("string match -q 'MSYS_NT*' -- (uname -s)", hook)
        self.assertIn('py -3 (cygpath -w $work) branch --pane $HERDR_PANE_ID', hook)
        self.assertIn('command $work branch --pane $HERDR_PANE_ID', hook)

    def test_plugin_listens_to_focus_and_startup(self):
        manifest = tomllib.loads((ROOT / 'apps/herdr-worktree-setup/herdr-plugin.toml').read_text())
        hooks = {e['on']: e['command'] for e in manifest['events'] if e['platforms'] == ['linux']}
        for event in ('tab.focused', 'pane.focused', 'workspace.created', 'tab.closed'):
            self.assertEqual(hooks[event][-1], 'branch', event)
        self.assertEqual([s for s in manifest['startup'] if s['platforms'] == ['linux']][0]['command'][-1], 'branch')
        script = (ROOT / 'apps/herdr-worktree-setup' / hooks['tab.focused'][1]).resolve()
        self.assertEqual(script, SCRIPT.resolve(), 'runs the repo copy, independent of PATH/stow')

    def test_sidebar_rows_use_the_tab_branch(self):
        rows = tomllib.loads(HERDR_TOML.read_text())['ui']['sidebar']['spaces']['rows']
        self.assertEqual(rows, [['state_icon', 'workspace'], ['$branch', '$sync']])


class HerdrKeys(unittest.TestCase):
    def test_new_tab_and_workspace_keys_open_the_wizard(self):
        config = tomllib.loads(HERDR_TOML.read_text())
        commands = {c['key']: c for c in config['keys']['command']}
        for key, mode in (('prefix+t', 'tab'), ('prefix+c', 'tab'), ('prefix+shift+n', 'workspace')):
            self.assertEqual(commands[key]['type'], 'popup', key)
            self.assertEqual(commands[key]['command'], f'dotfiles-herdr-work {mode}', key)
        self.assertEqual(config['keys']['new_tab'], 'prefix+alt+t', 'plain new tab stays reachable')
        self.assertEqual(config['keys']['new_workspace'], 'prefix+alt+n')
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_panes_start_a_login_fish_on_every_os(self):
        # Windows: a non-login fish keeps System32 first (sort, find); a login fish runs MSYS2's profile,
        # which puts /usr/bin first, like the WT profile `fish.exe -l` (measured in the VM, 2026-12-30).
        terminal = tomllib.loads(HERDR_TOML.read_text())['terminal']
        self.assertEqual((terminal['default_shell'], terminal['shell_mode']), ('fish', 'login'))

    def test_alt_j_k_cycle_workspaces(self):
        keys = tomllib.loads(HERDR_TOML.read_text())['keys']
        self.assertEqual((keys['next_workspace'], keys['previous_workspace']), ('alt+j', 'alt+k'))


if __name__ == '__main__':
    unittest.main()
