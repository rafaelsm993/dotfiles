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

**Wave 0 handoff (done 2026-12-23 16:55):**
- **HOST gate:** `GATE_EXIT=0`, fish `# pass 51, fail 0`, Python `Ran 426 tests … OK (skipped=1)`.
- **VM (screenshot, fresh install + partial bootstrap):**
  - `/` is btrfs `subvol=/@`, `compress=zstd:3`.
  - Installed: `snapper 0.13.2-2.1` and `limine-snapper-sync 1.33.2-1`.
  - `sudo snapper list-configs` shows a `root` config on `/`. Python is 3.14.10.
  - The CachyOS installer provides these; none of our manifests list snapper.
- **Stop/go:** GO for Wave 3 as planned. snapper needs no install or config step.
- **snap-pac on the VM: not checked** (the query was typed as `snap pac`). It doesn't matter: Wave 3 creates its
  own pre/post pairs with `snapper create`, independent of snap-pac.
- **Timings:** deferred to Wave 6, compared against a VM run of the pre-change commit.
- **Repo state:** uncommitted changes from earlier work (`setup_entry.py`, `setup_state.py`, `setup_ui.py`,
  `test_guided_setup.py`, `apps/vivaldi/look-and-feel/look-and-feel.json`). Wave 1 builds on top of them.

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

**Wave 1 handoff (done 2026-12-23):**
- **Created:**
  - `scripts/bootstrap/modules.toml`: 27 steps, each with `title` + `why`.
  - `scripts/bootstrap/registry.py`: rejects unknown keys, duplicate ids, unknown profiles, and dependencies
    that aren't declared earlier.
  - `tests/python/test_registry.py`: 7 tests.
- **Repointed:**
  - `setup_tasks.py`: `RERUN_PHASES`/`MODULES`/`OWNERS`/`DEPENDENCIES` now come from the registry.
  - `profiles.fish`: `PHASES` and `OPT_IN_PHASES` now come from `registry.py`.
- **Gate:** `GATE_EXIT=0`, fish 51 pass, Python `Ran 433 … OK (skipped=1)`. That's +7 over Wave 0's 426.
  Exit grep prints nothing.
- **Deviations:**
  - 7 tests instead of 6. Added: unknown keys and undeclared dependencies are rejected; `RERUN_PHASES` is pinned too.
  - `rerun` is a step flag, not a separate list.
  - Removed the plan's `system` key. It has no consumer until Wave 3, which adds it with its test.
  - Prerequisite already met: `bootstrap.sh:57` already installs `python` with fish/git/stow.
  - `--help` now lists the opt-in steps in run order (`vmguest loginactivate projects repos hermes`) instead of
    the old hand-written order. The set is the same; only the text order changed.
  - `bootstrap.fish --help` takes 0.13 s, including the two registry calls.
- **Left as is:** the `test_selection_backend.py:21` fixture sets its own `OPT_IN_PHASES` on purpose; it's a
  test-local preamble.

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

**Wave 2 handoff (done 2026-12-23):**
- **Changed design: no curses screen while a step runs.** Steps prompt interactively (sudo, yay, `gh auth login`),
  so they must own the terminal. Instead:
  - Each step prints a header in the Noctalia primary colour: "── Step i/N: <title>", then its `why` and its log path.
  - The step runs on a pseudo-terminal (new `setup_logs.py`). Output stays live on screen and is copied to
    `<state>/logs/<step>.log`: folder 0700, files 0600, last 3 runs kept, written by the single runner.
- **Failure screen:**
  - Shows "Step failed: <title> (<id>)", the full log path and the newest log lines, without colour codes and with
    progress bars at their final state. The lines are trimmed to fit, so the menu always shows.
  - Menu: Retry this step / Back to choices / Save and exit (resume later: `./bootstrap.sh --resume`).
- **Not built yet:**
  - The Undo row comes in Wave 3.
  - The plan's **Skip** row is dropped. The Runner has no "skipped" status, and skipping would leave dependent
    steps running on a missing prerequisite. "Back to choices" and unticking the item does the same safely.
- **Runner:** calls `backend.step(task, i, N)` before each step, including before its sign-in command, so sign-in
  output is logged too.
- **Verified on a real pseudo-terminal:**
  - A typed answer reaches the step.
  - A hidden password typed at a no-echo prompt is not in any log.
  - Ctrl+C in the step → exit 130, so the Runner marks it interrupted.
  - A missing program → 127.
- **Tests:** new `tests/python/test_setup_logs.py` (9) and 3 failure-screen/entry tests in
  `test_setup_ui.py`/`test_setup_entry.py`. One secrets guard: no phase echoes `$…TOKEN/SECRET/PASS…`.
- **Gate:** `GATE_EXIT=0`, fish 51, Python `Ran 445 … OK (skipped=1)` (+12).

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

**Wave 3 handoff (done 2026-12-23):**
- **New `scripts/bootstrap/undo.py`:**
  - `Store`: snapper pre/post, home manifest, undo.
  - `Guard`: the Runner hook. `before`/`after` run around every step, including failed or interrupted ones.
  - `undo_step`: explains the undo, asks y/N, reverts, and marks the step `pending` / `undone`.
  - Store location `<state>/undo/<step>/`, folders 0700, files 0600. Only the latest run of each step can be undone.
- **New registry keys in `modules.toml`:**
  - `system = true` on 12 steps: packages, aur, appsdrive, wslconf, services, vmguest, obs, prune, login,
    loginactivate, shell. A contract test checks that this list equals the steps whose phase, or a helper it calls,
    uses `sudo`.
  - `home` on stow (`@stow` = every linked file, its `.pre-stow.*` backup and the folders it creates), desktop,
    obs, vivaldi and git. Only paths ending in `/` are watched recursively.
  - `undo_note` on desktop, vivaldi, git and flatpak.
- **Safety rules, each covered by a test:**
  - A file changed after the step is kept and reported.
  - A folder the step created is removed only when empty.
  - If the system undo fails, home files are not touched.
  - Undo data is skipped rather than failing the step: no snapper config, a failed snapshot, or more than
    50 MB / 5000 files to copy.
- **Entry points:**
  - The failure menu shows "Undo this step (by hand: ./bootstrap.sh --undo ID)" when there's something to undo,
    then returns to the menu.
  - `./bootstrap.sh --undo` lists the steps that can be undone; `--undo STEP` undoes one. It names the done steps
    that depend on it, which re-run on `--resume`.
- **Bug caught against real snapper:** `list-configs` draws its table with `│`, not `|`.
  - Now uses `snapper --csvout --no-headers list-configs`, which prints `root,/` on both the host and the VM.
  - The test pins that output, plus a host test that skips when there's no snapper config.
- **Measured on this host (read-only scan):**

  | Step | Entries | Copied | Time |
  |---|---|---|---|
  | stow | 460 | 0.1 MB | 0.02 s |
  | vivaldi | — | 6.4 MB | — |
  | obs, desktop, git | — | < 0.05 MB each | — |

- **Not verified yet:** a real `sudo snapper create` / `undochange`. It needs your password and a pushed commit for
  the VM, so it moves to Wave 6 scenario 4.
- **Gate:** `GATE_EXIT=0`, fish 51, Python `Ran 465 … OK (skipped=1)` (+20).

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

**Wave 4 handoff (done 2026-12-23):**
- **New `scripts/bootstrap/generations.py`:** each fully successful wizard run writes `<state>/generations/<n>.json`
  (folder 0700, files 0600). A generation holds:
  - the commit SHA and whether the checkout was dirty, the profile and selection;
  - the declared pacman/aur/flatpak/appimage/stow sets and the installed versions of the declared items;
  - the `pacman -Qqe` and flatpak app baseline;
  - each step's snapper pair.
- **`./bootstrap.sh --generations`** lists them.
- **`./bootstrap.sh --diff`** compares the saved selection with the machine, against the newest generation:
  - declared but not installed;
  - config links missing or not pointing into the repo;
  - installed by hand since that generation and not declared;
  - a note when the dotfiles commit has moved.
- **Change from the plan, "undeclared":** it means *explicitly installed since the newest generation*. A fresh
  CachyOS has around 200 explicit installer packages, so "explicit minus declared" would be noise.
- **Bugs found by running it on this host (temp state only):**
  - `flatpak list --app` hides extensions, so the OBS VkCapture plugin looked missing. Declared checks now list all refs.
  - Stow's built-in ignore list (`.gitignore`, `README*` at the top…) wasn't applied. `undo.stow_files()` now
    applies it for both undo and diff. Cross-checked: `stow -n` links 42 files in nvim, and `stow_files` returns 42.
- **Real drift found on this host:** `gtk4-layer-shell` (`packages-desktop.txt:100`) and
  `com.obsproject.Studio.Plugin.OBSVkCapture` (`flatpak-desktop.txt:7`) are declared but not installed.
- **Timing:** record 0.11 s, diff 0.13 s on this host.
- **Not covered:**
  - AppImages aren't checked by `--diff`.
  - Runs through `bootstrap.fish` directly don't write generations; only the wizard does.
- **Gate:** `GATE_EXIT=0`, fish 51, Python `Ran 477 … OK (skipped=1)` (+12).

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

**Wave 4b handoff (done 2026-12-23):**
- **New `scripts/bootstrap/sync.py`, `./bootstrap.sh --sync`:**
  - `check`: stops with exit 3 and changes nothing when there's no upstream, tracked files have uncommitted changes,
    or the branch diverged (prints ahead/behind counts and the `git log` commands). Untracked files don't block;
    git still refuses a fast-forward that would overwrite one.
  - Then `git fetch` and `git merge --ff-only @{u}`.
  - `plan`: keeps the saved choices, adds only *new default* items (baseline = the newest generation's new
    `catalog` field, otherwise the catalog before the pull), drops IDs that left the lists, and lists dropped
    packages/flatpaks still installed. Steps to re-run use the Runner's own rule: not done, fingerprint changed,
    or a dependency re-runs (`changed_steps`).
  - Menu: Start / Start, then remove the N dropped packages (then "Yes, really remove them") / Save and exit.
    Removal runs only after a fully successful run, through `bootstrap.fish --only prune --remove FILE`
    (new `--remove` in `cli.fish`; `phase_prune` uses that list instead of `remove-desktop.txt`, with the same
    `pacman -Rp` preflight and flameshot guard). Desktop only: WSL has no prune step.
  - Dropped flatpak apps are listed with `flatpak uninstall APP`, never removed.
- **Refactor:** the run/failure/sign-in loop moved from `interactive_setup` into `setup_entry.run_saved`, so the
  wizard and `--sync` share it (retry, undo, back, Ctrl+C, generations).
- **End-to-end on this host** with a scratch copy of the working tree, a bare origin and a device clone, state in
  `$TMPDIR`, choosing Save (nothing installed):
  - no upstream change: "Up to date at 03253cd: nothing to run." (0.49 s);
  - adding one flatpak upstream: re-runs flatpak, obs (depends on it) and verify; VLC listed as new (0.52 s);
  - dropping an installed package from `packages-desktop.txt` re-runs 13 steps, because that list is an input of
    packages/desktop/git/services/appsdrive/verify and the rest depend on packages. That's what `--resume` would
    do today; trimming those inputs belongs in Wave 5;
  - dirty README: exit 3, edit kept; local commit plus upstream commit: diverged message, exit 3.
- **Flaky test seen once:** `test_setup_ui.TerminalTests.test_real_sigint_restores_terminal_without_start` timed
  out on a slow gate run (24 s); 5/5 alone and the next full gate passed. Not caused by this wave.
- **Gate:** `GATE_EXIT=0`, fish 51 (prune test extended), Python `Ran 493 … OK (skipped=1)` (+16).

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

**Wave 5 handoff (done 2026-12-23):**
- **Safety net first:** `tests/python/verifier_golden.py` records, for all 38 desktop+WSL tasks on fake paths, every
  probe each verifier makes (probes answering 0 and answering 1), plus each task's inputs, selection and
  dependencies, into `tests/fixtures/verifier-golden.json`. `test_registry` compares against it. The refactor
  below kept it byte-identical until the deliberate input trim.
- **Verifiers:**
  - 9 steps now declare their check in `modules.toml`: `verify` (commands that must all exit 0) or
    `verify_each` (one command per selected row): packages, aur, npm, sfplugins, rust, herdr, vmguest, git, hermes.
    `{home}`/`{repo}`/`{row}` only fill their own argument, never a script (test).
  - 17 steps keep a named Python function in `setup_tasks.LOGIC` (login and loginactivate share one): prune, stow,
    mise, flatpak, appimage, omp (an "or"), shell, wslconf, login, loginactivate, projects, repos, services,
    appsdrive, desktop, obs, vivaldi, verify.
  - Contract test: every registry step has exactly one verifier.
  - Numbers: `if phase ==` 30 → 6. The remaining 6 are in `build_tasks` (skip rules, auth, special inputs), not
    verifiers; the verifier chain has none. `setup_tasks.py` 410 → 468 lines (each verifier is now its own
    function); `modules.toml` 315 lines.
- **Inputs:** the per-step extra input files moved into `modules.toml` (`inputs`); a new `reads` key says which
  other parts of the selection a step looks at. Trimmed after reading each fish phase: desktop reads only
  `config` items; git, services and appsdrive read none (no `selected_item` in their phases). Probes unchanged.
- **Dependents (user decision, 2026-12-23: "Re-check dependents: keep them done if their check still passes,
  re-run only if it fails"):**
  - `Runner.run` no longer marks every dependent of a changed step pending. A step runs again when its own inputs
    changed or it isn't done; every done step's `verify()` already runs on every run, so a dependent broken by its
    prerequisite still gets caught and re-run, including after a crash.
  - Tests rewritten for the new rule: `test_drift_rechecks_dependents_and_reruns_only_failing_ones`,
    `test_dependent_is_rechecked_after_an_interrupt_and_runs_if_broken`.
  - `sync.changed_steps` returns `(run, recheck)`; the preview lists both.
  - **Found while measuring:** steps marked `rerun = true` (appsdrive, herdr, services, desktop, git, hermes) run on
    every run; the Wave 4b preview left them out. They're now listed whenever anything runs.
- **Effect, measured on a scratch copy** (default desktop selection, everything done; run = own changes + rerun steps):

  | Change | Wave 4b | Now: run | Re-checked only |
  |---|---|---|---|
  | drop a package | 13 (+ rerun steps not shown) | 8 (packages, rust, verify + 5 rerun) | 5 |
  | add a flatpak | 3 (+ rerun) | 7 (flatpak, verify + 5 rerun) | 1 |
  | edit mimeapps | — | 5 (the 5 rerun steps, desktop included) | 1 |
  | edit an nvim config file | 12 (+ rerun) | 7 (stow, verify + 5 rerun) | 8 |

- **Flaky test seen again:** `test_real_sigint_restores_terminal_without_start` failed in one 25 s gate run.
  12 parallel runs alone all pass; the next full gate passed. Still unexplained; not touched by this wave.
- **Left as is:**
  - `verify.fish`: already only cross-step checks (commands on PATH, every stow package fully linked, herdr
    config, WSL keychain, cursor).
  - `STOW_PACKAGES` stays in `profiles.fish`. The only gain would be skipping the fish call in `catalog()`
    (0.134 s per call); it's one place already with four fish consumers.
- **Gate:** `GATE_EXIT=0`, fish 51, Python `Ran 497 … OK (skipped=1)` (+4).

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

**Wave 6 decisions (user, 2026-12-23):**
- Timings come from the new commit's per-step logs (`logs/<step>.log` birth time to last write); no baseline run
  of ddb5a0e.
- The agent may shut down the VM and revert it to `fresh-ssh` itself. `fresh-install` (no SSH) isn't used:
  scenario 6 runs on `fresh-ssh` with the FILES disk detached (`--config`, VM off) and reattached afterwards.

**Wave 6 findings, first VM run (caab0c6, 2026-12-23 22:06–22:30):**
- Times (log birth → last write): packages 93 s, aur 79 s, flatpak 104 s, sfplugins 71 s, login 34 s, repos 463 s
  (mostly the GitHub sign-in and the failed clones); every other step under 16 s. The whole run up to `repos` took 8.5 min.
- **Fixed: sudo asked in every system step, and `--resume` stopped at "authentication required".** This came from
  Wave 2: each step ran in its own terminal session, and sudo caches the password per session. On resume the
  `sudo -v` ran inside a step's session, so the Runner's check from our session never saw it.
  - Steps now keep our session. Only their output goes through a pseudo-terminal, so logs, colours and progress
    bars stay. Ctrl+C and typed answers go straight to the step.
  - The `sudo -v` prompt goes to the real terminal (`StepLog.auth`).
  - Steps with `interactive = true` (repos: curses picker + GitHub sign-in) run without a log.
  - Checked in a real pty harness: the child has the same tty, `read` gets typed input, Ctrl+C returns 130.
- **Fixed: page 7 ("Remove apps and extras") lagged.** Each keypress ran `pacman -Q` once for every removal
  candidate; results are now cached per wizard.
- **User decisions (2026-12-23), done:**
  - **GitHub key import:** without `id_ed25519_github` in `<FILES>/Backups/ssh`, the git step asks for the path
    to any existing private key (any name, e.g. on a USB stick; `DOTFILES_SSH_KEY` for scripts). It checks the key
    with `ssh-keygen -l`, installs it as `~/.ssh/id_ed25519_github` (600, `.pub` 644, derived with
    `ssh-keygen -y` when missing), and saves a copy in `<FILES>/Backups/ssh` (700/600), so later machines restore
    it silently. Checked for real in a temp HOME, including a non-key file being rejected.
    - `gh auth login` now passes `--skip-ssh-key`, so gh no longer makes the stray `~/.ssh/id_ed25519`.
    - repos stops before the picker when the key is missing, and names the fix (`./bootstrap.fish --only git`).
  - **Reboot:** steps with `reboot = "…"` in modules.toml (services: groups; shell: login shell; loginactivate:
    login screen) that ran make the end of the run ask "Reboot now?" (y/N; Ctrl+C asks nothing).
    - Yes with steps left writes a one-shot `resume-at-login` marker (0600, repo path). Hyprland's start hook runs
      `dotfiles-resume-at-login`, which deletes the marker first and then opens WezTerm on `./bootstrap.sh --resume`.
    - Yes with nothing left just reboots (`systemctl reboot`).
    - No: says what waits for the reboot and how to continue.
  - **Noctalia:** `settings.toml`/`state.toml` are no longer stow links (`STOW_IGNORE_ARGS` in lib.fish, mirrored
    by `undo.APP_OWNED`).
    - The stow phase turns old links into copies with the same content (no visible change on this PC), and
      copies `settings.toml` once on a new machine. `state.toml` is Noctalia's alone.
    - The repo copies stay where they are, so this PC's links keep working until its next stow. Delete the repo
      `state.toml` once every machine has run stow.
  - **Dotfiles move to FILES:** at the end of a run (not after Ctrl+C), `setup_entry.move_to_drive` moves a
    home clone to `<drive>/Projects/dotfiles` once appsdrive is done (the drive mounts at boot). It copies to
    a staging folder, repoints the stow links, keeps done steps done (recomputed fingerprints), saves the new
    repo path in the journal, then replaces the old folder with a link to the new one. If a copy is already
    on the drive, it stays put.
- **Not checked:** `gh auth status` said the token was invalid after the reboot.
- **Second VM run (788dd50), findings and fixes:**
  - The stow check still expected Noctalia's two files as links, so stow failed on every run.
    `setup_tasks._payload` now skips `undo.APP_OWNED`. Checked on the VM: no other stow link is wrong.
  - The move to FILES ran after that failed run. It now runs only when the run ends with code 0.
  - All later steps re-ran (input-changed): every step lists `lib.fish`/`setup_tasks.py` as an input,
    so a code update re-runs them once. That is by design.
- **Guided sequence (user decisions):** same run, after the system steps, one screen each; GitHub key +
  identity, repos, Hermes; only when every system step is done; clone the repos picked before over SSH.
  - `guided = true` in modules.toml (git, repos, hermes; all `interactive`). `Runner` asks
    `backend.offer(task, position, guided)`. Skip leaves the step `pending` with error `skipped`, and steps
    that depend on it are skipped too. `verify` no longer depends on the guided steps. `projects` now
    comes before `git` (it depends on `mise` only).
  - `StepLog.offer`: the first one prints "System setup finished. Now, one at a time: 1. … 2. … 3. …".
    Each step shows "Step i of 3: title. why" with Next / Skip; q stops the run (resume).
  - The run's end lists "Skipped for now: …" and a short "Left for you" list. Wizard steps run with
    `DOTFILES_WIZARD=1`, so they no longer print the other phases' skip lines or "Next steps" after
    every step.
  - Fish menus: `ask_choice`/`ask_text` in lib.fish (`DOTFILES_ANSWER_<id>` answers them; `quit` = q).
    `menu.py` draws on /dev/tty. Checked in a real pty: j+Enter → `b`, q → 130, typed text read.
  - git: menu import / create / skip. Create runs `ssh-keygen -t ed25519 -C <email>`, shows the `.pub`,
    copies it with wl-copy, opens github.com/settings/ssh/new, waits for Enter, then backs it up.
    `github_ssh_check` runs `ssh -T` with Retry (live on this PC: "you are rafaelsm993"). Name and
    email are asked when unset.
  - repos (`github_repos.run`): key and `ssh -T` user first; clones the remembered picks with
    `git clone git@github.com:…`. Menu: Done / by name / list (gh sign-in only here, `--skip-ssh-key`).
    Picks are saved even when closing with q.
  - hermes: shows the newest zip with its date. Restore / another zip / fresh `hermes setup`, then
    `hermes profile use <pick>`. Without a terminal it keeps the old default (newest zip).
  - `docs/VM-TESTING.md`: HOST/VM command list (reset, backups to the test disk, Hermes backup with
    `--routines-paused`).
- **Third VM run (1a63a4c), findings and fixes:**
  - Palette sync broken: the fresh image's Noctalia had already written a default `settings.toml`, so the
    "copy only when missing" rule never applied yours (no `~/.config/hypr/noctalia.lua`).
    - `noctalia_own_state` now applies yours once per machine: the default is kept as
      `.pre-dotfiles.<time>`, and a marker `$XDG_STATE_HOME/dotfiles/noctalia-settings-applied` is written.
    - It also runs `noctalia msg config-reload` when Noctalia is running. Checked on the VM: the scheme
      went from `builtin Noctalia` to `wallpaper faithful`, and `noctalia.lua` was written.
  - Reboot moved earlier (user decision): `Runner.before_guided` runs once before the first guided step.
    `GuidedReboot` offers the reboot when a `reboot` step ran in this run; yes means marker + reboot
    (Runner code 23), and the guided steps continue in the terminal opened at the next login. The end
    of the run doesn't ask again.
  - OBS step failed after every reboot (Hyprland starts OBS at login). It now asks to restart OBS
    (`flatpak kill`, configure, `setsid -f flatpak run … --startreplaybuffer --minimize-to-tray`).
- **Fourth VM run (9a429af):** the OBS step failed 3 times with `verification-failed` even though
  `configure.py` succeeded. Cause: the verifier ran `configure.py --check`, a flag that never existed
  (argparse exit 2), so the check could never pass once OBS had a config. This bug predates Wave 6.
  Added `check()` plus `--check`, which runs `configure` on a temp copy and changes nothing. Checked on
  the VM: `check=0`, and `basic.ini`'s md5 is unchanged. Because of this failure, the reboot prompt
  before the guided steps was never reached.
- **Fifth VM run (b2b6887):** OBS passed, but no reboot question came before the GitHub step.
  Cause: `interactive_setup` (the real `./bootstrap.sh` path) passed `executor=execute_saved` explicitly,
  so `run_saved` never attached `GuidedReboot`. The unit tests only called `run_saved` directly.
  `interactive_setup` now leaves `executor=None`, and `run_saved` wraps `execute_saved` with the pause.
  Test `test_the_real_entry_hands_the_reboot_pause_to_the_runner` (RED before the fix).
- GitHub check in herdr: herdr hands down `SSH_AUTH_SOCK=~/.config/herdr/herdr.sock.agent`, a link to
  `herdr.sock.unavailable`, so `remember` and the BatchMode `ssh -T` could never work.
  - `github_ssh_agent` replaces a dead socket with `$XDG_RUNTIME_DIR/ssh-agent.socket`.
  - `github_ssh_check` runs `ssh-add` once when GitHub refuses a key that isn't loaded.
  - Test `test_github_check_unlocks_a_passphrase_key_in_the_agent_first`.
- User decision: after the first reboot, the dotfiles are already on FILES and the bootstrap continues there.
  - On "Reboot now?" = yes, `GuidedReboot` calls `move_to_drive` (via `offer_reboot(before_reboot=)`)
    before writing the marker, so the login terminal runs `<FILES>/Projects/dotfiles/bootstrap.sh --resume`.
  - Declining moves nothing.
- Gate after all fixes: fish `# pass 64`, Python `Ran 535 … OK (skipped=1)`.
- **Next:** the user commits and pushes; revert the VM to `fresh-ssh` and run the scenarios again.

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
