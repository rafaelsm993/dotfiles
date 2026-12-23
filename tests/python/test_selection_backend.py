"""Selection integration contracts; no live installers or authentication."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SelectionBackendTests(unittest.TestCase):
    def fish(self, script, *, selected=True):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home + '/.config')
            preamble = f"set -g REPO_ROOT '{ROOT}'; set -g PROFILE desktop; set -g DOTFILES_DRY_RUN 1; set -g DOTFILES_FORCE 0\n"
            preamble += "source $REPO_ROOT/scripts/bootstrap/selection.fish\nsource $REPO_ROOT/scripts/bootstrap/cli.fish\n"
            preamble += "for f in $REPO_ROOT/scripts/bootstrap/phases/*.fish; source $f; end\n"
            preamble += "function log_info; end; function log_ok; end; function log_skip; end; function log_warn; end; function log_error; echo ERROR $argv; end\n"
            preamble += "function run; echo RUN (string join '|' -- $argv); end\nfunction have; return 1; end\nfunction sudo; echo UNSAFE; return 99; end\n"
            preamble += "set -g ONLY_PHASES; set -g SKIP_PHASES; set -g WITH_PHASES; set -g OPT_IN_PHASES projects hermes loginactivate\n"
            if selected:
                preamble += "set -g SELECTION_ACTIVE 1; set -g SELECTED_IDS; set -g SELECTED_ROWS; set -g STOW_PACKAGES\n"
            result = subprocess.run(['fish', '--no-config', '-c', preamble + script], cwd=ROOT,
                                    env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('UNSAFE', result.stdout)
            return result.stdout

    def test_selected_projects_opt_in_and_deselected_explicit_phase_stays_off(self):
        output = self.fish("""
set -g SELECTED_IDS feature:projects project:chosen
set -g SELECTED_ROWS (printf 'projects\tchosen|owner/chosen||')
should_run projects; and echo PROJECTS
set -g SELECTED_IDS
set -g ONLY_PHASES projects obs vivaldi login hermes loginactivate
for p in $ONLY_PHASES
    should_run $p; and echo UNSELECTED:$p
end
true
""")
        self.assertEqual(output, 'PROJECTS\n')

    def test_empty_projects_never_requires_key_or_creates_root(self):
        self.assertEqual(self.fish('set -g DOTFILES_DRY_RUN 0; phase_projects'), '')

    def test_project_subset_preserves_exact_clone_and_prep_arguments(self):
        output = self.fish("""
function drive_mount; end
set -g SELECTED_IDS feature:projects project:chosen
set -g SELECTED_ROWS (printf 'projects\\tchosen|owner/chosen||echo prepare')
phase_projects
""")
        self.assertIn('RUN retry|3|git|clone|https://github.com/owner/chosen.git|', output)
        self.assertIn('|mise|exec|--|bash|-c|echo prepare', output)
        self.assertNotIn('tramontina', output)

    def test_disabled_configs_do_not_run_migrations_or_services(self):
        output = self.fish("""
function read_list; end
phase_desktop
phase_obs
phase_vivaldi
phase_login
phase_loginactivate
""")
        self.assertNotIn('RUN', output)
        self.assertNotIn('screen preset:', output)

    def test_selected_configs_run_their_own_migrations(self):
        output = self.fish("""
function read_list; end
set -g SELECTED_IDS config:apps/swash config:apps/vivaldi
phase_desktop
phase_vivaldi
""")
        self.assertIn('/apps/swash/configure.py', output)
        self.assertIn('/apps/vivaldi/look.py|restore|--profile|', output)
        self.assertIn('RUN systemctl|--user|enable|--now|dotfiles-vivaldi-look.timer', output)

    def test_verify_requires_only_selected_command_providers(self):
        output = self.fish("""
function have; echo CHECK:$argv[1]; return 0; end
set -g SELECTED_IDS package:pacman:fish package:pacman:git package:pacman:stow package:pacman:neovim
phase_verify
""")
        self.assertEqual([line for line in output.splitlines() if line.startswith('CHECK:')],
                         ['CHECK:fish', 'CHECK:git', 'CHECK:nvim', 'CHECK:stow'])
        self.assertNotIn('ERROR', output)

    def test_selected_mise_bundle_verifies_its_current_all_tools_contract(self):
        output = self.fish("""
function have; echo CHECK:$argv[1]; return 0; end
set -g SELECTED_IDS config:shell/mise
phase_verify
""")
        checks = [line for line in output.splitlines() if line.startswith('CHECK:')]
        self.assertEqual(checks, ['CHECK:node', 'CHECK:npm', 'CHECK:sf'])

    def test_disabled_runtime_owners_skip_before_prerequisite_checks(self):
        output = self.fish("""
phase_mise
phase_npm
phase_rust
for p in mise npm sfplugins omp herdr rust
    should_run $p; and echo UNSELECTED:$p
end
true
""")
        self.assertEqual(output, '')

    def test_selected_runtime_rows_enable_only_their_phases(self):
        output = self.fish("""
set -g SELECTED_IDS config:shell/mise config:terminal/herdr package:pacman:rustup tool:npm:prettier tool:sf:example
set -g SELECTED_ROWS (printf 'npm-globals\\tprettier') (printf 'sf-plugins\\texample')
for p in mise npm sfplugins omp herdr rust
    should_run $p; and echo SELECTED:$p
end
true
""")
        self.assertEqual(output, 'SELECTED:mise\nSELECTED:npm\nSELECTED:sfplugins\nSELECTED:herdr\nSELECTED:rust\n')

    def test_filtered_installers_keep_exact_selected_arguments(self):
        output = self.fish("""
function pkg_installed; return 1; end
function have; return 0; end
function npm; end
function apps_root; end
function flatpak; return 1; end
set -g SELECTED_IDS tool:npm:prettier
set -g SELECTED_ROWS (printf 'packages\\tfish') (printf 'npm-globals\\tprettier') (printf 'flatpak\\tcom.obsproject.Studio')
phase_packages
phase_npm
phase_flatpak
""")
        self.assertIn('RUN sudo|pacman|-Syu|--needed|--noconfirm|fish\n', output)
        self.assertIn('RUN npm|install|-g|prettier\n', output)
        self.assertIn('RUN flatpak|install|--user|--noninteractive|flathub|com.obsproject.Studio\n', output)
        self.assertNotIn('prettier-plugin-apex', output)

    def test_empty_flatpak_selection_does_not_require_flatpak(self):
        self.assertEqual(self.fish('phase_flatpak'), '')

    def test_cleanup_export_needs_explicit_boolean_confirmation(self):
        catalog = subprocess.run(['/usr/bin/python3', '-B', str(ROOT / 'scripts/bootstrap/setup.py'),
                                  'catalog', '--profile', 'desktop'], text=True, capture_output=True, check=True)
        items = json.loads(catalog.stdout)
        selected = [item['id'] for item in items if item['required']]
        removals = [item['id'] for item in items if item['kind'] == 'remove']
        self.assertTrue(removals)
        selected += ['feature:cleanup', removals[0]]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'selection.json'
            payload = dict(schema=1, repo=str(ROOT), profile='desktop', selected=selected)
            path.write_text(json.dumps(payload))
            script = f"selection_load '{path}'; or exit 2; selected_read_list $REPO_ROOT/scripts/remove-desktop.txt"
            self.assertEqual(self.fish(script), '')
            payload['cleanup_confirmed'] = True
            path.write_text(json.dumps(payload))
            self.assertEqual(self.fish(script), removals[0].split(':', 1)[1] + '\n')

    def test_disabled_obs_config_is_not_migrated_even_if_obs_already_has_data(self):
        output = self.fish("""
set -g DOTFILES_OBS_CONFIG_ROOT $HOME/obs
mkdir -p $DOTFILES_OBS_CONFIG_ROOT
touch $DOTFILES_OBS_CONFIG_ROOT/user.ini
phase_obs
""")
        self.assertNotIn('RUN', output)

    def test_selected_obs_config_runs_existing_migration(self):
        output = self.fish("""
set -g SELECTED_IDS config:apps/obs app:flatpak:com.obsproject.Studio
set -g DOTFILES_OBS_CONFIG_ROOT $HOME/obs
mkdir -p $DOTFILES_OBS_CONFIG_ROOT
touch $DOTFILES_OBS_CONFIG_ROOT/user.ini
phase_obs
""")
        self.assertIn('/apps/obs/configure.py|--config-root|', output)

    def test_selected_command_missing_fails_verification(self):
        output = self.fish("""
set -g SELECTED_IDS package:pacman:neovim
phase_verify
test $status -eq 1
""")
        self.assertIn('ERROR nvim NOT FOUND', output)
        self.assertNotIn('sf NOT FOUND', output)

    def test_verify_stow_checks_only_selected_entries(self):
        output = self.fish("""
function have; return 0; end
function stow; printf '%s\\n' $argv[-1] >>$HOME/stow.calls; end
function stow_conflicts; end
set -g STOW_PACKAGES apps/vivaldi
phase_verify
printf 'ENTRY:%s\\n' (string collect <$HOME/stow.calls)
""")
        self.assertEqual(output.strip(), 'ENTRY:vivaldi')

    def test_legacy_opt_in_unchanged(self):
        output = self.fish("""
should_run projects; and echo DEFAULT
set -g WITH_PHASES projects
should_run projects; and echo WITH
set -g SKIP_PHASES projects
should_run projects; and echo SKIPPED
true
""", selected=False)
        self.assertEqual(output, 'WITH\n')


if __name__ == '__main__':
    unittest.main()
