# Native Windows steps for the windows profile: fish inside MSYS2 drives Windows .exe tools.

function phase_winget
    log_info "Phase: Windows tools (winget)"
    set -l failures 0
    for id in (selected_read_list $REPO_ROOT/scripts/winget-dev.txt)
        if test $DOTFILES_DRY_RUN -eq 0; and winget.exe list --id $id --exact --disable-interactivity >/dev/null 2>&1
            log_skip "$id already installed"
            continue
        end
        run winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity (_winget_override $id)
        and continue
        # Non-zero can still mean installed: "reboot to finish" (VS Build Tools' 3010). Ask winget.
        if winget.exe list --id $id --exact --disable-interactivity >/dev/null 2>&1
            log_warn "$id installed; reboot Windows before using it"
        else
            log_error "winget could not install $id"
            set failures (math $failures + 1)
        end
    end
    # Later steps (verify) run in this same fish: give it the PATH winget just wrote.
    _windows_refresh_path
    test $failures -eq 0
end

# Appends the Windows Machine+User PATH entries this shell doesn't have yet. MSYS2 copies PATH only
# at start (MSYS2_PATH_TYPE=inherit), so tools installed by winget a moment ago are otherwise missing.
function _windows_refresh_path
    type -q powershell.exe; and type -q cygpath; or return 0
    set -l win (powershell.exe -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')" | string trim)
    for dir in (string split ';' -- "$win")
        test -n "$dir"; or continue
        set -l posix (cygpath -u -- $dir 2>/dev/null); or continue
        contains -- $posix $PATH; or set -gx PATH $PATH $posix
    end
end

# Installer options for the few packages whose defaults don't fit (passed to winget as --override).
function _winget_override --argument-names id
    switch $id
        case Microsoft.VisualStudio.2022.BuildTools
            # The MSVC C++ compiler and Windows SDK that Rust's msvc toolchain (and Tauri) link with.
            echo --override
            echo '--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'
    end
end

# The command each winget package puts on PATH (nothing for MSYS2: fish itself proves it).
function _winget_command --argument-names id
    switch $id
        case Git.Git; echo git
        case GitHub.cli; echo gh
        case JanDeDobbeleer.OhMyPosh; echo oh-my-posh
        case Neovim.Neovim; echo nvim
        case zig.zig; echo zig
        case sxyazi.yazi; echo yazi
        case JesseDuffield.lazygit; echo lazygit
        case sharkdp.fd; echo fd
        case BurntSushi.ripgrep.MSVC; echo rg
        case junegunn.fzf; echo fzf
        case jqlang.jq; echo jq
        case Fastfetch-cli.Fastfetch; echo fastfetch
        case Herdr.Herdr; echo herdr
        case jdx.mise; echo mise
        case Python.Python.3.13; echo py
        case Rustlang.Rustup; echo rustup
    end
end

# Windows env paths (C:\\...) as MSYS2 paths. The Linux test host has no cygpath: keep the value.
# C:/Users/... (forward slashes): readable by MSYS2 tools and native Windows programs alike.
function _winpath_m --argument-names p
    if type -q cygpath
        cygpath -m $p
    else
        echo $p
    end
end

function _winpath_u --argument-names p
    if type -q cygpath
        cygpath -u $p
    else
        echo $p
    end
end

# One "source<TAB>target" line per row of scripts/links-windows.txt.
function _windows_link_rows
    for row in (read_list $REPO_ROOT/scripts/links-windows.txt)
        set -l parts (string split -m1 '|' -- $row | string trim)
        set -l var (string match -rg '^%([A-Z]+)%' -- $parts[2])
        if test -z "$var"; or not set -q $var
            log_error "links-windows.txt: no environment variable in '$parts[2]'"
            return 1
        end
        set -l base (_winpath_u $$var)
        printf '%s\t%s\n' $REPO_ROOT/$parts[1] (string replace -r -- '^%[A-Z]+%' $base $parts[2])
    end
end

function windows_links_ok
    set -l rows (_windows_link_rows); or return 1
    for row in $rows
        set -l pair (string split \t -- $row)
        test -L $pair[2]; and test (readlink $pair[2]) = $pair[1]; or return 1
    end
end

# MSYS=winsymlinks:nativestrict makes ln -s create real NTFS symlinks (an error, never a copy).
function windows_links
    set -l rows (_windows_link_rows); or return 1
    for row in $rows
        set -l pair (string split \t -- $row)
        if test -L $pair[2]; and test (readlink $pair[2]) = $pair[1]
            log_skip "$pair[2] already linked"
            continue
        end
        if test -e $pair[2]; and not test -L $pair[2]
            run mv $pair[2] $pair[2].pre-dotfiles; or return 1
        end
        run mkdir -p (path dirname $pair[2]); or return 1
        run ln -sfn $pair[1] $pair[2]; or return 1
    end
end

function phase_links
    log_info "Phase: dotfiles links (Windows)"
    # Symlinks need Developer Mode for a normal user; the script asks for elevation only when it is off.
    run powershell.exe -NoProfile -ExecutionPolicy Bypass -File (_winpath_w $REPO_ROOT/windows/developer-mode.ps1); or return 1
    # herdr runs the Linux config's bare "fish"/"dotfiles-herdr-work" through PATH (windows/user-path.ps1).
    run powershell.exe -NoProfile -ExecutionPolicy Bypass -File (_winpath_w $REPO_ROOT/windows/user-path.ps1); or return 1
    _windows_refresh_path
    windows_links; or return 1
    # Default profile "Fish (dotfiles)" and Ctrl+V left to nvim/herdr (windows/wt-settings.py).
    run /usr/bin/python3 -B $REPO_ROOT/windows/wt-settings.py (_winpath_u $LOCALAPPDATA)/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json
end

function _winpath_w --argument-names p
    if type -q cygpath
        cygpath -w $p
    else
        echo $p
    end
end

# Windows OpenSSH refuses a private key that other accounts can read, and MSYS2's chmod doesn't change
# NTFS ACLs: give the key to you alone. No-op on Linux profiles.
function _windows_key_acl --argument-names key
    test "$PROFILE" = windows; or return 0
    run icacls.exe (_winpath_w $key) /inheritance:r /grant:r (whoami):F
end
