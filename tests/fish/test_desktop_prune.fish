set -g REPO_ROOT $DOTFILES_TEST_ROOT
set -g PROFILE desktop
source $REPO_ROOT/scripts/lib.fish
set -g DOTFILES_DRY_RUN 0
set -g installed micro cachyos-micro-settings alacritty firefox meld shelly
set -g calls
set -g blocked 0
set -g extra_preview 0
function pkg_installed -a package
    contains -- $package $installed
end
function pacman
    if test $blocked -eq 1
        return 1
    end
    # -Rp --print-format %n, then package names
    printf '%s\n' $argv[4..]
    if test $extra_preview -eq 1
        echo protected-package
    end
    return 0
end
function sudo
    set -ga calls (string join ' ' -- $argv)
    set -g installed
end
function check -a why
    if test "$argv[2]" != yes
        echo FAIL $why
        exit 1
    end
end
source $REPO_ROOT/scripts/bootstrap/phases/prune.fish; or exit 1
phase_prune; or exit 1
check 'exact removal, no recursive dependency removal' (test "$calls" = 'pacman -R --noconfirm micro cachyos-micro-settings alacritty firefox meld shelly'; and echo yes)
set -g calls
phase_prune; or exit 1
check idempotent (test (count $calls) -eq 0; and echo yes)
set -g installed micro
set -g extra_preview 1
phase_prune >/dev/null 2>&1
check 'unexpected package refuses the transaction' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
set -g extra_preview 0
set -g blocked 1
phase_prune >/dev/null 2>&1
check 'dependency failure is fatal without removal' (test $status -ne 0; and test (count $calls) -eq 0; and echo yes)
set -g blocked 0
set -g DOTFILES_DRY_RUN 1
phase_prune; or exit 1
check 'dry run never calls sudo' (test (count $calls) -eq 0; and echo yes)
check 'dry run leaves packages installed' (contains micro $installed; and echo yes)
set -g calls
set -g PROFILE wsl
phase_prune; or exit 1
check 'WSL never removes desktop packages' (test (count $calls) -eq 0; and echo yes)
set -g PROFILE desktop
set -g DOTFILES_DRY_RUN 0
set -g installed flameshot
function have
    return 1
end
phase_prune >/dev/null 2>&1
check 'Flameshot retained until replacement exists' (test $status -ne 0; and test (count $calls) -eq 0; and contains flameshot $installed; and echo yes)
set -g calls
set -g installed htop flameshot-not micro
set -g list (mktemp)
printf '%s\n' htop gone >$list
set -g DOTFILES_REMOVE_LIST $list
phase_prune; or exit 1
check '--remove list replaces remove-desktop.txt, only installed names' (test "$calls" = 'pacman -R --noconfirm htop'; and echo yes)
set -e DOTFILES_REMOVE_LIST
rm -f $list
echo DOTFILES_DESKTOP_PRUNE_OK
