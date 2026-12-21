# Vivaldi look and feel (theme, panels, toolbars, tabs, layouts, shortcuts) from
# apps/vivaldi/look-and-feel. Passwords, cookies, history and the Sync login are
# never touched. Applied once per export: later local tweaks survive re-runs.
function phase_vivaldi
    if set -q SELECTION_ACTIVE
        selected_phase vivaldi; or return 0
    end
    log_info "Phase: Vivaldi look and feel"
    set -l profile $HOME/.config/vivaldi/Default
    set -q DOTFILES_VIVALDI_PROFILE; and set profile $DOTFILES_VIVALDI_PROFILE
    if test $DOTFILES_DRY_RUN -eq 0; and pgrep -x vivaldi-bin >/dev/null
        log_warn "Vivaldi is running (it rewrites its settings on exit) - close it, then run: ./bootstrap.fish --profile desktop --only vivaldi"
        return 0
    end
    run /usr/bin/python3 -B $REPO_ROOT/apps/vivaldi/look.py restore --profile $profile; or return 1
    # Keep the repo copy current (export --auto every 15 min; see config/apps/vivaldi/.config/systemd/user).
    run systemctl --user enable --now dotfiles-vivaldi-look.timer
end
