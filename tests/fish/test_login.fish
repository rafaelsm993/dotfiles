# Privileged boundaries are faked; all reads/writes target this private fixture.
set -g REAL_ROOT $DOTFILES_TEST_ROOT
set -g REPO_ROOT $REAL_ROOT
set -g PROFILE desktop
source $REAL_ROOT/scripts/lib.fish
function check -a why
    if test "$argv[2]" != yes
        echo FAIL $why
        exit 1
    end
end
check 'login phase exists' (test -f $REAL_ROOT/scripts/bootstrap/phases/login.fish; and echo yes)
set -g fixture (mktemp -d)
or exit 1
set -lx XDG_CACHE_HOME $fixture/cache
set -lx PATH $fixture/bin $PATH
set -g pin 8ba4a082409a65465b7221903e91cd4205cceb9c
mkdir -p $fixture/bin $fixture/repo/apps/screen-themes $fixture/repo/scripts $fixture/system/etc/greetd $fixture/work $fixture/cache/dotfiles/SilentSDDM/$pin/.git
printf '%s\n' '#!/bin/sh' 'exit 0' >$fixture/bin/sddm
chmod +x $fixture/bin/sddm
mkdir -p $fixture/repo/scripts/bootstrap
cp $REAL_ROOT/scripts/bootstrap/defaults.json $fixture/repo/scripts/bootstrap/
cp $REAL_ROOT/scripts/login-theme-select $fixture/repo/scripts/
printf '%s\n' 'import os,sys,pathlib' 'if os.environ.get("LOGIN_BUILD_FAIL")=="1": sys.exit(7)' 'stage=pathlib.Path(sys.argv[sys.argv.index("--stage")+1])' 'for name in ("core","anime-sea","moon-wreck","berserk","rei"):' ' p=stage/("silent-dotfiles-"+name); (p/"configs").mkdir(parents=True); (p/"Main.qml").write_text("fixture"); (p/".dotfiles-managed").write_text("8ba4a082409a65465b7221903e91cd4205cceb9c\n"); (p/"configs/dotfiles.conf").write_text("fixture"); (p/"backgrounds").mkdir(); (p/"backgrounds"/("asset.jpg" if name=="berserk" else "asset.png")).write_bytes(b"fixture")' '(stage/"silent-dotfiles-rei"/"backgrounds"/"asset.mp4").write_bytes(b"fixture")' >$fixture/repo/apps/screen-themes/build.py
# Transform only fixed filesystem boundaries in a fixture copy, never production.
string replace -a /usr/share/sddm/themes $fixture/system/themes <$REAL_ROOT/scripts/bootstrap/phases/login.fish | string replace -a /usr/local $fixture/system/local | string replace -a /etc/ $fixture/system/etc/ | string replace -a /var/lib/dotfiles-screen-themes $fixture/system/state | string replace -a /usr/lib/sddm $fixture/system/lib/sddm >$fixture/login.fish
source $fixture/login.fish; or exit 1
set -g calls
set -g fail_enable 0
function git
    if contains -- rev-parse $argv
        echo $pin
    else
        echo 'unexpected git mutation in fixture' >&2
        return 88
    end
end
function mktemp
    set -g mktemp_args $argv
    command mktemp -d "$fixture/work.XXXXXXXX"
end
function sudo
    set -ga calls (string join ' ' -- $argv)
    switch $argv[1]
        case test cp touch
            command $argv
        case install
            set -l args
            set -l skip 0
            for arg in $argv[2..]
                if test $skip -eq 1
                    set skip 0
                else if contains -- $arg -o -g
                    set skip 1
                else
                    set -a args $arg
                end
            end
            command install $args
        case rsync
            set -l args
            for arg in $argv[2..]
                if test $arg != --chown=root:root
                    set -a args $arg
                end
            end
            command rsync $args
        case fc-cache
            return 0
        case '*dotfiles-login-theme-select'
            printf '[Theme]\nCurrent=silent-dotfiles-%s\n' $argv[2] >$fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf
        case systemctl
            if contains -- --now $argv; or contains -- start $argv; or contains -- stop $argv; or contains -- restart $argv
                echo 'unsafe display-manager operation' >&2
                return 99
            end
            if contains -- enable $argv
                if contains -- sddm.service $argv; and test $fail_enable -eq 1
                    return 1
                end
                ln -sfn /usr/lib/systemd/system/$argv[-1] $fixture/system/etc/systemd/system/display-manager.service
            end
        case '*'
            echo "unexpected sudo: $argv" >&2
            return 99
    end
end
set -g DOTFILES_DRY_RUN 1
phase_login; or exit 1
phase_loginactivate; or exit 1
check 'dry run never invokes privilege boundary' (test (count $calls) -eq 0; and echo yes)
set -g DOTFILES_DRY_RUN 0
set -g PROFILE wsl
phase_login; or exit 1
phase_loginactivate; or exit 1
check 'WSL has no side effects' (test (count $calls) -eq 0; and echo yes)
set -g PROFILE desktop
set -g REPO_ROOT $fixture/repo
set -lx LOGIN_BUILD_FAIL 1
phase_login >/dev/null 2>&1
check 'failed build prevents all installation' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
set -e LOGIN_BUILD_FAIL
mkdir -p $fixture/system/themes/silent-dotfiles-berserk
phase_login >/dev/null 2>&1
check 'unmanaged destination is preserved' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
rmdir $fixture/system/themes/silent-dotfiles-berserk
set -l saved_tmpdir $TMPDIR
set -e TMPDIR
phase_login; or exit 1
set -gx TMPDIR $saved_tmpdir
check 'scratch dir never lands at filesystem root without TMPDIR' (not string match -q '/dotfiles-login*' -- $mktemp_args; and echo yes)
check 'fresh desktop uses declared Rei default' (grep -Fxq Current=silent-dotfiles-rei $fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf; and echo yes)
check 'installation never changes services' (not string match -q '*systemctl*' -- $calls; and echo yes)
printf '[Theme]\nCurrent=silent-dotfiles-berserk\n' >$fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf
phase_login; or exit 1
check 'reinstall preserves chosen preset' (grep -Fxq Current=silent-dotfiles-berserk $fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf; and echo yes)
set -g DOTFILES_SCREEN_THEME rei
phase_login; or exit 1
check 'explicit override applies Rei without activation' (grep -Fxq Current=silent-dotfiles-rei $fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf; and echo yes)
set -e DOTFILES_SCREEN_THEME
printf '[Theme]\nCurrent=foreign\n' >$fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf
set -g calls
phase_login >/dev/null 2>&1
check 'foreign selection refuses before privileged writes' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
printf '[Theme]\nCurrent=silent-dotfiles-anime-sea\n' >$fixture/system/etc/sddm.conf.d/90-dotfiles-screen-theme.conf
mkdir -p $fixture/system/etc/systemd/system
ln -s /usr/lib/systemd/system/greetd.service $fixture/system/etc/systemd/system/display-manager.service
set -l variant $fixture/system/themes/silent-dotfiles-berserk/configs/dotfiles.conf
mv $variant $variant.saved
phase_loginactivate >/dev/null 2>&1
check 'incomplete preset prevents activation' (test $status -ne 0; and not string match -q '*systemctl*' -- $calls; and echo yes)
mv $variant.saved $variant
printf '[Theme]\nCurrent=foreign\n' >$fixture/system/etc/sddm.conf.d/99-foreign.conf
phase_loginactivate >/dev/null 2>&1
check 'later config override prevents activation' (test $status -ne 0; and not string match -q '*systemctl*' -- $calls; and echo yes)
rm $fixture/system/etc/sddm.conf.d/99-foreign.conf
set -g fail_enable 1
phase_loginactivate >/dev/null 2>&1
check 'activation failure restores greetd selection' (test $status -ne 0; and string match -q '*/greetd.service' -- (readlink -f $fixture/system/etc/systemd/system/display-manager.service); and echo yes)
set -g fail_enable 0
phase_loginactivate; or exit 1
check 'explicit activation selects only next boot' (string match -q '*/sddm.service' -- (readlink -f $fixture/system/etc/systemd/system/display-manager.service); and echo yes)
set -g calls
phase_loginactivate; or exit 1
check 'activation is idempotent' (test (count $calls) -eq 1; and echo yes) # backup existence check only
rm -rf -- $fixture
echo DOTFILES_LOGIN_OK
