# Fresh CachyOS Install on the FILES Drive

> **Execution:** Plan only. The user controls sudo, physical drive changes, and both disk-write confirmations. Stop at each checkpoint if the observed device, sizes, or operation summary differ. Nothing here authorizes formatting FILES or changing the Kingston drive.

**Goal:** Install fresh CachyOS on the WD NVMe while keeping the existing FILES filesystem, directory tree, and `/mnt/FILES` mount path intact.

**Architecture:** Shrink the existing FILES Btrfs partition from its **right edge** in a UEFI live session, then install only into the newly freed space with a dedicated EFI System Partition and a Btrfs root on the WD. Leave the Kingston’s current CachyOS and Windows intact as fallback; mount the original FILES partition by its existing identity before bootstrapping the new OS.

## Verified starting point and sizing

Host read-only inventory, 2026-12-11 around 19:38 UTC−03:

- **Target:** WD Green SN350 2 TB, serial `25311K806253`, currently `/dev/nvme0n1`. Its only GPT partition is Btrfs `FILES`: filesystem UUID `08dedd80-aadf-429c-8276-bea95053d42a`, PARTUUID `1f3e6367-32be-4951-8dfe-19260ce544b0`, start sector `34`. Its stable disk path is `/dev/disk/by-id/nvme-WD_Green_SN350_2TB_25311K806253`. The current OS also exposes the same filesystem at `/run/media/user/FILES`; this is an alias, not a backup.
- **Leave alone:** Kingston SNV2S500G, serial `50026B7282D9CC6F`, currently `/dev/nvme1n1`. It holds the current CachyOS `/` and `/home` on `p6`, current Limine `/boot` on `p5`, and the Windows partitions. UEFI is in use; Secure Boot was off.
- **Space:** The current CachyOS root/home filesystem uses about **296 GiB** and is **96%** full. FILES currently uses about **638 GiB** out of **1,863 GiB**; the older 157G free reading is not the current measurement. Measure again before execution because space use can change and Btrfs must be able to relocate its chunks.
- **Recommendation:** **400 GiB for CachyOS root (409600 MiB)** and **4 GiB for Limine’s FAT32 ESP (4096 MiB, `/boot`)**. Free **405 GiB (414720 MiB)** from the end of FILES to allow alignment. This gives the root filesystem about **104 GiB** more than the current OS's usage and leaves FILES about **1,458 GiB total with roughly 820 GiB nominal free** at current usage. New Btrfs reserves and allocation affect actual free space. Do not split out `/home`, Apps, or Games and do not create a disk swap partition for this setup; verify zram later. Disk hibernation is not part of this plan.
- Dotfiles were at `370b4a4`, with a **local, uncommitted** `hypr/.config/hypr/hyprland.lua` change for default English (US). The FILES checkout will survive the resize, but keep the change in the external copy and have the user commit it themselves later if desired. Existing game snapshot: `/mnt/FILES/Backups/saves/2026-12-11_191904`. VM was off; `/mnt/FILES/VMs/cachyos.xml` and `cachyos_VARS.fd` existed. Backup drive and live USB availability were not verified.

## 1 — Lock down the disk identities and recoverable data (2–5 min setup)

On the **old host**, verify the WD serial, FILES identifiers, and that the VM is off. Commands use Bash or a compatible shell unless explicitly run via `fish`.

```bash
lsblk -e7 -o NAME,MODEL,SERIAL,SIZE,FSTYPE,LABEL,UUID,PARTUUID,START,MOUNTPOINTS
findmnt -T /mnt/FILES -no SOURCE,TARGET,FSTYPE
virsh -c qemu:///system domstate cachyos
```

Expect the identities above, `/mnt/FILES` on the WD Btrfs, and `shut off`. Use the stable WD ID in later checks; device numbers can change. Close Steam, recomps, sync tools and any other process writing to FILES. If the VM configuration changed since export, re-export while shut off (`cd /mnt/FILES/Projects/dotfiles && sudo fish tests/vm-snap.fish export`); confirm both output files exist, and that the exported XML still points at `/mnt/FILES/VMs/`.

Preserve local-only data before shutdown: fresh Hermes backup if needed; Bruno secret values in an approved vault (the private Git repo lacks them); Git worktrees, browser recovery/export, SSH/GPG keys, and any other local-only old-home data on encrypted external storage as appropriate. Do not upload secrets or reuse the entire old home on the new OS. The existing game save snapshot is on FILES and will be covered by the external copy below. Verify `unzip -t` on the selected Hermes ZIP and `sha256sum -c SHA256SUMS` from inside the saves snapshot if available.

## 2 — Make and verify a backup on another physical device (2–5 min to start; copying and checksumming can take hours)

Attach an independent encrypted backup drive (a volume with Linux filesystem support for permissions, xattrs and ACLs). Mount it at `/mnt/OFFSITE`, or substitute its actual mount point throughout. Confirm its physical parent/serial is neither internal NVMe, that `/mnt/OFFSITE` is a real mount, and there is enough space. The **apparent** size can exceed `df` used due to sparse files, reflinks and subvolumes; account for this rather than assuming the destination needs only 638 GiB. If authoritative Btrfs snapshot history is needed, inspect `sudo btrfs subvolume list /mnt/FILES` and preserve required subvolumes separately with Btrfs-native backups; the file copy preserves file content/tree, not subvolume boundaries or reflink relationships.

```bash
mountpoint /mnt/OFFSITE
findmnt -M /mnt/OFFSITE -o SOURCE,TARGET,FSTYPE
lsblk -e7 -o NAME,PKNAME,MODEL,SERIAL,SIZE,MOUNTPOINTS
sudo du --apparent-size -B1 -s /mnt/FILES
df -h /mnt/OFFSITE
```

On the old host, after verifying source/destination, copy into a **new** destination directory. Stop on any error. Do not use `--delete`. Record the GPT metadata for reference, not as a standalone filesystem backup or a restore script.

```bash
(
  set -euo pipefail
  mountpoint -q /mnt/OFFSITE
  mountpoint -q /mnt/FILES
  sudo mkdir -m 0700 /mnt/OFFSITE/FILES-pre-cachyos
  sudo sfdisk --dump /dev/disk/by-id/nvme-WD_Green_SN350_2TB_25311K806253 | sudo tee /mnt/OFFSITE/FILES-pre-cachyos/WD-GPT-before.txt >/dev/null
  sudo rsync -aHAXS --numeric-ids --info=progress2 /mnt/FILES/ /mnt/OFFSITE/FILES-pre-cachyos/FILES/
  sudo rsync -aHAXS --numeric-ids --dry-run --checksum --itemize-changes /mnt/FILES/ /mnt/OFFSITE/FILES-pre-cachyos/FILES/
)
```

Acceptance: GPT dump exists and identifies the original FILES partition, both rsync commands succeed, and verification prints no changes. Check the backed-up dotfiles, ROM save manifest, VM exports and any critical personal files. If no external copy can be verified, **stop before repartitioning**. Unmount and disconnect the backup device before editing partitions. Keep it disconnected during installation.

## 3 — Boot live and review the shrink (2–5 min setup)

Boot a supported CachyOS live USB in UEFI mode; verify the official ISO checksum before making the USB. Use GParted from the live environment or a separate UEFI-booted GParted Live USB if needed. The Kingston may be temporarily disconnected with the machine powered off if convenient, but it is not required. Never select a disk by `nvme0n1` alone.

```bash
test -d /sys/firmware/efi && echo 'UEFI mode'
readlink -f /dev/disk/by-id/nvme-WD_Green_SN350_2TB_25311K806253
lsblk -e7 -o NAME,MODEL,SERIAL,SIZE,FSTYPE,LABEL,UUID,PARTUUID,START,MOUNTPOINTS
```

Expect `UEFI mode` and the same WD serial and FILES UUID/PARTUUID/start. Verify the FILES partition has **no mountpoints**; unmount it from the live desktop if auto-mounted, and do not proceed if any alias remains. Verify its filesystem is healthy before modifying it (an offline `sudo btrfs check --readonly /dev/disk/by-partuuid/1f3e6367-32be-4951-8dfe-19260ce544b0` is appropriate; never add `--repair`). If checking the minimum shrink size separately, temporarily mount FILES read-only, run `sudo btrfs inspect-internal min-dev-size <its mountpoint>`, and unmount again. Expect the minimum to be below the planned ~1,458 GiB final partition size; this was not measured in plan mode. Stop on errors, degraded storage, or a larger minimum.

## 4 — Shrink only FILES from the end (2–5 min review; resize may run much longer)

In GParted select the **WD Green SN350**. Open **Resize/Move** on its existing Btrfs `FILES` partition. Reduce only the right edge to leave **414720 MiB free following**, allowing small alignment corrections if necessary. **Do not move the start**; the existing first sector is `34` and is not MiB-aligned. If the GUI proposes repositioning/alignment, use a mode that leaves the existing start unchanged; otherwise cancel. Do not delete, recreate, or format the partition. Do not use `parted resizepart` or another partition-only shrink since the Btrfs filesystem has to shrink first.

**Checkpoint before Apply:** the only queued operation is a Btrfs shrink of FILES, not a move, format, or action on the Kingston. Use GParted’s filesystem-aware operation; wait until it has completed and never power it off during resize. If GParted does not offer Btrfs shrink or reports failure, stop and record the actual state rather than trying a second tool blindly.

```bash
lsblk -e7 -o NAME,MODEL,SERIAL,SIZE,FSTYPE,LABEL,UUID,PARTUUID,START,MOUNTPOINTS
sudo parted -s /dev/disk/by-id/nvme-WD_Green_SN350_2TB_25311K806253 unit MiB print free
```

Expect FILES to retain same UUID, PARTUUID, and first sector, and a span of at least **413696 MiB** (root + ESP) free at the **end**. Optionally mount FILES read-only at `/mnt/files-check` and confirm `Games`, `Projects`, `Backups`, `Studies`, `VMs`, and `WSL` are present before unmounting again; do this check before entering the installer. If the file tree or identities differ unexpectedly, do not proceed.

## 5 — Install into the new free space only (2–5 min review; installation takes longer)

Use CachyOS Calamares → **Manual partitioning**, with **Limine**. Follow [CachyOS's UEFI manual partitioning instructions](https://wiki.cachyos.org/installation/installation_on_root/#manual-partitioning). On the WD create two **new** partitions from the freed span:

- **4096 MiB FAT32**, `boot`/`esp` flag, mount `/boot`. This is the new install's ESP; do not reuse either Kingston ESP.
- **409600 MiB Btrfs**, mount `/`; allow CachyOS to create its normal Btrfs subvolume layout, including `/home` on the same filesystem. A distinct label such as `CACHY-WD` is useful if supported; it must not be `FILES`.

Do not assign a mount point or request formatting for the existing FILES partition in the installer. Do not select Reuse/Replace, Erase disk, or Install alongside instead of the manual layout. Choose Hyprland, user `user`, and English (US) keyboard. **Checkpoint before Install Now:** the summary may format only the new WD root and new WD ESP; FILES and all Kingston partitions must have no pending operations. Stop if the boot target is the old ESP. Install, remove the USB, and use the firmware boot selector to choose the WD Limine entry; if two entries share a name, distinguish them by drive/ESP PARTUUID rather than name.

## 6 — Verify new boot and mount FILES before bootstrap (2–5 min)

On the **new CachyOS**:

```bash
findmnt -no SOURCE,FSTYPE /
findmnt -no SOURCE,FSTYPE /boot
lsblk -e7 -o NAME,PKNAME,MODEL,SERIAL,SIZE,FSTYPE,LABEL,UUID,PARTUUID,MOUNTPOINTS
bootctl status --no-pager
```

Expect `/` from the new ~400 GiB Btrfs partition on WD and `/boot` from its new ~4 GiB vfat ESP; Limine must be booting from the WD ESP, not the previously observed Kingston ESP PARTUUID `ed6a53ca-cdbf-4096-b623-9a71382875a8`. If the new system does not boot properly, select the old Kingston install from firmware and diagnose without reformatting anything.

```bash
sudo mkdir -p /mnt/FILES
sudo mount UUID=08dedd80-aadf-429c-8276-bea95053d42a /mnt/FILES
findmnt -M /mnt/FILES -no SOURCE,TARGET,FSTYPE
ls -d /mnt/FILES/{Backups,Games,Projects,Studies,VMs,WSL}
```

Expect the original Btrfs FILES partition, with all those directories under the **same** mount path. Do not `chown -R` or move anything. Check UID (`id -u`) and a representative project’s ownership (`stat -c '%u %g %n' /mnt/FILES/Projects/dotfiles`) if permissions differ. Keep `/run/media/user/FILES` as a separate compatibility concern: existing launcher data may use that literal path. Fresh OS need only `/mnt/FILES` for bootstrap; relink any games still using the old path in their launcher instead of moving data or mounting the same filesystem twice by default.

## 7 — Restore the setup and verify it (2–5 min to launch; installs take longer)

```bash
cd /mnt/FILES/Projects/dotfiles
 git status --short --branch
 grep -n 'kb_layout' hypr/.config/hypr/hyprland.lua
 ./bootstrap.sh
```

Use the surviving checkout rather than recloning or overwriting local work. Expect the global `kb_layout` to be `us`; do not overwrite the existing AULA US International override. Bootstrap should report completion with no failed phases. If there is a failure, fix and rerun only that phase; don't skip verifying the permanent FILES mount. Log out and back in. Then run:

```bash
gh auth login -p https -w
gh auth setup-git
cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --only projects
```

Verify Bruno opens both Intelipost and Marketing Cloud – Curva ABC from `/mnt/FILES/Projects/apis-collection`. If an existing checkout predates the backup, inspect its status and update deliberately; projects does not overwrite or pull existing repos. Re-enter Bruno secrets from the vault. For optional Hermes restore use `cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --only hermes`; verify saved sessions before starting a gateway and don't run a second gateway on the old OS.

## 8 — Post-reboot acceptance and rollback boundaries (2–5 min per check)

After a normal reboot **without manually mounting FILES**, confirm `findmnt -M /mnt/FILES` reports the original filesystem and `findmnt -no SOURCE /` reports the new root. Confirm the graphical login succeeds, `hyprctl configerrors` is empty, `hyprctl devices -j` shows the expected keyboard layout, `swapon --show` reflects intended zram if enabled, `flatpak list --installation=apps-drive --app` accesses the on-drive install, and `virsh -c qemu:///system domblklist cachyos --details` points at the original VM disks under `/mnt/FILES/VMs/`. Confirm the save snapshot checks with `sha256sum -c SHA256SUMS` from inside `/mnt/FILES/Backups/saves/2026-12-11_191904`. Keep the backup and leave the old OS alone until the new desktop and key workflows are verified.

- **If formatting or resize goes wrong:** stop writes to WD. Use the external backup to recover. Restoring the old GPT by itself does not restore Btrfs data and may overlap new partitions; do not apply the saved dump as an automatic rollback.
- **Tradeoffs:** the same WD now holds OS and data, so a device failure can take both. Keep an off-drive backup. No partition changes were exercised during planning; the layout gates, boot checks, and verified restore paths are the acceptance tests, not unit/TDD tests.
- **Open at execution:** independent backup capacity, live USB availability, final Btrfs minimum/geometry, and whether to choose a bigger root if the user wants more tools, caches or snapshots. This plan does not repurpose the Kingston.
