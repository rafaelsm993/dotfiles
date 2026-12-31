# A validated selection is data, never sourced/evaluated as shell code.
function selection_load --argument-names file
    set -l records (/usr/bin/python3 -B $REPO_ROOT/scripts/bootstrap/setup.py export --profile $PROFILE --selection $file)
    or return 2
    set -g SELECTED_IDS
    set -g SELECTED_ROWS
    set -g STOW_PACKAGES
    for record in $records
        set -l fields (string split -m1 \t -- $record)
        switch $fields[1]
            case ID
                set -ga SELECTED_IDS $fields[2]
            case STOW
                set -ga STOW_PACKAGES $fields[2]
            case '*'
                set -ga SELECTED_ROWS $record
        end
    end
    set -g SELECTION_ACTIVE 1
end

function selected_item --argument-names identifier
    not set -q SELECTION_ACTIVE; or contains -- $identifier $SELECTED_IDS
end

# Selection is an additional restriction, never overridden by --only/--with.
function selected_phase --argument-names phase
    not set -q SELECTION_ACTIVE; and return 0
    switch $phase
        case projects
            selected_item feature:projects; or return 1
            test (count (selected_rows projects)) -gt 0
        case hermes loginactivate
            selected_item feature:$phase
        case obs
            selected_item config:apps/obs
        case vivaldi
            selected_item config:apps/vivaldi
        case login
            selected_item config:desktop/screen-themes
        case mise
            # Windows has no stow configs: mise is the winget row there.
            test "$PROFILE" = windows; and selected_item package:winget:jdx.mise; and return 0
            selected_item config:shell/mise
        case npm
            test (count (selected_rows npm-globals)) -gt 0
        case sfplugins
            test (count (selected_rows sf-plugins)) -gt 0
        case omp
            selected_item config:shell/fish
        case herdr
            test "$PROFILE" = windows; and selected_item package:winget:Herdr.Herdr; and return 0
            selected_item config:terminal/herdr
        case rust
            test "$PROFILE" = windows; and selected_item package:winget:Rustlang.Rustup; and return 0
            selected_item package:pacman:rustup
        case prune
            selected_item feature:cleanup; or return 1
            test (count (selected_rows remove-desktop)) -gt 0
        case '*'
            return 0
    end
end

function selected_rows --argument-names kind
    for row in $SELECTED_ROWS
        set -l fields (string split -m1 \t -- $row)
        if test "$fields[1]" = "$kind"
            printf '%s\n' $fields[2]
        end
    end
    return 0
end

function selected_profile_list --argument-names dir kind profile
    if set -q SELECTION_ACTIVE
        selected_rows $kind
    else
        profile_list $dir $kind $profile
    end
end

function selected_read_list --argument-names path
    if set -q SELECTION_ACTIVE
        selected_rows (path change-extension '' (path basename $path))
    else
        read_list $path
    end
end
