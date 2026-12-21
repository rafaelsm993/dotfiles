# Keep every shell on a reachable ssh-agent so the GitHub key passphrase is
# asked once per login, not on every git command. A terminal multiplexer
# (herdr) or a session started before uwsm exported SSH_AUTH_SOCK can hand
# us a dead socket; fall back to the user ssh-agent.socket in that case.
if not test -S "$SSH_AUTH_SOCK"; and test -S "$XDG_RUNTIME_DIR/ssh-agent.socket"
    set -gx SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket
end
