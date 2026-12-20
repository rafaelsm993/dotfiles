# Desktop pruning and configuration review implementation plan

> **Execution:** Planning only was authorized when this file was written. Execute only after the user says to proceed. Use foreground work unless delegation is separately authorized. Do not commit, branch, push, restart the desktop, or close user applications without explicit permission. A request for frequent commits in a plan is not permission to stage the already-dirty worktree.

**Goal:** Remove demonstrably unnecessary applications reproducibly, and simplify genuinely mixed or duplicated configuration code without changing the established workflow or touching Neovim configuration.

**Architecture:** Keep the existing package manifests, Fish bootstrap phases, GNU Stow layout and application entry points. Add one small desktop-only package-pruning phase with an explicit allowlist, dependency preflight and normal pacman dependency checks; retain dependency-blocked applications rather than ripping out desktop/kernel infrastructure. Treat 150 lines as a review trigger, not a maximum: retain cohesive code and vendor/data files, and extract only the keymap sheet's shared file-writing boundary and distinct MangoHud protocol.

**Tech stack:** Arch/CachyOS pacman, Fish, GNU Stow, Python unittest/PyGObject, Hyprland Lua, Noctalia QML, WezTerm Lua.

## Current context and verified assumptions

Read-only observations on **2026-12-16, approximately 21:00–21:05 -03**. Refresh them before execution; neither tests nor package removal ran during planning.

- Workspace: `/mnt/FILES/Projects/dotfiles`, branch `main`, observed HEAD `1380983`; `git status --porcelain` reported 88 entries. Many files and entire test directories are untracked. Never reset/stash/checkout over this work or use `git add .`.
- `bootstrap.fish` sources `scripts/lib.fish`, `scripts/bootstrap/{profiles,cli,run}.fish` and explicitly named `scripts/bootstrap/phases/*.fish`. Desktop and WSL phase lists live in `scripts/bootstrap/profiles.fish`; `scripts/bootstrap/run.fish` runs them and records failures.
- The workflow launches **WezTerm**, **Vivaldi**, **Dolphin** from `hypr/.config/hypr/hyprland.lua`; screenshots use Flameshot. `xdg-mime query default x-scheme-handler/https` returned `vivaldi-stable.desktop`.
- `xdg-mime query default text/plain` returned **`org.gnome.TextEditor.desktop`**. Text Editor IS currently used as a desktop default, even if rarely clicked; do not claim otherwise. No installed `/usr/share/applications/nvim.desktop` was found, and Neovim is excluded from this change.
- No requested app process was found by the exact-name process query. This proves only “not running at inspection,” not “never used.” No historical usage claim is made.
- Git reported no configured diff/merge tool or core editor in the inspected configuration. Meld is explicitly installed and explicitly listed in `scripts/packages-desktop.txt`. Older user context mentions Meld; the present request permits removing it if current references are absent, so recheck before removal.
- `systemctl is-active scx_loader` returned **active**, while `is-enabled` returned **disabled**. Do not stop or disable it. The GUI is not the scheduler daemon.
- `pacman -Rp --print-format '%n' micro cachyos-micro-settings alacritty firefox meld shelly` succeeded and listed exactly those six packages (in pacman's order). This was a read-only transaction preview, not an uninstall.
- A preview removing all nine requested packages failed on required dependencies. `-Rns --print` is invalid in this pacman build; use **`pacman -Rp`**, not that combination, for read-only planning.

### Application decisions

| User label | Exact package | Evidence / decision |
|---|---|---|
| Micro | `micro` | Remove together with the otherwise-unused configuration package `cachyos-micro-settings`; it requires Micro. No active repo consumer found. Preserve user configuration/data. |
| Swash | `swash` | Retain for now: required by `cachyos-hypr-noctalia`. Flameshot is our screenshot tool, but replacing/removing the parent desktop package is a separate migration. Do not silently hide it instead of uninstalling. |
| Allacraty | `alacritty` | Remove. Installed, no hard reverse dependency reported by preview. Leave `cachyos-alacritty-config` installed because the desktop metapackage requires that separate configuration package; do not confuse it with the executable package. |
| Mozilla Firefox | `firefox` | Remove executable package; Vivaldi is already the browser/default. Do not delete Firefox profiles, exports or personal data. Keep generic window-matching/focus exclusions unless they cause a real problem. |
| Kitty | `kitty` | Retain for now: required by `cachyos-hypr-noctalia`. Do not use `pacman -Rdd`, fake `provides`, `IgnorePkg`, or remove its parent to force this. |
| Meld | `meld` | Remove from manifest and installed packages if fresh Git/config/process checks still show no consumer; if a real project diff/merge dependency appears, stop and report it. Do not substitute a new diff tool or modify Neovim. |
| Text Editor | `gnome-text-editor` | Retain: required by `cachyos-hypr-noctalia` AND currently the default for text/plain. Replacing its MIME handler requires an agreed replacement; none invented here. |
| Sched-ext Manager | `scx-manager` | Retain: required by `cachyos-kernel-manager`. Preserve kernel manager, `scx-scheds`, `scx-tools`, scheduler config and active service. Removing the GUI requires an explicit decision to replace/remove its parent. |
| Shelly | `shelly` | Remove. No hard reverse dependency or current workflow reference found. Pacman/yay already provision packages; do not add another GUI. |

**Scope checkpoint:** This plan removes six packages (five named apps plus Micro's settings package), not all nine named apps. Four apps remain for the concrete reasons above. If the user requires their physical removal too, stop after the audit and obtain approval for a separate desktop/kernel-manager dependency migration; execution approval alone does not authorize it.

## Audit: every non-Neovim file over 150 lines

Inventory policy: count physical lines of readable files, excluding `.git`, `.hermes`, binary assets, ASCII-art text, `node_modules`, symlinks and the `nvim/` tree. Tests/docs are reviewed but not treated as application configuration. Counts below were measured from the live worktree, not from Git HEAD.

### First-party code/configuration

| Exact path | Lines | Decision |
|---|---:|---|
| `apps/keymap-sheet/app.py` | 457 | Keep GTK window/controller cohesive. Change only imports/calls needed for the MangoHud extraction. Do not add a widget class per row or a UI framework. |
| `apps/keymap-sheet/build.py` | 229 | Keep: five short config parsers + aggregator. Splitting one parser per file adds indirection, not reusable logic. |
| `apps/keymap-sheet/settings.py` | 563 | Extract shared file persistence to `storage.py` (two real consumers) and distinct MangoHud config/chord logic to `mangohud.py`; keep settings validation/search/theme cohesive. Result may remain >150 lines. |
| `fish/.config/fish/completions/copilot.fish` | 944 | Keep command-generated-looking completion mapping; do not manually split option tables. Origin/regeneration command is not verified: document that uncertainty rather than inventing one. |
| `fish/.config/fish/tokyo.omp.json` | 177 | Keep declarative prompt data and role templates. Minifying it or loading arbitrary fragments does not simplify it. |
| `hermes-live/.local/bin/hermes-live` | 162 | Keep: one executable with watcher, extension setup and fallback. Splitting it risks isolated `python -I` imports and Stow path handling for little gain. |
| `hypr/.config/hypr/hyprland.lua` | 540 | Keep in this pass. Global/resize submaps intentionally share binds, but parser in `apps/keymap-sheet/build.py` reads literal `hl.bind` calls; replacing them with loops/helpers without a parser contract silently loses keymap rows. Repetition is documented; no broad rewrite now. Remove dead commented tutorial sections only if clearly nonfunctional; not required for acceptance. |
| `scripts/fastfetch-ascii-import.py` | 229 | Keep: one import/fit pipeline with pure functions. No resize service, plugin system or one-consumer helper package. Preserve user additions/reject IDs. |
| `wezterm/.config/wezterm/theme-sync.py` | 171 | Keep: one subprocess coordinates three palette consumers with shared contrast helpers. Preserve explicit Hermes footer/session fields. |
| `wezterm/.config/wezterm/wezterm.lua` | 347 | Keep: settings, opacity, palette and registered events share runtime state. Its section boundaries are clear; splitting single-consumer closures risks initialization order and test harness compatibility. |
| `noctalia/.config/noctalia/settings.json` | 805 | Keep schema-owned data/arrays. Do not minify, reorder the user's bar, or split into unsupported includes. |
| `noctalia/.local/state/noctalia/settings.toml` | 235 | Keep runtime/schema-owned state untouched; do not regenerate, commit VM copies, or treat length as complexity. |

### Vendored Noctalia files (reviewed as a group; retain upstream structure)

Plugin manifests identify `polkit-agent` **1.0.6** (Noctalia Team) and `screen-toolkit` **1.3.3** (ycf-anon), both from `noctalia-dev/noctalia-plugins`. `plugins.json` shows Screen Toolkit disabled. Do not refactor third-party internals, remove authentication UI, enable a disabled plugin, or invent a vendor fork just to meet 150 lines. The disabled bundle can be removed in a separate plugin-cleanup decision, not silently bundled with app pruning.

| Exact path relative to `noctalia/.config/noctalia/plugins/` | Lines |
|---|---:|
| `polkit-agent/PolkitWindow.qml` | 259 |
| `screen-toolkit/Main.qml` | 724 |
| `screen-toolkit/Panel.qml` | 803 |
| `screen-toolkit/README.md` | 350 |
| `screen-toolkit/Settings.qml` | 361 |
| `screen-toolkit/i18n/en.json` | 306 |
| `screen-toolkit/i18n/fr.json` | 206 |
| `screen-toolkit/i18n/tr.json` | 206 |
| `screen-toolkit/overlays/Annotate.qml` | 1752 |
| `screen-toolkit/overlays/Measure.qml` | 427 |
| `screen-toolkit/overlays/Mirror.qml` | 584 |
| `screen-toolkit/overlays/Pin.qml` | 497 |
| `screen-toolkit/overlays/Record.qml` | 360 |
| `screen-toolkit/overlays/RegionSelector.qml` | 390 |
| `screen-toolkit/widgets/ResultColor.qml` | 372 |
| `screen-toolkit/widgets/ResultOcr.qml` | 265 |
| `screen-toolkit/widgets/ResultPalette.qml` | 226 |
| `screen-toolkit/widgets/ResultQr.qml` | 274 |

### Documentation and tests

Retain rather than split by line count:
- `.github/copilot-instructions.md` (197), `README.md` (497), `docs/FRESH-INSTALL-DESKTOP.md` (175), `docs/FRESH-INSTALL.md` (325), `docs/HANDOFF-2026-08-25.md` (236), `docs/HANDOFF-2026-10-05.md` (193).
- `tests/test_bootstrap.fish` (172), `tests/python/test_keymap_sheet.py` (1008), `tests/python/test_theme_policy.py` (182), `tests/fixtures/keymaps-baseline.json` (337). Update only affected test consumers. Leave `tests/nvim/test_git.lua` (175) and all Neovim configuration untouched.
- Initial inventory contained 36 non-test paths over the threshold, including documents/vendor files. New files/tests written after this plan must be inventoried again; do not hardcode 36 as a permanent gate.

## Tasks (each numbered work unit is approximately 2–5 minutes)

### 1. Re-establish baseline and stop conditions

First check package-source duplication with `flatpak list --app --columns=application,installation` and desktop entries under `~/.local/share/applications`, `/usr/share/applications`, and Flatpak export directories. If another installation of a named app is found, identify its exact ID/scope and obtain a reviewed extension to the removal policy; do not treat removing one pacman package as complete removal of duplicates. Do not delete app data.

Read this plan, `scripts/bootstrap/{profiles,cli,run}.fish`, `scripts/bootstrap/phases/{packages,desktop,shell}.fish`, `scripts/lib.fish`, `tests/run_all.sh`.

Run on the host from `/mnt/FILES/Projects/dotfiles`:

```bash
git status --short
git rev-parse --short HEAD
pacman -Rp --print-format '%n' micro cachyos-micro-settings alacritty firefox meld shelly
systemctl is-active scx_loader
xdg-mime query default text/plain
git config --show-origin --get-regexp 'diff\..*|merge\..*|core.editor'
```

Expected invariant, not a claimed new execution: preview includes only the six candidate packages; service/default remain as observed unless the user changed them. Git's no-match exit 1 is normal. If dependencies/processes/MIME defaults changed, update the audit before removing anything. Re-scan relevant project-local Git configurations for Meld, without reading credentials or printing unrelated settings. If Meld is a real configured tool, retain it and remove it from the prune list; report the deviation.

Save baseline output under `$TMPDIR` once execution is authorized. Run `./tests/run_all.sh` and record its real status/counts; no baseline execution was done during this planning turn. Preserve the known headless `apex_ls` warning separately from failures.

### 2. RED: test desktop pruning without real pacman/sudo

Create `tests/fish/test_desktop_prune.fish` with this complete test. It sources only the new phase, not the real bootstrap, and all external mutations are mocked:

```fish
set -g REPO_ROOT $DOTFILES_TEST_ROOT
set -g PROFILE desktop
set -g DOTFILES_DRY_RUN 0
set -g installed micro cachyos-micro-settings alacritty firefox meld shelly
set -g calls
set -g blocked 0
set -g extra_preview 0
function log_info; end
function log_skip; end
function log_error; echo ERROR $argv; end
function read_list -a file
    string match -rv '^\s*(#|$)' <$file
end
function pkg_installed -a package
    contains -- $package $installed
end
function pacman
    if test $blocked -eq 1
        return 1
    end
    # -Rp --print-format %n, then package names
    printf '%s\n' $argv[4..]
    if test $extra_preview -eq 1
        echo protected-package
    end
    return 0
end
function run
    set -ga calls (string join ' ' -- $argv)
    if test $DOTFILES_DRY_RUN -eq 0
        set -g installed
    end
end
function check -a why
    if test "$argv[2]" != yes
        echo FAIL $why
        exit 1
    end
end
source $REPO_ROOT/scripts/bootstrap/phases/prune.fish; or exit 1
phase_prune; or exit 1
check 'exact removal, no recursive dependency removal' (test "$calls" = 'sudo pacman -R --noconfirm micro cachyos-micro-settings alacritty firefox meld shelly'; and echo yes)
set -g calls
phase_prune; or exit 1
check idempotent (test (count $calls) -eq 0; and echo yes)
set -g installed micro
set -g extra_preview 1
phase_prune >/dev/null
check 'unexpected package refuses the transaction' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
set -g extra_preview 0
set -g blocked 1
phase_prune >/dev/null
check 'dependency failure is fatal without removal' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
set -g blocked 0
set -g DOTFILES_DRY_RUN 1
phase_prune; or exit 1
check 'dry run leaves packages installed' (contains micro $installed; and echo yes)
set -g calls
set -g PROFILE wsl
phase_prune; or exit 1
check 'WSL never removes desktop packages' (test (count $calls) -eq 0; and echo yes)
echo DOTFILES_DESKTOP_PRUNE_OK
```

Run `DOTFILES_TEST_ROOT=$PWD fish --no-config tests/fish/test_desktop_prune.fish`. RED must be failure because `prune.fish` is absent; do not execute system pacman during this test. If another failure occurs, fix the test first.

### 3. GREEN: add explicit policy and safe pruning phase

Create `scripts/remove-desktop.txt` exactly:

```text
# Explicitly unwanted apps; keep distro/kernel-manager hard dependencies.
# No recursive dependency pruning and no deletion of user data.
micro
cachyos-micro-settings
alacritty
firefox
meld
shelly
```

Create `scripts/bootstrap/phases/prune.fish`:

```fish
function phase_prune
    test $PROFILE = desktop; or return 0
    log_info 'Phase: remove unused desktop apps'
    set -l remove
    for package in (read_list $REPO_ROOT/scripts/remove-desktop.txt)
        pkg_installed $package; and set -a remove $package
    end
    if test (count $remove) -eq 0
        log_skip 'unused desktop apps already absent'
        return 0
    end
    # A fresh distro dependency must stop removal, never remove its parent.
    set -l preview (pacman -Rp --print-format '%n' $remove)
    if test $status -ne 0
        log_error 'dependency preflight failed; no packages removed'
        return 1
    end
    if test "$(printf '%s\n' $preview | sort)" != "$(printf '%s\n' $remove | sort)"
        log_error 'removal preview differs from allowlist; no packages removed'
        return 1
    end
    run sudo pacman -R --noconfirm $remove
end
```

Use ordinary `-R`, not `-Rns`, so dependencies still needed elsewhere do not disappear (the earlier ueberzugpp/chafa incident demonstrated this). Do not delete `~/.mozilla`, Micro settings, Shelly settings or project history. Run the Task 2 test: expected sentinel `DOTFILES_DESKTOP_PRUNE_OK`, exit 0. The complete test already covers a preview that includes an unexpected package: it must fail without calling the removal command.

### 4. RED: assert bootstrap persistence and manifest consistency

Add to `tests/test_bootstrap.fish`:

```fish
function test_unused_apps_are_pruned_only_on_desktop
    set -l out (_boot --dry-run --profile desktop --only prune)
    assert_contains 'Phase: remove unused desktop apps' $out; or return 1
    _boot --dry-run --profile wsl --only prune >/dev/null
    assert_eq 2 $status
end

function test_meld_is_not_reinstalled
    if grep -Fxq meld $REPO_ROOT/scripts/packages-desktop.txt
        echo 'Meld would be installed again'
        return 1
    end
end
```

Use the existing repository test harness (`./tests/run_all.sh`), which isolates HOME/runtime and runs Fish tests. Expected RED: unknown phase / Meld still declared. Do not assert removal command text on the actual host, where candidate packages can legitimately be absent.

### 5. GREEN: wire bootstrap and docs

- `bootstrap.fish`: add `prune` to the phase source list, preserving all existing names/order.
- `scripts/bootstrap/profiles.fish`: insert `prune` **after `desktop`** in the desktop `PHASES` list, before `shell`; do not add it to WSL or `OPT_IN_PHASES`.
- `scripts/packages-desktop.txt`: remove the exact standalone `meld` line only. Keep `cachyos-hypr-noctalia`, all real hard dependencies, scheduler infrastructure, `chafa`, browser/terminal manifests. Update the terminal comment to say Kitty is retained because of the desktop package, not actively used.
- `tests/run_all.sh`: add `fish --no-config tests/fish/test_desktop_prune.fish | grep -q DOTFILES_DESKTOP_PRUNE_OK` beside existing Fish feature tests.
- `README.md` and `docs/FRESH-INSTALL-DESKTOP.md`: document `--only prune`, the six packages, retained dependency blockers, normal `-R`, preserved user data and stop-on-dependency-change behavior.

Run `./tests/run_all.sh`; expected exit 0, all new pruning tests pass. `fish -n scripts/bootstrap/phases/prune.fish` must exit 0. No exact total is promised: record actual totals.

**Green checkpoint A:** review only changed paths with the user; commit only if separately authorized. Do not stage unrelated existing untracked tests/files wholesale.

### 6. RED: enforce a shared persistence boundary

Create `tests/python/test_keymap_modules.py` initially with:

```python
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'apps/keymap-sheet'

class KeymapModules(unittest.TestCase):
    def test_shared_persistence_is_not_owned_by_settings(self):
        self.assertTrue((APP / 'storage.py').is_file())
        names = {n.name for n in ast.parse((APP / 'settings.py').read_text()).body
                 if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        self.assertTrue({'_read', '_replace', 'ValidationError', 'ConflictError', 'SaveError'}.isdisjoint(names))

    def test_mangohud_is_an_independent_protocol_module(self):
        self.assertTrue((APP / 'mangohud.py').is_file())
        tree = ast.parse((APP / 'mangohud.py').read_text())
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertFalse(any(isinstance(n, ast.ImportFrom) and n.module == 'settings' for n in imports))
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue({'load_mangohud', 'save_mangohud', 'capture_mangohud'} <= names)
```

Run `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_keymap_modules`: expected RED assertions because files do not exist. Existing behavioral tests remain the real safety net; these small ownership assertions prevent a move that leaves duplicate implementations or a circular settings dependency.

### 7. GREEN, slice 1: move shared persistence without changing behavior

Read all of `apps/keymap-sheet/settings.py` before editing. This is a mechanical move, **not a rewrite**:

1. Create `apps/keymap-sheet/storage.py` with `import os`, `import tempfile`, then copy the complete current definitions of `ValidationError`, `ConflictError`, `SaveError`, `_read`, `_replace` unchanged, including docstrings. These five definitions are the complete production code; use AST `lineno/end_lineno` or unique function/class boundaries, not stale line numbers.
2. Remove precisely those definitions from `settings.py`. Replace its now-unused `import tempfile` with:

```python
from storage import ValidationError, ConflictError, SaveError, _read, _replace
```

3. `settings.save()` still validates/serializes and calls `_replace`; do not move settings schema validation into storage. Preserve realpath-through-Stow, compare-before-write, fsync, file mode and temporary-file cleanup exactly.
4. `tests/python/test_keymap_sheet.py` loads modules by file path. Immediately after `APP_DIR` is declared, add `sys.path.insert(0, str(APP_DIR))` so sibling modules resolve in test imports as they do in the real launcher.

Run `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_keymap_sheet tests.python.test_keymap_modules.KeymapModules.test_shared_persistence_is_not_owned_by_settings`. Expected exit 0. Existing failed-write, symlink and concurrent-change tests must all remain present/passing. Do not use `python -m py_compile` without redirecting its cache: it writes inside Stow directories even with `-B`.

### 8. GREEN, slice 2: move MangoHud protocol and all its consumers together

Files: `apps/keymap-sheet/{settings,mangohud,app}.py`, `tests/python/test_keymap_sheet.py`.

1. Create `mangohud.py` with this header, then move the **entire current block** between the `# ── MangoHud:` and `# ── live apply:` section markers from `settings.py` into it, byte-for-byte:

```python
"""MangoHud config and sided X-key chords; pure logic, no GTK or settings schema."""
import re
from storage import ValidationError, _read, _replace

_GDK_MODIFIER = re.compile(r"(Control|Shift|Alt|Meta|Super|Hyper)_[LR]\Z|ISO_|Caps_Lock\Z|Num_Lock\Z")
```

This preserves Right Ctrl defaults, other-key parsing, Hyprland collisions and one-line config replacement. The small key-name regex deliberately remains local to both protocols: creating another helper module for one constant is worse than this duplication.

2. Add `import mangohud as mh` to `settings.py` and `app.py`. In both files, qualify every reference to the moved constants/functions with `mh.`. In `settings.py`, only the row-building section needs these references. In `app.py`, replace the corresponding `ks.` calls/constants with `mh.`; retain `ks.ValidationError/ConflictError/SaveError`, which refer to the exact same storage classes.
3. The complete moved symbol set is: `MANGOHUD_ACTION`, `MANGOHUD_DEFAULT`, `MANGOHUD_DESCRIPTION`, `MANGOHUD_BUILTIN_KEYS`, `MANGOHUD_MODIFIERS`, `MANGOHUD_KEYS`, `_MANGOHUD_GENERIC`, `_MANGOHUD_LINE`, `_generic`, `hyprland_chords`, `mangohud_other_keys`, `mangohud_problem`, `capture_mangohud`, `load_mangohud`, `save_mangohud`. Do not globally replace names in unrelated files or strings; use AST/name-aware or reviewed exact replacements.
4. In `tests/python/test_keymap_sheet.py`, load `mh = load_module('mangohud')` after `ks`/`build`, then replace `ks.<moved public symbol>` with `mh.<symbol>`. Do not replace generic `ks.rows`, `ks.validate`, `ks.DEFAULT_SETTINGS`, storage exceptions or WezTerm capture functions.
5. The `Boundaries` tests near the end of that file read only three source filenames. Expand their source inventory to include `storage.py` and `mangohud.py`; extend existing no-GTK/no-external-execution checks to both new pure modules. Do not loosen any assertion to make a failed refactor pass.
6. Update the stale introductory text in `settings.py` and `apps/keymap-sheet/README.md` to describe the two writable files and module ownership. No compatibility facade re-exporting every MangoHud symbol back from settings; both production and test callers migrate in this slice.

Run `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_keymap_sheet tests.python.test_keymap_modules`: expected exit 0. No new dependencies, classes, JSON schema changes, GTK layout changes or shortcut changes.

### 9. Verify real keymap application and full-gate checkpoint

From host repo:

```bash
/usr/bin/python3 -B apps/keymap-sheet/app.py --smoke
./tests/run_all.sh
git diff --check
```

Expected invariants: smoke emits `SMOKE OK`, shows `MangoHud Control_R+F11`, opens/closes both Change dialogs without saving; full gate exits 0. Use the existing guarded GTK smoke path, not a test that edits the real settings file, clipboard or running game.

The new Python modules are under `apps/`, not a Stow package: the launcher resolves the real repo path, so no new Stow package/link is required. Reopen the app for updated Python code. Preserve all existing button names, filled selected states, theme/opacity acknowledgement and launcher entry.

**Green checkpoint B:** review changes. If explicitly authorized, commit only these refactor paths after the full gate, otherwise leave uncommitted.

### 10. Confirm the line-count review instead of chasing a target

Create `docs/CONFIG-REVIEW.md` during implementation using the audit tables above, refreshed counts and one decision per path/group. Include the exact exclusion policy and reasons for retained >150-line files. Use this read-only command to refresh first-party/vendored inventory:

```bash
/usr/bin/python3 - <<'PY'
from pathlib import Path
for p in sorted(Path('.').rglob('*')):
    if not p.is_file() or p.is_symlink():
        continue
    if any(x in p.parts for x in ('.git', '.hermes', 'nvim', 'node_modules', 'ascii', 'wallpapers', 'tests')):
        continue
    try:
        n = len(p.read_text().splitlines())
    except (OSError, UnicodeError):
        continue
    if n > 150:
        print(f'{n:5} {p}')
PY
```

Expected output is a refreshed list, not a zero-row target. Inventory tests separately as recorded above; do not edit Neovim to reduce the list. Larger residual `settings.py` is acceptable after boundaries are cohesive. Do not minify JSON, collapse formatting or delete comments solely to reduce lines.

### 11. Dry-run the real host removal and hand off sudo

Only after both code checkpoints are green:

```bash
./bootstrap.fish --profile desktop --only prune --dry-run
pacman -Rp --print-format '%n' micro cachyos-micro-settings alacritty firefox meld shelly
```

Expected: phase preview lists only packages still installed; pacman dependency preview succeeds with the same set. Recheck exact app processes immediately before removal. Do not kill any app. If something is running, ask the user to close it first and preserve its profile/data.

The agent cannot enter sudo passwords. Give the user **one command** on the host, in `/mnt/FILES/Projects/dotfiles`:

```fish
./bootstrap.fish --profile desktop --only prune
```

This is the only live package-removal step. Do not mark it complete until the user ran it and readback proves the effect. It invokes normal pacman checks and can be rerun safely; bootstrap persistence means a future reinstall removes these optional distro extras again.

### 12. Readback and final acceptance

Run read-only checks from the host:

```bash
pacman -Q micro cachyos-micro-settings alacritty firefox meld shelly
pacman -Q cachyos-hypr-noctalia kitty swash gnome-text-editor cachyos-kernel-manager scx-manager scx-scheds scx-tools
systemctl is-active scx_loader
xdg-mime query default text/plain
xdg-mime query default x-scheme-handler/https
./tests/run_all.sh
git diff --check
git status --short
```

Expected invariants: the six requested removals are absent (the first pacman command intentionally exits nonzero); retained parent/dependency packages remain; scheduler activity and MIME handlers match baseline; all repo gates pass. Do not restart Noctalia just to refresh its launcher cache without the user's consent—desktop entries can be cached, and a normal new login is a separate visual confirmation.

Run the dry-run prune again: it must say `unused desktop apps already absent`. Do not count a “package manager command succeeded” as sufficient readback. Report exactly which apps were removed, which four remain and why; actual test counts; refactor files; no Neovim modifications; any manual actions outstanding. Never claim every named app was removed.

## Tests and validation rules

- Each new code behavior begins with a failing focused test, then minimal implementation, then the complete `./tests/run_all.sh` gate. Mechanical moves retain the behavioral suite rather than rewriting it to match implementation.
- All tests run with scratch HOME/XDG paths via the existing gate. New mock tests must not call real sudo, remove packages, write clipboard data, restart Steam or modify scheduler state.
- Validate Fish syntax and existing formatter conventions; preserve executable bits and Stow links. Tests must not create `__pycache__` in the repo.
- No new hard line-count lint rule. The review is about responsibility, duplication and maintainability, not arbitrary file size.
- Frequent **green review checkpoints**, not automatic commits. If the user separately authorizes commits, stage only reviewed paths/hunks after the full gate. Never stage all pre-existing tests or user edits as part of these changes.

## Risks, tradeoffs, open decisions

1. **Hard dependencies are real blockers:** Kitty/Swash/Text Editor cannot be physically removed without changing the desktop package contract; scx-manager cannot be removed without changing the kernel-manager contract. Keep them unless the user explicitly approves those larger migrations. Hiding launcher entries is not equivalent to uninstalling and is not done here.
2. **Usage is not provable from an empty grep alone:** preserve application data and recheck running processes, MIME handlers and Git configurations. Meld has historical use; current absence of configuration is provisional until the execution audit confirms it.
3. **Default text editing is intentionally retained:** choosing a new graphical editor or creating a Neovim launcher would be a new workflow decision and exceeds the requested Neovim exclusion.
4. **Pacman upgrades can introduce new reverse dependencies:** preflight must fail safely rather than use recursive removal or dependency bypasses. The approved allowlist is deliberately small.
5. **Bootstrap runner currently continues after a phase failure:** pruning preflight must be all-or-nothing and never modify packages when it fails; the overall run reports failure. Do not redesign the entire runner in this task.
6. **Refactoring creates module-resolution risks:** real launcher, tests using importlib and `python -I` are different paths. Only the keymap sheet gets sibling modules; Hermes' isolated launcher remains unchanged. Keep same exception identity across storage/settings/MangoHud.
7. **Upstream QML is not first-party cleanup:** preserving the vendor layout avoids taking ownership of a 1752-line annotation widget just to satisfy a cosmetic line target. Disabled Screen Toolkit removal is optional follow-up requiring approval.
8. **Live package removal needs sudo and user action:** final acceptance is incomplete until package readback succeeds. Backups of personal config are retained; reinstalling a removed package is the rollback, not deleting/replacing user profiles.
9. **Rollback:** for source changes restore only the implementer's saved before-images/hunks, never `git checkout` dirty files. For removal, reinstall just the removed packages with `sudo pacman -S --needed ...` if the user requests rollback; no recursive dependency cleanup means their supporting libraries remain available.
