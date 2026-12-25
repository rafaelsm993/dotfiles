set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Step order, opt-ins and dependencies are declared once in modules.toml.
function registry_list
    # string split exits 1 when there is nothing to split (a one-step list): only python's failure counts.
    set -l out (/usr/bin/python3 -B $REPO_ROOT/scripts/bootstrap/registry.py $argv); or return 1
    string split ' ' -- $out
    return 0
end

# Phases that run only when named with --with or --only.
set -g OPT_IN_PHASES (registry_list opt-in)

function set_profile_vars
    switch $PROFILE
        case wsl
            # Not stowed in WSL: wezterm runs on the Windows host; hypr, noctalia,
            # uwsm, gtk, qt6ct, swash and mangohud are Wayland desktop only.
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh
            set -g PHASES (registry_list phases wsl)
        case desktop
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh terminal/wezterm desktop/hypr desktop/noctalia desktop/uwsm desktop/gtk desktop/qt6ct apps/swash gaming/mangohud desktop/wallpapers apps/bruno apps/hardware-hubs apps/keymap-sheet desktop/screen-themes apps/obs apps/vivaldi
            set -g PHASES (registry_list phases desktop)
        case windows
            # No stow on Windows: the links step reads scripts/links-windows.txt.
            # fish in MSYS2 drives native Windows tools (docs/WINDOWS-NATIVE.md).
            set -g STOW_PACKAGES
            set -g PHASES (registry_list phases windows)
        case '*'
            return 1
    end
end
