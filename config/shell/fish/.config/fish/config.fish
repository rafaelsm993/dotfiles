# Vi mode. Must be set BEFORE the CachyOS config below: it reads this variable to
# put its !!/!$ binds in insert mode; otherwise it binds `$` in normal mode and
# breaks vi's end-of-line motion.
set -g fish_key_bindings fish_vi_key_bindings
# Emacs keys from the old default mode that vi insert mode drops. Insert mode only,
# because normal mode uses ctrl-a for "increment number" and ctrl-r for redo.
bind -M insert ctrl-r history-pager
bind -M insert ctrl-f accept-autosuggestion
bind -M insert ctrl-a beginning-of-line
bind -M insert ctrl-e end-of-line

# MSYS2 (Windows): one TEMP/TMP pair for native programs. Here, not in conf.d: MSYS2's
# /etc/fish/config.fish runs after conf.d and would add the duplicates back.
__dotfiles_msys_temp

# CachyOS-specific config (skip on other distros)
if test -f /usr/share/cachyos-fish-config/cachyos-config.fish
    source /usr/share/cachyos-fish-config/cachyos-config.fish
    # CachyOS greets with fastfetch; keep that, with a cycling anime logo.
    function fish_greeting
        dotfiles_fastfetch
    end
else
    fish_add_path ~/.local/bin ~/bin
end

if command -q mise
    mise activate fish | source
end

# WSL-only fixes. The CachyOS desktop has a real keychain, and forcing the
# file-based one there breaks deploys with AuthDecryptError.
if string match -qi '*microsoft*' (cat /proc/sys/kernel/osrelease 2>/dev/null)
    # Salesforce CLI: WSL has no D-Bus secret service (libsecret/secret-tool fails with
    # "The name is not activatable"), so force the CLI's file-based keychain, which
    # decrypts auth files with ~/.sfdx/key.json instead of the OS keyring.
    set -gx SF_USE_GENERIC_UNIX_KEYCHAIN true
    set -gx SFDX_USE_GENERIC_UNIX_KEYCHAIN true
    # Salesforce CLI: `sf org login web` binds its OAuth callback server to whatever
    # "localhost" resolves to first. Under WSL2 that is IPv6 [::1], which the Windows
    # browser cannot reach through localhost-forwarding, so the redirect hangs and the
    # auth code is never redeemed -> "invalid_grant: expired authorization code".
    # Forcing IPv4 makes it bind 127.0.0.1, which Windows can reach.
    set -gx NODE_OPTIONS --dns-result-order=ipv4first
end

# oh-my-posh init fish --config 'https://raw.githubusercontent.com/JanDeDobbeleer/oh-my-posh/refs/heads/main/themes/easy-term.omp.json' | source
if command -q oh-my-posh
    oh-my-posh init fish --config "$__fish_config_dir/tokyo.omp.json" | source
end
