# Native Windows steps for the windows profile: fish inside MSYS2 drives Windows .exe tools.

function phase_winget
    log_info "Phase: Windows tools (winget)"
    set -l failures 0
    for id in (selected_read_list $REPO_ROOT/scripts/winget-dev.txt)
        if test $DOTFILES_DRY_RUN -eq 0; and winget.exe list --id $id --exact --disable-interactivity >/dev/null 2>&1
            log_skip "$id already installed"
            continue
        end
        if not run winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
            log_error "winget could not install $id"
            set failures (math $failures + 1)
        end
    end
    test $failures -eq 0
end

# Windows env paths (C:\\...) as MSYS2 paths. The Linux test host has no cygpath: keep the value.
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
    windows_links
end

function _winpath_w --argument-names p
    if type -q cygpath
        cygpath -w $p
    else
        echo $p
    end
end
