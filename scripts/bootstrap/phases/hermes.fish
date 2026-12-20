function configure_hermes_cli
    if test $DOTFILES_DRY_RUN -ne 1; and test "$(hermes config get display.interface)" = cli
        log_skip 'Hermes already defaults to the classic CLI'
        return 0
    end
    run hermes config set display.interface cli
end

# Opt-in (A12): install Hermes and restore the newest full backup from the
# FILES drive. The zip holds keys and logins - it is never copied into the repo.
function phase_hermes
    log_info "Phase: Hermes Agent"

    # Ignore a caller's profile-specific HERMES_HOME during install and import.
    set -lx HERMES_HOME $HOME/.hermes

    if have hermes
        log_skip "hermes already installed: "(hermes --version 2>/dev/null)[1]
    else
        run bash -o pipefail -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'; or return 1
        fish_add_path -g $HOME/.local/bin
    end

    set -l mnt (drive_mount)
    set -l zips
    test -n "$mnt"; and set zips $mnt/Backups/hermes/hermes-backup-*.zip
    if test (count $zips) -eq 0
        log_warn "no hermes-backup-*.zip in <FILES drive>/Backups/hermes - fresh Hermes, run: hermes setup"
        configure_hermes_cli
        return $status
    end
    # Names carry a sortable timestamp, so the last one is the newest.
    set -l zip (printf '%s\n' $zips | sort)[-1]
    if test -f $HOME/.hermes/.restored-from; and test "$(cat $HOME/.hermes/.restored-from)" = $zip
        log_skip "Hermes already restored from $zip"
        configure_hermes_cli
        return $status
    end
    # Never overwrite a Hermes that already holds sessions (e.g. the machine
    # the backup came from) unless --force.
    set -l dbs (path filter -f $HOME/.hermes/state.db $HOME/.hermes/profiles/*/state.db)
    if set -q dbs[1]; and not test -f $HOME/.hermes/.restored-from; and test $DOTFILES_FORCE -eq 0
        log_warn "existing Hermes data ($dbs[1]) - not importing over it; use --force to overwrite"
        configure_hermes_cli
        return $status
    end
    # -p default: once a restore wrote ~/.hermes/active_profile, plain `hermes`
    # re-homes into that profile even with HERMES_HOME at the root, and a
    # second import would nest the backup inside it.
    if run hermes -p default import --force $zip
        test $DOTFILES_DRY_RUN -eq 1; or echo $zip >$HOME/.hermes/.restored-from
        log_ok "Hermes restored from $zip"
    else
        log_error "hermes import failed for $zip"
        return 1
    end

    # Respect an active profile restored by the archive. For older archives
    # with no selector, make the user's restored profile the terminal default.
    if not test -s $HERMES_HOME/active_profile; and test -f $HERMES_HOME/profiles/trismegistus/config.yaml
        run hermes profile use trismegistus; or return 1
    end
    configure_hermes_cli
end
