# Prompt colours follow the theme (integrations/theme/README.md). WezTerm's
# theme-sync.py writes the readable roles; re-export them only when the file
# changes. Without the file (WSL, other terminals) tokyo.omp.json falls back to
# Tokyo Night.
status is-interactive; or return

function __dotfiles_prompt_colors --on-event fish_prompt
    set -l file $XDG_RUNTIME_DIR/dotfiles-prompt.env
    if not test -r "$file"
        set -q __dotfiles_prompt_stamp; or return
        set -e __dotfiles_prompt_stamp
        for var in (set --names | string match 'DOTFILES_PROMPT_*')
            set -e $var
        end
        return
    end
    # Compare contents, not mtime: two palette changes can land in one second.
    set -l lines (string match -r '^[a-z]+=#[0-9a-fA-F]{6}$' <$file)
    test "$lines" = "$__dotfiles_prompt_stamp"; and return
    set -g __dotfiles_prompt_stamp "$lines"
    for line in $lines
        set -l pair (string split -m1 = $line)
        set -gx DOTFILES_PROMPT_(string upper $pair[1]) $pair[2]
    end
end