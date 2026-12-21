# OBS instant replay for the Shift+Alt+F1/F2 Hyprland binds (obs-replay):
# replay buffer, VAAPI encoder, file names and a local-only websocket.
function phase_obs
    if set -q SELECTION_ACTIVE
        selected_phase obs; or return 0
    end
    log_info "Phase: OBS instant replay"
    set -l root $HOME/.var/app/com.obsproject.Studio/config/obs-studio
    set -q DOTFILES_OBS_CONFIG_ROOT; and set root $DOTFILES_OBS_CONFIG_ROOT
    if not test -f $root/user.ini
        log_skip "OBS has no config yet - launch it once, close it, then run: ./bootstrap.fish --profile desktop --only obs"
        return 0
    end
    if test $DOTFILES_DRY_RUN -eq 0; and flatpak ps --columns=application 2>/dev/null | string match -q com.obsproject.Studio
        log_warn "OBS is running (it rewrites its config on exit) - close it, then run: ./bootstrap.fish --profile desktop --only obs"
        return 0
    end
    run /usr/bin/python3 $REPO_ROOT/apps/obs/configure.py --config-root $root; or return 1
    obs_firewall
end

# obs-websocket listens on every interface: only this PC may reach port 4455.
function obs_firewall
    if not have ufw
        log_skip "ufw not installed - obs-websocket stays password-protected only"
        return 0
    end
    if test $DOTFILES_DRY_RUN -eq 0; and sudo ufw status 2>/dev/null | string match -rq '^4455/tcp\s+DENY'
        log_skip "ufw already limits obs-websocket (4455) to this PC"
        return 0
    end
    # Allow before deny: ufw matches rules in order.
    run sudo ufw allow from 127.0.0.1 to any port 4455 proto tcp comment obs-websocket; or return 1
    run sudo ufw deny 4455/tcp comment obs-websocket
end
