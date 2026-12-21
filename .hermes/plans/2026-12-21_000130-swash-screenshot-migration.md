# Swash screenshot migration — implementation plan

> **Execution:** Planning only now. After approval, implement and test inline. No agent commits, pushes, branches, sudo, session logout/reboot, display-manager restart or real lock. The user performs host/VM privileged package removal. Preserve unrelated dirty files.

**Goal:** Replace Flameshot with Swash behind the existing screenshot keys (physical F12 on the Aula keyboard), reproduce compatible screenshot/annotation preferences, and make the migration reproducible through bootstrap.

**Architecture:** Swash is an image annotator, not a screenshot capture daemon: use the installed tools `grim` + `slurp` for Wayland capture, `wl-copy` for durable clipboard ownership and Swash for editing. One repo-owned launcher handles the four existing screenshot modes; a small first-run config migration preserves existing Swash preferences while mapping supported Flameshot defaults. Update package/config selection, verification, cleanup and documentation together; remove Flameshot only after replacement acceptance.

**Tech stack:** Hyprland Lua, Python standard library, GNU Stow, grim/slurp/wl-clipboard, Swash 1.5.1, existing fish bootstrap.

---

## Observed context (read-only, 2026-12-21 00:01 local)

- Repo `/mnt/FILES/Projects/dotfiles` has categorized packages. Dirty files at inspection: `apps/vivaldi/look-and-feel/look-and-feel.json` and untracked `.hermes/plans/2026-12-20_225624-interactive-resumable-bootstrap.md`. Do not overwrite, stage or revert them.
- Current screenshot block is `config/desktop/hypr/.config/hypr/hyprland.lua:438–443`:
  - `Print` → `flameshot gui --clipboard --path ~/Pictures/Screenshots`
  - `CTRL + Print` → same after `sleep 3`
  - `SHIFT + Print` → `flameshot full --clipboard --path ...`
  - `CTRL + SHIFT + Print` → `flameshot full --clipboard`, no saved file.
  - Existing bind options include `{ locked = true }`. Do not add new lock bypass behavior; any change to that option is a separate explicitly reviewed security decision.
- Existing documentation says physical F12 on the Aula F75 emits `Print`. Do not change to a literal `F12` keysym on assumption. Keep the four Print-based chords; verify live physical behavior before considering an additional alias.
- Repo-owned Flameshot config is only `config/apps/flameshot/.config/flameshot/flameshot.ini`:

```ini
[General]
contrastOpacity=188
drawColor=#ff0000
drawFontSize=5
drawThickness=1
startupLaunch=true
```

- `scripts/packages-desktop.txt` installs Flameshot; `scripts/bootstrap/profiles.fish` stows `apps/flameshot`; `verify.fish` requires `flameshot`; `desktop.fish` creates `~/Pictures/Screenshots`.
- Swash is installed as `swash 1.5.1-1`, required by `cachyos-hypr-noctalia`; it must remain. `pacman -Rp --print-format '%n' flameshot` succeeds and prints **only `flameshot`** on the host (no dependency blocker at inspection time). Repeat on the VM and immediately before removal; package relationships can change.
- No running Flameshot process was found in the host inspection. A prior guide claims an autostart daemon, but no current explicit Flameshot autostart was found in the inspected repo configs. Audit the real user/system launchers at execution; don't turn old docs into an invented live service.
- `grim 1.5.0`, `slurp 1.5.0`, `wl-clipboard 2.3.0` are installed on the host. Declare them explicitly in bootstrap because relying on transitive distro packages is not reproducible.
- Installed Swash help exposes only image path/stdin input, `--stdin`, `--name`, version/help. It does not expose a screenshot, delayed capture, auto-save export, or output-directory CLI.
- Installed `/usr/share/doc/swash/README.md` documents `grim -g "$(slurp)" - | swash --stdin --name "Screenshot.png"`. Prefer this supported capture pipeline concept over a fabricated `swash screenshot` command.
- Host Swash config exists at `~/.config/swash/settings.ini`; `[preferences]` includes `close_after_copy=true`, `close_after_save=true`, `auto_copy_latest_change=false`, `remember_tool_sizes=true`, opacity settings and normal Ctrl+C/Ctrl+S shortcuts. `[state]` has per-tool `tool_width_*`, `tool_color_*`, fill colors and `active_tool=arrow`. Preserve unrelated existing settings.
- Source read at the actual release tag confirms config format: <https://raw.githubusercontent.com/ItsLemmy/swash/v1.5.1/src/window.c>. It reads/writes `swash/settings.ini`, uses `[preferences]` for opacity/behavior and per-tool `[state]` keys. Upstream HEAD is not authoritative for this installed version.
- Existing keymap index parses literal Hyprland `hl.bind` rows. Keep rows explicit so screenshot shortcuts don't disappear from the keymap UI.

## User-facing result and honest compatibility limits

Keep these four actions:

- Physical **F12 / Print**: region select, capture, save original under `~/Pictures/Screenshots`, copy original to clipboard, open Swash for annotation.
- **Ctrl+F12 / Ctrl+Print**: wait 3 seconds, then region select and same actions.
- **Shift+F12 / Shift+Print**: capture all monitors, save and copy; no editor (matches old full-capture behavior).
- **Ctrl+Shift+F12 / Ctrl+Shift+Print**: capture all monitors, clipboard only; no saved file and no editor.

Swash supports live-copying annotation edits with `auto_copy_latest_change`; use it as the closest native equivalent to the existing clipboard-oriented workflow. **Swash has no supported automatic annotated-file export CLI.** The original capture can be saved automatically; annotated output is saved explicitly with Ctrl+S/native save. State this distinction in docs and the handoff. Do not claim a raw file is the edited screenshot, scrape Swash's private process state or invent a file-watch export workaround.

Preference mapping:
- `drawColor=#ff0000` → `tool_color_* = rgb(255,0,0)` for annotation drawing/text/numbering tools, not pan/crop/eraser and not semantic yellow highlighter or blur behavior.
- `drawThickness=1` → `tool_width_brush`, `arrow`, `line`, `rectangle`, `circle` = 1, **only after checking each tool accepts 1 in the installed release**.
- `drawFontSize=5` → no numeric equivalence assumed. Read installed release text-size units/range and determine a comparable native size visually in the VM; keep existing Swash text size until verified. Never map `5` blindly into an invalid/illegible width.
- `contrastOpacity=188` → selection-mask/contrast value in Flameshot, NOT proven equivalent to Swash window transparency. Preserve current Swash opacity; do not force 188/255 as a background opacity and change the user's appearance accidentally.
- `startupLaunch=true` → not needed: `wl-copy` owns clipboard while Swash is closed. No Swash daemon/autostart is introduced.
- Preserve existing Swash shortcuts, window appearance, close behavior and unrelated tool state. Explicitly migrate only supported values above; repeat bootstrap must preserve later user edits.

These are migration rules, not measured GUI equivalence. Task 8 provides visual approval before package removal.

---

## Files and boundaries

Create:
- `config/apps/swash/.local/bin/dotfiles-screenshot` — executable Python launcher (one cohesive file, no helper module).
- `apps/swash/configure.py` — first-run config merge, no GTK dependency or app launch.
- `tests/python/test_screenshot_launcher.py` — mocked capture/clipboard/editor tests.
- `tests/python/test_swash_configure.py` — isolated INI migration tests.

Modify:
- `config/desktop/hypr/.config/hypr/hyprland.lua`
- `scripts/packages-desktop.txt`, `scripts/remove-desktop.txt`
- `scripts/bootstrap/profiles.fish`
- `scripts/bootstrap/phases/desktop.fish`, `verify.fish`, `dotfiles.fish`
- `tests/test_bootstrap.fish`, relevant keymap parser fixture/expected output in `tests/python/test_keymap_sheet.py`
- `README.md`, `docs/FRESH-INSTALL-DESKTOP.md`, `docs/CONFIG-REVIEW.md`, `docs/hermes-workflow.md`, `apps/keymap-sheet/README.md`
- Commentary only in `apps/keymap-sheet/mangohud.py`, `config/gaming/mangohud/.config/MangoHud/MangoHud.conf` and test descriptions: Print is still reserved for screenshots, now Swash pipeline. Do not change Right Ctrl bindings or rejection rules.

Remove only after replacement is verified:
- `config/apps/flameshot/.config/flameshot/flameshot.ini` (preserve a local backup first).

Do not create a new module framework, global image daemon, portal bypass, browser/private screenshot archive, new keybind or screenshot shortcut editor.

## Verification conventions

- All source edits/tests happen on HOST in `/mnt/FILES/Projects/dotfiles`.
- Full gate: `./tests/run_all.sh` (isolated HOME). Never use bare `fish tests/run.fish` as substitute.
- Focused Python: `/usr/bin/python3 -B -m unittest discover -s tests/python -p 'test_screenshot_launcher.py'` and the equivalent config test.
- Never test actual capture/clipboard via SSH's wrong Wayland environment; launch through the VM's real session after locating its current runtime/session. Fake argv tests are not real Wayland acceptance.
- Commands labelled Expected are not run during planning.

---

## Task 1 — Pin actual hardware, Swash ranges and consumer contract (2–5 min each)

1. Read screenshot block, Flameshot INI and current Swash config again; package relationships and user edits may have changed. Capture current Hyprland screenshot binds via `hyprctl binds -j` using correct host instance discovery, without invoking them.
2. Verify the physical Aula F12 still emits Print using the existing device evidence or an explicitly user-operated input tester. Do not install a new global key logger. Keep Print mapping if unchanged.
3. Inspect v1.5.1 source width/font clamp functions and native save behavior. Record exact size bounds and units. If width 1 is unsupported, choose minimum supported width and label the deviation. Determine whether opening a named image gives Ctrl+S the intended default directory; verify in VM rather than assuming.
4. Read live user/system autostart entries, desktop session config and process list for Flameshot. Record named owned launchers, if any; never disable a service merely because old docs say it exists.

**Stop/go:** capture pipeline design is proven by installed README; visual settings with unknown units stay unchanged until observed. No host package removal at this task.

## Task 2 — RED tests for the screenshot launcher (2–5 min units)

**Create `tests/python/test_screenshot_launcher.py`.** Load the extensionless Python launcher with `importlib.machinery.SourceFileLoader`. Inject a fake runner/clock/environment; never execute real grim, slurp, wl-copy or Swash in unit tests.

Test cases, each with exact failure assertions:
1. Region mode calls slurp first, calls grim with `-g` and the returned geometry, copies `image/png`, and opens Swash with image input. Paths with spaces remain one argv element; no `shell=True`.
2. Cancelled/empty slurp returns success/no-op: no capture, editor, saved file or clipboard mutation.
3. `--delay 3` waits once BEFORE region selection/capture, not before saving an already-captured screen.
4. Full mode does not call slurp or Swash and creates one PNG in screenshot directory.
5. Clipboard-only full mode leaves screenshot directory unchanged and opens no editor.
6. Capture failure leaves prior clipboard and output folder untouched; no empty persisted screenshot/editor launch.
7. Clipboard failure returns nonzero and identifies the failed step; raw capture may remain saved in saved modes, never reported as fully successful.
8. No surviving temporary capture after failure/cancel; clipboard-only bytes do not become permanent files.
9. Two captures in same second use unique names; never overwrite existing screenshot.
10. HOME/XDG paths with spaces work; unset DISPLAY is irrelevant if Wayland environment is valid.
11. Unknown mode/delay exits 2; missing required executable reports its name before capture.
12. KeyboardInterrupt cleans temporary resources and doesn't mark a screenshot successful.

Run focused tests: expected RED because launcher does not exist. Confirm the failure isn't an import-fixture mistake. Implement stepwise in Task 3, rerunning the focused suite per behavior; full gate before a checkpoint.

## Task 3 — Implement one minimal launcher

Public CLI:

```text
dotfiles-screenshot region [--delay 0|3]
dotfiles-screenshot full
dotfiles-screenshot clipboard
```

Implementation contract (single executable, Python stdlib only):
- `main(argv=None)` uses argparse with these three modes and nonnegative integer delay; mode-specific dependency validation before work. Delay uses `time.sleep`; don't block shell state or spawn `sleep && ...` pipelines.
- `capture(mode, delay, *, run, now)` is the injectable boundary tested above. `run` defaults to `subprocess.run`, with byte capture and explicit argument arrays. Capture screenshot bytes via `grim ... -`, validate successful nonempty PNG, only then create permanent output/update clipboard.
- Region obtains geometry using `slurp` with `capture_output=True`; return 0 on user cancel without noisy failure. Other slurp errors must be distinguishable in logging where possible; don't blindly treat every missing-display error as user cancellation.
- Whole-desktop capture uses `grim -` (no `-o` filter); monitor-layout-specific output is verified in VM.
- Saved modes use `Path.home()/Pictures/Screenshots`, mkdir only when needed, exclusive file creation (`xb`) with timestamp including subsecond entropy. No `chmod` or permission changes to existing directory; new screenshots should be private (`0o600`) by default.
- `wl-copy --type image/png` receives bytes via stdin; **do not use `--foreground`** because a foreground owner would block the shortcut. Confirm clipboard persists after launcher/editor closes.
- Region editor should open the persisted raw image path, so Swash can suggest that screenshot's directory/name. Invoke `swash <path>`; `--stdin --name` is a supported alternative only if native save directory tests require it, not invented flags.
- In region mode, set `auto_copy_latest_change` via Task 5 config so edits can supersede raw clipboard bytes natively. No daemon emulation.
- Full and clipboard modes never launch annotation UI.
- Errors identify stage, return nonzero, do not swallow editor failures. Handle Ctrl+C gracefully.
- Executable mode 0755 and `#!/usr/bin/python3`; Stow launcher has no repository-root discovery needs because it is self-contained.

Keep main side effects behind `if __name__ == '__main__': raise SystemExit(main())`. No automatic capture at import time.

Run focused launcher tests then full gate; expected GREEN. The gate must not require a live compositor.

## Task 4 — Preserve four chords while changing the backend (2–5 min)

Write regression first in `tests/test_bootstrap.fish` or a matching Python source-contract test: assert exact four original Print chords and commands use `dotfiles-screenshot`; assert no literal `F12` replacement and no Flameshot command remains in live Hyprland config.

Replace screenshot block with:

```lua
-- ── Screenshots (Swash + grim; Aula F12 emits Print) ────────────────────────────
local screenshot = os.getenv('HOME') .. '/.local/bin/dotfiles-screenshot'
hl.bind('Print',                hl.dsp.exec_cmd(screenshot .. ' region'),           { locked = true })
hl.bind('CTRL + Print',         hl.dsp.exec_cmd(screenshot .. ' region --delay 3'), { locked = true })
hl.bind('SHIFT + Print',        hl.dsp.exec_cmd(screenshot .. ' full'),             { locked = true })
hl.bind('CTRL + SHIFT + Print', hl.dsp.exec_cmd(screenshot .. ' clipboard'),        { locked = true })
```

Use the repo's Lua formatting rules. Preserve literal bind declarations for the keymap index. Update sample Flameshot command strings in parser fixtures only where they mirror this actual production sample; don't remove generic F12 parser coverage or unrelated expected keys.

Run full gate. Verify keymap output still contains all four screenshot rows and no shortcut count loss caused by parsing; compare counts programmatically, not by looking only for valid JSON.

Existing `{ locked = true }` is preserved for scope compatibility, not an assertion it is desirable. Do not invoke screenshot while truly locked; retain locker security behavior and review separately if it can expose locked content.

## Task 5 — First-run Swash preference migration with no overwrite loop

**Create `tests/python/test_swash_configure.py` then `apps/swash/configure.py`.**

Public invocation:

```sh
/usr/bin/python3 -B apps/swash/configure.py
```

- Resolve actual `${XDG_CONFIG_HOME:-$HOME/.config}/swash/settings.ini` and `${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles/swash-migration.json`.
- Use `configparser.ConfigParser(interpolation=None)` with case preserved and deterministic INI serialization. Work on a copy and replace atomically in the same directory; preserve original mode where applicable. No write while Swash is running: return a clear deferred status that desktop bootstrap can report without silently marking success. User closes it; repeat phase resumes migration.
- Read defaults from this documented map, not the live Flameshot file (that file will be removed from source). Migration version 1 writes only approved behavior/color/width changes, preserving all unrelated existing keys.
- Set `[preferences] auto_copy_latest_change=true`, preserve current close-after-copy/save and window/floating opacity/shortcuts. For missing config, use Swash defaults for keys not explicitly migrated—do not copy the whole host state dump.
- Set per-tool red only for brush, arrow, rectangle, circle, line, text, numbering. Thickness only tools whose installed supported bounds were verified in Task 1. Keep text size until equivalent visual size is approved; add chosen mapping to tests/documentation before applying it.
- Backup existing INI once, privately, before first write; never overwrite the backup. Preserve color/width values from user's older Swash config in that backup so migration is reversible.
- Version marker records only schema/migration version, not private content. On repeated successful calls with version 1, retain user's later edits. `--force` is an explicit migration reset/apply option, not default behavior.
- Configuration is a real file, NOT a Stow symlink: Swash saves settings/state and may replace the file. `config/apps/swash/` contains only launcher. Do not keep a repo-owned settings symlink that app atomic writes would break.

Tests: missing config, existing prefs preserved, valid color/width mapping, contrast opacity not misapplied, text size retained, repeated call preserves new edits, running Swash defers, malformed INI fails without marker/write, backup never overwritten, atomic failure preserves previous INI, custom XDG paths work.

For every unit: RED test, minimal implementation, focused GREEN; full gate before the next checkpoint. No GUI launch from tests.

## Task 6 — Bootstrap selection, verify and cleanup integration

**Tests first in `tests/test_bootstrap.fish`:**
- desktop declares `swash grim slurp wl-clipboard`, no Flameshot install row;
- desktop stows `apps/swash`, not `apps/flameshot`; WSL stows neither;
- desktop verifies `swash grim slurp wl-copy` and runs migration;
- removal allowlist includes `flameshot` but not `swash`;
- re-running cleanup when Flameshot absent is a no-op;
- dependency-blocked removal still fails before sudo.

**Changes:**
1. `scripts/packages-desktop.txt`: replace `flameshot` row with explicit `swash`, `grim`, `slurp`, `wl-clipboard`. Swash stays a normal pacman dependency already provided by CachyOS; do not add an unnecessary AUR install path.
2. `scripts/bootstrap/profiles.fish`: `apps/flameshot` → `apps/swash` for desktop; comment and skip message likewise. Keep WSL excluded.
3. `scripts/bootstrap/phases/verify.fish`: screenshot command set becomes `swash grim slurp wl-copy`, and verify launcher link. If the interactive-selection plan has been implemented first, attach requirements only to the selected screenshot feature and update that catalog's ownership too. Never reintroduce unconditional requirements after optional selection exists.
4. `scripts/bootstrap/phases/desktop.fish`: update screenshot-directory comment, invoke the migration after packages/stow and before verification; propagate failure/deferred checkpoint honestly. Do not keep mutating config while app is open.
5. `scripts/remove-desktop.txt`: add `flameshot`. Keep the existing exact-set `pacman -Rp` safety; no recursive dependency cleanup, `-Rdd`, or Swash removal.
6. Existing general cleanup runs only after replacement is available. On upgrades, verify `swash/grim/slurp/wl-copy` plus executable launcher before permitting the Flameshot prune item; source tests must cover replacement-missing → retain old app/report blocker. Fresh-install absence is a no-op.

Run full gate GREEN. If the separate interactive bootstrap is still only a plan (currently it is), do not build that entire architecture here; document later ownership integration and use existing phase contracts.

## Task 7 — Documentation and obsolete config removal (after replacement acceptance)

Update exact files listed above:
- README category tree/app list/WSL exclusions: `swash` in `config/apps`, no Flameshot install/stow package.
- README screenshots: four unchanged chords, physical F12/Print explanation, region opens Swash, original vs annotated-save distinction, Ctrl+C/Ctrl+S/native automatic clipboard behavior.
- `docs/hermes-workflow.md`: remove daemon claim; `wl-copy` owns capture clipboard, Swash can update it while editing; Alt+V and `/paste` stay unchanged.
- `docs/CONFIG-REVIEW.md`, fresh-install guide: Swash is the screenshot editor, Flameshot is in safe removal allowlist.
- MangoHud comments/descriptions: Print still belongs to screenshot pipeline; Right Ctrl bindings unchanged.
- Current active code/docs must have no Flameshot execution/config requirement. Historical `.hermes/plans/` and old HANDOFF documents may mention it; annotate history if needed, don't rewrite old evidence just for zero grep output.

Before deleting the old package file, preserve local INI in a named timestamped file outside repo. Remove only the host home symlink that still resolves exactly to the retired package file; never remove a user's replacement real file. Then delete the repo INI/package directory if empty. Do not use `git rm` as the agent (stages changes); use an ordinary file edit/delete and let the user stage.

Run full gate, `git diff --check`, real Stow dry-run. Assert all remaining selected packages fully stowed. Preserve unrelated generated/dangling files outside this change.

## Task 8 — VM-first real acceptance (2–5 min per action)

No HOST package removal yet. Transfer exact reviewed changes into the guest repo without replacing the preserved backup checkout or losing guest-only settings.

1. User closes Swash in VM if running; run affected bootstrap phases inside VM, entering sudo locally. Confirm source copy and migration marker, four Hyprland binds and required executables.
2. Reload guest Hyprland with its actual instance. Expected `hyprctl configerrors` empty and exact four Print bindings via `hyprctl binds -j`.
3. **User triggers VM Print/F12**. Select a nonprivate region; capture a VM screenshot for agent visual inspection. Require Swash editor opens with captured content, not blank canvas.
4. Draw an arrow/text; check red/thickness, font readability, shortcuts and preserved appearance. User approval is required for approximate font mapping. Compare against old values honestly; contrast mask is not window opacity.
5. Paste into a VM-local image-capable app or validate clipboard MIME and byte dimensions. Verify raw clipboard first, annotated clipboard after edit, and clipboard survives closing Swash. Do not paste private screenshots into chat/repo.
6. Ctrl+Print waits 3s; Escape cancellation produces no screenshot/clipboard change. Shift+Print saves + copies all-monitor capture without editor; Ctrl+Shift+Print copies only, no file created.
7. Native Ctrl+S saves edited output under expected directory/name. If Swash instead defaults elsewhere, report and fix using supported input-path/name behavior; no claim of automatic annotated saving.
8. User VM normal removal of Flameshot only after successful dependency preview and replacement acceptance; then verify package absent and repeat screenshot tests.
9. Run `--only verify`, second bootstrap affected phases and full source gate; migration does not reset edits, Flameshot stays absent, clipboard still works.

## Task 9 — Apply on HOST and remove Flameshot safely

After VM acceptance, on HOST:
1. Back up existing configs outside repo; close Swash explicitly before migration. Stop only an actually identified Flameshot process/autostart, and only after replacement is operational. No kill-all of unrelated screenshot tools.
2. Stow `config/apps/swash` launcher via categorized bootstrap, run config migration, reload Hyprland and read back binds/errors. User tests physical F12 before uninstall.
3. Read-only preview: `pacman -Rp --print-format '%n' flameshot`. Require exactly `flameshot`, no broken dependency. Current planning-time preview passed, but repeat it now.
4. **User, HOST**, executes only after replacement test succeeds:

```sh
sudo pacman -R flameshot
```

No `-Rns`, no package-manager dependency bypass, no deletion of screenshots or app profiles. The same removal is persisted in bootstrap's allowlist for future installs/upgrades.

5. Agent checks `pacman -Q flameshot` is absent, Swash/capture dependencies remain, live shortcut executes replacement, no stale owned autostart launches Flameshot, full gate passes and live bootstrap verify passes.

**Commit checkpoint:** user-owned only after source gate AND VM/host acceptance. Give exact changed/new/deleted paths from current status; preserve Vivaldi dirty export and other plans. Suggest `Use Swash for screenshots and retire Flameshot`, no staging/commit/push performed automatically.

## Tests / measurable acceptance

Commands (planned, not run here):

```sh
cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -B -m unittest discover -s tests/python -p 'test_screenshot_launcher.py'
```

Expected focused suite GREEN with no compositor/package changes.

```sh
cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -B -m unittest discover -s tests/python -p 'test_swash_configure.py'
```

Expected migration suite GREEN, all writes inside temporary fixture directories.

```sh
cd /mnt/FILES/Projects/dotfiles && ./tests/run_all.sh
```

Expected full exit 0, actual counts recorded rather than guessed.

```sh
pacman -Rp --print-format '%n' flameshot
```

Expected only Flameshot; stop if dependency error or additional packages.

Acceptance requires real GUI/copy/save tests, not just argv mocks: four original screenshot chords preserved; physical F12 still works; cancellation harmless; full/clipboard-only modes retain semantics; annotated clipboard survives editor close; config migration preserves unrelated settings and later edits; bootstrap no longer installs/configures Flameshot and removes it safely only when replacement is ready.

## Risks and deviations to disclose

- Swash is not a capture daemon. Installing it and binding bare `swash` opens an editor, not a screenshot. grim/slurp pipeline is essential.
- Raw auto-save vs annotated native save is a known functional distinction. This plan does not promise unsupported automatic annotated export. User can request a separately scoped upstream feature later.
- Flameshot contrast/font units are not proven equivalent; retain appearance where mapping is unsafe and document unsupported controls. Width/color compatibility must be verified against installed version and visually.
- GTK4/Wayland clipboard ownership can differ across applications. Clipboard MIME/bytes/persistence are mandatory real tests, not success inferred from subprocess exit.
- Flatpak portals, multi-monitor scale and virtualization affect output dimensions; validate both region and full-monitor modes in guest/host.
- Existing screenshot binds are marked `locked`; preserving them is not new permission to test captures on a real locked screen. Do not weaken/change the locker as part of an editor migration.
- Separate interactive-bootstrap plan must be updated during its implementation to use Swash ownership and no Flameshot item; do not run incompatible stale instructions blindly.
