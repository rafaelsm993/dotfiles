set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Phases that run only when named with --with or --only.
set -g OPT_IN_PHASES projects repos hermes loginactivate vmguest

# Order matters (both profiles):
#   stow before mise  (the mise config arrives via stow)
#   mise before npm   (node provides npm), before sfplugins (sf is a mise tool)
#   npm before herdr  (the herdr agent skill installs via npx)
#   packages before aur/flatpak/rust/services (yay, flatpak, rustup, libvirt)
#   appsdrive before flatpak/appimage (they install onto the drive)
function set_profile_vars
    switch $PROFILE
        case wsl
            # Not stowed in WSL: wezterm runs on the Windows host; hypr, noctalia,
            # uwsm, gtk, qt6ct, swash and mangohud are Wayland desktop only.
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh
            set -g PHASES packages wslconf stow mise npm sfplugins omp herdr shell git repos verify
        case desktop
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh terminal/wezterm desktop/hypr desktop/noctalia desktop/uwsm desktop/gtk desktop/qt6ct apps/swash gaming/mangohud desktop/wallpapers apps/bruno apps/hardware-hubs apps/keymap-sheet desktop/screen-themes apps/obs apps/vivaldi
            set -g PHASES packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services vmguest desktop obs vivaldi prune login loginactivate shell git projects repos hermes verify
        case '*'
            return 1
    end
end