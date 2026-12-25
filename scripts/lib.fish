# Shared helpers for dotfiles bootstrap scripts.
# Sourced by bootstrap.fish; not meant to be executed directly.

set -g DOTFILES_DRY_RUN 0
set -g DOTFILES_FORCE 0
set -q DOTFILES_RETRY_DELAY; or set -g DOTFILES_RETRY_DELAY 5

function log_info;  set_color cyan;   echo -n "==> ";  set_color normal; echo $argv; end
function log_ok;    set_color green;  echo -n "  ok "; set_color normal; echo $argv; end
function log_skip;  set_color yellow; echo -n "skip "; set_color normal; echo $argv; end
function log_warn;  set_color yellow; echo -n "warn "; set_color normal; echo $argv; end
function log_error; set_color red;    echo -n "FAIL "; set_color normal; echo $argv >&2; end

# Run a command, or just print it under --dry-run.
function run
    if test $DOTFILES_DRY_RUN -eq 1
        set_color brblack
        echo "  would run: $argv"
        set_color normal
        return 0
    end
    $argv
end

function have
    command -q $argv[1]
end

# Guided questions. DOTFILES_ANSWER_<id> answers one (tests, scripted runs);
# otherwise they need a terminal, and a --dry-run never waits on one.
#   set choice (ask_choice <id> "text" key=label key=label ...)   menu; status 1 = no terminal,
#                                                                  130 = closed with q/Esc: stop the step
#   ask_text <id> "prompt: "; and set value $DOTFILES_REPLY          one line of text
function ask_choice --argument-names id text
    set -l var DOTFILES_ANSWER_$id
    if set -q $var
        # "quit" stands for q/Esc in tests.
        test "$$var" = quit; and return 130
        echo $$var
        return 0
    end
    test $DOTFILES_DRY_RUN -eq 1; and return 1
    isatty stdin; or return 1
    /usr/bin/python3 -B $REPO_ROOT/scripts/bootstrap/menu.py $text $argv[3..-1]
end

function ask_text --argument-names id prompt
    set -g DOTFILES_REPLY
    set -l var DOTFILES_ANSWER_$id
    if set -q $var
        set -g DOTFILES_REPLY $$var
        return 0
    end
    test $DOTFILES_DRY_RUN -eq 1; and return 1
    isatty stdin; or return 1
    read -P $prompt -g DOTFILES_REPLY; or return 1
    set -g DOTFILES_REPLY (string trim -- $DOTFILES_REPLY)
end

# Read a data file: strip comments and blank lines, trim whitespace.
function read_list --argument-names path
    if not test -f $path
        return 1
    end
    for line in (cat $path)
        set -l trimmed (string trim -- $line)
        if test -z "$trimmed"; continue; end
        if string match -q '#*' -- $trimmed; continue; end
        echo $trimmed
    end
end

# True if a pacman package OR package group is fully installed.
# `pacman -Qq <group>` fails for groups (e.g. base-devel) even when every
# member is installed, so groups need the -Qg membership comparison.
function pkg_installed --argument-names pkg
    if pacman -Qq $pkg >/dev/null 2>&1
        return 0
    end

    # Is it a known group? Compare declared members against installed ones.
    set -l members (pacman -Sqg $pkg 2>/dev/null)
    if test (count $members) -eq 0
        return 1
    end
    for m in $members
        if not pacman -Qq $m >/dev/null 2>&1
            return 1
        end
    end
    return 0
end

# "wsl" when the kernel reports Microsoft, "desktop" otherwise.
# $argv[1] replaces /proc/version (tests pass a fixture file).
function detect_profile
    set -l version_file /proc/version
    set -q argv[1]; and set version_file $argv[1]
    if grep -qi microsoft $version_file 2>/dev/null
        echo wsl
    else if grep -qiE '^(MSYS|MINGW64|UCRT64|CYGWIN)_NT' $version_file 2>/dev/null
        # fish inside MSYS2 driving native Windows tools (docs/WINDOWS-NATIVE.md)
        echo windows
    else
        echo desktop
    end
end

# Entries of <dir>/<base>.txt (shared) followed by <dir>/<base>-<profile>.txt.
# Either file may be absent.
function profile_list --argument-names dir base profile
    read_list $dir/$base.txt
    read_list $dir/$base-$profile.txt
    return 0
end

# Paths (relative to $target) that would block `stow $pkg`: real files or
# foreign symlinks. Parsed from stow's dry-run conflict report.
# What stow never links: Python caches, and files an app rewrites at runtime
# (Noctalia's settings/state: seeded once by phase_stow, then the app's own).
# Same list as APP_OWNED in scripts/bootstrap/undo.py.
set -g STOW_IGNORE_ARGS --ignore='(^|/)__pycache__(/|$)' --ignore='\.py[co]$' \
    --ignore='^\.local/state/noctalia/(settings|state)\.toml$'

function stow_conflicts --argument-names dir target pkg
    set -l out (stow -n --no-folding $STOW_IGNORE_ARGS --target=$target --dir=$dir $pkg 2>&1)
    string match -rg 'over existing (?:non-directory |directory )?target (\S+)' -- $out
    string match -rg 'existing target is not owned by stow: (\S+)' -- $out
    return 0
end

# mise.local.toml body from "tool=version" words, e.g. node=22 java=temurin-17.
function mise_local_toml
    echo '[tools]'
    for pair in $argv
        set -l kv (string split -m1 '=' -- $pair)
        echo "$kv[1] = \"$kv[2]\""
    end
end

# stdin: GitHub "list releases" JSON (newest first). Prints the download URL
# of the first asset whose name ends with $suffix. Prereleases count, because
# RecompLauncher publishes nothing else.
function pick_asset --argument-names suffix
    jq -r --arg s $suffix '[.[].assets[] | select(.name | endswith($s)) | .browser_download_url][0] // empty'
end

# fstab line for the apps drive. nofail + a short timeout: boot must not hang
# when the drive is missing.
function apps_drive_fstab_line --argument-names spec mnt fstype opts
    echo "$spec $mnt $fstype $opts,nofail,x-systemd.device-timeout=5 0 0"
end


# Run a command up to N times with a short growing pause: for network steps
# (clones, npm ci) on a flaky connection. Returns the last exit status.
function retry --argument-names n
    set -l cmd $argv[2..]
    for i in (seq $n)
        $cmd; and return 0
        set -l st $status
        test $i -lt $n; or return $st
        set -l wait (math $i \* $DOTFILES_RETRY_DELAY)
        log_warn "attempt $i/$n failed: $cmd - retrying in "$wait"s"
        sleep $wait
    end
end

# Text of the first <tag>...</tag> in a libvirt domain XML file.
function domain_xml_field --argument-names file tag
    string match -r -g "<$tag"'[^>]*>([^<]+)</'"$tag>" <$file | head -1
end

# Selection helpers preserve legacy behavior when no resolved plan is active.
source (path dirname (status filename))/bootstrap/selection.fish
