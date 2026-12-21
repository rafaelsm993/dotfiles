function phase_packages
    log_info "Phase: system packages"

    set -l pkgs (selected_profile_list $REPO_ROOT/scripts packages $PROFILE)
    if test (count $pkgs) -eq 0
        log_error "no packages read from scripts/packages.txt + packages-$PROFILE.txt"
        return 1
    end
    log_ok (count $pkgs)" packages declared"

    set -l missing
    for p in $pkgs
        if not pkg_installed $p
            set -a missing $p
        end
    end

    if test (count $missing) -eq 0
        log_skip "all packages already installed"
        return 0
    end

    log_info "installing "(count $missing)" missing: $missing"
    run sudo pacman -Syu --needed --noconfirm $missing
end

function phase_aur
    log_info "Phase: AUR packages"

    set -l pkgs (selected_profile_list $REPO_ROOT/scripts aur $PROFILE)
    if test (count $pkgs) -eq 0
        log_skip "no AUR packages declared"
        return 0
    end
    if not have yay
        log_error "yay not installed - it is in packages-desktop.txt, run the packages phase first"
        return 1
    end

    set -l missing
    for p in $pkgs
        pacman -Qq $p >/dev/null 2>&1; or set -a missing $p
    end
    if test (count $missing) -eq 0
        log_skip "all AUR packages installed"
        return 0
    end

    log_info "building from AUR: $missing"
    # --sudoloop: android-studio is a long download; keep sudo alive meanwhile.
    run yay -S --needed --noconfirm --sudoloop --answerdiff None --answerclean None $missing
end
