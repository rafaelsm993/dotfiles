#!/bin/sh
# Runs once as root inside a fresh Arch WSL: a sudo user named like your Windows
# user, then the dotfiles setup (get.sh) takes over in your terminal.
set -eu
user="$1"
pacman-key --init
pacman-key --populate archlinux
pacman -Syu --noconfirm --needed sudo git curl
id "$user" >/dev/null 2>&1 || useradd -m -G wheel -s /bin/bash "$user"
printf '%%wheel ALL=(ALL:ALL) ALL\n' > /etc/sudoers.d/wheel
chmod 440 /etc/sudoers.d/wheel
# The bootstrap's wslconf step rewrites this file properly later.
printf '[boot]\nsystemd=true\n\n[user]\ndefault=%s\n' "$user" > /etc/wsl.conf
echo "Pick the Linux password for $user (sudo asks for it):"
passwd "$user"
