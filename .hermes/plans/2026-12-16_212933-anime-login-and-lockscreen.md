# Anime-first SilentSDDM login and matching Noctalia lock screen

## Execution status — implementation in progress

- Source implementation, launcher/Stow links, native visual/layout updates and the full repository gate are complete. The final gate exited 0: 144 Python tests (one skipped), including 24 screen-theme regressions, plus bootstrap/Fish and existing Neovim/WezTerm/Herdr checks.
- Real unprivileged SDDM test-mode Anime Sea cover/login rendering was exercised using authenticated CachyOS package archives extracted in scratch. Preview windows were closed afterwards. This is not an installed/activated manager or an authenticated session test.
- The actual installed desktop entry launched the five-action Noctalia picker even with a minimal PATH. Native wallpaper/layout IPC writes were read back and authentication/coverage keys preserved. The unlocked native editor is translucent over desktop windows; its capture does not prove real password-prompt or secure-lock behavior.
- **Pending:** user-run sudo handoff `fish /home/user/.hermes/profiles/trismegistus/cache/scratch/install-login-themes.fish`; root asset/package installation must be verified from its log and actual targets. Display-manager alias is still greetd and that service is active.
- **Still gated:** user visual approval, VM/TTY recovery acceptance, any next-boot activation, real reboot/login/lock/suspend tests, other preset/resolution acceptance. Never treat source/test completion as permission to bypass those gates.
- No commits, branches, PAM/autologin changes, package removals, display-manager restart or actual session lock were performed.

Corrections against the original illustrative snippets: native widget IDs containing @ need quoted TOML setter path segments; preview children need DISABLE_MANGOHUD=1 on this host (verified crash A/B and regression); selected PNG/JPEG artwork does not require the unavailable extra TIFF/MNG plugin package; password input is 320×44 with 16px text; generated metadata points to its own image; fresh native config includes the installed Anime Sea wallpaper, while the existing running user temporarily uses the same permanent local source image until root copies are installed; GUI operations report outcomes with notifications; effective system selection readback accounts for later overrides. The repository source and tests, not old illustrative code below, are authoritative for the implemented version.


> **Execution:** Planning only when written. Implement only after approval. Work inline/foreground unless delegation is authorized. No commits/branches/pushes without separate permission; preserve the dirty worktree. Never restart a display manager, log out, reboot or lock the user's session to test without explicit permission for that action.

**Goal:** Replace greetd's boot/login UI with SilentSDDM and provide an anime-first, coordinated Noctalia session lock screen with one easy preset picker and reproducible bootstrap setup.

**Architecture:** Keep authentication boundaries native: SDDM owns boot/login; Noctalia continues to own secure in-session locking. Build three small, declarative SilentSDDM variants from a pinned upstream source and existing local artwork, with a user-side Noctalia dmenu picker and a narrowly scoped root-owned helper that can select only those preinstalled variants. Separate installation/theme selection from the explicit display-manager activation step; no background root daemon, passwordless sudo rule, custom lock implementation or upstream QML fork.

**Tech stack:** SDDM ≥0.21 / Qt6, SilentSDDM QML, Noctalia 5.7 native TOML/IPC, Python standard library, Fish bootstrap, GNU Stow, Polkit/pkexec.

## Decisions and scope

| ID | Decision | Authority |
|---|---|---|
| D1 | Migrate boot/login from greetd to SilentSDDM AND customize Noctalia locking to match. | User selected this scope in clarification. |
| D2 | Start with stylized/anime artwork, not generic landscape/photography presets. | User request. |
| D3 | Three initial presets: **Anime Sea**, **Moon Wreck**, **Berserk**; Anime Sea is the proposed first-install default. | Proposed default, overridable before execution; all assets already exist locally and were visually reviewed. |
| D4 | Still images first; no downloaded videos, autoplay audio, randomization or heavy live wallpaper pipeline. | Conservative implementation choice; upstream video support is not needed to satisfy the request. |
| D5 | A launcher entry named **Login & Lock Themes** opens a Noctalia dmenu picker. Selecting a preset updates login artwork and the current user's lock wallpaper; changing a system-wide login theme asks for administrator authentication. | Proposed easy-switch UX. No new global shortcut. |
| D6 | Match the artwork and visual hierarchy, not pixel-identical controls. Noctalia retains its live palette; SDDM has a stable Tokyo Night fallback because Noctalia isn't running at boot. | Avoid falsely promising live session-palette synchronization across authentication boundaries. |
| D7 | Existing **Super+Escape** remains `noctalia msg session lock`; no Hyprlock/swaylock replacement. Authentication settings, lock-before-suspend and grace period are preserved. | Existing workflow/security invariant. |
| D8 | `login` installs assets/helpers by default on desktop. `loginactivate` is explicit opt-in and only changes the NEXT boot's display manager. | Safety/reproducibility policy. |

## Current context: measured, not inferred

Read on **2026-12-16 at approximately 21:29–21:38 -03**:

- Workspace `/mnt/FILES/Projects/dotfiles`, branch HEAD `1380983`, dirty worktree (91 status entries at first inspection). The previous pruning/refactor implementation is already in this tree. Do not overwrite it or assume Git HEAD represents the starting content.
- `display-manager.service` resolves to `/usr/lib/systemd/system/greetd.service`; greetd is enabled and active. `/etc/greetd/config.toml` has `command = "/usr/bin/noctalia-greeter-session"`, `user = "greeter"`, VT 1.
- SDDM is not installed. Package metadata offers SDDM 0.21.0 and the required Qt6 packages. No `/etc/sddm.conf` or `/etc/sddm.conf.d/*.conf` was found. Recheck before execution.
- `noctalia` is **5.7.0-1.1**, the native implementation, not the older QML shell. Its live configuration is TOML: declarative `~/.config/noctalia/*.toml`, then GUI/IPC overrides in `~/.local/state/noctalia/settings.toml`. The older repo `settings.json` is NOT the correct customization target for this work.
- `noctalia msg config-get lockscreen` confirms: enabled=true, lock_before_suspend=true, grace_period_seconds=0, allow_empty_password=false, fingerprint=true, blurred_desktop=false, blur_intensity≈0.5, tint_intensity≈0.3, wallpaper=`/home/user/Pictures/Wallpapers/Berserk.jpg`.
- `noctalia msg config-get lockscreen_widgets` reports schema_version=2, login boxes for `DP-3`, `HDMI-A-1`, `FALLBACK`; a clock, fancy audio visualizer and media player on DP-3. These are user-customized layouts, so back up/merge rather than replace the complete widgets table.
- A read-only dotted query `noctalia msg config-get lockscreen_widgets.widget.lockscreen-login-box@DP-3.settings.show_weather` returned `true`: those existing widget IDs can be addressed through supported IPC.
- Existing session files are `/usr/share/wayland-sessions/hyprland.desktop` and `hyprland-uwsm.desktop`. The latter launches `uwsm start -e -D Hyprland hyprland.desktop`. Select **Hyprland (uwsm-managed)** during real login verification; preserve the session environment/theme pipeline.
- `hypr/.config/hypr/hyprland.lua:324` binds Super+Escape to native Noctalia session locking. It must stay unchanged.
- `greetd` and `noctalia-greeter` have package dependencies; keep them installed as recovery tools. This task does not extend the previous removal allowlist.

### Upstream research and pin

Authoritative project supplied by user: https://github.com/uiriansan/SilentSDDM

Read the upstream README, `Main.qml`, `metadata.desktop`, `test.sh`, `configs/rei.conf` and customization wiki. Main currently resolves to **`8ba4a082409a65465b7221903e91cd4205cceb9c`**, metadata version **1.5.0**. This is a source pin, not a verified release signature; recheck the exact source before installation, and do not silently update the pin.

Verified upstream behavior:
- Requires SDDM ≥0.21 and Qt≥6.5; dependencies include qt6-svg, qt6-virtualkeyboard, qt6-multimedia/FFmpeg and qt6-imageformats.
- `metadata.desktop` selects `ConfigFile=configs/<preset>.conf`. This is the built-in preset seam; do not patch QML.
- `Main.qml` resolves image paths relative to `backgrounds/`. Static `background-fill-mode="fill"` preserves/crops aspect ratio, not stretches it.
- SilentSDDM's `[LockScreen]` is the **cover/clock view within the login greeter**, NOT an in-session Wayland lock. Both cover and login views must use the selected image.
- Upstream debug preview command is `QT_IM_MODULE=qtvirtualkeyboard QML2_IMPORT_PATH=./components/ sddm-greeter-qt6 --test-mode --theme .`. A test-mode login spinner does not authenticate a real account.
- AUR packaging was referenced by upstream but its PKGBUILD could not be fetched during research. Do not treat an uninspected AUR recipe as verified; use the pinned source installation described here, without running upstream install scripts as root.

Native Noctalia references:
- https://raw.githubusercontent.com/noctalia-dev/noctalia/main/docs/user/lockscreen/index.mdx
- https://raw.githubusercontent.com/noctalia-dev/noctalia/main/docs/user/lockscreen/widgets.mdx
- https://raw.githubusercontent.com/noctalia-dev/noctalia/main/docs/user/configuration/index.mdx
- https://raw.githubusercontent.com/noctalia-dev/noctalia/main/docs/user/ipc/shell.mdx

Noctalia `config-set` values are TOML literals: strings must be quoted, for example `config-set lockscreen.wallpaper '"/absolute/image.png"'`. Validation can exit 0 with WARN diagnostics, so require **no new warnings**, not just a zero status.

## Visual direction and initial presets

Existing art was opened read-only with the image tool, not merely chosen by filename:

| ID / picker label | Existing source | Visual direction / safe overlay zone |
|---|---|---|
| `anime-sea` / Anime Sea | `wallpapers/Pictures/Wallpapers/Anime1.png` (3440×1440) | Blue nighttime ocean, character on far right. Clock/login in the left third; preserve the character and horizon. Proposed default. |
| `moon-wreck` / Moon Wreck | `wallpapers/Pictures/Wallpapers/Anime3.png` (3440×1445) | Stylized moon, shipwreck, grass; spacecraft center-right. Put controls in left third with readable dark surface behind input. |
| `berserk` / Berserk | `wallpapers/Pictures/Wallpapers/Berserk.jpg` (3840×2160) | Red/black armored silhouette on right; generous empty red left. Dark opaque input surface, light text; do not tint the image blue. |

All three are non-explicit as viewed. Existing ownership does not establish redistribution rights: add no claim that they are freely licensed, do not fetch new fan art, and document existing provenance limitations. Do not upload these assets to third-party image-generation services.

Proposed shared visual hierarchy:
- Art fills the display without distortion. Little or no image blur: preserve illustration detail.
- Clear clock/date, restrained username/password panel, visible Caps Lock/layout/error/session controls.
- Tokyo Night fallback: surface `#1a1b26`, foreground `#c0caf5`, accent `#7aa2f7`; filled focused/selected state, no checkbox-style selection marks.
- Noctalia uses its current palette roles rather than changing the user's global shell/terminal theme to match an artwork preset.
- Initial native lock cleanup is an **explicit one-time layout action**, not something every preset switch repeats. Offer the native widget editor so user changes remain theirs.
- Visual approval of **Anime Sea on both surfaces** precedes multiplying the layout into all three presets.

## Owned files and boundaries

Create:
- `apps/screen-themes/catalog.json` — the three IDs, labels and repo-relative source image paths.
- `apps/screen-themes/build.py` — unprivileged stage/render tool; no service operations.
- `apps/screen-themes/app.py` — Noctalia picker, preview, apply, native-layout action; no privileged file writes.
- `scripts/login-theme-select` — small root-owned installed helper; accepts only a fixed preset ID and rewrites only its own SDDM drop-in.
- `scripts/bootstrap/phases/login.fish` — `phase_login` and opt-in `phase_loginactivate`.
- `noctalia/.config/noctalia/lockscreen.toml` — native declarative lock visual defaults, not auth policy.
- `screen-themes/.local/bin/dotfiles-screen-theme` — launcher wrapper resolving repo source like the existing keymap launcher.
- `screen-themes/.local/share/applications/dotfiles-screen-themes.desktop` — launcher entry.
- `tests/python/test_screen_themes.py`, `tests/fish/test_login.fish`, `docs/LOGIN-AND-LOCK.md`.

Modify narrowly:
- `bootstrap.fish`, `scripts/bootstrap/profiles.fish`, `scripts/packages-desktop.txt`.
- `tests/run_all.sh`, `tests/test_bootstrap.fish` (existing exact phase-sequence contract must move with production).
- `README.md`, `docs/FRESH-INSTALL-DESKTOP.md`.

Root-owned installed targets (copies, **never Stow links into writable user home/FILES**):
- `/usr/share/sddm/themes/silent-dotfiles-core/` — pinned runtime source, license, fonts.
- `/usr/share/sddm/themes/silent-dotfiles-{anime-sea,moon-wreck,berserk}/` — three native variants.
- `/usr/local/libexec/dotfiles-login-theme-select` — fixed-path helper, root:root 0755.
- `/etc/sddm.conf.d/80-dotfiles-silent.conf` — Qt environment setup.
- `/etc/sddm.conf.d/90-dotfiles-screen-theme.conf` — selected theme only, root:root 0644.
- `/var/lib/dotfiles-screen-themes/backup/` — original display-manager alias/config/Noctalia lock snapshots; root backups outside repo.

No edits to PAM, passwords, sudoers, system keychains, package-prune policy, Noctalia source, upstream QML or Neovim. No SDDM autologin.

## Sequential implementation tasks

Each numbered code work unit is intended as 2–5 focused minutes. Preview/visual approval and real reboot/login are explicit manual checkpoints and can take longer. All command results below are **future acceptance criteria, not executions performed during planning**.

### 1. Refresh baseline and establish recovery access

Read `scripts/bootstrap/{profiles,cli,run}.fish`, `bootstrap.fish`, `scripts/bootstrap/phases/desktop.fish`, existing keymap launcher wrapper and tests before editing.

Read-only commands on host:

```bash
cd /mnt/FILES/Projects/dotfiles
git status --short
readlink -f /etc/systemd/system/display-manager.service
systemctl is-enabled greetd.service
systemctl is-active greetd.service
noctalia msg config-get lockscreen
noctalia msg config-get lockscreen_widgets
noctalia msg config-get shell.greeter_sync
noctalia config validate
```

Record actual status and existing warnings. Inspect `/etc/pam.d/greetd` and the installed SDDM PAM files after installation, but do not modify them. Confirm the user can sign in on a spare TTY with their existing credentials (user performs this; never ask for a password in chat). Do not switch VT or lock their current session yourself. If recovery access is unavailable, stop before activation.

Run `./tests/run_all.sh` only during approved execution, saving baseline to `$TMPDIR`; no test runner was launched while writing this plan.

### 2. RED: pin catalog shape and generated output before writing builder code

Create `tests/python/test_screen_themes.py` with the following complete initial test file. Add the builder import through `importlib` only inside a method after asserting its path exists, so RED is an intentional assertion, not an unrelated import crash.

```python
import configparser
import importlib.util
import json
from pathlib import Path
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'apps/screen-themes'

class ScreenThemes(unittest.TestCase):
    def builder(self):
        path = APP / 'build.py'
        self.assertTrue(path.is_file(), 'screen-theme builder is missing')
        spec = importlib.util.spec_from_file_location('screen_theme_build', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_catalog_and_both_greeter_views(self):
        module = self.builder()
        catalog = json.loads((APP / 'catalog.json').read_text())
        self.assertEqual([x['id'] for x in catalog], ['anime-sea', 'moon-wreck', 'berserk'])
        for item in catalog:
            self.assertTrue((ROOT / item['source']).is_file())
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string(module.render('asset.png'))
            for section in ('LockScreen', 'LoginScreen'):
                self.assertEqual(parser[section]['background'], '"asset.png"')
            self.assertEqual(parser['General']['background-fill-mode'], '"fill"')
            self.assertNotIn('Autologin', parser.sections())

    def test_overlay_preserves_unknown_upstream_fields(self):
        module = self.builder()
        result = module.compose('[General]\nscale=1.0\n[Future]\nnew-option=keep\n', 'art.jpg')
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(result)
        self.assertEqual(parser['Future']['new-option'], 'keep')
        self.assertEqual(parser['General']['scale'], '1.0')
        self.assertEqual(parser['LoginScreen']['background'], '"art.jpg"')

    def upstream_fixture(self, root):
        upstream = root / 'upstream'
        (upstream / 'configs').mkdir(parents=True)
        (upstream / 'components').mkdir()
        (upstream / 'Main.qml').write_text('import QtQuick\nItem {}\n')
        (upstream / 'configs/rei.conf').write_text('[General]\nscale=1.0\n')
        (upstream / 'metadata.desktop').write_text(
            '[SddmGreeterTheme]\nName=Silent\nConfigFile=configs/rei.conf\n')
        (upstream / 'install.sh').write_text('must not be installed')
        (upstream / '.git').mkdir()
        return upstream

    def test_missing_upstream_does_not_publish_a_theme(self):
        module = self.builder()
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory) / 'stage'
            with self.assertRaises(FileNotFoundError):
                module.stage(ROOT, Path(directory) / 'missing-upstream', stage)
            self.assertFalse(stage.exists())

    def test_stage_preserves_upstream_and_has_only_local_assets(self):
        module = self.builder()
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            upstream = self.upstream_fixture(directory)
            before = (upstream / 'metadata.desktop').read_bytes()
            destination = module.stage(ROOT, upstream, directory / 'stage')
            for preset, extension in (('anime-sea', '.png'), ('moon-wreck', '.png'), ('berserk', '.jpg')):
                target = destination / ('silent-dotfiles-' + preset)
                self.assertTrue((target / 'Main.qml').is_file())
                self.assertTrue((target / 'backgrounds' / ('asset' + extension)).is_file())
                self.assertFalse((target / '.git').exists())
                self.assertFalse((target / 'install.sh').exists())
                metadata = configparser.ConfigParser()
                metadata.read(target / 'metadata.desktop')
                self.assertEqual(metadata['SddmGreeterTheme']['ConfigFile'], 'configs/dotfiles.conf')
                self.assertFalse(any(p.is_symlink() for p in target.rglob('*')))
            self.assertEqual((upstream / 'metadata.desktop').read_bytes(), before)

    def test_missing_art_does_not_publish_a_theme(self):
        module = self.builder()
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            upstream = self.upstream_fixture(directory)
            repo = directory / 'repo'
            (repo / 'apps/screen-themes').mkdir(parents=True)
            catalog = [{'id': item, 'label': item, 'source': 'missing.png'} for item in module.IDS]
            (repo / 'apps/screen-themes/catalog.json').write_text(json.dumps(catalog))
            destination = directory / 'stage'
            with self.assertRaises(FileNotFoundError):
                module.stage(repo, upstream, destination)
            self.assertFalse(destination.exists())
```

Run `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_screen_themes`. RED: builder-missing assertions. Then implement each covered slice in Tasks 3–5; keep the failure/passing evidence.

### 3. GREEN: catalog and native config composition

Create `apps/screen-themes/catalog.json` exactly:

```json
[
  {"id":"anime-sea","label":"Anime Sea","source":"wallpapers/Pictures/Wallpapers/Anime1.png"},
  {"id":"moon-wreck","label":"Moon Wreck","source":"wallpapers/Pictures/Wallpapers/Anime3.png"},
  {"id":"berserk","label":"Berserk","source":"wallpapers/Pictures/Wallpapers/Berserk.jpg"}
]
```

Start `apps/screen-themes/build.py` with this complete renderer. It overlays the upstream **rei.conf**, preserving its other keys; do not reimplement 200+ options or copy the complete upstream config into dotfiles.

```python
"""Build native SilentSDDM variants in an unprivileged staging directory."""
import argparse
import configparser
import io
import json
import os
from pathlib import Path
import shutil

PIN = '8ba4a082409a65465b7221903e91cd4205cceb9c'
IDS = ('anime-sea', 'moon-wreck', 'berserk')
OVERLAY = {
    'General': {'background-fill-mode': '"fill"', 'enable-animations': 'true'},
    'LockScreen': {'blur': '0', 'brightness': '-0.12', 'saturation': '0.0', 'input-keystroke': 'false'},
    'LockScreen.Clock': {'position': '"center-left"', 'color': '"#c0caf5"'},
    'LockScreen.Date': {'color': '"#c0caf5"'},
    'LoginScreen': {'blur': '0', 'brightness': '-0.12', 'saturation': '0.0'},
    'LoginScreen.LoginArea': {'position': '"left"', 'margin': '72'},
    'LoginScreen.LoginArea.PasswordInput': {
        'background-color': '"#1a1b26"', 'background-opacity': '0.92',
        'content-color': '"#c0caf5"', 'border-color': '"#7aa2f7"',
    },
    'LoginScreen.LoginArea.LoginButton': {
        'active-background-color': '"#7aa2f7"', 'active-content-color': '"#1a1b26"',
    },
    'LoginScreen.LoginArea.WarningMessage': {'error-color': '"#f7768e"'},
}

def compose(base, asset):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(base)
    for section, values in OVERLAY.items():
        if not parser.has_section(section):
            parser.add_section(section)
        parser[section].update(values)
    for section in ('LockScreen', 'LoginScreen'):
        parser[section]['background'] = json.dumps(asset)
        parser[section]['use-background-color'] = 'false'
    parser['General']['animated-background-placeholder'] = '""'
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()

def render(asset):
    return compose('', asset)
```

Run the two renderer tests individually, expected pass. Before any display-manager change, preview confirms the quoted enum values and inherited rei font/control layout actually render under the pinned version. If a visual field is ignored, fix that renderer and its regression test, not QML or auth settings.

### 4. Acquire pinned upstream source without executing its installer

After execution approval, use an isolated directory under `$TMPDIR`; do not clone into the user's dirty repo or another Hermes profile. The dependency clone may use a detached checkout; this does NOT authorize a branch/checkout of the dotfiles repo.

```bash
git clone --no-checkout https://github.com/uiriansan/SilentSDDM.git "$TMPDIR/SilentSDDM"
git -C "$TMPDIR/SilentSDDM" fetch --depth=1 origin 8ba4a082409a65465b7221903e91cd4205cceb9c
git -C "$TMPDIR/SilentSDDM" checkout --detach 8ba4a082409a65465b7221903e91cd4205cceb9c
git -C "$TMPDIR/SilentSDDM" rev-parse HEAD
```

Expected invariant: HEAD equals the exact PIN. Inspect `LICENSE`, `configs/rei.conf`, `metadata.desktop`, `Main.qml`, fonts and components. Do not run `install.sh`; do not alter the upstream clone to implement our preferences. If the pin is no longer available, stop instead of changing it silently.

### 5. GREEN: stage runtime-only source and derived themes

Append this complete staging code to `apps/screen-themes/build.py`:

```python
def stage(repo, upstream, destination):
    repo, upstream, destination = map(Path, (repo, upstream, destination))
    base_config = (upstream / 'configs/rei.conf').read_text()
    metadata = (upstream / 'metadata.desktop').read_text()
    catalog = json.loads((repo / 'apps/screen-themes/catalog.json').read_text())
    if tuple(item['id'] for item in catalog) != IDS:
        raise ValueError('unexpected screen-theme catalog')
    for item in catalog:
        source = (repo / item['source']).resolve()
        source.relative_to(repo.resolve())
        if not source.is_file():
            raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    core = destination / 'silent-dotfiles-core'
    shutil.copytree(upstream, core, ignore=shutil.ignore_patterns(
        '.git', '.github', 'backgrounds', 'docs', 'install.sh', 'test.sh'))
    (core / 'backgrounds').mkdir()
    (core / '.dotfiles-managed').write_text(PIN + '\n')
    for item in catalog:
        target = destination / ('silent-dotfiles-' + item['id'])
        shutil.copytree(core, target, copy_function=os.link)
        asset = 'asset' + Path(item['source']).suffix.lower()
        shutil.copyfile(repo / item['source'], target / 'backgrounds' / asset)
        (target / 'configs/dotfiles.conf').write_text(compose(base_config, asset))
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read_string(metadata)
        parser['SddmGreeterTheme']['Name'] = 'Silent — ' + item['label']
        parser['SddmGreeterTheme']['ConfigFile'] = 'configs/dotfiles.conf'
        # Break the hardlink before modifying metadata belonging to one variant.
        (target / 'metadata.desktop').unlink()
        with (target / 'metadata.desktop').open('w') as handle:
            parser.write(handle)
    return destination

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--upstream', required=True, type=Path)
    parser.add_argument('--stage', required=True, type=Path)
    args = parser.parse_args()
    stage(args.repo, args.upstream, args.stage)
```

The complete Task 2 test file already includes the success-stage, missing-art and missing-upstream regressions. Run its staging methods before appending this production block (RED: missing stage function), then append the block and rerun the focused suite (GREEN). This is an incremental RED/GREEN slice; do not write staging code first and then temporarily delete it to manufacture RED evidence. Do not publish a partially generated stage directory after an exception: its location is disposable and must never be installed unless the builder exits 0.

Build the real stage with `--repo "$PWD" --upstream "$TMPDIR/SilentSDDM" --stage "$TMPDIR/silent-stage"`. Expected: four managed directories (core plus three variants), only our three still artworks, no downloaded video deployed. The source checkout may contain upstream videos; they do not become installed runtime assets.

### 6. RED/GREEN: install a deliberately narrow theme selector

Create `scripts/login-theme-select` with the following complete shell script, installed later as root:root 0755 at the fixed path. Unit tests must run with fake `id` returning a non-root UID first (expected rejection), then use a scratch-path transformed copy with fake theme folders to exercise allowed IDs and atomic config bytes. Tests must not write `/etc`, invoke real sudo/pkexec or restart services.

```sh
#!/bin/sh
set -eu
[ "$(id -u)" = 0 ] || { echo 'administrator authorization required' >&2; exit 1; }
[ "$#" = 1 ] || exit 2
case "$1" in anime-sea|moon-wreck|berserk) preset=$1 ;; *) exit 2 ;; esac
root=/usr/share/sddm/themes
config=/etc/sddm.conf.d
[ -f "$root/silent-dotfiles-$preset/.dotfiles-managed" ] || exit 1
[ -f "$root/silent-dotfiles-$preset/Main.qml" ] || exit 1
[ -f "$root/silent-dotfiles-$preset/configs/dotfiles.conf" ] || exit 1
[ -d "$config" ] || exit 1
umask 022
exec 9>/run/lock/dotfiles-login-theme.lock
flock 9
temp=$(mktemp "$config/.dotfiles-theme.XXXXXX")
trap 'rm -f -- "$temp"' EXIT HUP INT TERM
printf '[Theme]\nCurrent=silent-dotfiles-%s\n' "$preset" > "$temp"
chmod 0644 "$temp"
mv -f -- "$temp" "$config/90-dotfiles-screen-theme.conf"
```

Before creating the helper, append and run this complete regression class (RED: helper-missing assertion); then install its production source above and rerun (GREEN). The copied fixture transforms only fixed system paths to a TemporaryDirectory and fakes id; it never elevates privileges:

```python
import os
import shutil

class ScreenThemeRootHelper(unittest.TestCase):
    def setUp(self):
        source = ROOT / 'scripts/login-theme-select'
        self.assertTrue(source.is_file(), 'root selector is missing')
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.themes = self.root / 'themes'
        self.config = self.root / 'conf'
        self.bin = self.root / 'bin'
        self.config.mkdir()
        self.bin.mkdir()
        identity = self.bin / 'id'
        identity.write_text('#!/bin/sh\nprintf "%s\\n" "$TEST_UID"\n')
        identity.chmod(0o755)
        script = source.read_text().replace('/usr/share/sddm/themes', str(self.themes))
        script = script.replace('/etc/sddm.conf.d', str(self.config))
        script = script.replace('/run/lock/dotfiles-login-theme.lock', str(self.root / 'lock'))
        self.script = self.root / 'helper'
        self.script.write_text(script)
        for preset in ('anime-sea', 'moon-wreck', 'berserk'):
            folder = self.themes / ('silent-dotfiles-' + preset)
            (folder / 'configs').mkdir(parents=True)
            (folder / '.dotfiles-managed').write_text('fixture-pin')
            (folder / 'Main.qml').write_text('fixture')
            (folder / 'configs/dotfiles.conf').write_text('fixture')
        self.selected = self.config / '90-dotfiles-screen-theme.conf'
        self.selected.write_text('[Theme]\nCurrent=before\n')

    def invoke(self, args, uid='0'):
        env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'], TEST_UID=uid)
        return subprocess.run(['/bin/sh', str(self.script), *args], env=env,
                              text=True, capture_output=True)

    def test_nonroot_and_invalid_inputs_do_not_change_config(self):
        before = self.selected.read_bytes()
        for args, uid in [(['anime-sea'], '1000'), (['../x'], '0'),
                          (['anime-sea;touch injected'], '0'), ([], '0'),
                          (['anime-sea', 'extra'], '0')]:
            self.assertNotEqual(self.invoke(args, uid).returncode, 0)
            self.assertEqual(self.selected.read_bytes(), before)

    def test_allowlisted_selection_has_exact_bytes_and_mode(self):
        result = self.invoke(['anime-sea'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.selected.read_text(), '[Theme]\nCurrent=silent-dotfiles-anime-sea\n')
        self.assertEqual(self.selected.stat().st_mode & 0o777, 0o644)
        self.assertEqual(list(self.config.glob('.dotfiles-theme.*')), [])

    def test_incomplete_theme_is_rejected_without_changing_selection(self):
        marker = self.themes / 'silent-dotfiles-berserk/.dotfiles-managed'
        marker.unlink()
        before = self.selected.read_bytes()
        self.assertNotEqual(self.invoke(['berserk']).returncode, 0)
        self.assertEqual(self.selected.read_bytes(), before)
```

Negative acceptance cases: `../x`, `anime-sea;command`, missing theme/marker, extra arguments, nonroot UID. Assert existing config unchanged on every rejection and unknown sections elsewhere are untouched. The only privileged write permitted by this helper is its own drop-in/lock/temp file; it never accepts source paths, wallpaper paths, code, arbitrary INI fields or service actions. No passwordless authorization policy.

### 7. RED/GREEN: minimal user-side picker and failure semantics

Create `apps/screen-themes/app.py` as a cohesive executable/controller, not a GTK application. Implement the following exact public operations before adding a wrapper:

- `list`: show `anime-sea`, `moon-wreck`, `berserk` labels in catalog order.
- `pick` (default): show those three labels plus **Edit lock layout…** and **Lock screen settings…** using `noctalia dmenu -p 'Login & Lock Themes'`; Escape/empty result exits 0 without writes.
- `apply <id>`: validate ID first, resolve the root-owned installed artwork under `silent-dotfiles-<id>/backgrounds/asset.<suffix>`, check Noctalia IPC responds, read current lock wallpaper, invoke `pkexec /usr/local/libexec/dotfiles-login-theme-select <id>` with an argument list, then call `noctalia msg config-set lockscreen.wallpaper <quoted TOML string>`. `json.dumps(path)` supplies a valid quoted TOML basic string for these paths. Read back BOTH SDDM drop-in and native lock wallpaper before reporting success.
- `preview <id>`: invoke `sddm-greeter-qt6 --test-mode --theme <installed-theme-directory>` with `QT_IM_MODULE=qtvirtualkeyboard`, `QML2_IMPORT_PATH=<installed-core>/components/`; no sudo and no service commands.
- `layout`: `noctalia msg lockscreen-widgets-edit` (native unlocked preview/editor, no actual lock).
- `settings`: `noctalia msg settings-open` (supported; navigate to Lock Screen in the native window).

Use this complete controller (the settings action deliberately uses the verified generic settings-open command rather than guessing a section context):

```python
"""Native Noctalia picker for installed login/lock artwork; no privileged writes."""
import argparse
import configparser
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

IDS = ('anime-sea', 'moon-wreck', 'berserk')
THEME_ROOT = Path('/usr/share/sddm/themes')
SELECTED = Path('/etc/sddm.conf.d/90-dotfiles-screen-theme.conf')
HELPER = '/usr/local/libexec/dotfiles-login-theme-select'
CATALOG = json.loads((Path(__file__).parent / 'catalog.json').read_text())

def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs)

def get_value(path):
    return tomllib.loads('value = ' + run(['noctalia', 'msg', 'config-get', path]).stdout)['value']

def set_value(path, value):
    run(['noctalia', 'msg', 'config-set', path, json.dumps(value)])

def theme_dir(preset):
    if preset not in IDS:
        raise ValueError('unknown screen-theme preset')
    return THEME_ROOT / ('silent-dotfiles-' + preset)

def system_selection():
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(SELECTED)
    return parser.get('Theme', 'Current', fallback='')

def apply_theme(preset):
    directory = theme_dir(preset)
    item = next(item for item in CATALOG if item['id'] == preset)
    asset = directory / 'backgrounds' / ('asset' + Path(item['source']).suffix.lower())
    if not asset.is_file():
        raise FileNotFoundError(asset)
    get_value('lockscreen.wallpaper')  # Fail before privilege escalation if the shell is unavailable.
    run(['pkexec', HELPER, preset])  # Cancellation exits without touching user preferences.
    try:
        set_value('lockscreen.wallpaper', str(asset))
        if get_value('lockscreen.wallpaper') != str(asset):
            raise RuntimeError('native wallpaper readback differs')
        if system_selection() != 'silent-dotfiles-' + preset:
            raise RuntimeError('system theme readback differs')
    except (subprocess.CalledProcessError, OSError, ValueError, RuntimeError) as error:
        print('Login theme changed; lock screen update/verification failed: ' + str(error), file=sys.stderr)
        return 1
    print('Theme selected: ' + preset + '. Lock wallpaper is saved; login uses it at the next greeter.')
    return 0

def preview(preset):
    directory = theme_dir(preset)
    env = dict(os.environ, QT_IM_MODULE='qtvirtualkeyboard',
               QML2_IMPORT_PATH=str(THEME_ROOT / 'silent-dotfiles-core/components'))
    return subprocess.run(['sddm-greeter-qt6', '--test-mode', '--theme', str(directory)],
                          env=env, check=True).returncode

def pick():
    actions = {item['label']: ('apply', item['id']) for item in CATALOG}
    actions.update({'Edit lock layout…': ('layout', None), 'Lock screen settings…': ('settings', None)})
    try:
        result = run(['noctalia', 'dmenu', '-p', 'Login & Lock Themes (login is system-wide)'],
                     input='\n'.join(actions) + '\n')
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return 0  # User dismissed the chooser.
        raise
    chosen = result.stdout.strip()
    if not chosen:
        return 0
    if chosen not in actions:
        raise ValueError('picker returned an unknown action')
    action, preset = actions[chosen]
    return dispatch(action, preset)

def dispatch(action, preset=None):
    if action == 'pick':
        return pick()
    if action == 'list':
        for item in CATALOG:
            print(item['id'] + '\t' + item['label'])
        return 0
    if action == 'apply':
        return apply_theme(preset)
    if action == 'preview':
        return preview(preset)
    if action == 'layout':
        run(['noctalia', 'msg', 'lockscreen-widgets-edit'])
        return 0
    if action == 'settings':
        run(['noctalia', 'msg', 'settings-open'])
        return 0
    raise ValueError('unknown action')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='pick',
                        choices=('pick', 'list', 'apply', 'preview', 'layout', 'settings'))
    parser.add_argument('preset', nargs='?', choices=IDS)
    args = parser.parse_args()
    if args.action in ('apply', 'preview') and args.preset is None:
        parser.error('apply/preview requires a preset ID')
    try:
        return dispatch(args.action, args.preset)
    except (subprocess.CalledProcessError, OSError, ValueError) as error:
        print('Theme selection failed: ' + str(error), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
```

Do NOT quietly report full success if the system selection succeeds but Noctalia's write/readback fails. Report **"Login theme changed; lock screen update/verification failed"** and offer retry with the same preset. Do not claim the previous lock preference was automatically restored: a write may succeed before its readback fails. Avoid a speculative cross-process transaction/automatic rollback that could overwrite another user's newer system selection. If pkexec is cancelled, do not alter the user wallpaper. The installed SDDM preset is the authoritative system selection; Noctalia is the authoritative per-user lock selection—no duplicate selected-theme JSON file.

Write the following complete controller regression class before implementing app.py. Run its focused methods first (RED: controller missing), then implement the controller above (GREEN). These are subprocess fixtures, not claims about a live pkexec/Noctalia result:

```python
# Append to tests/python/test_screen_themes.py; these imports are standard library.
from contextlib import redirect_stderr
import io
from unittest.mock import patch
import subprocess

class ScreenThemeController(unittest.TestCase):
    def setUp(self):
        path = APP / 'app.py'
        self.assertTrue(path.is_file(), 'screen-theme controller is missing')
        spec = importlib.util.spec_from_file_location('screen_theme_controller', path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.module.THEME_ROOT = self.root / 'themes'
        self.module.SELECTED = self.root / 'selected.conf'
        self.old = '/old-lock.png'
        for item in self.module.CATALOG:
            target = self.module.theme_dir(item['id']) / 'backgrounds'
            target.mkdir(parents=True)
            (target / ('asset' + Path(item['source']).suffix.lower())).write_bytes(b'fixture')

    def fake_run(self, args, **kwargs):
        if args[0] == 'pkexec':
            self.module.SELECTED.write_text('[Theme]\nCurrent=silent-dotfiles-' + args[-1] + '\n')
        return subprocess.CompletedProcess(args, 0, '')

    def test_invalid_id_has_no_process_side_effect(self):
        with patch.object(self.module, 'run') as runner:
            with self.assertRaises(ValueError):
                self.module.apply_theme('../escape')
        runner.assert_not_called()

    def test_picker_cancel_has_no_write(self):
        with patch.object(self.module, 'run', return_value=subprocess.CompletedProcess([], 0, '')) as runner:
            self.assertEqual(self.module.pick(), 0)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(runner.call_args.args[0][:2], ['noctalia', 'dmenu'])

    def test_picker_escape_exit_is_not_an_error(self):
        with patch.object(self.module, 'run', side_effect=subprocess.CalledProcessError(1, 'dmenu')):
            self.assertEqual(self.module.pick(), 0)

    def test_cancelled_authorization_never_changes_user_wallpaper(self):
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value') as setter, \
             patch.object(self.module, 'run', side_effect=subprocess.CalledProcessError(126, 'pkexec')):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.apply_theme('anime-sea')
        setter.assert_not_called()

    def test_success_requires_both_readbacks_and_fixed_privilege_argv(self):
        asset = str(self.module.theme_dir('anime-sea') / 'backgrounds/asset.png')
        with patch.object(self.module, 'get_value', side_effect=[self.old, asset]), \
             patch.object(self.module, 'set_value') as setter, \
             patch.object(self.module, 'run', side_effect=self.fake_run) as runner:
            self.assertEqual(self.module.apply_theme('anime-sea'), 0)
        setter.assert_called_once_with('lockscreen.wallpaper', asset)
        runner.assert_called_once_with(['pkexec', self.module.HELPER, 'anime-sea'])

    def test_failed_lock_update_is_reported_as_partial(self):
        error = io.StringIO()
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value', side_effect=RuntimeError('fixture failure')), \
             patch.object(self.module, 'run', side_effect=self.fake_run), redirect_stderr(error):
            self.assertEqual(self.module.apply_theme('anime-sea'), 1)
        self.assertIn('Login theme changed; lock screen update/verification failed', error.getvalue())
        self.assertEqual(self.module.system_selection(), 'silent-dotfiles-anime-sea')

    def test_wrong_wallpaper_readback_never_reports_success(self):
        with patch.object(self.module, 'get_value', return_value=self.old), \
             patch.object(self.module, 'set_value'), \
             patch.object(self.module, 'run', side_effect=self.fake_run), redirect_stderr(io.StringIO()):
            self.assertEqual(self.module.apply_theme('anime-sea'), 1)

    def test_preview_and_editor_never_use_privilege_or_lock(self):
        with patch.object(self.module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as runner:
            self.assertEqual(self.module.preview('anime-sea'), 0)
        args = runner.call_args.args[0]
        self.assertEqual(args[:2], ['sddm-greeter-qt6', '--test-mode'])
        self.assertNotIn('shell', runner.call_args.kwargs)
        with patch.object(self.module, 'run') as runner:
            self.assertEqual(self.module.dispatch('layout'), 0)
        runner.assert_called_once_with(['noctalia', 'msg', 'lockscreen-widgets-edit'])

    def test_values_are_toml_quoted_without_a_shell(self):
        with patch.object(self.module, 'run') as runner:
            self.module.set_value('lockscreen.wallpaper', '/path with spaces/art.png')
        argv = runner.call_args.args[0]
        self.assertEqual(json.loads(argv[-1]), '/path with spaces/art.png')
        self.assertEqual(argv[:4], ['noctalia', 'msg', 'config-set', 'lockscreen.wallpaper'])
```

Additional acceptance cases to retain when editing the controller: picker cancel/no subprocess writes; invalid ID/no pkexec; cancelled pkexec/no config-set; correct absolute argv/no shell=True; successful two-target readback; wrong readback/failure status; Noctalia failure after system success/explicit partial report; preview/no privilege or systemctl; native editor action/no lock. Use `unittest.mock` only at subprocess/privilege boundaries; keep rendering/path checks real. Add complete tests for each branch, not snapshots of pretend successful command output presented as live evidence.

### 8. RED/GREEN: native Noctalia visual defaults, not auth replacement

Create `noctalia/.config/noctalia/lockscreen.toml` exactly:

```toml
# Native Noctalia 5.7 lock visuals. Authentication policy stays in its existing owner.
[lockscreen]
blurred_desktop = false
blur_intensity = 0.08
tint_intensity = 0.22
tint_color = "surface"
transition = ["fade"]
transition_duration = 300.0
```

Append and run this test before creating the visual file (RED: missing file), then create the TOML and rerun (GREEN). `tomllib` is imported by the controller test additions; also add `import tomllib` at the top of the test module so this class runs independently:

```python
class NativeLockVisuals(unittest.TestCase):
    def test_visual_defaults_do_not_modify_authentication(self):
        path = ROOT / 'noctalia/.config/noctalia/lockscreen.toml'
        self.assertTrue(path.is_file(), 'native lock visuals are missing')
        data = tomllib.loads(path.read_text())
        self.assertEqual(set(data), {'lockscreen'})
        self.assertEqual(set(data['lockscreen']), {
            'blurred_desktop', 'blur_intensity', 'tint_intensity',
            'tint_color', 'transition', 'transition_duration',
        })
        self.assertFalse(data['lockscreen']['blurred_desktop'])
        self.assertEqual(data['lockscreen']['transition'], ['fade'])
        hypr = (ROOT / 'hypr/.config/hypr/hyprland.lua').read_text()
        self.assertIn('hl.bind(mainMod .. " + Escape",      noc "session lock")', hypr)
```

Test with tomllib that this file contains only the listed visual keys, no `enabled`, `allow_empty_password`, `fingerprint`, `grace_period_seconds`, `lock_before_suspend` or PAM settings. Test that the existing Super+Escape binding remains unchanged. Run `noctalia config validate <file>`; require no ERROR **and no WARN** in its output.

Live state overrides declarative defaults: the first-run setup must explicitly apply these six visual keys with IPC, after a selective backup, rather than claiming the new TOML will win over existing GUI state. Use the same TOML-quoting helper as Task 7. Do not edit/overwrite all of `.local/state/noctalia/settings.toml` or copy a VM's state into this repo.

### 9. One-time layout customization using supported native controls

First capture selective backups of `config-get lockscreen` and `config-get lockscreen_widgets` to user-local state (`$XDG_STATE_HOME/dotfiles-screen-themes/before-lockscreen.toml` and `before-widgets.toml`), only if those backups don't already exist. No secrets/full config export is needed.

Use `dotfiles-screen-theme layout` to open the native preview. For each existing enabled login box:
- Keep it enabled; preserve keyboard layout/Caps Lock/unlock controls.
- Move to the left third, using native editor handles (login boxes are not freely resizable in this version). Keep its actual width and clamp its center so the entire box fits inside the monitor.
- In the inspector set background opacity **0.88**, radius **12**; keep theme role `surface_container`.
- Proposed minimal initial styling: turn off weather/media in the login box; retain session/power controls and Caps Lock. Disable the separate visualizer/media widgets only after showing the user the preview; do not delete those saved widget definitions.
- Place the existing clock left-above the login panel, keeping the artwork subject unobscured. For a new output with no clock, add a native clock using the editor; do not assume `output="FALLBACK"` has undocumented meaning for ordinary widgets.

Do not hardcode DP-3-only layouts into a fresh-install config. Use `placement_width/height` from native editor state when documenting placement; record reference proportions in `docs/LOGIN-AND-LOCK.md`, and verify the fallback login box remains available. Preserve per-monitor user configuration outside the lock layout.

This is a deliberate one-time native customization checkpoint, not code to duplicate the shell's widget editor. Subsequent preset changes touch only wallpaper. The picker exposes the same native editor whenever the user wants to move controls again.

### 10. RED/GREEN: launcher integration without new shortcuts

Create Stow package `screen-themes` using the same **realpath-to-repo resolution pattern** as `keymap-sheet/.local/bin/dotfiles-keymaps`; its wrapper must execute `/usr/bin/python3 -B <repo>/apps/screen-themes/app.py "$@"` and default to `pick`. Do not put importable helper files into `.local/bin`.

Exact wrapper content (mark it executable):

```sh
#!/bin/sh
self=$(readlink -f -- "$0") || exit 1
repo=$(dirname -- "$(dirname -- "$(dirname -- "$(dirname -- "$self")")")")
app="$repo/apps/screen-themes/app.py"
if [ ! -f "$app" ]; then
    printf '%s\n' 'Login & Lock Themes: repo source is missing; restow screen-themes from the repo root.' >&2
    exit 1
fi
exec /usr/bin/python3 -B "$app" "$@"
```

Desktop entry at `screen-themes/.local/share/applications/dotfiles-screen-themes.desktop`:

```ini
[Desktop Entry]
Type=Application
Name=Login & Lock Themes
Comment=Choose anime artwork for login and locking, or edit the native lock layout
Exec=dotfiles-screen-theme pick
Icon=preferences-desktop-theme
Terminal=false
Categories=Settings;
Keywords=anime;login;lock;theme;SDDM;Noctalia;
```

Tests: desktop-file-validate succeeds; wrapper resolves through Stow symlink to the repo; bare desktop Exec works with the existing uwsm session PATH contract (do not regress that launcher fix); `list` runs with display unset and no writes. Add `screen-themes` to desktop STOW_PACKAGES only, not WSL.

Before applying: `stow -n -v --target=/home/user screen-themes noctalia`. Expected: only intended new links, no conflicts. Then apply Stow and read back the wrapper/config link targets. Do not use --adopt or replace real files on conflict.

### 11. RED/GREEN: bootstrap install phase, no activation side effects

Add desktop packages `sddm`, `qt6-svg`, `qt6-virtualkeyboard`, `qt6-multimedia-ffmpeg`, `qt6-imageformats`, `rsync`, `polkit` only if not already declared by a shared/desktop manifest. Use system font fallback or install the bundled RedHatDisplay fonts through the phase; verify the selected font actually exists before preview. Do not reinstall another browser/terminal or add an AUR helper solely for this theme.

In `scripts/bootstrap/phases/login.fish`, implement `phase_login` with this exact operation order:
1. Desktop guard; log `Phase: login theme assets`.
2. Under dry-run, print the pinned acquire/build/install commands and return without creating cache/stage directories, fetching source, invoking pkexec or writing `/etc`.
3. Acquire the fixed PIN into a cache under `${XDG_CACHE_HOME:-$HOME/.cache}/dotfiles/SilentSDDM/<PIN>`; verify `git rev-parse HEAD`. Reuse only a cache already at PIN. Do not run an updater or upstream install.sh.
4. Build a new stage directory under `$TMPDIR`; call the Task 5 builder. On nonzero status stop before sudo/copying.
5. For each of the four exact `silent-dotfiles-*` destination directories: if it exists without `.dotfiles-managed`, refuse to overwrite; otherwise install runtime using `sudo rsync -aH --delete --chown=root:root --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r <stage-theme>/ <exact-destination>/`. Never run --delete on `/usr/share/sddm/themes/` itself. Ensure root ownership and directory/file traversal/readability by the sddm user. Retain licenses. No symlinks into HOME/FILES.
6. Install bundled font files with 0644 and font directories 0755, then refresh font cache only if font bytes changed; do not copy all of upstream into `/usr/share/fonts` blindly.
7. Install selector helper root:root 0755 and create `/etc/sddm.conf.d` if absent.
8. Install `/etc/sddm.conf.d/80-dotfiles-silent.conf` exactly:

```ini
[General]
InputMethod=qtvirtualkeyboard
GreeterEnvironment=QML2_IMPORT_PATH=/usr/share/sddm/themes/silent-dotfiles-core/components/,QT_IM_MODULE=qtvirtualkeyboard
```

9. If `90-dotfiles-screen-theme.conf` is absent, call the helper with `anime-sea`; if it already holds a valid managed preset, preserve it. Never reset the user's selection on every bootstrap. Invalid/unmanaged existing selection is a conflict requiring review, not permission to overwrite.
10. Clean only this invocation's temporary stage; do not touch services/DM alias or user settings. Display instructions for the explicit `loginactivate` gate.

Mock tests in `tests/fish/test_login.fish` must cover default/dry-run/WSL/no writes, failed build/no install, unmarked destination/no overwrite, preserved valid selection, invalid existing selection/refusal and **no systemctl in phase_login**. Stub sudo/git/rsync/builder at process boundaries; never run package operations in tests.

Use this complete phase body in `scripts/bootstrap/phases/login.fish`. Keep the detailed preflight/visual checkpoints above; this function is not a substitute for them. A failed stage is retained in scratch for diagnosis, not copied into system paths.

```fish
function phase_login
    test $PROFILE = desktop; or return 0
    log_info 'Phase: login theme assets'
    set -l pin 8ba4a082409a65465b7221903e91cd4205cceb9c
    if test $DOTFILES_DRY_RUN -eq 1
        log_info "would acquire SilentSDDM at $pin, build and install four managed runtime directories"
        log_info 'would install root-owned selector, Qt environment and first-install Anime Sea selection'
        log_info 'display-manager activation is separate: --only loginactivate'
        return 0
    end
    set -l cachehome $HOME/.cache
    set -q XDG_CACHE_HOME; and set cachehome $XDG_CACHE_HOME
    set -l upstream $cachehome/dotfiles/SilentSDDM/$pin
    if not test -d $upstream/.git
        run mkdir -p (dirname $upstream); or return 1
        run git clone --no-checkout https://github.com/uiriansan/SilentSDDM.git $upstream; or return 1
        run git -C $upstream fetch --depth=1 origin $pin; or return 1
        run git -C $upstream checkout --detach $pin; or return 1
    end
    if test "$(git -C $upstream rev-parse HEAD)" != $pin
        log_error 'cached SilentSDDM pin differs; refusing installation'
        return 1
    end
    set -l work (mktemp -d "$TMPDIR/dotfiles-login.XXXXXXXX"); or return 1
    /usr/bin/python3 -B $REPO_ROOT/apps/screen-themes/build.py --repo $REPO_ROOT --upstream $upstream --stage $work/themes
    or return 1  # Keep a failed scratch stage for diagnosis; never publish it.
    set -l root /usr/share/sddm/themes
    set -l names silent-dotfiles-core silent-dotfiles-anime-sea silent-dotfiles-moon-wreck silent-dotfiles-berserk
    for name in $names
        set -l dest $root/$name
        if test -L $dest; or begin; test -e $dest; and not test -f $dest/.dotfiles-managed; end
            log_error "unmanaged or linked destination: $dest"
            return 1
        end
    end
    set -l selection /etc/sddm.conf.d/90-dotfiles-screen-theme.conf
    if test -f $selection; and not grep -Eq '^Current=silent-dotfiles-(anime-sea|moon-wreck|berserk)$' $selection
        log_error 'existing selection is not a managed preset; refusing installation'
        return 1
    end
    set -l backup /var/lib/dotfiles-screen-themes/backup
    if not sudo test -f $backup/complete
        run sudo install -d -m0700 $backup; or return 1
        for original in /etc/greetd/config.toml /etc/sddm.conf /etc/sddm.conf.d /etc/systemd/system/display-manager.service
            if test -e $original; or test -L $original
                run sudo cp -a --parents -- $original $backup/; or return 1
            end
        end
        run sudo touch $backup/complete; or return 1
    end
    for name in $names
        run sudo install -d -m0755 $root/$name; or return 1
        run sudo rsync -aH --delete --chown=root:root --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r $work/themes/$name/ $root/$name/
        or return 1
    end
    if test -d $work/themes/silent-dotfiles-core/fonts
        run sudo install -d -m0755 /usr/local/share/fonts/dotfiles-silent; or return 1
        set -l fontchanges (sudo rsync -aci --chown=root:root --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r --include='*/' --include='*.ttf' --include='*.otf' --exclude='*' $work/themes/silent-dotfiles-core/fonts/ /usr/local/share/fonts/dotfiles-silent/)
        or return 1
        if test (count $fontchanges) -gt 0
            run sudo fc-cache -f /usr/local/share/fonts/dotfiles-silent; or return 1
        end
    end
    run sudo install -Dm0755 -o root -g root $REPO_ROOT/scripts/login-theme-select /usr/local/libexec/dotfiles-login-theme-select
    or return 1
    run sudo install -d -m0755 /etc/sddm.conf.d; or return 1
    printf '%s\n' '[General]' 'InputMethod=qtvirtualkeyboard' 'GreeterEnvironment=QML2_IMPORT_PATH=/usr/share/sddm/themes/silent-dotfiles-core/components/,QT_IM_MODULE=qtvirtualkeyboard' >$work/environment.conf
    run sudo install -m0644 -o root -g root $work/environment.conf /etc/sddm.conf.d/80-dotfiles-silent.conf
    or return 1
    if not test -f $selection
        run sudo /usr/local/libexec/dotfiles-login-theme-select anime-sea; or return 1
    end
    rm -rf -- $work
    log_ok 'login theme assets installed; no display-manager services changed'
end
```

Wire the `login` module in `bootstrap.fish`; insert `login` after `prune` in the desktop phase list. Add its mocked Fish test sentinel to `tests/run_all.sh`. Update the exact expected desktop sequence in `tests/test_bootstrap.fish` in the same green slice; WSL sequence stays unchanged.

### 12. Preview Anime Sea on both surfaces before multiplying approvals

Install dependencies/assets with the user-run sudo handoff generated by the implementation; the agent cannot type a password. Gather a log in scratch and read it back. Do not enable SDDM yet.

Run as the normal desktop user:

```bash
dotfiles-screen-theme preview anime-sea
dotfiles-screen-theme layout
```

Preview one at a time, close only test windows, and inspect screenshots via Hyprland+grim per `hyprland-app-screenshot`. Test-mode credentials must be fake; never type the user's password into a screenshot/test harness. Native layout editor is unlocked and can preview the lock composition without locking the session.

Verify subject unobscured, clock and input readable, no stretching, login error/control states legible; record 3440×1440 DP-3 and 3840×2160 HDMI-A-1 crops and a 1920×1080 fallback. These are declared/native placement sizes from current config, not measurements of rendered widgets during this plan. Preview other resolutions in a disposable nested/VM session if a host display cannot safely be resized.

**Visual checkpoint:** user approves Anime Sea on both surfaces. If not, change only local config composition/layout; do not fork QML. Then preview Moon Wreck and Berserk with the same acceptance checks, including aggressive 16:9 center crops. Full gate before continuing.

### 13. RED/GREEN: explicit next-boot activation phase

Add `loginactivate` to desktop PHASES immediately after `login` and to OPT_IN_PHASES. Source the function from `scripts/bootstrap/phases/login.fish`. Do not add to WSL. Tests must assert it is skipped during ordinary bootstrap and that activation never contains `--now`, `restart`, `start`, `stop`, reboot or package removal.

`phase_loginactivate` must:
- Verify SDDM, all generated configs/assets and helper are installed; check Current is one of the three managed presets and no later `/etc/sddm.conf` entry overrides it. SDDM reads its main conf in addition to drop-ins: inspect effective precedence before declaring success.
- Require existing display-manager alias to be greetd or already sddm; refuse an unexpected third manager.
- Save original `/etc/greetd/config.toml`, exact DM alias/enablement state and any pre-existing SDDM configs under `/var/lib/dotfiles-screen-themes/backup/`, root-only; never overwrite the original backup on repeated runs.
- If already enabled for sddm with matching config, report no-op.
- Execute only these service changes after the checks, using existing `run` so --dry-run remains nonmutating:

```fish
run sudo systemctl disable greetd.service; or return 1
if not run sudo systemctl enable --force sddm.service
    run sudo systemctl enable --force greetd.service
    return 1
end
```

- Read back `display-manager.service` and enabled states. Explicitly report **greetd remains the active manager for this current session; SDDM takes effect on the next user-approved reboot**.

Append this complete activation function to the same phase file after adding its RED opt-in/service-safety tests:

```fish
function phase_loginactivate
    test $PROFILE = desktop; or return 0
    log_info 'Phase: next-boot SDDM activation'
    if test $DOTFILES_DRY_RUN -eq 1
        log_info 'would validate installed themes, root backup and effective SDDM selection'
        run sudo systemctl disable greetd.service
        run sudo systemctl enable --force sddm.service
        return 0
    end
    if not command -q sddm; or not sudo test -f /var/lib/dotfiles-screen-themes/backup/complete
        log_error 'install login assets and recovery backup first'
        return 1
    end
    for name in core anime-sea moon-wreck berserk
        set -l folder /usr/share/sddm/themes/silent-dotfiles-$name
        if not test -f $folder/Main.qml; or not test -f $folder/.dotfiles-managed
            log_error "incomplete theme: $folder"
            return 1
        end
    end
    # Main /etc/sddm.conf wins over drop-ins. Refuse any [Theme] Current there.
    if test -f /etc/sddm.conf
        /usr/bin/python3 -c 'import configparser,sys; c=configparser.ConfigParser(interpolation=None); c.read("/etc/sddm.conf"); sys.exit(1 if c.has_option("Theme","Current") else 0)'
        or begin
            log_error 'review /etc/sddm.conf Theme.Current before activation'
            return 1
        end
    end
    if not grep -Eq '^Current=silent-dotfiles-(anime-sea|moon-wreck|berserk)$' /etc/sddm.conf.d/90-dotfiles-screen-theme.conf
        log_error 'no valid managed selection'
        return 1
    end
    /usr/bin/python3 -c 'import configparser,pathlib,sys; c=configparser.ConfigParser(interpolation=None); files=sorted(pathlib.Path("/usr/lib/sddm/sddm.conf.d").glob("*.conf"))+sorted(pathlib.Path("/etc/sddm.conf.d").glob("*.conf")); c.read([str(p) for p in files]+["/etc/sddm.conf"]); wanted=configparser.ConfigParser(interpolation=None); wanted.read("/etc/sddm.conf.d/90-dotfiles-screen-theme.conf"); sys.exit(0 if c.get("Theme","Current",fallback="")==wanted.get("Theme","Current") and "silent-dotfiles-core/components/" in c.get("General","GreeterEnvironment",fallback="") else 1)'
    or begin
        log_error 'a later SDDM config overrides the managed theme/environment'
        return 1
    end
    set -l manager (readlink -f /etc/systemd/system/display-manager.service)
    if string match -q '*/sddm.service' -- $manager
        log_skip 'SDDM already selected for next boot'
        return 0
    end
    if not string match -q '*/greetd.service' -- $manager
        log_error 'unexpected display manager; refusing activation'
        return 1
    end
    run sudo systemctl disable greetd.service; or return 1
    if not run sudo systemctl enable --force sddm.service
        run sudo systemctl enable --force greetd.service
        return 1
    end
    set -l selected (readlink -f /etc/systemd/system/display-manager.service)
    if not string match -q '*/sddm.service' -- $selected
        run sudo systemctl enable --force greetd.service
        log_error 'display-manager alias readback failed; restored greetd boot selection'
        return 1
    end
    log_ok 'SDDM selected for next boot; the current greetd session was not stopped'
end
```

In tests use fake systemctl and a scratch alias/backup store; cover an enable failure restoring greetd. Never claim service alias changes are atomic or risk-free. The initial activation command to hand the user is:

```fish
./bootstrap.fish --profile desktop --only loginactivate
```

For a fresh desktop installation, document `./bootstrap.fish --profile desktop --with loginactivate`: it provisions normally and explicitly opts into SDDM on the next boot. Ordinary reruns never activate an alternative manager implicitly.

### 14. Authentication, recovery and fresh-install acceptance

Use a disposable VM/snapshot to test the display-manager switch and rollback before changing the host boot target. The VM must use the same assets/config/dependencies, not a simplified theme. Do not commit VM-generated Noctalia state.

User performs real login/reboot only after agreeing to it:
- At SDDM, select **Hyprland (uwsm-managed)** and sign in. No autologin. Verify wrong password produces a readable failure without a crash, then correct login works (avoid repeated failures/lockouts).
- Confirm Noctalia, uwsm environment/PATH, theme pipeline and gnome-keyring behavior still work; default PAM package configuration may differ from greetd, so do not promise keyring unlock until exercised.
- User presses existing Super+Escape; verify native lock/authentication and monitor coverage. Test suspend/resume locking with user approval; this is not covered by SDDM test mode.
- Confirm keyboard layout and Caps Lock indications; DP-3, HDMI-A-1, disconnected/reconnected monitor, and fallback output remain usable. No monitor may expose unlocked content due to a theme choice.
- Change Anime Sea → Moon Wreck → Berserk via the launcher. Expected: administrator prompt for system change, native lock wallpaper readback follows, next greeter uses selected variant. No automatic logout or restart. Changing artwork while the SDDM greeter is already displayed is not promised to hot-reload it.
- Cancel the privilege prompt; verify neither lock preference nor system selection changes.

Recovery from a working TTY if the new greeter fails:

```bash
sudo systemctl disable sddm.service
sudo systemctl enable --force greetd.service
```

Then the user reboots when ready. Keep the original greetd config/packages installed. Restore backed-up SDDM files/alias only from the recorded before-image if the starting system differed; do not blindly remove all of `/etc/sddm.conf.d` or modify PAM. Theme/layout rollback restores only this task's selected lock keys from the selective backup, not the entire current Noctalia state.

### 15. Documentation and final green checkpoint

Write `docs/LOGIN-AND-LOCK.md` with:
- Login versus session-lock distinction, installed paths and source PIN/license.
- Day-to-day: launcher → choose preset → approve system prompt; **Super+Escape** locks; picker → **Edit lock layout…** uses native editor.
- CLI commands `dotfiles-screen-theme list`, `pick`, `apply anime-sea`, `preview anime-sea`, `layout`.
- How to add a preset: new reviewed local asset/catalog entry, update fixed ID allowlist/helper/tests, rebuild install with `--only login`; a new login image must be copied to root-readable storage, not linked from HOME.
- Difference between declarative TOML and state overrides; no misleading edits to legacy JSON.
- Static artwork and Noctalia/native palette scope, admin prompts, next-greeter timing and rollback.
- Fresh-install command with explicit `--with loginactivate` and root/TTY requirements.

Update README bootstrap phase/data/launcher references and `docs/FRESH-INSTALL-DESKTOP.md`. Run:

```bash
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_screen_themes
./tests/run_all.sh
fish -n scripts/bootstrap/phases/login.fish
fish_indent --check scripts/bootstrap/phases/login.fish tests/fish/test_login.fish
desktop-file-validate screen-themes/.local/share/applications/dotfiles-screen-themes.desktop
git diff --check
```

Record real totals/statuses, not estimates. The full gate and focused mocks prove code/config behavior; screenshots prove visual acceptance; actual reboot/login/lock/suspend prove security/session integration. Do not substitute one for another. Commit only if separately authorized, and only reviewed paths after all relevant gates; no `git add .` in this dirty tree.

## Risks and explicit stopping conditions

- **Login migration is not cosmetic-only.** SDDM service/PAM/session startup can fail even if QML preview works. Stop before activation if VM, TTY or preview requirements fail.
- **No live restart:** `systemctl restart display-manager`, `enable --now`, stopping greetd or starting a second DM while the session is running are forbidden by this plan.
- **Home/FILES availability:** the greeter account may not traverse the user's home or mount FILES early. All runtime QML/fonts/images must be copied to root-readable system storage; do not rely on Stow links for SDDM.
- **Privilege boundary:** standard authenticated pkexec only. Root helper has a closed ID allowlist, uses root-owned code/assets, and never imports user-writable Python modules or interpolates shell commands. Do not add a blanket Polkit/sudo exemption to make theme switching smoother.
- **Multiple users:** login theme is system-wide, lock theme is per-user. Selection affects everyone's next greeter; make this explicit in the picker prompt/notification.
- **Partial success:** system theme and user lock setting are different stores. Report split outcomes and offer retry; never claim a transaction or silently revert another user's system selection.
- **State precedence:** Noctalia GUI/IPC overrides can beat our new source TOML. Apply visual defaults selectively once; repeated preset selection must not reset widget arrangement/auth policy/global theme.
- **Existing Noctalia Greeter auto-sync:** inspect `shell.greeter_sync.auto_sync`; if true, propose disabling only that obsolete auto-sync after backup because the active greeter is migrating. Do not remove its installed packages or change unrelated hooks. If false, leave it unchanged.
- **Fonts and artwork:** inspect installed RedHatDisplay font availability, preserve upstream license; do not assume bundled background credits give rights to redistribute arbitrary anime media. Existing local images are sufficient.
- **Monitor crop/readability:** ultrawide artwork can lose subjects on 16:9. Approval screenshots, not filename/style assumptions, decide whether each preset is acceptable.
- **Scope deliberately excluded:** video wallpapers, animation toggles per preset, custom GTK settings app, remote wallpaper gallery, automatic root palette sync, QML fork, auth redesign, Neovim work and unrelated app pruning.

## Plan-turn verification status

Only read-only host/source/web inspection, artwork viewing and in-memory syntax checks were performed. No package installation, previews, locks, test runners, service changes, project code edits or remote mutations occurred. The only intended project write in this turn is this plan file. All seven Python fences parsed with ast; JSON/TOML fences parsed; shell/Fish examples passed non-executing syntax checks. These checks used the saved fence contents, not extracted implementation files. This is syntax/example validation, not runtime or TDD GREEN evidence.
