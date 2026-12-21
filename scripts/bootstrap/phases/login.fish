function phase_login
    if set -q SELECTION_ACTIVE
        selected_phase login; or return 0
    end
    test $PROFILE = desktop; or return 0
    log_info 'Phase: login theme assets'
    set -l preset
    if set -q DOTFILES_SCREEN_THEME
        set preset $DOTFILES_SCREEN_THEME
    else if not test -f /etc/sddm.conf.d/90-dotfiles-screen-theme.conf
        set preset (/usr/bin/python3 -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["desktop"]["screen_theme"])' $REPO_ROOT/scripts/bootstrap/defaults.json)
        or return 1
    end
    if test -n "$preset"
        contains -- $preset rei anime-sea moon-wreck berserk; or return 1
        log_info "screen preset: $preset"
    end
    set -l pin 8ba4a082409a65465b7221903e91cd4205cceb9c
    if test $DOTFILES_DRY_RUN -eq 1
        log_info "would acquire SilentSDDM at $pin, build and install five managed runtime directories"
        log_info 'would install root-owned selector and Qt environment; apply declared/explicit preset or preserve existing selection'
        log_info 'display-manager activation is separate: --only loginactivate'
        return 0
    end
    set -l cachehome $HOME/.cache
    set -q XDG_CACHE_HOME; and set cachehome $XDG_CACHE_HOME
    set -l upstream $cachehome/dotfiles/SilentSDDM/$pin
    if not test -d $upstream/.git
        run mkdir -p (dirname $upstream); or return 1
        run git clone --filter=blob:none --no-checkout https://github.com/uiriansan/SilentSDDM.git $upstream; or return 1
        run git -C $upstream sparse-checkout set --no-cone '/*' '!/backgrounds/' '!/docs/'; or return 1
        run git -C $upstream fetch --depth=1 origin $pin; or return 1
        run git -C $upstream checkout --detach $pin; or return 1
    end
    if test "$(git -C $upstream rev-parse HEAD)" != $pin
        log_error 'cached SilentSDDM pin differs; refusing installation'
        return 1
    end
    set -l work (mktemp -d -t dotfiles-login.XXXXXXXX); or return 1
    /usr/bin/python3 -B $REPO_ROOT/apps/screen-themes/build.py --repo $REPO_ROOT --upstream $upstream --stage $work/themes
    or return 1 # Keep a failed scratch stage for diagnosis; never publish it.
    set -l root /usr/share/sddm/themes
    set -l names silent-dotfiles-core silent-dotfiles-anime-sea silent-dotfiles-moon-wreck silent-dotfiles-berserk silent-dotfiles-rei
    for name in $names
        set -l dest $root/$name
        if test -L $dest; or begin
                test -e $dest; and not test -f $dest/.dotfiles-managed
            end
            log_error "unmanaged or linked destination: $dest"
            return 1
        end
    end
    set -l selection /etc/sddm.conf.d/90-dotfiles-screen-theme.conf
    if test -f $selection; and not grep -Eq '^Current=silent-dotfiles-(anime-sea|moon-wreck|berserk|rei)$' $selection
        log_error 'existing selection is not a managed preset; refusing installation'
        return 1
    end
    set -l backup /var/lib/dotfiles-screen-themes/backup
    if not sudo test -f $backup/complete
        run sudo install -d -m0700 $backup; or return 1
        for original in /etc/greetd/config.toml /etc/sddm.conf /etc/sddm.conf.d /etc/systemd/system/display-manager.service
            if test -e $original; or test -L $original
                run sudo cp -a --parents -- $original $backup/; or return 1
            end
        end
        run sudo touch $backup/complete; or return 1
    end
    for name in $names
        run sudo install -d -m0755 $root/$name; or return 1
        run sudo rsync -aH --delete --chown=root:root --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r $work/themes/$name/ $root/$name/
        or return 1
    end
    if test -d $work/themes/silent-dotfiles-core/fonts
        run sudo install -d -m0755 /usr/local/share/fonts/dotfiles-silent; or return 1
        set -l fontchanges (sudo rsync -aci --chown=root:root --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r --include='*/' --include='*.ttf' --include='*.otf' --exclude='*' $work/themes/silent-dotfiles-core/fonts/ /usr/local/share/fonts/dotfiles-silent/)
        or return 1
        if test (count $fontchanges) -gt 0
            run sudo fc-cache -f /usr/local/share/fonts/dotfiles-silent; or return 1
        end
    end
    run sudo install -Dm0755 -o root -g root $REPO_ROOT/scripts/login-theme-select /usr/local/libexec/dotfiles-login-theme-select
    or return 1
    run sudo install -d -m0755 /etc/sddm.conf.d; or return 1
    printf '%s\n' '[General]' 'InputMethod=qtvirtualkeyboard' 'GreeterEnvironment=QML2_IMPORT_PATH=/usr/share/sddm/themes/silent-dotfiles-core/components/,QT_IM_MODULE=qtvirtualkeyboard' >$work/environment.conf
    run sudo install -m0644 -o root -g root $work/environment.conf /etc/sddm.conf.d/80-dotfiles-silent.conf
    or return 1
    if test -n "$preset"
        run sudo /usr/local/libexec/dotfiles-login-theme-select $preset; or return 1
    end
    rm -rf -- $work
    log_ok 'login theme assets installed; no display-manager services changed'
end

function phase_loginactivate
    if set -q SELECTION_ACTIVE
        selected_phase loginactivate; or return 0
    end
    test $PROFILE = desktop; or return 0
    log_info 'Phase: next-boot SDDM activation'
    if test $DOTFILES_DRY_RUN -eq 1
        log_info 'would validate installed themes, root backup and effective SDDM selection'
        run sudo systemctl disable greetd.service
        run sudo systemctl enable --force sddm.service
        return 0
    end
    if not command -q sddm; or not sudo test -f /var/lib/dotfiles-screen-themes/backup/complete
        log_error 'install login assets and recovery backup first'
        return 1
    end
    for name in core anime-sea moon-wreck berserk rei
        set -l folder /usr/share/sddm/themes/silent-dotfiles-$name
        if not test -f $folder/Main.qml; or not test -f $folder/.dotfiles-managed
            log_error "incomplete theme: $folder"
            return 1
        end
        if test $name != core
            set -l extension png
            test $name = berserk; and set extension jpg
            if not test -r $folder/configs/dotfiles.conf; or not test -r $folder/backgrounds/asset.$extension
                log_error "missing preset config or artwork: $folder"
                return 1
            end
            if test $name = rei; and not test -r $folder/backgrounds/asset.mp4
                log_error "missing animated background: $folder"
                return 1
            end
        end
    end
    # Main /etc/sddm.conf wins over drop-ins. Refuse any [Theme] Current there.
    if test -f /etc/sddm.conf
        /usr/bin/python3 -c 'import configparser,sys; c=configparser.ConfigParser(interpolation=None); c.read("/etc/sddm.conf"); sys.exit(1 if c.has_option("Theme","Current") else 0)'
        or begin
            log_error 'review /etc/sddm.conf Theme.Current before activation'
            return 1
        end
    end
    if not grep -Eq '^Current=silent-dotfiles-(anime-sea|moon-wreck|berserk|rei)$' /etc/sddm.conf.d/90-dotfiles-screen-theme.conf
        log_error 'no valid managed selection'
        return 1
    end
    /usr/bin/python3 -c 'import configparser,pathlib,sys; c=configparser.ConfigParser(interpolation=None); files=sorted(pathlib.Path("/usr/lib/sddm/sddm.conf.d").glob("*.conf"))+sorted(pathlib.Path("/etc/sddm.conf.d").glob("*.conf")); c.read([str(p) for p in files]+["/etc/sddm.conf"]); wanted=configparser.ConfigParser(interpolation=None); wanted.read("/etc/sddm.conf.d/90-dotfiles-screen-theme.conf"); sys.exit(0 if c.get("Theme","Current",fallback="")==wanted.get("Theme","Current") and "silent-dotfiles-core/components/" in c.get("General","GreeterEnvironment",fallback="") else 1)'
    or begin
        log_error 'a later SDDM config overrides the managed theme/environment'
        return 1
    end
    set -l manager (readlink -f /etc/systemd/system/display-manager.service)
    if string match -q '*/sddm.service' -- $manager
        log_skip 'SDDM already selected for next boot'
        return 0
    end
    if not string match -q '*/greetd.service' -- $manager
        log_error 'unexpected display manager; refusing activation'
        return 1
    end
    run sudo systemctl disable greetd.service; or return 1
    if not run sudo systemctl enable --force sddm.service
        run sudo systemctl enable --force greetd.service
        return 1
    end
    set -l selected (readlink -f /etc/systemd/system/display-manager.service)
    if not string match -q '*/sddm.service' -- $selected
        run sudo systemctl enable --force greetd.service
        log_error 'display-manager alias readback failed; restored greetd boot selection'
        return 1
    end
    log_ok 'SDDM selected for next boot; the current greetd session was not stopped'
end
