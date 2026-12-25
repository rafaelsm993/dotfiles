# Arch Linux in WSL 2, then the dotfiles' one-line start inside it.
# Fresh unattended installs run this from first-logon.ps1. On any other Windows 11 (PowerShell as admin):
#   irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/install-wsl.ps1 | iex
$ErrorActionPreference = 'Stop'
$distro = 'archlinux'
$getSh = 'https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh'
$here = if ($PSScriptRoot) { $PSScriptRoot } else { $env:TEMP }
$init = Join-Path $here 'wsl-init.sh'
if (-not (Test-Path $init)) {
    Invoke-WebRequest 'https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/wsl-init.sh' -OutFile $init -UseBasicParsing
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

# Windows Terminal: an "Arch Linux" tab as the default, opening in your Linux home, with the
# Nerd Font so the prompt's icons render. Keeps every other setting; the old file stays as .pre-dotfiles.
$archGuid = '{6f1b8e2c-4c1e-4d7a-9a51-2f0d0f7a1a01}'
$wtDir = Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState'
$wtSettings = Join-Path $wtDir 'settings.json'
$settings = $null
if (Test-Path $wtSettings) {
    Copy-Item $wtSettings "$wtSettings.pre-dotfiles" -Force
    try { $settings = Get-Content $wtSettings -Raw | ConvertFrom-Json }
    catch { Write-Warning 'Windows Terminal settings.json has comments; set the font by hand: Settings > Profiles: Defaults > Appearance > Font face' }
} else {
    New-Item -ItemType Directory -Path $wtDir -Force | Out-Null
    $settings = [pscustomobject]@{ profiles = [pscustomobject]@{} }
}
if ($settings) {
    $profiles = $settings.profiles
    if ($profiles.PSObject.Properties.Name -notcontains 'defaults') { $profiles | Add-Member defaults ([pscustomobject]@{}) }
    if ($profiles.PSObject.Properties.Name -notcontains 'list') { $profiles | Add-Member list @() }
    $profiles.defaults | Add-Member font ([pscustomobject]@{ face = 'JetBrainsMono Nerd Font' }) -Force
    $arch = [pscustomobject]@{ guid = $archGuid; name = 'Arch Linux'; commandline = "wsl.exe -d $distro --cd ~" }
    $profiles.list = @(@($profiles.list | Where-Object { $_.guid -ne $archGuid }) + $arch)
    $settings | Add-Member defaultProfile $archGuid -Force
    [System.IO.File]::WriteAllText($wtSettings, ($settings | ConvertTo-Json -Depth 32))
}

$start = "curl -fsSL $getSh | sh"
$wezterm = Join-Path $env:ProgramFiles 'WezTerm\wezterm.exe'
# WezTerm needs a real GPU; in a VM (QEMU's virtual display) it never opens, so use Windows Terminal.
$isVm = (Get-CimInstance Win32_ComputerSystem).Manufacturer -match 'QEMU'
if ((Test-Path $wezterm) -and -not $isVm) {
    Start-Process $wezterm -ArgumentList "start -- wsl.exe -d $distro --cd ~ -- sh -c `"$start`""
} else {
    Start-Process wt.exe -ArgumentList "-p `"Arch Linux`" wsl.exe -d $distro --cd ~ -- sh -c `"$start`""
}
