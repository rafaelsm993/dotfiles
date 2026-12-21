function dotfiles_fastfetch --description 'fastfetch with the next anime art that fits the window'
    set -l config (set -q XDG_CONFIG_HOME; and echo $XDG_CONFIG_HOME; or echo ~/.config)
    set -l state (set -q XDG_STATE_HOME; and echo $XDG_STATE_HOME; or echo ~/.local/state)/dotfiles/fastfetch-art
    # Read the arts where config.jsonc really lives (the dotfiles repo when
    # stowed), so arts added there show without a restow and deleted ones
    # (dangling links in ~/.config) never do.
    set -l dir (path dirname -- (path resolve -- $config/fastfetch/config.jsonc))/ascii
    test -d $dir; or set dir $config/fastfetch/ascii
    set -l arts (path filter -f -- $dir/*.txt)

    # Start after the art shown last; a deleted or missing entry starts over.
    set -l last (cat $state 2>/dev/null)
    set -l start (contains -i -- "$last" (path basename -- $arts); or echo 0)
    set -l twice $arts $arts

    # Space beside the art: fastfetch's info block (~40 columns) and the logo
    # padding; below it: the prompt.
    set -l room_columns (math $COLUMNS - 47)
    set -l room_lines (math $LINES - 3)
    for i in (seq (math $start + 1) (math $start + (count $arts)))
        set -l art $twice[$i]
        set -l lines (string split \n -- (string trim -r -- (cat $art 2>/dev/null | string collect)))
        test (count $lines) -gt 0; or continue
        test (count $lines) -le $room_lines; or continue
        test (math max (string join , -- 0 (string length --visible -- $lines))) -le $room_columns; or continue
        mkdir -p (path dirname -- $state)
        path basename -- $art >$state
        fastfetch --logo-type file --logo $art
        return
    end
    fastfetch --logo none
end
