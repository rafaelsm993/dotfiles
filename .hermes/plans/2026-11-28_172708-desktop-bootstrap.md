# Desktop bootstrap (tools + desktop settings) Implementation Plan

> Execution: run it inline in the foreground. Steps that need sudo, a GitHub login or a secret are done by the
> user in his own terminal; the agent never types a password or prints a secret. The user commits himself:
> "Checkpoint" steps list the paths to review, and the agent does NOT run `git commit`.

Goal: extend `bootstrap.fish` so that one command on a fresh CachyOS (Hyprland/Noctalia) install reproduces
this machine's dev toolchains (Salesforce CLI, Rust, Node, Svelte/SvelteKit + Tauri prerequisites), apps, and
desktop settings (Hyprland, Noctalia, WezTerm, fish, nvim, fastfetch, GTK/Qt theme, cursor, Flameshot,
MangoHud). An opt-in phase clones and prepares the five projects.

Architecture: the existing WSL bootstrap (`bootstrap.fish` + `scripts/lib.fish` + data files) already has
idempotent phases, `--dry-run`, and stow conflict backup. This plan adds a `--profile wsl|desktop` switch
(auto-detected from `/proc/version`), per-profile data files (`scripts/<list>-desktop.txt`), and new desktop
phases. Pure helpers go in `scripts/lib.fish` and are unit tested by a small fish test runner (`tests/`).
Acceptance testing happens on the CachyOS VM `cachyos` (libvirt, 192.168.122.110), reverted to a disk
snapshot between runs.

Tech stack: fish 4.9.3, GNU Stow 2.4.1, pacman + yay (AUR), flatpak, mise 2026.7 (node, java, npm-backend
tools), rustup, jq 1.8.2, gh, libvirt/virsh, qemu-img.

---

## Decisions (answers from the 2026-11-28 Q&A)

| # | Decision | Source |
|---|---|---|
| A1 | Default install = dev tools + desktop core + these apps: Discord, Blender, OBS, RecompLauncher (AppImage), Spotify (Flatpak), Bitwarden, Vivaldi | user |
| A1a | AUR packages android-studio, curseforge, rpcs3-bin are installed | user (confirmed) |
| A1b | Games and launchers not named (steam, cachyos-gaming-meta, heroic, lutris…) are NOT installed | **assumed** |
| A1c | `obsidian` is installed, because the `obisidian-journal` project is an Obsidian vault | **my addition** |
| A2 | Repo gains the small theme set: GTK 3/4 (`settings.ini`, `gtk.css`), `qt6ct.conf`, `flameshot.ini`, `MangoHud.conf`; the Bibata cursor is installed (pacman `bibata-cursor-theme`) | user |
| A2a | `mimeapps.list` is NOT stowed (apps rewrite it in place, and it holds random per-machine Thunderbird/Discord IDs). Defaults come from `scripts/mimeapps-desktop.txt` and are applied with `xdg-mime` | **my adjustment** of A2 |
| A3 | WezTerm is the standard terminal. kitty gets no config and is never launched. It stays installed because `cachyos-hypr-noctalia` hard-depends on it. Dolphin's terminal → wezterm (`kdeglobals`) | user + measured dependency |
| A3a | Remove `export TERM=xterm-kitty` from `uwsm/.config/uwsm/env`. Terminals set their own TERM; a session-wide kitty TERM is wrong under WezTerm | **my addition** |
| A4 | Projects: opt-in phase `projects` (`--with projects`), clones with `gh repo clone`, and requires `gh auth login` first | user |
| A4a | Projects go to `/mnt/FILES/Projects` when the FILES drive is mounted (as on this host today), else `~/Projects`. The repo the bootstrap runs from is never cloned a second time | user (Q3) + **my addition** |
| A5 | Node: the global mise default is `latest`; `tramontina-sf` and `tramontina-cgapp` get node 22 through a git-excluded `mise.local.toml` | user |
| A5a | `@salesforce/cli` moves from npm globals to a mise npm-backend tool, so `sf` stays on PATH under both node 22 and latest (a global npm package of one node version disappears when mise switches versions) | **my addition** (needed for A5) |
| A5b | Claude Code and the Copilot CLI are also installed as mise npm-backend tools, for the same reason | user (confirmed) |
| A5c | `tauri-app` gets `java = temurin-17` in its `mise.local.toml` (its Android docs require JDK 17) | **my addition** |
| A6 | Test target is the VM, which runs the Hyprland (Noctalia) edition, the same as this host | user |
| A7 | This host is NOT re-bootstrapped and is NOT migrated to mise node. Everything is proven on the VM first; host changes are limited to the repo edits (Tasks 18-19). Decide on the host later | user (deferred) |
| A8 | `playerctl` is added because `hyprland.lua` binds media keys to it and it isn't installed today (those binds are dead on this host) | **my addition** |
| A10 | Apps live on the `/mnt/FILES` drive (label `FILES`, btrfs) as a Flatpak custom installation `apps-drive` (`/mnt/FILES/Apps/flatpak`) plus AppImages (`/mnt/FILES/Apps/AppImages`). Flatpak: Blender, Bitwarden, Discord, OBS, Obsidian, Spotify. AppImage: RecompLauncher | user |
| A10a | Vivaldi stays a pacman package on the OS partition: `hyprland.lua` (`browser = "vivaldi"`), `uwsm/env` and `conf.d/browser.fish` (`BROWSER=vivaldi-stable`) and the MIME defaults call it by name, and the browser must work without the drive | **my addition** |
| A10b | The drive is matched by label (`LABEL=FILES`), not UUID, so the VM test can use a stand-in disk with the same label | **my addition** |
| A10c | No `FILES` partition present → the apps-drive phase warns and Flatpaks install per user (`--user`); nothing fails | **my addition** |
| A11 | Wallpapers (6 files, 17M, `~/Pictures/Wallpapers`) become stow package `wallpapers`. The repo is PUBLIC, so they become public | user |
| A12 | Hermes: opt-in phase `hermes` (`--with hermes`) installs Hermes with the official installer and restores the newest `hermes-backup-*.zip` from `/mnt/FILES/Backups/hermes/` with `hermes import --force`. The zip is a full `hermes backup` of this host: every profile, memory, skill, cron job, config, `.env`, `auth.json` and the session database (`state.db`). It never goes into the repo | user |
| A12a | "Import the current session": `state.db` in the backup carries this session, so in the VM it continues with `hermes --resume <session-id>` | user + measured (`hermes import --help`, docs "Backup & Transfer") |
| A12b | In the VM no Hermes gateway is started: the gateway runs the cron scheduler and the Telegram bot, which must not run twice (the host's `hermes-gateway.service` is running). `hermes pause` is NOT used: it also blocks interactive CLI turns, so `--resume` would not work | **my addition**, corrected after reading `hermes pause --help` |
| A13 | VM save states = `tests/vm-snap.fish`: internal qcow2 snapshots of every VM disk plus a copy of the UEFI NVRAM and the domain XML, under `/mnt/FILES/VMs/snapshots/cachyos/<name>/`. Two snapshots: `post-instal` (the VM as it is now, taken first) and `test-ready` (SSH, stand-in drive, baseline). Every test run starts from `test-ready` | user + **my design** |
| A14 | The dotfiles repo stays on `/mnt/FILES`; the desktop requires that drive (stow links point into it). Documented in README and FRESH-INSTALL-DESKTOP | user (after the unplug test) |
| A15 | Bruno: AppImage from usebruno/bruno on the apps drive; stow package `bruno` (preferences.json + workspace.yml). The Intelipost collection exists only on tramontina-sf branch `Intelipost-API`, so projects.txt gains a worktrees field and creates `tramontina-sf-intelipost` | user + **my design** |
| A16 | Noctalia changes are tracked in git: measured 2026-11-28, `noctalia msg config-set` writes through the stow symlink into the repo file | user, verified |
| A17 | The host is not migrated; it will be reformatted with this setup. The VM moves with the FILES drive: `vm-snap.fish export` saves XML + NVRAM to /mnt/FILES/VMs, the services phase re-defines it | user + **my design** |
| A9 | The virtualization stack set up today (libvirt sockets, `libvirt` group, ufw rules for virbr0) is part of the desktop profile | **my addition** |

## Current context (all read-only checks, 2026-11-28 ~17:00 -03)

Repo `/mnt/FILES/Projects/dotfiles` (branch `main`, in sync with `origin/main`, GitHub repo is **PUBLIC**):
- `bootstrap.sh` (39 lines): a POSIX shim that installs fish/git/stow, then runs `exec fish bootstrap.fish "$@"`.
- `bootstrap.fish` (465 lines): WSL-only. `STOW_PACKAGES fish nvim fastfetch mise herdr`.
  `PHASES packages wslconf stow mise npm omp herdr shell git verify`. `phase_verify` FAILS on any machine
  without `SF_USE_GENERIC_UNIX_KEYCHAIN`, which is wrong on the desktop (lines 409-416).
- `scripts/lib.fish` (60 lines): `log_*`, `run` (dry-run aware), `have`, `read_list`, `pkg_installed`.
- `scripts/packages.txt` (29 packages), `scripts/npm-globals.txt` (`@salesforce/cli prettier prettier-plugin-apex`),
  `mise/.config/mise/config.toml` (`java = "temurin-21"`, `node = "24"`).
- Stow packages: fastfetch fish herdr hypr mise noctalia nvim uwsm wezterm. On this host all are fully
  stowed except `mise` (1 pending link, so mise is not active here).
- `bootstrap.fish` and `scripts/lib.fish` pass `fish --no-execute` but FAIL `fish_indent --check` (existing
  style). Lint gate: `fish --no-execute` for every touched file, `fish_indent --check` for NEW files only.
- Worktree is dirty with the user's own edits. Do not stage or revert them:
  `fish/.config/fish/completions/copilot.fish`, `fish/.config/fish/config.fish` (vi mode block),
  `fish/.config/fish/fish_variables`, `nvim/.config/nvim/lua/matugen.lua`, and two untracked plan files.

**Secret in a public repo:** `fish/.config/fish/fish_variables` line 4 holds `SETUVAR --export TAVILY_API_KEY:…`.
It was introduced in commit `6b1f4db`, which is on `origin/main`. It is the only KEY/TOKEN/SECRET/PASS
universal var (checked by name only; the value was not printed). Task 0 handles it.

This host (what "current settings" means):
- 222 native explicit pacman packages, 3 AUR (`android-studio curseforge rpcs3-bin`), 1 Flatpak app
  (`com.spotify.Client`, flathub, user). RecompLauncher is `~/.local/share/applications/RecompLauncher_0.90.0-beta.45_amd64.AppImage`
  plus a hand-made `recomp-launcher.desktop` (`Exec=<AppImage> --no-sandbox`). Upstream is
  `elripalda/RecompLauncher`; all its releases are prereleases (newest seen: `v0.90.0-beta.70`, asset
  `RecompLauncher_0.90.0-beta.70_amd64.AppImage`), so `/releases/latest` does not work.
- Node on this host is NOT mise: `~/.local/bin/node -> ~/.hermes/node/bin/node` (v22.23.1, Hermes' bundled
  node), npm prefix `~/.local`, globals `@salesforce/cli@2.159.7`, `@anthropic-ai/claude-code`, `tree-sitter-cli`.
- sf plugins (user): `@salesforce/plugin-lightning-dev`, `@ind-rcg/modeler-sfdx-cli-plugin`,
  `@salesforce/lwc-dev-mobile`. There is no `~/.config/sf/unsignedPluginAllowList.json`.
- Rust: pacman `rustup`, `stable-x86_64-unknown-linux-gnu` default.
- Unmanaged config that A2 brings in: `~/.config/gtk-3.0/{settings.ini,gtk.css}`, `~/.config/gtk-4.0/gtk.css`
  (both `gtk.css` = `@import url("noctalia.css");`; `noctalia.css` is generated by Noctalia and stays unmanaged),
  `~/.config/qt6ct/qt6ct.conf` (`colors/noctalia.conf` is generated and stays unmanaged),
  `~/.config/flameshot/flameshot.ini`, `~/.config/MangoHud/MangoHud.conf`. gsettings: gtk-theme
  `adw-gtk3-dark`, color-scheme `prefer-dark`, cursor-theme `Bibata-Modern-Ice`. `~/.icons/default/index.theme`
  inherits Bibata-Modern-Ice. `kdeglobals` has `TerminalApplication=kitty`.
- Unmanaged `~/.config/fish/conf.d/android-sf-mobile.fish` sets `ANDROID_HOME`, `ANDROID_SDK_ROOT`,
  `ANDROID_AVD_HOME`, Android PATH entries and `JAVA_HOME=/usr/lib/jvm/java-17-openjdk`. Its JAVA_HOME is
  overwritten by the stowed `conf.d/java.fish`, which runs later; that is a no-op here because `mise where java` fails.
- Hardcoded `/home/user` paths in the repo: `fish_variables` (HERMES_HOME, fish_user_paths) and
  `noctalia/settings.json` (`avatarImage /home/user/.face`, wallpaper dir `/home/user/Pictures/Wallpapers`,
  which has 6 files / 17M and is NOT in the repo).
- `cachyos-hypr-noctalia` depends on: adw-gtk-theme, kitty, noctalia, qt6ct, nwg-look, uwsm,
  xdg-desktop-portal-hyprland, dolphin, wl-clipboard… `kwriteconfig6` is owned by `kconfig`.

Projects (`/mnt/FILES/Projects`, all `github.com/rafaelsm993/*`):

| Dir | Remote repo | Needs |
|---|---|---|
| dotfiles | dotfiles | stow, fish |
| obisidian-journal | obisidian-journal | Obsidian app |
| tauri-app | tauri-project | node + `npm ci`, rustup stable, `webkit2gtk-4.1 libsoup3 base-devel openssl librsvg` (docs/BUILD_AND_RUN.md:16), Playwright chromium (`test:ui`), `.env` with TMDB/RAWG keys (manual), Android: SDK + JDK 17 (optional) |
| tramontina-sf | tramontina-sf | node 22, sf CLI + lightning-dev plugin, `npm ci` (sfdx-lwc-jest, eslint, prettier-plugin-apex) |
| tramontina-cgapp | tramontina-cgapp | node 22, sf CLI + `@ind-rcg/modeler-sfdx-cli-plugin` (its `.vscode/settings.json` points at `~/.local/share/sf/node_modules/@ind-rcg/...`) |

VM: `cachyos` is running, the disk `/mnt/FILES/VMs/cachyos.qcow2` (7.6G used) is installed and the ISO is
ejected, DHCP lease `192.168.122.110` (hostname `cachyos-x8664`). The VM username has not been checked
(see Task 1).

---

## File map

Create:
- `tests/run.fish`, `tests/test_lib.fish`, `tests/test_bootstrap.fish`
- `scripts/packages-wsl.txt`, `scripts/packages-desktop.txt`, `scripts/aur-desktop.txt`,
  `scripts/flatpak-desktop.txt`, `scripts/appimages-desktop.txt`, `scripts/sf-plugins.txt`,
  `scripts/mimeapps-desktop.txt`, `scripts/projects.txt`
- Stow packages: `gtk/.config/gtk-3.0/settings.ini`, `gtk/.config/gtk-3.0/gtk.css`, `gtk/.config/gtk-4.0/gtk.css`,
  `qt6ct/.config/qt6ct/qt6ct.conf`, `flameshot/.config/flameshot/flameshot.ini`,
  `mangohud/.config/MangoHud/MangoHud.conf`, `fish/.config/fish/conf.d/android.fish`,
  `wallpapers/Pictures/Wallpapers/*` (6 images), `scripts/apps-drive.conf`, `tests/vm-snap.fish`
- `docs/FRESH-INSTALL-DESKTOP.md`

Modify:
- `scripts/lib.fish` (append helpers), `bootstrap.fish` (profile, args, phases), `scripts/packages.txt`,
  `scripts/npm-globals.txt`, `mise/.config/mise/config.toml`, `uwsm/.config/uwsm/env`, `README.md`

Test command (the whole suite): `fish tests/run.fish`

---

## Execution order

The user wants the process simulated on the VM before anything else, so the work runs in this order:
1. Task 1 (the VM save states), right away. It does not depend on any code.
2. Tasks 2-20 (Task 0 dropped), all in the repo on the host.
3. Tasks 21-22 on the VM, reverting to `test-ready` between attempts.
The host is not touched beyond the repo (A7).

## Task 0: Get the Tavily key out of the public repo — DROPPED 2026-11-28: the user no longer uses Tavily. Skip this task.

(kept for reference only)

### Original Task 0

Objective: no secret in `fish_variables`; the key keeps working on this host.

Run these in an interactive fish on the host. The value goes to a file, never to the screen:
```fish
echo "set -gx TAVILY_API_KEY $TAVILY_API_KEY" > ~/.config/fish/conf.d/secrets.fish
chmod 600 ~/.config/fish/conf.d/secrets.fish
set -eU TAVILY_API_KEY
```
`~/.config/fish/conf.d/` is a real directory (stow `--no-folding`), so `secrets.fish` is not inside the repo.

Verify:
```fish
grep -c TAVILY /mnt/FILES/Projects/dotfiles/fish/.config/fish/fish_variables
fish -i -c 'set -q TAVILY_API_KEY; and echo present'
```
Expected: `0`, then `present`.

Then **rotate the key** in the Tavily dashboard. It is in public history (`6b1f4db`), so removing it from the
file does not un-leak it. After rotating, update `secrets.fish` with the new key. Rewriting git history is
the user's call and is not part of this plan.

## Task 1: VM save states (do this first) — DONE 2026-11-28 18:03 (baseline: 168 explicit packages, VMUSER=user)

Objective: a `post-instal` save state of the VM exactly as it is now, then a `test-ready` one (SSH, a stand-in
FILES drive, a package baseline), and a one-command revert to either.

State measured 2026-11-28 ~18:00: domain `cachyos` running; disk `/mnt/FILES/VMs/cachyos.qcow2` (vda, 60G,
owned by libvirt-qemu, mode 0600); the ISO is still in `sda` and the boot order is `cdrom,hd`; NVRAM is
`/var/lib/libvirt/qemu/nvram/cachyos_VARS.fd` (raw); no snapshots; SSH port 22 in the guest is closed; the host
has no SSH key (`~/.ssh/*.pub` missing). Guest hostname `cachyos-x8664`, IP 192.168.122.110.

Why not `virsh snapshot-create`: libvirt refuses internal snapshots of domains with raw pflash NVRAM, and
reverting external snapshots is fragile. Instead, offline `qemu-img snapshot` (internal, inside the qcow2, no
extra copy) plus a copy of the NVRAM and XML is simple and exact. The VM must be shut off while saving, so a
save state is a powered-off checkpoint, not a RAM image.

Step 1: create `tests/vm-snap.fish` (host-only helper, never run by `tests/run.fish`, which only picks up `test_*.fish`):
```fish
#!/usr/bin/env fish
# Save states for the bootstrap test VM: an internal qcow2 snapshot of every
# disk, plus copies of the UEFI NVRAM and the domain XML.
#   sudo fish tests/vm-snap.fish save NAME     shut down (if needed), snapshot, restart if it was running
#   sudo fish tests/vm-snap.fish revert NAME   power off, restore XML + disks + NVRAM (VM stays off)
#   sudo fish tests/vm-snap.fish list
#   sudo fish tests/vm-snap.fish delete NAME
# VM_DOMAIN overrides the domain (default: cachyos).

set -g dom cachyos
set -q VM_DOMAIN; and set dom $VM_DOMAIN
set -g store /mnt/FILES/VMs/snapshots/$dom

function v
    virsh -q -c qemu:///system $argv
end

function is_off
    string match -q 'shut off' -- (v domstate $dom)
end

function disks
    v domblklist $dom --details | awk '$1 == "file" && $2 == "disk" { print $4 }'
end

function nvram
    v dumpxml --inactive $dom | string match -r -g '<nvram[^>]*>([^<]+)</nvram>'
end

function has_snap --argument-names disk name
    qemu-img snapshot -l $disk | string match -q -r "^\s*\d+\s+$name\s"
end

function stop_vm
    is_off; and return 0
    v shutdown $dom >/dev/null
    for i in (seq 120)
        is_off; and return 0
        sleep 1
    end
    echo "VM did not shut down within 120 s. Force it: virsh -c qemu:///system destroy $dom" >&2
    return 1
end

function die
    echo $argv >&2
    exit 1
end

if test (id -u) -ne 0
    die "run as root: sudo fish $(status filename) $argv"
end
set -l cmd $argv[1]
set -l name $argv[2]
if contains -- "$cmd" save revert delete; and test -z "$name"
    die "usage: vm-snap.fish save|revert|delete NAME, or vm-snap.fish list"
end

switch "$cmd"
    case save
        set -l was_running 1
        is_off; and set was_running 0
        stop_vm; or exit 1
        mkdir -p $store/$name
        for d in (disks)
            has_snap $d $name; and qemu-img snapshot -d $name $d
            qemu-img snapshot -c $name $d; or die "snapshot of $d failed"
            echo "saved  $d @ $name"
        end
        cp (nvram) $store/$name/VARS.fd
        v dumpxml --inactive $dom >$store/$name/domain.xml
        echo "saved  NVRAM + domain XML in $store/$name"
        test $was_running -eq 1; and v start $dom
    case revert
        test -f $store/$name/domain.xml; or die "no save state '$name' in $store"
        is_off; or v destroy $dom
        v define $store/$name/domain.xml >/dev/null
        for d in (disks)
            if has_snap $d $name
                qemu-img snapshot -a $name $d; or die "revert of $d failed"
                echo "reverted $d @ $name"
            else
                echo "warn: $d has no snapshot '$name' - left as it is"
            end
        end
        cp $store/$name/VARS.fd (nvram)
        echo "reverted to '$name'. Start it: virsh -c qemu:///system start $dom"
    case list
        ls -1 $store 2>/dev/null
        for d in (disks)
            echo "== $d"
            # -U: read-only peek, works while the VM holds the image lock.
            qemu-img snapshot -l -U $d
        end
    case delete
        is_off; or die "shut the VM down first: deleting a snapshot writes to the disk"
        for d in (disks)
            has_snap $d $name; and qemu-img snapshot -d $name $d
        end
        rm -rf $store/$name
        echo "deleted '$name'"
    case '*'
        die "usage: vm-snap.fish save|revert|delete NAME, or vm-snap.fish list"
end
```
Check it parses: `fish --no-execute tests/vm-snap.fish`. Expected: no output, exit 0. Then
`fish tests/vm-snap.fish list` without sudo. Expected: `run as root: sudo fish tests/vm-snap.fish list` and exit 1.

Step 2: save the VM exactly as it is now (the user runs this; it needs sudo):
```fish
sudo fish tests/vm-snap.fish save post-instal
sudo fish tests/vm-snap.fish list
```
Expected: `saved  /mnt/FILES/VMs/cachyos.qcow2 @ post-instal`, `saved  NVRAM + domain XML in
/mnt/FILES/VMs/snapshots/cachyos/post-instal`, and the VM boots again. `list` prints `post-instal` plus a
`qemu-img` table with one row tagged `post-instal`. If the shutdown times out, the guest is probably at a
"save your work?" prompt: close it in the console and run the save again.

Step 3: eject the installer ISO and boot from disk only (the installed system no longer needs it). The VM must be off:
```fish
virsh -c qemu:///system shutdown cachyos   # wait until domstate says "shut off"
virsh -c qemu:///system change-media cachyos sda --eject --config
/usr/bin/python3 /usr/bin/virt-xml cachyos --edit --boot hd
virsh -c qemu:///system dumpxml cachyos --inactive | grep -E "boot dev|<source file"
```
Expected: one `<boot dev='hd'/>`, and only `cachyos.qcow2` as `<source file>`. Use `/usr/bin/python3` for
`virt-xml`, because the agent shell's PATH has a python without `gi`. If `virsh` says permission denied, the
host login predates the `libvirt` group: log out and back in, or wrap the command as `echo '<cmd>' | newgrp libvirt`.

Step 4: add the stand-in FILES drive (A10b), still with the VM off:
```fish
sudo qemu-img create -f qcow2 /mnt/FILES/VMs/apps-test.qcow2 40G
sudo chown libvirt-qemu:libvirt-qemu /mnt/FILES/VMs/apps-test.qcow2
virsh -c qemu:///system attach-disk cachyos /mnt/FILES/VMs/apps-test.qcow2 vdb --driver qemu --subdriver qcow2 --config
virsh -c qemu:///system start cachyos
```

Step 5: in the VM console (virt-manager), as the VM user:
```sh
whoami
sudo systemctl enable --now sshd
sudo ufw allow ssh
sudo mkfs.btrfs -L FILES /dev/vdb
lsblk -o NAME,LABEL,FSTYPE /dev/vdb
```
Expected: `vdb  FILES  btrfs`. Record `whoami` as VMUSER. If it is not `user`, the hardcoded `/home/user`
paths listed above (wallpaper, avatar, fish_user_paths, `HERMES_HOME`) won't resolve in the VM. Expect those
checks to fail, and don't treat it as a bootstrap bug.

Step 6: on the host, create an SSH key (none exists yet) and copy it in:
```fish
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 -N ''
set -Ux VMUSER <name-from-step-5>
ssh-copy-id $VMUSER@192.168.122.110
ssh $VMUSER@192.168.122.110 'grep ^NAME= /etc/os-release; pacman -Q cachyos-hypr-noctalia rsync'
```
Expected: `NAME="CachyOS Linux"` and two version lines. If `rsync` is missing:
`ssh -t $VMUSER@192.168.122.110 sudo pacman -S --needed rsync`.
`-N ''` makes a key without a passphrase. Drop it to be prompted for one.

Step 7: record the package baseline (scratch dir, not the repo):
```fish
ssh $VMUSER@192.168.122.110 pacman -Qqe > $TMPDIR/vm-baseline.txt
wc -l < $TMPDIR/vm-baseline.txt
```
Record the count. It is not run here.

Step 8: save the starting point that every test run reverts to:
```fish
sudo fish tests/vm-snap.fish save test-ready
sudo fish tests/vm-snap.fish list
```
Expected: `saved … cachyos.qcow2 @ test-ready` AND `saved … apps-test.qcow2 @ test-ready`. `list` shows
`post-instal` and `test-ready`.

Re-run the whole process from scratch at any time:
```fish
sudo fish tests/vm-snap.fish revert test-ready
virsh -c qemu:///system start cachyos
```
`revert post-instal` goes back to the untouched install: one disk, ISO attached, boot order `cdrom,hd`. Its
saved XML predates the stand-in drive, so `apps-test.qcow2` is detached and left as it is.

Checkpoint (user commits): `tests/vm-snap.fish`.

---

## Task 2: Test runner + characterization test for `read_list`

**Files:** Create `tests/run.fish`, `tests/test_lib.fish`

Step 1: create `tests/run.fish`:
```fish
#!/usr/bin/env fish
# Tiny test runner: sources tests/test_*.fish, runs every test_* function.
# A test passes when its function returns 0. Usage: fish tests/run.fish

set -g REPO_ROOT (realpath (dirname (status filename))/..)
source $REPO_ROOT/scripts/lib.fish

function assert_eq --argument-names expected actual
    if test "$expected" = "$actual"
        return 0
    end
    echo "    expected: '$expected'"
    echo "    actual:   '$actual'"
    return 1
end

function assert_contains --argument-names needle
    if string match -q -- "*$needle*" $argv[2..-1]
        return 0
    end
    echo "    output does not contain: '$needle'"
    return 1
end

for file in $REPO_ROOT/tests/test_*.fish
    source $file
end

set -l pass 0
set -l fail 0
for fn in (functions --names | string match 'test_*')
    if $fn
        set pass (math $pass + 1)
        echo "  ok $fn"
    else
        set fail (math $fail + 1)
        echo "FAIL $fn"
    end
end
echo "# pass $pass, fail $fail"
test $fail -eq 0
```

Step 2: create `tests/test_lib.fish` with the characterization test. `read_list` already exists, so this
one is green by design; it protects the helper the new code depends on:
```fish
# Unit tests for scripts/lib.fish helpers.

function test_read_list_strips_comments_and_blanks
    set -l f (mktemp)
    printf '%s\n' '# header' '' '  fish  ' git >$f
    set -l got (read_list $f)
    rm -f $f
    assert_eq 2 (count $got); or return 1
    assert_eq fish $got[1]; or return 1
    assert_eq git $got[2]
end
```

Step 3: run `fish tests/run.fish`. Expected: `  ok test_read_list_strips_comments_and_blanks` then `# pass 1, fail 0`.

Step 4: lint: `fish --no-execute tests/run.fish tests/test_lib.fish; and fish_indent --check tests/run.fish tests/test_lib.fish`.
Expected: no output, exit 0. If `fish_indent --check` complains, run `fish_indent -w` on the file and re-check.

## Task 3: `detect_profile` (RED → GREEN)

**Files:** Modify `tests/test_lib.fish`, `scripts/lib.fish`

Step 1: append to `tests/test_lib.fish`:
```fish
function test_detect_profile_wsl
    set -l f (mktemp)
    echo 'Linux version 6.6.87.2-microsoft-standard-WSL2' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq wsl "$got"
end

function test_detect_profile_desktop
    set -l f (mktemp)
    echo 'Linux version 7.3.6-1-cachyos' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq desktop "$got"
end
```
Step 2: `fish tests/run.fish`. Expected: both new tests FAIL (`fish: Unknown command: detect_profile`), `# pass 1, fail 2`.

Step 3: append to `scripts/lib.fish`:
```fish

# "wsl" when the kernel reports Microsoft, "desktop" otherwise.
# $argv[1] replaces /proc/version (tests pass a fixture file).
function detect_profile
    set -l version_file /proc/version
    set -q argv[1]; and set version_file $argv[1]
    if grep -qi microsoft $version_file 2>/dev/null
        echo wsl
    else
        echo desktop
    end
end
```
Step 4: `fish tests/run.fish`. Expected: `# pass 3, fail 0`.

## Task 4: `profile_list` (RED → GREEN)

Step 1: append to `tests/test_lib.fish`:
```fish
function test_profile_list_merges_shared_and_profile_files
    set -l d (mktemp -d)
    printf '%s\n' a b >$d/packages.txt
    printf '%s\n' '# desktop only' c >$d/packages-desktop.txt
    set -l got (profile_list $d packages desktop)
    rm -rf $d
    assert_eq 'a b c' "$got"
end

function test_profile_list_tolerates_missing_files
    set -l d (mktemp -d)
    printf '%s\n' a >$d/packages.txt
    set -l got (profile_list $d packages wsl)
    set -l none (profile_list $d aur wsl)
    rm -rf $d
    assert_eq a "$got"; or return 1
    assert_eq 0 (count $none)
end
```
Step 2: run. Expected: `# pass 3, fail 2`.

Step 3: append to `scripts/lib.fish`:
```fish

# Entries of <dir>/<base>.txt (shared) followed by <dir>/<base>-<profile>.txt.
# Either file may be absent.
function profile_list --argument-names dir base profile
    read_list $dir/$base.txt
    read_list $dir/$base-$profile.txt
    return 0
end
```
Step 4: run. Expected: `# pass 5, fail 0`.

## Task 5: `stow_conflicts` (RED → GREEN)

Why: the current backup logic only checks `~/.config/<pkg>`. The new `gtk` package targets `~/.config/gtk-3.0`,
and the CachyOS Hyprland skeleton pre-creates `~/.config/{gtk-3.0,gtk-4.0,qt6ct,hypr,noctalia,uwsm,fish}`, so
real files there would block stow. The fix is to read stow's own conflict lines (message strings verified in
`/usr/share/perl5/vendor_perl/Stow.pm:546,645`) and back up each blocking path.

Step 1: append to `tests/test_lib.fish`:
```fish
function test_stow_conflicts_reports_real_files
    set -l d (mktemp -d)
    mkdir -p $d/repo/pkg/.config/app $d/home/.config/app
    echo repo >$d/repo/pkg/.config/app/conf
    echo local >$d/home/.config/app/conf
    set -l got (stow_conflicts $d/repo $d/home pkg)
    rm -rf $d
    assert_eq .config/app/conf "$got"
end

function test_stow_conflicts_empty_when_clean
    set -l d (mktemp -d)
    mkdir -p $d/repo/pkg/.config/app $d/home
    echo repo >$d/repo/pkg/.config/app/conf
    set -l got (stow_conflicts $d/repo $d/home pkg)
    rm -rf $d
    assert_eq 0 (count $got)
end
```
Step 2: run. Expected: `# pass 5, fail 2`. The clean test also fails here: an unknown command prints an error,
so `count` is 1.

Step 3: append to `scripts/lib.fish`:
```fish

# Paths (relative to $target) that would block `stow $pkg`: real files or
# foreign symlinks. Parsed from stow's dry-run conflict report.
function stow_conflicts --argument-names dir target pkg
    set -l out (stow -n --no-folding --target=$target --dir=$dir $pkg 2>&1)
    string match -rg 'over existing (?:non-directory |directory )?target (\S+)' -- $out
    string match -rg 'existing target is not owned by stow: (\S+)' -- $out
    return 0
end
```
Step 4: run. Expected: `# pass 7, fail 0`. If the first test prints `actual: ''`, print the raw report with
`stow -n -v --no-folding --target=<home> --dir=<repo> pkg` and adjust the regex to the exact wording. Don't
weaken the test.

## Task 6: `mise_local_toml` and `pick_asset` (RED → GREEN)

Step 1: append to `tests/test_lib.fish`:
```fish
function test_mise_local_toml_renders_tools
    set -l got (mise_local_toml node=22 java=temurin-17)
    assert_eq 3 (count $got); or return 1
    assert_eq '[tools]' $got[1]; or return 1
    assert_eq 'node = "22"' $got[2]; or return 1
    assert_eq 'java = "temurin-17"' $got[3]
end

function test_pick_asset_takes_newest_matching_release
    set -l json '[{"assets":[{"name":"a.txt","browser_download_url":"u1"},{"name":"X_amd64.AppImage","browser_download_url":"u2"}]},{"assets":[{"name":"Y_amd64.AppImage","browser_download_url":"u3"}]}]'
    set -l got (echo $json | pick_asset _amd64.AppImage)
    assert_eq u2 "$got"
end
```
Step 2: run. Expected: `# pass 7, fail 2`.

Step 3: append to `scripts/lib.fish`:
```fish

# mise.local.toml body from "tool=version" words, e.g. node=22 java=temurin-17.
function mise_local_toml
    echo '[tools]'
    for pair in $argv
        set -l kv (string split -m1 '=' -- $pair)
        echo "$kv[1] = \"$kv[2]\""
    end
end

# stdin: GitHub "list releases" JSON (newest first). Prints the download URL
# of the first asset whose name ends with $suffix. Prereleases count, because
# RecompLauncher publishes nothing else.
function pick_asset --argument-names suffix
    jq -r --arg s $suffix '[.[].assets[] | select(.name | endswith($s)) | .browser_download_url][0] // empty'
end
```
(The jq filter was checked on the host against the same fixture and printed `u2`.)

Step 4: run. Expected: `# pass 9, fail 0`. Lint: `fish --no-execute scripts/lib.fish tests/test_lib.fish`.

Checkpoint (user commits): `tests/`, `scripts/lib.fish`.

---

## Task 7: Data files

**Files:** as listed. No code; Task 9's tests cover their use.

`scripts/packages.txt`: replace the whole file with the following. It is the shared list; the five WSL libs
move to `packages-wsl.txt`, and `github-cli` is new (the projects phase needs `gh`):
```text
# Explicit pacman packages shared by every profile (WSL and desktop).
# Profile additions live in packages-<profile>.txt (wsl, desktop).
# Regenerate a candidate list with: pacman -Qqe
#
# NOTE: base-devel is a package GROUP, not a package. bootstrap.fish detects
# groups via `pacman -Sqg` membership (see pkg_installed in scripts/lib.fish).

# --- base system ---
base
base-devel

# --- shell & prompt ---
fish

# --- core dev tools ---
git
github-cli
neovim
stow
mise
openssh

# --- CLI utilities ---
fd
ripgrep
fzf
jq
tree
less
man-db
unzip
zip
wget
lazygit
yazi
fastfetch
tree-sitter-cli

# --- clipboard (WSL interop + nvim) ---
wl-clipboard
xclip
```

`scripts/packages-wsl.txt`:
```text
# WSL-only additions to packages.txt.

# --- media / libs pulled in by tooling ---
ffmpeg
libxkbcommon
nss
at-spi2-core
cups
```

`scripts/packages-desktop.txt` (every name verified with `pacman -Si` on the host):
```text
# Desktop (CachyOS Hyprland/Noctalia) additions to packages.txt.

# --- desktop shell (CachyOS Hyprland edition) ---
cachyos-hypr-noctalia
hyprland
noctalia
uwsm
xdg-desktop-portal-hyprland
dolphin
gnome-keyring
xdg-user-dirs

# --- terminal (WezTerm is the standard; kitty only stays as a hard dependency) ---
wezterm

# --- fonts ---
ttf-jetbrains-mono
ttf-meslo-nerd
ttf-fantasque-nerd
noto-fonts
noto-fonts-cjk
noto-fonts-emoji

# --- theme ---
adw-gtk-theme
qt6ct
breeze-icons
bibata-cursor-theme
kconfig

# --- tools bound in hyprland.lua ---
flameshot
brightnessctl
playerctl
pavucontrol
wireplumber

# --- gaming overlay ---
mangohud
lib32-mangohud

# --- AUR helper (aur phase) ---
yay

# --- dev: containers, diff, shell helpers ---
docker
docker-compose
meld
zoxide
btop

# --- dev: Rust + Tauri (tauri-app docs/BUILD_AND_RUN.md) ---
rustup
webkit2gtk-4.1
libsoup3
openssl
librsvg
flatpak
flatpak-builder

# --- virtualization (virt-manager, qemu:///system) ---
qemu-full
libvirt
virt-manager
dnsmasq
edk2-ovmf

# --- apps (the rest are Flatpaks on the apps drive, see flatpak-desktop.txt) ---
vivaldi
vivaldi-ffmpeg-codecs
```

`scripts/aur-desktop.txt`:
```text
# AUR packages (desktop), installed with yay.
android-studio
curseforge
rpcs3-bin
```

`scripts/flatpak-desktop.txt`:
```text
# Flatpak apps from flathub. Installed into the "apps-drive" installation
# (/mnt/FILES/Apps/flatpak) when the FILES drive is mounted, else per user.
org.blender.Blender
com.bitwarden.desktop
com.discordapp.Discord
com.obsproject.Studio
md.obsidian.Obsidian
com.spotify.Client
```

`scripts/apps-drive.conf` (mount options copied from this host's `findmnt /mnt/FILES`, plus `nofail` added by the script):
```text
# device|mount point|fstype|mount options|apps subdir on the drive
LABEL=FILES|/mnt/FILES|btrfs|rw,nosuid,nodev,relatime,ssd,discard=async,space_cache=v2,subvol=/|Apps
```

`scripts/appimages-desktop.txt`:
```text
# name|github owner/repo|asset suffix
# Downloads the newest release asset (prereleases included) into
# /mnt/FILES/Apps/AppImages (or ~/.local/share/applications without the drive)
# and writes ~/.local/share/applications/<name>.desktop with TryExec, so the
# menu entry hides while the drive is unplugged.
RecompLauncher|elripalda/RecompLauncher|_amd64.AppImage
```

`scripts/sf-plugins.txt`:
```text
# Salesforce CLI plugins. All are added to ~/.config/sf/unsignedPluginAllowList.json
# so unsigned ones (the CG Cloud modeler) install without a prompt.
@salesforce/plugin-lightning-dev
@salesforce/lwc-dev-mobile
@ind-rcg/modeler-sfdx-cli-plugin
```

`scripts/mimeapps-desktop.txt`:
```text
# desktop-file|mime types (space separated), applied with xdg-mime.
vivaldi-stable.desktop|x-scheme-handler/http x-scheme-handler/https text/html application/xhtml+xml
```

`scripts/projects.txt`:
```text
# Cloned by the opt-in "projects" phase into /mnt/FILES/Projects when the FILES
# drive is mounted, else ~/Projects (needs: gh auth login).
# dir|github owner/repo|mise tools for mise.local.toml (tool=version, space separated)|prepare command
dotfiles|rafaelsm993/dotfiles||
obisidian-journal|rafaelsm993/obisidian-journal||
tauri-app|rafaelsm993/tauri-project|java=temurin-17|npm ci && npx playwright install chromium
# tramontina-sf: no prep - its .gitignore is "/*", so package.json, the lock
# file and jest.config.js are not in git and a fresh clone has nothing to install.
tramontina-sf|rafaelsm993/tramontina-sf|node=22|
tramontina-cgapp|rafaelsm993/tramontina-cgapp|node=22|
```

`scripts/npm-globals.txt`: replace with the following (sf moved to mise, see A5a):
```text
# Global npm packages, installed into the mise-managed default node.
# npm and corepack ship with node itself - do not list them here.
# CLIs that must work under every node version (sf, claude, copilot) are mise
# npm-backend tools in mise/.config/mise/config.toml instead.
prettier
prettier-plugin-apex
```

`mise/.config/mise/config.toml`: replace with:
```toml
[tools]
java = "temurin-21"
node = "latest"
# npm-backend tools: one install, on PATH under every node version
# (tramontina-sf / tramontina-cgapp pin node 22 via mise.local.toml).
"npm:@salesforce/cli" = "latest"
# Claude Code: release binary via the mise registry. The npm: package needs
# its postinstall script, which mise's aube installer skips by default.
claude = "latest"
"npm:@github/copilot" = "latest"
```

Verify: `fish -c 'source scripts/lib.fish; profile_list scripts packages desktop | count; profile_list scripts packages wsl | count'`.
Expected: `72` then `30` (counted from the blocks above: 25 shared + 47 desktop; 25 shared + 5 WSL). WSL gets
its old 29 packages plus `github-cli`.

## Task 8: Integration tests for the new CLI (RED)

**Files:** Create `tests/test_bootstrap.fish`

```fish
# Integration tests: run bootstrap.fish in --dry-run (no sudo, no changes).

function _boot
    fish $REPO_ROOT/bootstrap.fish $argv 2>&1
end

function test_unknown_profile_exits_2
    _boot --profile nope >/dev/null
    assert_eq 2 $status
end

function test_wsl_profile_keeps_wsl_phases
    set -l out (_boot --dry-run --profile wsl --only wslconf)
    assert_contains 'profile: wsl' $out; or return 1
    assert_contains 'Phase: /etc/wsl.conf' $out
end

function test_projects_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'projects' (opt-in: add --with projects)" $out
end

function test_only_projects_runs_projects_phase
    set -l out (_boot --dry-run --profile desktop --only projects)
    assert_contains 'Phase: projects' $out
end

function test_desktop_verify_does_not_require_sf_keychain
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains 'Phase: verification' $out; or return 1
    # The host's config.fish contains the export inside its WSL-only block, so
    # the old verify prints "ok ... present" here: any mention is the bug.
    if string match -q -- '*SF_USE_GENERIC_UNIX_KEYCHAIN*' $out
        echo '    desktop verify still checks the WSL keychain export'
        return 1
    end
end
```
Run `fish tests/run.fish`. Expected (RED): `# pass 10, fail 4`. `--profile` is still an unknown option, so
four tests fail on "unknown option". `test_unknown_profile_exits_2` already passes (exit 2 for an unknown
option); after Task 9 it guards the real profile validation.

## Task 9: Profile switch, `--with`, opt-in phases (GREEN for Task 8)

**Files:** Modify `bootstrap.fish`

Step 1: replace the header comment (lines 2-8) with:
```fish
#
# Bootstrap Arch Linux from these dotfiles: a WSL dev box or the CachyOS
# Hyprland desktop.
#
#   ./bootstrap.fish [--profile wsl|desktop] [--dry-run] [--force]
#                    [--only PHASE] [--skip PHASE] [--with PHASE]
#
# The profile is auto-detected (WSL kernel -> wsl, otherwise desktop).
# Every phase is idempotent: re-running is safe and mostly a no-op.
# Nothing here hardcodes a username - the current user is detected at runtime.
```

Step 2: replace lines 13-27 (from `set -g ONLY_PHASES` through `set -g PHASES packages wslconf ...`) with:
```fish
set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Phases that run only when named with --with or --only.
set -g OPT_IN_PHASES projects

# Order matters (both profiles):
#   stow before mise  (the mise config arrives via stow)
#   mise before npm   (node provides npm), before sfplugins (sf is a mise tool)
#   npm before herdr  (the herdr agent skill installs via npx)
#   packages before aur/flatpak/rust/services (yay, flatpak, rustup, libvirt)
#   appsdrive before flatpak/appimage (they install onto the drive)
function set_profile_vars
    switch $PROFILE
        case wsl
            # Not stowed in WSL: wezterm runs on the Windows host; hypr, noctalia,
            # uwsm, gtk, qt6ct, flameshot and mangohud are Wayland desktop only.
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr
            set -g PHASES packages wslconf stow mise npm sfplugins omp herdr shell git verify
        case desktop
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers
            set -g PHASES packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services desktop shell git projects verify
        case '*'
            return 1
    end
end
```

Step 3: replace `function usage ... end` (lines 29-39) with:
```fish
function usage
    echo "Usage: ./bootstrap.fish [options]"
    echo
    echo "  --profile NAME  wsl or desktop (default: auto-detected, now: $PROFILE)"
    echo "  --dry-run       print actions without executing them"
    echo "  --force         redo steps that are normally skipped when present"
    echo "  --only PHASE    run only these phases (repeatable)"
    echo "  --skip PHASE    skip these phases (repeatable)"
    echo "  --with PHASE    also run an opt-in phase: $OPT_IN_PHASES (repeatable)"
    echo "  --help          show this message"
    echo
    for p in wsl desktop
        set -l saved $PROFILE
        set PROFILE $p
        set_profile_vars
        echo "Phases ($p): $PHASES"
        set PROFILE $saved
    end
end
```

Step 4: in the argument `switch`, add these two cases directly above `case --help -h`:
```fish
        case --profile
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--profile needs wsl or desktop"; exit 2; end
            set -g PROFILE $argv[$i]
        case --with
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--with needs a phase name"; exit 2; end
            set -a WITH_PHASES $argv[$i]
```

Step 5: replace the phase validation loop (`for p in $ONLY_PHASES $SKIP_PHASES ... end`, lines 69-75) with:
```fish
if not set_profile_vars
    log_error "unknown profile: $PROFILE (valid: wsl desktop)"
    exit 2
end

for p in $ONLY_PHASES $SKIP_PHASES $WITH_PHASES
    if not contains $p $PHASES
        log_error "unknown phase for profile $PROFILE: $p"
        log_error "valid phases: $PHASES"
        exit 2
    end
end

function is_opted_out --argument-names phase
    contains $phase $OPT_IN_PHASES; and not contains $phase $WITH_PHASES $ONLY_PHASES
end
```

Step 6: in `should_run`, insert right after the `SKIP_PHASES` block:
```fish
    if is_opted_out $phase
        return 1
    end
```

Step 7: in `preflight`, replace the WSL detection block (lines 105-109) with:
```fish
    log_ok "profile: $PROFILE"
    if grep -qi microsoft /proc/version
        test $PROFILE = desktop; and log_warn "WSL kernel detected but --profile desktop was given"
    else
        test $PROFILE = wsl; and log_warn "not a WSL kernel - WSL-specific steps will be skipped"
    end
```

Step 8: in the main loop, replace
```fish
    else
        log_skip "phase '$p' (filtered out)"
    end
```
with
```fish
    else if is_opted_out $p
        log_skip "phase '$p' (opt-in: add --with $p)"
    else
        log_skip "phase '$p' (filtered out)"
    end
```

Step 9: add stub phases so the desktop profile parses before the real ones exist (Tasks 11-15 replace each
stub). Put this block above `# ---------------------------------------------------------------- main ----`:
```fish
for stub in aur appsdrive flatpak appimage sfplugins rust services desktop projects
    if not functions -q phase_$stub
        function phase_$stub --inherit-variable stub
            log_info "Phase: $stub"
            log_warn "not implemented yet"
        end
    end
end
```

Step 10: `fish tests/run.fish`. Expected: `test_desktop_verify_does_not_require_sf_keychain` still FAILS
(verify not reworked yet). Everything else passes: `# pass 13, fail 1`. Lint: `fish --no-execute bootstrap.fish`.

## Task 10: `packages` and `stow` phases use the new helpers

Step 1: in `phase_packages` replace
```fish
    set -l pkgfile $REPO_ROOT/scripts/packages.txt
    set -l pkgs (read_list $pkgfile)
    if test (count $pkgs) -eq 0
        log_error "no packages read from $pkgfile"
        return 1
    end
```
with
```fish
    set -l pkgs (profile_list $REPO_ROOT/scripts packages $PROFILE)
    if test (count $pkgs) -eq 0
        log_error "no packages read from scripts/packages.txt + packages-$PROFILE.txt"
        return 1
    end
```

Step 2: in `phase_stow` replace the whole block from the comment `# A pre-existing real file/dir` through its
closing `end` (lines 200-211) with:
```fish
        # Real files (often from /etc/skel or an app's first run) block stow.
        # Back each one up instead of failing or clobbering it.
        for rel in (stow_conflicts $REPO_ROOT $HOME $pkg)
            set -l backup $HOME/$rel.pre-stow.(date +%Y%m%d%H%M%S)
            log_warn "$HOME/$rel is in the way - backing up to $backup"
            run mv $HOME/$rel $backup
        end
```
Also replace the last line of `phase_stow`
`log_skip "not stowed (host/GUI only): wezterm hypr noctalia uwsm"` with:
```fish
    test $PROFILE = wsl; and log_skip "not stowed in WSL: wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers"
    return 0
```

Step 3: verify on the host (read-only): `fish bootstrap.fish --dry-run --profile desktop --only stow`.
Expected: `stowed <pkg>` lines with `would run: stow ...` for the existing packages. The new packages `gtk qt6ct
flameshot mangohud wallpapers` print `warn no such stow package` until Task 18. No `would run: mv` lines, because this
host is already stowed.

## Task 11: `mise` shims + `sfplugins` phase

Step 1: in `phase_mise` replace
```fish
    run mise install
    if test $DOTFILES_DRY_RUN -eq 0
        mise ls
    end
```
with
```fish
    # node first: the npm: backend tools (sf, claude, copilot) install with it.
    run mise install node
    run mise install
    # Later phases run in this same process, before a login shell activates
    # mise. Shims honour per-directory configs (node 22 in the SF projects).
    if test $DOTFILES_DRY_RUN -eq 0
        set -gx PATH $HOME/.local/share/mise/shims $PATH
        mise reshim
        mise ls
    end
```

Step 2: add above the stub loop (from Task 9 Step 9; the loop skips phases that already exist):
```fish
function phase_sfplugins
    log_info "Phase: Salesforce CLI plugins"

    if not have sf
        log_error "sf not found - run the mise phase first (@salesforce/cli is a mise npm: tool)"
        return 1
    end

    set -l wanted (read_list $REPO_ROOT/scripts/sf-plugins.txt)
    set -l allow $HOME/.config/sf/unsignedPluginAllowList.json
    set -l current '[]'
    test -f $allow; and set current (cat $allow | string collect)
    set -l merged (echo $current | jq -c --args '. + $ARGS.positional | unique' $wanted)
    if test "$merged" != "$(echo $current | jq -c 'unique')"
        run mkdir -p (dirname $allow)
        if test $DOTFILES_DRY_RUN -eq 0
            echo $merged >$allow
        end
        log_ok "allowlisted: $wanted"
    end

    set -l installed (sf plugins --json 2>/dev/null | jq -r '.[].name')
    for p in $wanted
        if contains $p $installed
            log_skip "$p already installed"
        else
            run sf plugins install $p
        end
    end
end
```

Step 3: `fish bootstrap.fish --dry-run --profile desktop --only sfplugins` on the host. Expected: three
`skip ... already installed` lines. sf comes from the host's npm prefix here, but the plugin list is the same.

## Task 12: `aur`, `flatpak`, `appimage` phases

Add above the stub loop:
```fish
function phase_aur
    log_info "Phase: AUR packages"

    set -l pkgs (profile_list $REPO_ROOT/scripts aur $PROFILE)
    if test (count $pkgs) -eq 0
        log_skip "no AUR packages declared"
        return 0
    end
    if not have yay
        log_error "yay not installed - it is in packages-desktop.txt, run the packages phase first"
        return 1
    end

    set -l missing
    for p in $pkgs
        pacman -Qq $p >/dev/null 2>&1; or set -a missing $p
    end
    if test (count $missing) -eq 0
        log_skip "all AUR packages installed"
        return 0
    end

    log_info "building from AUR: $missing"
    # --sudoloop: android-studio is a long download; keep sudo alive meanwhile.
    run yay -S --needed --noconfirm --sudoloop --answerdiff None --answerclean None $missing
end

function phase_flatpak
    log_info "Phase: Flatpak apps"

    set -l apps (profile_list $REPO_ROOT/scripts flatpak $PROFILE)
    if test (count $apps) -eq 0
        log_skip "no Flatpak apps declared"
        return 0
    end
    if not have flatpak
        log_error "flatpak not installed - run the packages phase first"
        return 1
    end

    # The apps-drive installation is a system one (root writes it), so it
    # needs sudo; the per-user fallback does not.
    set -l target --user
    set -l pre
    if test -n "$(apps_root)"; and flatpak --installation=apps-drive remotes >/dev/null 2>&1
        set target --installation=apps-drive
        set pre sudo
    else
        log_warn "apps drive not ready - installing Flatpaks per user"
        run flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    end

    for app in $apps
        if flatpak info $target $app >/dev/null 2>&1
            log_skip "$app already installed ($target)"
        else
            run $pre flatpak install $target --noninteractive flathub $app
        end
    end
end

# Mount point from scripts/apps-drive.conf when that drive is mounted,
# nothing otherwise.
function drive_mount
    set -l f (string split '|' -- (read_list $REPO_ROOT/scripts/apps-drive.conf)[1])
    if set -q f[2]; and mountpoint -q $f[2]
        echo $f[2]
    end
end

# <mount>/<apps subdir> when the drive is mounted, nothing otherwise.
function apps_root
    set -l f (string split '|' -- (read_list $REPO_ROOT/scripts/apps-drive.conf)[1])
    set -l mnt (drive_mount)
    if test -n "$mnt"; and set -q f[5]
        echo $mnt/$f[5]
    end
end

function phase_appimage
    log_info "Phase: AppImages"

    set -l dest $HOME/.local/share/applications   # .desktop files: always in home
    set -l bin $dest                              # AppImages: on the drive when mounted
    set -l root (apps_root)
    test -n "$root"; and set bin $root/AppImages
    set -l failures 0
    for line in (profile_list $REPO_ROOT/scripts appimages $PROFILE)
        set -l f (string split '|' -- $line)
        set -l name $f[1]
        set -l repo $f[2]
        set -l suffix $f[3]

        if test (count $bin/$name*$suffix) -gt 0
            log_skip "$name already present: "(path basename $bin/$name*$suffix)[-1]
            continue
        end
        if test $DOTFILES_DRY_RUN -eq 1
            log_info "would download the newest $repo asset *$suffix to $bin"
            continue
        end

        set -l url (curl -fsSL "https://api.github.com/repos/$repo/releases?per_page=5" | pick_asset $suffix)
        if test -z "$url"
            log_error "$name: no release asset ending in $suffix"
            set failures (math $failures + 1)
            continue
        end
        set -l file $bin/(basename $url)
        mkdir -p $bin $dest
        curl -fL -o $file $url; and chmod +x $file
        # TryExec: the menu hides the entry while the drive is unplugged.
        printf '%s\n' '[Desktop Entry]' "Name=$name" "TryExec=$file" "Exec=\"$file\" --no-sandbox %u" \
            Terminal=false Type=Application Categories=Game\; >$dest/(string lower $name).desktop
        log_ok "$name -> $file"
    end
    test $failures -eq 0
end
```
`--no-sandbox` matches the host's `recomp-launcher.desktop`. The host's `recomplauncher-handler.desktop`
(URL handler) is created by the app itself on first run. Check this in the VM (Task 22) instead of copying it.

Verify: `fish bootstrap.fish --dry-run --profile desktop --only aur --only flatpak --only appimage`.
Expected on the host (no `apps-drive` installation exists yet, and the host isn't migrated, see A7):
`skip all AUR packages installed`, `warn apps drive not ready - installing Flatpaks per user`,
`skip com.spotify.Client already installed (--user)` plus five `would run: flatpak install --user …` lines,
and `would download the newest elripalda/RecompLauncher asset *_amd64.AppImage to /mnt/FILES/Apps/AppImages`.

## Task 13: `rust` and `services` phases

Add above the stub loop:
```fish
function phase_rust
    log_info "Phase: Rust toolchain"

    if not have rustup
        log_error "rustup not installed - run the packages phase first"
        return 1
    end
    if rustup toolchain list 2>/dev/null | string match -q 'stable-*'
        log_skip "stable toolchain present ("(rustc --version 2>/dev/null)")"
        return 0
    end
    run rustup default stable
end

function phase_services
    log_info "Phase: system services and groups"

    # libvirt modular daemons (virt-manager on qemu:///system) + log daemon.
    set -l units virtlogd.socket
    for drv in qemu network nodedev storage interface secret
        set -a units virt{$drv}d.socket virt{$drv}d-ro.socket virt{$drv}d-admin.socket
    end
    set -l missing
    for u in $units
        systemctl is-enabled -q $u 2>/dev/null; or set -a missing $u
    end
    if test (count $missing) -gt 0
        run sudo systemctl enable --now $missing
    else
        log_skip "libvirt sockets enabled"
    end

    for g in libvirt docker
        if contains (whoami) (string split ',' (string split ':' (getent group $g))[4])
            log_skip "already in group $g"
        else
            run sudo usermod -aG $g (whoami)
            log_warn "added to $g - takes effect on next login"
        end
    end

    # NAT network for VMs.
    if not sudo -n true 2>/dev/null; and test $DOTFILES_DRY_RUN -eq 1
        log_info "would ensure libvirt network 'default' is defined, started and autostarted"
    else
        if not sudo virsh -c qemu:///system net-info default >/dev/null 2>&1
            run sudo virsh -c qemu:///system net-define /usr/share/libvirt/networks/default.xml
        end
        if not sudo virsh -c qemu:///system net-info default 2>/dev/null | string match -rq '^Active:\s+yes'
            # Fails when the host's own LAN is 192.168.122.0/24 (e.g. inside a
            # libvirt VM). Not fatal: edit the subnet with virsh net-edit default.
            run sudo virsh -c qemu:///system net-start default
            or log_warn "libvirt network 'default' did not start - subnet clash? see: virsh net-edit default"
        end
        run sudo virsh -c qemu:///system net-autostart default
        # ufw drops forwarded VM traffic by default (seen on this host 2026-11-28).
        if systemctl is-active -q ufw; and not sudo ufw status | string match -q '*virbr0*'
            run sudo ufw allow in on virbr0
            run sudo ufw route allow in on virbr0
            run sudo ufw route allow out on virbr0
        end
    end
end
```
Verify on the host: `fish bootstrap.fish --dry-run --profile desktop --only rust --only services`.
Expected: `skip stable toolchain present (rustc 1.x …)`, `skip libvirt sockets enabled`, `skip already in
group libvirt`, `skip already in group docker`, then the `would ensure libvirt network …` line (sudo has no
cached credentials).

## Task 14: `desktop` phase

Add above the stub loop:
```fish
function phase_desktop
    log_info "Phase: desktop settings"

    # Flameshot binds in hyprland.lua save here.
    run mkdir -p $HOME/Pictures/Screenshots
    have xdg-user-dirs-update; and run xdg-user-dirs-update

    # libadwaita/portal apps read gsettings, not gtk-3.0/settings.ini.
    if have gsettings
        for kv in gtk-theme=adw-gtk3-dark color-scheme=prefer-dark cursor-theme=Bibata-Modern-Ice cursor-size=24
            set -l k (string split -m1 '=' -- $kv)
            if test "$(gsettings get org.gnome.desktop.interface $k[1] 2>/dev/null | string trim -c "'")" = $k[2]
                log_skip "gsettings $k[1] = $k[2]"
            else
                run gsettings set org.gnome.desktop.interface $k[1] $k[2]
            end
        end
    end

    # XWayland/X11 fallback cursor.
    set -l idx $HOME/.icons/default/index.theme
    set -l want '[Icon Theme]' 'Name=Default' 'Comment=Default Cursor Theme' 'Inherits=Bibata-Modern-Ice'
    if test -f $idx; and test "$(string join '|' -- (cat $idx))" = (string join '|' -- $want)
        log_skip "default cursor index.theme"
    else
        run mkdir -p (dirname $idx)
        test $DOTFILES_DRY_RUN -eq 0; and printf '%s\n' $want >$idx
        log_ok "wrote $idx"
    end

    # WezTerm is the terminal everywhere (Dolphin "Open Terminal", KIO).
    if have kwriteconfig6
        if test "$(kreadconfig6 --file kdeglobals --group General --key TerminalApplication 2>/dev/null)" = wezterm
            log_skip "kdeglobals TerminalApplication = wezterm"
        else
            run kwriteconfig6 --file kdeglobals --group General --key TerminalApplication wezterm
        end
    end

    # Default apps. Not stowed: apps rewrite mimeapps.list in place.
    for line in (read_list $REPO_ROOT/scripts/mimeapps-desktop.txt)
        set -l f (string split '|' -- $line)
        for mime in (string split ' ' -- $f[2])
            if test "$(xdg-mime query default $mime 2>/dev/null)" = $f[1]
                log_skip "$mime -> $f[1]"
            else
                run xdg-mime default $f[1] $mime
            end
        end
    end
end
```
Verify on the host: `fish bootstrap.fish --dry-run --profile desktop --only desktop`.
Expected: `skip` for the four gsettings keys, for index.theme and for the four MIME types, plus
`would run: kwriteconfig6 ... TerminalApplication wezterm` (the host has `kitty`).

## Task 15: `projects` phase

Add above the stub loop:
```fish
function phase_projects
    log_info "Phase: projects"

    if not have gh
        log_error "gh not installed - run the packages phase first"
        return 1
    end
    if not gh auth status >/dev/null 2>&1
        log_error "not logged into GitHub - run: gh auth login && gh auth setup-git"
        return 1
    end

    # A4a: on the FILES drive when mounted (survives a reinstall), else home.
    set -l root $HOME/Projects
    set -l mnt (drive_mount)
    test -n "$mnt"; and set root $mnt/Projects
    run mkdir -p $root
    set -l failures 0
    for line in (read_list $REPO_ROOT/scripts/projects.txt)
        set -l f (string split '|' -- $line)
        set -l dir $root/$f[1]
        set -l repo $f[2]
        set -l tools (string split -n ' ' -- $f[3])
        set -l prep $f[4]

        if test $f[1] = (path basename $REPO_ROOT); and test (path resolve $REPO_ROOT) != (path resolve $dir)
            # Never a second copy of the repo that is running: its stow links point at it.
            log_skip "$f[1]: running from $REPO_ROOT"
            continue
        else if test -d $dir/.git
            log_skip "$f[1] already cloned"
        else
            run gh repo clone $repo $dir
        end

        if test (count $tools) -gt 0
            if test $DOTFILES_DRY_RUN -eq 1
                log_info "would write $dir/mise.local.toml: $tools"
            else
                mise_local_toml $tools >$dir/mise.local.toml
                # Ignore it locally without touching the project's .gitignore.
                grep -qx mise.local.toml $dir/.git/info/exclude 2>/dev/null
                or echo mise.local.toml >>$dir/.git/info/exclude
                mise trust $dir/mise.local.toml
                mise -C $dir install
            end
        end

        # Prep runs once per clone (npm ci wipes node_modules); a marker in
        # .git records success, so a failed prep is retried on the next run.
        set -l marker $dir/.git/info/bootstrap-prepared
        if test -n "$prep"; and test -f $marker; and test $DOTFILES_FORCE -eq 0
            log_skip "$f[1]: already prepared (--force to redo)"
        else if test -n "$prep"
            # Whole command under mise, so every step sees the project's node/java.
            if run env -C $dir mise exec -- bash -c $prep
                test $DOTFILES_DRY_RUN -eq 1; or touch $marker
                log_ok "$f[1]: $prep"
            else
                log_error "$f[1]: '$prep' failed"
                set failures (math $failures + 1)
            end
        end
    end
    test $failures -eq 0
end
```
Verify: `fish tests/run.fish`. Expected: `test_only_projects_runs_projects_phase` still passes, `# pass 13, fail 1`.

## Task 16: `verify` per profile (GREEN for the last test)

Replace the whole `phase_verify` function with:
```fish
function phase_verify
    log_info "Phase: verification"
    set -l failures 0

    set -l cmds fish git gh nvim stow mise node npm sf oh-my-posh fastfetch rg fd yazi lazygit herdr jq
    test $PROFILE = desktop
    and set -a cmds wezterm Hyprland noctalia cargo rustc flatpak docker virt-manager flameshot vivaldi-stable mangohud
    for c in $cmds
        if have $c
            log_ok "$c -> "(command -v $c)
        else
            log_error "$c NOT FOUND"
            set failures (math $failures + 1)
        end
    end

    # --no-folding: ~/.config/<pkg> is a real dir of file links. "Fully stowed"
    # = nothing left to LINK and no app has replaced a link with a real file.
    for l in $STOW_PACKAGES
        if not test -d $REPO_ROOT/$l
            log_error "stow package $l missing from the repo"
            set failures (math $failures + 1)
            continue
        end
        set -l pending (stow -n -v --no-folding --target=$HOME --dir=$REPO_ROOT $l 2>&1 | string match -r '^LINK: .*')
        set -l blocked (stow_conflicts $REPO_ROOT $HOME $l)
        if test (count $pending) -eq 0; and test (count $blocked) -eq 0
            log_ok "$l fully stowed"
        else
            log_error "$l: "(count $pending)" unlinked, "(count $blocked)" replaced by real files ($blocked) - run: ./bootstrap.fish --only stow"
            set failures (math $failures + 1)
        end
    end

    if have herdr
        if herdr config check >/dev/null 2>&1
            log_ok "herdr config check passed"
        else
            log_error "herdr config check failed - run: herdr config check"
            set failures (math $failures + 1)
        end
    end

    if test $PROFILE = wsl
        # WSL has no D-Bus secret service: the Salesforce CLI must use its
        # file-based keychain. On the desktop the real keychain is used and
        # forcing the file one causes AuthDecryptError.
        if grep -q SF_USE_GENERIC_UNIX_KEYCHAIN $HOME/.config/fish/config.fish 2>/dev/null
            log_ok "SF_USE_GENERIC_UNIX_KEYCHAIN present in fish config"
        else
            log_error "SF_USE_GENERIC_UNIX_KEYCHAIN missing - sf CLI will fail in WSL"
            set failures (math $failures + 1)
        end
        if mount | grep -q 'on /mnt/c .*metadata'
            log_ok "/mnt/c mounted with metadata"
        else
            log_warn "/mnt/c lacks 'metadata' - check /etc/wsl.conf, then run 'wsl --shutdown'"
        end
    else
        # Package: /usr/share/icons. Manual installs: ~/.local/share/icons or ~/.icons.
        set -l cursor (path filter -d {/usr/share/icons,$HOME/.local/share/icons,$HOME/.icons}/Bibata-Modern-Ice)
        if set -q cursor[1]
            log_ok "Bibata cursor installed: $cursor[1]"
        else
            log_error "Bibata-Modern-Ice cursor missing"
            set failures (math $failures + 1)
        end
    end

    echo
    if test $failures -eq 0
        log_ok "all checks passed"
        return 0
    else
        log_error "$failures check(s) failed"
        return 1
    end
end
```
Then run:
`fish tests/run.fish`. Expected: `# pass 14, fail 0`. Then `fish --no-execute bootstrap.fish scripts/lib.fish`.

## Task 17: Next-steps footer per profile

Replace the four `echo "  - ..."` lines after `log_warn "Next steps (manual):"` with:
```fish
if test $PROFILE = wsl
    echo "  - Run 'wsl --shutdown' from Windows if /etc/wsl.conf changed"
end
echo "  - Restart your terminal (or log out/in) to pick up fish, mise and new groups"
echo "  - Authenticate Salesforce orgs:  sf org login web --alias DEV"
echo "  - Set your git identity if unset: git config --global user.email you@example.com"
if test $PROFILE = desktop
    echo "  - Projects: gh auth login && gh auth setup-git, then ./bootstrap.fish --only projects"
    echo "  - tauri-app: copy .env.example to .env and fill TMDB_API_KEY / RAWG_API_KEY"
    echo "  - Android (optional): open Android Studio once to install the SDK into ~/Android/Sdk"
end
```
Re-run `fish tests/run.fish`. Expected: `# pass 14, fail 0`.

Checkpoint (user commits): `bootstrap.fish scripts/ tests/ mise/.config/mise/config.toml`.

---

## Task 17b: Apps drive (RED → GREEN, then the phase)

**Files:** Modify `tests/test_lib.fish`, `scripts/lib.fish`, `bootstrap.fish`

Step 1: append to `tests/test_lib.fish`:
```fish
function test_apps_drive_fstab_line
    set -l got (apps_drive_fstab_line LABEL=FILES /mnt/FILES btrfs rw,relatime)
    assert_eq 'LABEL=FILES /mnt/FILES btrfs rw,relatime,nofail,x-systemd.device-timeout=5 0 0' "$got"
end
```
Step 2: `fish tests/run.fish`. Expected: `# pass 14, fail 1`.

Step 3: append to `scripts/lib.fish`:
```fish

# fstab line for the apps drive. nofail + a short timeout: boot must not hang
# when the drive is missing.
function apps_drive_fstab_line --argument-names spec mnt fstype opts
    echo "$spec $mnt $fstype $opts,nofail,x-systemd.device-timeout=5 0 0"
end
```
Step 4: `fish tests/run.fish`. Expected: `# pass 15, fail 0`.

Step 5: add `phase_appsdrive` to `bootstrap.fish` above the stub loop:
```fish
function phase_appsdrive
    log_info "Phase: apps drive (Flatpak installation + AppImages)"

    set -l conf (read_list $REPO_ROOT/scripts/apps-drive.conf)[1]
    if test -z "$conf"
        log_skip "no scripts/apps-drive.conf"
        return 0
    end
    set -l f (string split '|' -- $conf)
    set -l spec $f[1]
    set -l mnt $f[2]
    set -l root $mnt/$f[5]

    # 1. Mount. Keep an existing setup: this host mounts it with
    #    /etc/systemd/system/mnt-FILES.mount; a fresh install gets an fstab line.
    set -l unit (systemd-escape -p --suffix=mount $mnt)
    if test -e /etc/systemd/system/$unit; or grep -qE "^[^#]\S*\s+$mnt\s" /etc/fstab
        log_skip "$mnt already configured ($unit or fstab)"
    else if not findfs $spec >/dev/null 2>&1
        log_warn "no partition matches $spec - Flatpaks and AppImages go to the home folder"
        return 0
    else
        set -l line (apps_drive_fstab_line $spec $mnt $f[3] $f[4])
        run sudo mkdir -p $mnt
        run sh -c "echo '$line' | sudo tee -a /etc/fstab >/dev/null"
        run sudo systemctl daemon-reload
        mountpoint -q $mnt; or run sudo mount $mnt
    end
    if not mountpoint -q $mnt; and test $DOTFILES_DRY_RUN -eq 0
        log_warn "$mnt is not mounted - Flatpaks and AppImages go to the home folder"
        return 0
    end

    # 2. Directories. AppImages are user-owned; flatpak/ is written by root.
    run sudo install -d -o (whoami) -g (id -gn) $root $root/AppImages $mnt/Projects $mnt/Backups
    run sudo install -d $root/flatpak

    # 3. Declare the Flatpak installation. The login scripts
    #    (/etc/profile.d/flatpak.sh, fish vendor_conf.d/flatpak.fish) add its
    #    exports to XDG_DATA_DIRS, so its apps show up in the menu.
    set -l conf_file /etc/flatpak/installations.d/apps-drive.conf
    set -l want '[Installation "apps-drive"]' "Path=$root/flatpak" 'DisplayName=Apps drive' 'StorageType=harddisk'
    if test -f $conf_file; and test "$(string join '|' -- (cat $conf_file))" = (string join '|' -- $want)
        log_skip "$conf_file up to date"
    else
        set -l tmp (mktemp)
        printf '%s\n' $want >$tmp
        run sudo install -D -m 0644 $tmp $conf_file
        rm -f $tmp
    end
    run sudo flatpak remote-add --installation=apps-drive --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
end
```

Step 6: delete the stub loop from Task 9 Step 9, because every phase now exists. Then:
- `fish tests/run.fish` → `# pass 15, fail 0`
- `fish --no-execute bootstrap.fish scripts/lib.fish`
- `fish bootstrap.fish --dry-run --profile desktop --only appsdrive` on this host. Expected:
  `skip /mnt/FILES already configured (mnt-FILES.mount or fstab)`, then `would run:` lines for the two
  `install -d` (Projects and Backups already exist here, which is harmless), the installations.d file and `flatpak remote-add` (they don't exist on the host yet).

Checkpoint (user commits): `bootstrap.fish scripts/ tests/`.

## Task 17c: `hermes` phase (RED → GREEN)

**Files:** Modify `tests/test_bootstrap.fish`, `bootstrap.fish`, `scripts/apps-drive.conf` (unchanged; read only)

Step 1: append to `tests/test_bootstrap.fish`:
```fish
function test_hermes_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'hermes' (opt-in: add --with hermes)" $out
end
```
Step 2: `fish tests/run.fish`. Expected: `# pass 15, fail 1`.

Step 3: in `bootstrap.fish` change
`set -g OPT_IN_PHASES projects` → `set -g OPT_IN_PHASES projects hermes`, and append `hermes` after `projects`
in the desktop `set -g PHASES …` line, so it reads `… shell git projects hermes verify`. The WSL line stays as it is.
Add above the `verify` phase:
```fish
# Opt-in (A12): install Hermes and restore the newest full backup from the
# FILES drive. The zip holds keys and logins - it is never copied into the repo.
function phase_hermes
    log_info "Phase: Hermes Agent"

    # The stowed fish_variables export HERMES_HOME=<root>/profiles/<name> to
    # pick the active profile. Install and import must target the ROOT, or
    # the backup lands nested inside the profile directory.
    set -lx HERMES_HOME $HOME/.hermes

    if have hermes
        log_skip "hermes already installed: "(hermes --version | head -1)
    else
        run bash -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'
        fish_add_path -g $HOME/.local/bin
    end

    set -l mnt (drive_mount)
    set -l zips
    test -n "$mnt"; and set zips $mnt/Backups/hermes/hermes-backup-*.zip
    if test (count $zips) -eq 0
        log_warn "no hermes-backup-*.zip in <FILES drive>/Backups/hermes - fresh Hermes, run: hermes setup"
        return 0
    end
    # Names carry a sortable timestamp, so the last one is the newest.
    set -l zip (printf '%s\n' $zips | sort)[-1]
    if test -f $HOME/.hermes/.restored-from; and test "$(cat $HOME/.hermes/.restored-from)" = $zip
        log_skip "Hermes already restored from $zip"
        return 0
    end
    if run hermes import --force $zip
        test $DOTFILES_DRY_RUN -eq 1; or echo $zip >$HOME/.hermes/.restored-from
        log_ok "Hermes restored from $zip"
    else
        log_error "hermes import failed for $zip"
        return 1
    end
end
```
Step 4: `fish tests/run.fish`. Expected: `# pass 16, fail 0`. Then `fish --no-execute bootstrap.fish` → no output.

Step 5: dry run on the host, where Hermes is installed and `/mnt/FILES/Backups/hermes` doesn't exist yet:
`fish bootstrap.fish --dry-run --profile desktop --only hermes`. Expected:
`skip hermes already installed: Hermes Agent v0.23.3 …` and then
`warn no hermes-backup-*.zip in <FILES drive>/Backups/hermes …`. It must not print `would run: hermes import`.

Also add to the Task 17 footer, inside the `desktop` block:
`echo "  - Hermes: put a 'hermes backup' zip in /mnt/FILES/Backups/hermes, then ./bootstrap.fish --only hermes"`.

Checkpoint (user commits): `bootstrap.fish tests/`.

## Task 18: New stow packages from this host's files

```fish
cd /mnt/FILES/Projects/dotfiles
mkdir -p gtk/.config/gtk-3.0 gtk/.config/gtk-4.0 qt6ct/.config/qt6ct flameshot/.config/flameshot mangohud/.config/MangoHud wallpapers/Pictures/Wallpapers
cp ~/.config/gtk-3.0/settings.ini ~/.config/gtk-3.0/gtk.css gtk/.config/gtk-3.0/
cp ~/.config/gtk-4.0/gtk.css gtk/.config/gtk-4.0/
cp ~/.config/qt6ct/qt6ct.conf qt6ct/.config/qt6ct/
cp ~/.config/flameshot/flameshot.ini flameshot/.config/flameshot/
cp ~/.config/MangoHud/MangoHud.conf mangohud/.config/MangoHud/
cp ~/Pictures/Wallpapers/* wallpapers/Pictures/Wallpapers/
```
Do NOT copy `noctalia.css`, `noctalia-extensions.css`, `thumbnail.png` or `qt6ct/colors/`: Noctalia generates them.

Link the host to the repo copies. `--adopt` moves the identical host files into the repo and leaves symlinks:
```fish
stow -n -v --adopt gtk qt6ct flameshot mangohud wallpapers
stow -v --adopt gtk qt6ct flameshot mangohud wallpapers
git diff --stat -- gtk qt6ct flameshot mangohud wallpapers
readlink ~/.config/gtk-3.0/settings.ini
```
Expected: the dry run prints only `MV:`/`LINK:` lines, `git diff --stat` is empty (content identical), and
`readlink` points into `/mnt/FILES/Projects/dotfiles/gtk/...`.

## Task 19: android.fish + uwsm TERM (host edits)

Create `fish/.config/fish/conf.d/android.fish`:
```fish
# Android SDK for Tauri Android builds (tauri-app docs/BUILD_AND_RUN_ANDROID.md).
# Only when the SDK exists: Android Studio installs it to ~/Android/Sdk on first run.
# No JAVA_HOME here: conf.d/java.fish and mise set it (tauri-app pins temurin-17).
if test -d $HOME/Android/Sdk
    set -gx ANDROID_HOME $HOME/Android/Sdk
    set -gx ANDROID_SDK_ROOT $ANDROID_HOME
    set -gx ANDROID_AVD_HOME $HOME/.android/avd
    fish_add_path -g $ANDROID_HOME/platform-tools $ANDROID_HOME/emulator $ANDROID_HOME/cmdline-tools/latest/bin
end
```
Then on the host:
```fish
rm ~/.config/fish/conf.d/android-sf-mobile.fish
stow -v --no-folding --target=$HOME --dir=/mnt/FILES/Projects/dotfiles fish
fish -i -c 'echo $ANDROID_HOME; command -v adb'
```
Expected: `/home/user/Android/Sdk` and `/home/user/Android/Sdk/platform-tools/adb`.
Lint: `fish --no-execute fish/.config/fish/conf.d/android.fish; and fish_indent --check fish/.config/fish/conf.d/android.fish`.

In `uwsm/.config/uwsm/env` delete the line `export TERM=xterm-kitty` (A3a). Verify:
`grep -c TERM= uwsm/.config/uwsm/env` → `0`. This takes effect at the next Hyprland login.

Checkpoint (user commits): `gtk qt6ct flameshot mangohud wallpapers fish/.config/fish/conf.d/android.fish uwsm/.config/uwsm/env`.
Do not stage his pre-existing `fish/.config/fish/config.fish`, `fish_variables` or `copilot.fish` edits
unless he wants to.

## Task 20: Docs

- `README.md`:
  - Machines table, CachyOS row: stowed packages become
    `fish nvim fastfetch mise herdr wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers`.
  - Add a "Quick start on a fresh CachyOS desktop" section:
    - With the FILES drive (it survives reinstalls):
      `sudo mkdir -p /mnt/FILES && sudo mount LABEL=FILES /mnt/FILES && cd /mnt/FILES/Projects/dotfiles`.
    - Without it: `git clone https://github.com/rafaelsm993/dotfiles.git ~/Projects/dotfiles && cd ~/Projects/dotfiles`.
    - Then `./bootstrap.sh --dry-run`, `./bootstrap.sh`, and
      `gh auth login && gh auth setup-git && ./bootstrap.fish --only projects --with hermes`.
  - Phases table: add `aur appsdrive flatpak appimage sfplugins rust services desktop projects hermes` with the one-line
    descriptions from the function headers, and a Profile column (`both` / `desktop` / `wsl`).
  - Options block: add `--profile` and `--with`.
  - Data files table: add each new `scripts/*-desktop.txt`, `sf-plugins.txt`, `projects.txt`.
  - Replace the drift-check command with
    `diff (fish -c 'source scripts/lib.fish; profile_list scripts packages desktop' | sort | psub) (pacman -Qqe | sort | psub)`.
  - Add a "Tests" section: `fish tests/run.fish`, expect `# pass 16, fail 0`. VM save states:
    `sudo fish tests/vm-snap.fish save|revert|list|delete NAME`.
  - Add an "Apps drive" section: how `/mnt/FILES/Apps` works, what happens without the drive, and
    `flatpak list --installation=apps-drive`.
- `docs/FRESH-INSTALL-DESKTOP.md`: steps 1-7 = install CachyOS Hyprland edition, clone, dry-run, run,
  reboot/login, projects, manual personal setup (git identity, `sf org login web`, tauri `.env`, Android
  Studio first run, wallpapers, secrets file from Task 0). Copy the structure of `docs/FRESH-INSTALL.md`.

---

## Task 21: VM acceptance run #1 (from `test-ready`)

Start from a clean state: `sudo fish tests/vm-snap.fish revert test-ready && virsh -c qemu:///system start cachyos`.


1. Precondition: Task 0 is done (`fish_variables` holds no key), because rsync copies the whole tree.
   Copy the working tree, including `.git` and uncommitted work, to the VM:
   The repo goes onto the stand-in drive, at the same path as on this host. That is the real fresh-install
   flow (A4a): the drive survives a reinstall, so the user mounts it and runs the bootstrap from it.
   ```fish
   ssh -t $VMUSER@192.168.122.110 'sudo mkdir -p /mnt/FILES && sudo mount LABEL=FILES /mnt/FILES && sudo chown $USER: /mnt/FILES && mkdir -p /mnt/FILES/Projects'
   rsync -a --delete --exclude .hermes/ /mnt/FILES/Projects/dotfiles/ $VMUSER@192.168.122.110:/mnt/FILES/Projects/dotfiles/
   ```
   Expected: no output. This manual mount is gone after a reboot. The `appsdrive` phase adds the permanent fstab line.
2. Dry run:
   ```fish
   ssh -t $VMUSER@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.sh --dry-run 2>&1 | tee ~/bootstrap-dry.log'
   ```
   Expected (not run here): `ok profile: desktop`, no `FAIL` lines from packages/aur/flatpak (verify may
   FAIL in a dry run because nothing is installed yet), and `skip phase 'projects' (opt-in: add --with projects)`.
3. Real run (the user types the sudo password in this ssh session):
   ```fish
   ssh -t $VMUSER@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.sh 2>&1 | tee ~/bootstrap-run1.log'
   ```
   Expected (not run here): it ends with `ok all checks passed` and `==> Bootstrap complete.` Record wall time.
   AUR android-studio dominates it.
4. Reboot the VM, log into Hyprland in the virt-manager console, then on the host:
   ```fish
   virsh -c qemu:///system screenshot cachyos $TMPDIR/vm-desktop.png
   ```
   Look at the screenshot: Noctalia bar and theme. Then in the console: Super+Return opens **WezTerm** with the
   oh-my-posh tokyo prompt; Print opens Flameshot; a GTK app (e.g. `gnome-text-editor`) is dark with the
   Bibata cursor.

## Task 22: VM acceptance run #2 (idempotency, toolchains, projects)

1. Second run, which must change nothing:
   ```fish
   ssh -t $VMUSER@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish 2>&1 | tee ~/bootstrap-run2.log | grep -cE "^(FAIL|==> installing|==> building)"'
   ```
   Expected: `0`.
2. Projects (the user runs `gh auth login` and `gh auth setup-git` in the VM first):
   ```fish
   ssh -t $VMUSER@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --only projects'
   ```
   Expected (not run here): `skip dotfiles: running from /mnt/FILES/Projects/dotfiles`, four `gh repo clone`
   into `/mnt/FILES/Projects/`, then
   `ok tauri-app: npm ci && npx playwright install chromium` and `ok tramontina-sf: npm ci`.
3. Toolchain checks, run in a login fish in the VM (`ssh -t … fish -l`):
   ```fish
   cd ~; node -v; sf --version
   cd /mnt/FILES/Projects/tramontina-sf; node -v; sf --version; npx sfdx-lwc-jest --version
   cd /mnt/FILES/Projects/tramontina-cgapp; node -v; sf plugins | grep modeler
   cd /mnt/FILES/Projects/tauri-app; echo $JAVA_HOME; cargo --version; npx tauri --version; node --test scripts/verify-toolchain.test.mjs
   ```
   Expected (not run here; record actual values):
   - `~`: node = newest major from mise, and sf prints `@salesforce/cli/2.x … node-v<that major>`.
   - tramontina-sf / cgapp: `v22.*`; sf works; the modeler plugin is listed.
   - tauri-app: JAVA_HOME contains `temurin-17`. `verify-toolchain` fails only the `.env` test (no `.env`
     in a fresh clone); everything else passes or is skipped.
4. Apps drive:
   ```fish
   ssh $VMUSER@192.168.122.110 'findmnt /mnt/FILES; flatpak --installations; flatpak list --installation=apps-drive --app --columns=application; ls /mnt/FILES/Apps/AppImages'
   ```
   Expected (not run here): `/mnt/FILES` mounted from `/dev/vdb`; the installations include `/mnt/FILES/Apps/flatpak`;
   six app IDs (Blender, Bitwarden, Discord, OBS, Obsidian, Spotify); `RecompLauncher_<ver>_amd64.AppImage`.
   In the Hyprland launcher, all seven apps appear and Blender starts.
   Unplug test: `virsh -c qemu:///system detach-disk cachyos vdb --persistent`, then reboot the VM. Expected: it
   boots normally (`nofail`), SSH works, and no drive-app launcher entries remain. Measured 2026-11-28: the
   graphical login loops, because every stowed config links into the repo on the drive (Hyprland: no config,
   SIGSEGV). The user accepted this (A14): the desktop requires the drive. Reattach with the `attach-disk` command from Task 1 Step 4 (use `--persistent`
   while the VM runs) and reboot: the entries come back.
5. RecompLauncher: launch it from the app menu once, then
   `ls ~/.local/share/applications | grep -i recomp`. Record whether it created its own
   `recomplauncher-handler.desktop` and whether a duplicate launcher entry appeared. If it did, drop the
   `.desktop` write from `phase_appimage` (record it as a deviation).
6. Hermes (A12). On the host, make the backup. It lands on the FILES drive, never in the repo, and contains
   every key and login, so keep it private:
   ```fish
   mkdir -p /mnt/FILES/Backups/hermes
   hermes backup -o /mnt/FILES/Backups/hermes/hermes-backup-(date +%Y%m%d-%H%M%S).zip
   ls -lh /mnt/FILES/Backups/hermes/
   hermes sessions list | head -5
   ```
   Expected: one zip. Record its size. `~/.hermes` is 9.4G, of which the 2.7G codebase is excluded, so expect
   several GB. Record the id of the session to continue: this planning session is
   `local-96bdf310b2de74013524c605fa65c6bb772f868860bb96e096c6e1616692f33a` (profile `trismegistus`).
   Copy it onto the VM's stand-in drive and run the phase:
   ```fish
   ssh $VMUSER@192.168.122.110 'mkdir -p /mnt/FILES/Backups/hermes'
   rsync -a --progress /mnt/FILES/Backups/hermes/ $VMUSER@192.168.122.110:/mnt/FILES/Backups/hermes/
   ssh -t $VMUSER@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --only hermes'
   ssh -t $VMUSER@192.168.122.110 'fish -lc "hermes --version; hermes profile list; systemctl --user list-units --all \"hermes*\""'
   ```
   Expected (not run here): `ok Hermes restored from …/hermes-backup-<stamp>.zip`. `hermes pause` confirms. The
   version is v0.23.x or newer, the profile list contains `trismegistus`, and no hermes gateway unit is
   active (A12b). Then continue the session in the VM's WezTerm:
   ```fish
   cd /mnt/FILES/Projects/dotfiles
   hermes --resume local-96bdf310b2de74013524c605fa65c6bb772f868860bb96e096c6e1616692f33a
   ```
   Expected: the conversation history loads (latest turns visible), and `/mnt/FILES/Projects/dotfiles` exists,
   so the session's working directory is restored. Then ask it a question to prove the provider login works.
   After that, check on the host that Hermes still answers there (see the token-rotation risk).
7. Revert the VM for a clean re-test any time: `sudo fish tests/vm-snap.fish revert test-ready`.

Final gate (in the repo on the host): `fish tests/run.fish` → `# pass 16, fail 0`;
`fish --no-execute bootstrap.fish scripts/lib.fish tests/*.fish fish/.config/fish/conf.d/android.fish` → no output
(`tests/*.fish` includes `vm-snap.fish`).

Handoff: actual test counts, the VM run times, the Hermes backup size and whether `--resume` worked, `bootstrap-run1.log`/`run2.log` FAIL counts, the screenshot
path, the toolchain values from Task 22.3, the RecompLauncher finding, and any deviations.

---

## Disk-space estimate (measured on this host 2026-11-28, unless marked est.)

Pacman sizes are the "Installed Size" of the dependency closure from `pacman -Si`. Everything that a
core CachyOS install (base, linux-cachyos, cachyos-hypr-noctalia, sddm, networkmanager, pipewire, limine)
already pulls in is subtracted. Most of the "Hyprland desktop" row is therefore probably already on a fresh
Hyprland-edition install. Other sizes come from `du` on this host's real install.

| Group | Size | Notes |
|---|---|---|
| Shared CLI tools (packages.txt) | 0.56 GiB | 59 pkgs incl. base-devel/gcc |
| Hyprland desktop, theme, fonts | 1.16 GiB | mostly in the edition already; noto-cjk 299M, meslo-nerd 202M |
| Dev: docker, Rust/Tauri libs, flatpak tools | 0.60 GiB | webkit2gtk-4.1 137M, docker 120M |
| Virtualization (qemu-full stack) | 1.14 GiB | qemu-full pulls every emulator target |
| Apps (pacman, OS partition) | 0.48 GiB | only Vivaldi now (A10a). As pacman packages, the moved apps would have been 4.4G: Blender 3.3G, OBS 0.42G, Obsidian 0.36G, Bitwarden 0.33G |
| AUR | 4.1 GiB | android-studio 3.47G, curseforge 347M, rpcs3-bin 322M |
| **On /mnt/FILES** (Flatpak apps-drive): Blender, Bitwarden, Discord, OBS, Obsidian, Spotify | ~5-7 GiB est. | freedesktop Platform 671M + GL 462M measured (shared); KDE runtime for OBS and the Electron base app est.; apps est. (Blender largest, ~1G+) |
| **On /mnt/FILES**: RecompLauncher AppImage | 90 MiB | |
| Rust stable (rustup) + cargo registry | 2.0 + 0.3 GiB | |
| mise: node latest + node 22, temurin-21 + temurin-17 | ~1.0 GiB | est.: ~0.2G per node, ~0.3G per JDK |
| sf CLI + Claude Code + Copilot CLI | ~0.8 GiB | 284M + 356M measured, Copilot ~0.15G est. |
| sf plugins (lightning-dev, lwc-dev-mobile, modeler) | 1.8 GiB | `~/.local/share/sf`, 1.4G of it @salesforce |
| Projects right after the `projects` phase | ~1.6 GiB | tramontina-sf 310M (285M node_modules), tramontina-cgapp ~330M, obisidian-journal 85M, dotfiles 3M, tauri-app 23M git + 224M node_modules + Playwright chromium ~0.65G |
| **Total after bootstrap + projects** | **~16 GiB on the OS partition + ~5-7 GiB on /mnt/FILES** | |
| Temporary caches (deletable) | ~3.5 GiB | pacman cache ~2.0G (download size), yay build cache ~1.5G est.; free with `paccache -rk0` and `yay -Sc` |
| tauri-app after first `tauri dev` + tests | +5.4 GiB | `src-tauri/target/debug` measured here |
| Optional, not installed by the script | | Android SDK minimum ~3-4G est. (this host: 18G with emulator images); Android Rust targets +3.4G; Flatpak release SDK (GNOME 49 SDK 2.3G + rust ext 2.0G) +4.3G; Docker images |

Rule of thumb for the OS partition: ~20 GiB free for the bootstrap, ~25 GiB once tauri-app is built, ~45 GiB
with Android and the Flatpak release SDK. In the VM the apps go to the 40G stand-in disk; its 60 GiB system
disk (7.6G used now) fits the rest.

## How the apps drive works (A10)

- Flatpak supports extra system installations declared in `/etc/flatpak/installations.d/*.conf`. Both
  `/etc/profile.d/flatpak.sh` and fish's `/usr/share/fish/vendor_conf.d/flatpak.fish` add every installation's
  `exports/share` to `XDG_DATA_DIRS` at login (both read on this host). The apps' launchers therefore show up
  whenever `/mnt/FILES` is mounted.
- User data stays in `~/.var/app/<id>` on the OS partition.
- Pacman packages cannot live there: pacman installs into `/usr` and keeps its database on the root disk.
- All six Flatpak IDs were verified on Flathub (HTTP 200, 2026-11-28).
- Requirements met by `/mnt/FILES`: it is btrfs (Flatpak's OSTree needs Unix permissions, hardlinks and
  xattrs; exFAT would not work) and has a fixed mount point.
- On this host it is mounted by root-only units `/etc/systemd/system/mnt-FILES.mount` + `.automount`
  (contents not readable without sudo). A fresh install gets a `LABEL=FILES` fstab line with `nofail`.

## Risks, tradeoffs, open questions

- **Secret already public** (Task 0). Rotation is the only real fix. History rewrite is optional and the user's call.
- **tramontina-sf Jest won't run from a fresh clone.** Its `.gitignore` starts with `/*`, so `jest.config.js`
  and `jest-mocks/` exist only on this host. `npm ci` succeeds, but `npm test` fails in the VM. That is
  expected and is not a bootstrap bug. Fixing it means changing that repo's `.gitignore`, which is out of scope.
- **`node = "latest"`** follows odd-numbered "Current" releases (the user's choice). If a tool breaks, pin
  `node = "lts"` in `mise/.config/mise/config.toml`.
- **mise npm-backend tools run on whichever node is active.** sf supports node 22 and later, and Claude/Copilot
  require node 18 or later, so both work in the node-22 projects. Global `npm -g` packages (prettier) exist
  only for the default node; the SF projects have their own local prettier.
- **mise `npm:` install order:** mitigated by `mise install node` before `mise install`. If mise still races,
  the second run installs the rest (the idempotency check in Task 22.1 would show it).
- **Apps rewriting stowed files:** Flameshot (QSettings) and qt6ct save through temp-file renames, which can
  replace a symlink with a real file. `verify` now reports this ("replaced by real files"), and
  `./bootstrap.fish --only stow` backs up the file and relinks it.
- **Hardcoded `/home/user`** in `fish_variables` and `noctalia/settings.json`: these only resolve if the
  username is `user`. They're left as is (only Task 1 records it). Making them portable is a follow-up if
  the VM user differs.
- **kitty stays installed**: `cachyos-hypr-noctalia` hard-depends on it. Nothing in the profile launches it.
- **AUR builds** (android-studio ~1 GB, rpcs3-bin, curseforge) are the slowest and most fragile part. A
  failed AUR build marks only the `aur` phase failed; the rest continue (existing behaviour).
- **Not reproduced on purpose:** Steam/gaming meta, Heroic, Lutris, Thunderbird, LibreOffice, Telegram,
  TeamSpeak, the Epic AppImage, Hermes itself, browser profiles.
- **Repartitioning `/mnt/FILES`**: the drive is `nvme0n1p1` (1.8T, btrfs, 89% used, ~210G free). Carving an OS
  partition out of it means shrinking btrfs first (`btrfs filesystem resize`), then the partition. Take a
  backup first; this is outside the script.
  - The label `FILES` must survive. The script matches on it.
  - The OS currently lives on `nvme1n1p6` (311G); installing there instead avoids the shrink.
- **Mount options `nosuid,nodev`** were copied from this host. Flatpak's bubblewrap sandbox does not need
  suid binaries on the installation, but Task 22.4 is where this gets proven. If apps fail to start, drop
  `nosuid` in `scripts/apps-drive.conf`.
- **Bitwarden on the drive** means no password manager when the drive is absent (the browser extension still works).
- **Flatpak builds differ from pacman ones**: Discord screen share goes through the portal; OBS plugins must be
  Flatpak extensions.
- **Wallpapers become public** in the GitHub repo (A11).
- **Hermes backup = all secrets in one file.** `.env`, `auth.json` and the OAuth tokens are inside the zip on
  `/mnt/FILES/Backups/hermes`. Keep that folder out of anything synced or shared. Delete old zips with
  `hermes backup -k N` or by hand.
- **OAuth token rotation (UNVERIFIED).** Providers that rotate refresh tokens (e.g. the Copilot login,
  `.copilot_jwt.json`) may sign out whichever machine refreshes second once the VM uses the same login. If the
  host then fails to authenticate, log in again there (`hermes auth` / `hermes model`). Using the VM only
  briefly keeps this unlikely.
- **Paths inside the Hermes backup** (`HERMES_HOME`, profile paths, `fish_user_paths`) assume `/home/user`. A
  VM user with another name gets a working but partly mis-pathed Hermes. Prefer creating the VM user as `user`.
- **Resuming the same session on two machines forks it.** After the import, host and VM each continue their
  own copy; nothing syncs back.
- **Save states are powered-off checkpoints.** Saving shuts the VM down (A13). `apps-test.qcow2` is only
  covered by snapshots taken after Task 1 Step 4.
- Open question (A7, deferred by the user): migrate THIS host to mise node after the VM runs pass.
