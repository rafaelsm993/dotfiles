#!/usr/bin/env fish
#
# Bootstrap Arch Linux from these dotfiles: a WSL dev box or the CachyOS
# Hyprland desktop.
#
#   ./bootstrap.fish [--profile wsl|desktop] [--dry-run] [--force]
#                    [--only PHASE] [--skip PHASE] [--with PHASE]
#
# The profile is auto-detected (WSL kernel -> wsl, otherwise desktop).
# Every phase is idempotent: re-running is safe and mostly a no-op.
# Nothing here hardcodes a username - the current user is detected at runtime.

set -g REPO_ROOT (realpath (dirname (status filename)))
source $REPO_ROOT/scripts/lib.fish

set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Phases that run only when named with --with or --only.
set -g OPT_IN_PHASES projects hermes

# Order matters (both profiles):
#   stow before mise  (the mise config arrives via stow)
#   mise before npm   (node provides npm), before sfplugins (sf is a mise tool)
#   npm before herdr  (the herdr agent skill installs via npx)
#   packages before aur/flatpak/rust/services (yay, flatpak, rustup, libvirt)
#   appsdrive before flatpak/appimage (they install onto the drive)
function set_profile_vars
    switch $PROFILE
        case wsl
            # Not stowed in WSL: wezterm runs on the Windows host; hypr, noctalia,
            # uwsm, gtk, qt6ct, flameshot and mangohud are Wayland desktop only.
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr
            set -g PHASES packages wslconf stow mise npm sfplugins omp herdr shell git verify
        case desktop
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs
            set -g PHASES packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services desktop shell git projects hermes verify
        case '*'
            return 1
    end
end

function usage
    echo "Usage: ./bootstrap.fish [options]"
    echo
    echo "  --profile NAME  wsl or desktop (default: auto-detected, now: $PROFILE)"
    echo "  --dry-run       print actions without executing them"
    echo "  --force         redo steps that are normally skipped when present"
    echo "  --only PHASE    run only these phases (repeatable)"
    echo "  --skip PHASE    skip these phases (repeatable)"
    echo "  --with PHASE    also run an opt-in phase: $OPT_IN_PHASES (repeatable)"
    echo "  --help          show this message"
    echo
    for p in wsl desktop
        set -l saved $PROFILE
        set PROFILE $p
        set_profile_vars
        echo "Phases ($p): $PHASES"
        set PROFILE $saved
    end
end

# ---------------------------------------------------------------- args ----

set -l i 1
while test $i -le (count $argv)
    switch $argv[$i]
        case --dry-run
            set -g DOTFILES_DRY_RUN 1
        case --force
            set -g DOTFILES_FORCE 1
        case --only
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--only needs a phase name"; exit 2; end
            set -a ONLY_PHASES $argv[$i]
        case --skip
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--skip needs a phase name"; exit 2; end
            set -a SKIP_PHASES $argv[$i]
        case --profile
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--profile needs wsl or desktop"; exit 2; end
            set -g PROFILE $argv[$i]
        case --with
            set i (math $i + 1)
            if test $i -gt (count $argv); log_error "--with needs a phase name"; exit 2; end
            set -a WITH_PHASES $argv[$i]
        case --help -h
            usage
            exit 0
        case '*'
            log_error "unknown option: $argv[$i]"
            usage
            exit 2
    end
    set i (math $i + 1)
end

if not set_profile_vars
    log_error "unknown profile: $PROFILE (valid: wsl desktop)"
    exit 2
end

for p in $ONLY_PHASES $SKIP_PHASES $WITH_PHASES
    if not contains $p $PHASES
        log_error "unknown phase for profile $PROFILE: $p"
        log_error "valid phases: $PHASES"
        exit 2
    end
end

function is_opted_out --argument-names phase
    contains $phase $OPT_IN_PHASES; and not contains $phase $WITH_PHASES $ONLY_PHASES
end

function should_run --argument-names phase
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

    if not test -f /etc/arch-release
        log_error "This script targets Arch Linux."
        exit 1
    end
    log_ok "Arch Linux detected"

    if test (id -u) -eq 0
        log_error "Do not run as root. Run as your normal user; sudo is invoked per-step."
        exit 1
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
        exit 1
    end
    log_ok "repo root: $REPO_ROOT"

    if test $DOTFILES_DRY_RUN -eq 1
        log_warn "DRY RUN - no changes will be made"
    end
end

# -------------------------------------------------------------- phases ----

function phase_packages
    log_info "Phase: system packages"

    set -l pkgs (profile_list $REPO_ROOT/scripts packages $PROFILE)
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

function phase_wslconf
    log_info "Phase: /etc/wsl.conf"

    if not grep -qi microsoft /proc/version
        log_skip "not running under WSL"
        return 0
    end

    set -l template $REPO_ROOT/scripts/wsl.conf.template
    if not test -f $template
        log_error "missing $template"
        return 1
    end

    # Render the template for the current user (no hardcoded username).
    set -l rendered (mktemp)
    sed "s/__USER__/"(whoami)"/" $template >$rendered

    if test -f /etc/wsl.conf; and test $DOTFILES_FORCE -eq 0
        if diff -q /etc/wsl.conf $rendered >/dev/null 2>&1
            log_skip "/etc/wsl.conf already matches"
        else
            log_warn "/etc/wsl.conf exists and differs - leaving it alone (use --force to overwrite)"
            diff /etc/wsl.conf $rendered
        end
        rm -f $rendered
        return 0
    end

    run sudo install -m 0644 $rendered /etc/wsl.conf
    rm -f $rendered
    log_warn "wsl.conf changed - run 'wsl --shutdown' from Windows for it to take effect"
end

function phase_stow
    log_info "Phase: stow symlinks"

    if not have stow
        log_error "stow not installed - run the packages phase first"
        return 1
    end

    # .stowrc holds machine-specific absolute paths, so pass ours explicitly.
    for pkg in $STOW_PACKAGES
        if not test -d $REPO_ROOT/$pkg
            log_warn "no such stow package: $pkg"
            continue
        end

        # Real files (often from /etc/skel or an app's first run) block stow.
        # Back each one up instead of failing or clobbering it.
        for rel in (stow_conflicts $REPO_ROOT $HOME $pkg)
            set -l backup $HOME/$rel.pre-stow.(date +%Y%m%d%H%M%S)
            log_warn "$HOME/$rel is in the way - backing up to $backup"
            run mv $HOME/$rel $backup
        end

        # --no-folding: link files, not whole dirs, so runtime state
        # (herdr sessions/logs, fish_variables churn) never lands in the repo.
        if run stow --no-folding --restow --target=$HOME --dir=$REPO_ROOT $pkg
            log_ok "stowed $pkg"
        else
            log_error "stow failed for $pkg"
        end
    end

    test $PROFILE = wsl; and log_skip "not stowed in WSL: wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs"
    return 0
end

function phase_mise
    log_info "Phase: mise runtimes"

    if not have mise
        log_error "mise not installed - run the packages phase first"
        return 1
    end

    if not test -f $HOME/.config/mise/config.toml
        if test $DOTFILES_DRY_RUN -eq 1; and test -f $REPO_ROOT/mise/.config/mise/config.toml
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

    set -l pkgs (read_list $REPO_ROOT/scripts/npm-globals.txt)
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

# Opt-in (A12): install Hermes and restore the newest full backup from the
# FILES drive. The zip holds keys and logins - it is never copied into the repo.
function phase_hermes
    log_info "Phase: Hermes Agent"

    # The stowed fish_variables export HERMES_HOME=<root>/profiles/<name> to
    # pick the active profile. Install and import must target the ROOT, or
    # the backup lands nested inside the profile directory.
    set -lx HERMES_HOME $HOME/.hermes

    if have hermes
        log_skip "hermes already installed: "(hermes --version 2>/dev/null)[1]
    else
        run bash -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'
        fish_add_path -g $HOME/.local/bin
    end

    set -l mnt (drive_mount)
    set -l zips
    test -n "$mnt"; and set zips $mnt/Backups/hermes/hermes-backup-*.zip
    if test (count $zips) -eq 0
        log_warn "no hermes-backup-*.zip in <FILES drive>/Backups/hermes - fresh Hermes, run: hermes setup"
        return 0
    end
    # Names carry a sortable timestamp, so the last one is the newest.
    set -l zip (printf '%s\n' $zips | sort)[-1]
    if test -f $HOME/.hermes/.restored-from; and test "$(cat $HOME/.hermes/.restored-from)" = $zip
        log_skip "Hermes already restored from $zip"
        return 0
    end
    # Never overwrite a Hermes that already holds sessions (e.g. the machine
    # the backup came from) unless --force.
    set -l dbs (path filter -f $HOME/.hermes/state.db $HOME/.hermes/profiles/*/state.db)
    if set -q dbs[1]; and not test -f $HOME/.hermes/.restored-from; and test $DOTFILES_FORCE -eq 0
        log_warn "existing Hermes data ($dbs[1]) - not importing over it; use --force to overwrite"
        return 0
    end
    # -p default: once a restore wrote ~/.hermes/active_profile, plain `hermes`
    # re-homes into that profile even with HERMES_HOME at the root, and a
    # second import would nest the backup inside it.
    if run hermes -p default import --force $zip
        test $DOTFILES_DRY_RUN -eq 1; or echo $zip >$HOME/.hermes/.restored-from
        log_ok "Hermes restored from $zip"
    else
        log_error "hermes import failed for $zip"
        return 1
    end
end

function phase_verify
    log_info "Phase: verification"
    set -l failures 0

    set -l cmds fish git gh nvim stow mise node npm sf oh-my-posh fastfetch rg fd yazi lazygit herdr jq
    test $PROFILE = desktop
    and set -a cmds wezterm Hyprland noctalia cargo rustc flatpak docker virt-manager flameshot vivaldi-stable mangohud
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
    for l in $STOW_PACKAGES
        if not test -d $REPO_ROOT/$l
            log_error "stow package $l missing from the repo"
            set failures (math $failures + 1)
            continue
        end
        set -l pending (stow -n -v --no-folding --target=$HOME --dir=$REPO_ROOT $l 2>&1 | string match -r '^LINK: .*')
        set -l blocked (stow_conflicts $REPO_ROOT $HOME $l)
        if test (count $pending) -eq 0; and test (count $blocked) -eq 0
            log_ok "$l fully stowed"
        else
            log_error "$l: "(count $pending)" unlinked, "(count $blocked)" replaced by real files ($blocked) - run: ./bootstrap.fish --only stow"
            set failures (math $failures + 1)
        end
    end

    if have herdr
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
        if grep -q SF_USE_GENERIC_UNIX_KEYCHAIN $HOME/.config/fish/config.fish 2>/dev/null
            log_ok "SF_USE_GENERIC_UNIX_KEYCHAIN present in fish config"
        else
            log_error "SF_USE_GENERIC_UNIX_KEYCHAIN missing - sf CLI will fail in WSL"
            set failures (math $failures + 1)
        end
        if mount | grep -q 'on /mnt/c .*metadata'
            log_ok "/mnt/c mounted with metadata"
        else
            log_warn "/mnt/c lacks 'metadata' - check /etc/wsl.conf, then run 'wsl --shutdown'"
        end
    else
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

# One `sf plugins install`. Plugins with native modules (the modeler) build
# them with node-gyp, which downloads node headers into ~/.cache/node-gyp. A cut
# download leaves a version dir without common.gypi that node-gyp never
# refetches, so drop incomplete dirs before the next try.
function sf_plugin_install --argument-names plugin
    sf plugins install $plugin; and return 0
    for d in (path filter -d $HOME/.cache/node-gyp/*)
        test -f $d/include/node/common.gypi; or rm -rf $d
    end
    return 1
end

function phase_sfplugins
    log_info "Phase: Salesforce CLI plugins"

    if not have sf
        log_error "sf not found - run the mise phase first (@salesforce/cli is a mise npm: tool)"
        return 1
    end

    set -l wanted (read_list $REPO_ROOT/scripts/sf-plugins.txt)
    set -l allow $HOME/.config/sf/unsignedPluginAllowList.json
    set -l current '[]'
    test -f $allow; and set current (cat $allow | string collect)
    set -l merged (echo $current | jq -c --args '. + $ARGS.positional | unique' $wanted)
    if test "$merged" != "$(echo $current | jq -c 'unique')"
        run mkdir -p (dirname $allow)
        if test $DOTFILES_DRY_RUN -eq 0
            echo $merged >$allow
        end
        log_ok "allowlisted: $wanted"
    end

    set -l installed (sf plugins --json 2>/dev/null | jq -r '.[].name')
    set -l failures 0
    for p in $wanted
        if contains $p $installed
            log_skip "$p already installed"
        else if not run retry 3 sf_plugin_install $p
            log_error "sf plugin $p failed to install"
            set failures (math $failures + 1)
        end
    end
    test $failures -eq 0
end

function phase_aur
    log_info "Phase: AUR packages"

    set -l pkgs (profile_list $REPO_ROOT/scripts aur $PROFILE)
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

function phase_flatpak
    log_info "Phase: Flatpak apps"

    set -l apps (profile_list $REPO_ROOT/scripts flatpak $PROFILE)
    if test (count $apps) -eq 0
        log_skip "no Flatpak apps declared"
        return 0
    end
    if not have flatpak
        log_error "flatpak not installed - run the packages phase first"
        return 1
    end

    # The apps-drive installation is a system one (root writes it), so it
    # needs sudo; the per-user fallback does not.
    set -l target --user
    set -l pre
    if test -n "$(apps_root)"; and flatpak --installation=apps-drive remotes >/dev/null 2>&1
        set target --installation=apps-drive
        set pre sudo
    else
        log_warn "apps drive not ready - installing Flatpaks per user"
        run flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    end

    for app in $apps
        if flatpak info $target $app >/dev/null 2>&1
            log_skip "$app already installed ($target)"
        else
            run $pre flatpak install $target --noninteractive flathub $app
        end
    end
end

# Mount point from scripts/apps-drive.conf when that drive is mounted,
# nothing otherwise.
function drive_mount
    set -l f (string split '|' -- (read_list $REPO_ROOT/scripts/apps-drive.conf)[1])
    if set -q f[2]; and mountpoint -q $f[2]
        echo $f[2]
    end
end

# <mount>/<apps subdir> when the drive is mounted, nothing otherwise.
function apps_root
    set -l f (string split '|' -- (read_list $REPO_ROOT/scripts/apps-drive.conf)[1])
    set -l mnt (drive_mount)
    if test -n "$mnt"; and set -q f[5]
        echo $mnt/$f[5]
    end
end

function phase_appimage
    log_info "Phase: AppImages"

    set -l dest $HOME/.local/share/applications   # .desktop files: always in home
    set -l bin $dest                              # AppImages: on the drive when mounted
    set -l root (apps_root)
    test -n "$root"; and set bin $root/AppImages
    set -l failures 0
    for line in (profile_list $REPO_ROOT/scripts appimages $PROFILE)
        set -l f (string split '|' -- $line)
        set -l name $f[1]
        set -l repo $f[2]
        set -l suffix $f[3]
        # Optional 4th field: menu categories (default Game).
        set -l categories Game
        set -q f[4]; and test -n "$f[4]"; and set categories $f[4]

        # Saved as <Name>.AppImage, without the version: in-app updaters
        # (electron-updater: Bruno) then replace the file in place instead of
        # writing bruno_<new>.AppImage and deleting the one the menu points at.
        # The globs still match files from before this naming.
        set -l lname (string lower $name)
        set -l file $bin/$name.AppImage
        set -l present (path filter -f $file $bin/$name*$suffix $bin/$lname*$suffix)
        if set -q present[1]
            log_skip "$name already present: "(path basename $present)[-1]
            continue
        end
        if test $DOTFILES_DRY_RUN -eq 1
            log_info "would download the newest $repo asset *$suffix to $bin"
            continue
        end

        set -l url (curl -fsSL "https://api.github.com/repos/$repo/releases?per_page=5" | pick_asset $suffix)
        if test -z "$url"
            log_error "$name: no release asset ending in $suffix"
            set failures (math $failures + 1)
            continue
        end
        mkdir -p $bin $dest
        curl -fL -o $file $url; and chmod +x $file
        # TryExec: the menu hides the entry while the drive is unplugged.
        printf '%s\n' '[Desktop Entry]' "Name=$name" "TryExec=$file" "Exec=\"$file\" --no-sandbox %u" \
            Terminal=false Type=Application "Categories=$categories;" >$dest/$lname.desktop
        log_ok "$name -> $file"
    end
    test $failures -eq 0
end

function phase_rust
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

function phase_services
    log_info "Phase: system services and groups"

    # WebHID access for the two receivers, without a kernel driver or world-writable devices.
    for rule in 70-aula-f75-he.rules 70-rapoo-vt7.rules
        set -l src $REPO_ROOT/scripts/udev/$rule
        set -l dest /etc/udev/rules.d/$rule
        if test $DOTFILES_DRY_RUN -eq 0; and cmp -s -- $src $dest
            log_skip "$dest already installed"
        else
            run sudo install -Dm0644 -- $src $dest; or return 1
        end
    end
    run sudo udevadm control --reload-rules; or return 1

    # libvirt modular daemons (virt-manager on qemu:///system) + log daemon.
    set -l units virtlogd.socket
    for drv in qemu network nodedev storage interface secret
        set -a units virt{$drv}d.socket virt{$drv}d-ro.socket virt{$drv}d-admin.socket
    end
    set -l missing
    for u in $units
        systemctl is-enabled -q $u 2>/dev/null; or set -a missing $u
    end
    if test (count $missing) -gt 0
        run sudo systemctl enable --now $missing
    else
        log_skip "libvirt sockets enabled"
    end

    for g in libvirt docker
        if contains (whoami) (string split ',' (string split ':' (getent group $g))[4])
            log_skip "already in group $g"
        else
            run sudo usermod -aG $g (whoami)
            log_warn "added to $g - takes effect on next login"
        end
    end

    # NAT network for VMs.
    if not sudo -n true 2>/dev/null; and test $DOTFILES_DRY_RUN -eq 1
        log_info "would ensure libvirt network 'default' is defined, started and autostarted"
    else
        if not sudo virsh -c qemu:///system net-info default >/dev/null 2>&1
            run sudo virsh -c qemu:///system net-define /usr/share/libvirt/networks/default.xml
        end
        if not sudo virsh -c qemu:///system net-info default 2>/dev/null | string match -rq '^Active:\s+yes'
            # Fails when the host's own LAN is 192.168.122.0/24 (e.g. inside a
            # libvirt VM). Not fatal: edit the subnet with virsh net-edit default.
            run sudo virsh -c qemu:///system net-start default
            or log_warn "libvirt network 'default' did not start - subnet clash? see: virsh net-edit default"
        end
        run sudo virsh -c qemu:///system net-autostart default
        # ufw drops forwarded VM traffic by default (seen on this host 2026-11-28).
        if systemctl is-active -q ufw; and not sudo ufw status | string match -q '*virbr0*'
            run sudo ufw allow in on virbr0
            run sudo ufw route allow in on virbr0
            run sudo ufw route allow out on virbr0
        end
    end

    # VMs whose disks live on the FILES drive survive a reinstall. Re-register
    # the ones `tests/vm-snap.fish export` saved as <drive>/VMs/<name>.xml
    # (+ <name>_VARS.fd, the UEFI variables).
    set -l mnt (drive_mount)
    test -n "$mnt"; or return 0
    for xml in (path filter -f $mnt/VMs/*.xml)
        set -l name (domain_xml_field $xml name)
        if test $DOTFILES_DRY_RUN -eq 1; and not sudo -n true 2>/dev/null
            log_info "would define VM '$name' from $xml if missing"
            continue
        end
        if sudo virsh -c qemu:///system dominfo $name >/dev/null 2>&1
            log_skip "VM '$name' already defined"
            continue
        end
        set -l nvram (domain_xml_field $xml nvram)
        set -l vars (path change-extension '' $xml)_VARS.fd
        if test -n "$nvram"; and test -f $vars
            run sudo install -D -m 0600 $vars $nvram
        end
        run sudo virsh -c qemu:///system define $xml
    end
    return 0
end

function phase_desktop
    log_info "Phase: desktop settings"

    # Flameshot binds in hyprland.lua save here.
    run mkdir -p $HOME/Pictures/Screenshots
    have xdg-user-dirs-update; and run xdg-user-dirs-update

    # libadwaita/portal apps read gsettings, not gtk-3.0/settings.ini.
    if have gsettings
        for kv in gtk-theme=adw-gtk3-dark color-scheme=prefer-dark cursor-theme=Bibata-Modern-Ice cursor-size=24
            set -l k (string split -m1 '=' -- $kv)
            if test "$(gsettings get org.gnome.desktop.interface $k[1] 2>/dev/null | string trim -c "'")" = $k[2]
                log_skip "gsettings $k[1] = $k[2]"
            else
                run gsettings set org.gnome.desktop.interface $k[1] $k[2]
            end
        end
    end

    # XWayland/X11 fallback cursor.
    set -l idx $HOME/.icons/default/index.theme
    set -l want '[Icon Theme]' 'Name=Default' 'Comment=Default Cursor Theme' 'Inherits=Bibata-Modern-Ice'
    if test -f $idx; and test "$(string join '|' -- (cat $idx))" = (string join '|' -- $want)
        log_skip "default cursor index.theme"
    else
        run mkdir -p (dirname $idx)
        test $DOTFILES_DRY_RUN -eq 0; and printf '%s\n' $want >$idx
        log_ok "wrote $idx"
    end

    # WezTerm is the terminal everywhere (Dolphin "Open Terminal", KIO).
    if have kwriteconfig6
        if test "$(kreadconfig6 --file kdeglobals --group General --key TerminalApplication 2>/dev/null)" = wezterm
            log_skip "kdeglobals TerminalApplication = wezterm"
        else
            run kwriteconfig6 --file kdeglobals --group General --key TerminalApplication wezterm
        end
    end

    # Default apps. Not stowed: apps rewrite mimeapps.list in place.
    for line in (read_list $REPO_ROOT/scripts/mimeapps-desktop.txt)
        set -l f (string split '|' -- $line)
        for mime in (string split ' ' -- $f[2])
            if test "$(xdg-mime query default $mime 2>/dev/null)" = $f[1]
                log_skip "$mime -> $f[1]"
            else
                run xdg-mime default $f[1] $mime
            end
        end
    end
end

function phase_projects
    log_info "Phase: projects"

    if not have gh
        log_error "gh not installed - run the packages phase first"
        return 1
    end
    # `gh auth token` reads the stored login locally; `gh auth status` calls
    # the API and fails on a flaky connection even when logged in.
    if not gh auth token >/dev/null 2>&1
        log_error "not logged into GitHub - run: gh auth login && gh auth setup-git"
        return 1
    end

    # A4a: on the FILES drive when mounted (survives a reinstall), else home.
    set -l root $HOME/Projects
    set -l mnt (drive_mount)
    test -n "$mnt"; and set root $mnt/Projects
    run mkdir -p $root
    set -l failures 0
    for line in (read_list $REPO_ROOT/scripts/projects.txt)
        set -l f (string split '|' -- $line)
        set -l dir $root/$f[1]
        set -l repo $f[2]
        set -l tools (string split -n ' ' -- $f[3])
        set -l prep $f[4]

        if test $f[1] = (path basename $REPO_ROOT); and test (path resolve $REPO_ROOT) != (path resolve $dir)
            # Never a second copy of the repo that is running: its stow links point at it.
            log_skip "$f[1]: running from $REPO_ROOT"
            continue
        else if test -d $dir/.git
            log_skip "$f[1] already cloned"
        else if not run retry 3 gh repo clone $repo $dir
            log_error "$f[1]: clone of $repo failed"
            set failures (math $failures + 1)
            continue
        end

        # Extra branches checked out next to the clone (e.g. a branch that
        # holds a Bruno collection), so they exist whatever is checked out.
        if set -q f[5]
            for wt in (string split -n ' ' -- $f[5])
                set -l kv (string split -m1 = -- $wt)
                if test -e $root/$kv[1]
                    log_skip "worktree $kv[1] already present"
                else if not run retry 2 git -C $dir worktree add $root/$kv[1] $kv[2]
                    log_error "$f[1]: worktree $kv[1] ($kv[2]) failed"
                    set failures (math $failures + 1)
                end
            end
        end

        if test (count $tools) -gt 0
            if test $DOTFILES_DRY_RUN -eq 1
                log_info "would write $dir/mise.local.toml: $tools"
            else
                mise_local_toml $tools >$dir/mise.local.toml
                # Ignore it locally without touching the project's .gitignore.
                grep -qx mise.local.toml $dir/.git/info/exclude 2>/dev/null
                or echo mise.local.toml >>$dir/.git/info/exclude
                mise trust $dir/mise.local.toml
                mise -C $dir install
            end
        end

        # Prep runs once per clone (npm ci wipes node_modules); a marker in
        # .git records success, so a failed prep is retried on the next run.
        set -l marker $dir/.git/info/bootstrap-prepared
        if test -n "$prep"; and test -f $marker; and test $DOTFILES_FORCE -eq 0
            log_skip "$f[1]: already prepared (--force to redo)"
        else if test -n "$prep"
            # Whole command under mise, so every step sees the project's node/java.
            if run retry 2 env -C $dir mise exec -- bash -c $prep
                test $DOTFILES_DRY_RUN -eq 1; or touch $marker
                log_ok "$f[1]: $prep"
            else
                log_error "$f[1]: '$prep' failed"
                set failures (math $failures + 1)
            end
        end
    end
    test $failures -eq 0
end

function phase_appsdrive
    log_info "Phase: apps drive (Flatpak installation + AppImages)"

    set -l conf (read_list $REPO_ROOT/scripts/apps-drive.conf)[1]
    if test -z "$conf"
        log_skip "no scripts/apps-drive.conf"
        return 0
    end
    set -l f (string split '|' -- $conf)
    set -l spec $f[1]
    set -l mnt $f[2]
    set -l root $mnt/$f[5]

    # 1. Mount. Keep an existing setup: this host mounts it with
    #    /etc/systemd/system/mnt-FILES.mount; a fresh install gets an fstab line.
    set -l unit (systemd-escape -p --suffix=mount $mnt)
    if test -e /etc/systemd/system/$unit; or grep -qE "^[^#]\S*\s+$mnt\s" /etc/fstab
        log_skip "$mnt already configured ($unit or fstab)"
    else if not findfs $spec >/dev/null 2>&1
        log_warn "no partition matches $spec - Flatpaks and AppImages go to the home folder"
        return 0
    else
        set -l line (apps_drive_fstab_line $spec $mnt $f[3] $f[4])
        run sudo mkdir -p $mnt
        run sh -c "echo '$line' | sudo tee -a /etc/fstab >/dev/null"
        run sudo systemctl daemon-reload
        mountpoint -q $mnt; or run sudo mount $mnt
    end
    if not mountpoint -q $mnt; and test $DOTFILES_DRY_RUN -eq 0
        log_warn "$mnt is not mounted - Flatpaks and AppImages go to the home folder"
        return 0
    end

    # 2. Directories. AppImages are user-owned; flatpak/ is written by root.
    run sudo install -d -o (whoami) -g (id -gn) $root $root/AppImages $mnt/Projects $mnt/Backups
    run sudo install -d $root/flatpak

    # 3. Declare the Flatpak installation. The login scripts
    #    (/etc/profile.d/flatpak.sh, fish vendor_conf.d/flatpak.fish) add its
    #    exports to XDG_DATA_DIRS, so its apps show up in the menu.
    set -l conf_file /etc/flatpak/installations.d/apps-drive.conf
    set -l want '[Installation "apps-drive"]' "Path=$root/flatpak" 'DisplayName=Apps drive' 'StorageType=harddisk'
    if test -f $conf_file; and test "$(string join '|' -- (cat $conf_file))" = (string join '|' -- $want)
        log_skip "$conf_file up to date"
    else
        set -l tmp (mktemp)
        printf '%s\n' $want >$tmp
        run sudo install -D -m 0644 $tmp $conf_file
        rm -f $tmp
    end
    run sudo flatpak remote-add --installation=apps-drive --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
end

# ---------------------------------------------------------------- main ----

preflight

set -g FAILED_PHASES
for p in $PHASES
    if should_run $p
        if not phase_$p
            log_error "phase '$p' failed"
            set -a FAILED_PHASES $p
        end
    else if is_opted_out $p
        log_skip "phase '$p' (opt-in: add --with $p)"
    else
        log_skip "phase '$p' (filtered out)"
    end
end

echo
if test (count $FAILED_PHASES) -gt 0
    log_error "Bootstrap finished with failures: $FAILED_PHASES"
else
    log_info "Bootstrap complete."
end

log_warn "Next steps (manual):"
if test $PROFILE = wsl
    echo "  - Run 'wsl --shutdown' from Windows if /etc/wsl.conf changed"
end
echo "  - Restart your terminal (or log out/in) to pick up fish, mise and new groups"
echo "  - Authenticate Salesforce orgs:  sf org login web --alias DEV"
echo "  - Set your git identity if unset: git config --global user.email you@example.com"
if test $PROFILE = desktop
    echo "  - Projects: gh auth login && gh auth setup-git, then ./bootstrap.fish --only projects"
    echo "  - tauri-app: copy .env.example to .env and fill TMDB_API_KEY / RAWG_API_KEY"
    echo "  - Android (optional): open Android Studio once to install the SDK into ~/Android/Sdk"
    echo "  - Hermes: put a 'hermes backup' zip in /mnt/FILES/Backups/hermes, then ./bootstrap.fish --only hermes"
end

test (count $FAILED_PHASES) -eq 0
