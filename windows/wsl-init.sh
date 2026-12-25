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
# Exactly what the bootstrap's wslconf step writes: a different file would make it stop.
curl -fsSL -o /tmp/wsl.conf.template https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/scripts/wsl.conf.template
sed "s/__USER__/$user/" /tmp/wsl.conf.template > /etc/wsl.conf
echo "Pick the Linux password for $user (sudo asks for it):"
passwd "$user"
