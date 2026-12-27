function bootstrap_run
    preflight; or return 1
    # Each wizard step is its own process, maybe started before winget wrote PATH (--only mise).
    test $PROFILE = windows; and _windows_refresh_path

    set -g FAILED_PHASES
    for p in $PHASES
        if should_run $p
            if not phase_$p
                log_error "phase '$p' failed"
                set -a FAILED_PHASES $p
            end
        else if set -q DOTFILES_WIZARD
            # One step per run under the setup wizard: no list of the other phases.
        else if is_opted_out $p
            log_skip "phase '$p' (opt-in: add --with $p)"
        else
            log_skip "phase '$p' (filtered out)"
        end
    end

    # The wizard shows its own progress and, at the end, what is left by hand.
    if set -q DOTFILES_WIZARD
        test (count $FAILED_PHASES) -eq 0
        return
    end

    echo
    if test (count $FAILED_PHASES) -gt 0
        log_error "Bootstrap finished with failures: $FAILED_PHASES"
    else
        log_info "Bootstrap complete."
    end

    log_warn "Next steps (manual):"
    if test $PROFILE = desktop; and should_run obs; and not test -f $HOME/.var/app/com.obsproject.Studio/config/obs-studio/user.ini
        echo "  - OBS instant replay: open OBS once, close it, then ./bootstrap.sh --resume"
    end
    if test $PROFILE = wsl
        echo "  - Run 'wsl --shutdown' from Windows if /etc/wsl.conf changed"
    end
    if test $PROFILE = windows
        echo "  - Open a new WezTerm or terminal window to pick up the tools just installed"
        echo "  - Authenticate Salesforce orgs:  sf org login web --alias DEV"
        echo "  - Reboot Windows once before the first cargo/tauri build (the C++ build tools ask for it)"
        echo "  - Tauri Android: open Android Studio once; its wizard installs the SDK; add the NDK in SDK Manager > SDK Tools"
    else
        echo "  - Restart your terminal (or log out/in) to pick up fish, mise and new groups"
        echo "  - Authenticate Salesforce orgs:  sf org login web --alias DEV"
    end
    echo "  - Set your git identity if unset: git config --global user.email you@example.com"
    if test $PROFILE = desktop
        echo "  - Projects: ./bootstrap.fish --with projects --with repos (public repos, then sign in to GitHub to pick yours)"
        echo "  - tauri-app: copy .env.example to .env and fill TMDB_API_KEY / RAWG_API_KEY"
        echo "  - Android (optional): open Android Studio once to install the SDK into ~/Android/Sdk"
        echo "  - Hermes: put a 'hermes backup' zip in /mnt/FILES/Backups/hermes, then ./bootstrap.fish --only hermes"
    end

    test (count $FAILED_PHASES) -eq 0
end
