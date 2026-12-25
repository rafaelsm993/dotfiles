# Windows 11 test VM

Unattended Windows 11 in libvirt: tests the Windows debloat, the apps and the WSL bootstrap
(`windows/`). **HOST** lines run on your PC (fish), **VM** lines in the Windows VM (PowerShell).
The VM downloads `get.sh` and `windows/wsl-init.sh` from GitHub, so push before testing.

Files live in `/mnt/FILES/VMs/win11/`: `iso/` (the Microsoft ISO), `win11.qcow2`,
`autounattend.xml` and `win11-unattended.iso`. The last two hold your Windows password (mode 600).

## 1. Build the unattended ISO (HOST)

Needs `7z`, `xorriso`, `wimlib` and about 17 GB free on `/mnt/FILES` while it runs.

```fish
cd /mnt/FILES/Projects/dotfiles
python3 windows/build_unattend.py --user (whoami) --target vm --out /mnt/FILES/VMs/win11 \
    --merge /mnt/FILES/VMs/win11/iso/Win11_25H2_EnglishInternational_x64_v2.iso
```

Check: `xorriso -indev /mnt/FILES/VMs/win11/win11-unattended.iso -ls /sources 2>/dev/null | grep install`
lists `install.swm`, `install2.swm`, ... and no `install.wim`.

## 2. Create the VM (HOST)

Needs `swtpm`. Run it from your own terminal (not from a Python venv: `virt-install` needs the system `gi`).

```fish
virt-install --connect qemu:///system --name win11 --os-variant win11 \
  --memory 12288 --vcpus 8,sockets=1,cores=4,threads=2 --cpu host-passthrough \
  --boot uefi --tpm backend.type=emulator,backend.version=2.0,model=tpm-crb \
  --disk path=/mnt/FILES/VMs/win11/win11.qcow2,size=80,format=qcow2,bus=sata \
  --cdrom /mnt/FILES/VMs/win11/win11-unattended.iso \
  --network network=default,model=e1000e \
  --noautoconsole
virt-manager --connect qemu:///system --show-domain-console win11
```

No key press is needed. The install reboots twice, signs in once by itself, then a PowerShell window
installs the apps and Arch WSL. It asks one thing: the Linux password. Then WezTerm opens with `get.sh`.

Logs inside the VM: `C:\Windows\Panther\setupact.log`, `C:\Windows\Setup\Scripts\specialize.log`,
`C:\Windows\Setup\Scripts\first-logon.log`.

## 3. Check (VM)

| Command | Expected |
|---|---|
| `Get-AppxPackage *BingNews*` | nothing |
| `winget list --id wez.wezterm` | one row |
| `wsl -l -v` | `archlinux  Running  2` |
| `wsl -d archlinux -- whoami` | your user (not root) |
| `(Get-ItemProperty 'HKCU:\Control Panel\Mouse').MouseSpeed` | `0` |
| right-click on the desktop | the full menu, no "Show more options" |

## 4. Save a clean state (HOST)

```fish
virsh -c qemu:///system shutdown win11
virsh -c qemu:///system snapshot-create-as win11 fresh-install --description "unattended install + WSL"
```

The TPM state (swtpm) is not part of libvirt snapshots. That is harmless without BitLocker.

## Start over (HOST)

```fish
virsh -c qemu:///system destroy win11
virsh -c qemu:///system undefine win11 --nvram --tpm --snapshots-metadata --remove-all-storage
```

`--remove-all-storage` deletes `win11.qcow2` **and** the attached ISO. Detach the CD first
(`virsh -c qemu:///system domblklist win11` shows the CD's target, e.g. `sdb`; then
`virsh -c qemu:///system change-media win11 sdb --eject --config`) to keep `win11-unattended.iso`.
