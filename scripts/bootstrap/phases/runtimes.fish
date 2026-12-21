function phase_mise
    if set -q SELECTION_ACTIVE
        selected_phase mise; or return 0
    end
    log_info "Phase: mise runtimes"

    if not have mise
        log_error "mise not installed - run the packages phase first"
        return 1
    end

    if not test -f $HOME/.config/mise/config.toml
        if test $DOTFILES_DRY_RUN -eq 1; and test -f $REPO_ROOT/config/shell/mise/.config/mise/config.toml
            log_info "~/.config/mise/config.toml arrives with the stow phase"
        else
            log_error "no ~/.config/mise/config.toml - run the stow phase first"
            return 1
        end
    end

    # node first: the npm: backend tools (sf, claude, copilot) install with it.
    run mise install node
    run mise install
    # Later phases run in this same process, before a login shell activates
    # mise. Shims honour per-directory configs (node 22 in the SF projects).
    if test $DOTFILES_DRY_RUN -eq 0
        set -gx PATH $HOME/.local/share/mise/shims $PATH
        mise reshim
        mise ls
    end
end

function phase_npm
    if set -q SELECTION_ACTIVE
        selected_phase npm; or return 0
    end
    log_info "Phase: global npm packages"

    # node/npm come from mise; pick them up even if this shell predates it.
    if not have npm
        if have mise
            log_info "npm not on PATH yet - activating mise for this run"
            set -l nodebin (mise where node 2>/dev/null)/bin
            if test -d $nodebin
                set -gx PATH $nodebin $PATH
            end
        end
    end

    if not have npm
        log_error "npm not found - run the mise phase first (node provides npm)"
        return 1
    end

    set -l pkgs (selected_read_list $REPO_ROOT/scripts/npm-globals.txt)
    set -l installed (npm ls -g --depth=0 --parseable 2>/dev/null \
        | string replace -rf '.*/node_modules/' '')

    set -l missing
    for p in $pkgs
        if not contains $p $installed
            set -a missing $p
        end
    end

    if test (count $missing) -eq 0
        log_skip "all npm globals present"
        return 0
    end

    log_info "installing: $missing"
    run npm install -g $missing
end

function phase_rust
    if set -q SELECTION_ACTIVE
        selected_phase rust; or return 0
    end
    log_info "Phase: Rust toolchain"

    if not have rustup
        log_error "rustup not installed - run the packages phase first"
        return 1
    end
    if rustup toolchain list 2>/dev/null | string match -q 'stable-*'
        log_skip "stable toolchain present ("(rustc --version 2>/dev/null)")"
        return 0
    end
    run rustup default stable
end
