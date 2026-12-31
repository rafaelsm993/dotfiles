# MSYS2's /etc/fish/msys2.fish exports TMP/TEMP=/tmp plus lowercase tmp/temp (the Windows folders).
# Windows ignores case, so every native program started from here would get two TEMPs and two TMPs
# (Neovim: E685 duplicate key "TEMP" in Yazi). Keep one pair, the Windows folder: MSYS2 tools take
# the /c/ path, and MSYS2 converts TMP/TEMP to C:\… for native programs.
function __dotfiles_msys_temp
    set -q MSYSTEM; or return 0
    test -n "$temp"; and set -gx TEMP (cygpath -u $temp)
    test -n "$tmp"; and set -gx TMP (cygpath -u $tmp)
    set -e temp tmp
end
