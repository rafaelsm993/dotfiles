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
    set -l running 0
    if set -q DOTFILES_OBS_RUNNING
        set running 1
    else if test $DOTFILES_DRY_RUN -eq 0; and flatpak ps --columns=application 2>/dev/null | string match -q com.obsproject.Studio
        set running 1
    end
    if test $running -eq 1
        # Hyprland starts OBS at every login, so after the first reboot it is always running.
        set -l how (ask_choice obs_restart "OBS is running, and it rewrites its settings when it closes. Close it, apply the instant-replay settings, and start it again (minimized, replay buffer on)?" \
            restart="Yes: restart OBS now (stops a recording in progress)" later="Later: leave OBS alone")
        if test "$how" != restart
            log_warn "OBS is running (it rewrites its config on exit) - close it, then run: ./bootstrap.fish --profile desktop --only obs"
            return 0
        end
        run flatpak kill com.obsproject.Studio; or return 1
        if test $DOTFILES_DRY_RUN -eq 0
            for i in (seq 20)
                flatpak ps --columns=application 2>/dev/null | string match -q com.obsproject.Studio; or break
                sleep 0.5
            end
        end
    end
    run /usr/bin/python3 $REPO_ROOT/apps/obs/configure.py --config-root $root; or return 1
    obs_firewall
    or return 1
    if test $running -eq 1
        # Same command as Hyprland's autostart; setsid: it outlives this step's terminal.
        set -l obs setsid -f flatpak run --branch=stable --arch=x86_64 --command=obs com.obsproject.Studio --startreplaybuffer --minimize-to-tray --disable-shutdown-check
        if test $DOTFILES_DRY_RUN -eq 1
            run $obs
        else
            $obs </dev/null >/dev/null 2>&1
        end
        log_ok "OBS restarted with instant replay"
    end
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
