# Herdr Spaces sidebar shows the active tab's branch ($branch, see herdr config.toml).
# Tab/pane focus is reported by the dotfiles.worktree-setup plugin; this hook covers
# a `git switch` typed inside a tab: when this pane's folder/branch changes, report it.
status is-interactive; or exit
function __herdr_branch_sync --on-event fish_prompt
    set -q HERDR_PANE_ID; or return
    set -l now $PWD (command git rev-parse --abbrev-ref HEAD 2>/dev/null; or echo -)
    test "$now" = "$__herdr_branch_last"; and return
    set -g __herdr_branch_last $now
    set -l work (command -s dotfiles-herdr-work); or return
    if string match -q 'MSYS_NT*' -- (uname -s)
        # Native Windows Python: MSYS2's python3 would read herdr's C:\ paths as file names.
        command -q py; or return
        py -3 (cygpath -w $work) branch --pane $HERDR_PANE_ID >/dev/null 2>&1 &
    else
        command $work branch --pane $HERDR_PANE_ID >/dev/null 2>&1 &
    end
    disown 2>/dev/null
end
