# Integration tests: run bootstrap.fish in --dry-run (no sudo, no changes).

function _boot
    fish $REPO_ROOT/bootstrap.fish $argv 2>&1
end

function test_unknown_profile_exits_2
    _boot --profile nope >/dev/null
    assert_eq 2 $status
end

function test_wsl_profile_keeps_wsl_phases
    set -l out (_boot --dry-run --profile wsl --only wslconf)
    assert_contains 'profile: wsl' $out; or return 1
    assert_contains 'Phase: /etc/wsl.conf' $out
end

function test_projects_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'projects' (opt-in: add --with projects)" $out
end

function test_only_projects_runs_projects_phase
    set -l out (_boot --dry-run --profile desktop --only projects)
    assert_contains 'Phase: projects' $out
end

function test_desktop_verify_does_not_require_sf_keychain
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains 'Phase: verification' $out; or return 1
    # The host's config.fish contains the export inside its WSL-only block, so
    # the old verify prints "ok ... present" here: any mention is the bug.
    if string match -q -- '*SF_USE_GENERIC_UNIX_KEYCHAIN*' $out
        echo '    desktop verify still checks the WSL keychain export'
        return 1
    end
end

function test_appimage_repairs_launchers_for_existing_binaries
    set -l scratch (mktemp -d)
    or return 1
    set -l apps $scratch/home/.local/share/applications
    mkdir -p $apps $scratch/bin
    # Simulate the per-user fallback even on a machine with FILES mounted.
    printf '%s\n' '#!/bin/sh' 'exit 1' >$scratch/bin/mountpoint
    for file in Bruno.AppImage recomplauncher_fixture_amd64.AppImage
        printf '%s\n' '#!/bin/sh' '[ "$1" = --appimage-extract ] || exit 1' 'mkdir -p "squashfs-root/$(dirname "$2")"' 'printf fixture > "squashfs-root/$2"' >$apps/$file
        chmod +x $apps/$file
    end
    chmod +x $scratch/bin/mountpoint
    printf '%s\n' '[Desktop Entry]' 'Name=Outdated' >$apps/bruno.desktop
    set -lx HOME $scratch/home
    set -lx PATH $scratch/bin $PATH
    fish $REPO_ROOT/bootstrap.fish --profile desktop --only appimage
    and grep -Fxq 'Name=Bruno' $apps/bruno.desktop
    and grep -Fxq 'Comment=Send and test HTTP API requests and manage collections' $apps/bruno.desktop
    and grep -Fxq "Icon=$scratch/home/.local/share/icons/bruno-appimage.png" $apps/bruno.desktop
    and grep -Fxq "TryExec=$apps/recomplauncher_fixture_amd64.AppImage" $apps/recomplauncher.desktop
    and test -s $scratch/home/.local/share/icons/recomplauncher-appimage.png
    set -l result $status
    rm -rf -- $scratch
    return $result
end

function test_appimage_row_with_a_url_downloads_it_directly
    set -l scratch (mktemp -d)
    or return 1
    set -l apps $scratch/home/.local/share/applications
    mkdir -p $apps $scratch/bin
    printf '%s\n' '#!/bin/sh' 'exit 1' >$scratch/bin/mountpoint
    # Bruno and RecompLauncher are already there; only Epic's row downloads.
    for file in Bruno.AppImage recomplauncher_fixture_amd64.AppImage
        printf '%s\n' '#!/bin/sh' 'exit 1' >$apps/$file
        chmod +x $apps/$file
    end
    # curl stub: logs its arguments; with -o it writes a fake AppImage.
    printf '%s\n' '#!/bin/sh' "echo \"\$*\" >>$scratch/curl.log" \
        'while [ $# -gt 0 ]; do [ "$1" = -o ] && { printf "#!/bin/sh\nexit 1\n" >"$2"; exit 0; }; shift; done' >$scratch/bin/curl
    chmod +x $scratch/bin/mountpoint $scratch/bin/curl
    set -l url https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage
    # XDG_CONFIG_HOME too: the user's fish config would put /usr/bin ahead of the stubs.
    env HOME=$scratch/home XDG_CONFIG_HOME=$scratch/home/.config PATH=(string join : $scratch/bin $PATH) \
        fish $REPO_ROOT/bootstrap.fish --profile desktop --only appimage >/dev/null 2>&1
    set -l ok 1
    grep -Fq -- "-o $apps/EpicGamesLauncher.AppImage $url" $scratch/curl.log; or begin; echo '    no direct download'; set ok 0; end
    grep -Fq api.github.com $scratch/curl.log; and begin; echo '    asked the GitHub API'; set ok 0; end
    test -x $apps/EpicGamesLauncher.AppImage; or begin; echo '    AppImage not executable'; set ok 0; end
    grep -Fxq "TryExec=$apps/EpicGamesLauncher.AppImage" $apps/epicgameslauncher.desktop; or begin; echo '    no launcher'; set ok 0; end
    rm -rf -- $scratch
    test $ok -eq 1
end

function test_herdr_phase_links_the_worktree_setup_plugin
    set -l out (_boot --dry-run --profile desktop --only herdr)
    assert_contains "herdr plugin link $REPO_ROOT/apps/herdr-worktree-setup" $out
end

function test_herdr_phase_on_windows_links_the_plugin_and_never_runs_the_linux_installer
    set -l out (env USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only herdr 2>&1)
    assert_contains 'Phase: herdr' $out; or return 1
    assert_contains "herdr plugin link $REPO_ROOT/apps/herdr-worktree-setup" $out; or return 1
    string match -q '*install.sh*' -- $out; and begin; echo '    ran the Linux installer'; return 1; end
    true
end

function test_herdr_phase_on_windows_wants_winget_when_herdr_is_missing
    # No curl|sh on Windows: herdr comes from winget (Herdr.Herdr in scripts/winget-dev.txt).
    # The host's herdr lives in ~/.local/bin, so PATH=/usr/bin:/bin hides it.
    set -l out (env PATH=/usr/bin:/bin USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only herdr 2>&1)
    assert_contains 'Herdr.Herdr' $out; or return 1
    string match -q '*install.sh*' -- $out; and begin; echo '    ran the Linux installer'; return 1; end
    true
end

function test_obsidian_flatpak_reaches_the_ssh_agent
    # Git in the Obsidian sandbox must use the agent however Obsidian is launched.
    set -l out (_boot --dry-run --profile desktop --only flatpak)
    assert_contains 'flatpak override --user md.obsidian.Obsidian --filesystem=xdg-run/ssh-agent.socket --env=SSH_AUTH_SOCK=/run/user/'(id -u)'/ssh-agent.socket' $out
end

function test_desktop_flatpak_includes_thunderbird_esr
    set -l out (_boot --dry-run --profile desktop --only flatpak)
    assert_contains 'org.mozilla.thunderbird_esr' $out
end

function test_obs_instant_replay_is_bootstrapped
    set -l out (_boot --dry-run --profile desktop --only flatpak)
    assert_contains 'com.obsproject.Studio.Plugin.OBSVkCapture' $out; or return 1
    grep -Fxq obs-vkcapture $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    grep -Fxq lib32-obs-vkcapture $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    grep -Fxq gtk4-layer-shell $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    set -l root (mktemp -d -t dotfiles-obs.XXXXXXXX)
    touch $root/user.ini
    set -l out (env DOTFILES_OBS_CONFIG_ROOT=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    rm -rf $root
    assert_contains 'Phase: OBS instant replay' $out; or return 1
    assert_contains "apps/obs/configure.py --config-root $root" $out; or return 1
    assert_contains 'ufw allow from 127.0.0.1 to any port 4455 proto tcp' $out; or return 1
    assert_contains 'ufw deny 4455/tcp' $out; or return 1
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'stowed obs' $out
end

function test_obs_phase_waits_for_first_obs_launch
    set -l root (mktemp -d -t dotfiles-obs.XXXXXXXX)
    set -l out (env DOTFILES_OBS_CONFIG_ROOT=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    rm -rf $root
    assert_contains 'launch it once' $out
end

function test_vivaldi_look_is_restored_by_bootstrap
    set -l root (mktemp -d -t dotfiles-vivaldi.XXXXXXXX)
    set -l out (env DOTFILES_VIVALDI_PROFILE=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only vivaldi 2>&1)
    rm -rf $root
    assert_contains 'Phase: Vivaldi look and feel' $out; or return 1
    assert_contains "apps/vivaldi/look.py restore --profile $root" $out; or return 1
    assert_contains 'systemctl --user enable --now dotfiles-vivaldi-look.timer' $out; or return 1
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'stowed vivaldi' $out
end

function test_yazi_config_is_stowed_on_both_profiles
    for profile in wsl desktop
        set -l out (_boot --dry-run --profile $profile --only stow)
        assert_contains 'stowed yazi' $out; or return 1
        assert_contains 'stowed hermes-live' $out; or return 1
    end
    grep -q '^image_bound = \[20000, 20000\]' $REPO_ROOT/config/terminal/yazi/.config/yazi/yazi.toml; or return 1
    # Neovim's terminal cannot show images: chafa draws them as text there.
    grep -Fxq chafa $REPO_ROOT/scripts/packages.txt
end

function test_desktop_stows_hardware_hub_launchers
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'stowed hardware-hubs' $out; or return 1
    set -l apps $REPO_ROOT/config/apps/hardware-hubs/.local/share/applications
    grep -Fxq 'Exec=/usr/bin/vivaldi https://hub.aulacn.com/' $apps/aula-hub.desktop; or return 1
    grep -Fxq 'Exec=/usr/bin/vivaldi https://hub.rapoo.com/' $apps/rapoo-hub.desktop
end

function test_desktop_services_configures_hardware_hid_access
    set -l out (_boot --dry-run --profile desktop --only services)
    for rule in 70-aula-f75-he.rules 70-rapoo-vt7.rules
        assert_contains /etc/udev/rules.d/$rule $out; or return 1
    end
    assert_contains 'sudo udevadm control --reload-rules' $out
end

function test_hermes_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'hermes' (opt-in: add --with hermes)" $out
end

function test_projects_restores_bruno_from_the_dedicated_repo
    # apis-collection is private: it comes from the signed-in repo picker, never projects.txt.
    set -l out (_boot --dry-run --profile desktop --only projects)
    if string match -q -- '*apis-collection*' $out
        echo '    a private repo is still listed in the public projects.txt'
        return 1
    end
    if string match -q -- '*tramontina-sf-intelipost*' $out
        echo '    projects still provisions the old Intelipost worktree'
        return 1
    end

    set -l workspace $REPO_ROOT/config/apps/bruno/.config/bruno/default-workspace/workspace.yml
    grep -Fxq '    path: "/mnt/FILES/Projects/apis-collection/Intelipost"' $workspace; or return 1
    grep -Fxq '    path: "/mnt/FILES/Projects/apis-collection/MarketingCloud-CurvaABC"' $workspace; or return 1
    assert_eq 2 (grep -c '^    path: ' $workspace)
end

function test_with_runs_alongside_only
    set -l out (_boot --dry-run --profile desktop --only verify --with hermes)
    assert_contains 'Phase: Hermes Agent' $out
end

function test_hermes_import_targets_root_profile
    set -l scratch (mktemp -d)
    or return 1
    mkdir -p $scratch/home $scratch/bin $scratch/repo/scripts $scratch/drive/Backups/hermes
    cp $REPO_ROOT/bootstrap.fish $scratch/repo/
    touch $scratch/repo/.stowrc
    cp -r $REPO_ROOT/scripts/lib.fish $REPO_ROOT/scripts/bootstrap $scratch/repo/scripts/
    printf 'LABEL=FILES|%s|btrfs|defaults|Apps\n' $scratch/drive >$scratch/repo/scripts/apps-drive.conf
    touch $scratch/drive/Backups/hermes/hermes-backup-test.zip
    printf '%s\n' '#!/bin/sh' 'exit 0' >$scratch/bin/mountpoint
    chmod +x $scratch/bin/mountpoint
    set -lx HOME $scratch/home
    set -lx PATH $scratch/bin $PATH
    set -l out (fish $scratch/repo/bootstrap.fish --dry-run --force --profile desktop --only hermes 2>&1)
    rm -rf -- $scratch
    assert_contains 'hermes -p default import --force' $out; or return 1
    assert_contains 'would run: hermes config set display.interface cli' $out
end

# Scratch repo + FILES drive with one Hermes backup; runs the hermes phase with answers.
function _hermes_guided
    set -l scratch (mktemp -d)
    mkdir -p $scratch/home $scratch/bin $scratch/repo/scripts $scratch/drive/Backups/hermes
    cp $REPO_ROOT/bootstrap.fish $scratch/repo/
    touch $scratch/repo/.stowrc
    cp -r $REPO_ROOT/scripts/lib.fish $REPO_ROOT/scripts/bootstrap $scratch/repo/scripts/
    printf 'LABEL=FILES|%s|btrfs|defaults|Apps\n' $scratch/drive >$scratch/repo/scripts/apps-drive.conf
    touch $scratch/drive/Backups/hermes/hermes-backup-20261211-195510.zip
    mkdir -p $scratch/home/.hermes/profiles/trismegistus $scratch/home/.hermes/profiles/work
    printf '%s\n' '#!/bin/sh' 'exit 0' >$scratch/bin/mountpoint
    chmod +x $scratch/bin/mountpoint
    env HOME=$scratch/home PATH=(string join : $scratch/bin $PATH) $argv fish $scratch/repo/bootstrap.fish --dry-run --profile desktop --only hermes 2>&1 | string replace -a $scratch S
    rm -rf -- $scratch
end

function test_hermes_shows_the_newest_backup_with_its_date_and_restores_it
    set -l out (_hermes_guided DOTFILES_ANSWER_hermes_source=restore DOTFILES_ANSWER_hermes_profile=trismegistus)
    assert_contains 'hermes-backup-20261211-195510.zip (2026-12-11 19:55)' $out; or return 1
    assert_contains 'hermes -p default import --force S/drive/Backups/hermes/hermes-backup-20261211-195510.zip' $out; or return 1
    assert_contains 'would run: hermes profile use trismegistus' $out
end

function test_hermes_can_restore_a_zip_from_any_path
    set -l out (_hermes_guided DOTFILES_ANSWER_hermes_source=zip DOTFILES_ANSWER_hermes_zip=/media/usb/my-hermes.zip DOTFILES_ANSWER_hermes_profile=default)
    assert_contains 'hermes -p default import --force /media/usb/my-hermes.zip' $out; or return 1
    assert_contains 'would run: hermes profile use default' $out
end

function test_closing_a_guided_menu_stops_the_step_for_resume
    set -l out (_hermes_guided DOTFILES_ANSWER_hermes_source=quit; echo "status=$pipestatus[1]")
    if string match -q -- '*import --force*' $out
        echo '    q in the Hermes menu still restored a backup'
        return 1
    end
    assert_contains 'closed' $out
end

function test_steps_run_by_the_wizard_print_only_their_own_work
    set -l out (env DOTFILES_WIZARD=1 fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    for noise in 'Next steps' 'filtered out' 'Bootstrap complete'
        if string match -q -- "*$noise*" $out
            echo "    wizard step still prints: $noise"
            return 1
        end
    end
    assert_contains 'Phase: git config' $out
end

function test_hermes_fresh_setup_runs_the_hermes_wizard
    set -l out (_hermes_guided DOTFILES_ANSWER_hermes_source=fresh)
    assert_contains 'would run: hermes setup' $out; or return 1
    if string match -q -- '*import --force*' $out
        echo '    a fresh setup still imported a backup'
        return 1
    end
end

function test_fresh_hermes_provisions_cli_without_a_backup
    set -l scratch (mktemp -d)
    or return 1
    mkdir -p $scratch/home $scratch/bin
    printf '%s\n' '#!/bin/sh' 'exit 1' >$scratch/bin/mountpoint
    chmod +x $scratch/bin/mountpoint
    set -lx HOME $scratch/home
    set -lx PATH $scratch/bin $PATH
    set -l out (_boot --dry-run --profile desktop --only hermes)
    rm -rf -- $scratch
    assert_contains 'no hermes-backup-*.zip' $out; or return 1
    assert_contains 'would run: hermes config set display.interface cli' $out
end
function test_stable_profile_sequences
    set -l out (_boot --help)
    assert_contains 'Phases (wsl): packages wslconf stow mise npm sfplugins omp herdr shell git repos verify' $out; or return 1
    assert_contains 'Phases (desktop): packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services vmguest desktop obs vivaldi prune login loginactivate shell projects git repos hermes verify' $out
end

function test_invalid_phase_and_missing_argument
    _boot --profile wsl --only services >/dev/null
    assert_eq 2 $status; or return 1
    _boot --only >/dev/null
    assert_eq 2 $status
end

function test_skip_wins_over_repeated_only
    set -l out (_boot --dry-run --profile desktop --only hermes --only stow --skip hermes)
    assert_contains 'Phase: stow symlinks' $out; or return 1
    not string match -q '*Phase: Hermes Agent*' $out
end
function test_unused_apps_are_pruned_only_on_desktop
    set -l out (_boot --dry-run --profile desktop --only prune)
    assert_contains 'Phase: remove unused desktop apps' $out; or return 1
    _boot --dry-run --profile wsl --only prune >/dev/null
    assert_eq 2 $status
end

function test_meld_is_not_reinstalled
    if grep -Fxq meld $REPO_ROOT/scripts/packages-desktop.txt
        echo 'Meld would be installed again'
        return 1
    end
end
function test_login_activation_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only login)
    assert_contains 'Phase: login theme assets' $out; or return 1
    assert_contains "phase 'loginactivate' (opt-in: add --with loginactivate)" $out
end

function test_projects_clones_sf_neovim_dx_next_to_dotfiles
    set -l out (_boot --dry-run --profile desktop --only projects)
    if not string match -q -- '*git clone https://github.com/rafaelsm993/sf-neovim-dx.git */Projects/sf-neovim-dx' $out
        assert_contains 'sf-neovim-dx already cloned' $out; or return 1
    end
    for profile in desktop wsl
        set -l stow (_boot --dry-run --profile $profile --only stow)
        if string match -q -- '*Plugin mirror*' $stow
            echo '    stow still manages the old in-repo plugin mirror'
            return 1
        end
    end
end

function test_public_projects_need_no_account_and_your_repos_are_guided
    set -l out (_boot --dry-run --profile desktop --only projects)
    assert_contains 'Phase: projects' $out; or return 1
    if string match -q -- '*gh auth*' $out; or string match -q -- '*id_ed25519_github*' $out
        echo '    public projects still need a GitHub login or key'
        return 1
    end
    set -l repos (_boot --dry-run --profile desktop --only repos)
    assert_contains 'Phase: your GitHub repositories' $repos; or return 1
    assert_contains 'github_repos.py --root' $repos
end

function _ssh_fakes --argument-names scratch
    mkdir -p $scratch/bin $scratch/run
    # ssh: GitHub greets only once the key is in the agent (a passphrase key, BatchMode).
    printf '%s\n' '#!/bin/sh' 'test -S "$SSH_AUTH_SOCK" && test -f "$FAKE/loaded" && { echo "Hi rafaelsm993! You'"'"'ve successfully authenticated" >&2; exit 1; }' \
        'echo "git@github.com: Permission denied (publickey)." >&2; exit 255' >$scratch/bin/ssh
    printf '%s\n' '#!/bin/sh' 'test "$1" = -l && exit 1' 'test -S "$SSH_AUTH_SOCK" || exit 2' 'touch "$FAKE/loaded"; echo "Identity added: $1"' >$scratch/bin/ssh-add
    chmod +x $scratch/bin/ssh $scratch/bin/ssh-add
    python3 -c 'import socket,sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' $scratch/run/ssh-agent.socket
end

function test_github_check_unlocks_a_passphrase_key_in_the_agent_first
    set -l scratch (mktemp -d /tmp/dssh.XXXXXX)
    _ssh_fakes $scratch
    touch $scratch/key
    set -l out (env FAKE=$scratch PATH=(string join : $scratch/bin $PATH) XDG_RUNTIME_DIR=$scratch/run \
        SSH_AUTH_SOCK=$scratch/gone/herdr.sock.agent fish --no-config -c "
        set -g REPO_ROOT $REPO_ROOT; set -g DOTFILES_DRY_RUN 0
        source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/phases/shell.fish
        github_ssh_agent; github_ssh_check $scratch/key" 2>&1)
    rm -rf $scratch
    # A terminal multiplexer (herdr) can hand down a socket that no longer exists.
    assert_contains 'GitHub accepts your key: you are rafaelsm993' $out
end

function test_windows_profile_runs_its_own_steps
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only verify 2>&1)
    assert_contains 'Phase: verification' $out
end

function test_windows_verify_checks_only_what_the_windows_profile_sets_up
    # Fresh VM, 2026-12-25: verify on windows demanded stow, mise, sf, herdr and the Linux cursor.
    set -l out (env USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only verify 2>&1)
    for c in nvim rg lazygit zig fzf herdr mise node npm sf
        string match -q "*$c*" -- $out; or begin; echo "    verify does not check $c"; return 1; end
    end
    for c in stow Bibata
        string match -q "*$c*" -- $out; and begin; echo "    verify still checks $c"; return 1; end
    end
    assert_contains 'config links' $out
end

function test_windows_tools_are_on_path_right_after_winget
    # verify runs in the same fish as winget: it must see the PATH winget just wrote.
    set -l src (cat $REPO_ROOT/scripts/bootstrap/phases/windows.fish $REPO_ROOT/scripts/bootstrap/phases/verify.fish | string collect)
    assert_contains "GetEnvironmentVariable('Path', 'User')" $src; or return 1
    assert_contains '_windows_refresh_path' (cat $REPO_ROOT/scripts/bootstrap/phases/verify.fish | string collect)
end

function test_windows_preflight_needs_msys2_not_arch
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only verify 2>&1)
    assert_contains 'Windows (MSYS2)' $out; or return 1
    if string match -q -- '*Arch Linux detected*' $out
        echo '  arch check ran on windows'; return 1
    end
    # A real (non dry) run outside MSYS2 stops in preflight, before any step.
    set -l real (fish $REPO_ROOT/bootstrap.fish --profile windows --only verify 2>&1 </dev/null)
    assert_contains 'the windows profile runs inside MSYS2' $real; or return 1
    if string match -q -- '*Phase:*' $real
        echo '  a step ran outside MSYS2'; return 1
    end
end

function test_winget_phase_installs_each_listed_id
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only winget 2>&1)
    for id in Git.Git Neovim.Neovim sxyazi.yazi MSYS2.MSYS2
        assert_contains "winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity" $out; or return 1
    end
end

function test_windows_links_back_up_then_link_and_skip_when_linked
    set -l home (mktemp -d)
    mkdir -p $home/.config/fish
    echo old >$home/.config/fish/config.fish
    set -l out (env USERPROFILE=$home LOCALAPPDATA=$home/l APPDATA=$home/r fish -c '
        set -g REPO_ROOT $argv[1]
        source $REPO_ROOT/scripts/lib.fish
        source $REPO_ROOT/scripts/bootstrap/phases/windows.fish
        windows_links_ok; and echo EARLY_OK
        windows_links; and windows_links_ok; and echo FIRST_OK
        windows_links' $REPO_ROOT 2>&1)
    set -l linked (readlink $home/.config/fish)
    set -l backup (cat $home/.config/fish.pre-dotfiles/config.fish)
    rm -rf $home
    assert_eq "$REPO_ROOT/config/shell/fish/.config/fish" "$linked"; or return 1
    assert_eq old "$backup"; or return 1
    if string match -q -- '*EARLY_OK*' $out
        echo '  links reported ok before linking'; return 1
    end
    assert_contains FIRST_OK $out; or return 1
    assert_contains "$home/r/yazi/config already linked" $out
end

function test_links_phase_links_configs_where_windows_apps_read_them
    set -l out (env USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only links 2>&1)
    assert_contains 'developer-mode.ps1' $out; or return 1
    assert_contains 'user-path.ps1' $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/windows/bin/dotfiles-herdr-work.cmd /c/Users/u/.local/bin/dotfiles-herdr-work.cmd" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/editor/nvim/.config/nvim /c/Users/u/AppData/Local/nvim" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/shell/fish/.config/fish /c/Users/u/.config/fish" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/shell/ssh/.ssh/config /c/Users/u/.ssh/config" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/shell/mise/.config/mise /c/Users/u/.config/mise" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/terminal/yazi/.config/yazi /c/Users/u/AppData/Roaming/yazi/config" $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/config/terminal/windows-terminal/dotfiles.json /c/Users/u/AppData/Local/Microsoft/Windows Terminal/Fragments/dotfiles/dotfiles.json" $out; or return 1
    assert_contains "wt-settings.py /c/Users/u/AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json" $out
end

function test_git_phase_restores_github_ssh_key_from_the_drive
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $backup
    assert_contains "install -D -m 600 $backup/id_ed25519_github $HOME/.ssh/id_ed25519_github" $out; or return 1
    assert_contains "install -m 644 $backup/id_ed25519_github.pub $HOME/.ssh/id_ed25519_github.pub" $out; or return 1
    assert_contains "would add GitHub's published host keys" $out; or return 1
    assert_contains 'git config --global url.git@github.com:.pushInsteadOf https://github.com/' $out; or return 1
    assert_contains 'systemctl --user enable --now ssh-agent.socket' $out; or return 1
    # Passphrase lives in the login keyring; loaded at every login, across reboots.
    assert_contains 'systemctl --user enable dotfiles-ssh-keys.service' $out; or return 1
    assert_contains 'dotfiles-ssh-keys remember' $out
end

function test_git_phase_on_wsl_starts_the_ssh_agent_too
    # A passphrase key needs an agent to unlock into; WSL runs systemd (wsl.conf), but has no login keyring.
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup fish $REPO_ROOT/bootstrap.fish --dry-run --profile wsl --only git 2>&1)
    rm -rf $backup
    assert_contains 'systemctl --user enable --now ssh-agent.socket' $out; or return 1
    if string match -q -- '*dotfiles-ssh-keys remember*' $out
        echo '  keyring step ran on wsl'; return 1
    end
end

function test_git_phase_imports_a_key_from_any_path_and_backs_it_up
    set -l dir (mktemp -d -t dotfiles-key.XXXXXXXX)
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$dir/my-old-key
    echo fixture-pub >$dir/my-old-key.pub
    set -l out (env DOTFILES_SSH_KEY=$dir/my-old-key DOTFILES_SSH_BACKUP=$backup fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $dir $backup
    assert_contains "install -D -m 600 $dir/my-old-key $HOME/.ssh/id_ed25519_github" $out; or return 1
    assert_contains "install -m 644 $dir/my-old-key.pub $HOME/.ssh/id_ed25519_github.pub" $out; or return 1
    # A copy on the FILES drive: the next machines restore it without asking.
    assert_contains "install -m 600 $HOME/.ssh/id_ed25519_github $backup/id_ed25519_github" $out; or return 1
    assert_contains "install -m 644 $HOME/.ssh/id_ed25519_github.pub $backup/id_ed25519_github.pub" $out
end

function test_noctalia_owns_its_runtime_settings_instead_of_the_repo
    set -l pkg $REPO_ROOT/config/desktop/noctalia/.local/state/noctalia
    set -l home (mktemp -d -t dotfiles-home.XXXXXXXX)
    mkdir -p $home/.local/state/noctalia
    ln -s $pkg/settings.toml $home/.local/state/noctalia/settings.toml
    ln -s $pkg/state.toml $home/.local/state/noctalia/state.toml
    set -l out (env HOME=$home fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only stow 2>&1)
    set -l fresh (mktemp -d -t dotfiles-home.XXXXXXXX)
    set -l seeded (env HOME=$fresh fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only stow 2>&1)
    rm -rf $home $fresh
    # Old links become the user's own copies, content kept.
    assert_contains "cp --remove-destination $pkg/settings.toml $home/.local/state/noctalia/settings.toml" $out; or return 1
    assert_contains "cp --remove-destination $pkg/state.toml $home/.local/state/noctalia/state.toml" $out; or return 1
    # A new machine gets settings.toml copied once; state.toml is Noctalia's alone.
    assert_contains "install -D -m 644 $pkg/settings.toml $fresh/.local/state/noctalia/settings.toml" $seeded; or return 1
    if string match -q -- "*$fresh/.local/state/noctalia/state.toml*" $seeded
        echo '    state.toml must not be seeded'
        return 1
    end
end

function test_git_phase_can_create_a_new_key_and_shows_where_to_add_it
    set -l home (mktemp -d -t dotfiles-home.XXXXXXXX)
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    set -l out (env HOME=$home DOTFILES_SSH_BACKUP=$backup DOTFILES_ANSWER_github_key=create DOTFILES_ANSWER_git_email=me@example.com \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $home $backup
    assert_contains "ssh-keygen -t ed25519 -C me@example.com -f $home/.ssh/id_ed25519_github" $out; or return 1
    assert_contains 'https://github.com/settings/ssh/new' $out; or return 1
    assert_contains "install -m 600 $home/.ssh/id_ed25519_github $backup/id_ed25519_github" $out; or return 1
    # Then it proves GitHub accepts it.
    assert_contains 'ssh -T git@github.com' $out
end

function test_git_phase_menu_import_asks_for_the_path
    set -l home (mktemp -d -t dotfiles-home.XXXXXXXX)
    set -l dir (mktemp -d -t dotfiles-key.XXXXXXXX)
    echo fixture >$dir/k; echo fixture-pub >$dir/k.pub
    set -l out (env HOME=$home DOTFILES_SSH_BACKUP= DOTFILES_ANSWER_github_key=import DOTFILES_ANSWER_github_key_path=$dir/k \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $home $dir
    assert_contains "install -D -m 600 $dir/k $home/.ssh/id_ed25519_github" $out
end

function test_git_phase_asks_for_your_git_name_and_email_when_unset
    set -l home (mktemp -d -t dotfiles-home.XXXXXXXX)
    set -l out (env HOME=$home DOTFILES_ANSWER_github_key=skip DOTFILES_ANSWER_git_name='Ana Lima' DOTFILES_ANSWER_git_email=ana@example.com \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $home
    assert_contains 'git config --global user.name Ana Lima' $out; or return 1
    assert_contains 'git config --global user.email ana@example.com' $out
end

function test_noctalia_default_settings_are_replaced_by_yours_once
    set -l pkg $REPO_ROOT/config/desktop/noctalia/.local/state/noctalia
    set -l home (mktemp -d -t dotfiles-home.XXXXXXXX)
    mkdir -p $home/.local/state/noctalia
    echo '# noctalia first-run defaults' >$home/.local/state/noctalia/settings.toml
    set -l first (env HOME=$home XDG_STATE_HOME=$home/.local/state fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only stow 2>&1)
    mkdir -p $home/.local/state/dotfiles
    touch $home/.local/state/dotfiles/noctalia-settings-applied
    set -l later (env HOME=$home XDG_STATE_HOME=$home/.local/state fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only stow 2>&1)
    rm -rf $home
    # A new machine's Noctalia already wrote its defaults: yours replace them (kept as a backup).
    assert_contains "mv $home/.local/state/noctalia/settings.toml $home/.local/state/noctalia/settings.toml.pre-dotfiles" $first; or return 1
    assert_contains "install -D -m 644 $pkg/settings.toml $home/.local/state/noctalia/settings.toml" $first; or return 1
    # After that, Noctalia's own changes are never overwritten.
    if string match -q -- "*$pkg/settings.toml*" $later
        echo '    settings.toml replaced again after it was applied once'
        return 1
    end
end

function test_running_obs_is_restarted_to_apply_the_replay_settings
    set -l root (mktemp -d -t dotfiles-obs.XXXXXXXX)
    touch $root/user.ini
    set -l yes (env DOTFILES_OBS_CONFIG_ROOT=$root DOTFILES_OBS_RUNNING=1 DOTFILES_ANSWER_obs_restart=restart \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    set -l later (env DOTFILES_OBS_CONFIG_ROOT=$root DOTFILES_OBS_RUNNING=1 DOTFILES_ANSWER_obs_restart=later \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    rm -rf $root
    assert_contains 'flatpak kill com.obsproject.Studio' $yes; or return 1
    assert_contains "apps/obs/configure.py --config-root $root" $yes; or return 1
    # Back the way Hyprland starts it at login: minimized, replay buffer on, detached from this step.
    assert_contains 'setsid -f flatpak run --branch=stable --arch=x86_64 --command=obs com.obsproject.Studio --startreplaybuffer --minimize-to-tray' $yes; or return 1
    if string match -q -- '*configure.py*' $later
        echo '    "later" still rewrote the config of a running OBS'
        return 1
    end
end

function test_keyring_tools_are_desktop_packages
    grep -Fxq libsecret $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    grep -Fxq gnome-keyring $REPO_ROOT/scripts/packages-desktop.txt
end

function test_git_phase_explains_a_missing_github_key
    set -l out (_boot --dry-run --profile desktop --only git)
    assert_contains 'no GitHub SSH key' $out; or return 1
    assert_contains 'Backups/ssh' $out; or return 1
    assert_contains 'import or create' $out
end

function test_ssh_config_is_stowed_on_both_profiles
    for profile in wsl desktop
        set -l out (_boot --dry-run --profile $profile --only stow)
        assert_contains 'stowed ssh' $out; or return 1
    end
    grep -Fxq '    IdentityFile ~/.ssh/id_ed25519_github' $REPO_ROOT/config/shell/ssh/.ssh/config
end

function test_github_known_hosts_are_the_published_keys
    set -l file $REPO_ROOT/scripts/github-known-hosts
    assert_eq 3 (read_list $file | count); or return 1
    for line in (read_list $file)
        string match -q 'github.com *' -- $line; or return 1
    end
end

function test_categorized_stow_packages
    for profile in desktop wsl
        set -l out (_boot --dry-run --profile $profile --only stow)
        assert_contains '--dir='$REPO_ROOT'/config/shell fish' $out; or return 1
        assert_contains '--dir='$REPO_ROOT'/config/editor nvim' $out; or return 1
        assert_contains 'stowed ssh' $out; or return 1
    end
    for pkg in fish nvim hypr vivaldi
        test ! -e $REPO_ROOT/$pkg; or return 1
    end
end

function test_categorized_keymap_settings_link_resolves_to_app_data
    assert_eq (realpath $REPO_ROOT/apps/keymap-sheet/settings.json) (realpath $REPO_ROOT/config/apps/keymap-sheet/.config/dotfiles/settings.json)
end

function test_swash_screenshot_bootstrap_contract
    for package in swash grim slurp wl-clipboard
        grep -Fxq $package $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    end
    not grep -Fxq flameshot $REPO_ROOT/scripts/packages-desktop.txt; or return 1
    grep -Fxq flameshot $REPO_ROOT/scripts/remove-desktop.txt; or return 1
    set -l out (_boot --dry-run --profile desktop --only stow --only desktop)
    assert_contains 'stowed swash' $out; or return 1
    assert_contains 'apps/swash/configure.py' $out; or return 1
    not string match -q '*stowed flameshot*' -- $out
end

function test_swash_keeps_all_four_physical_screenshot_chords
    set -l config $REPO_ROOT/config/desktop/hypr/.config/hypr/hyprland.lua
    for chord in Print 'CTRL + Print' 'SHIFT + Print' 'CTRL + SHIFT + Print'
        grep -Fq "hl.bind(\"$chord\"" $config; or return 1
    end
    for chord in F12 'CTRL + F12' 'SHIFT + F12' 'CTRL + SHIFT + F12'
        grep -Fq "hl.bind(\"$chord\"" $config; or return 1
    end
    not grep -q 'flameshot' $config
end

function test_screen_theme_cli_validates_before_actions
    _boot --profile desktop --only login --screen-theme invalid >/dev/null 2>&1
    assert_eq 2 $status; or return 1
    set -l out (_boot --profile desktop --only login --screen-theme rei --dry-run)
    assert_contains 'rei' $out
end

function test_services_registers_vms_from_their_own_folders
    set -l scratch (mktemp -d)
    mkdir -p $scratch/home $scratch/bin $scratch/repo $scratch/drive/VMs/win11 $scratch/drive/VMs/cachyos/snapshots/old
    cp $REPO_ROOT/bootstrap.fish $scratch/repo/
    touch $scratch/repo/.stowrc
    cp -r $REPO_ROOT/scripts $scratch/repo/
    printf 'LABEL=FILES|%s|btrfs|defaults|Apps\n' $scratch/drive >$scratch/repo/scripts/apps-drive.conf
    printf '<domain><name>win11</name></domain>\n' >$scratch/drive/VMs/win11/win11.xml
    printf '<domain><name>legacy</name></domain>\n' >$scratch/drive/VMs/legacy.xml
    # A save state's copy must never be registered as a VM.
    printf '<domain><name>stale</name></domain>\n' >$scratch/drive/VMs/cachyos/snapshots/old/domain.xml
    printf '%s\n' '#!/bin/sh' 'exit 0' >$scratch/bin/mountpoint
    printf '%s\n' '#!/bin/sh' 'exit 1' >$scratch/bin/sudo
    chmod +x $scratch/bin/mountpoint $scratch/bin/sudo
    set -l out (env HOME=$scratch/home PATH=(string join : $scratch/bin $PATH) \
        fish $scratch/repo/bootstrap.fish --dry-run --profile desktop --only services 2>&1 | string replace -a $scratch S)
    rm -rf -- $scratch
    assert_contains "would define VM 'win11' from S/drive/VMs/win11/win11.xml" $out; or return 1
    assert_contains "would define VM 'legacy' from S/drive/VMs/legacy.xml" $out; or return 1
    if string match -q -- "*'stale'*" $out
        echo '    a save-state copy was offered as a VM'
        return 1
    end
end

function test_drive_mount_is_empty_where_mountpoint_does_not_exist
    # MSYS2 has no mountpoint(1): the FILES drive check must report no drive, silently.
    set -l empty (mktemp -d)
    ln -s (command -v cat) $empty/cat
    set -l out (fish --no-config -c "set -g REPO_ROOT $REPO_ROOT; source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/phases/storage.fish; set -gx PATH $empty; drive_mount; echo rc=\$status" 2>&1)
    rm -rf $empty
    test "$out" = rc=0; or begin; echo "    got: $out"; return 1; end
end

function test_git_phase_on_windows_uses_the_windows_ssh_agent
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only git 2>&1)
    rm -rf $backup
    assert_contains "install -D -m 600 $backup/id_ed25519_github $HOME/.ssh/id_ed25519_github" $out; or return 1
    # Windows OpenSSH refuses a key other accounts can read; MSYS2's chmod doesn't touch NTFS ACLs.
    assert_contains 'icacls.exe' $out; or return 1
    assert_contains 'windows/ssh-agent.ps1' $out; or return 1
    # Git for Windows must use Windows' OpenSSH (and so its agent), not its bundled ssh.
    assert_contains 'git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe' $out; or return 1
    assert_contains 'ssh -T git@github.com' $out; or return 1
    for linux in systemctl dotfiles-ssh-keys
        string match -q -- "*$linux*" $out; and begin; echo "    $linux ran on windows"; return 1; end
    end
    return 0
end

function test_mise_tools_reach_path_through_mise_itself
    for f in phase_mise phase_npm
        set -l body (fish --no-config -c "source $REPO_ROOT/scripts/bootstrap/phases/runtimes.fish; functions $f")
        string match -q -- '*mise activate fish --shims*' $body; or begin; echo "    $f: no mise activate --shims"; return 1; end
        string match -q -- '*.local/share/mise/shims*' $body; and begin; echo "    $f: Linux shim path"; return 1; end
    end
    return 0
end

function test_sf_allowlist_lives_in_localappdata_on_windows
    set -l out (env LOCALAPPDATA=/c/Users/u/AppData/Local fish --no-config -c "set -g REPO_ROOT $REPO_ROOT; set -g PROFILE windows; source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/phases/windows.fish; source $REPO_ROOT/scripts/bootstrap/phases/salesforce.fish; _sf_config_dir" 2>&1)
    assert_eq /c/Users/u/AppData/Local/sf "$out"
end

function test_every_windows_step_starts_with_the_current_windows_path
    # The wizard runs each step as its own process, started before winget wrote PATH: `--only mise`
    # must see mise. A stub powershell.exe records that the PATH refresh asked for it.
    set -l stub (mktemp -d)
    printf '#!/bin/sh\necho asked >>%s/log\necho "C:\\stub"\n' $stub >$stub/powershell.exe
    printf '#!/bin/sh\necho %s/winpath\n' $stub >$stub/cygpath
    chmod +x $stub/powershell.exe $stub/cygpath
    env PATH=(string join : $stub $PATH) fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only mise >/dev/null 2>&1
    set -l log (cat $stub/log 2>/dev/null)
    rm -rf $stub
    assert_contains asked "$log"
end

function test_winget_installs_tauri_prerequisites_with_their_options
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only winget 2>&1)
    set -l base "--exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity"
    assert_contains "winget.exe install --id Microsoft.VisualStudio.2022.BuildTools $base --override --quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended" $out; or return 1
    for id in Rustlang.Rustup Microsoft.EdgeWebView2Runtime Google.AndroidStudio
        assert_contains "winget.exe install --id $id $base" $out; or return 1
    end
    return 0
end

function test_winget_reboot_required_is_not_a_failure
    # Build Tools exits non-zero when it wants a reboot (3010 from the installer; MSYS2 sees only the low
    # 8 bits of a Windows exit code). Installed is what `winget list` says afterwards, not the code.
    set -l stub (mktemp -d)
    printf '#!/bin/sh\ncase "$1 $*" in\n  list*BuildTools*) test -f %s/vs; exit;;\n  list*) exit 1;;\n  *BuildTools*) touch %s/vs; exit 194;;\n  *Rustup*) exit 1;;\nesac\nexit 0\n' $stub $stub >$stub/winget.exe
    chmod +x $stub/winget.exe
    set -l out (env PATH=(string join : $stub $PATH) fish -c "
        set -g REPO_ROOT $REPO_ROOT; set -g DOTFILES_DRY_RUN 0; set -g PROFILE windows
        source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/selection.fish
        source $REPO_ROOT/scripts/bootstrap/phases/windows.fish
        function _windows_refresh_path; end
        function selected_read_list; printf '%s\\n' Microsoft.VisualStudio.2022.BuildTools Rustlang.Rustup Git.Git; end
        phase_winget; echo rc=\$status" 2>&1)
    rm -rf $stub
    assert_contains 'winget could not install Rustlang.Rustup' $out; or return 1
    string match -q -- '*could not install Microsoft.VisualStudio*' $out; and begin; echo '    3010 counted as a failure'; return 1; end
    assert_contains 'rc=1' $out
end

function test_windows_wizard_runs_mise_rust_and_herdr_when_their_winget_rows_are_picked
    # Windows has no stow configs: herdr was gated on config:terminal/herdr and skipped in silence (VM, 2026-12-30).
    set -l out (fish --no-config -c "
        set -g REPO_ROOT $REPO_ROOT; set -g PROFILE windows
        source $REPO_ROOT/scripts/bootstrap/selection.fish
        set -g SELECTION_ACTIVE 1
        set -g SELECTED_IDS package:winget:jdx.mise package:winget:Rustlang.Rustup package:winget:Herdr.Herdr
        for p in mise rust herdr; selected_phase \$p; and echo run-\$p; end
        set -g SELECTED_IDS
        for p in mise rust herdr; selected_phase \$p; and echo leaked-\$p; end" 2>&1)
    assert_eq "run-mise run-rust run-herdr" "$out"
end

function test_android_sdk_is_found_on_linux_and_windows
    set -l conf $REPO_ROOT/config/shell/fish/.config/fish/conf.d/android.fish
    set -l home (mktemp -d)
    mkdir -p $home/Android/Sdk $home/win/Android/Sdk/platform-tools
    set -l linux (env -u LOCALAPPDATA HOME=$home fish --no-config -c "source $conf; echo \$ANDROID_HOME")
    # Windows: a stub cygpath maps C:\L to $home/win (-u) or C:/L (-m, what Gradle and the Tauri CLI read).
    set -l stub (mktemp -d)
    printf '#!/bin/sh\ncase "$1" in -u) echo %s/win;; -m) echo "C:/L/Android/Sdk";; esac\n' $home >$stub/cygpath
    chmod +x $stub/cygpath
    set -l win (env HOME=$home/none LOCALAPPDATA='C:\L' PATH=(string join : $stub $PATH) fish --no-config -c "source $conf; echo \$ANDROID_HOME; contains $home/win/Android/Sdk/platform-tools \$fish_user_paths; and echo on-path")
    rm -rf $home $stub
    assert_eq $home/Android/Sdk "$linux"; or return 1
    assert_eq "C:/L/Android/Sdk on-path" "$win"
end

function test_hermes_on_windows_uses_the_native_installer_and_localappdata
    # This host has hermes installed: hide it, so the install branch runs.
    set -l path
    for d in $PATH
        test -x $d/hermes; or set -a path $d
    end
    set -l out (env PATH=(string join : $path) LOCALAPPDATA=/c/Users/u/AppData/Local DOTFILES_ANSWER_hermes_source=fresh \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only hermes 2>&1)
    assert_contains 'install.ps1' $out; or return 1
    assert_contains '-NonInteractive' $out; or return 1
    assert_contains 'would run: hermes setup' $out; or return 1
    string match -q -- '*install.sh*' $out; and begin; echo '    ran the POSIX installer'; return 1; end
    return 0
end
