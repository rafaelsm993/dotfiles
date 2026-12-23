set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Step order, opt-ins and dependencies are declared once in modules.toml.
function registry_list
    string split ' ' -- (/usr/bin/python3 -B $REPO_ROOT/scripts/bootstrap/registry.py $argv)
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
        case '*'
            return 1
    end
end
