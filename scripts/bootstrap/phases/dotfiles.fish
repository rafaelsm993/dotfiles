function phase_wslconf
    log_info "Phase: /etc/wsl.conf"

    if not grep -qi microsoft /proc/version
        log_skip "not running under WSL"
        return 0
    end

    set -l template $REPO_ROOT/scripts/wsl.conf.template
    if not test -f $template
        log_error "missing $template"
        return 1
    end

    # Render the template for the current user (no hardcoded username).
    set -l rendered (mktemp)
    sed "s/__USER__/"(whoami)"/" $template >$rendered

    if test -f /etc/wsl.conf; and test $DOTFILES_FORCE -eq 0
        if diff -q /etc/wsl.conf $rendered >/dev/null 2>&1
            log_skip "/etc/wsl.conf already matches"
        else
            log_warn "/etc/wsl.conf exists and differs - leaving it alone (use --force to overwrite)"
            diff /etc/wsl.conf $rendered
        end
        rm -f $rendered
        return 0
    end

    run sudo install -m 0644 $rendered /etc/wsl.conf
    rm -f $rendered
    log_warn "wsl.conf changed - run 'wsl --shutdown' from Windows for it to take effect"
end

# Noctalia rewrites settings.toml and state.toml at runtime (per-monitor entries),
# which left the dotfiles dirty on every machine. They are its own files now:
# settings.toml is copied once from the repo, state.toml starts empty. Links from
# before this change become copies, content kept, so nothing looks different.
function noctalia_own_state
    set -l pkg $REPO_ROOT/config/desktop/noctalia/.local/state/noctalia
    set -l dest $HOME/.local/state/noctalia
    for name in settings.toml state.toml
        set -l file $dest/$name
        test -L $file; or continue
        string match -q -- (path resolve $pkg)/'*' (path resolve $file); or continue
        if test -f $pkg/$name
            run cp --remove-destination $pkg/$name $file; or return 1
        else
            run rm -f $file; or return 1
        end
        log_ok "$file is Noctalia's own file now (was a link into the dotfiles)"
    end
    # Applied once per machine. A fresh install's Noctalia has already written its
    # defaults by now; yours replace them (kept as .pre-dotfiles.<time>). Later runs
    # never touch the file, so changes made in Noctalia's panel stay.
    set -l state $HOME/.local/state
    set -q XDG_STATE_HOME; and set state $XDG_STATE_HOME
    set -l applied $state/dotfiles/noctalia-settings-applied
    test -e $applied; and return 0
    set -l missing 1
    test -e $dest/settings.toml; and set missing 0
    if test $missing -eq 0; and not test -L $dest/settings.toml; and not cmp -s $pkg/settings.toml $dest/settings.toml
        run mv $dest/settings.toml $dest/settings.toml.pre-dotfiles.(date +%Y%m%d%H%M%S); or return 1
        set missing 1
    end
    if test $missing -eq 1
        run install -D -m 644 $pkg/settings.toml $dest/settings.toml; or return 1
        log_ok "Noctalia settings applied from the dotfiles (Noctalia owns them from now on)"
        # A running Noctalia picks them up now (theme, palette export), before it saves its old ones.
        if pgrep -xu (id -u) noctalia >/dev/null
            run noctalia msg config-reload; or log_warn "Noctalia did not reload; the next login applies them"
        end
    end
    run install -D -m 644 /dev/null $applied
end

function phase_stow
    log_info "Phase: stow symlinks"

    if not have stow
        log_error "stow not installed - run the packages phase first"
        return 1
    end

    contains desktop/noctalia $STOW_PACKAGES; and noctalia_own_state

    # Select the categorized package parent; keep the home target explicit.
    for entry in $STOW_PACKAGES
        set -l dir $REPO_ROOT/config/(path dirname $entry)
        set -l pkg (path basename $entry)
        if not test -d $dir/$pkg
            log_warn "no such stow package: $pkg"
            continue
        end

        # Real files (often from /etc/skel or an app's first run) block stow.
        # Back each one up instead of failing or clobbering it.
        for rel in (stow_conflicts $dir $HOME $pkg)
            set -l backup $HOME/$rel.pre-stow.(date +%Y%m%d%H%M%S)
            log_warn "$HOME/$rel is in the way - backing up to $backup"
            run mv $HOME/$rel $backup
        end

        # --no-folding: link files, not whole dirs, so runtime state
        # (herdr sessions/logs, fish_variables churn) never lands in the repo.
        if run stow --no-folding $STOW_IGNORE_ARGS --restow --target=$HOME --dir=$dir $pkg
            log_ok "stowed $pkg"
        else
            log_error "stow failed for $pkg"
        end
    end

    test $PROFILE = wsl; and log_skip "not stowed in WSL: wezterm hypr noctalia uwsm gtk qt6ct swash mangohud wallpapers bruno hardware-hubs keymap-sheet screen-themes"
    return 0
end
