# dotfiles

Personal dotfiles for Arch Linux (CachyOS desktop + Arch on WSL2), managed with GNU Stow.

Configs: Neovim (kickstart-based), Fish, WezTerm, Herdr, FastFetch, Hyprland, Noctalia, uwsm, GTK/Qt theme,
Swash, MangoHud, mise, wallpapers.

Machines:

| Machine | Repo path | Stowed packages |
|---|---|---|
| CachyOS desktop (Hyprland) | `/mnt/FILES/Projects/dotfiles` | `fish nvim fastfetch mise herdr yazi hermes-live wezterm hypr noctalia uwsm gtk qt6ct swash mangohud wallpapers bruno hardware-hubs keymap-sheet screen-themes` |
| Windows + Arch WSL2 | `~/Code/dotfiles` (inside WSL) | `fish nvim fastfetch mise herdr yazi hermes-live` (WezTerm config is copied to Windows, see below) |

---

## Quick start on a fresh WSL Arch install

```sh
git clone https://github.com/rafaelsm993/dotfiles.git ~/Code/dotfiles
cd ~/Code/dotfiles
./bootstrap.sh --dry-run     # installs missing fish/git/stow first; later phases are previewed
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

Then run the bootstrap as your normal user (not root):

```sh
./bootstrap.sh --profile desktop
```

After the system steps, the setup guides you through three steps, one screen each
(Step 1 of 3, Next / Skip; a skipped one comes back with `./bootstrap.sh --resume`):

1. **GitHub key and git identity.** Restores `id_ed25519_github` from
   `/mnt/FILES/Backups/ssh`; without one, it imports a key from any path (a USB stick)
   or creates a new one, shows the `.pub` to add at <https://github.com/settings/ssh/new>,
   and keeps a copy in `Backups/ssh`. It then checks the key with `ssh -T git@github.com`
   and asks your git name and email when unset.
2. **Your GitHub repositories.** Clones the repos you picked before (remembered in
   `/mnt/FILES/Projects/.dotfiles-repos.txt`) over SSH. Add more by name, or list them all
   (only the list signs GitHub CLI in, because GitHub doesn't list private repos over SSH).
3. **Hermes Agent.** Restores the newest backup in `/mnt/FILES/Backups/hermes` (shown with
   its date), a zip you point to, or runs a fresh `hermes setup`; then asks which profile
   plain `hermes` opens.

The guided steps only start when every system step is done. Git never needs a token:
clones and pushes go over the SSH key.

The `git` phase asks for the key's passphrase once and keeps it in the login keyring
(unlocked by your login password), so the key loads automatically at every login and git
never prompts again, even after a reboot. To (re)save it by hand:

```sh
dotfiles-ssh-keys remember ~/.ssh/id_ed25519_github
```

Then clone/prepare your projects:

```sh
./bootstrap.fish --profile desktop --only projects
```

Hermes restore is optional and separate: see the full guide; do not restore it just
to authenticate Git.

### Prepare the GitHub key once (before reinstalling)

Use a dedicated key, **not** the VM-login key `id_ed25519`. Never overwrite an
existing key; if `id_ed25519_github` already exists, reuse it and skip generation.

1. On the existing machine, create a passphrase-protected key:
   ```sh
   ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_github -C "GitHub (dotfiles)"
   ```
2. Print only the public key:
   ```sh
   cat ~/.ssh/id_ed25519_github.pub
   ```
   Add it once at <https://github.com/settings/ssh/new> as an **Authentication Key**.
   This one-time registration is done on a working machine, not during each fresh install.
3. Create the backup folder on the surviving FILES drive:
   ```sh
   install -d -m 700 /mnt/FILES/Backups/ssh
   ```
4. Back up the private key:
   ```sh
   install -m 600 ~/.ssh/id_ed25519_github /mnt/FILES/Backups/ssh/
   ```
5. Back up its public half separately:
   ```sh
   install -m 644 ~/.ssh/id_ed25519_github.pub /mnt/FILES/Backups/ssh/
   ```

Never commit these key files. Keep another secure backup on a different physical
device; a backup on FILES survives an OS reinstall but not failure of that drive.
For an install without FILES, securely restore the same two files into `~/.ssh/`
(private 600, public 644, directory 700) before running the projects phase.

### VM testing only: host access is a different key

Run `ssh-copy-id -i ~/.ssh/id_ed25519.pub user@192.168.122.110` on the **host**, not
inside the VM. In the VM, enable SSH and allow only the host IP through its firewall.
After a snapshot rollback, verify the SSH server fingerprint from the VM console
before accepting a changed host key. This transport setup is not part of GitHub
key registration. Host and VM agents use the same socket path but hold different keys.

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

## Repository structure

Stow packages live in `config/<category>/<package>/`. Categories are organizational;
Stow links the **package contents**, not the category, into `$HOME`.

```text
config/
  shell/       fish, mise, fastfetch, ssh
  terminal/    wezterm, herdr, yazi
  editor/      nvim
  desktop/     hypr, noctalia, uwsm, gtk, qt6ct, wallpapers, screen-themes
  apps/        vivaldi, obs, swash, bruno, keymap-sheet, hardware-hubs
  gaming/      mangohud
  agents/      hermes-live
apps/          Python implementation behind app launchers (not Stow packages)
scripts/       bootstrap phases, package manifests and import helpers
tests/         bootstrap, Python, Neovim and shell regression tests
docs/          installation and feature guides
integrations/  external-tool integration assets
```

`apps/vivaldi/look.py` is executable implementation; `config/apps/vivaldi/` holds
its stowed launcher and timer. Do not merge those directories. Private SSH keys
belong outside the repo; `config/shell/ssh/` contains only public configuration.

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
| `services` | desktop | libvirt sockets, `libvirt`/`docker` groups, the `default` VM network (+ ufw rules), installs AULA/Rapoo WebHID udev rules, re-registers VMs exported to `/mnt/FILES/VMs/<name>/<name>.xml` |
| `vmguest` | desktop, opt-in (wizard preselects it inside a VM) | openssh + qemu-guest-agent + spice-vdagent, enables sshd, ufw allows SSH from the VM host only, prints the host-key fingerprint |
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
- Install Windows-side apps (WezTerm, Neovim for Windows, Nerd Fonts); the unattended Windows install (`windows/`, see [docs/FRESH-INSTALL.md](docs/FRESH-INSTALL.md)) already does WezTerm and the Nerd Font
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
| `windows/apps.txt`, `windows/remove-appx.txt` | Windows 11 unattended install: winget apps installed at first sign-in, and the preinstalled Store apps removed (see [docs/FRESH-INSTALL.md](docs/FRESH-INSTALL.md)) |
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
sudo fish tests/vm-snap.fish export        # XML + NVRAM to /mnt/FILES/VMs/<name>/, so a reinstall re-registers the VM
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

[GNU Stow](https://www.gnu.org/software/stow/) symlinks each package under `config/<category>/`
into `~/`. Files mirror the home layout, e.g.
`config/terminal/wezterm/.config/wezterm/wezterm.lua` → `~/.config/wezterm/wezterm.lua`.

`.stowrc` is portable (no usernames or absolute paths):

```
--target=~
--no-folding
```

From the repo root, select the category explicitly (or use the bootstrap `stow` phase):

```sh
cd /mnt/FILES/Projects/dotfiles     # or ~/Code/dotfiles in WSL
stow --dir=config/terminal --target="$HOME" -n -v herdr     # dry run
stow --dir=config/terminal --target="$HOME" herdr           # link
stow --dir=config/terminal --target="$HOME" -D herdr        # unlink
```

Why `--no-folding`: without it stow links a whole folder (`~/.config/herdr ->
repo`), so the app's runtime files (herdr's logs, sockets and session state, fish's
`fish_variables`) get written into the repo. With it, stow links files one by one
and the folder stays a real directory. Before stowing a package for the first
time, create the folder yourself (`mkdir -p ~/.config/herdr`).

CachyOS desktop:

```sh
cd /mnt/FILES/Projects/dotfiles
./bootstrap.fish --profile desktop --only stow --dry-run
./bootstrap.fish --profile desktop --only stow
```

Stowed by bootstrap in WSL: `fish`, `nvim`, `fastfetch`, `mise`, `herdr`, `yazi`, `hermes-live`, `ssh`.

**Not** stowed in WSL — `wezterm` (runs on the Windows host, its config is copied),
`hypr`, `noctalia`, `uwsm`, `gtk`, `qt6ct`, `swash`, `mangohud`, `wallpapers`, `bruno`, `hardware-hubs`, `keymap-sheet`, `screen-themes`, `obs`, `vivaldi` (desktop only).

Noctalia rewrites `~/.local/state/noctalia/settings.toml` and `state.toml` at runtime (per-monitor
entries, applied themes), so they are not stow links: the stow phase copies `settings.toml` from
`config/desktop/noctalia/.local/state/noctalia/` once, when it is missing, and Noctalia owns it after
that. Links from older setups are turned into copies with their content kept. To share a settings
change with your other machines, copy the file back into that folder and commit it.

---

## Herdr (terminal multiplexer)

[Herdr](https://herdr.dev) is a tmux-style multiplexer built for coding agents.
Config: `config/terminal/herdr/.config/herdr/config.toml` → `~/.config/herdr/config.toml`.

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
stow --dir=config/terminal --target="$HOME" -n -v herdr && stow --dir=config/terminal --target="$HOME" -v herdr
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
`config/terminal/wezterm/.config/wezterm/wezterm.lua` to use the right name.

**2. Inside WSL:** copy the WezTerm config to the Windows home. WezTerm on Windows
reads `%USERPROFILE%\.config\wezterm\wezterm.lua`. It's a copy, not a symlink, so
re-run this after pulling changes:

```sh
cd ~/Code/dotfiles
set WINHOME (wslpath (cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r'))
mkdir -p $WINHOME/.config/wezterm
cp -r config/terminal/wezterm/.config/wezterm/. $WINHOME/.config/wezterm/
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

## Hyprland keybinds (config/desktop/hypr/.config/hypr/hyprland.lua) — desktop only

Config uses the Hyprland Lua API (`hl.*`), scrolling (Niri-style) layout.

### Scroll wheel (mainMod = Super)

| Bind | Action |
|---|---|
| `Super + Scroll Down` | Focus window to the right |
| `Super + Scroll Up` | Focus window to the left |
| `Super + LMB drag` | Move/drag window |
| `Super + RMB drag` | Resize window |

### Screenshots (Swash)

Screenshot bindings support both **F12 and Print**, including the same modifier combinations.
The current Aula firmware sends literal F12; other firmware modes/keyboards can send Print:

| Bind | Action |
|---|---|
| `Print` / `F12` | Select a region and open it in Swash; no file saved or clipboard changed yet |
| `Ctrl + Print` / `Ctrl + F12` | Wait 3s, then the same region capture |
| `Shift + Print` / `Shift + F12` | Open an all-monitor capture in Swash; no automatic save |
| `Ctrl + Shift + Print` / `Ctrl + Shift + F12` | All-monitor capture, clipboard only; no saved file or editor |

`grim`/`slurp` pass captures directly into Swash through stdin, without writing an
original or temporary screenshot. In the editor **Ctrl+C only copies** and **Ctrl+S
opens the native save dialog**. Editing alone does not update the clipboard.
Closing without saving leaves no screenshot file. The clipboard-only chord uses
`wl-copy` and never opens the editor or saves a file.
The one-time migration uses red drawing tools and thickness 1, keeps native text size and
window opacity (Flameshot values are not equivalent), and preserves later preference edits.
Swash preferences are a normal local file, not a Stow symlink. Existing INI is backed up as
`~/.config/swash/settings.ini.before-swash-migration` before migration.

Flameshot is no longer installed by bootstrap and is removed through the dependency-checked
cleanup allowlist only after the replacement tools and launcher are installed.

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
images (up to 20000 x 20000 px) are allowed in `config/terminal/yazi/.config/yazi/yazi.toml`.

## Fastfetch logos

New CachyOS shells greet with fastfetch and the next anime art from
`config/shell/fastfetch/.config/fastfetch/ascii/` that fits the window
(`config/shell/fish/.config/fish/functions/dotfiles_fastfetch.fish`; the last one shown is kept in
`~/.local/state/dotfiles/fastfetch-art`). Colours follow the theme.
All arts are resized to one size (14 lines, at most 44 columns) so they sit
level with the info block. `scripts/fastfetch-ascii-import.py` re-imports
them from emojicombos.com and keeps your own files there (any name not
starting with `NNN-`); `--list` shows each art's id, and ids in
`scripts/fastfetch-ascii-reject.txt` are skipped. To add your own art, save it
in that folder and run
`python3 scripts/fastfetch-ascii-import.py --fit config/shell/fastfetch/.config/fastfetch/ascii/<file>.txt`
so it gets the same size. New and deleted arts apply on the next terminal, no
restow needed (the greeting reads the folder in the repo).

## Lua formatting

```sh
stylua --check nvim/   # lint
stylua nvim/           # format
```