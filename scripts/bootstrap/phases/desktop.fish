# Test VM only (opt-in; the wizard preselects it when it detects a VM):
# SSH reachable from the VM host alone, plus QEMU/SPICE guest tools.
function phase_vmguest
    log_info "Phase: test-VM guest (SSH from the host, guest tools)"
    set -l missing
    for pkg in openssh qemu-guest-agent spice-vdagent
        pkg_installed $pkg; or set -a missing $pkg
    end
    if test (count $missing) -gt 0
        run sudo pacman -S --needed --noconfirm $missing; or return 1
    else
        log_skip "guest packages installed"
    end
    if systemctl is-enabled -q sshd 2>/dev/null; and systemctl is-active -q sshd 2>/dev/null
        log_skip "sshd enabled and running"
    else
        run sudo systemctl enable --now sshd; or return 1
    end

    # The VM host is the default gateway on the libvirt NAT network.
    set -l host (ip route show default 2>/dev/null | string match -rg 'via (\S+)')[1]
    if test -z "$host"
        log_warn "no default gateway - add the SSH firewall rule by hand"
    else if systemctl is-active -q ufw 2>/dev/null
        if test $DOTFILES_DRY_RUN -eq 0; and sudo ufw status | string match -rq "^22/tcp\s+ALLOW( IN)?\s+$host\b"
            log_skip "ufw already allows SSH from $host"
        else
            run sudo ufw allow from $host to any port 22 proto tcp; or return 1
        end
    end

    if test $DOTFILES_DRY_RUN -eq 0; and test -f /etc/ssh/ssh_host_ed25519_key.pub
        log_info "SSH host key: compare it on the host before ssh-copy-id"
        ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
        log_info "Then on the HOST: ssh-copy-id -i ~/.ssh/id_ed25519.pub "(whoami)"@"(ip route get $host 2>/dev/null | string match -rg 'src (\S+)')
    end
end

function phase_services
    log_info "Phase: system services and groups"

    # WebHID access for the two receivers, without a kernel driver or world-writable devices.
    for rule in 70-aula-f75-he.rules 70-rapoo-vt7.rules
        set -l src $REPO_ROOT/scripts/udev/$rule
        set -l dest /etc/udev/rules.d/$rule
        if test $DOTFILES_DRY_RUN -eq 0; and cmp -s -- $src $dest
            log_skip "$dest already installed"
        else
            run sudo install -Dm0644 -- $src $dest; or return 1
        end
    end
    run sudo udevadm control --reload-rules; or return 1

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

    # VMs whose disks live on the FILES drive survive a reinstall. Re-register
    # the ones `tests/vm-snap.fish export` saved as <drive>/VMs/<name>/<name>.xml
    # (older exports: <drive>/VMs/<name>.xml), each with <name>_VARS.fd next to it.
    set -l mnt (drive_mount)
    test -n "$mnt"; or return 0
    for xml in $mnt/VMs/*.xml $mnt/VMs/*/*.xml
        test -f $xml; or continue
        set -l name (domain_xml_field $xml name)
        if test $DOTFILES_DRY_RUN -eq 1; and not sudo -n true 2>/dev/null
            log_info "would define VM '$name' from $xml if missing"
            continue
        end
        if sudo virsh -c qemu:///system dominfo $name >/dev/null 2>&1
            log_skip "VM '$name' already defined"
            continue
        end
        set -l nvram (domain_xml_field $xml nvram)
        set -l vars (path change-extension '' $xml)_VARS.fd
        if test -n "$nvram"; and test -f $vars
            run sudo install -D -m 0600 $vars $nvram
        end
        run sudo virsh -c qemu:///system define $xml
    end
    return 0
end

function phase_desktop
    log_info "Phase: desktop settings"

    # Only the selected screenshot integration owns this preference migration.
    if selected_item config:apps/swash
        run mkdir -p $HOME/Pictures/Screenshots
        run /usr/bin/python3 -B $REPO_ROOT/apps/swash/configure.py; or return 1
    end
    have xdg-user-dirs-update; and run xdg-user-dirs-update

    # libadwaita/portal apps read gsettings, not gtk-3.0/settings.ini.
    if selected_item config:desktop/gtk; and have gsettings
        for kv in gtk-theme=adw-gtk3-dark color-scheme=prefer-dark cursor-theme=Bibata-Modern-Ice cursor-size=24
            set -l k (string split -m1 '=' -- $kv)
            if test "$(gsettings get org.gnome.desktop.interface $k[1] 2>/dev/null | string trim -c "'")" = $k[2]
                log_skip "gsettings $k[1] = $k[2]"
            else
                run gsettings set org.gnome.desktop.interface $k[1] $k[2]
            end
        end
    end

    if selected_item config:desktop/gtk
        # XWayland/X11 fallback cursor belongs to the GTK appearance config.
        set -l idx $HOME/.icons/default/index.theme
        set -l want '[Icon Theme]' 'Name=Default' 'Comment=Default Cursor Theme' 'Inherits=Bibata-Modern-Ice'
        if test -f $idx; and test "$(string join '|' -- (cat $idx))" = (string join '|' -- $want)
            log_skip "default cursor index.theme"
        else
            run mkdir -p (dirname $idx)
            test $DOTFILES_DRY_RUN -eq 0; and printf '%s\n' $want >$idx
            log_ok "wrote $idx"
        end
    end

    # WezTerm is the terminal everywhere (Dolphin "Open Terminal", KIO).
    if selected_item config:terminal/wezterm; and have kwriteconfig6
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
