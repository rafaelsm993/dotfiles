# Dotfiles structure and daily-workflow overhaul — implementation plan

> **Execution:** Planning only. No implementation, tests, installs, restarts, commits, or branches were performed for this plan. Execute in the foreground after approval. Never commit or create a branch without separate explicit permission; the user normally commits. Each checkpoint below is a suggested user-owned commit boundary, not permission to commit.

**Goal:** Simplify and modularize the existing CachyOS/WSL dotfiles while preserving daily keybindings and workflows, using Noctalia automatically with Tokyo Night everywhere when the shell is absent, and improving classic Hermes, Yazi, clipboard, screenshots, Salesforce diffing, and a searchable offline settings app.

**Architecture:** Keep GNU Stow, Fish, WezTerm, Herdr, lazy.nvim, Blink, and Yazi; borrow craftzdog's small configuration entrypoints and feature-oriented modules, not his platform, theme, package manager, shortcuts, or Oil. Split bootstrap into sourced Fish modules with the existing phase names and command-line interface; use encapsulated Lua modules and a stateful Salesforce `DiffSession` object only where lifecycle management justifies an object. Establish behavior snapshots and regression tests before removing anything; resolve Hermes's classic live-theme extension boundary before promising automatic in-session refresh.

**Tech stack:** Arch/CachyOS, Fish, POSIX bootstrap shim, GNU Stow, Python standard library for local integrations/tests, Lua/Neovim, Hyprland/Noctalia, WezTerm, Herdr, Salesforce CLI.

## Review · current → planned

| ID | Question | Today | Decision |
|---|---|---|---|
| A1 | What happens at login? | Terminal sync needs a toggle; an old export can remain. | Follow a live Noctalia shell automatically. Otherwise use Tokyo Night across the managed stack, even with a stale export. |
| A2 | How long does Ctrl+Shift+P last? | Runtime switch. | Until logout. It never rewrites the saved startup choice. |
| A3 | Who supplies inline suggestions? | Blink + Copilot. | Investigate Hermes as the replacement. Keep Copilot until a tested replacement is approved. |
| A4 | Which diff viewer? | Salesforce vimdiff; Git Diffview. | Use CodeDiff for both after Git history and shortcut parity. Never retrieve over local files. |
| A5 | Where do shortcuts live? | Scattered across configs. | A searchable offline sheet with a game-style settings menu, accessible from the launcher. |
| A6 | What can I edit? | Config files. | Theme, transparency and shortcuts with conflict checks. Apply immediately and save to reviewable repo files; never auto-commit. |
| A7 | Keep Dadbod? | SQL browser on `Space d b`, loaded on demand. | **Assumed:** keep lazy. Usage uncertain; removal not authorized. |

**Technical questions still to prove:** Can the installed classic Hermes repaint without losing a draft (E1)? Can Hermes serve genuine cancellable inline completions (E7)? Which apps can safely reload each binding without restart (G5)? Test these before promising support. No switch to Ink, replacement of Copilot or destructive plugin cleanup is implied.

## 1. Decisions and scope

1. Preserve Fish + Oh My Posh, WezTerm + Herdr, Hyprland + Noctalia, and the existing visual identity. Do not switch to Ghostty, Zsh, tmux, chezmoi, LazyVim, Solarized, Oil, or a new completion engine.
2. **New requested behavior:** Noctalia is the desktop default, not an opt-in per terminal/session. Keep `Ctrl+Shift+P` as the reversible override between automatic Noctalia following and Tokyo Night. Keep `<leader>un` as the local Neovim override and `<leader>uT` as independent editor transparency. Keep `Ctrl+Shift+O` and `Ctrl+Shift+PageUp/PageDown` unchanged.
3. Keep classic Hermes as default with Vim editing enabled; modern `--tui` stays explicit opt-in. Do not work around `permission_denied` by weakening permissions, turning on yolo, or changing session ownership.
4. Preserve Yazi and its current Neovim and Herdr shortcuts. No Oil or parallel file explorer. Keep Telescope; no picker/statusline migration merely because a reference uses something else.
5. Keep Blink and its mappings. Investigate replacing the Copilot source with Hermes for inline suggestions (E7), separately from clipboard handoff. No silent provider change.

6. Keep all explicit Salesforce deploy/retrieve/test actions and their shortcuts. Do not deploy to an org as part of this refactor or its acceptance tests. The requested diff operation is read-only with respect to both org and local source files.
7. Keep desktop and WSL profiles separate. Noctalia-dependent automation is desktop-only; WSL uses Tokyo Night without Noctalia and no new mandatory Linux desktop services.
8. Preserve project-owned formatters and language settings. Do not run package installation in arbitrary projects or remove existing Mason packages automatically.
9. “Unused” means proven unreachable, duplicate behavior with an approved replacement, or user-approved optional feature removal. It does **not** mean absent from this conversation or not loaded at startup. No usage telemetry/history mining is required.
10. Preserve FILES layout, project repositories, game saves, backups, auth, Hermes session stores, and private data. Do not reformat/move the drive, migrate Hermes homes, or modify Salesforce project code.

## 2. Read-only findings and evidence

Inspection time: 2026-12-16, approximately 16:11–16:20 local time. Starting repo: `/mnt/FILES/Projects/dotfiles`, branch `main`, HEAD `1380983`. Re-measure before execution.

### Existing work is uncommitted — preserve it

The current worktree already includes changes to `README.md`, `bootstrap.fish`, `docs/FRESH-INSTALL-DESKTOP.md`, Fish universal variables, Herdr config, Hyprtoolkit, Noctalia settings/state, Neovim init/bufferline/legacy Matugen, app manifests, tests, and WezTerm. `wezterm/.config/wezterm/sync-hermes-skin.py` is **untracked**. These are the starting implementation, not disposable experiments. Never use `git reset`, `git clean`, `git checkout --`, or broad restores to prepare the refactor. Never stage everything blindly.

### Already implemented: preserve and test, do not rebuild

- `nvim/.config/nvim/init.lua:113–117` already schedules `vim.o.clipboard = 'unnamedplus'`.
- Neovim already has palette polling, contrast-aware comment/gutter colors, cursor-line tint, transparent/opaque modes, bufferline propagation, Svelte tools, tag closing, multicursor, Telescope, Blink, and project-local Prettier.
- `herdr/.config/herdr/config.toml` already uses `theme.name = "terminal"` and `panel_bg = "reset"`.
- WezTerm already has opacity controls, clipboard selection bindings, Noctalia palette mapping, and a Hermes skin-file sync helper.
- Noctalia `settings.toml` enables the built-in Hyprland export; generated Neovim and WezTerm template writers must stay disabled.
- `bootstrap.fish` already has profile-specific phases, dry-run, only/skip/with, retry helpers, Stow conflict backups, FILES integration, private projects, optional Hermes restore, and classic-CLI provisioning.
- Current successful suite evidence in session: 27 Fish tests. **Not rerun during this plan.** Earlier tests used a private-GitHub-auth stub; this is not proof of a private clone or a full fresh VM install.

### Concrete structural problems

- `bootstrap.fish` combines argument parsing, profiles, all phase bodies, services, and orchestration. Phase names are public CLI surface; preserve them.
- `nvim/.config/nvim/init.lua` has a large Kickstart tutorial preamble and mixed options, theme logic, keymaps, LSP, formatting, completion, parsers, and plugin specs.
- `lua/custom/plugins/salesforce_sf.lua` is a 627-line plugin specification containing subprocess/auth/UI/diff business logic.
- Its `_do_diff()` currently backs up a live source file, retrieves over it, copies the org version, and restores the source. The `set -e` pipeline can exit before restoration. It uses a shared `.sf_diff_tmp` location and broad cleanup. **Replace this unsafe mechanism before merely swapping vimdiff's renderer.**
- `stylua` incorrectly appears in the LSP `servers` table. It is a formatter, not an LSP. Apex uses a separate Mason/JAR path and needs an integration test of the final merged installer options.
- Treesitter parser configuration contains tutorial/default languages and automatic-install behavior; prune only against the language inventory, not guesswork.
- Both `lua/kickstart/plugins/indent_line.lua` and `lua/custom/plugins/indent.lua` participate in indentation configuration. Consolidate their configuration while preserving the current static/scope behavior.
- `lua/matugen.lua` and `lua/plugins/base16.lua` are tracked legacy Noctalia artifacts; the current init intentionally does not load them. Unimported debug/lint/neo-tree examples also remain.
- Root files `=0.3.3`, `=1.17`, `=2`, `=20181109-3`, `=2.27`, `=2.28`, `=2.3.1`, `=4.10`, and `6.1` are tracked accidental shell-redirection artifacts. Verify their contents and references before deleting exactly these paths.
- No tracked Yazi configuration package was found. Noctalia's Yazi community template is enabled. Determine its actual generated paths before creating a conflicting theme writer.
- No keymap-sheet application or launcher was found in tracked dotfiles, scanned project filenames, or the user's `.local/share/applications/*.desktop`. Do not claim an existing app has been found or delete/rewrite a presumed one.

### Measured project language evidence

A read-only traversal excluded `.git`, dependencies, build outputs, hidden directories, and caches. It is evidence of source extensions, **not** proof of daily use or a complete language census.

- `tramontina-sf`: JS, Apex classes/triggers, HTML, CSS; `sfdx-project.json`, `package.json`.
- `tauri-app`: TypeScript, Svelte, Rust, small JS/HTML/CSS presence; `package.json`, `src-tauri/Cargo.toml`.
- `tramontina-cgapp`: JS source present; do not recurse again into generated/vendor output blindly.
- `obisidian-journal`: Python scripts present. Retain Python tooling unless the user says these are not edited.
- `apis-collection`: no surveyed programming-language files; preserve Bruno data and secrets policy.
- Dotfiles Lua lives under hidden `.config`, which that traversal excluded; it is independently confirmed by tracked files. Fish/shell are also required for maintaining this repository.
- `/mnt/FILES/Studies/svelt/lab/package.json` exists; Svelte support is explicitly used in this session and must remain.

**Initial tool allowlist:** Lua, Fish/shell, JS/TS, HTML/CSS/JSON, Svelte, Apex/XML, Rust, and Python. XML/JSON are configuration/metadata evidence, not grounds to install unrelated enterprise tooling. SQL/Dadbod is retained lazy until its usage is clarified; don't remove it solely because it is absent from the scan.

### Reference comparison

Priority reference: https://github.com/craftzdog/dotfiles (`master`). Its inspected `dot_config/nvim/init.lua` is a small loader with options/keymaps/autocmds/commands/plugins modules. Its plugin list uses `vim.pack`, Blink, CodeDiff, Oil, and a different theme. Adopt organization, not those incompatible choices. His `plugins/codediff.lua` URL returned 404; don't cite that nonexistent file as an implementation.

Secondary reference: https://github.com/CodeOpsHQ/dotfiles (`main`). The inspected bootstrap supports Fedora/Ubuntu and Zsh. Borrow clear phases, backups and repeatability; don't import distro assumptions, destructive relinking, or shell replacements.

CodeDiff reference: https://github.com/esmuellert/codediff.nvim. It documents `CodeDiff file <left> <right>`, auto-downloaded native library, supported `setup/next_hunk/prev_hunk/next_file/prev_file`, and `CodeDiffOpen/CodeDiffClose` User events. `codediff.core` / `codediff.ui` are internal. Pin the tested revision; don't copy undocumented internal calls.

Hermes references:
- https://hermes-agent.nousresearch.com/docs/user-guide/cli
- https://hermes-agent.nousresearch.com/docs/developer-guide/extending-the-cli
- https://hermes-agent.nousresearch.com/docs/developer-guide/plugins

**Version boundary:** current online docs describe newer classic-CLI gateway behavior than some of the locally inspected source. Resolve the real runtime with `hermes --version` and `hermes --print-runtime-command` during implementation. Do not design against whichever checkout happens to be in a known path.

## 3. Target layout

Keep the top-level Stow package convention; don't move every application under a new `config/` directory and break existing links.

```text
bootstrap.sh                            # same POSIX prerequisite shim
bootstrap.fish                          # thin composition root
scripts/
  lib.fish                              # shared bootstrap helpers, stable sourcing API
  bootstrap/
    cli.fish                            # parse/filter/usage/preflight functions
    profiles.fish                       # STOW_PACKAGES, PHASES, OPT_IN_PHASES
    run.fish                            # run phases, collect failures, manual next steps
    phases/
      packages.fish                     # phase_packages, phase_aur
      storage.fish                      # drive_mount, apps_root, phase_appsdrive
      applications.fish                 # phase_flatpak, phase_appimage
      dotfiles.fish                     # phase_stow, phase_wslconf
      runtimes.fish                     # phase_mise, phase_npm, phase_rust
      salesforce.fish                   # sf_plugin_install, phase_sfplugins
      desktop.fish                      # phase_services, phase_desktop
      shell.fish                        # phase_omp, phase_herdr, phase_shell, phase_git
      projects.fish                     # phase_projects
      hermes.fish                       # configure_hermes_cli, phase_hermes
      verify.fish                       # phase_verify
  packages*.txt                         # preserve current manifest paths
  projects.txt                          # same opt-in repo manifest
nvim/.config/nvim/
  init.lua                              # leader + small explicit loader
  lazy-lock.json                        # track resolved plugins after audit
  lua/custom/
    config/{options,keymaps,autocmds,lazy}.lua
    theme/{init,palette,contrast}.lua
    lsp/{init,tools}.lua
    salesforce/{init,cli,orgs,diff_session}.lua
    agent_context.lua                   # only if a proven context-handoff gap exists
    plugins/                            # specs only; existing names retained where useful
      {completion,formatting,lsp,treesitter,ui,telescope,codediff}.lua
      {yazi,salesforce,salesforce_sf,multicursor,autotag,...}.lua
wezterm/.config/wezterm/
  wezterm.lua                           # compose options, keys and events
  dotfiles/{theme,opacity}.lua           # real responsibilities, not one function per file
  sync-hermes-skin.py                    # active-profile skin producer; retain public path
integrations/
  hermes/                               # version-tested classic-client adapter, if needed
    README.md
    adapter.py
    tests/test_adapter.py
  theme/                                # shared protocol specification + fixtures
    README.md
    fixtures/{dark,light,low-contrast}.json
apps/keymap-sheet/
  README.md
  app.py                                # local window and scoped settings bridge
  build.py                              # offline shortcut index
  index.template.html                   # local assets only
  settings.py                           # validation, atomic persistence and reload
  settings.json                         # reviewed repo preferences, not runtime state
keymap-sheet/
  .local/bin/dotfiles-keymaps
  .local/share/applications/dotfiles-keymaps.desktop
  .local/share/icons/hicolor/scalable/apps/dotfiles-keymaps.svg
# Yazi: one owner of the active flavor selector; see D5.

tests/
  run.fish                              # existing runner, keep compatibility
  test_*.fish                           # preserve existing tests
  run_all.sh                            # consolidated required gate
  python/test_*.py                       # stdlib unittest; no pytest dependency
  nvim/{run.lua,test_*.lua}              # headless behavioral tests
  wezterm/{run.lua,test_*.lua}           # real WezTerm Lua API harness
  fixtures/                             # fake CLI fixtures, no real credentials
```

No `BaseInstaller`, service locator, abstract factory, plugin framework, class hierarchy, or second bootstrap engine. Encapsulation and composition are the useful OOP principles here. A Salesforce diff instance legitimately owns a workspace, cancellation handle, result buffers and cleanup; stateless color math and manifest readers do not need classes.

## 4. Execution conventions and validation policy

All commands run on the **host** from `/mnt/FILES/Projects/dotfiles` unless explicitly marked VM. Do not run the full bootstrap on the host as a test. Tests must set their own HOME/XDG/runtime paths, use `$TMPDIR`, disable bytecode if needed, and restore environment after each subprocess. Secrets never enter snapshots, logs, fixtures or the keymap app.

Each numbered item below is intended as one 2–5 minute action. Features require several such actions; do not combine an entire section into one unreviewable edit.

For every behavioral change: RED (test against the current behavior), minimal implementation, GREEN (focused test), then full gate. A mechanical move instead uses a before/after equivalence test; do not manufacture a RED by merely requiring a proposed filename.

**Expected results below are acceptance criteria, not outputs observed in this planning turn.** No proposed test runners or source snippets were executed. Do not report a planned gate as passed. Capture actual counts at execution time rather than inventing counts.

Once introduced, the full gate is:

```sh
./tests/run_all.sh
```

It must fail on any subcommand failure and run, in order:

```sh
fish -n bootstrap.fish
fish tests/run.fish
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/python -p 'test_*.py'
nvim --headless -i NONE -u tests/nvim/run.lua
wezterm --config-file tests/wezterm/run.lua show-keys
herdr config check
git diff --check
```

The runners are new files to create, not existing commands that currently work. `run_all.sh` must set up isolated homes and known plugin data from fixture/bootstrap setup; the bare commands above describe its constituent tools, not permission to run against the user's mutable profile. Ensure assertions in WezTerm's harness produce a nonzero exit or an explicit success sentinel checked by the shell: `show-keys` alone can swallow Lua configuration errors.

Use `fish_indent --check` and StyLua on newly authored modules; do not reformat unrelated old files. Use `desktop-file-validate` on the new launcher. Validate Python via AST compilation in memory or the unittest runner; don't leave `__pycache__` under Stow packages.

Private project auth tests must use a PATH shim that succeeds **only** for `gh auth token`, not a pretend live token. Run real private clone acceptance only after user login, in a disposable VM checkout.

## 5. Phase A — preserve current behavior and create the safety net

### A1. Save a recoverable working-tree baseline

Read `git status --short`, `git diff --stat`, and `git ls-files --others --exclude-standard`. After execution approval, create an archive under `$TMPDIR/dotfiles-overhaul-<timestamp>/` containing the changed tracked files, untracked integration helper, and link metadata. Save a patch too. Exclude credentials, backups, generated app caches, and Hermes homes. Document the archive path in `docs/refactor-baseline.md`. Do not copy the whole Hermes data directory.

Verification: `git diff --check`; inspect archive inventory and prove it includes the untracked skin helper. Restore a sample copy into scratch, never over the repo. Expected: byte-identical restored copy; no source file changed by baseline capture.

### A2. Capture the public shortcut contract

Create `tests/fixtures/keymaps-baseline.json` from runtime Neovim maps (global and Salesforce buffer-local), WezTerm key/mouse actions, Herdr config, Fish bindings and Hyprland bindings. Include mode, key, description/action, scope, and owning file. The reader script belongs at `tests/python/capture_keymaps.py`; normalize volatile Lua callback addresses to descriptions and behavior identifiers, not raw memory addresses. Open scratch SFDX and Svelte fixture buffers to trigger lazy/buffer-local mappings before capturing.

Must include `Space` leaders; Yazi `<leader>-`, `<leader>cw`, `<C-Up>`; Salesforce `<leader>F*`; completion Tab/Shift-Tab/Enter/C-n/p; multicursor normal/visual C-n; Herdr Ctrl+Space chords; opacity and palette controls; Print variants. Do not assert that completion Ctrl+Space reaches Neovim through Herdr if the multiplexer owns it; record the current conflict and preserve the alternative completion keys.

### A3. Promote existing scratch tests into the repo

Create `tests/nvim/test_theme.lua`, `test_clipboard.lua`, `test_keymaps.lua`, `test_multicursor.lua` and `tests/wezterm/test_theme.lua`, `test_opacity.lua`, `test_clipboard.lua`. Recover the real regression scripts from this session where available; do not rely on cache files remaining forever. The runner must `cquit` on assertions and print one success sentinel only after all cases finish. Test timers with `vim.wait`, not synchronous feedkeys that skip plugin event processing.

Exact headless entrypoint for the new runner:

```lua
-- tests/nvim/run.lua
local root = assert(vim.env.DOTFILES_TEST_ROOT, 'runner must set DOTFILES_TEST_ROOT')
vim.opt.rtp:prepend(root .. '/nvim/.config/nvim')
dofile(root .. '/nvim/.config/nvim/init.lua')
vim.api.nvim_exec_autocmds('VimEnter', {})
local ok, err = xpcall(function()
  for _, name in ipairs({ 'test_keymaps', 'test_clipboard', 'test_theme', 'test_multicursor' }) do
    dofile(root .. '/tests/nvim/' .. name .. '.lua')
  end
end, debug.traceback)
if not ok then
  io.stderr:write(err .. '\n')
  vim.cmd.cquit()
else
  print('DOTFILES_NVIM_TESTS_OK')
  vim.cmd('qa!')
end
```

Runner setup must provide isolated `XDG_CONFIG_HOME` and `XDG_RUNTIME_DIR`; create a fixture `hypr/noctalia.lua`, never edit the real generated palette. Ensure tests leave modified scratch buffers closed before `qa!`.

### A4. Add bootstrap characterization tests before moving functions

Extend `tests/test_bootstrap.fish` with all phase orders, invalid flag/phase errors, repeatable flags, `--only` + `--with` union, opt-in privacy, no-backup/restore/rerun Hermes behavior, Stow conflict preservation, and failure propagation. Add fake sudo/curl/gh/mountpoint commands to isolated fixture directories, not global PATH. Exercise import failure, install failure, and root-profile import targeting.

Run `fish tests/run.fish`; expected: all existing tests pass before refactoring; record real count. The new tests should characterize actual intended behavior, not bless accidental errors. Any newly discovered bug gets its own RED/GREEN package before extraction.

### A5. Add required aggregate gate

Create `tests/run_all.sh`, `tests/python/`, `tests/nvim/run.lua`, `tests/wezterm/run.lua`. Have it preserve each command's actual exit code, use isolated fixtures, and fail if a success sentinel is absent. Add a test that deliberately makes one subprocess exit 1; RED is an aggregator incorrectly returning success, GREEN is the propagated nonzero status.

**Checkpoint A:** Full gate green; baseline and contract documented. User may commit this test infrastructure separately, staging only reviewed paths. Do not automatically commit pre-existing feature changes.

## 6. Phase B — bootstrap extraction, no behavior changes

### B1. Move profile configuration intact

Create `scripts/bootstrap/profiles.fish`. Move `set_profile_vars`, initial phase selector lists, and opt-in declarations without changing values. Keep the root/profile derivation in the composition root. Functions must be defined before the parser invokes them. Compare both profile `--help` output and the characterization phase sequence.

### B2. Move argument parsing into one callable function

Create `scripts/bootstrap/cli.fish`. Move `usage`, `is_opted_out`, `should_run`, `preflight`; wrap the current top-level parsing block in `bootstrap_parse_args`. Return statuses rather than `exit` when sourced, and let `bootstrap.fish` be responsible for exiting. Preserve unknown/missing-argument behavior and profile validation. Test direct invocation and safe sourcing separately.

### B3–B8. Extract phase bodies in coherent pairs

Move exact current bodies, not rewritten variants:

- B3: `phase_packages`, `phase_aur` → `phases/packages.fish`; `phase_mise`, `phase_npm`, `phase_rust` → `phases/runtimes.fish`.
- B4: `drive_mount`, `apps_root`, `phase_appsdrive` → `phases/storage.fish`; `phase_flatpak`, `phase_appimage` → `phases/applications.fish`.
- B5: `phase_stow`, `phase_wslconf` → `phases/dotfiles.fish`; `phase_services`, `phase_desktop` → `phases/desktop.fish`.
- B6: `phase_omp`, `phase_herdr`, `phase_shell`, `phase_git` → `phases/shell.fish`.
- B7: `sf_plugin_install`, `phase_sfplugins` → `phases/salesforce.fish`; `phase_projects` → `phases/projects.fish`.
- B8: `configure_hermes_cli`, `phase_hermes` → `phases/hermes.fish`; `phase_verify` → `phases/verify.fish`.

After **each move** run the focused Fish suite and syntax check. Explicit dependency list in `bootstrap.fish`, never arbitrary glob order. Keep all manifest paths based on `$REPO_ROOT`, not the location of the extracted file. End phase functions with intentional status. Preserve retry, guards and secret handling; no new global command-execution DSL.

### B9. Move orchestration

Create `scripts/bootstrap/run.fish` containing `bootstrap_run`: current preflight, phase loop, failure aggregation and final instructions. Keep `bootstrap.sh` as the prerequisite shim and root `bootstrap.fish` as a small explicit loader. Do not run phases merely by sourcing a phase file.

Verification:

```sh
fish bootstrap.fish --help
fish bootstrap.fish --dry-run --profile desktop --only stow
fish bootstrap.fish --dry-run --profile wsl --only stow
./tests/run_all.sh
```

Expected: same public options, phase names and profile exclusions; no commands actually install or restart anything. Compare normalized output with checkpoint A. Update the existing isolated-copy test `test_hermes_import_targets_root_profile` to copy the new module tree as well, or it will fail for the wrong reason.

**Checkpoint B:** Separate mechanical refactor diff, full gate green, zero user-visible changes.

## 7. Phase C — modular Neovim and conservative cleanup

### C1. Extract ordinary options/keymaps/autocmds

Move actual configured options to `lua/custom/config/options.lua`, general maps to `keymaps.lua`, general autocmds to `autocmds.lua`. Preserve leader initialization before imports, clipboard scheduling, number mode, formatting behavior, hover behavior, folding, split maps and shell compatibility. Remove the tutorial ASCII banner and commented “try this” alternatives only after extracting all executable statements. Do not treat Windows/WSL compatibility branches as dead solely because the current host is Linux.

### C2. Extract theme policy without changing it yet

Create `lua/custom/theme/contrast.lua`, `palette.lua`, `init.lua`. Move the current luminance, contrast, highlight, export-read, polling and toggle logic by responsibility. Keep one theme controller instance and one timer per Neovim process. Close it on exit and prevent duplicate timers/augroup registrations on re-source. Theme module exposes `setup`, `toggle_palette`, `toggle_transparency`, `refresh`; plugin spec invokes setup in the same lazy ordering as before.

RED: a second setup causes duplicate polling or resets user overrides. GREEN: one controller, unchanged mappings, preserved last-good palette during partial writes.

### C3. Extract plugin specs

Move Telescope, Blink/LuaSnip, Conform, LSP/Mason, Treesitter, Tokyo Night, which-key/mini UI specs into the named `lua/custom/plugins/*.lua` files. `lua/custom/config/lazy.lua` owns plugin-manager bootstrap and import. Preserve load order, build hooks, merging behavior and existing mini.statusline. Don't install lualine, Snacks, incline, or another explorer for visual similarity to the reference.

Minimal target composition root (all required modules created before installing it):

```lua
vim.g.mapleader = ' '
vim.g.maplocalleader = ' '
vim.g.have_nerd_font = true
require('custom.config.options')
require('custom.config.keymaps')
require('custom.config.autocmds')
require('custom.config.lazy')
```

### C4. Consolidate indent configuration

Move the live `indent_line` spec into `custom/plugins/indent.lua` with its current options and one merge point; remove its old explicit import. Keep scope highlighting unless the user approves removal. Verify normal and special buffers, Apex foldtext, and cursor-line interactions. One plugin can have one canonical spec plus deliberate optional extensions; don't delete one side before preserving its settings.

### C5. Remove proven dormant examples and generated legacy files

Delete only after reference scan and runtime inventory confirm they are unreachable:
- `lua/matugen.lua`, `lua/plugins/base16.lua` (with the relevant Noctalia template still disabled).
- unimported `lua/kickstart/plugins/{debug,lint,autopairs,neo-tree}.lua` examples. Preserve any helper a retained spec actually imports.
- stale nested Kickstart contribution templates/workflow/docs only if no project CI/help references them; preserve license notices.
- exactly the nine accidental root artifacts listed in section 2, once their contents and callers are checked.

Commands for the removal gate:

```sh
rg -n 'matugen|base16|kickstart.plugins|neo-tree' nvim/.config/nvim
rg -n 'Oil|oil.nvim' nvim/.config/nvim
./tests/run_all.sh
```

Expected: no active imports of deleted modules; no Oil plugin; explanations in docs are allowed. A SIGUSR1 theme test must not invoke the old callback. No `Lazy clean` against the user's installation before visual acceptance.

### C6. Pin reproducible plugin revisions

Audit `nvim/.config/nvim/.gitignore`; track `lazy-lock.json` deliberately once the retained plugin graph and CodeDiff revision pass. Do not replace lazy.nvim with `vim.pack` in this overhaul. Document license/upstream source for borrowed snippets.

**Checkpoint C:** Full gate green, before/after keymap equivalence, visual smoke of a Salesforce LWC, Svelte and Apex buffer; screenshot at the user's usual font/window size. No unrelated font/layout changes.

## 8. Phase D — Noctalia as default, with reversible overrides

### D1. One policy, independent of the selected wallpaper

`integrations/theme/README.md` defines requested mode separately from effective palette. Resolve in order: local Neovim override, login override (`$XDG_RUNTIME_DIR/dotfiles-terminal-theme`), repo startup preference (`auto` by default). Treat legacy `noctalia` as `auto`. The menu edits the saved preference and clears superseded temporary overrides on explicit theme Apply. Ctrl+Shift+P and Space u n remain temporary; on logout discard the login override even on hosts that retain the runtime directory. Never persist an automatic fallback as a manual choice.

| Condition | Effective palette |
|---|---|
| Explicit Tokyo Night | Tokyo Night until that override ends |
| No shell detected in this user’s session, even if `hypr/noctalia.lua` exists | Tokyo Night immediately on confirmed absence |
| Live shell, valid export, automatic mode | Current Noctalia colors |
| Live shell, first export pending | Tokyo Night until ready |
| Live shell rewriting a previously valid export | Briefly retain last good colors for that shell instance only; fall back to Tokyo Night if still invalid after a bounded retry |
| Shell starts or recovers | Resume automatic sync, unless explicitly overridden |

Use one bounded, session-aware liveness check shared by consumers. Validate a read-only Noctalia IPC probe against the installed version; file existence, package presence and process names alone are not proof. Distinguish a transient timeout from a confirmed disconnect. No per-frame subprocess, mandatory daemon, warning loop or competing template writer. A missing local session/WSL must work offline.

### D2. Write transition tests first

Add `tests/python/test_theme_policy.py`, `tests/wezterm/test_theme.lua` and `tests/nvim/test_theme.lua`. Simulate absent shell + stale valid file, startup race, partial write, dark→light, shell exit without file deletion, recovery, two toggles, logout, saved menu choice, transparency preservation and WSL. Assert effective colors, not just flags. The old helper returning Hermes `default` must fail the Tokyo Night case.

### D3. Apply the same palette to each managed surface

- `wezterm/.config/wezterm/dotfiles/theme.lua` and `nvim/.config/nvim/lua/custom/theme/init.lua`: replace the current missing-mode → Tokyo assumption with the D1 state machine. Keep existing Tokyo Night base and contrast fixes. `herdr/.config/herdr/config.toml` inherits through `terminal` and reset panel background.
- `fish/.config/fish/config.fish` currently selects `tokyo.omp.json` unconditionally. Preserve prompt layout; drive colors through matching terminal roles or a tested palette mapping. Check Fish suggestions and Oh My Posh independently, not just terminal background.
- `wezterm/.config/wezterm/sync-hermes-skin.py`: replace the current `display.skin = default` rollback with an explicit Tokyo Night skin for the managed active profile. Use a verified matching built-in if available; otherwise ship a managed `tokyo-night-sync` skin with prompt, accents, status, completion, syntax and diff colors. Preserve opacity, unrelated profiles and unrelated user skin files. Apply fallback even with no readable export; verify actual config and repaint separately (E1). Reconcile on launch as well as change, including when a backup restores a stale skin. Do not depend on a WezTerm shortcut having been pressed.
- Yazi, CodeDiff and the keymap app must follow the same result. Audit remaining repo-managed colors (including Hyprland decoration defaults, LazyGit and desktop template targets) for stale generated output. Record an owner and a no-shell test for each; explicitly flag unsupported external app surfaces rather than equating terminal inheritance with global coverage. Do not overwrite third-party configs or enable services merely to provide fallback.
- Share a Tokyo Night reference fixture with semantic roles in `integrations/theme/fixtures/tokyo-night.json`. Test representative colors or role equivalents, not merely theme names. Cache successful updates only; retry failed propagation without changing user preference.

### D4. Preserve palette contrast everywhere

Fixtures must include normal dark/light palettes, same-color accent/surface, and a mid-luminance surface. Test minimum text/background contrast for tabs, comments, gutter, active line number, shell suggestions, Hermes secondary text and CodeDiff text. Check on both cursor-line fill and base surface. Preserve semantic warning/error/success colors, moving their luminance only when needed. Do not turn everything monochrome.

WezTerm `Normal` background/opacity owns terminal transparency; Neovim `Normal.bg = NONE` remains independent. Never enable two template writers for one config. Keep literal guarded `require("noctalia")` in Hyprland so native template hooks don't append unguarded code.

### D5. Integrate Yazi without creating competing writers

The installed `~/.local/state/noctalia/community-templates/yazi/apply.sh` writes `~/.config/yazi/theme.toml` and attempts `ya emit-to 0 app:theme` on supported versions. Confirm actual reload in standalone, Herdr popup and Neovim Yazi. Keep the native generator if it can honor D1. Otherwise separate generated flavor assets from the active selector and give the selector one owner; never have two writers racing over `theme.toml`. Bundle a Tokyo Night flavor usable offline, including preview colors. Test shell exit with the previous Noctalia files still present, then restart and test a manual override. Do not terminate Yazi to refresh it.

**Checkpoint D:** No first toggle, no stale palette after shell exit, same shortcuts and opacity. Check visible results in WezTerm, Fish, Herdr, Neovim, Yazi and Hermes. Classic Hermes live proof remains E1–E4; app and diff integration complete in F/G.

## 9. Phase E — classic Hermes live reload, clipboard, screenshots and completion

### E1. Resolve the actual runtime and extension boundary — STOP gate

Read `hermes --version`, `hermes --print-runtime-command`, `hermes config path`, and the resolved classic renderer. Inspect the existing launchers without overwriting them. Installed-source evidence here: `_tui_build_application(layout, kb, style)` constructs a prompt_toolkit Application with mouse support false, Vim editing derived from `display.vim_mode`, and a configured refresh interval. `_apply_tui_skin_style()` rebuilds prompt style. Active skins are cached in-process. The inspected plugin idle-task surface has a one-hour minimum and is **not** a live render hook.

Preferred order:
1. Native supported classic skin-change subscription in the actual runtime, if present: use it.
2. A documented renderer extension that can subscribe to the same event or a local palette fingerprint: implement a repo-owned adapter.
3. If only private application-factory seams exist, produce a compatibility proof and get approval for a narrowly scoped version-tested adapter/upstream change. Do not silently patch the installed Hermes checkout, `.hermes/bin/hermes`, PM environment, default profile, or `sitecustomize`.

**Do not proceed to “automatic classic refresh complete” without this proof.** The online docs alone are insufficient; this is an explicit investigation checkpoint, not an invented supported plugin API.

### E2. Build the live-refresh regression before implementing the adapter

New files: `integrations/hermes/tests/test_adapter.py`, `tests/python/test_hermes_theme.py`, `tests/fixtures/hermes_cli/`.

Required test: start the resolved classic CLI in a PTY with an isolated active profile and a saved draft, switch skin name and then change the active skin file's colors **without changing its name**, wait for the UI refresh, and assert the prompt/accent color changes. Then stop the simulated shell with its export still present; verify the Tokyo Night skin, not generic Hermes default, and recover Noctalia when it returns. No model request should be required to repaint idle UI. Keep process/session alive and input untouched. Assert classic app remains non-fullscreen, `EditingMode.VI`, same slash command implementation, no extra session/database creation, and no provider/network calls triggered by polling.

Unit cases: brief invalid YAML/JSON during a live rewrite retains last-good colors, confirmed shell loss selects Tokyo Night, unchanged fingerprint no reload, one callback per render, no recursive invalidation, profile isolation, no CLI subprocess on each repaint, disposed listener on exit. Retain any old transcript already printed in scrollback; recoloring old ANSI text is not promised. Test newly rendered messages and composer chrome.

### E3. Implement the chosen compatible adapter

Only after E1 succeeds. `integrations/hermes/adapter.py` owns theme-refresh behavior and compatibility checks. Use `(configured skin name, active skin file metadata/content fingerprint)` to detect same-name updates. Refresh through skin engine + `_ACCENT.reset()` + prompt style application on the UI thread; use prompt_toolkit's scheduling/event API rather than a thread writing renderer state. Cache unchanged inputs and retain last-good settings on exceptions.

If extending an Application factory is the approved route: subclass the real classic class, call its parent factory once, attach `before_render` listener, return the same Application; do not replace its run loop, input parser, session routing, signals, approvals, slash processing, clipboard handlers or mouse settings. Validate the seam's signature before activating. A version mismatch must launch the ordinary classic CLI with one clear warning, not prevent Hermes from opening.

Launch integration must preserve **all** original argv/subcommands and PM runtime activation; do not guess a system Python or bypass Hermes bootstrap. Test `hermes`, `hermes --resume <id>`, `hermes config get ...`, `hermes gateway ...`, `hermes --tui`, one-shot use, and explicitly selected profiles. Keep managed launchers owned by their installer. If no supported way to activate an adapter without replacing a managed launcher exists, stop and present that limitation plus an upstream patch proposal instead of adding a fragile hidden monkey patch.

### E4. Provision the adapter only in the opted-in active profile

Modify `scripts/bootstrap/phases/hermes.fish`. Configure via official Hermes CLI APIs, preserve root-targeted archive import, then provision profile-local integration after restore. Test fresh no-backup, existing session guard, same archive rerun, new archive restore and missing Hermes. Preserve `display.interface = cli` and `display.vim_mode = true`; don't switch to Ink for themes. Never enable plugins in the default profile as collateral damage.

### E5. Prove existing `unnamedplus` and mouse-copy behavior end to end

No additional clipboard plugin initially. Tests verify `vim.o.clipboard` includes `unnamedplus`, Wayland provider uses installed `wl-copy/wl-paste`, and a Neovim yank appears in the OS clipboard. Restore clipboard contents after acceptance where possible. Test both plain WezTerm and a Herdr pane. Preserve `Ctrl+Shift+C/V`, copy-on-select and Shift-drag bypass. Never hijack ordinary `d`, `x`, `p`, or Yazi yank behavior to mimic craftzdog's different mappings.

Commands for a user's disposable Wayland test (execution only):

```sh
printf 'dotfiles-clipboard-roundtrip' | wl-copy
wl-paste --no-newline
```

Expected: exactly `dotfiles-clipboard-roundtrip`; then perform Neovim `yy`, paste in a separate text input, and copy text back into Neovim using `p`/`"+p`. Do not send clipboard contents to an external service.

### E6. Screenshot attachment: use Hermes's native image paste first

Existing Hyprland `Print` variants already call Flameshot with `--clipboard`. Existing classic Hermes supports `Alt+V` and raw `Ctrl+V` image paste; native clipboard extraction supports Wayland `wl-paste`. Preserve the Print shortcuts and saved-image behavior; do not silently remove annotations or upload screenshots.

Create `tests/python/test_screenshot_contract.py` and PTY scenario `tests/fixtures/hermes_cli/screenshot.md`: capture a nonsensitive test window with Flameshot, assert clipboard advertises image MIME, focus classic Hermes inside Herdr, press **Alt+V**, confirm an image attachment appears, remove it, repeat with text clipboard and confirm no stale image attaches. Test Cancel and consecutive screenshots. Check that Herdr passes Escape+v through. Keep WezTerm `Ctrl+Shift+V` as text paste; do not replace it with a shell command that submits the prompt.

If native behavior works, only provision missing `wl-clipboard`/runtime image dependencies through supported Hermes installation and document Alt+V. If it fails, preserve the real failure trace and fix that boundary. Use `hermes clipboard image --help` to discover the installed file fallback before scripting it; no guessed flags or clipboard-to-base64 prompt injection.

### E7. Investigate Hermes inline completion as a Copilot replacement

1. In `integrations/hermes/README.md`, check the installed runtime and official API for low-latency prefix/suffix suggestions, request cancellation, authentication, quota and privacy. A chat prompt or slash completion is not equivalent. No spawning `hermes` per keystroke.
2. In `tests/nvim/test_completion.lua`, use a deterministic local provider stub to prove debounce, cancellation, stale-response rejection after edits, selection/acceptance and graceful failure. Keep local completions working without network or credentials.
3. If supported, prototype a switchable Blink provider in `nvim/.config/nvim/lua/custom/plugins/completion.lua` on synthetic buffers only. Measure first suggestion and repeated completion delay against Copilot on the same sample. Do not transmit private project text, secrets or buffers without explicit consent. Do not run two paid providers per keystroke.
4. Report support, measured responsiveness, privacy and cost before changing the default. If unsupported, retain Copilot and record why; do not present manual context copying as inline completion.

### E8. Preserve native completion and context handoff

Add `tests/nvim/test_completion.lua`: LSP/path/snippet completion, existing Copilot source when authenticated, no Copilot auth blocks LSP, Tab/Shift-Tab/Enter/C-n/p semantics, Svelte tag completion, Apex/LWC completion and normal-mode multicursor unaffected. Do not install another AI completion provider by default.

In classic Hermes test native slash completion (`/plan` resolves), `@` file references, paths with spaces, clipboard text/images, Vim insert/normal transitions and draft preservation through a palette update. Never automatically submit text while changing theme or copying editor context.

If path/selection context cannot be handed off conveniently with existing clipboard/native `@` references, add explicit Neovim commands `:HermesCopyPath` and range-aware `:HermesCopySelection` in `lua/custom/agent_context.lua`. Copy **workspace-relative reference + line range + selected text** through register `+`; no agent subprocess and no silent prompt submission. Do not assign a new binding until the baseline registry proves it is free. Preserve existing equivalent shortcut if found.

**Checkpoint E:** Classic Hermes live recolor proved or explicitly blocked at E1, Vim/slash/copy/image workflows verified in a real terminal. An unresolved E1 blocks declaring the overall request complete; don't hide it behind “restart once” or switch back to Ink.

## 10. Phase F — Salesforce CodeDiff, safe retrieval first

### F1. Extract Salesforce functions mechanically

Move command construction/subprocess helpers into `lua/custom/salesforce/cli.lua`, org selection/auth into `orgs.lua`, action exports into `init.lua`. Keep `salesforce_sf.lua` as the lazy spec and the same maps. Preserve Java/path settings, browser login flow, custom Apex foldtext and buffer-local `gd` behavior. No shell interpolation of aliases/filepaths; prefer argv arrays wherever supported.

### F2. Write file-preservation regressions

Create `tests/nvim/test_salesforce_diff.lua` and `tests/fixtures/sf-cli.py` (fake executable). Exercise:
- unsaved local buffer; source bytes and changedtick preserved;
- successful org read; left side org read-only, right side local buffer editable;
- retrieve exit failure, timeout, cancel and malformed JSON;
- two overlapping jobs, same basename in different metadata folders;
- Apex class + companion meta XML, LWC bundle and nested metadata;
- missing default org, auth failure, absent project/root;
- tab close and process exit clean only their own temporary workspace;
- closing one diff does not delete another session's files;
- no `sf project deploy` command ever executed;
- diff operation never writes the original project directory.

The fake CLI writes its output only to the requested scratch project. Fail the test immediately if cwd/output path resolves inside a protected fixture source tree. An assertion that the pipeline eventually restored the file is insufficient: any intermediate write over live source fails the contract.

### F3. Implement `DiffSession` lifecycle

Create `lua/custom/salesforce/diff_session.lua`; a metatable-backed object owns `root`, `org`, `source_path`, `source_buf`, `tmpdir`, `job`, `tab`, `closed`. Methods: `new`, `start`, `cancel`, `open`, `close`. Dependencies (`run`, filesystem, CodeDiff open callback, notifier) are constructor-injected for tests, not global singleton mocks.

Use a unique `vim.fn.tempname()` under `$TMPDIR`; create an isolated SFDX project with **synthetic config containing only the required package directory and API-version fields**, not a copy of auth/config secrets. Map the current source/bundle to a metadata selector using resolved Salesforce project package directories. Run `sf project retrieve start` targeting the selected org in that scratch project; discover supported output/metadata flags from the installed command help before writing an argv builder. Do not retrieve into the live project then copy back. For compound metadata, resolve the selected org file from actual command JSON and validated scratch paths, not basename-only matching.

If a metadata type cannot be mapped safely, fail with a useful message without falling back to overwrite/restore. Never “fix” an auth decrypt error by enabling generic Unix keychain variables on desktop.

### F4. Add the CodeDiff spec and adapter

Create `lua/custom/plugins/codediff.lua` with `esmuellert/codediff.nvim`, lazy `cmd = 'CodeDiff'`, pinned tested revision in lockfile, and documented native-library install. Use `CodeDiff file <org> <local>` via structured command invocation, escaping filenames at the API boundary. Test actual CodeDiff behavior with modified local buffers; if it only compares disk files, create an in-memory snapshot representing unsaved local text and make the original edit target explicit rather than silently discarding changes. Org side must be read-only.

Preserve `<leader>F=` and `q` to close the diff view. Use `CodeDiffClose` event's tab handle/session identity for cleanup, not unstable tab numbers. Verify cleanup after abnormal tab close too. No `codediff.ui` private API calls.

### F5. Consolidate Diffview only after parity

`lua/custom/plugins/git.lua` currently maps `<leader>gd/gD/gh/gH/gx` to Diffview. Retain Diffview initially. Map each to a CodeDiff equivalent (working tree / previous commit / current-file history / repo history / close) and test mode/navigation/close parity. Remove Diffview only when all five have equivalent tested behavior with the **same keys**. If CodeDiff lacks a supported close operation for a wrapper, keep a small compatibility command or retain Diffview; don't delete shortcuts to reduce plugin count. `q` in CodeDiff is buffer-local and must not override global maps.

### F6. Read-only live org acceptance

After explicit org selection/approval, run `<leader>F=` on a representative class and LWC. Record source file hashes and buffer modified state before/after, show CodeDiff renders both versions, and close the diff. No deploy, no source retrieve into the checkout, no changing default org. This is separate from automated fake-CLI tests and must be labeled live acceptance.

**Checkpoint F:** Git and Salesforce use CodeDiff after parity, or outstanding Git parity gaps are explicitly listed. Source preservation proven, all existing Salesforce shortcuts intact, CodeDiff UI approved, full gate green.

## 11. Phase G — language tools, keymap application, finish

### G1. Make tool ownership explicit

Create `lua/custom/lsp/tools.lua` with separate `servers`, `mason_packages`, `parsers`, and formatter mappings. `stylua` belongs in formatter packages/Conform, never `vim.lsp.enable('stylua')`. Ensure Apex's final Mason config includes `apex-language-server` exactly once. Keep existing JS/TS/Svelte/Apex/Lua tools; add Rust/Python LSP only after the project inventory confirms these are edited, not merely dependency code.

No default Go/C/C++/C#/Java development server solely because a tutorial lists it. Java runtime for Apex/Android is retained independent of Java LSP. Keep Markdown/JSON/XML/shell tooling needed for dotfiles/Salesforce/Bruno. Never uninstall existing SDKs or global packages as part of manifest cleanup.

### G2. Test the effective merged tool configuration

Create `tests/nvim/test_tools.lua`: inspect actual Mason installer options after lazy spec merge, not just source tables. Assert `stylua` is not registered as an LSP; Apex and Svelte tools remain; Treesitter injection dependencies retained; filetype auto-install is restricted to the approved catalog and doesn't download a random server merely on opening an unknown extension.

Use fixture buffers and provider stubs for deterministic tests, then real representative files after explicit tool-install approval. Formatting must use each project's Prettier/config and never change project indent/settings as a dotfiles side effect.

### G3. Decide removals from an evidence ledger

Create `docs/plugin-inventory.md` rows: plugin, actual consumer, default/lazy load, equivalent built-in, decision, tests, rollback. “Keep lazy” is valid. Keep database exploration, Git history, multicursor, textobjects/surround, tag close, TODOs, color preview unless a duplicate/replacement is proven or the user approves removal. Do not claim everyday use has been measured.

### G4. Searchable offline settings sheet

Create `apps/keymap-sheet/{app.py,build.py,index.template.html,README.md}`. Reuse A2’s exporter for real defaults, not a second manually maintained list. Make one local, searchable page with **Controls** and **Appearance**, keyboard navigation, grouped applications/modes, and a visible current value. Controls capture a replacement chord, show conflicts and offer Reset. Appearance offers automatic Noctalia / Tokyo Night and opacity. Show the effective fallback separately from the saved choice. No plugin manager, unrelated editor settings, accounts or permanent dev server.

Use a local window with a narrow native bridge (proposed: Python GTK/WebKit on desktop, subject to dependency and launch tests). No arbitrary file writes, shell commands, remote content, network listener or navigation to untrusted pages. Render descriptions as text. If a simpler installed native toolkit satisfies offline search, capture and preview, prefer it. Review a compact visual mock before building all screens.

### G5. Save to the repo and apply immediately

1. RED: `tests/python/test_keymap_sheet.py` covers search, escaped labels, capture/Cancel, duplicate chords per app/mode, reserved prefixes, cross-layer collisions (Herdr Ctrl+Space), unknown action IDs, stale editor writes and read-only checkout. No changes on validation error.
2. `apps/keymap-sheet/settings.json` stores only explicit preferences and overrides keyed by stable action ID, app and mode. Initial settings: `{"theme":"auto","bindings":{}}`; absent opacity uses the existing default. Keep defaults in the original configs; an explicit rebind replaces its original action, not an additional duplicate. Stow must resolve the real repo, not a hardcoded home. Only this allowlisted data file is user-writable from the app. Never write secrets, generated palettes, runtime state or the Git index.
3. `apps/keymap-sheet/settings.py`: validate, detect concurrent changes, take a private rollback snapshot, write atomically in the repo and reload changed consumers immediately on confirmed edit. Reset removes only the chosen override. Preserve unrelated edits. No auto-commit, reset, forced restow or restarting sessions. Test that a menu theme selection survives relogin and bootstrap, while Ctrl+Shift+P alone does not.
4. Build and verify one adapter at a time: WezTerm keys/opacity, Neovim global and buffer-local mappings, Herdr key config, Fish bindings, Hyprland bindings and any remaining supported controls. Use native reloads where possible; a settings JSON write alone does not refresh an open app. Validate reload acknowledgment with two already-open sessions. If a change fails, restore only this transaction and reapply previous values; report the failure. Do not mark a control editable until live apply works; list unsupported controls as read-only and disclose gaps before acceptance.
5. GREEN: `python3 -m unittest discover -s tests/python -p 'test_keymap_sheet.py'` plus `./tests/run_all.sh`. Test in a scratch checkout with an unrelated uncommitted edit. Confirm a changed chord works now, the former chord stops, Reset works, and `git diff -- apps/keymap-sheet/settings.json` shows only explicit preferences. Visually check narrow and desktop widths, dark/light Noctalia and Tokyo Night with no shell.

### G6. Desktop entry and provisioning

Create `keymap-sheet/.local/bin/dotfiles-keymaps`, `keymap-sheet/.local/share/applications/dotfiles-keymaps.desktop` and `keymap-sheet/.local/share/icons/hicolor/scalable/apps/dotfiles-keymaps.svg`. Add the desktop-only Stow package, selected toolkit dependencies in `scripts/packages-desktop.txt` and a launch check in `scripts/bootstrap/phases/verify.fish`. Resolve the repo via the installed launcher's real path, handle spaces and fail clearly if moved. No `xdg-open`-only write path. Keep WSL free of desktop dependencies.

```ini
[Desktop Entry]
Type=Application
Name=Developer Keymap Sheet
Comment=Search shortcuts and adjust keyboard, theme and transparency settings
Exec=dotfiles-keymaps
Icon=dotfiles-keymaps
Terminal=false
Categories=Development;Utility;
Keywords=shortcuts;keybindings;settings;keymaps;Neovim;Hermes;Herdr;Yazi;
StartupNotify=false
```

Run `desktop-file-validate keymap-sheet/.local/share/applications/dotfiles-keymaps.desktop` and verify offline launch from Noctalia in an empty-home install. No new global shortcut.

### G7. Migrate docs and add a short everyday guide

Update `README.md`, `docs/FRESH-INSTALL-DESKTOP.md`, `docs/FRESH-INSTALL.md` and a new `docs/architecture.md`. Remove contradictory opt-in-theme/default-TUI claims, document fallback/default/reversible override, launcher name, screenshot Alt+V flow, CodeDiff semantics, privacy, and exact required phases. Keep old handoff docs as dated historical material, not current setup instructions.

### G8. Fresh-home and VM acceptance

First real Stow dry run and install into disposable HOME; prove repo-owned files are all available, including previously untracked helper and lockfile. Never “verify reproducible” using files only installed locally.

VM acceptance (requires user's snapshot/sudo approval; do not run it during planning):

```sh
cd /mnt/FILES/Projects/dotfiles
sudo fish tests/vm-snap.fish revert test-ready
```

User runs the privileged command. Then boot and inspect the VM, mount its stand-in FILES drive, use the approved checkout, run bootstrap, relogin, and test automatic Noctalia export generation from zero. Restore Hermes only from an explicitly approved private archive, or use an isolated fresh profile with sign-in. Avoid running a second gateway/bot set against production accounts.

Verify: fresh and second bootstrap runs, WSL exclusions, terminal/editor defaults without Ctrl+Shift+P, dark/light update while apps remain open, all original keys, Vim input, `/plan`, Yazi, keymap launcher, image attachments, SF fixture diffs. Live org acceptance remains separately approved. Compare screenshots with host; VM geometry/USB differences are not silent config changes.

**Final checkpoint:** full gate and visual acceptance green; handoff with changed paths, actual test counts, measured live/manual outcomes, remaining blockers, plugin removals and preserved shortcuts. No commit/push unless separately authorized.

## 12. Risks, rollback and unresolved decisions

### Hard blockers / stop conditions

- **Hermes automatic classic reload is not solved merely by writing a skin.** E1 must establish a compatible supported renderer hook/adapter activation; otherwise stop that feature and request the narrow additional change, not a broad launcher monkey patch.
- `/plan permission_denied` was reported in Ink and not conclusively diagnosed. Classic fallback is the current stable path. Verify the real slash command without changing authorization. If classic reproduces it, capture profile-scoped logs and session ownership details; this is a separate bug investigation.
- Live reload and conflict handling must be proved per consumer before offering in-app edits. Unsupported reloads are a delivery gap, not permission to restart a user’s app.
- Hermes inline replacement is an investigation, not a provider switch. Retain Copilot until E7 is proven and approved. Dadbod is assumed keep-on-demand, not approved for removal.

- Rust/Python tooling is supported by project evidence; confirm editable first-party files before installing language servers. Do not drop Svelte because the example is in Studies rather than Projects.

### Technical risks

- Theme surfaces span Lua, Python, generated files and ANSI clients. Share semantic fixtures and one ownership contract, not three independent dark/light guesses.
- Transparency means the actual composited wallpaper background varies. A 4.5 contrast check against the nominal palette surface is a deterministic guard, not a guarantee over every wallpaper at 50% opacity. Preserve the opacity controls and include a visual check at the user's current opacity.
- An automatic Noctalia default is an intentional behavior change, while other UX stays stable. Manual Tokyo overrides must not be overwritten by bootstrap reruns or every palette export.
- Native Yazi template ownership and CodeDiff binary downloads can fail offline. Use the bundled Tokyo Night fallback when the shell is absent. Explicitly install the CodeDiff library during bootstrap verification rather than surprising first use. Never report offline native-plugin readiness without a real load test.
- Stow moves can leave old symlinks. Run dry-run `--restow` and inspect dangling links under only the affected application directories; don't mass-delete broken links under HOME.
- Tool/plugin cleanup can remove commands used infrequently. Treat Dadbod, project-specific tooling and existing Git history as keep-lazy until approved.
- Salesforce metadata is not one basename = one member. Scratch retrieval must support bundles/companions and protect unsaved buffers, concurrency and failures.
- Noctalia writes through its stowed settings symlinks. Preserve unrelated user palette/wallpaper/monitor edits; don't commit VM-generated state.
- Baseline maps are not enough to prove behavior. Test representative actions and real UI interactions, particularly terminal/Herdr modifier capture and clipboard/image paths.

### Rollback policy

Rollback only the refactor's owned changes from checkpoint archives or reviewed reverse patches. Never restore all of HEAD over this dirty worktree. Restore old Stow links after preview; rerun the applicable profile's Stow phase only. Theme rollback changes the policy override to Tokyo Night, not deletion of Noctalia settings. Hermes adapter rollback disables only the profile-local adapter and launches normal classic CLI; don't revert user sessions/config wholesale. Salesforce diff rollback disables the new diff entry with a useful error if necessary; **do not restore the unsafe retrieve-over-local pipeline**.

## 13. Acceptance checklist

- [ ] Only the plan file changed during planning.
- [ ] Original dirty work captured before implementation; no unapproved commits/branches.
- [ ] Bootstrap public CLI, phases, opt-in privacy and repeatability preserved.
- [ ] Smaller explicit entrypoints; no new framework or forced class abstraction.
- [ ] No Oil; Yazi shortcuts and desktop integration intact.
- [ ] `unnamedplus` and real OS clipboard roundtrip, copy-on-select and Shift-drag verified.
- [ ] Noctalia starts automatically when available. Tokyo Night on all managed surfaces when absent, including stale-export and WSL tests. Login-only shortcut override and persistent menu preferences tested separately.
- [ ] Contrast and cursor-line readability retained in dark/light/mid-luminance palettes; opacity unchanged by palette updates.
- [ ] Classic Hermes default, Vim input and slash commands work; live skin name + same-name palette reload tested in an open session.
- [ ] Flameshot image attaches in classic Hermes through Herdr without accidental prompt submission or stale image attachment.
- [ ] Completion remains usable without AI auth; existing keys unchanged; Hermes inline feasibility reported before any Copilot replacement.
- [ ] Salesforce CodeDiff never writes live source during org reads; unsaved buffers/concurrency/cancel cleanup tested.
- [ ] Language tools match first-party project needs; formatter/LSP ownership corrected.
- [ ] Offline keymap settings launcher: searchable controls, conflict checks, immediate theme/opacity/rebinding, reviewable repo changes, rollback and Reset verified.
- [ ] All tests, fresh-HOME install, idempotent rerun, VM and visual checks recorded honestly.
- [ ] Cleanup/removal ledger reviewed; no data/credentials/default-profile collateral changes.