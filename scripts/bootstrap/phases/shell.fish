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

    # New worktrees get their untracked tooling (apps/herdr-worktree-setup/rules.toml).
    set -l plugin $REPO_ROOT/apps/herdr-worktree-setup
    if test $DOTFILES_DRY_RUN -eq 0; and herdr plugin list --json 2>/dev/null | string match -q -- "*\"plugin_root\":\"$plugin\"*"
        log_skip "herdr worktree-setup plugin already linked"
    else
        run herdr plugin link $plugin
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
    github_ssh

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

# GitHub over SSH, no web login: the key comes from the FILES drive (encrypted with
# a passphrase), pushes to https remotes go over SSH, and the user ssh-agent asks
# for the passphrase once per login.
function github_ssh
    set -l name id_ed25519_github
    set -l key $HOME/.ssh/$name
    set -l backup
    set -l mnt (drive_mount)
    test -n "$mnt"; and set backup $mnt/Backups/ssh
    set -q DOTFILES_SSH_BACKUP; and set backup $DOTFILES_SSH_BACKUP

    if test -f $key
        log_skip "GitHub SSH key present: $key"
    else if test -n "$backup"; and test -f $backup/$name
        run install -D -m 600 $backup/$name $key; or return 1
        run install -m 644 $backup/$name.pub $key.pub; or return 1
        run chmod 700 $HOME/.ssh
        log_ok "GitHub SSH key restored from $backup"
    else
        set -l source
        set -q DOTFILES_SSH_KEY; and set source $DOTFILES_SSH_KEY
        if test -z "$source"; and test $DOTFILES_DRY_RUN -eq 0; and isatty stdin
            log_info "No GitHub SSH key yet. Already have one? Any file name works, e.g. on a USB stick."
            read -P "   path to your existing key (Enter to skip): " source
            set source (string replace -r '^~' -- $HOME $source)
        end
        if test -n "$source"
            github_ssh_import $source $key $backup; or return 1
        else
            log_warn "no GitHub SSH key: re-run --only git and give the path to your existing key, or put $name and $name.pub in <FILES>/Backups/ssh (docs/FRESH-INSTALL-DESKTOP.md, 'GitHub key')"
        end
    end

    set -l known $HOME/.ssh/known_hosts
    if test -f $known; and ssh-keygen -F github.com -f $known >/dev/null 2>&1
        log_skip "github.com host keys already known"
    else if test $DOTFILES_DRY_RUN -eq 1
        log_info "would add GitHub's published host keys to $known"
    else
        mkdir -p $HOME/.ssh; and chmod 700 $HOME/.ssh
        read_list $REPO_ROOT/scripts/github-known-hosts >>$known
        log_ok "added GitHub's published host keys to $known"
    end

    # Fetch public repos over https; push everything to GitHub over SSH.
    run git config --global url.git@github.com:.pushInsteadOf https://github.com/
    if test $PROFILE = desktop
        run systemctl --user enable --now ssh-agent.socket
        # This run (before the next login) must use the agent too.
        set -q SSH_AUTH_SOCK; or set -gx SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket
        github_ssh_keyring $key
    end
    return 0
end

# Remember the key passphrase in the login keyring (unlocked by
# pam_gnome_keyring at the SDDM login) and load it at every login, so git never
# asks again - not per command, not after a reboot.
# Install any existing private key as the GitHub key and keep a copy on the
# FILES drive (<FILES>/Backups/ssh), so later machines restore it without asking.
function github_ssh_import --argument-names source key backup
    if not test -f $source
        log_error "not a file: $source"
        return 1
    end
    if test $DOTFILES_DRY_RUN -eq 0; and not ssh-keygen -l -f $source >/dev/null 2>&1
        log_error "not an SSH private key: $source"
        return 1
    end
    run install -D -m 600 $source $key; or return 1
    if test -f $source.pub
        run install -m 644 $source.pub $key.pub; or return 1
    else if test $DOTFILES_DRY_RUN -eq 1
        log_info "would write $key.pub with ssh-keygen -y"
    else
        log_info "no $source.pub next to it: reading the public half (asks the key's passphrase)"
        if not ssh-keygen -y -f $key >$key.pub
            rm -f $key $key.pub
            log_error "could not read the key; nothing imported"
            return 1
        end
        chmod 644 $key.pub
    end
    run chmod 700 $HOME/.ssh
    log_ok "GitHub SSH key imported from $source"
    if test -n "$backup"
        run install -d -m 700 $backup; or return 1
        run install -m 600 $key $backup/id_ed25519_github; or return 1
        run install -m 644 $key.pub $backup/id_ed25519_github.pub; or return 1
        log_ok "copy saved in $backup: the next machines restore it automatically"
    end
end

function github_ssh_keyring --argument-names key
    run systemctl --user enable dotfiles-ssh-keys.service
    set -l tool $HOME/.local/bin/dotfiles-ssh-keys
    if test $DOTFILES_DRY_RUN -eq 1
        log_info "would ask once for the key passphrase: dotfiles-ssh-keys remember $key"
        return 0
    end
    if not test -f $key; or not test -x $tool
        return 0
    end
    if $tool status 2>/dev/null | string match -q -- (path basename $key)': remembered*'
        log_skip "GitHub key passphrase already in the login keyring"
    else if isatty stdin
        log_info "GitHub key: type its passphrase once; it is kept in your login keyring"
        $tool remember $key; or log_warn "passphrase not saved - retry later with: dotfiles-ssh-keys remember $key"
    else
        log_warn "no terminal to ask the GitHub key passphrase - run: dotfiles-ssh-keys remember $key"
    end
end
