function hermes --wraps hermes --description 'Hermes; the classic CLI repaints when the theme changes'
    # Interactive shells use hermes-live (same CLI and commands, plus live skin
    # repaint); scripts and other programs get the plain launcher.
    if status is-interactive; and command -q hermes-live
        command hermes-live $argv
    else
        command hermes $argv
    end
end
