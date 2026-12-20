function phase_omp
    log_info "Phase: oh-my-posh"

    if have oh-my-posh; and test $DOTFILES_FORCE -eq 0
        log_skip "already installed ("(oh-my-posh version 2>/dev/null)")"
        return 0
    end

    run mkdir -p $HOME/.local/bin
    run bash -c 'curl -fsSL https://ohmyposh.dev/install.sh | bash -s -- -d "$HOME/.local/bin"'
end

function phase_herdr
    log_info "Phase: herdr (terminal multiplexer)"

    if have herdr; and test $DOTFILES_FORCE -eq 0
        log_skip "already installed ("(herdr --version 2>/dev/null)")"
    else
        run mkdir -p $HOME/.local/bin
        run sh -c 'curl -fsSL https://herdr.dev/install.sh | sh'
    end

    if test $DOTFILES_DRY_RUN -eq 0; and not have herdr
        fish_add_path -g $HOME/.local/bin
    end

    # Agent integrations: only for agents whose config dir exists.
    for pair in claude:.claude copilot:.copilot codex:.codex
        set -l agent (string split ':' $pair)[1]
        set -l dir (string split ':' $pair)[2]
        if test -d $HOME/$dir
            run herdr integration install $agent
        else
            log_skip "herdr integration $agent (no ~/$dir)"
        end
    end

    if have npx
        run npx -y skills add herdrdev/herdr --skill herdr -g -a claude-code github-copilot -y
    else
        log_warn "npx missing - skipped herdr agent skill (run the mise phase first)"
    end
end

function phase_shell
    log_info "Phase: default shell"

    set -l fishpath (command -v fish)
    if test -z "$fishpath"
        log_error "fish not found"
        return 1
    end

    # On Arch /usr/sbin is a symlink to bin, so `command -v` and the passwd
    # entry can name the same binary by different paths. Compare resolved
    # paths, otherwise this phase would chsh on every single run.
    set -l current (string split ':' (getent passwd (whoami)))[7]
    if test -n "$current"; and test (realpath $current 2>/dev/null) = (realpath $fishpath)
        log_skip "login shell already $current"
        return 0
    end

    # chsh validates against /etc/shells using the literal path.
    if not grep -qx -- $fishpath /etc/shells
        run bash -c "echo $fishpath | sudo tee -a /etc/shells >/dev/null"
    end
    run chsh -s $fishpath
    log_warn "shell change takes effect on next login"
end

function phase_git
    log_info "Phase: git config"

    run git config --global init.defaultBranch main
    run git config --global core.autocrlf input

    set -l name (git config --global user.name)
    set -l email (git config --global user.email)

    if test -n "$name"
        log_ok "user.name = $name"
    else
        log_warn "git user.name unset - set it with: git config --global user.name 'Your Name'"
    end

    if test -n "$email"
        log_ok "user.email = $email"
    else
        log_warn "git user.email unset - set it with: git config --global user.email you@example.com"
    end
end
