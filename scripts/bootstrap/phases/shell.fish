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
    else if test "$PROFILE" = windows
        log_error "herdr missing: install Herdr.Herdr with winget (scripts/winget-dev.txt)"
        return 1
    else
        run mkdir -p $HOME/.local/bin
        run sh -c 'curl -fsSL https://herdr.dev/install.sh | sh'
    end

    if test $DOTFILES_DRY_RUN -eq 0; and not have herdr; and test "$PROFILE" != windows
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

    # New worktrees get their untracked tooling (apps/herdr-worktree-setup/rules.toml); the plugin also keeps
    # the Spaces sidebar branch current. Windows stores a Windows path as plugin_root, so match the id there.
    set -l plugin $REPO_ROOT/apps/herdr-worktree-setup
    set -l linked "*\"plugin_root\":\"$plugin\"*"
    test "$PROFILE" = windows; and set linked '*"plugin_id":"dotfiles.worktree-setup"*'
    if test $DOTFILES_DRY_RUN -eq 0; and herdr plugin list --json 2>/dev/null | string match -q -- $linked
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

    if test -z "$name"; and ask_text git_name "   your name for git commits: "; and test -n "$DOTFILES_REPLY"
        set name $DOTFILES_REPLY
        run git config --global user.name $name
    end
    if test -z "$email"; and ask_text git_email "   your email for git commits: "; and test -n "$DOTFILES_REPLY"
        set email $DOTFILES_REPLY
        run git config --global user.email $email
    end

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
    else if set -q DOTFILES_SSH_KEY
        github_ssh_import $DOTFILES_SSH_KEY $key $backup; or return 1
    else
        set -l how (ask_choice github_key "GitHub key: git talks to GitHub with an SSH key (no tokens, no passwords). This machine has none yet." \
            import="Use a key I already have (any file name, e.g. on a USB stick)" \
            create="Create a new key and add it to GitHub" \
            skip="Skip for now")
        if test $status -eq 130
            log_warn "closed: no GitHub key yet; ./bootstrap.sh --resume asks again"
            return 130
        end
        set -l got 0
        switch "$how"
            case import
                ask_text github_key_path "   path to your private key: "
                set -l source (string replace -r '^~' -- $HOME "$DOTFILES_REPLY")
                if test -n "$source"
                    github_ssh_import $source $key $backup; or return 1
                    set got 1
                end
            case create
                github_ssh_create $key $backup; or return 1
                set got 1
        end
        if test $got -eq 0
            log_warn "no GitHub SSH key: re-run --only git to import or create one, or put $name and $name.pub in <FILES>/Backups/ssh (docs/FRESH-INSTALL-DESKTOP.md, 'GitHub key')"
        end
    end
    if test -f $key; or test $DOTFILES_DRY_RUN -eq 1
        _windows_key_acl $key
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
    if test "$PROFILE" = windows
        # Windows' own agent: a service whose unlocked keys survive reboots (passphrase once).
        run powershell.exe -NoProfile -ExecutionPolicy Bypass -File (_winpath_w $REPO_ROOT/windows/ssh-agent.ps1); or return 1
        # Git for Windows ships its own ssh, which can't see that agent.
        run git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe
    else
        # An agent to unlock a passphrase key into (WSL runs systemd too); the login keyring is desktop-only.
        run systemctl --user enable --now ssh-agent.socket
    end
    github_ssh_agent
    test $PROFILE = desktop; and github_ssh_keyring $key
    github_ssh_check $key
    return 0
end

# A new ed25519 key: ssh-keygen asks for a passphrase (recommended). Then you add
# the public half on GitHub; a copy goes to <FILES>/Backups/ssh for the next machines.
function github_ssh_create --argument-names key backup
    set -l email (git config --global user.email)
    if test -z "$email"
        ask_text git_email "   your email (labels the key; also your git email): "
        set email $DOTFILES_REPLY
        test -n "$email"; and run git config --global user.email $email
    end
    set -l label $email
    test -n "$label"; or set label (whoami)@(uname -n)
    run mkdir -p -m 700 $HOME/.ssh; or return 1
    log_info "Creating your GitHub key. Pick a passphrase: it is asked once here, then kept in your login keyring."
    run ssh-keygen -t ed25519 -C $label -f $key; or return 1
    log_info "Add it on GitHub: https://github.com/settings/ssh/new  (Key type: Authentication Key, paste the line below)"
    if test $DOTFILES_DRY_RUN -eq 0
        echo
        cat $key.pub
        echo
        if have wl-copy; and set -q WAYLAND_DISPLAY
            wl-copy <$key.pub; and log_ok "copied to the clipboard"
        end
        if have xdg-open; and begin; set -q WAYLAND_DISPLAY; or set -q DISPLAY; end
            xdg-open https://github.com/settings/ssh/new >/dev/null 2>&1 &
            disown
        end
        if have clip.exe
            clip.exe <$key.pub; and log_ok "copied to the clipboard"
            powershell.exe -NoProfile -Command Start-Process https://github.com/settings/ssh/new
        end
        ask_text github_added "   Press Enter after you saved it on GitHub "
    end
    github_ssh_backup $key $backup
end

function github_ssh_backup --argument-names key backup
    test -n "$backup"; or return 0
    run install -d -m 700 $backup; or return 1
    run install -m 600 $key $backup/id_ed25519_github; or return 1
    run install -m 644 $key.pub $backup/id_ed25519_github.pub; or return 1
    log_ok "copy saved in $backup: the next machines restore it automatically"
end

# This run (before the next login) must reach the user agent. A terminal started
# earlier, or a multiplexer (herdr), can hand down a socket that no longer exists.
function github_ssh_agent
    test "$PROFILE" = windows; and begin; set -e SSH_AUTH_SOCK; return 0; end   # named pipe, no socket
    test $DOTFILES_DRY_RUN -eq 1; and return 0
    test -S "$SSH_AUTH_SOCK"; and return 0
    if test -S $XDG_RUNTIME_DIR/ssh-agent.socket
        set -gx SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket
    end
end

# Proves GitHub accepts the key (ssh -T greets you by name). Interactive runs can retry.
function github_ssh_check --argument-names key
    if test $DOTFILES_DRY_RUN -eq 1
        log_info "would check the key with: ssh -T git@github.com"
        return 0
    end
    test -f $key; or return 0
    while true
        set -l said (ssh -T -o BatchMode=yes -o ConnectTimeout=15 git@github.com 2>&1)
        set -l user (string match -rg 'Hi ([A-Za-z0-9-]+)!' -- $said)
        # BatchMode never asks a passphrase: unlock the key into the agent, then ask GitHub again.
        if test -z "$user"; and string match -q -- '*Permission denied*' $said
            if not ssh-add -l 2>/dev/null | string match -q -- "*"(ssh-keygen -lf $key.pub 2>/dev/null | string split ' ')[2]"*"
                log_info "Unlocking the GitHub key for this session (type its passphrase)"
                ssh-add $key
                set said (ssh -T -o BatchMode=yes -o ConnectTimeout=15 git@github.com 2>&1)
                set user (string match -rg 'Hi ([A-Za-z0-9-]+)!' -- $said)
            end
        end
        if test -n "$user"
            log_ok "GitHub accepts your key: you are $user"
            return 0
        end
        set -l next (ask_choice github_check "GitHub does not accept the key yet. Add $key.pub at https://github.com/settings/ssh/new (or check the network), then check again." \
            retry="Check again" continue="Continue without it")
        test "$next" = retry; or break
    end
    log_warn "GitHub did not accept $key: add $key.pub at https://github.com/settings/ssh/new, then: ssh -T git@github.com"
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
    github_ssh_backup $key $backup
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
