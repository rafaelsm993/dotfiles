# First sign-in after the unattended install: per-user tweaks (Windows 10 feel), your apps, then the
# native dotfiles bootstrap (fish in MSYS2, no WSL).
# Log: C:\Windows\Setup\Scripts\first-logon.log
$dir = 'C:\Windows\Setup\Scripts'
Start-Transcript -Path "$dir\first-logon.log" -Append
# QuickEdit off for this window: one click would select text and freeze the script until Esc.
try {
    Add-Type -Namespace Dotfiles -Name Console -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int h);
[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(IntPtr h, out uint m);
[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(IntPtr h, uint m);
'@
    $in = [Dotfiles.Console]::GetStdHandle(-10); [uint32]$mode = 0
    if ([Dotfiles.Console]::GetConsoleMode($in, [ref]$mode)) {
        [void][Dotfiles.Console]::SetConsoleMode($in, (($mode -band (-bnot 0x40)) -bor 0x80))
    }
} catch { Write-Warning "QuickEdit left on: $_" }
function Set-Value($path, $name, $value, $type = 'DWord') {
    # Only create a missing key: New-Item -Force on an existing key recreates it empty.
    if (-not (Test-Path -LiteralPath $path)) { New-Item -Path $path -Force | Out-Null }
    New-ItemProperty -LiteralPath $path -Name $name -Value $value -PropertyType $type -Force | Out-Null
}
$advanced = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$content = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'

# Standard cleanup
Set-Value 'HKCU:\Software\Policies\Microsoft\Windows\Explorer' 'DisableSearchBoxSuggestions' 1   # no web results in Start
Set-Value $advanced 'Start_IrisRecommendations' 0                                                # no tips/ads in Start
Set-Value $advanced 'ShowCopilotButton' 0
Set-Value $content 'SubscribedContent-338388Enabled' 0                                           # Start suggestions
Set-Value $content 'SubscribedContent-338389Enabled' 0                                           # tips and tricks
Set-Value $content 'SystemPaneSuggestionsEnabled' 0

# Windows 10 feel: the full right-click menu (no "Show more options"), Start and taskbar on the left
reg.exe add 'HKCU\Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32' /f /ve | Out-Null
Set-Value $advanced 'TaskbarAl' 0
# Explorer: file extensions and hidden files visible, opens to This PC
Set-Value $advanced 'HideFileExt' 0
Set-Value $advanced 'Hidden' 1
Set-Value $advanced 'LaunchTo' 1
# Gaming: raw mouse (no "Enhance pointer precision"), 5x Shift does nothing, no background recording
Set-Value 'HKCU:\Control Panel\Mouse' 'MouseSpeed' '0' 'String'
Set-Value 'HKCU:\Control Panel\Mouse' 'MouseThreshold1' '0' 'String'
Set-Value 'HKCU:\Control Panel\Mouse' 'MouseThreshold2' '0' 'String'
Set-Value 'HKCU:\Control Panel\Accessibility\StickyKeys' 'Flags' '506' 'String'
Set-Value 'HKCU:\System\GameConfigStore' 'GameDVR_Enabled' 0
Set-Value 'HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR' 'AppCaptureEnabled' 0
# No nags: lock-screen tips, "welcome" pages after updates, "finish setting up your PC"
Set-Value $content 'RotatingLockScreenOverlayEnabled' 0
Set-Value $content 'SubscribedContent-338387Enabled' 0
Set-Value $content 'SubscribedContent-310093Enabled' 0
Set-Value 'HKCU:\Software\Microsoft\Windows\CurrentVersion\UserProfileEngagement' 'ScoobeSystemSettingEnabled' 0
# Dark mode for Windows and apps; no search box next to Start
$personalize = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
Set-Value $personalize 'AppsUseLightTheme' 0
Set-Value $personalize 'SystemUsesLightTheme' 0
Set-Value 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Search' 'SearchboxTaskbarMode' 0

# VMs: the SPICE guest tools (display driver + agent) make drawing, the mouse and resizing smooth.
if ((Get-CimInstance Win32_ComputerSystem).Manufacturer -match 'QEMU') {
    try {
        $spice = Join-Path $env:TEMP 'spice-guest-tools.exe'
        Invoke-WebRequest 'https://www.spice-space.org/download/windows/spice-guest-tools/spice-guest-tools-latest.exe' -OutFile $spice -UseBasicParsing
        # Trust the drivers' publisher (Red Hat) first, or Windows stops to ask "install this device
        # software?". The installer itself is unsigned, so the cert ships with the answer file.
        $cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new("$dir\redhat-drivers.cer")
        $store = [System.Security.Cryptography.X509Certificates.X509Store]::new('TrustedPublisher', 'LocalMachine')
        $store.Open('ReadWrite'); $store.Add($cert); $store.Close()
        Start-Process $spice -ArgumentList '/S' -Wait
    } catch { Write-Warning "SPICE guest tools not installed: $_" }
}

# Test VMs built with --ssh-pubkey: an SSH server for host-run checks (never on a real PC). Here, not in
# specialize: installing the OpenSSH capability there hung setup at "Installing 58%".
if (Test-Path "$dir\vm-ssh.ps1") {
    try { & "$dir\vm-ssh.ps1" } catch { Write-Warning "SSH server for host checks not set up: $_" }
}

# App Installer registers winget in the background on a fresh install: wait up to 5 minutes.
for ($i = 0; $i -lt 60 -and -not (Get-Command winget.exe -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Seconds 5 }
if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe
}
winget.exe source update --disable-interactivity
$apps = Get-Content "$dir\apps.txt" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') }
foreach ($id in $apps) {
    winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { Write-Warning "winget could not install $id (exit $LASTEXITCODE): run 'winget install --id $id' later" }
}
winget.exe uninstall --id Microsoft.OneDrive --exact --silent --disable-interactivity
& "$dir\keybinds.ps1"   # PowerToys shortcuts like the Hyprland ones
Stop-Process -Name explorer -Force   # Explorer restarts with the new menu/Start/taskbar settings

# The bootstrap wizard needs a real terminal: WezTerm, or Windows Terminal in a VM (QEMU's
# virtual display has no GPU, so WezTerm never opens there).
$bootstrap = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File $dir\bootstrap.ps1"
$wezterm = Join-Path $env:ProgramFiles 'WezTerm\wezterm.exe'
if ((Test-Path $wezterm) -and (Get-CimInstance Win32_ComputerSystem).Manufacturer -notmatch 'QEMU') {
    Start-Process $wezterm -ArgumentList "start -- $bootstrap"
} else {
    Start-Process wt.exe -ArgumentList $bootstrap
}
Stop-Transcript
Read-Host 'Windows is ready. Press Enter to close this window'
