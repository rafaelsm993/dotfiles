# Fresh CachyOS Desktop Install — Step by Step

From a blank disk to this machine: Hyprland + Noctalia, dev tools (Salesforce CLI, Rust/Tauri,
Node, Java, Android Studio), apps and projects.

Total time: ~45–90 minutes, most of it downloads (Android Studio and the Flatpaks are the big ones).
Space: ~16 GiB on the OS partition plus ~5–7 GiB on the FILES drive (see the plan's disk estimate).

---

## Step 1 — Install CachyOS (Hyprland edition)

Boot the CachyOS ISO, pick the **Hyprland** desktop in the installer, and create your user.
Use the username `user` if you restore a Hermes backup later: some paths in it assume `/home/user`.

**Do not format the FILES drive** (`LABEL=FILES`, btrfs). It holds this repo, the apps, the projects
and the Hermes backup, and the bootstrap mounts it by label.

Reboot into the new system and log in to Hyprland.

---

## Step 2 — Start the guided setup (one line)

```sh
curl -fsSL https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh | sh
```

`get.sh` mounts the FILES drive if it is present (sudo once), uses the dotfiles on it, or clones them
from GitHub when there is no drive, then opens the wizard. Its first page asks **where you are
installing** and preselects what it detected (`systemd-detect-virt`, the WSL kernel):

- **This PC**: the desktop profile.
- **Test VM**: the desktop profile plus the `vmguest` phase: openssh, qemu-guest-agent and
  spice-vdagent, sshd enabled, and a ufw rule allowing SSH from the VM host (the default gateway)
  only. It prints the SSH host-key fingerprint; compare it on the host before `ssh-copy-id`.
- **WSL inside Windows**: the wsl profile.

The drive mount lasts until reboot; the `appsdrive` phase adds the permanent fstab line.
The manual equivalent, if you can't use curl:

```sh
sudo mkdir -p /mnt/FILES
sudo mount LABEL=FILES /mnt/FILES
cd /mnt/FILES/Projects/dotfiles
./bootstrap.sh
```

After the bootstrap, every config is a symlink into this repo on the drive. If the drive is ever
missing, Hyprland crashes back to the login screen: log in on a TTY (Ctrl+Alt+F3) and mount it.

Without the drive:

```sh
sudo pacman -S --needed git
git clone https://github.com/rafaelsm993/dotfiles.git ~/Projects/dotfiles
cd ~/Projects/dotfiles
```

---

## Desktop app policy

The desktop profile includes a `prune` phase: Micro and `cachyos-micro-settings`,
Alacritty, Firefox, Meld and Shelly are removed with normal `pacman -R` (no recursive
dependency pruning). App profiles and personal data are retained. To preview just
this phase, run `./bootstrap.fish --profile desktop --only prune --dry-run`; remove
`--dry-run` to apply it. A new reverse dependency aborts removal without uninstalling
parent desktop/kernel-manager packages. Already-absent apps are skipped.

Kitty, Swash and Text Editor remain required by `cachyos-hypr-noctalia`; Sched-ext
Manager remains required by `cachyos-kernel-manager`. Text Editor remains the
text/plain default and the scheduler service is not changed. These are deliberate
dependency blockers, not claims that all nine requested apps were removed.

## Step 3 — Preview the bootstrap

```sh
./bootstrap.sh --dry-run
```

Check the first lines say `ok profile: desktop`. Every `would run:` line is an action that will be taken.

---

## Step 4 — Run the bootstrap

```sh
./bootstrap.sh
```

You'll be asked for your sudo password (pacman, yay, fstab, Flatpak, libvirt). The phases are listed in
the README's Bootstrap table. If a phase fails, the script keeps going and lists the failures at the end;
re-run just that phase after fixing, e.g. `./bootstrap.fish --only flatpak`.

Expected ending:

```
  ok all checks passed

==> Bootstrap complete.
```

---

## Login and lock themes (separate boot-activation checkpoint)

The desktop bootstrap installs **Login & Lock Themes**, anime-first SilentSDDM assets,
and native Noctalia visual defaults. Ordinary bootstrap does **not** replace the enabled
display manager. Open the launcher entry to choose Anime Sea, Moon Wreck or Berserk;
existing **Super+Escape** locking remains native Noctalia.

After verifying a working TTY, test-mode visuals and VM recovery, explicitly opt in:

```sh
./bootstrap.fish --profile desktop --only loginactivate
```

This selects SDDM for the next boot only; it never stops/restarts the current session.
On a fresh installation the opt-in can also be included with
`./bootstrap.fish --profile desktop --with loginactivate`. Choose **Hyprland
(uwsm-managed)** at the new greeter. Do not reboot or test authentication until ready.
See [Login & Lock Themes](LOGIN-AND-LOCK.md) for prerequisites, native-state precedence,
monitor/layout adjustment and TTY rollback. Keep greetd/noctalia-greeter installed.

## Step 5 — Log out and back in

Needed for the fish login shell, mise on PATH, the `libvirt`/`docker` groups, the uwsm environment and
the Flatpak launchers. Then confirm:

```sh
./bootstrap.fish --only verify
flatpak list --installation=apps-drive --app      # desktop apps, if the FILES drive is present
```

---

## Step 6 — Projects and Hermes (opt-in)

The `git` phase asks for the GitHub key's passphrase **once** and saves it in your login
keyring (`dotfiles-ssh-keys remember`). If that step was skipped (no terminal), run it now:

```sh
dotfiles-ssh-keys remember ~/.ssh/id_ed25519_github
```

Then run the project phase:

```sh
./bootstrap.fish --only projects
```

No web login: the `git` phase restored `~/.ssh/id_ed25519_github` from `<FILES>/Backups/ssh`.
The login keyring is unlocked by your SDDM password (`pam_gnome_keyring`), and
`dotfiles-ssh-keys.service` loads the key into the user ssh-agent at every login, so git
never asks again, including after a reboot. `dotfiles-ssh-keys status` shows the state;
`dotfiles-ssh-keys forget` removes the saved passphrase.
Pushes to `https://github.com/...` remotes go over SSH automatically (`pushInsteadOf`).

The complete one-time generation, public-key registration and separate backup commands
are in [README: Prepare the GitHub key once](../README.md#prepare-the-github-key-once-before-reinstalling).
Private keys never belong in this repo; `config/shell/ssh/` contains only SSH configuration.

**GitHub key (once ever, on a working machine):** `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_github`
(with a passphrase), add the `.pub` at https://github.com/settings/ssh/new, then copy both files to
`/mnt/FILES/Backups/ssh/` (folder 700, key 600). `gh` stays installed for PR work; `gh auth login`
is optional and no longer needed by the bootstrap.

Projects clone into `/mnt/FILES/Projects` (or `~/Projects` without the drive). Repos already there are
left alone. tauri-app gets Java 17 and the SF projects get Node 22 through `mise.local.toml`.

Hermes: on the old machine run `hermes backup -o /mnt/FILES/Backups/hermes/hermes-backup-$(date +%Y%m%d-%H%M%S).zip`.
The guided Hermes step offers it (with its date), another zip, or a fresh `hermes setup`.
Outside the wizard:

```sh
./bootstrap.fish --only hermes
hermes --resume <session-id>     # optional: continue a session from the old machine
```

The Hermes phase sets the classic CLI as the default for normal launch and resume. The TUI
remains opt-in with `hermes --tui`. A fresh Hermes install
without a backup still needs provider sign-in. The desktop stow phase installs the terminal/editor
settings and Noctalia's Hyprland palette export is enabled on login. WezTerm, Herdr, Neovim, Hermes and
Yazi follow the Noctalia palette automatically and use Tokyo Night when the shell is not running; no
shortcut, skin or template setup is required (`integrations/theme/README.md`).

The zip contains every key and login. Keep `/mnt/FILES/Backups/hermes` private. Don't run the Hermes
gateway on two machines at once (cron jobs and bots would run twice).

---

## Step 7 — Personal setup (manual)

The bootstrap skips anything personal or interactive.

**Git identity:**

```sh
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"
```

**Salesforce orgs** (the desktop uses the real keychain; never set `SF_USE_GENERIC_UNIX_KEYCHAIN` here):

```sh
sf org login web --alias DEV
sf org list                           # confirm 'Connected'
```

**tauri-app:** copy `.env.example` to `.env` and fill `TMDB_API_KEY` / `RAWG_API_KEY`.

**Android (optional):** open Android Studio once; it installs the SDK into `~/Android/Sdk`, and
`conf.d/android.fish` picks it up in new shells.

**Neovim plugins:** run `nvim`, wait for lazy.nvim, then `:checkhealth`.

Wallpapers are already in `~/Pictures/Wallpapers` (stow package `wallpapers`).

**Bruno:** the AppImage is on the drive. After GitHub login, the opt-in `projects` phase clones the
private `rafaelsm993/apis-collection` repo into `/mnt/FILES/Projects/apis-collection`. The stowed
workspace opens both **Intelipost** and **Marketing Cloud - Curva ABC** from that checkout. Run the
projects step before first launching Bruno. If the FILES drive is not mounted and projects were
cloned under `~/Projects` instead, open the two collection folders from that checkout in Bruno.
Re-enter secrets from your vault; see the collection repo's README. Existing worktrees are left alone.

**Thunderbird ESR:** installed from Flathub with the other desktop Flatpaks. Add your mail accounts in the app.

**AULA Hub and Rapoo Hub:** open either from the app menu to configure your hardware in Vivaldi.
The `stow` phase adds the launchers, and `services` installs WebHID rules for the AULA F75 HE
receiver (`0c45:fefe`) and the Rapoo receiver (`24ae:1413`). Replug the receivers if they were
already connected when the rules were installed. Approve the device in the browser picker.

**VMs:** if the old install ran `sudo fish tests/vm-snap.fish export`, the `services` phase re-registers the
VM from `/mnt/FILES/VMs/<name>/<name>.xml` (disks and snapshots are already on the drive). Start it in virt-manager.

---

## Vivaldi look and feel

The `vivaldi` phase applies `apps/vivaldi/look-and-feel` (theme with its background image,
panels, toolbars, tabs, layouts, shortcuts) to `~/.config/vivaldi/Default`. It works before
Vivaldi's first launch and skips while Vivaldi is open (close it, then
`./bootstrap.fish --profile desktop --only vivaldi`). Passwords, cookies, history, bookmarks
and the Vivaldi account are never copied: sign in to Vivaldi Sync yourself.

- Your current look is saved into the repo automatically (`dotfiles-vivaldi-look.timer`: 2 min
  after login, then every 15 min). It only writes when the look changed; review and commit
  `apps/vivaldi/look-and-feel` like any other change. Run it now: `dotfiles-vivaldi-look export`.
- Compare the live browser with the repo copy: `dotfiles-vivaldi-look check`.
- Re-apply the repo copy over local tweaks (Vivaldi closed): `dotfiles-vivaldi-look restore --force`.
- The first restore keeps your previous settings file as `Preferences.before-look-restore`.

## Re-running later

The bootstrap is idempotent:

```sh
cd /mnt/FILES/Projects/dotfiles && git pull && ./bootstrap.fish
```

A second run on a configured machine should be all `skip` and `ok`.