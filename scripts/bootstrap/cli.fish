function usage
    echo "Usage: ./bootstrap.fish [options]"
    echo
    echo "  --profile NAME  wsl, desktop or windows (default: auto-detected, now: $PROFILE)"
    echo "  --dry-run       print actions without executing them"
    echo "  --force         redo steps that are normally skipped when present"
    echo "  --only PHASE    run only these phases (repeatable)"
    echo "  --skip PHASE    skip these phases (repeatable)"
    echo "  --with PHASE    also run an opt-in phase: $OPT_IN_PHASES (repeatable)"
    echo "  --screen-theme NAME  rei, anime-sea, moon-wreck or berserk (explicit preset override)"
    echo "  --help          show this message"
    echo
    for p in wsl desktop windows
        set -l saved $PROFILE
        set PROFILE $p
        set_profile_vars
        echo "Phases ($p): $PHASES"
        set PROFILE $saved
    end
end

function bootstrap_parse_args
    set -l i 1
    while test $i -le (count $argv)
        switch $argv[$i]
            case --dry-run
                set -g DOTFILES_DRY_RUN 1
            case --force
                set -g DOTFILES_FORCE 1
            case --only
                set i (math $i + 1)
                if test $i -gt (count $argv); log_error "--only needs a phase name"; return 2; end
                set -a ONLY_PHASES $argv[$i]
            case --skip
                set i (math $i + 1)
                if test $i -gt (count $argv); log_error "--skip needs a phase name"; return 2; end
                set -a SKIP_PHASES $argv[$i]
            case --profile
                set i (math $i + 1)
                if test $i -gt (count $argv); log_error "--profile needs wsl or desktop"; return 2; end
                set -g PROFILE $argv[$i]
            case --with
                set i (math $i + 1)
                if test $i -gt (count $argv); log_error "--with needs a phase name"; return 2; end
                set -a WITH_PHASES $argv[$i]
            case --screen-theme
                set i (math $i + 1)
                if test $i -gt (count $argv)
                    log_error '--screen-theme needs a preset'; return 2
                end
                if not contains -- $argv[$i] rei anime-sea moon-wreck berserk
                    log_error 'invalid screen preset'; return 2
                end
                set -g DOTFILES_SCREEN_THEME $argv[$i]
            case --selection
                set i (math $i + 1)
                if test $i -gt (count $argv)
                    log_error '--selection needs a JSON file'; return 2
                end
                set -g SELECTION_FILE $argv[$i]
            case --remove
                set i (math $i + 1)
                if test $i -gt (count $argv)
                    log_error '--remove needs a file of package names'; return 2
                end
                set -g DOTFILES_REMOVE_LIST $argv[$i]
            case --print-catalog-inputs
                set -g PRINT_CATALOG_INPUTS 1
            case --help -h
                usage
                set -g SHOW_HELP 1; return 0
            case '*'
                log_error "unknown option: $argv[$i]"
                usage
                return 2
        end
        set i (math $i + 1)
    end

    if not set_profile_vars
        log_error "unknown profile: $PROFILE (valid: wsl desktop windows)"
        return 2
    end

    for p in $ONLY_PHASES $SKIP_PHASES $WITH_PHASES
        if not contains $p $PHASES
            log_error "unknown phase for profile $PROFILE: $p"
            log_error "valid phases: $PHASES"
            return 2
        end
    end
    return 0
end

function is_opted_out --argument-names phase
    if set -q SELECTION_ACTIVE
        # The resolved selection supplies explicit consent for opt-in features.
        contains $phase $OPT_IN_PHASES; and not selected_phase $phase
        return $status
    end
    contains $phase $OPT_IN_PHASES; and not contains $phase $WITH_PHASES $ONLY_PHASES
end

function should_run --argument-names phase
    if functions -q selected_phase
        selected_phase $phase; or return 1
    end
    if contains $phase $SKIP_PHASES
        return 1
    end
    if is_opted_out $phase
        return 1
    end
    if test (count $ONLY_PHASES) -gt 0
        # --with adds to an --only list: "--only projects --with hermes" runs both.
        contains $phase $ONLY_PHASES $WITH_PHASES
        return $status
    end
    return 0
end

# ----------------------------------------------------------- preflight ----

function preflight
    log_info "Preflight checks"

    if test $PROFILE = windows
        if test (uname -o) = Msys
            log_ok "Windows (MSYS2) detected"
        else if test $DOTFILES_DRY_RUN -eq 1
            log_warn "Windows (MSYS2) expected, found "(uname -o)" - dry run only"
        else
            log_error "the windows profile runs inside MSYS2 (start it with windows/bootstrap.ps1)"
            return 1
        end
    else if not test -f /etc/arch-release
        log_error "This script targets Arch Linux."
        return 1
    else
        log_ok "Arch Linux detected"
    end

    if test (id -u) -eq 0
        log_error "Do not run as root. Run as your normal user; sudo is invoked per-step."
        return 1
    end
    log_ok "running as "(whoami)

    log_ok "profile: $PROFILE"
    if grep -qi microsoft /proc/version
        test $PROFILE = desktop; and log_warn "WSL kernel detected but --profile desktop was given"
    else
        test $PROFILE = wsl; and log_warn "not a WSL kernel - WSL-specific steps will be skipped"
    end

    if not test -f $REPO_ROOT/.stowrc
        log_error "cannot find .stowrc - is $REPO_ROOT the dotfiles repo root?"
        return 1
    end
    log_ok "repo root: $REPO_ROOT"

    if test $DOTFILES_DRY_RUN -eq 1
        log_warn "DRY RUN - no changes will be made"
    end
end

