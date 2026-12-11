# Integration tests: run bootstrap.fish in --dry-run (no sudo, no changes).

function _boot
    fish $REPO_ROOT/bootstrap.fish $argv 2>&1
end

function test_unknown_profile_exits_2
    _boot --profile nope >/dev/null
    assert_eq 2 $status
end

function test_wsl_profile_keeps_wsl_phases
    set -l out (_boot --dry-run --profile wsl --only wslconf)
    assert_contains 'profile: wsl' $out; or return 1
    assert_contains 'Phase: /etc/wsl.conf' $out
end

function test_projects_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'projects' (opt-in: add --with projects)" $out
end

function test_only_projects_runs_projects_phase
    set -l out (_boot --dry-run --profile desktop --only projects)
    assert_contains 'Phase: projects' $out
end

function test_desktop_verify_does_not_require_sf_keychain
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains 'Phase: verification' $out; or return 1
    # The host's config.fish contains the export inside its WSL-only block, so
    # the old verify prints "ok ... present" here: any mention is the bug.
    if string match -q -- '*SF_USE_GENERIC_UNIX_KEYCHAIN*' $out
        echo '    desktop verify still checks the WSL keychain export'
        return 1
    end
end

function test_hermes_phase_is_opt_in
    set -l out (_boot --dry-run --profile desktop --only verify)
    assert_contains "phase 'hermes' (opt-in: add --with hermes)" $out
end

function test_projects_restores_bruno_from_the_dedicated_repo
    set -l out (_boot --dry-run --profile desktop --only projects)
    if not string match -q -- '*gh repo clone rafaelsm993/apis-collection */Projects/apis-collection' $out
        assert_contains 'apis-collection already cloned' $out; or return 1
    end
    if string match -q -- '*tramontina-sf-intelipost*' $out
        echo '    projects still provisions the old Intelipost worktree'
        return 1
    end

    set -l workspace $REPO_ROOT/bruno/.config/bruno/default-workspace/workspace.yml
    grep -Fxq '    path: "/mnt/FILES/Projects/apis-collection/Intelipost"' $workspace; or return 1
    grep -Fxq '    path: "/mnt/FILES/Projects/apis-collection/MarketingCloud-CurvaABC"' $workspace; or return 1
    assert_eq 2 (grep -c '^    path: ' $workspace)
end

function test_with_runs_alongside_only
    set -l out (_boot --dry-run --profile desktop --only verify --with hermes)
    assert_contains 'Phase: Hermes Agent' $out
end

function test_hermes_import_targets_root_profile
    set -l out (_boot --dry-run --force --profile desktop --only hermes)
    assert_contains 'hermes -p default import --force' $out
end
