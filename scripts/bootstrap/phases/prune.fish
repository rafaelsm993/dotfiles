function phase_prune
    test $PROFILE = desktop; or return 0
    set -l wanted
    if set -q DOTFILES_REMOVE_LIST
        # --sync: packages another device dropped, after two explicit choices.
        log_info 'Phase: remove packages dropped on another device'
        set wanted (read_list $DOTFILES_REMOVE_LIST)
    else
        log_info 'Phase: remove unused desktop apps'
        set wanted (selected_read_list $REPO_ROOT/scripts/remove-desktop.txt)
    end
    set -l remove
    for package in $wanted
        pkg_installed $package; and set -a remove $package
    end
    if test (count $remove) -eq 0
        log_skip 'unused desktop apps already absent'
        return 0
    end
    # Never retire the old screenshot app until its replacement is installed.
    if contains flameshot $remove; and test $DOTFILES_DRY_RUN -eq 0
        for executable in swash grim slurp wl-copy
            if not have $executable
                log_error "Flameshot retained: screenshot replacement missing $executable"
                return 1
            end
        end
        if not test -x $HOME/.local/bin/dotfiles-screenshot
            log_error 'Flameshot retained: stow the screenshot launcher first'
            return 1
        end
    end
    # A fresh distro dependency must stop removal, never remove its parent.
    set -l preview (pacman -Rp --print-format '%n' $remove)
    if test $status -ne 0
        log_error 'dependency preflight failed; no packages removed'
        return 1
    end
    if test "$(printf '%s\n' $preview | sort)" != "$(printf '%s\n' $remove | sort)"
        log_error 'removal preview differs from allowlist; no packages removed'
        return 1
    end
    run sudo pacman -R --noconfirm $remove
end
