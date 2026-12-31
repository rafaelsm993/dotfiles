# MSYS2's /etc/fish/msys2.fish exports TMP/TEMP=/tmp AND lowercase tmp/temp (the Windows folders).
# Windows ignores case, so native children get duplicate keys: Neovim's jobstart(env) fails with
# E685 duplicate key "TEMP" (Yazi in Neovim, VM 2026-12-30). One pair must remain: the Windows folder.
function fail -a why
    echo "FAIL msys-temp: $why"
    exit 1
end
function cygpath # stub: only `cygpath -u C:\…` is used
    string replace -a '\\' / -- $argv[2] | string replace -r '^C:' /c
end
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/functions/__dotfiles_msys_temp.fish

# Not MSYS2 (Linux): nothing changes.
set -e MSYSTEM
set -gx TEMP /tmp
set -gx temp 'C:\Users\u\AppData\Local\Temp'
__dotfiles_msys_temp
test "$TEMP" = /tmp; and set -q temp; or fail 'changed the environment outside MSYS2'

# MSYS2: TEMP/TMP become the Windows folder (as a /c/ path) and the lowercase pair is gone.
set -gx MSYSTEM MSYS
set -gx TMP /tmp
set -gx TEMP /tmp
set -gx tmp 'C:\Users\u\AppData\Local\Temp'
set -gx temp 'C:\Users\u\AppData\Local\Temp'
__dotfiles_msys_temp
set -q tmp; and fail 'lowercase tmp still set'
set -q temp; and fail 'lowercase temp still set'
test "$TEMP" = /c/Users/u/AppData/Local/Temp; or fail "TEMP=$TEMP"
test "$TMP" = /c/Users/u/AppData/Local/Temp; or fail "TMP=$TMP"
set -qx TEMP; and set -qx TMP; or fail 'TEMP/TMP no longer exported'

# MSYS2 without the lowercase pair (a nested fish): nothing to do, nothing breaks.
set -gx TEMP /c/Users/u/AppData/Local/Temp
__dotfiles_msys_temp
test "$TEMP" = /c/Users/u/AppData/Local/Temp; or fail 'second run changed TEMP'

# config.fish must call it (after /etc/fish/config.fish ran msys2.fish; conf.d would run too early).
string match -q '__dotfiles_msys_temp' -- (string trim < $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/config.fish)
or fail 'config.fish does not call __dotfiles_msys_temp'
echo DOTFILES_MSYS_TEMP_OK
