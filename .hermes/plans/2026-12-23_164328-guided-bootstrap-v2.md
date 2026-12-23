# Guided bootstrap v2: stable, explained, step-by-step rollback

> **Execution:** Plan only; nothing in this file has been run. Execute wave by wave, after approval,
> with TDD and the full gate (`./tests/run_all.sh`) green at the end of every wave. No agent commits,
> pushes, branches or `sudo`: the user runs privileged commands and commits. Never restart the
> display manager, log out, reboot or lock the session. VM checks follow the
> `vm-fresh-install-acceptance` skill (label every command HOST or VM, read the VM via `virsh screenshot`).

**Goal:** A bootstrap that guides the user through every step (what it does, why, what changed), lets them
undo the current step with one clear command, and is driven by one declarative description of the
machine instead of seven hand-synced lists.

**Architecture:** Keep the fish phases as the installers and the stdlib-Python curses wizard as the front
end. Add one **module registry** (TOML, read with stdlib `tomllib`) as the single source of truth for
steps: order, dependencies, owner choice, explanation, verify and undo. Use what CachyOS already ships for
system rollback (snapper + snap-pac), and record a per-step **home manifest** for files bootstrap
creates in `$HOME`. After each successful run, write a **generation** (Nix-inspired): the declared state plus
what was actually installed, so `--diff` can show drift and a later run can roll back to it.

**Tech stack:** fish, Python 3 stdlib (`curses`, `tomllib`, `json`, `subprocess`), GNU Stow, pacman/yay,
flatpak, snapper/snap-pac (btrfs), libvirt VM `cachyos` for acceptance.

---

## Decisions (answered 2026-12-23; do not re-ask)

| # | Decision | Answer |
|---|---|---|
| A1 | Architecture | Evolve: one `modules.toml` registry + current fish installers + Stow. No chezmoi, no Nix. |
| A2 | System undo | snapper pre/post snapshot around each system step |
| A3 | Home undo | per-step manifest of files/links created; undo removes only those, restores backups |
| A4 | Reproducibility | generations + `--diff` drift report; no version pinning |
| A5 | `--sync` | `git pull --ff-only`, then show what changed and which steps will re-run, ask, then re-run only those steps |
| A6 | `--sync` with uncommitted changes or a diverged branch | stop and say so; never touch the user's changes (no stash, no autostash) |
| A7 | How a device learns about new commits | manual only: `./bootstrap.sh --sync` (no notifier, no timer) |
| A8 | Packages dropped from the manifests on another device | `--sync` installs newly added ones and **offers** (never forces) removing dropped ones, with the cleanup safeguards (explicit confirm, `pacman -Rp` dependency preflight) |
| A9 | Execution | wave by wave; pause for the user's OK at each handoff. Open questions that come up go to a new Q&A form. |
| A10 | UI | stdlib curses (**assumed**: not asked; Textual/gum would need a dependency before Python packages exist) |

## Reference survey: what to take, what to leave

- **chezmoi** ([what it does](https://www.chezmoi.io/what-does-chezmoi-do/)):
  - **Take:** the preview before apply (`chezmoi diff` / `--dry-run`), a `doctor` check, and run-once/run-on-change
    scripts keyed by content hash. We already have most of the last one: task fingerprints in `setup_tasks.py`.
    Also take atomic writes, so an interrupted update never leaves a half-written file.
  - **Leave:** templates per machine. Our profiles (desktop/wsl/vm) already cover that, and migrating every Stow
    package to chezmoi's source format would rewrite the whole `config/` tree for little gain. Rejected in A1.
- **lassulus/wrappers** ([repo](https://github.com/lassulus/wrappers)): a Nix library where one *module* declares an
  app's package, flags, env, config files and even its systemd unit together.
  - **Take:** the idea of *one module = everything about a feature*. Wave 1's registry is the non-Nix version of it.
  - **Leave:** wrapping executables, which needs the Nix store.
- **NixOS:**
  - **Take:** declarative desired state, *generations* you can list and roll back to, and a diff between what is
    declared and what is installed.
  - **Not possible on Arch:** bit-exact reproduction. Packages are rolling and unpinned, so a generation records
    versions for diagnosis; it can't reinstall old ones. Pinning to an Arch Linux Archive date is possible but
    fragile; rejected in A4.

## Measured problems (read 2026-12-23 16:43)

| # | Problem | Evidence |
|---|---|---|
| P1 | One step is described in 6–7 places that must be edited together | `obs` appears in `scripts/bootstrap/{profiles.fish, selection.fish, setup.py, setup_tasks.py, run.fish, phases/obs.fish}` + `tests/test_bootstrap.fish`. Adding `vmguest` and `repos` this week each needed edits in all of them. |
| P2 | Order and dependencies stated twice, by hand | Order lives in `profiles.fish:12-23` (PHASES + comments explaining order); dependencies repeated in `setup_tasks.py:36-44` (`DEPENDENCIES`). Nothing checks that they agree. |
| P3 | Step metadata scattered over 4 Python dicts + 30 branches | `setup_tasks.py`: `RERUN_PHASES`, `MODULES`, `OWNERS`, `DEPENDENCIES` (lines 23-44) and 30 `if phase ==` branches in `_verifier` (line 154 on). |
| P4 | Verification exists twice | Python `_verifier` per phase and fish `phases/verify.fish` (103 lines) check overlapping things independently. |
| P5 | No rollback at all | `grep -ri 'rollback\|undo' scripts/bootstrap` → 0 hits; 61 `sudo` lines in `phases/*.fish`. |
| P6 | Failure screen hides the error | The journal deliberately forbids logs (`setup_state.py:24`), so the Retry/Back/Save menu covers the phase output. During the OBS failure the user had to choose "Save and exit" to read it. |
| P7 | The wizard doesn't explain steps | Step names are phase ids (`obs`, `omp`, `sfplugins`); the only explanations are hand-written labels for the cleanup/extras rows (`setup_ui.py` `REMOVAL_REASONS`, `EXTRAS`). |

Already in place (don't rebuild):
- **Resume after Ctrl+C:** `Runner` resets an interrupted task to pending; `setup.main` exits 130 without a traceback.
- **Fingerprinted re-run:** a task re-runs only when its inputs change.
- **Noctalia palette with Tokyo Night fallback:** `setup_ui.load_palette`.
- **vim keys:** j/k g/G Ctrl-d/u, h/l, o for groups.
- **Drive check:** `setup.drive_report`.
- **Resume to the saved page:** `wizard_page` in the journal.
- **GitHub sign-in and repo picker:** `github_repos.py`.

Host facts for rollback (read here):
- `/` is btrfs subvol `@`.
- `snapper` 0.13.2, `snap-pac` 3.0.1, `limine-snapper-sync` and `btrfs-assistant` are installed.
- `snapper list-configs` shows a `root` config on `/` only, so `/home` has no snapshots.
- The fresh VM: **not checked**. Wave 0 probes it.

---

## Wave 0: Baseline and probes (no code)

**Objective:** record the numbers every later gate compares against, and settle the VM facts the rollback design depends on.

1. HOST: `cd /mnt/FILES/Projects/dotfiles; and ./tests/run_all.sh`
   - At planning time: `# pass 51, fail 0` and `Ran 426 tests … OK (skipped=1)`. Record the actual counts.
2. VM, at the fresh-install snapshot:
   - Run `findmnt -no FSTYPE,OPTIONS /; pacman -Q snapper snap-pac limine-snapper-sync; snapper list-configs`.
   - Stop/go: if the VM has no snapper `root` config, Wave 3 must also plan installing and configuring snapper
     (a separate approval, since it changes boot entries via limine).
3. VM: time a full run from `get.sh` to the end, step by step. The journal holds the order; time it with a
   stopwatch or screenshots. This is the baseline for "is v2 slower?".

**Handoff:** counts, VM snapper facts, timings.

## Wave 1: Module registry (single source of truth)

**Objective:** each step is declared once, in `scripts/bootstrap/modules.toml`. The fish order,
`OPT_IN_PHASES`, the Python `MODULES`/`OWNERS`/`DEPENDENCIES`/`RERUN_PHASES`, and the wizard's step text all
derive from it. Behaviour must stay **byte-identical**: same phase order per profile, same opt-ins, same
dependencies.

**Files:**
- Create: `scripts/bootstrap/modules.toml`, `scripts/bootstrap/registry.py`, `tests/python/test_registry.py`
- Modify:
  - `scripts/bootstrap/profiles.fish` (PHASES/OPT_IN come from `registry.py`)
  - `scripts/bootstrap/setup_tasks.py:23-44` (dicts come from the registry)
- Keep: `phases/*.fish` unchanged in this wave.

**Step 1: write the contract test (RED: `registry` doesn't exist)**

```python
# tests/python/test_registry.py
"""modules.toml is the one description of every bootstrap step; the old hand lists must match it exactly."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True

import registry  # noqa: E402

# Frozen from profiles.fish / setup_tasks.py on 2026-12-23 (the behaviour this wave must keep).
DESKTOP = ('packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services vmguest '
           'desktop obs vivaldi prune login loginactivate shell git projects repos hermes verify').split()
WSL = 'packages wslconf stow mise npm sfplugins omp herdr shell git repos verify'.split()
OPT_IN = {'projects', 'repos', 'hermes', 'loginactivate', 'vmguest'}


class Contract(unittest.TestCase):
    def setUp(self):
        self.reg = registry.load(ROOT / 'scripts/bootstrap/modules.toml')

    def test_phase_order_per_profile_is_unchanged(self):
        self.assertEqual(self.reg.phases('desktop'), DESKTOP)
        self.assertEqual(self.reg.phases('wsl'), WSL)

    def test_opt_in_phases_are_unchanged(self):
        self.assertEqual(self.reg.opt_in(), OPT_IN)

    def test_every_dependency_runs_earlier_in_every_profile(self):
        for profile in ('desktop', 'wsl'):
            order = self.reg.phases(profile)
            for step in order:
                for dep in self.reg.step(step).depends:
                    if dep in order:
                        self.assertLess(order.index(dep), order.index(step), (profile, step, dep))

    def test_every_step_explains_itself(self):
        for step in self.reg.steps.values():
            self.assertTrue(step.title and step.why, step.id)

    def test_python_tables_derive_from_the_registry(self):
        import setup_tasks
        self.assertEqual(setup_tasks.DEPENDENCIES, self.reg.dependencies())
        self.assertEqual(setup_tasks.OWNERS, self.reg.owners())
        self.assertEqual(setup_tasks.MODULES, self.reg.backends())

    def test_fish_reads_the_same_order(self):
        out = subprocess.run(['fish', str(ROOT / 'bootstrap.fish'), '--help'], text=True, capture_output=True).stdout
        self.assertIn('Phases (desktop): ' + ' '.join(DESKTOP), out)
        self.assertIn('Phases (wsl): ' + ' '.join(WSL), out)
```

Run: `python3 -m unittest tests/python/test_registry.py`. Expected: ERROR `No module named 'registry'`.

**Step 2: declare the steps.** One table per step, in run order. Excerpt below; the full file has all 28
ids from the union of `DESKTOP` and `WSL`, copying `MODULES`, `OWNERS`, `DEPENDENCIES` and `RERUN_PHASES` from
`setup_tasks.py:23-44` and the order comments from `profiles.fish:10-15` into `why`.

```toml
# scripts/bootstrap/modules.toml: every bootstrap step, in run order.
# backend = fish file in phases/ (function phase_<id>); owner = wizard choice that enables it.
[[step]]
id = "packages"
title = "System packages"
why = "Installs the base tools everything else uses (fish, git, stow, neovim...) with pacman."
backend = "packages"
profiles = ["desktop", "wsl"]
system = true          # changes / ; wrapped in a snapper pre/post snapshot (Wave 3)

[[step]]
id = "obs"
title = "OBS instant replay"
why = "Turns on the replay buffer and hotkeys in OBS. Needs OBS opened once first."
backend = "obs"
profiles = ["desktop"]
owner = "config:apps/obs"
depends = ["flatpak", "stow"]

[[step]]
id = "repos"
title = "Your GitHub repositories"
why = "Sign in to GitHub, then pick which of your own repos (private too) to clone."
backend = "projects"
profiles = ["desktop", "wsl"]
owner = "feature:repos"
opt_in = true
depends = ["packages", "git"]
```

**Step 3: the loader**

```python
# scripts/bootstrap/registry.py
"""Read modules.toml: the single description of every bootstrap step."""
from dataclasses import dataclass, field
from pathlib import Path
import sys
import tomllib


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    why: str
    backend: str
    profiles: tuple
    owner: str | None = None
    opt_in: bool = False
    rerun: bool = False
    system: bool = False
    depends: tuple = field(default_factory=tuple)


class Registry:
    def __init__(self, steps):
        self.steps = {s.id: s for s in steps}
        self.order = [s.id for s in steps]

    def step(self, ident):
        return self.steps[ident]

    def phases(self, profile):
        return [i for i in self.order if profile in self.steps[i].profiles]

    def opt_in(self):
        return {i for i, s in self.steps.items() if s.opt_in}

    def dependencies(self):
        return {i: s.depends for i, s in self.steps.items() if s.depends}

    def owners(self):
        return {i: s.owner for i, s in self.steps.items() if s.owner}

    def backends(self):
        return {i: s.backend for i, s in self.steps.items()}

    def rerun(self):
        return frozenset(i for i, s in self.steps.items() if s.rerun)


def load(path=Path(__file__).with_name('modules.toml')):
    with open(path, 'rb') as handle:
        raw = tomllib.load(handle)['step']
    return Registry([Step(**dict(row, profiles=tuple(row['profiles']),
                                 depends=tuple(row.get('depends', ())))) for row in raw])


if __name__ == '__main__':  # fish: python3 registry.py phases desktop | opt-in
    reg, what = load(), sys.argv[1]
    print(' '.join(reg.phases(sys.argv[2]) if what == 'phases' else sorted(reg.opt_in())))
```

**Step 4: repoint consumers.**
- `setup_tasks.py:23-44`: replace the four literals with `_REG = registry.load()`, then `RERUN_PHASES = _REG.rerun()`,
  `MODULES = _REG.backends()`, `OWNERS = _REG.owners()`, `DEPENDENCIES = _REG.dependencies()`.
- `profiles.fish`:
  - `set -g OPT_IN_PHASES (string split ' ' -- (python3 -B $REPO_ROOT/scripts/bootstrap/registry.py opt-in))`.
  - In each `case`, `set -g PHASES (string split ' ' -- (python3 -B $REPO_ROOT/scripts/bootstrap/registry.py phases $PROFILE))`.
  - Keep `STOW_PACKAGES` as is; Wave 5 decides whether it moves.
- Prerequisite: `bootstrap.sh` must install `python` with fish/git/stow before handing off.
  - Check `bootstrap.sh` first: CachyOS ships Python, but a minimal Arch WSL might not.
  - Add a fish test that `--help` still works.

**Step 5:** `python3 -m unittest tests/python/test_registry.py` → `Ran 6 tests … OK`. Then the full gate:
same fish count as Wave 0 and Python +6.

**Exit:** `grep -n "OPT_IN_PHASES projects\|set -g PHASES packages" scripts/bootstrap/profiles.fish` prints nothing.

## Wave 2: Explain every step and show what's happening (UI)

**Objective:**
- While running, the screen shows the step list with status: done / running / failed / pending / skipped.
- For the current step it shows `title`, `why`, and a live tail of its output.
- On failure, it shows the last lines of output *above* the menu.
- The menu offers **Retry / Undo this step / Skip / Save and exit**, each with the exact shell command
  to do the same by hand.

**Files:**
- Modify: `setup_state.py` (`terminal_backend` tees output to a log file), `setup_ui.py` (runner screen, failure screen), `setup_entry.py`
- Test: `tests/python/test_guided_setup.py` (new classes `RunnerScreen`, `FailureShowsOutput`)

Design rules:
- Logs go to `~/.local/state/dotfiles/bootstrap/logs/<step>.log`, mode 0600, never into the journal. The
  journal's no-logs schema rule (P6) stays.
- Keep the last 3 runs per step.
  - **Risk:** a command could print a secret. Don't add `set -x`-style tracing.
  - BWS/OBS/Vivaldi tokens are never echoed by our phases today. The test greps phase sources for
    `echo .*TOKEN` to keep it so.
- Colours: reuse `THEME` roles. Selection stays a filled background. Running = primary; failed = error role;
  done = secondary.
- Keys: `j/k` browse steps (read-only while running), `Enter` on a finished step opens its log in `less -R`,
  `q` = save and exit. These mirror the existing wizard keys, with no new conflicts.

Tests to write (RED first):
1. `test_failure_screen_shows_last_lines_of_the_step_log`: a backend writes 30 lines and fails; the rendered failure screen contains lines 21–30 and the menu.
2. `test_failure_menu_offers_undo_with_its_command`: undo row text contains the exact undo command for that step (from Wave 3; until then the row is hidden; test asserts hidden when the step has no undo).
3. `test_log_files_are_private_and_rotated`: mode 0600, max 3 per step.
4. `test_runner_rows_use_registry_titles`: step rows show `title`, not the id.

## Wave 3: Undo the current step

**Objective:** every step that changes the system or `$HOME` can be undone, either from the failure/finished
screen or by hand with a printed command.

**System side (A2):** for steps with `system = true`, run
`sudo snapper -c root create --type pre --print-number --cleanup-algorithm number --description "dotfiles: <title>"`
before the step and `… --type post --pre-number N` after it.
- Undo = `sudo snapper -c root undochange N..M`, shown verbatim.
- snap-pac already snapshots each pacman transaction. Grouping them per step makes "undo this step" one command
  instead of many.
- The pre number is stored in the journal as a new optional integer field `snapshot`, validated like `wizard_page`.
- Without a snapper root config (VM facts from Wave 0), the undo row says "System undo unavailable: no snapper
  config. Use a VM snapshot." The step still runs.
- Limits, shown on the undo screen:
  - snapper restores files in `/` only. It does not stop or start services or reload the session.
  - Kernel/bootloader changes need the limine boot menu entry instead.

**Home side (A3):** stow/desktop/login/vivaldi/obs steps record a manifest
`state/manifests/<step>.json` with `{created: [...], replaced: [{path, backup}]}`.
- Undo removes only the paths it created and restores backups.
- For stow steps, `stow -D <pkg>` replaces manual deletes.
- Never touch the FILES drive or anything outside `$HOME` from home undo.

**Files:**
- Create: `scripts/bootstrap/undo.py`
- Modify: `setup_state.py` (journal `snapshot`), `setup_tasks.py` (wrap system steps), `phases/dotfiles.fish` (manifest)
- Tests:
  - New `tests/python/test_undo.py`. Covers the snapper argv built for a step, undo argv, the manifest
    round-trip, and that a path the user changed after the step is **not** deleted (compare mtime/hash) but
    reported.
  - A fish test that `stow` dry-run writes a manifest.

**VM acceptance:** run to `obs`, then undo `vivaldi`. Check that Vivaldi's prefs are restored to the
pre-step backup and that `snapper list` shows the pre/post pair.

## Wave 4: Generations and drift (Nix-inspired)

**Objective:**
- After each fully successful run, write `state/generations/<n>.json` containing:
  - the dotfiles commit SHA and dirty flag;
  - the profile and selection;
  - `pacman -Q` versions of declared packages, flatpak app commits and the stow package list;
  - each step's snapshot pair.
- New `./bootstrap.sh --diff` (chezmoi-style preview) lists:
  - declared but missing;
  - installed explicitly but not declared (`pacman -Qqe` minus manifests);
  - config links that no longer point into the repo.
- New `./bootstrap.sh --generations` lists the generations with date, SHA and counts.
- Each generation also stores the **declared set**: package/flatpak/appimage ids from the manifests at that SHA.
  Wave 4b compares two of them to find what another device dropped.

Out of scope (A4):
- Reinstalling the exact old versions.
- Rollback to a generation: it prints the commands (git checkout of the SHA, `snapper undochange` for its
  snapshots, re-run) rather than running them, because that crosses many steps.

**Files:**
- Create: `scripts/bootstrap/generations.py`, `tests/python/test_generations.py`
- Modify: `setup.py` (`--diff`, `--generations`), `bootstrap.sh` (pass-through flags)

## Wave 4b: `./bootstrap.sh --sync` (A5–A8)

**Objective:** one command to bring a device up to the latest pushed dotfiles, re-running only what changed.

Flow:
1. **Refuse when unsafe (A6).** If `git status --porcelain` isn't empty, or `HEAD` isn't an ancestor of
   `@{upstream}` after `git fetch`, stop. Print the dirty files or the ahead/behind counts, plus the commands to
   resolve it (`git status`, `git log --oneline HEAD..@{u}`). Exit 3. Nothing is changed.
2. **Pull:** `git pull --ff-only`. Old SHA = the last generation's SHA, or `HEAD` before the pull.
3. **Preview** in the wizard's colours:
   - the commits between the two SHAs (`git log --oneline old..new`);
   - the steps whose fingerprints changed (reuse `setup_tasks` fingerprints: the same rule `--resume` uses, so the
     two can't disagree);
   - new packages/apps (manifest diff);
   - **dropped** ones still installed: in the last generation's declared set, missing from the new manifests,
     `pacman -Q` / `flatpak info` true.
4. **Ask (A5):** Start / Save and exit. Dropped items are a separate, unselected group "Remove apps another device
   dropped". They need the same explicit "Yes, really remove them" as the cleanup page and go through
   `prune.fish`'s `pacman -Rp` preflight (A8).
5. **Run** only the changed steps through the normal Runner. Ctrl+C, resume, undo and logs all behave as in
   Waves 2–3. A successful run writes a new generation.

No notifier, no timer (A7).

**Files:**
- Create: `scripts/bootstrap/sync.py`, `tests/python/test_sync.py`
- Modify:
  - `setup.py` (`sync` subcommand), `bootstrap.sh` (`--sync` pass-through)
  - `setup_ui.py` (a preview page that reuses the Review page rendering)
  - `phases/prune.fish` (accept a removal list besides `remove-desktop.txt`)

Tests (RED first; all use a temp git repo with a bare "origin"):
1. `test_dirty_worktree_stops_without_touching_files`: exit 3, the file is byte-identical, no fetch side effects beyond refs.
2. `test_diverged_branch_stops_with_ahead_behind_counts`
3. `test_fast_forward_then_only_changed_steps_rerun`: change `scripts/flatpak-desktop.txt` upstream; only `flatpak` (+ steps whose inputs include it) re-run.
4. `test_dropped_package_is_offered_not_selected`: in the previous generation, not in the new manifest, installed → listed, unselected, and nothing is removed without the confirm row.
5. `test_no_changes_says_up_to_date_and_runs_nothing`

**VM acceptance:**
1. HOST: commit and push a manifest change (the user commits).
2. VM: `./bootstrap.sh --sync`. The preview lists exactly that change; after Start only that step re-runs.
3. Repeat with an uncommitted edit in the VM checkout. It stops and the edit is kept.

## Wave 5: Re-organise and remove duplication

**Objective:** close P3/P4 now that the registry exists.
- Each step's simple verify (a command that must exit 0) moves into `modules.toml` as `verify = [...]`.
- Only verifiers that need logic stay in Python, as named functions keyed by step id, replacing the 30-branch
  `if phase ==` chain.
- `phases/verify.fish` keeps only cross-step checks (e.g. "every stow link resolves") and calls the registry
  for the rest.
- Measure before/after:
  - `grep -c "if phase ==" setup_tasks.py` must drop from 30 to the number of real logic verifiers. Count that
    number in this wave; don't guess it.
  - `wc -l` of `setup_tasks.py` and `verify.fish`.
- Gate: every existing verify test still passes. Add a contract test that every registry step has a verifier.
- Decide here, with the numbers, whether `STOW_PACKAGES` moves into the registry. It's the last per-profile
  list in fish.

## Wave 6: VM acceptance (fresh-install snapshot)

Run from GitHub only (`get.sh` one-liner), after the user pushes. Scenarios, each with a screenshot:

1. Fresh run with the FILES test disk attached → wizard shows drive OK after appsdrive.
2. Ctrl+C during `packages`, and again between steps → `./bootstrap.sh --resume` reopens on the saved page and continues without errors.
3. Force a failure (disconnect network during `flatpak`) → failure screen shows the error lines above the menu, and Retry works after reconnecting.
4. Undo `vivaldi` (home) and `aur` (system) → the state before the step returns; the commands shown match what ran.
5. `--diff` right after a successful run → no drift. Install `htop` by hand → `--diff` lists it as undeclared.
7. `--sync` after a pushed manifest change, and with a dirty checkout (Wave 4b acceptance).
6. Without the FILES disk (fresh-install snapshot as-is) → home-folder fallback.

Record all timings against Wave 0.

## Risks and trade-offs

- **Python becomes required before fish runs the order.** It's already required by the wizard. Wave 1 Step 4
  makes `bootstrap.sh` install it explicitly.
- **snapper undo is coarse.** It reverts all of `/` changed between the pre and post snapshots, including
  unrelated changes made at the same time. The undo screen says so.
- **Logs can leak secrets** if a future phase echoes one. Mitigated by the Wave 2 grep test and 0600 logs.
- **Behaviour drift during the refactor.** Wave 1's frozen order and dependency lists catch it. Remove them only
  if the user later wants to reorder steps on purpose.
- **`--sync` re-run selection depends on fingerprints.** A step whose behaviour changed through a file
  missing from its `inputs` won't re-run. Wave 5's contract test (every step declares inputs) reduces this,
  and the preview shows exactly which steps will run, so the user can spot it.
- **WSL** can't be tested in the VM. It's covered by unit tests only, as today.
