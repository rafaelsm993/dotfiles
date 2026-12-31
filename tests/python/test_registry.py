"""modules.toml is the one description of every bootstrap step; the old hand lists must match it exactly."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import registry  # noqa: E402

# Frozen from profiles.fish / setup_tasks.py on 2026-12-23 (the behaviour this refactor must keep).
DESKTOP = ('packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services vmguest '
           'desktop obs vivaldi prune login loginactivate shell projects git repos hermes verify').split()
WSL = 'packages wslconf stow mise npm sfplugins omp herdr shell git repos verify'.split()
WINDOWS = 'winget links mise npm sfplugins herdr rust projects git repos hermes verify'.split()
OPT_IN = {'projects', 'repos', 'hermes', 'loginactivate', 'vmguest'}
RERUN = {'appsdrive', 'services', 'desktop', 'herdr', 'git', 'hermes'}
DEPENDENCIES = dict(links=('winget',), aur=('packages',), appsdrive=('packages',),
                    flatpak=('packages', 'appsdrive'), appimage=('appsdrive',),
                    mise=('stow',), npm=('mise',), sfplugins=('mise',),
                    omp=('stow',), herdr=('stow', 'npm'), rust=('packages',),
                    services=('packages',), vmguest=('packages',), desktop=('stow',), obs=('flatpak', 'stow'),
                    vivaldi=('stow',), login=('stow',), loginactivate=('login',),
                    projects=('mise',), repos=('packages', 'git'), hermes=('stow',),
                    prune=('desktop', 'appimage', 'flatpak', 'vivaldi'))
OWNERS = dict(mise='config:shell/mise', omp='config:shell/fish',
              herdr='config:terminal/herdr', rust='package:pacman:rustup',
              login='config:desktop/screen-themes', obs='config:apps/obs',
              vivaldi='config:apps/vivaldi', hermes='feature:hermes',
              loginactivate='feature:loginactivate', vmguest='feature:vmguest', repos='feature:repos')
BACKENDS = dict(packages='packages', winget='windows', links='windows', aur='packages', appsdrive='storage',
                flatpak='applications', appimage='applications', stow='dotfiles',
                wslconf='dotfiles', mise='runtimes', npm='runtimes', rust='runtimes',
                sfplugins='salesforce', omp='shell', herdr='shell', shell='shell',
                git='shell', services='desktop', vmguest='desktop', desktop='desktop', obs='obs',
                vivaldi='vivaldi', prune='prune', login='login', loginactivate='login',
                projects='projects', repos='projects', hermes='hermes', verify='verify')


class Contract(unittest.TestCase):
    def setUp(self):
        self.reg = registry.load()

    def test_windows_is_a_known_profile(self):
        self.assertIn('windows', registry.PROFILES)
        reg = registry.load()
        self.assertEqual(reg.phases('windows'), [i for i in reg.order if 'windows' in reg.steps[i].profiles])

    def test_phase_order_per_profile_is_unchanged(self):
        self.assertEqual(self.reg.phases('desktop'), DESKTOP)
        self.assertEqual(self.reg.phases('wsl'), WSL)
        self.assertEqual(self.reg.phases('windows'), WINDOWS)

    def test_step_flags_and_tables_are_unchanged(self):
        self.assertEqual(self.reg.opt_in(), OPT_IN)
        self.assertEqual(self.reg.rerun(), RERUN)
        self.assertEqual(self.reg.dependencies(), DEPENDENCIES)
        self.assertEqual(self.reg.owners(), OWNERS)
        self.assertEqual(self.reg.backends(), BACKENDS)

    def test_every_dependency_runs_earlier_in_every_profile(self):
        for profile in ('desktop', 'wsl', 'windows'):
            order = self.reg.phases(profile)
            for step in order:
                for dep in self.reg.step(step).depends:
                    if dep in order:
                        self.assertLess(order.index(dep), order.index(step), (profile, step, dep))

    def test_every_step_explains_itself_and_its_backend_exists(self):
        for step in self.reg.steps.values():
            self.assertTrue(step.title and step.why, step.id)
            fish = (ROOT / 'scripts/bootstrap/phases' / (step.backend + '.fish')).read_text()
            self.assertIn('function phase_' + step.id, fish, step.id)

    def test_unknown_keys_and_dependencies_are_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, 'm.toml')
            bad.write_text('[[step]]\nid="a"\ntitle="A"\nwhy="w"\nbackend="b"\nprofiles=["wsl"]\ndepend=["x"]\n')
            with self.assertRaises(ValueError):
                registry.load(bad)
            bad.write_text('[[step]]\nid="a"\ntitle="A"\nwhy="w"\nbackend="b"\nprofiles=["wsl"]\ndepends=["x"]\n')
            with self.assertRaises(ValueError):
                registry.load(bad)

    def test_python_tables_derive_from_the_registry(self):
        import setup_tasks
        self.assertEqual(setup_tasks.DEPENDENCIES, self.reg.dependencies())
        self.assertEqual(setup_tasks.OWNERS, self.reg.owners())
        self.assertEqual(setup_tasks.MODULES, self.reg.backends())
        self.assertEqual(setup_tasks.RERUN_PHASES, self.reg.rerun())

    def test_fish_reads_the_same_order_and_opt_ins(self):
        out = subprocess.run(['fish', str(ROOT / 'bootstrap.fish'), '--help'], text=True, capture_output=True).stdout
        self.assertIn('Phases (desktop): ' + ' '.join(DESKTOP), out)
        self.assertIn('Phases (wsl): ' + ' '.join(WSL), out)
        profiles = (ROOT / 'scripts/bootstrap/profiles.fish').read_text()
        self.assertNotIn('set -g PHASES packages', profiles)
        self.assertNotIn('set -g OPT_IN_PHASES projects', profiles)
        self.assertIn('registry.py', profiles)


class Verifiers(unittest.TestCase):
    def test_every_step_has_exactly_one_verifier(self):
        import setup_tasks
        reg = registry.load()
        for step in reg.steps.values():
            declared = bool(step.verify or step.verify_each)
            self.assertNotEqual(declared, step.id in setup_tasks.LOGIC, step.id)
        self.assertEqual(set(setup_tasks.LOGIC) - set(reg.steps), set())

    def test_declared_verifiers_keep_paths_out_of_scripts(self):
        # {home}/{repo}/{row} go in their own argv slot: a script never splices a path or a row.
        for step in registry.load().steps.values():
            for argv in step.verify + ((step.verify_each,) if step.verify_each else ()):
                for index, arg in enumerate(argv):
                    if index and argv[index - 1] == '-c':
                        for hole in ('{home}', '{repo}', '{row}'):
                            self.assertNotIn(hole, arg, step.id)

    def test_behaviour_matches_the_recorded_golden(self):
        import json
        import verifier_golden
        golden = json.loads((ROOT / 'tests/fixtures/verifier-golden.json').read_text())
        now = dict(ok=verifier_golden.snapshot(0, ('probes', 'inputs', 'selection', 'depends')),
                   fail=verifier_golden.snapshot(1))
        for mode in ('ok', 'fail'):
            self.assertEqual(sorted(now[mode]), sorted(golden[mode]))
            for key in golden[mode]:
                self.assertEqual(now[mode][key], golden[mode][key], f'{mode} {key}')


if __name__ == '__main__':
    unittest.main()
