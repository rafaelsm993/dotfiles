"""Your GitHub repositories: guided sign-in, then a picker of the signed-in
user's own repos (private included). Nothing private lives in the public repo."""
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


class Gh:
    """Records gh/git calls; `signed_in` flips when `gh auth login` runs."""

    def __init__(self, signed_in=False, login_works=True):
        self.signed_in, self.login_works, self.calls = signed_in, login_works, []

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append(argv)
        stdout = ''
        code = 0
        if argv[:3] == ['gh', 'auth', 'status']:
            code = 0 if self.signed_in else 1
        elif argv[:3] == ['gh', 'auth', 'login']:
            self.signed_in = self.login_works
            code = 0 if self.login_works else 1
        elif argv[:3] == ['gh', 'repo', 'list']:
            stdout = json.dumps(LISTING)
        elif argv[:3] == ['gh', 'repo', 'clone']:
            Path(argv[4], '.git').mkdir(parents=True)
        return subprocess.CompletedProcess(argv, code, stdout, '')


class Flow(unittest.TestCase):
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
        self.menus, self.offered = [], []

    def run_flow(self, gh, *, menu='signin', pick=None, remember=None):
        def menu_fn(text, options):
            self.menus.append((text, options))
            return menu

        def picker(rows, preselected):
            self.offered.append(([r['nameWithOwner'] for r in rows], set(preselected)))
            return pick
        return github_repos.run(root=self.root, known=self.known, state=self.state,
                                remember=remember or self.tmp / 'remember.txt',
                                gh=gh, menu=menu_fn, picker=picker, key=self.key)

    def test_not_signed_in_explains_and_offers_browser_sign_in_or_skip(self):
        gh = Gh()
        self.run_flow(gh, pick=[])
        text, options = self.menus[0]
        self.assertIn('private', text)
        self.assertIn('never sees your password', text)
        self.assertEqual([key for key, _ in options], ['signin', 'skip'])
        # --skip-ssh-key: gh must not make a second key; ~/.ssh/config pins id_ed25519_github.
        self.assertIn(['gh', 'auth', 'login', '--hostname', 'github.com', '--git-protocol', 'ssh',
                       '--skip-ssh-key', '--web'], gh.calls)

    def test_missing_github_key_stops_before_the_picker_with_the_fix(self):
        self.key.unlink()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_flow(Gh(signed_in=True), pick=['me/journal']), 1)
        self.assertEqual(self.offered, [])
        self.assertIn('./bootstrap.fish --only git', out.getvalue())
        self.assertFalse(github_repos.decided(self.state))

    def test_already_signed_in_goes_straight_to_the_picker(self):
        gh = Gh(signed_in=True)
        self.assertEqual(self.run_flow(gh, pick=[]), 0)
        self.assertEqual(self.menus, [])
        self.assertNotIn('login', [c[2] for c in gh.calls if len(c) > 2])

    def test_skip_clones_nothing_and_counts_as_decided(self):
        gh = Gh()
        self.assertEqual(self.run_flow(gh, menu='skip'), 0)
        self.assertFalse(any(c[:3] == ['gh', 'repo', 'clone'] for c in gh.calls))
        self.assertTrue(github_repos.decided(self.state))

    def test_failed_sign_in_is_a_failure_to_retry(self):
        self.assertEqual(self.run_flow(Gh(login_works=False)), 1)
        self.assertFalse(github_repos.decided(self.state))

    def test_picker_lists_only_repos_not_cloned_by_default(self):
        self.run_flow(Gh(signed_in=True), pick=[])
        offered, _ = self.offered[0]
        self.assertEqual(offered, ['me/journal', 'me/work'])

    def test_last_choices_start_selected(self):
        remember = self.tmp / 'remember.txt'
        remember.write_text('me/work\n')
        self.run_flow(Gh(signed_in=True), pick=[], remember=remember)
        self.assertEqual(self.offered[0][1], {'me/work'})

    def test_chosen_repos_are_cloned_and_remembered(self):
        gh = Gh(signed_in=True)
        remember = self.tmp / 'remember.txt'
        self.assertEqual(self.run_flow(gh, pick=['me/journal'], remember=remember), 0)
        self.assertIn(['gh', 'repo', 'clone', 'me/journal', str(self.root / 'journal')], gh.calls)
        self.assertEqual(remember.read_text().split(), ['me/journal'])
        self.assertTrue(github_repos.decided(self.state))
        self.assertTrue(github_repos.verified(self.state, probe=lambda d: Path(d, '.git').is_dir()))

    def test_existing_clone_is_kept(self):
        (self.root / 'journal/.git').mkdir(parents=True)
        gh = Gh(signed_in=True)
        self.run_flow(gh, pick=['me/journal'])
        self.assertFalse(any(c[:3] == ['gh', 'repo', 'clone'] for c in gh.calls))

    def test_closing_the_picker_decides_nothing(self):
        self.assertEqual(self.run_flow(Gh(signed_in=True), pick=None), 130)
        self.assertFalse(github_repos.decided(self.state))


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
        for profile in ('desktop', 'wsl'):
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
