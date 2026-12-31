"""Your GitHub repositories over your SSH key: picks from last time, then more by name or a list.
Nothing private lives in the public repo."""
import io
import json
from contextlib import redirect_stdout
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

import github_repos  # noqa: E402
import setup  # noqa: E402
import setup_tasks  # noqa: E402

LISTING = [
    {'nameWithOwner': 'me/dotfiles', 'name': 'dotfiles', 'isPrivate': False, 'description': 'public'},
    {'nameWithOwner': 'me/journal', 'name': 'journal', 'isPrivate': True, 'description': 'notes'},
    {'nameWithOwner': 'me/work', 'name': 'work', 'isPrivate': True, 'description': ''},
]


class Cmd:
    """Fake ssh/git/gh. GitHub accepts the key unless key_ok=False; `signed_in` flips on gh auth login."""

    def __init__(self, signed_in=False, login_works=True, key_ok=True, missing=(), npm=()):
        self.signed_in, self.login_works, self.key_ok, self.calls = signed_in, login_works, key_ok, []
        self.missing = set(missing)
        self.npm, self.cwds = set(npm), []

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append(argv)
        self.cwds.append(kwargs.get('cwd'))
        out, err, code = '', '', 0
        if argv[0] == 'ssh':
            code = 1  # ssh -T always exits 1 on GitHub
            err = ('Hi me! You\'ve successfully authenticated, but GitHub does not provide shell access.\n'
                   if self.key_ok else 'git@github.com: Permission denied (publickey).\n')
        elif argv[:2] == ['git', 'clone']:
            name = argv[2].removeprefix('git@github.com:').removesuffix('.git')
            if name in self.missing:
                code = 128
            else:
                Path(argv[3], '.git').mkdir(parents=True)
                if name in self.npm:
                    Path(argv[3], 'package-lock.json').write_text('{}')
        elif argv[:3] == ['gh', 'auth', 'status']:
            code = 0 if self.signed_in else 1
        elif argv[:3] == ['gh', 'auth', 'login']:
            self.signed_in = self.login_works
            code = 0 if self.login_works else 1
        elif argv[:3] == ['gh', 'repo', 'list']:
            out = json.dumps(LISTING)
        return subprocess.CompletedProcess(argv, code, out, err)

    def clones(self):
        return [c[2] for c in self.calls if c[:2] == ['git', 'clone']]


class Flow(unittest.TestCase):
    """SSH key only: clone what you picked before, then add more by name or from a list."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / 'Projects'
        self.state = self.tmp / 'state'
        self.known = self.tmp / 'projects.txt'
        self.known.write_text('dotfiles|me/dotfiles||\n')
        self.key = self.tmp / 'id_ed25519_github'
        self.key.write_text('fixture')
        self.remember = self.tmp / 'remember.txt'
        self.menus, self.offered = [], []

    def run_flow(self, cmd, *, menus=('done',), pick=None, typed=()):
        answers, lines = list(menus), list(typed)

        def menu_fn(text, options):
            self.menus.append((text, options))
            return answers.pop(0) if answers else 'done'

        def picker(rows, preselected):
            self.offered.append(([r['nameWithOwner'] for r in rows], set(preselected)))
            return pick
        out = io.StringIO()
        with redirect_stdout(out):
            code = github_repos.run(root=self.root, known=self.known, state=self.state, remember=self.remember,
                                    cmd=cmd, menu=menu_fn, picker=picker, key=self.key,
                                    ask=lambda prompt: lines.pop(0) if lines else '')
        self.out = out.getvalue()
        return code

    def test_repos_picked_before_clone_over_ssh_without_any_sign_in(self):
        self.remember.write_text('me/journal\nme/work\n')
        cmd = Cmd()
        self.assertEqual(self.run_flow(cmd), 0)
        self.assertEqual(cmd.clones(), ['git@github.com:me/journal.git', 'git@github.com:me/work.git'])
        self.assertFalse(any(c[0] == 'gh' for c in cmd.calls))
        self.assertTrue(github_repos.verified(self.state, probe=lambda d: Path(d, '.git').is_dir()))
        self.assertIn('as me', self.menus[0][0])

    def test_missing_key_stops_with_the_fix(self):
        self.key.unlink()
        self.assertEqual(self.run_flow(Cmd()), 1)
        self.assertEqual(self.menus, [])
        self.assertIn('./bootstrap.fish --only git', self.out)
        self.assertFalse(github_repos.decided(self.state))

    def test_key_not_on_github_says_where_to_add_it(self):
        self.assertEqual(self.run_flow(Cmd(key_ok=False)), 1)
        self.assertIn('https://github.com/settings/ssh/new', self.out)
        self.assertEqual(self.menus, [])

    def test_menu_offers_done_type_names_or_list_with_sign_in(self):
        self.run_flow(Cmd())
        self.assertEqual([k for k, _ in self.menus[0][1]], ['done', 'type', 'list'])

    def test_nothing_picked_and_done_counts_as_skipped(self):
        self.assertEqual(self.run_flow(Cmd()), 0)
        self.assertTrue(github_repos.decided(self.state))
        self.assertIn('Skip', dict(self.menus[0][1])['done'])

    def test_typed_names_clone_under_your_account_and_are_remembered(self):
        cmd = Cmd()
        self.assertEqual(self.run_flow(cmd, menus=('type', 'done'), typed=('journal', 'other/tool', 'bad name!')), 0)
        self.assertEqual(cmd.clones(), ['git@github.com:me/journal.git', 'git@github.com:other/tool.git'])
        self.assertEqual(self.remember.read_text().split(), ['me/journal', 'other/tool'])
        self.assertIn('bad name!', self.out)

    def test_a_typed_repo_that_does_not_exist_is_reported_not_remembered(self):
        cmd = Cmd(missing={'me/nope'})
        self.assertEqual(self.run_flow(cmd, menus=('type', 'done'), typed=('nope',)), 0)
        self.assertNotIn('me/nope', self.remember.read_text() if self.remember.exists() else '')
        self.assertIn('me/nope', self.out)

    def test_failed_clone_of_a_remembered_repo_is_a_failure_to_retry(self):
        self.remember.write_text('me/journal\n')
        self.assertEqual(self.run_flow(Cmd(missing={'me/journal'})), 1)
        self.assertFalse(github_repos.decided(self.state))

    def test_list_signs_in_only_then_and_skips_its_own_ssh_key(self):
        cmd = Cmd()
        self.run_flow(cmd, menus=('list', 'signin', 'done'), pick=['me/work'])
        self.assertIn('SSH key', self.menus[1][0])
        self.assertIn(['gh', 'auth', 'login', '--hostname', 'github.com', '--git-protocol', 'ssh',
                       '--skip-ssh-key', '--web'], cmd.calls)
        self.assertEqual(cmd.clones(), ['git@github.com:me/work.git'])
        self.assertEqual(self.offered[0][0], ['me/journal', 'me/work'])

    def test_list_starts_with_your_picks_selected(self):
        self.remember.write_text('me/work\n')
        self.run_flow(Cmd(signed_in=True), menus=('list', 'done'), pick=['me/work'])
        self.assertEqual(self.offered[0][1], {'me/work'})

    def test_failed_sign_in_returns_to_the_menu(self):
        cmd = Cmd(login_works=False)
        self.assertEqual(self.run_flow(cmd, menus=('list', 'signin', 'done')), 0)
        self.assertEqual(self.offered, [])
        self.assertEqual([options[0][0] for _, options in self.menus], ['done', 'signin', 'done'])

    def test_closing_the_menu_decides_nothing(self):
        self.assertEqual(self.run_flow(Cmd(), menus=('save',)), 130)
        self.assertFalse(github_repos.decided(self.state))

    def test_a_cloned_npm_project_gets_its_dependencies(self):
        # tramontina-sf's LWC tests need node_modules; a lockfile means `npm ci` reproduces it exactly.
        self.remember.write_text('me/work\nme/journal\n')
        cmd = Cmd(npm=('me/work',))
        self.assertEqual(self.run_flow(cmd), 0)
        installs = [(c, d) for c, d in zip(cmd.calls, cmd.cwds) if c[:2] == ['npm', 'ci']]
        self.assertEqual(installs, [(['npm', 'ci'], str(self.root / 'work'))])   # journal has no lockfile

    def test_an_npm_project_with_node_modules_is_left_alone(self):
        (self.root / 'work/.git').mkdir(parents=True)
        (self.root / 'work/package-lock.json').write_text('{}')
        (self.root / 'work/node_modules').mkdir()
        self.remember.write_text('me/work\n')
        cmd = Cmd()
        self.assertEqual(self.run_flow(cmd), 0)
        self.assertNotIn(['npm', 'ci'], cmd.calls)

    def test_existing_clone_is_kept(self):
        (self.root / 'journal/.git').mkdir(parents=True)
        self.remember.write_text('me/journal\n')
        cmd = Cmd()
        self.assertEqual(self.run_flow(cmd), 0)
        self.assertEqual(cmd.clones(), [])


class Picker(unittest.TestCase):
    def test_vim_keys_space_and_enter(self):
        rows = [dict(r, label=r['nameWithOwner']) for r in LISTING[1:]]
        model = github_repos.PickerModel(rows, {'me/work'})
        model.key('j')
        model.key('SPACE')
        self.assertEqual(model.chosen(), [])
        model.key('k')
        model.key('SPACE')
        self.assertEqual(model.chosen(), ['me/journal'])
        self.assertEqual(model.key('ENTER'), ['me/journal'])
        self.assertEqual(github_repos.PickerModel(rows, set()).key('q'), 'cancel')

    def test_rows_show_private_and_description(self):
        label = github_repos.row_label(LISTING[1])
        self.assertIn('private', label)
        self.assertIn('notes', label)


class Wiring(unittest.TestCase):
    def test_projects_txt_only_lists_public_repos_without_recipes(self):
        rows = setup.read_rows(ROOT / 'scripts/projects.txt')
        names = [row.split('|')[1] for row in rows]
        for private in ('obisidian-journal', 'tramontina-sf', 'apis-collection', 'tramontina-cgapp'):
            self.assertFalse(any(private in name for name in names), private)
        self.assertTrue(all(not any(row.split('|')[2:]) for row in rows), 'no per-repo recipes')

    def test_catalog_offers_your_repos_by_default(self):
        for profile in ('desktop', 'wsl', 'windows'):
            item = next(x for x in setup.catalog(ROOT, profile) if x['id'] == 'feature:repos')
            self.assertTrue(item['default'])
            self.assertEqual(item['phase'], 'repos')

    def test_tasks_map_the_phase_and_public_projects_need_no_github_key(self):
        self.assertEqual(setup_tasks.MODULES['repos'], 'projects')
        self.assertEqual(setup_tasks.OWNERS['repos'], 'feature:repos')

    def test_public_defaults_clone_over_https(self):
        script = (f'set -g REPO_ROOT {ROOT}; source {ROOT}/scripts/lib.fish; '
                  f'source {BOOT}/selection.fish; source {BOOT}/phases/storage.fish; '
                  f'source {BOOT}/phases/projects.fish; function drive_mount; end; '
                  'set -g HOME /nonexistent-home; set -g DOTFILES_DRY_RUN 1; set -g DOTFILES_FORCE 0; set -g SELECTION_ACTIVE 1; '
                  "set -g SELECTED_IDS feature:projects project:chosen; "
                  "set -g SELECTED_ROWS (printf 'projects\\tchosen|owner/chosen||'); phase_projects")
        out = subprocess.run(['fish', '--no-config', '-c', script], text=True, capture_output=True)
        text = out.stdout + out.stderr
        self.assertIn('git clone https://github.com/owner/chosen.git', text)
        self.assertNotIn('SSH key', text)

    def test_repos_phase_runs_the_picker_script(self):
        script = (f'set -g REPO_ROOT {ROOT}; source {ROOT}/scripts/lib.fish; '
                  f'source {BOOT}/selection.fish; source {BOOT}/phases/storage.fish; '
                  f'source {BOOT}/phases/projects.fish; function drive_mount; end; '
                  'set -g HOME /h; set -g DOTFILES_DRY_RUN 1; phase_repos')
        out = subprocess.run(['fish', '--no-config', '-c', script], text=True, capture_output=True)
        self.assertIn(f'github_repos.py --root /h/Projects --known {ROOT}/scripts/projects.txt', out.stdout + out.stderr)


if __name__ == '__main__':
    unittest.main()
