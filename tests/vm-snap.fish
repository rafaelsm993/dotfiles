#!/usr/bin/env fish
# Save states for the bootstrap test VM: an internal qcow2 snapshot of every
# disk, plus copies of the UEFI NVRAM and the domain XML.
#   sudo fish tests/vm-snap.fish save NAME     shut down (if needed), snapshot, restart if it was running
#   sudo fish tests/vm-snap.fish revert NAME   power off, restore XML + disks + NVRAM (VM stays off)
#   sudo fish tests/vm-snap.fish list
#   sudo fish tests/vm-snap.fish delete NAME
#   sudo fish tests/vm-snap.fish export        domain XML + NVRAM next to the disks (<VMs>/<dom>.xml),
#                                              so the bootstrap re-registers the VM after a reinstall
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
    die "usage: vm-snap.fish save|revert|delete NAME, or vm-snap.fish list|export"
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
    case export
        # The disks already live on the drive; save what libvirt keeps on the
        # OS partition. Shut the VM down first for a consistent NVRAM copy.
        set -l vms (path dirname $store)/..
        set vms (path resolve $vms)
        v dumpxml --inactive $dom >$vms/$dom.xml
        cp (nvram) $vms/{$dom}_VARS.fd
        chown --reference=$vms $vms/$dom.xml $vms/{$dom}_VARS.fd
        echo "exported $vms/$dom.xml and $vms/"$dom"_VARS.fd"
    case '*'
        die "usage: vm-snap.fish save|revert|delete NAME, or vm-snap.fish list|export"
end
