function phase_verify
    log_info "Phase: verification"
    set -l failures 0

    set -l cmds fish git gh nvim stow mise node npm sf oh-my-posh fastfetch rg fd yazi lazygit herdr jq
    if test $PROFILE = windows
        # Only what the windows profile installs: fish/jq from MSYS2, then each selected winget tool.
        _windows_refresh_path
        set cmds fish
        for id in (selected_read_list $REPO_ROOT/scripts/winget-dev.txt)
            set -a cmds (_winget_command $id)
        end
        contains mise $cmds; and set -a cmds node npm sf   # mise's tools (config/shell/mise)
    end
    test $PROFILE = desktop
    and set -a cmds wezterm python3 Hyprland noctalia cargo rustc flatpak docker virt-manager swash grim slurp wl-copy vivaldi-stable mangohud
    if set -q SELECTION_ACTIVE; and test $PROFILE != windows
        set cmds
        # Command names differ from package names. Config owners cover the
        # non-pacman installers; mise is deliberately still one all-tools bundle.
        for pair in fish=package:pacman:fish git=package:pacman:git gh=package:pacman:github-cli \
                nvim=package:pacman:neovim stow=package:pacman:stow mise=package:pacman:mise \
                node=config:shell/mise npm=config:shell/mise sf=config:shell/mise \
                oh-my-posh=config:shell/fish fastfetch=package:pacman:fastfetch \
                rg=package:pacman:ripgrep fd=package:pacman:fd yazi=package:pacman:yazi \
                lazygit=package:pacman:lazygit herdr=config:terminal/herdr jq=package:pacman:jq \
                wezterm=package:pacman:wezterm python3=package:pacman:python \
                Hyprland=package:pacman:hyprland noctalia=package:pacman:noctalia \
                cargo=package:pacman:rustup rustc=package:pacman:rustup \
                flatpak=package:pacman:flatpak docker=package:pacman:docker \
                virt-manager=package:pacman:virt-manager swash=package:pacman:swash \
                grim=package:pacman:grim slurp=package:pacman:slurp wl-copy=package:pacman:wl-clipboard \
                vivaldi-stable=package:pacman:vivaldi mangohud=package:pacman:mangohud
            set -l owner (string split -m1 = -- $pair)
            selected_item $owner[2]; and set -a cmds $owner[1]
        end
    end
    for c in $cmds
        if have $c
            log_ok "$c -> "(command -v $c)
        else
            log_error "$c NOT FOUND"
            set failures (math $failures + 1)
        end
    end

    # --no-folding: ~/.config/<pkg> is a real dir of file links. "Fully stowed"
    # = nothing left to LINK and no app has replaced a link with a real file.
    for entry in $STOW_PACKAGES
        set -l dir $REPO_ROOT/config/(path dirname $entry)
        set -l l (path basename $entry)
        if not test -d $dir/$l
            log_error "stow package $l missing from the repo"
            set failures (math $failures + 1)
            continue
        end
        set -l pending (stow -n -v --no-folding $STOW_IGNORE_ARGS --target=$HOME --dir=$dir $l 2>&1 | string match -r '^LINK: .*')
        set -l blocked (stow_conflicts $dir $HOME $l)
        if test (count $pending) -eq 0; and test (count $blocked) -eq 0
            log_ok "$l fully stowed"
        else
            log_error "$l: "(count $pending)" unlinked, "(count $blocked)" replaced by real files ($blocked) - run: ./bootstrap.fish --only stow"
            set failures (math $failures + 1)
        end
    end

    if test $PROFILE = windows
        if windows_links_ok
            log_ok "config links point into $REPO_ROOT"
        else
            log_error "config links missing or replaced - run: ./bootstrap.sh --only links"
            set failures (math $failures + 1)
        end
    end

    if contains -- herdr $cmds; and have herdr
        if herdr config check >/dev/null 2>&1
            log_ok "herdr config check passed"
        else
            log_error "herdr config check failed - run: herdr config check"
            set failures (math $failures + 1)
        end
    end

    if test $PROFILE = wsl
        # WSL has no D-Bus secret service: the Salesforce CLI must use its
        # file-based keychain. On the desktop the real keychain is used and
        # forcing the file one causes AuthDecryptError.
        if selected_item config:shell/fish; and contains -- sf $cmds
            if grep -q SF_USE_GENERIC_UNIX_KEYCHAIN $HOME/.config/fish/config.fish 2>/dev/null
                log_ok "SF_USE_GENERIC_UNIX_KEYCHAIN present in fish config"
            else
                log_error "SF_USE_GENERIC_UNIX_KEYCHAIN missing - sf CLI will fail in WSL"
                set failures (math $failures + 1)
            end
        end
        if mount | grep -q 'on /mnt/c .*metadata'
            log_ok "/mnt/c mounted with metadata"
        else
            log_warn "/mnt/c lacks 'metadata' - check /etc/wsl.conf, then run 'wsl --shutdown'"
        end
    else if test $PROFILE = desktop; and selected_item config:desktop/gtk
        # Package: /usr/share/icons. Manual installs: ~/.local/share/icons or ~/.icons.
        set -l cursor (path filter -d {/usr/share/icons,$HOME/.local/share/icons,$HOME/.icons}/Bibata-Modern-Ice)
        if set -q cursor[1]
            log_ok "Bibata cursor installed: $cursor[1]"
        else
            log_error "Bibata-Modern-Ice cursor missing"
            set failures (math $failures + 1)
        end
    end

    echo
    if test $failures -eq 0
        log_ok "all checks passed"
        return 0
    else
        log_error "$failures check(s) failed"
        return 1
    end
end
