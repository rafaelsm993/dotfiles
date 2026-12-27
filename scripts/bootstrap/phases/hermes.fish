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
    # Native Windows Hermes keeps its data in %LOCALAPPDATA%\hermes; C:/... works for MSYS2 and for hermes.exe.
    test "$PROFILE" = windows; and set HERMES_HOME (_winpath_m $LOCALAPPDATA)/hermes

    if have hermes
        log_skip "hermes already installed: "(hermes --version 2>/dev/null)[1]
    else
        if test "$PROFILE" = windows
            # From a file, not [scriptblock]::Create(irm): that form breaks on a UTF-8 BOM (Hermes docs).
            # -NonInteractive skips the installer's setup stage; this step asks restore/fresh itself.
            run powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "\$f = Join-Path \$env:TEMP 'hermes-install.ps1'; irm https://hermes-agent.nousresearch.com/install.ps1 -OutFile \$f; & \$f -NonInteractive"; or return 1
            _windows_refresh_path
        else
            run bash -o pipefail -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'; or return 1
            fish_add_path -g $HOME/.local/bin
        end
    end

    set -l mnt (drive_mount)
    set -l zips
    test -n "$mnt"; and set zips $mnt/Backups/hermes/hermes-backup-*.zip
    # Names carry a sortable timestamp, so the last one is the newest.
    set -l newest
    set -q zips[1]; and set newest (printf '%s\n' $zips | sort)[-1]

    # Guided: restore the newest backup, another zip, or a fresh `hermes setup`.
    set -l options
    if test -n "$newest"
        set -l label (path basename $newest)(hermes_backup_date $newest)
        log_info "Newest Hermes backup on the drive: $label"
        set options restore="Restore it: $label"
    end
    set -a options zip="Restore another backup zip (type its path)" fresh="Fresh setup: hermes setup (provider, model, API keys)"
    set -l how (ask_choice hermes_source "Hermes: bring back your agent (settings, skills, sessions, logins) from a backup, or set it up fresh." $options)
    set -l asked $status
    if test $asked -eq 130
        log_warn "closed: Hermes not set up; ./bootstrap.sh --resume asks again"
        return 130
    end
    # No answer (no terminal, --dry-run): the newest backup when there is one, as before.
    test $asked -ne 0; and test -n "$newest"; and set how restore
    set -l zip $newest
    switch "$how"
        case zip
            ask_text hermes_zip "   path to the backup zip: "
            set zip (string replace -r '^~' -- $HOME "$DOTFILES_REPLY")
            if test -z "$zip"; or begin; test $DOTFILES_DRY_RUN -eq 0; and not test -f $zip; end
                log_error "no backup zip at '$zip'"
                return 1
            end
        case fresh
            log_info "Hermes setup: pick a provider and model, paste its API key."
            run hermes setup; or return 1
            configure_hermes_cli
            return $status
        case restore
        case '*'
            log_warn "no hermes-backup-*.zip in <FILES drive>/Backups/hermes - fresh Hermes, run: hermes setup"
            configure_hermes_cli
            return $status
    end
    if test -f $HERMES_HOME/.restored-from; and test "$(cat $HERMES_HOME/.restored-from)" = $zip
        log_skip "Hermes already restored from $zip"
        configure_hermes_cli
        return $status
    end
    # Never overwrite a Hermes that already holds sessions (e.g. the machine
    # the backup came from) unless --force.
    set -l dbs (path filter -f $HERMES_HOME/state.db $HERMES_HOME/profiles/*/state.db)
    if set -q dbs[1]; and not test -f $HERMES_HOME/.restored-from; and test $DOTFILES_FORCE -eq 0
        log_warn "existing Hermes data ($dbs[1]) - not importing over it; use --force to overwrite"
        configure_hermes_cli
        return $status
    end
    # -p default: once a restore wrote ~/.hermes/active_profile, plain `hermes`
    # re-homes into that profile even with HERMES_HOME at the root, and a
    # second import would nest the backup inside it.
    if run hermes -p default import --force $zip
        test $DOTFILES_DRY_RUN -eq 1; or echo $zip >$HERMES_HOME/.restored-from
        log_ok "Hermes restored from $zip"
    else
        log_error "hermes import failed for $zip"
        return 1
    end

    hermes_pick_profile; or return 1
    configure_hermes_cli
end

# " (2026-12-11 19:55)" from hermes-backup-20261211-195510.zip; nothing for other names.
function hermes_backup_date --argument-names zip
    set -l m (string match -rg 'hermes-backup-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)' -- (path basename $zip))
    set -q m[5]; and echo " ($m[1]-$m[2]-$m[3] $m[4]:$m[5])"
end

# Which restored profile plain `hermes` opens (asked after a restore).
function hermes_pick_profile
    set -l names (path basename $HERMES_HOME/profiles/*/)
    if not set -q names[1]
        return 0
    end
    set -l options default="default"
    for name in $names
        set -a options $name=$name
    end
    set -l pick (ask_choice hermes_profile "Hermes: which profile should plain 'hermes' open?" $options)
    # Closed (q) or no terminal: keep the archive's choice, else trismegistus when present.
    if test -z "$pick"
        test -s $HERMES_HOME/active_profile; and return 0
        contains trismegistus $names; or return 0
        set pick trismegistus
    end
    run hermes profile use $pick
end
