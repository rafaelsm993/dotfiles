set -g ONLY_PHASES
set -g SKIP_PHASES
set -g WITH_PHASES
set -g PROFILE (detect_profile)

# Phases that run only when named with --with or --only.
set -g OPT_IN_PHASES projects hermes loginactivate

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
            # uwsm, gtk, qt6ct, flameshot and mangohud are Wayland desktop only.
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr yazi hermes-live ssh
            set -g PHASES packages wslconf stow mise npm sfplugins omp herdr shell git verify
        case desktop
            set -g STOW_PACKAGES fish nvim fastfetch mise herdr yazi hermes-live ssh wezterm hypr noctalia uwsm gtk qt6ct flameshot mangohud wallpapers bruno hardware-hubs keymap-sheet screen-themes obs vivaldi
            set -g PHASES packages aur appsdrive flatpak appimage stow mise npm sfplugins omp herdr rust services desktop obs vivaldi prune login loginactivate shell git projects hermes verify
        case '*'
            return 1
    end
end