# dotfiles_fastfetch: each new shell shows the next anime art that fits the
# window, in order, wrapping around; no art at all when nothing fits.
set -l t (mktemp -d)
set -gx XDG_CONFIG_HOME $t/config
set -gx XDG_STATE_HOME $t/state
set -g arts $XDG_CONFIG_HOME/fastfetch/ascii
mkdir -p $arts
printf 'ab\ncd\n' >$arts/001-small.txt
printf '%s\n' (string repeat -n 60 x) >$arts/002-wide.txt
printf 'e\n' >$arts/003-tiny.txt
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/functions/dotfiles_fastfetch.fish

function fastfetch
    echo $argv
end
function fail -a why
    echo "FAIL fastfetch: $why"
    rm -rf $t
    exit 1
end
function expect -a art why
    set -l got (dotfiles_fastfetch)
    test "$got" = "--logo-type file --logo $arts/$art"; or fail "$why (got: $got)"
end

set -gx COLUMNS 110
set -gx LINES 30
expect 001-small.txt 'first art first'
expect 002-wide.txt 'second terminal gets the next art'
expect 003-tiny.txt 'third'
expect 001-small.txt 'wraps around'
set -gx COLUMNS 60
expect 003-tiny.txt 'skips arts wider than the window'
set -gx LINES 3
test (dotfiles_fastfetch) = '--logo none'; or fail 'too small for any art'
set -gx LINES 30
rm $arts/003-tiny.txt
expect 001-small.txt 'last art deleted: starts over'

# Stowed install: ~/.config holds per-file links into the repo. Arts added to
# the repo show without a restow; arts deleted there (dangling links) never do.
set -l repo $t/repo/fastfetch
mkdir -p $repo/ascii
printf '{}\n' >$repo/config.jsonc
printf 'ab\n' >$repo/ascii/a.txt
printf 'gone\n' >$repo/ascii/b.txt
rm -rf $XDG_CONFIG_HOME/fastfetch
mkdir -p $arts
ln -s $repo/config.jsonc $XDG_CONFIG_HOME/fastfetch/config.jsonc
ln -s $repo/ascii/a.txt $repo/ascii/b.txt $arts/
rm $repo/ascii/b.txt
printf 'cd\n' >$repo/ascii/c.txt
rm -f $XDG_STATE_HOME/dotfiles/fastfetch-art
set -l shown (dotfiles_fastfetch; dotfiles_fastfetch; dotfiles_fastfetch)
test "$shown" = "--logo-type file --logo $repo/ascii/a.txt --logo-type file --logo $repo/ascii/c.txt --logo-type file --logo $repo/ascii/a.txt"; or fail "repo arts, no stale links (got: $shown)"
rm -rf $t
echo DOTFILES_FASTFETCH_OK
