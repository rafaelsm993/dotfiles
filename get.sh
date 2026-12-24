#!/bin/sh
# One-line start on a fresh install (Arch/CachyOS, a VM, or WSL):
#
#   curl -fsSL https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh | sh
#
# 1. If the FILES data drive exists but isn't mounted, mount it (sudo once).
# 2. Use the dotfiles on that drive; else clone them from GitHub into ~/Projects.
#    A home clone moves to <drive>/Projects/dotfiles at the end of the setup, once
#    the drive mounts at boot (setup_entry.move_to_drive).
# 3. Start the guided setup (./bootstrap.sh), reading answers from the terminal.
# Arguments are passed through: ... | sh -s -- --resume
set -eu

LABEL="${DOTFILES_DRIVE_LABEL:-FILES}"
MOUNT="${DOTFILES_DRIVE_MOUNT:-/mnt/FILES}"
BY_LABEL="${DOTFILES_DEV_BY_LABEL:-/dev/disk/by-label}"
URL="${DOTFILES_REPO_URL:-https://github.com/rafaelsm993/dotfiles.git}"
CLONE="${DOTFILES_CLONE_DIR:-$HOME/Projects/dotfiles}"
TTY="${DOTFILES_TTY:-/dev/tty}"

FSTYPE="${DOTFILES_DRIVE_FSTYPE:-btrfs}"

if [ -e "$BY_LABEL/$LABEL" ] && ! mountpoint -q "$MOUNT"; then
    found="$(lsblk -no FSTYPE "$BY_LABEL/$LABEL" 2>/dev/null | head -n1)"
    if [ "$found" != "$FSTYPE" ]; then
        echo "warn: the $LABEL drive is ${found:-unformatted}, expected $FSTYPE - not using it" >&2
    else
        echo "==> Found the $LABEL drive ($FSTYPE); mounting it at $MOUNT (asks for your sudo password)"
        sudo mkdir -p "$MOUNT"
        sudo mount "LABEL=$LABEL" "$MOUNT"
        mountpoint -q "$MOUNT" || { echo "FAIL: $MOUNT is still not mounted" >&2; exit 1; }
    fi
fi

if [ -f "$MOUNT/Projects/dotfiles/bootstrap.sh" ]; then
    REPO="$MOUNT/Projects/dotfiles"
    echo "==> Using the dotfiles on the $LABEL drive: $REPO"
elif [ -f "$CLONE/bootstrap.sh" ]; then
    REPO="$CLONE"
    echo "==> Using the existing clone: $REPO"
else
    if ! command -v git >/dev/null 2>&1; then
        echo "==> Installing git"
        sudo pacman -S --needed --noconfirm git
    fi
    echo "==> No $LABEL drive found; cloning $URL"
    mkdir -p "$(dirname "$CLONE")"
    git clone "$URL" "$CLONE"
    REPO="$CLONE"
fi

# Piped through curl, stdin is the script itself: the wizard needs the terminal.
if [ ! -t 0 ] && [ -e "$TTY" ]; then
    exec sh "$REPO/bootstrap.sh" "$@" < "$TTY"
fi
exec sh "$REPO/bootstrap.sh" "$@"
