# Mount point from scripts/apps-drive.conf when that drive is mounted,
# nothing otherwise.
function drive_mount
    type -q mountpoint; or return 0   # MSYS2 (windows profile): no mountpoint(1) and no FILES drive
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
