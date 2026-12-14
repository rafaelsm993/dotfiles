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

## Step 2 — Get the repo

With the FILES drive (normal case):

```sh
sudo mkdir -p /mnt/FILES
sudo mount LABEL=FILES /mnt/FILES
cd /mnt/FILES/Projects/dotfiles
```

This mount lasts until reboot; the `appsdrive` phase adds the permanent fstab line.

After the bootstrap, every config is a symlink into this repo on the drive. If the drive is ever
missing, Hyprland crashes back to the login screen: log in on a TTY (Ctrl+Alt+F3) and mount it.

Without the drive:

```sh
sudo pacman -S --needed git
git clone https://github.com/rafaelsm993/dotfiles.git ~/Projects/dotfiles
cd ~/Projects/dotfiles
```

---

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

## Step 5 — Log out and back in

Needed for the fish login shell, mise on PATH, the `libvirt`/`docker` groups, the uwsm environment and
the Flatpak launchers. Then confirm:

```sh
./bootstrap.fish --only verify
flatpak list --installation=apps-drive --app      # desktop apps, if the FILES drive is present
```

---

## Step 6 — Projects and Hermes (opt-in)

```sh
gh auth login
gh auth setup-git
./bootstrap.fish --only projects
```

Projects clone into `/mnt/FILES/Projects` (or `~/Projects` without the drive). Repos already there are
left alone. tauri-app gets Java 17 and the SF projects get Node 22 through `mise.local.toml`.

Hermes: on the old machine run `hermes backup -o /mnt/FILES/Backups/hermes/hermes-backup-$(date +%Y%m%d-%H%M%S).zip`.
Then here:

```sh
./bootstrap.fish --only hermes
hermes --resume <session-id>     # optional: continue a session from the old machine
```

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
VM from `/mnt/FILES/VMs/<name>.xml` (disks and snapshots are already on the drive). Start it in virt-manager.

---

## Re-running later

The bootstrap is idempotent:

```sh
cd /mnt/FILES/Projects/dotfiles && git pull && ./bootstrap.fish
```

A second run on a configured machine should be all `skip` and `ok`.
