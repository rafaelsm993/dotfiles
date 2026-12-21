# Login & Lock Themes

## Daily use

Open **Login & Lock Themes** from the application launcher:

- **Anime Sea** — blue ocean / anime character on the right; first-install default.
- **Moon Wreck** — stylized moon/shipwreck composition.
- **Berserk** — red/black illustration with the subject on the right.
- **Edit lock layout…** — Noctalia's native unlocked widget editor. This is not a real session lock.
- **Lock screen settings…** — native Noctalia settings; select Lock Screen.

Choosing artwork asks for administrator authorization through Polkit/pkexec because the
login greeter is system-wide. The same image is then saved for **your** native Noctalia
lock screen. A notification confirms the readback or reports a partial failure. Cancelling
authorization leaves the lock wallpaper unchanged. Escape from the picker makes no changes.

**Super+Escape still locks through Noctalia.** No new global shortcut, different locker,
autologin, passwordless sudo rule or authentication policy is introduced. The greeter's
clock/cover screen is an SDDM view, not the actual session locker.

The change affects the next greeter and next lock. Picking artwork never logs you out,
reboots, suspends, or restarts the display manager. A greeter already displayed is not
promised to hot-reload. The login theme affects every user; lock preferences are per-user.

## CLI

From a normal user shell:

```sh
dotfiles-screen-theme list
```

Lists the four IDs and labels, then every other SilentSDDM config shipped with the installed
theme (`ken`, `nord`, `catppuccin-mocha`, …), with no GUI or writes.

```sh
dotfiles-screen-theme preview ken
```

SilentSDDM configs are **preview only**. The preview runs a per-user copy of the installed
theme under `~/.cache/dotfiles/screen-themes/preview/<id>` with only its config switched;
the backgrounds that config uses are downloaded once from the installed SilentSDDM pin
(the bootstrap checkout skips upstream artwork) and cached. `apply` still accepts only the
four presets, because the privileged helper allowlists them.

`rei` is the SilentSDDM Rei animation, upscaled for 3440×1440 with `apps/screen-themes/upscale.py`
(Real-ESRGAN `realesr-animevideov3`, see the script's docstring). It keeps upstream `rei.conf`
(including its blurred clock cover) and only swaps the backgrounds to `asset.mp4`/`asset.png`.
Artwork © SilentSDDM (GPL-3.0).

```sh
dotfiles-screen-theme pick
```

Opens the native Noctalia chooser.

```sh
dotfiles-screen-theme apply anime-sea
```

Requests administrator authorization, changes only the owned system theme drop-in, then
sets and verifies the user lock wallpaper. If system selection succeeds but the native
update/readback fails, the command returns nonzero and explicitly reports the partial
outcome. Retry the same command; do not assume a rollback occurred.

```sh
dotfiles-screen-theme preview anime-sea
```

Opens SDDM **test mode** as the normal user. Close this preview window when done. Test mode
does not authenticate a real account and is not a substitute for an actual login test.
The preview disables the MangoHud layer only in its child environment: on this host the
inherited implicit Vulkan layer crashed inside Qt FFmpeg initialization even for a still
image. This does not change gaming injection, presets or shortcuts.

```sh
dotfiles-screen-theme layout
```

Opens the unlocked native lock-widget editor. Leave using its controls or:

```sh
noctalia msg lockscreen-widgets-exit
```

Do not mistake the translucent editor surface for proof that the real password prompt,
secure multi-monitor coverage or suspend locking were exercised. Those require explicit
user-driven lock/unlock and suspend/resume acceptance.

## Session lock (Super+Escape)

With the `rei` preset selected, `dotfiles-lock` shows the animated Rei lock (Quickshell,
`config/desktop/screen-themes/.config/quickshell/dotfiles-lock`, PAM `pam_unix` only); every other preset uses
Noctalia's lock with the preset still. If the Rei lock cannot confirm a secure lock within 5 s,
Noctalia's lock is used instead. Super+Escape and Noctalia's idle `lock` behaviour
(`action = 'command'`) both call it; suspend always uses Noctalia's lock.
`dotfiles-lock --preview` tests it in a window (real password check, never locks); logs are in
`~/.local/state/dotfiles/dotfiles-lock.log`. If a crashed lock leaves a red screen, switch to a
TTY (Ctrl+Alt+F3), log in, run `hyprctl --instance 0 dispatch exec "noctalia msg session lock"`,
and return to unlock with Noctalia.

## Install and replicate

The desktop package manifest supplies SDDM, Qt SVG, Qt Virtual Keyboard and Qt Multimedia.
SDDM supplies its own Qt Quick/session dependencies. The selected images are PNG/JPEG,
supported by Qt base; `qt6-imageformats` adds unrelated TIFF/MNG/etc. plugins and is not
needed for these presets. The current mirror was missing that optional package, so it is
not an unnecessary install blocker. Qt Virtual Keyboard is still required by the theme.

The normal desktop bootstrap installs `screen-themes` through Stow and runs **login** to
build/install runtime assets. It does **not** activate SDDM implicitly. Existing installation:

```sh
./bootstrap.fish --profile desktop --only login --dry-run
```

Preview the phase without creating caches or changing system files.

```sh
./bootstrap.fish --profile desktop --only login
```

Install root-owned assets/helper/config using sudo. Run from the repo root. It preserves an
existing valid managed selection, refuses foreign/unmarked destinations and never operates
services. First installation defaults to Rei for the greeter and animated session locker;
existing selections are preserved unless `--screen-theme rei` (or another supported preset)
is explicitly supplied. Existing GUI state may still
select another native lock image: apply the desired preset explicitly through the picker.

Before changing the next-boot manager: confirm a working TTY login, review test-mode
screenshots, validate a disposable VM/snapshot and have recovery commands available. Then:

```sh
./bootstrap.fish --profile desktop --only loginactivate
```

Select SDDM **for the next boot only**. No `--now`, start, stop or restart is used. The current
greetd session remains running. The phase rejects incomplete variants, an unexpected manager,
main-config Theme.Current overrides and later conflicting drop-ins. A failed enable/alias
readback attempts to restore greetd's boot selection and returns nonzero.

On a new installation, explicit opt-in can be included in the normal run:

```sh
./bootstrap.fish --profile desktop --with loginactivate
```

During the first real login select **Hyprland (uwsm-managed)** to preserve the session's PATH,
keyring/environment setup and palette pipeline. The user, not the agent, supplies credentials.
Test wrong-password feedback without repeated lockout attempts, successful login, existing
Super+Escape lock/unlock, Caps Lock/layout indications and suspend/resume on all monitors.
A successful QML preview or mocked test suite proves none of those authentication paths.

## Configuration ownership

- `apps/screen-themes/catalog.json`: fixed IDs, labels and existing local source artwork.
- `apps/screen-themes/build.py`: unprivileged native-config overlay/staging, no QML fork.
- `apps/screen-themes/app.py`: native picker, privilege request, Noctalia IPC and readback.
- `scripts/login-theme-select`: installed as `/usr/local/libexec/dotfiles-login-theme-select`,
  root:root 0755. Accepts exactly one of the four IDs, not arbitrary paths or INI payloads.
- `/usr/share/sddm/themes/silent-dotfiles-*`: root-owned copies, never home/FILES symlinks.
  The core directory contains shared upstream runtime/import/font files.
- `/etc/sddm.conf.d/80-dotfiles-silent.conf`: native Qt import/input environment.
- `/etc/sddm.conf.d/90-dotfiles-screen-theme.conf`: selection written atomically under flock.
- `config/desktop/noctalia/.config/noctalia/lockscreen.toml`: native visual defaults and fresh-account anime
  wallpaper. This is **TOML**, not the old QML-shell `settings.json`.
- `/var/lib/dotfiles-screen-themes/backup/`: root-private before-image of existing greetd/SDDM
  config and the display-manager symlink. The `complete` marker protects it from rerun resets.

Noctalia's `~/.local/state/noctalia/settings.toml` GUI/IPC overrides take precedence over
source defaults. Preset switches change only its lock wallpaper, not widget placement,
authentication, desktop wallpaper, global palette, prompt or terminal opacity. The native
lock retains current Noctalia palette roles; SDDM uses a stable Tokyo Night fallback because
the user shell is not running at boot.

### Native layout and existing-host setup

The one-time host setup uses the already existing Anime1.png until root-owned system copies
are installed, then the picker can switch the native path to its system copy. It applies the
visual defaults through supported IPC (otherwise existing GUI overrides would mask them).
Native settings/state are not copied wholesale from a VM or rewritten by a custom TOML editor.

Widget placement is NOT changed by scripts. An earlier scripted move of the login boxes and
clock to the left third rendered a misaligned input bar on the real lock screen and was
reverted to the user's original native layout. Change placement only through the native
editor (`dotfiles-screen-theme layout`), which keeps box geometry and position consistent.
Preset switches change only the lock wallpaper.

The native editor remains the supported way to tune placement and add a clock for a new
monitor. Preserve FALLBACK login coverage. A new output can require native layout adjustment;
this implementation does not promise arbitrary-hardware pixel-identical widget placement.

Backup files from the one-time host setup are under
`~/.local/state/dotfiles-screen-themes/{before-lockscreen,before-widgets}.toml`. Restore only
owned visual/position fields, not the whole current state file. Do not overwrite later user
changes or replay authentication keys merely to restore artwork. Dotted IPC setter paths
must quote widget IDs containing `@` as TOML key segments, for example:

```sh
noctalia msg config-get 'lockscreen_widgets.widget."lockscreen-login-box@DP-3".cx'
```

## Upstream, artwork and extension

SilentSDDM: https://github.com/uiriansan/SilentSDDM

Pinned source: `8ba4a082409a65465b7221903e91cd4205cceb9c` (metadata 1.5.0). This is a fixed
source revision, not a claim of a signed upstream release. Bootstrap verifies HEAD and uses
sparse checkout to avoid fetching/deploying upstream background videos. It does not execute
upstream install.sh as root. Preserve the upstream GPL license and bundled font license files.

The existing sources are Anime1.png, Anime3.png and Berserk.jpg under the wallpapers Stow
package. Existing possession is not a redistribution license; no new fan art/videos were
fetched and no claim of freely licensed artwork is made.

To add a preset: review a local PNG/JPEG and its 21:9 and 16:9 crops, add catalog metadata,
update the fixed builder/controller/helper ID allowlists and tests, and rerun `--only login`.
Do not accept a user-supplied path in the privileged helper. Copy approved runtime images to
root-readable storage; the greeter account cannot be assumed to read HOME or mount FILES.

## Recovery

Keep greetd and noctalia-greeter installed. From a working host TTY, if SDDM fails:

```sh
sudo systemctl disable sddm.service
```

Then:

```sh
sudo systemctl enable --force greetd.service
```

Reboot only when ready. Restore other original files only from the recorded before-image if
needed; do not remove all SDDM configuration, modify PAM, or use `restart display-manager`
while graphical work is running. If the original manager was not greetd, stop and consult the
captured alias/config instead of blindly applying these host-specific recovery commands.

## Verification

```sh
./tests/run_all.sh
```

Includes renderer/stager, privilege-helper fixture, app/picker/cancellation/readback/notification,
native-policy and launcher tests plus mocked Fish installation/activation/rollback checks.
Tests use temporary files and process doubles, not real sudo or the live user's clipboard.
Actual test-mode screenshots, real authentication and VM validation are separate acceptance
checks. Check the execution handoff for which have actually been performed; do not infer
completion from this document's commands.
