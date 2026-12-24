# Arch Linux in WSL 2, then the dotfiles' one-line start inside it.
# Fresh unattended installs run this from first-logon.ps1. On any other Windows 11 (PowerShell as admin):
#   irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/install-wsl.ps1 | iex
$ErrorActionPreference = 'Stop'
$distro = 'archlinux'
$getSh = 'https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh'
$here = if ($PSScriptRoot) { $PSScriptRoot } else { $env:TEMP }
$init = Join-Path $here 'wsl-init.sh'
if (-not (Test-Path $init)) {
    Invoke-WebRequest 'https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/wsl-init.sh' -OutFile $init
}
$user = $env:USERNAME.ToLower()

wsl.exe --update
$installed = (wsl.exe --list --quiet) -replace "`0", '' | ForEach-Object { $_.Trim() }
if ($installed -notcontains $distro) {
    wsl.exe --install $distro --no-launch
    if ($LASTEXITCODE -ne 0) { throw "wsl --install $distro failed (exit $LASTEXITCODE)" }
}
# C:\Windows\Setup\Scripts\wsl-init.sh -> /mnt/c/Windows/Setup/Scripts/wsl-init.sh
$linuxInit = '/mnt/' + $init.Substring(0, 1).ToLower() + $init.Substring(2).Replace('\', '/')
wsl.exe -d $distro -u root -- sh $linuxInit $user
if ($LASTEXITCODE -ne 0) { throw "wsl-init.sh failed (exit $LASTEXITCODE)" }
wsl.exe --terminate $distro   # restarts with /etc/wsl.conf: your user by default, systemd on

$start = "curl -fsSL $getSh | sh"
$wezterm = Join-Path $env:ProgramFiles 'WezTerm\wezterm.exe'
if (Test-Path $wezterm) {
    Start-Process $wezterm -ArgumentList "start -- wsl.exe -d $distro --cd ~ -- sh -c `"$start`""
} else {
    Start-Process wsl.exe -ArgumentList "-d $distro --cd ~ -- sh -c `"$start`""
}
