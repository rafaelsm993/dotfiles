# Non-Neovim configuration review

Review scope: physical `splitlines()` counts of readable regular files in this
worktree. Excluded: `.git`, `.hermes`, `node_modules`, binary assets, ASCII art,
wallpapers, symlinks and every `nvim` subtree (including Neovim tests). Tests,
fixtures and documentation are listed separately by their decision, not mistaken
for runtime configuration. Counts below are a snapshot; they are not a lint cap.

## Changes made

- The keymap sheet's shared atomic file reader/replacer and error types moved to
  `apps/keymap-sheet/storage.py`. Both preferences and MangoHud consume it.
- MangoHud's independent config/chord protocol moved to
  `apps/keymap-sheet/mangohud.py`. GTK and row assembly now use it directly;
  there is no settings facade re-exporting its public API.
- All 12 moved function/class ASTs match the before-images. Existing bytes,
  defaults, sided shortcuts, conflict detection, fsync, permissions and symlink
  handling are preserved. GTK layout, appearance and launcher remain unchanged.
- The residual settings module is allowed above 150 lines because its remaining
  preference validation, row assembly, acknowledgement and colour helpers are
  cohesive and already tested. No widget framework or new dependencies added.
- The desktop-only bootstrap prune phase uses an explicit six-package policy,
  dependency preflight, exact transaction-set comparison and normal `pacman -R`.
  No recursive dependency cleanup or user-profile deletion.

## Application evidence and policy

Remove `micro`, `cachyos-micro-settings`, `alacritty`, `firefox`, `meld`, `shelly`.
At execution baseline the read-only pacman preview allowed precisely this set;
installed Flatpaks contained no duplicate app from the requested list. Desktop
entries resolved to the same system packages; scoped direct-project Git tool
configurations contained no Meld consumer. No matching app executable was running,
including Shelly's `shelly-ui` and `shelly-notifications` entry points. These are
bounded observations, not a claim that the apps were never used.

Retain Kitty, Swash and Text Editor because `cachyos-hypr-noctalia` requires them.
Text Editor is also the current `text/plain` default. Retain Sched-ext Manager
because `cachyos-kernel-manager` requires it. The active `scx_loader` service and
scheduler packages/settings are untouched. Vivaldi remains the HTTPS default;
WezTerm, Dolphin and Flameshot remain the configured terminal/files/screenshot
workflow. Alacritty's distro configuration package remains a separate desktop
metapackage dependency even when its executable package is removed.

Actual package removal requires the user's sudo authorization; source changes and
a successful dry-run do not mean these installed packages are already absent.
Read back pacman state after the user runs the pruning phase.

## Complete inventory above 150 lines

| Path | Lines | Decision |
|---|---:|---|
| `.github/copilot-instructions.md` | 197 | Retain documentation by topic; length is not runtime complexity. |
| `README.md` | 514 | Retain documentation by topic; length is not runtime complexity. |
| `apps/keymap-sheet/app.py` | 458 | Keep GTK window/controller cohesive. Change only imports/calls needed for the MangoHud extraction. Do not add a widget class per row or a UI framework. |
| `apps/keymap-sheet/build.py` | 229 | Keep: five short config parsers + aggregator. Splitting one parser per file adds indirection, not reusable logic. |
| `apps/keymap-sheet/settings.py` | 403 | Refactored: shared persistence/errors now live in storage.py (settings and MangoHud both consume it); MangoHud parsing/chords moved unchanged to mangohud.py. Keep remaining settings/UI support cohesive; no hard line cap. |
| `docs/FRESH-INSTALL-DESKTOP.md` | 189 | Retain documentation by topic; length is not runtime complexity. |
| `docs/FRESH-INSTALL.md` | 325 | Retain documentation by topic; length is not runtime complexity. |
| `docs/HANDOFF-2026-08-25.md` | 236 | Retain documentation by topic; length is not runtime complexity. |
| `docs/HANDOFF-2026-10-05.md` | 193 | Retain documentation by topic; length is not runtime complexity. |
| `config/shell/fish/.config/fish/completions/copilot.fish` | 944 | Keep command-generated-looking completion mapping; do not manually split option tables. Origin/regeneration command is not verified: document that uncertainty rather than inventing one. |
| `config/shell/fish/.config/fish/tokyo.omp.json` | 177 | Keep declarative prompt data and role templates. Minifying it or loading arbitrary fragments does not simplify it. |
| `config/agents/hermes-live/.local/bin/hermes-live` | 162 | Keep: one executable with watcher, extension setup and fallback. Splitting it risks isolated `python -I` imports and Stow path handling for little gain. |
| `config/desktop/hypr/.config/hypr/hyprland.lua` | 540 | Keep in this pass. Global/resize submaps intentionally share binds, but parser in `apps/keymap-sheet/build.py` reads literal `hl.bind` calls; replacing them with loops/helpers without a parser contract silently loses keymap rows. Repetition is documented; no broad rewrite now. Remove dead commented tutorial sections only if clearly nonfunctional; not required for acceptance. |
| `config/desktop/noctalia/.config/noctalia/plugins/polkit-agent/PolkitWindow.qml` | 259 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/Main.qml` | 724 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/Panel.qml` | 803 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/README.md` | 350 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/Settings.qml` | 361 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/i18n/en.json` | 306 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/i18n/fr.json` | 206 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/i18n/tr.json` | 206 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/Annotate.qml` | 1752 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/Measure.qml` | 427 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/Mirror.qml` | 584 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/Pin.qml` | 497 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/Record.qml` | 360 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/overlays/RegionSelector.qml` | 390 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/widgets/ResultColor.qml` | 372 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/widgets/ResultOcr.qml` | 265 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/widgets/ResultPalette.qml` | 226 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/plugins/screen-toolkit/widgets/ResultQr.qml` | 274 | Retain vendored upstream bundle structure; no local fork or file splitting. Screen Toolkit stays disabled; Polkit remains available for authentication. |
| `config/desktop/noctalia/.config/noctalia/settings.json` | 805 | Keep schema-owned data/arrays. Do not minify, reorder the user's bar, or split into unsupported includes. |
| `config/desktop/noctalia/.local/state/noctalia/settings.toml` | 235 | Keep runtime/schema-owned state untouched; do not regenerate, commit VM copies, or treat length as complexity. |
| `scripts/fastfetch-ascii-import.py` | 229 | Keep: one import/fit pipeline with pure functions. No resize service, plugin system or one-consumer helper package. Preserve user additions/reject IDs. |
| `tests/fixtures/keymaps-baseline.json` | 337 | Retain test/fixture organization. Behavioral coverage is more useful than splitting at 150 lines; keymap source inventory covers the new modules. |
| `tests/python/test_keymap_sheet.py` | 1010 | Retain test/fixture organization. Behavioral coverage is more useful than splitting at 150 lines; keymap source inventory covers the new modules. |
| `tests/python/test_theme_policy.py` | 182 | Retain test/fixture organization. Behavioral coverage is more useful than splitting at 150 lines; keymap source inventory covers the new modules. |
| `tests/test_bootstrap.fish` | 185 | Retain test/fixture organization. Behavioral coverage is more useful than splitting at 150 lines; keymap source inventory covers the new modules. |
| `config/terminal/wezterm/.config/wezterm/theme-sync.py` | 171 | Keep: one subprocess coordinates three palette consumers with shared contrast helpers. Preserve explicit Hermes footer/session fields. |
| `config/terminal/wezterm/.config/wezterm/wezterm.lua` | 347 | Keep: settings, opacity, palette and registered events share runtime state. Its section boundaries are clear; splitting single-consumer closures risks initialization order and test harness compatibility. |

## Why the other long files stay intact

The Python parsers/generators already have named pure functions. The WezTerm
config shares window/event state; splitting single-consumer closures adds ordering
risk. Hyprland's literal bind declarations are consumed by the keymap parser:
replacing them with loops would silently remove index entries unless that parser
contract changes too. Repeated submap bindings are therefore left as declarations.

Prompt JSON and Noctalia settings/state are schema-owned data, not giant source
functions; unsupported include fragments or minification do not improve them.
Copilot's completion file looks generator-produced but its exact regeneration
command was not verified. Do not invent an origin or manually maintain hundreds
of generated-looking option rows.

Noctalia's plugin manifests identify upstream polkit-agent 1.0.6 and screen-toolkit
1.3.3. Vendor QML/translations are retained, not locally decomposed. Screen Toolkit
is disabled; removing its vendored bundle is a separate plugin-policy decision.
No Neovim configuration or Neovim tests were changed by this work.

## Verification

Use `./tests/run_all.sh` for bootstrap/Fish, Python, headless Neovim,
WezTerm/Herdr and whitespace checks. It includes a prune test using the real
`run`/`read_list` helpers with pacman/sudo mocked, so no packages are uninstalled
by tests. The existing GTK smoke command is
`/usr/bin/python3 -B apps/keymap-sheet/app.py --smoke`; it exercises both shortcut
dialogs without saving. Package removal is separately previewed with
`./bootstrap.fish --profile desktop --only prune --dry-run` and verified with
`pacman -Q` after the user applies it.
