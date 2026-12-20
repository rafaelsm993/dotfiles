function phase_projects
    log_info "Phase: projects"

    if not have gh
        log_error "gh not installed - run the packages phase first"
        return 1
    end
    # `gh auth token` reads the stored login locally; `gh auth status` calls
    # the API and fails on a flaky connection even when logged in.
    if not gh auth token >/dev/null 2>&1
        log_error "not logged into GitHub - run: gh auth login && gh auth setup-git"
        return 1
    end

    # A4a: on the FILES drive when mounted (survives a reinstall), else home.
    set -l root $HOME/Projects
    set -l mnt (drive_mount)
    test -n "$mnt"; and set root $mnt/Projects
    run mkdir -p $root
    set -l failures 0
    for line in (read_list $REPO_ROOT/scripts/projects.txt)
        set -l f (string split '|' -- $line)
        set -l dir $root/$f[1]
        set -l repo $f[2]
        set -l tools (string split -n ' ' -- $f[3])
        set -l prep $f[4]

        if test $f[1] = (path basename $REPO_ROOT); and test (path resolve $REPO_ROOT) != (path resolve $dir)
            # Never a second copy of the repo that is running: its stow links point at it.
            log_skip "$f[1]: running from $REPO_ROOT"
            continue
        else if test -d $dir/.git
            log_skip "$f[1] already cloned"
        else if not run retry 3 gh repo clone $repo $dir
            log_error "$f[1]: clone of $repo failed"
            set failures (math $failures + 1)
            continue
        end

        # Extra branches checked out next to the clone (e.g. a branch that
        # holds a Bruno collection), so they exist whatever is checked out.
        if set -q f[5]
            for wt in (string split -n ' ' -- $f[5])
                set -l kv (string split -m1 = -- $wt)
                if test -e $root/$kv[1]
                    log_skip "worktree $kv[1] already present"
                else if not run retry 2 git -C $dir worktree add $root/$kv[1] $kv[2]
                    log_error "$f[1]: worktree $kv[1] ($kv[2]) failed"
                    set failures (math $failures + 1)
                end
            end
        end

        if test (count $tools) -gt 0
            if test $DOTFILES_DRY_RUN -eq 1
                log_info "would write $dir/mise.local.toml: $tools"
            else
                mise_local_toml $tools >$dir/mise.local.toml
                # Ignore it locally without touching the project's .gitignore.
                grep -qx mise.local.toml $dir/.git/info/exclude 2>/dev/null
                or echo mise.local.toml >>$dir/.git/info/exclude
                mise trust $dir/mise.local.toml
                mise -C $dir install
            end
        end

        # Prep runs once per clone (npm ci wipes node_modules); a marker in
        # .git records success, so a failed prep is retried on the next run.
        set -l marker $dir/.git/info/bootstrap-prepared
        if test -n "$prep"; and test -f $marker; and test $DOTFILES_FORCE -eq 0
            log_skip "$f[1]: already prepared (--force to redo)"
        else if test -n "$prep"
            # Whole command under mise, so every step sees the project's node/java.
            if run retry 2 env -C $dir mise exec -- bash -c $prep
                test $DOTFILES_DRY_RUN -eq 1; or touch $marker
                log_ok "$f[1]: $prep"
            else
                log_error "$f[1]: '$prep' failed"
                set failures (math $failures + 1)
            end
        end
    end
    test $failures -eq 0
end
