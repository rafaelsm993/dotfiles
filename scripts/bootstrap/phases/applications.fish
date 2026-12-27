function phase_flatpak
    log_info "Phase: Flatpak apps"

    set -l apps (selected_profile_list $REPO_ROOT/scripts flatpak $PROFILE)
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

    # Flatpaks only forward the agent when their launcher had SSH_AUTH_SOCK, and
    # app launchers often do not: point git-using apps at the user agent directly.
    for app in md.obsidian.Obsidian
        contains -- $app $apps; or continue
        run flatpak override --user $app --filesystem=xdg-run/ssh-agent.socket --env=SSH_AUTH_SOCK=/run/user/(id -u)/ssh-agent.socket
    end
end

function phase_appimage
    log_info "Phase: AppImages"

    set -l dest $HOME/.local/share/applications   # .desktop files: always in home
    set -l bin $dest                              # AppImages: on the drive when mounted
    set -l root (apps_root)
    test -n "$root"; and set bin $root/AppImages
    set -l failures 0
    for line in (selected_profile_list $REPO_ROOT/scripts appimages $PROFILE)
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
            set file $present[1]
            log_skip "$name already present: "(path basename $file)
        else if test $DOTFILES_DRY_RUN -eq 1
            log_info "would download the newest $repo asset *$suffix to $bin"
        else
            # Field 2 is a GitHub owner/repo, or a vendor's own always-latest URL (Epic).
            set -l url $repo
            string match -q 'https://*' -- $repo
            or set url (retry 3 curl -fsSL "https://api.github.com/repos/$repo/releases?per_page=5" | pick_asset $suffix)
            if test -z "$url"
                log_error "$name: no release asset ending in $suffix"
                set failures (math $failures + 1)
                continue
            end
            if not mkdir -p $bin; or not retry 3 curl -fL --remove-on-error -o $file $url; or not chmod +x $file
                log_error "$name: could not install $file"
                set failures (math $failures + 1)
                continue
            end
            log_ok "$name -> $file"
        end

        if test $DOTFILES_DRY_RUN -eq 1
            log_info "would refresh $dest/$lname.desktop and its bundled icon"
            continue
        end
        if not test -x $file; or not mkdir -p $dest
            log_error "$name: $file must be executable and $dest writable"
            set failures (math $failures + 1)
            continue
        end

        set -l icon application-x-executable
        set -l icon_file $HOME/.local/share/icons/$lname-appimage.png
        if set -q f[8]; and test -n "$f[8]"; and not test -s $icon_file
            set -l scratch (mktemp -d)
            if test -n "$scratch"
                if pushd $scratch >/dev/null
                    if $file --appimage-extract $f[8] >/dev/null; and test -s squashfs-root/$f[8]
                        install -Dm0644 squashfs-root/$f[8] $icon_file
                    end
                    popd >/dev/null
                end
                rm -rf -- $scratch
            end
            test -s $icon_file; or log_warn "$name: bundled icon unavailable; using the generic icon"
        end
        test -s $icon_file; and set icon $icon_file

        # Rebuild the entry even when a previous install left the binary on the drive.
        set -l metadata
        set -q f[5]; and test -n "$f[5]"; and set -a metadata "GenericName=$f[5]"
        set -q f[6]; and test -n "$f[6]"; and set -a metadata "Comment=$f[6]"
        set -q f[7]; and test -n "$f[7]"; and set -a metadata "Keywords=$f[7]"
        # TryExec: the menu hides the entry while the drive is unplugged.
        if printf '%s\n' '[Desktop Entry]' "Name=$name" $metadata "Icon=$icon" "TryExec=$file" "Exec=\"$file\" --no-sandbox %u" \
                Terminal=false Type=Application "Categories=$categories;" >$dest/$lname.desktop
            log_ok "$name launcher -> $dest/$lname.desktop"
        else
            log_error "$name: could not write $dest/$lname.desktop"
            set failures (math $failures + 1)
        end
    end
    test $failures -eq 0
end
