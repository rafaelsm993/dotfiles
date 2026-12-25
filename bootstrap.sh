#!/bin/sh
# Minimal POSIX shim: a fresh Arch install has no fish yet.
# Installs the bare minimum, then hands off to bootstrap.fish.
#
#   ./bootstrap.sh [--dry-run] [--force] [--only PHASE] [--skip PHASE]
#
# All arguments are passed straight through to bootstrap.fish.
set -eu

DIR="$(cd "$(dirname "$0")" && pwd)"
# Read-only commands never install prerequisites or create journal directories.
case "${1-}" in
    --status) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" status "$@" ;;
    --reset) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" reset "$@" ;;
    --resume) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" resume "$@" ;;
    --sync) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" sync "$@" ;;
    --diff) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" diff "$@" ;;
    --generations) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" generations "$@" ;;
    --undo) shift; exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" undo "$@" ;;
    --help|-h)
        printf '%s\n' 'Usage: ./bootstrap.sh [--interactive [--profile desktop|wsl]]' \
            '       ./bootstrap.sh --resume | --status | --reset --confirm-reset' \
            '       ./bootstrap.sh --undo [STEP]   undo the last run of one step (no STEP: list them)' \
            '       ./bootstrap.sh --sync          pull the latest dotfiles, preview, re-run only what changed' \
            '       ./bootstrap.sh --generations   list the recorded successful runs' \
            '       ./bootstrap.sh --diff          what changed on this machine since the newest one' \
            '       ./bootstrap.sh --non-interactive [bootstrap.fish options]' \
            '       ./bootstrap.sh --dry-run [bootstrap.fish options]' \
            'No arguments opens the step-by-step wizard. Resume is always manual.'
        exit 0 ;;
esac

MODE=backend
if [ "$#" = 0 ]; then
    MODE=wizard
elif [ "$1" = --interactive ]; then
    MODE=wizard
    shift
elif [ "$1" = --non-interactive ]; then
    shift
fi
if [ "$MODE" = wizard ] && { [ ! -t 0 ] || [ ! -t 1 ]; }; then
    echo 'Setup needs a terminal. For automation, use --non-interactive or --dry-run.' >&2
    exit 2
fi

DRY_RUN=0
for arg in "$@"; do
    [ "$arg" != --dry-run ] || DRY_RUN=1
done

if [ "$(id -u)" = 0 ]; then
    echo "Do not run as root; run as your normal user." >&2
    exit 1
fi

if [ "$(uname -o 2>/dev/null)" = Msys ]; then
    # Native Windows (fish inside MSYS2): windows/bootstrap.ps1 already installed fish, python and
    # Git for Windows. There is no sudo or stow here, so skip the Arch prerequisites below.
    for cmd in fish python3; do
        if ! command -v "$cmd" >/dev/null 2>&1; then
            echo "missing $cmd: start with windows/bootstrap.ps1" >&2
            exit 1
        fi
    done
elif [ ! -f /etc/arch-release ]; then
    echo "This script targets Arch Linux." >&2
    exit 1
else
    # Only shell out to sudo/pacman when something is actually missing, so
    # re-running (and --dry-run) stays cheap and needs no password.
    missing=""
    for pkg in fish git stow python; do
        if ! pacman -Qq "$pkg" >/dev/null 2>&1; then
            missing="$missing $pkg"
        fi
    done

    if [ -n "$missing" ] && [ "$DRY_RUN" = 1 ]; then
        echo "==> Dry run: would install prerequisites:$missing"
        if ! command -v fish >/dev/null 2>&1; then
            echo "==> Install prerequisites before running the full backend preview."
            exit 0
        fi
    elif [ -n "$missing" ]; then
        echo "==> Installing bootstrap prerequisites:$missing"
        # shellcheck disable=SC2086
        sudo pacman -Syu --needed --noconfirm $missing
    else
        echo "==> Bootstrap prerequisites already present (fish, git, stow)"
    fi
fi

if [ "$MODE" = wizard ]; then
    exec /usr/bin/python3 -B "$DIR/scripts/bootstrap/setup.py" wizard "$@"
fi
echo "==> Handing off to bootstrap.fish"
exec fish "$DIR/bootstrap.fish" "$@"
