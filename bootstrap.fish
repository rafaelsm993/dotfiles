#!/usr/bin/env fish
#
# Bootstrap Arch Linux from these dotfiles: a WSL dev box or the CachyOS
# Hyprland desktop.
#
#   ./bootstrap.fish [--profile wsl|desktop] [--dry-run] [--force]
#                    [--only PHASE] [--skip PHASE] [--with PHASE]
#
# The profile is auto-detected (WSL kernel -> wsl, otherwise desktop).
# Every phase is idempotent: re-running is safe and mostly a no-op.
# Nothing here hardcodes a username - the current user is detected at runtime.

set -g REPO_ROOT (realpath (dirname (status filename)))
source $REPO_ROOT/scripts/lib.fish
set -l modules $REPO_ROOT/scripts/bootstrap
for module in profiles cli run
    source $modules/$module.fish; or exit 1
end
for phase in packages storage applications dotfiles runtimes salesforce desktop obs vivaldi prune login shell projects hermes windows verify
    source $modules/phases/$phase.fish; or exit 1
end
bootstrap_parse_args $argv; or exit $status
if set -q PRINT_CATALOG_INPUTS
    printf '%s\n' profile:$PROFILE phases:$PHASES configs:$STOW_PACKAGES optins:$OPT_IN_PHASES | /usr/bin/python3 -B -c 'import json,sys; d={"profile": "", "phases":[], "configs":[], "optins":[]}; [(d.__setitem__(k,v) if k=="profile" else d[k].append(v)) for k,v in (line.rstrip().split(":",1) for line in sys.stdin)]; print(json.dumps(d))'
    exit $status
end
if not set -q SHOW_HELP
    if set -q SELECTION_FILE
        selection_load $SELECTION_FILE; or exit 2
    end
    bootstrap_run
    exit $status
end