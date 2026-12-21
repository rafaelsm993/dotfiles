# dotfiles

Personal dotfiles for Arch Linux (CachyOS desktop + Arch on WSL2), managed with GNU Stow.

Configs: Neovim (kickstart-based), Fish, WezTerm, Herdr, FastFetch, Hyprland, Noctalia, uwsm, GTK/Qt theme,
Flameshot, MangoHud, mise, wallpapers.

Machines:

| Machine | Repo path | Stowed packages |
|---|---|---|
| CachyOS desktop (Hyprland) | `/mnt/FILES/Projects/dotfiles` | `fish nvim fastfetch mise herdr yazi hermes-live wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs keymap-sheet screen-themes` |
| Windows + Arch WSL2 | `~/Code/dotfiles` (inside WSL) | `fish nvim fastfetch mise herdr yazi hermes-live` (WezTerm config is copied to Windows, see below) |

---

## Quick start on a fresh WSL Arch install

```sh
git clone https://github.com/rafaelsm993/dotfiles.git ~/Code/dotfiles
cd ~/Code/dotfiles
./bootstrap.sh --dry-run     # preview - changes nothing
./bootstrap.sh               # do it
```

Full walkthrough, including the Windows-side steps: **[docs/FRESH-INSTALL.md](docs/FRESH-INSTALL.md)**

Then do **[WezTerm + Herdr on Windows/WSL](#wezterm--herdr-on-windowswsl)** below to get
the terminal and tmux-style setup.

---

## Quick start on a fresh CachyOS desktop

Install the CachyOS **Hyprland** edition first. Then, with the FILES drive (it survives reinstalls and
already holds this repo):

```sh
sudo mkdir -p /mnt/FILES && sudo mount LABEL=FILES /mnt/FILES
cd /mnt/FILES/Projects/dotfiles
```

Without it:

```sh
git clone https://github.com/rafaelsm993/dotfiles.git ~/Projects/dotfiles
cd ~/Projects/dotfiles
```

Then:

```sh
./bootstrap.sh --dry-run     # preview - changes nothing
./bootstrap.sh               # do it (profile auto-detected: desktop)
# GitHub over SSH: key restored from <FILES>/Backups/ssh by the git phase (docs/FRESH-INSTALL-DESKTOP.md)
./bootstrap.fish --only projects --with hermes
```

Full walkthrough: **[docs/FRESH-INSTALL-DESKTOP.md](docs/FRESH-INSTALL-DESKTOP.md)**

---

## Login and lock appearance

Open **Login & Lock Themes** to choose Anime Sea, Moon Wreck or Berserk artwork,
or edit the native Noctalia lock layout. **Super+Escape** is unchanged. Login
changes use authenticated pkexec; they never log you out or restart services.
Installation and next-boot SDDM activation are separate bootstrap phases.
See [Login & Lock Themes](docs/LOGIN-AND-LOCK.md) for setup, previews and recovery.

## Salesforce in Neovim

The Salesforce mappings live in [sf-neovim-dx](https://github.com/rafaelsm993/sf-neovim-dx),
its own repository, cloned next to this one by the opt-in `projects` phase
(`../sf-neovim-dx`; override with `SF_NEOVIM_DX_DIR`). Neovim loads that working tree directly:
saving a plugin file reloads it once Salesforce work and diff tabs are idle. `<leader>F=` compares
your live buffer, or everything listed in the current `package.xml`, against the org.

## Desktop cleanup policy

The desktop bootstrap removes Micro (plus `cachyos-micro-settings`), Alacritty, Firefox,
Meld and Shelly via normal `pacman -R`, after an exact-set dependency preflight. It does
not recursively prune dependencies or delete application profiles/data. Preview with
`./bootstrap.fish --profile desktop --only prune --dry-run`, then run the same command
without `--dry-run` to apply. Repeating it is a no-op once the packages are absent.

Kitty, Swash and Text Editor stay because `cachyos-hypr-noctalia` requires them;
Text Editor remains the text/plain default. Sched-ext Manager stays because
`cachyos-kernel-manager` requires it. The active scheduler and its configuration
are untouched. Future dependency changes fail the preflight rather than removing
those parent packages. See [configuration review](docs/CONFIG-REVIEW.md) for the
non-Neovim file-size audit and module boundaries.

## Bootstrap

`bootstrap.sh` is a tiny POSIX shim that installs fish (a fresh Arch box doesn't
have it), then hands off to `bootstrap.fish`, which does the real work in
idempotent phases. The **profile** (`wsl` or `desktop`) is auto-detected from the
kernel and picks the phases, package lists and stow packages.

| Phase | Profile | Action |
|---|---|---|
| `packages` | both | `pacman -S --needed` from `scripts/packages.txt` + `packages-<profile>.txt` |
| `wslconf` | wsl | installs `/etc/wsl.conf` (automount `metadata` — required by the Salesforce CLI) |
| `aur` | desktop | `yay -S --needed` from `scripts/aur-desktop.txt` |
| `appsdrive` | desktop | mounts the FILES drive (`scripts/apps-drive.conf`), creates `Apps/`, declares the `apps-drive` Flatpak installation |
| `flatpak` | desktop | Flatpaks from `scripts/flatpak-desktop.txt`, onto the apps drive (per user without it) |
| `appimage` | desktop | newest release AppImages from `scripts/appimages-desktop.txt` + a `.desktop` entry |
| `stow` | both | symlinks the profile's packages (`--no-folding`), backing up real files in the way |
| `mise` | both | installs java, node and the npm-backend CLIs (sf, claude, copilot) |
| `npm` | both | installs globals from `scripts/npm-globals.txt` |
| `sfplugins` | both | Salesforce CLI plugins from `scripts/sf-plugins.txt` (allowlisted) |
| `omp` | both | installs oh-my-posh into `~/.local/bin` |
| `herdr` | both | installs herdr into `~/.local/bin`, agent integrations (claude/copilot/codex if present), the herdr agent skill |
| `rust` | desktop | `rustup default stable` |
| `services` | desktop | libvirt sockets, `libvirt`/`docker` groups, the `default` VM network (+ ufw rules), installs AULA/Rapoo WebHID udev rules, re-registers VMs exported to `/mnt/FILES/VMs/*.xml` |
| `desktop` | desktop | gsettings theme/cursor, X11 cursor fallback, WezTerm as KDE terminal, default apps (`scripts/mimeapps-desktop.txt`) |
| `obs` | desktop | OBS instant replay: 20 s replay buffer, VAAPI encoder, `Recording …`/`Instant Replay …` names, password websocket limited to this PC by ufw (`docs/OBS-INSTANT-REPLAY.md`) |
| `prune` | desktop | removes only `scripts/remove-desktop.txt` packages with checked dependencies; no recursive cleanup or user-data deletion |
| `login` | desktop | installs pinned SilentSDDM anime presets and root-owned selector; no service changes |
| `loginactivate` | desktop, opt-in | selects SDDM for next boot, without stopping the current greetd session |
| `shell` | both | sets fish as the login shell |
| `git` | both | applies global git config |
| `projects` | desktop, opt-in | clones `scripts/projects.txt` into `/mnt/FILES/Projects` (or `~/Projects`), pins per-project mise tools, runs the prep command once |
| `hermes` | desktop, opt-in | installs Hermes Agent and restores the newest `hermes-backup-*.zip` from `/mnt/FILES/Backups/hermes` |
| `verify` | both | asserts the resulting environment is sane (incl. `herdr config check`) |

### Options

```sh
./bootstrap.fish --dry-run          # print actions, change nothing
./bootstrap.fish --profile desktop  # override the auto-detected profile (wsl|desktop)
./bootstrap.fish --with projects    # also run an opt-in phase (projects, hermes, loginactivate)
./bootstrap.fish --only stow        # run a single phase (repeatable)
./bootstrap.fish --skip packages    # skip a phase (repeatable)
./bootstrap.fish --force            # redo steps normally skipped when present
./bootstrap.fish --help
```

Every phase is **idempotent** — running it twice is safe and mostly a no-op.

### Safety behaviour

- **`--dry-run` first.** Nothing is executed; each action is printed instead.
- **`/etc/wsl.conf` is never blind-overwritten.** If it exists and differs, the
  script prints a diff and leaves it alone unless you pass `--force`.
- **Stow conflicts are backed up, not clobbered.** Every real file stow reports
  in the way is moved to `<file>.pre-stow.<timestamp>` before linking.
- **No hardcoded username.** `/etc/wsl.conf` is rendered from
  `scripts/wsl.conf.template` using `whoami` at run time.

### What it does NOT do

- Create the WSL distro or your user account
- Run `wsl --shutdown` for you after `/etc/wsl.conf` changes
- Authenticate Salesforce orgs (`sf org login web`)
- Set your git identity (`user.email`)
- Generate SSH keys or log into GitHub
- Install Windows-side apps (WezTerm, Neovim for Windows, Nerd Fonts)
- Copy `wezterm.lua` to Windows (see [WezTerm + Herdr on Windows/WSL](#wezterm--herdr-on-windowswsl))
- Install the Hermes herdr integration (it needs your Hermes profile name)

---

## Data files

Edit these rather than the script:

| File | Purpose |
|---|---|
| `scripts/packages.txt` | pacman packages shared by both profiles (`#` comments allowed) |
| `scripts/packages-wsl.txt`, `scripts/packages-desktop.txt` | per-profile pacman additions |
| `scripts/remove-desktop.txt` | explicit desktop removal policy, applied after desktop setup; dependency changes stop removal |
| `scripts/aur-desktop.txt` | AUR packages (yay) |
| `scripts/flatpak-desktop.txt` | Flatpak app IDs (flathub) |
| `scripts/appimages-desktop.txt` | AppImage releases plus menu category, generic name, description, search keywords, and bundled icon path (RecompLauncher, Bruno) |
| `scripts/apps-drive.conf` | `device\|mount point\|fstype\|options\|apps subdir` of the FILES drive |
| `scripts/mimeapps-desktop.txt` | `desktop-file\|mime types` defaults |
| `scripts/sf-plugins.txt` | Salesforce CLI plugins |
| `scripts/projects.txt` | `dir\|owner/repo\|mise tools\|prep command\|worktrees` for the projects phase |
| `scripts/npm-globals.txt` | global npm packages |
| `scripts/wsl.conf.template` | `/etc/wsl.conf`, `__USER__` is substituted |
| `scripts/lib.fish` | shared logging / dry-run / package helpers |

Check for drift between the declared list and what's actually installed:

```sh
diff (fish -c 'source scripts/lib.fish; profile_list scripts packages desktop' | sort | psub) (pacman -Qqe | sort | psub)
```

### Tests

```sh
fish tests/run.fish            # expect: # pass 16, fail 0 (dry runs only, no sudo)
```

The bootstrap itself is tested on a libvirt VM (`cachyos`) with save states:

```sh
sudo fish tests/vm-snap.fish list
sudo fish tests/vm-snap.fish save NAME      # shuts the VM down, snapshots every disk + NVRAM + XML
sudo fish tests/vm-snap.fish revert NAME    # VM stays off afterwards
sudo fish tests/vm-snap.fish delete NAME
sudo fish tests/vm-snap.fish export        # XML + NVRAM to /mnt/FILES/VMs, so a reinstall re-registers the VM
```

---

## Apps drive (/mnt/FILES)

Big desktop apps live on the FILES drive (btrfs, label `FILES`), not the OS partition:

- **Flatpaks** go into a system installation called `apps-drive` at `/mnt/FILES/Apps/flatpak`, declared in
  `/etc/flatpak/installations.d/apps-drive.conf`. The login scripts add it to `XDG_DATA_DIRS`, so its apps
  show up in the launcher whenever the drive is mounted. App data stays in `~/.var/app`.
- **AppImages** go to `/mnt/FILES/Apps/AppImages`; their `.desktop` files use `TryExec`, so the entries
  hide while the drive is unplugged.
- A fresh install gets a `LABEL=FILES` fstab line with `nofail`, so booting without the drive still works.
  Without any `FILES` partition, Flatpaks install per user and AppImages into the home folder.
- pacman packages (e.g. Vivaldi) always stay on the OS partition.
- **The desktop itself needs the drive.** This repo lives at `/mnt/FILES/Projects/dotfiles`, and every
  stowed config (Hyprland, fish, Noctalia, WezTerm, ...) is a symlink into it. Without the drive the
  system boots (`nofail`) and SSH/TTY logins work, but Hyprland finds no config and crashes back to the
  login screen. Fix: mount or reattach the drive. Chosen on purpose: one copy of the repo, on the disk
  that survives reinstalls.

```sh
flatpak list --installation=apps-drive --app
```

---

## GNU Stow

[GNU Stow](https://www.gnu.org/software/stow/) symlinks each top-level folder
into `~/`. Files mirror the home layout, e.g.
`wezterm/.config/wezterm/wezterm.lua` → `~/.config/wezterm/wezterm.lua`.

`.stowrc` is portable (no usernames or absolute paths):

```
--target=~
--no-folding
```

So always run stow **from the repo root**:

```sh
cd /mnt/FILES/Projects/dotfiles     # or ~/Code/dotfiles in WSL
stow -n -v herdr     # dry run
stow herdr           # link
stow -D herdr        # unlink
```

Why `--no-folding`: without it stow links a whole folder (`~/.config/herdr ->
repo`), so the app's runtime files (herdr's logs, sockets and session state, fish's
`fish_variables`) get written into the repo. With it, stow links files one by one
and the folder stays a real directory. Before stowing a package for the first
time, create the folder yourself (`mkdir -p ~/.config/herdr`).

CachyOS desktop:

```sh
cd /mnt/FILES/Projects/dotfiles
stow -n -v fastfetch fish yazi hermes-live wezterm nvim noctalia hypr herdr uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs keymap-sheet
stow -v fastfetch fish yazi hermes-live wezterm nvim noctalia hypr herdr uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs keymap-sheet
```

Stowed by bootstrap in WSL: `fish`, `nvim`, `fastfetch`, `mise`, `herdr`, `yazi`, `hermes-live`.

**Not** stowed in WSL — `wezterm` (runs on the Windows host, its config is copied),
`hypr`, `noctalia`, `uwsm`, `gtk`, `qt6ct`, `flameshot`, `mangohud`, `wallpapers`, `bruno`, `hardware-hubs`, `keymap-sheet` (desktop only).

Noctalia writes its settings (`~/.local/state/noctalia/settings.toml`, `state.toml`) through the stow
symlinks, so every change made in its settings panel shows up in `git status` here.

---

## Herdr (terminal multiplexer)

[Herdr](https://herdr.dev) is a tmux-style multiplexer built for coding agents.
Config: `herdr/.config/herdr/config.toml` → `~/.config/herdr/config.toml`.

WezTerm no longer defines a leader key. Herdr owns `CTRL+Space` as its prefix,
so the old WezTerm `<leader>` keys now work inside Herdr instead.

| Bind | Action |
|---|---|
| `CTRL+Space` then `?` | Show all active bindings |
| `CTRL+Space` then `\` or `v` | Split side by side |
| `CTRL+Space` then `-` | Split stacked |
| `CTRL+Space` then `h/j/k/l` | Focus pane |
| `CTRL+Space` then `f` or `z` | Zoom pane |
| `CTRL+Space` then `x` | Close pane |
| `CTRL+Space` then `r` | Resize mode (`h/j/k/l`, `Esc` to exit) |
| `CTRL+Space` then `[` | Copy mode (`/` searches, `v` selects, `y` copies) |
| `CTRL+Space` then `t` or `c` | New tab |
| `CTRL+Space` then `n` / `p` | Next / previous tab |
| `CTRL+Space` then `1`-`9` | Jump to tab |
| `CTRL+Space` then `,` | Rename tab |
| `CTRL+Space` then `w` | Close tab |
| `CTRL+Space` then `a` | Workspace picker |
| `CTRL+Space` then `Shift+1`-`9` | Jump to workspace |
| `CTRL+Space` then `g` | Goto picker (all agents/terminals) |
| `CTRL+Space` then `Alt+1`-`9` | Jump to agent N |
| `CTRL+Space` then `o` | Jump to the agent that just notified |
| `CTRL+Space` then `Alt+g` | lazygit popup (review agent diffs) |
| `CTRL+Space` then `Alt+y` | yazi popup |
| `CTRL+Space` then `Alt+s` | Scratch fish shell popup |
| `CTRL+Space` then `q` | Detach (everything keeps running; `herdr` reattaches) |

WezTerm itself keeps only direct chords: `CTRL+SHIFT+C/V` copy/paste,
`CTRL+SHIFT+L` debug overlay, `CTRL+SHIFT+O` transparency toggle, and
`CTRL+SHIFT+P` theme override.

**Theme.** Every managed surface follows the Noctalia shell automatically while
it is running, and uses Tokyo Night when it is not (no shell, WSL, Windows).
No shortcut is needed after login. WezTerm decides and publishes the result;
Herdr, Neovim, Fish suggestions, the Oh My Posh prompt, fastfetch, Hermes and Yazi follow it. `CTRL+SHIFT+P`
switches between Tokyo Night and automatic until you log out; `<leader>un`
does the same for one Neovim. The saved preference lives in the keymap sheet.
Details and the decision table: `integrations/theme/README.md`.

The optional Hermes bootstrap phase sets the classic CLI as the default for
launch and resume, preserving Vim input mode. The TUI is opt-in with
`hermes --tui`. Hermes notes (skins, screenshots, completion):
`docs/hermes-workflow.md`.

`CTRL+SHIFT+PageDown` makes the WezTerm window (including Herdr) more transparent;
`CTRL+SHIFT+PageUp` makes it more opaque. Each press changes opacity by 5 points,
between 50% and 100%. `CTRL+SHIFT+O` still switches between 85% and fully opaque.
The last change applies to every WezTerm window, new ones included, and is kept
until reboot (`/tmp/dotfiles-wezterm-opacity-$USER`); after that the opacity saved
in the keymap sheet (or 85%) is used again.

Useful commands:

```sh
herdr config check             # validate config.toml -> "config: ok"
herdr server reload-config     # apply config edits to a running server
herdr server stop              # stop the server and every pane in it
herdr status                   # client/server versions
```

### Install (any Arch box, desktop or WSL)

```sh
curl -fsSL https://herdr.dev/install.sh | sh     # installs ~/.local/bin/herdr (no root)
herdr --version

cd <repo root>
mkdir -p ~/.config/herdr
stow -n -v herdr && stow -v herdr
herdr config check                               # expect: config: ok
```

The popups need `lazygit` and `yazi` (`sudo pacman -S --needed lazygit yazi`;
both are already in `scripts/packages.txt`).

### Coding-agent integration

Each integration lets Herdr track an agent's state and session, so after
`herdr server stop` or a reboot every agent pane reopens the same conversation.
Install one only for agents that are installed (its config dir must exist):

```sh
herdr integration install claude      # ~/.claude/hooks + SessionStart hook in settings.json
herdr integration install copilot     # ~/.copilot/hooks + SessionStart hook in settings.json
herdr integration install codex       # only if codex is installed
# Hermes: target the profile you actually run, not the default ~/.hermes
env HERMES_HOME=$HOME/.hermes/profiles/<profile> herdr integration install hermes
herdr integration status              # each one should say: current
```

Undo with `herdr integration uninstall <agent>`. These hooks live in each agent's
own config dir, not in this repo, because the agents edit those files themselves.

The **Herdr agent skill** teaches an agent running inside a Herdr pane to split
panes, run commands in other panes, read their output and coordinate other agents:

```sh
npx -y skills add herdrdev/herdr --skill herdr -g -a claude-code github-copilot -y
ls ~/.claude/skills/herdr/SKILL.md
```

(For a Hermes profile, copy `~/.agents/skills/herdr/SKILL.md` to
`~/.hermes/profiles/<profile>/skills/autonomous-ai-agents/herdr/SKILL.md`;
`-a hermes-agent` only targets the default profile.)

Test it: inside Herdr start `claude` and ask *"run `echo hi` in a new Herdr pane to
the right and tell me the output"*. A pane should appear and Claude should report `hi`.

---

## WezTerm + Herdr on Windows/WSL

WezTerm runs on **Windows**. Herdr, fish, nvim and the agents run **inside Arch WSL**.
`wezterm.lua` detects Windows and opens straight into the `archlinux` distro.

**1. Windows (PowerShell):** install WezTerm and a Nerd Font.

```powershell
winget install --id wez.wezterm
winget install --id DEVCOM.JetBrainsMonoNerdFont
wsl -l -v          # note the distro NAME; wezterm.lua assumes "archlinux"
```

If the distro isn't called `archlinux`, change the `default_prog` line in
`wezterm/.config/wezterm/wezterm.lua` to use the right name.

**2. Inside WSL:** copy the WezTerm config to the Windows home. WezTerm on Windows
reads `%USERPROFILE%\.config\wezterm\wezterm.lua`. It's a copy, not a symlink, so
re-run this after pulling changes:

```sh
cd ~/Code/dotfiles
set WINHOME (wslpath (cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r'))
mkdir -p $WINHOME/.config/wezterm
cp -r wezterm/.config/wezterm/. $WINHOME/.config/wezterm/
ls $WINHOME/.config/wezterm
```

**3. Inside WSL:** nothing to do if you ran `./bootstrap.sh`. Its `herdr` phase
installs herdr, stows the config, and adds the agent integrations and skill. To
re-run just that part: `./bootstrap.fish --only stow --only herdr`. The steps it
automates are listed in [Install](#install-any-arch-box-desktop-or-wsl) and
[Coding-agent integration](#coding-agent-integration).

**4. Check:** open WezTerm. You should land in fish inside Arch, then:

```sh
herdr                  # starts the session
# CTRL+Space then ?    -> the help panel lists the binds above
# CTRL+Space then \    -> a pane splits to the right
```

If `CTRL+Space` does nothing, WezTerm is still claiming it: check that the copied
`wezterm.lua` has no `config.leader` line. If the `Alt+…` popups don't fire, the
terminal isn't passing Alt through. The help panel still lists them; rebind them in
`config.toml`.

---

## WSL notes

Two non-obvious things that cost real debugging time:

1. **`/mnt/c` needs the `metadata` mount option**, set via
   `[automount] options="metadata,umask=22,fmask=11"` in `/etc/wsl.conf`.
   Without it every file under `/mnt/c` is mode `777`, and the Salesforce CLI
   refuses to read `~/.sfdx/key.json` with *"Invalid file permissions for secret
   file"*.

2. **WSL has no D-Bus secret service**, so `libsecret`/`secret-tool` fails with
   *"The name is not activatable"* and the Salesforce CLI cannot decrypt any auth
   file. `config.fish` exports `SF_USE_GENERIC_UNIX_KEYCHAIN=true` (plus
   `NODE_OPTIONS=--dns-result-order=ipv4first` for `sf org login web`) to force
   the CLI's file-based keychain, **only when the kernel reports WSL**. On the
   CachyOS desktop the real keychain is used: forcing the file one there causes
   `AuthDecryptError` on deploy. The `verify` phase asserts the export is present.

Also note WSL and Windows have **separate home directories**. Auth done in
Windows (`C:\Users\<you>\.sfdx`) is invisible to WSL. Run `sf org login web`
from inside WSL.

---

## Hyprland keybinds (hypr/.config/hypr/hyprland.lua) — desktop only

Config uses the Hyprland Lua API (`hl.*`), scrolling (Niri-style) layout.

### Scroll wheel (mainMod = Super)

| Bind | Action |
|---|---|
| `Super + Scroll Down` | Focus window to the right |
| `Super + Scroll Up` | Focus window to the left |
| `Super + LMB drag` | Move/drag window |
| `Super + RMB drag` | Resize window |

### Screenshots (Flameshot)

Requires `~/Pictures/Screenshots` to exist (`mkdir -p ~/Pictures/Screenshots`).

| Bind | Action |
|---|---|
| `Print` | Flameshot GUI capture, saved to `~/Pictures/Screenshots` + copied to clipboard |
| `Ctrl + Print` | Wait 3s, then Flameshot GUI capture, saved + clipboard |
| `Shift + Print` | Full (all-monitor) screenshot, saved + clipboard |
| `Ctrl + Shift + Print` | Full (all-monitor) screenshot, clipboard only (not saved) |

These are native Hyprland Lua binds (`{ locked = true }`), not KDE/GNOME
shortcuts.

---

## Neovim

Built on kickstart.nvim. See `.github/copilot-instructions.md` for the full
architecture notes (plugin layout, LSP, formatting, Salesforce integration).

Requires Neovim 0.11+ (`salesforce.lua` uses `vim.lsp.config()` / `vim.lsp.enable()`).

Image previews in Yazi: a normal terminal uses WezTerm's own image protocol.
Yazi opened from Neovim (`<leader>-`) draws them as coloured text with `chafa`
instead (blockier, but inside the float): Neovim's terminal cannot draw images,
and `ueberzugpp` cannot place its window on Hyprland's Lua config (its
`hyprctl keyword windowrule` / `dispatch` calls are rejected), so it would open
as a separate tiled window. Large
images (up to 20000 x 20000 px) are allowed in `yazi/.config/yazi/yazi.toml`.

## Fastfetch logos

New CachyOS shells greet with fastfetch and the next anime art from
`fastfetch/.config/fastfetch/ascii/` that fits the window
(`fish/functions/dotfiles_fastfetch.fish`; the last one shown is kept in
`~/.local/state/dotfiles/fastfetch-art`). Colours follow the theme.
All arts are resized to one size (14 lines, at most 44 columns) so they sit
level with the info block. `scripts/fastfetch-ascii-import.py` re-imports
them from emojicombos.com and keeps your own files there (any name not
starting with `NNN-`); `--list` shows each art's id, and ids in
`scripts/fastfetch-ascii-reject.txt` are skipped. To add your own art, save it
in that folder and run
`python3 scripts/fastfetch-ascii-import.py --fit fastfetch/.config/fastfetch/ascii/<file>.txt`
so it gets the same size. New and deleted arts apply on the next terminal, no
restow needed (the greeting reads the folder in the repo).

## Lua formatting

```sh
stylua --check nvim/   # lint
stylua nvim/           # format
```