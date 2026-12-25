# Unit tests for scripts/lib.fish helpers.

function test_read_list_strips_comments_and_blanks
    set -l f (mktemp)
    printf '%s\n' '# header' '' '  fish  ' git >$f
    set -l got (read_list $f)
    rm -f $f
    assert_eq 2 (count $got); or return 1
    assert_eq fish $got[1]; or return 1
    assert_eq git $got[2]
end

function test_detect_profile_wsl
    set -l f (mktemp)
    echo 'Linux version 6.6.87.2-microsoft-standard-WSL2' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq wsl "$got"
end

function test_detect_profile_desktop
    set -l f (mktemp)
    echo 'Linux version 7.3.6-1-cachyos' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq desktop "$got"
end

function test_detect_profile_windows_msys2
    set -l f (mktemp)
    echo 'MSYS_NT-10.0-26300 version 3.6.5-22c95533.x86_64 (runneradmin@fv-az1234) (gcc version 15.2.0) 2026-10-01' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq windows "$got"
end

function test_profile_list_merges_shared_and_profile_files
    set -l d (mktemp -d)
    printf '%s\n' a b >$d/packages.txt
    printf '%s\n' '# desktop only' c >$d/packages-desktop.txt
    set -l got (profile_list $d packages desktop)
    rm -rf $d
    assert_eq 'a b c' "$got"
end

function test_profile_list_tolerates_missing_files
    set -l d (mktemp -d)
    printf '%s\n' a >$d/packages.txt
    set -l got (profile_list $d packages wsl)
    set -l none (profile_list $d aur wsl)
    rm -rf $d
    assert_eq a "$got"; or return 1
    assert_eq 0 (count $none)
end

function test_stow_conflicts_reports_real_files
    set -l d (mktemp -d)
    mkdir -p $d/repo/pkg/.config/app $d/home/.config/app
    echo repo >$d/repo/pkg/.config/app/conf
    echo local >$d/home/.config/app/conf
    set -l got (stow_conflicts $d/repo $d/home pkg)
    rm -rf $d
    assert_eq .config/app/conf "$got"
end

function test_stow_conflicts_empty_when_clean
    set -l d (mktemp -d)
    mkdir -p $d/repo/pkg/.config/app $d/home
    echo repo >$d/repo/pkg/.config/app/conf
    set -l got (stow_conflicts $d/repo $d/home pkg)
    rm -rf $d
    assert_eq 0 (count $got)
end

function test_mise_local_toml_renders_tools
    set -l got (mise_local_toml node=22 java=temurin-17)
    assert_eq 3 (count $got); or return 1
    assert_eq '[tools]' $got[1]; or return 1
    assert_eq 'node = "22"' $got[2]; or return 1
    assert_eq 'java = "temurin-17"' $got[3]
end

function test_pick_asset_takes_newest_matching_release
    set -l json '[{"assets":[{"name":"a.txt","browser_download_url":"u1"},{"name":"X_amd64.AppImage","browser_download_url":"u2"}]},{"assets":[{"name":"Y_amd64.AppImage","browser_download_url":"u3"}]}]'
    set -l got (echo $json | pick_asset _amd64.AppImage)
    assert_eq u2 "$got"
end

function test_apps_drive_fstab_line
    set -l got (apps_drive_fstab_line LABEL=FILES /mnt/FILES btrfs rw,relatime)
    assert_eq 'LABEL=FILES /mnt/FILES btrfs rw,relatime,nofail,x-systemd.device-timeout=5 0 0' "$got"
end

function test_retry_repeats_until_success
    set -g DOTFILES_RETRY_DELAY 0
    set -l f (mktemp)
    echo 0 >$f
    # Fails twice, then succeeds.
    retry 3 fish -c "set n (math (cat $f) + 1); echo \$n >$f; test \$n -ge 3" >/dev/null
    assert_eq 0 $status; or return 1
    assert_eq 3 (cat $f)
    rm -f $f
end

function test_retry_gives_up_after_n_attempts
    set -g DOTFILES_RETRY_DELAY 0
    retry 2 false >/dev/null 2>&1
    assert_eq 1 $status
end

function test_domain_xml_field_reads_name_and_nvram
    set -l f (mktemp)
    printf '%s\n' '<domain type="kvm">' '  <name>cachyos</name>' '  <os>' '    <nvram template="/x">/var/lib/libvirt/qemu/nvram/cachyos_VARS.fd</nvram>' '  </os>' '</domain>' >$f
    assert_eq cachyos (domain_xml_field $f name); or return 1
    assert_eq /var/lib/libvirt/qemu/nvram/cachyos_VARS.fd (domain_xml_field $f nvram)
    rm -f $f
end
