# CachyOS VM in virt-manager: Implementation Plan

> Execution: run it inline in the foreground so the user sees every command. Commands that need sudo
> will ask for the user's password interactively. The agent must not type the password itself.
> This plan changes the host system only. Nothing in this dotfiles repo changes and nothing is committed.

Goal: boot `/run/media/user/Ventoy/ISOs/cachyos-desktop-linux-260628.iso` in a KVM/QEMU VM that
virt-manager manages, using UEFI, NAT networking and a virtio disk stored on /mnt/FILES.

Architecture: libvirt (already installed, but no daemon running) runs the VM through the modular
`virtqemud` daemon on the `qemu:///system` connection. The VM is created with one `virt-install`
command, which ships with the virt-manager package. That makes the setup exact and repeatable, and the
VM appears in the virt-manager GUI right away, where the user installs CachyOS through its graphical
console. The disk image goes on /mnt/FILES (221G free) instead of `/` (16G free).

Tech stack: libvirt 12.9, qemu-full 11.1.3, edk2-ovmf (UEFI firmware), virt-manager 5.1.0, dnsmasq
(DHCP for the NAT network), and Hyprland/Wayland as the host desktop.

---

## Current context (read-only checks run 2026-11-28 ~16:20 -03)

| Fact | Observed |
|---|---|
| ISO | exists, 3,152,297,984 bytes, mode 0755, on exFAT USB `/dev/sda1` mounted at `/run/media/user/Ventoy` |
| `/run/media/user` | `drwxr-xr-x root root`, no ACL, so the `libvirt-qemu` user can read the ISO in place |
| CPU virt | AMD, `kvm_amd` loaded, `/dev/kvm` is `crw-rw-rw- root kvm` |
| Host resources | 16 threads, 30 GiB RAM (23 available), 30 GiB swap |
| Disk | `/` btrfs has 16G free (95% used). `/mnt/FILES` btrfs has 221G free, perms `drwxrwxrwx user user` |
| Installed | libvirt, qemu-full/base/desktop, dnsmasq, edk2-ovmf, iptables, nftables |
| Missing | `virt-manager` (extra 5.1.0-4, provides `virt-install`), `swtpm` (not needed, see Risks) |
| libvirt daemons | `libvirtd`, `libvirtd.socket` and `virtqemud.socket` are all inactive and disabled. `virsh` fails with "Failed to connect socket to '/var/run/libvirt/virtqemud-sock'" |
| Groups | user `user` is NOT in `libvirt`. Group `libvirt` (gid 952) exists, with no members |
| qemu.conf | `user`/`group` are commented out, so the Arch default `libvirt-qemu` (uid 949, in `kvm`) applies |
| Firewall | `ufw` is active with `DEFAULT_FORWARD_POLICY="DROP"` in `/etc/default/ufw`. firewalld is inactive. libvirt's `firewall_backend` is the default (nftables) |
| Session | Wayland (Hyprland) |

Assumptions (the user can override any of these, see Open questions):
- VM size: 4 vCPU, 8 GiB RAM, 60 GiB thin-provisioned qcow2. It uses about 0 bytes until the guest writes data.
- UEFI boot. CachyOS's installer defaults to systemd-boot/Limine on UEFI.
- No 3D acceleration on the first boot (plain virtio-gpu). Enabling virgl is an optional later task.
- The ISO stays on the USB stick. Task 3b copies it to disk only if the stick may be unplugged.

---

## Task 1: Install virt-manager

Objective: install the GUI plus `virt-install`.

Run:
```fish
sudo pacman -S --needed virt-manager
```
Expected: pacman resolves `virt-manager` from `extra` (5.1.0-x) plus dependencies such as
`libosinfo`, `osinfo-db`, `gtk-vnc` and `spice-gtk`. It finishes without errors.

Verify:
```fish
virt-install --version; and pacman -Q virt-manager
```
Expected: `5.1.0` and then `virt-manager 5.1.0-4` (or newer).

## Task 2: Start libvirt (modular daemons) and join the libvirt group

Objective: make `qemu:///system` reachable without root.

Step 1: enable the modular sockets. Use these, not the monolithic `libvirtd`, which is the current
Arch default. Do not enable both.
```fish
for drv in qemu network nodedev storage interface secret
    sudo systemctl enable --now virt{$drv}d.socket virt{$drv}d-ro.socket virt{$drv}d-admin.socket
end
sudo systemctl enable --now virtlogd.socket
```
Expected: one "Created symlink ..." line per socket. No errors.

Step 2: add the user to the `libvirt` group so that virt-manager doesn't prompt for polkit auth every time.
```fish
sudo usermod -aG libvirt user
```
Group membership applies only to new logins. Do not log out mid-task. Use `sg` for the rest of this
session and log out/in later:
```fish
sg libvirt -c 'virsh -c qemu:///system version'
```
Expected: lines such as `Compiled against library: libvirt 12.9.0` and `Running hypervisor: QEMU 11.1.3`.
If it still says "Failed to connect socket", run
`systemctl status virtqemud.socket` and stop. The socket didn't come up.

Step 3: check the host capabilities.
```fish
virt-host-validate qemu
```
Expected: `PASS` for "hardware virtualization", "/dev/kvm exists" and "/dev/kvm is accessible".
WARNs about the IOMMU or "secure guest support" are fine and can be ignored.

## Task 3: Default NAT network

Objective: give the VM internet access through `virbr0`.

```fish
sudo virsh -c qemu:///system net-list --all
```
Expected: a row named `default`. If it is missing, define it from the file the libvirt package ships:
```fish
sudo virsh -c qemu:///system net-define /usr/share/libvirt/networks/default.xml
```
Then:
```fish
sudo virsh -c qemu:///system net-start default
sudo virsh -c qemu:///system net-autostart default
sudo virsh -c qemu:///system net-list --all
```
Expected: `default   active   yes   yes`. Also check `ip -br addr show virbr0`, which should show `192.168.122.1/24`.
(If `net-start` fails with "Network is already in use", another 192.168.122.0/24 route exists,
for example a docker network. Run `ip route | grep 192.168.122` and report it. Do not guess a fix.)

### Task 3b (only if the USB stick might be removed while the VM is in use)
```fish
mkdir -p /mnt/FILES/VMs/iso
cp /run/media/user/Ventoy/ISOs/cachyos-desktop-linux-260628.iso /mnt/FILES/VMs/iso/
```
Then use `/mnt/FILES/VMs/iso/cachyos-desktop-linux-260628.iso` as the `--cdrom` path in Task 5.

## Task 4: Disk directory with copy-on-write disabled (btrfs)

Objective: avoid qcow2-on-btrfs fragmentation. `chattr +C` only affects files created after it is set,
so set it on the empty directory BEFORE creating the image.

```fish
mkdir -p /mnt/FILES/VMs
chattr +C /mnt/FILES/VMs
lsattr -d /mnt/FILES/VMs
```
Expected: the attribute string contains `C`, for example `---------------C------ /mnt/FILES/VMs`.

Permissions: `/mnt` (755) and `/mnt/FILES` (777) can already be traversed by `libvirt-qemu`, and
libvirt's DAC driver chowns the disk image when the VM starts. Nothing else is needed here.

## Task 5: Create and boot the VM

Objective: define the VM, attach the ISO and open its console in virt-manager.

```fish
sg libvirt -c 'virt-install \
  --connect qemu:///system \
  --name cachyos \
  --osinfo archlinux \
  --boot uefi \
  --vcpus 4 \
  --cpu host-passthrough \
  --memory 8192 \
  --disk path=/mnt/FILES/VMs/cachyos.qcow2,size=60,format=qcow2,bus=virtio,discard=unmap \
  --cdrom /run/media/user/Ventoy/ISOs/cachyos-desktop-linux-260628.iso \
  --network network=default,model=virtio \
  --graphics spice \
  --video virtio \
  --channel spicevmc \
  --sound ich9 \
  --noautoconsole'
```
Expected output:
```
Starting install...
Allocating 'cachyos.qcow2'
Creating domain...
Domain is still running. Installation may be in progress.
```
(This exact text was not run here. Record what actually prints.) If the output warns that the
`libvirt-qemu` user can't search the ISO path and offers to fix it, answer yes. This should not
happen given the 755 perms observed above.

Verify:
```fish
sg libvirt -c 'virsh -c qemu:///system list --all'
```
Expected: `cachyos   running`.

Open it:
```fish
virt-manager --connect qemu:///system --show-domain-console cachyos &
```
Expected: a window shows the CachyOS boot menu, then the live desktop. The CachyOS Hello/Calamares installer
opens on the live desktop.

## Task 6: Install CachyOS in the guest (manual, in the console window)

1. In the live session, launch the installer and pick a desktop and bootloader. Any bootloader works
   on UEFI. systemd-boot is the default.
2. Target disk: `/dev/vda` (60 GiB). Choose "Erase disk". It's the VM's virtual disk only.
3. After "All done", shut the guest down from inside it (do NOT reboot into the ISO again).
4. Remove the ISO so the VM boots from disk:
   ```fish
   sg libvirt -c 'virsh -c qemu:///system change-media cachyos sda --eject --config'
   ```
   Expected: `Successfully ejected media.` If it says the disk target is not found, run
   `virsh -c qemu:///system domblklist cachyos` and use the target shown for the ISO (`sda` or `sdb`).
5. Start it again:
   ```fish
   sg libvirt -c 'virsh -c qemu:///system start cachyos'
   ```
   Expected: `Domain 'cachyos' started`, and the console shows the installed CachyOS login screen.

## Task 7: Network check inside the guest (and the ufw fix only if it fails)

In a guest terminal:
```sh
ip -br addr; ping -c3 1.1.1.1; ping -c3 archlinux.org
```
Expected: the guest has a `192.168.122.x` address and both pings get replies.

If the guest has NO 192.168.122.x address or no internet, ufw's forward DROP / input policy is
blocking virbr0 (this is common with ufw + libvirt). Allow the bridge on the host:
```fish
sudo ufw allow in on virbr0
sudo ufw route allow in on virbr0
sudo ufw route allow out on virbr0
sudo ufw reload
```
Then, in the guest, run `sudo systemctl restart NetworkManager` and re-run the pings. Expected: replies.
Apply this only when the check fails. Don't open firewall rules pre-emptively.

## Task 8 (optional): guest polish

- In the guest: `sudo pacman -S --needed spice-vdagent qemu-guest-agent`, then
  `sudo systemctl enable --now qemu-guest-agent`. This gives clipboard sharing and auto-resize in virt-manager
  (View → Scale Display → "Auto resize VM with window").
- 3D acceleration (only if the guest desktop is sluggish): shut the VM down, then in virt-manager go to
  Video Virtio → check "3D acceleration", and Display Spice → Listen type "None" → check "OpenGL".
  Verify in the guest with `glxinfo -B | grep renderer`. Expected: `virgl`. If the console goes black,
  revert both checkboxes. Spice-GL on Wayland hosts can be flaky.

---

## Validation summary (all must hold at the end)

| Check | Command | Expected |
|---|---|---|
| libvirt up | `virsh -c qemu:///system version` (after re-login, without `sg`) | prints the QEMU hypervisor version |
| network | `virsh -c qemu:///system net-list` | `default active yes` |
| VM defined | `virsh -c qemu:///system dominfo cachyos` | `State: running` (or `shut off` after shutdown), `CPU(s): 4`, `Max memory: 8388608 KiB` |
| UEFI | `virsh -c qemu:///system dumpxml cachyos \| grep -i loader` | a loader line pointing to `/usr/share/edk2/x64/OVMF_CODE*.fd` |
| disk on FILES | `qemu-img info /mnt/FILES/VMs/cachyos.qcow2` | `virtual size: 60 GiB`, `file format: qcow2` |
| boots from disk | start after the eject | installed login screen, no live ISO |
| internet in guest | `ping -c3 archlinux.org` | 3 replies |

## Rollback

```fish
sg libvirt -c 'virsh -c qemu:///system destroy cachyos'
sg libvirt -c 'virsh -c qemu:///system undefine cachyos --nvram --remove-all-storage'
```
This deletes the VM, its UEFI vars and `/mnt/FILES/VMs/cachyos.qcow2`. The ISO is never touched,
because the cdrom isn't treated as managed storage. Use `sudo pacman -Rns virt-manager` and disable the
sockets from Task 2 to undo the host setup.

## Risks, tradeoffs, open questions

- Root disk is 95% full. That's why the image lives on /mnt/FILES. libvirt still writes logs
  and NVRAM under `/var/lib/libvirt` and `/var/log/libvirt`, which is tiny. Do not use the default
  `/var/lib/libvirt/images` pool.
- ufw interaction: libvirt's nftables rules accept traffic in libvirt's own table, but ufw's
  iptables-nft FORWARD DROP still drops it. Task 7 holds the fix and applies it only on failure.
- USB ISO: if the Ventoy stick is unplugged while the live ISO is booted, the guest will hit I/O errors.
  Task 3b avoids that at the cost of 3.1G on /mnt/FILES.
- No TPM / Secure Boot: CachyOS doesn't need them, so `swtpm` is not installed. Add
  `--tpm emulator` + `pacman -S swtpm` only if the user wants to test Secure Boot later.
- Monolithic vs modular daemons: the plan uses modular sockets. If anything later enables
  `libvirtd.service` too, the two conflict. Keep only one.
- Open question 1: are 4 vCPU / 8 GiB / 60 GiB acceptable? You have 16 threads and 30 GiB, so going up to 8/16 is fine.
- Open question 2: should this setup become part of the dotfiles? `scripts/packages.txt` is the
  WSL package list, so it is the wrong place. If wanted, a separate, desktop-only bootstrap step would be a
  follow-up plan. This plan deliberately leaves the repo untouched (YAGNI).
