# Hyprland-style shortcuts on Windows through PowerToys Keyboard Manager (installed by apps.txt).
# Fresh unattended installs run this from first-logon.ps1. On any other Windows 11 (PowerShell, not admin):
#   irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/keybinds.ps1 | iex
# Shortcuts you added yourself stay; only the ones below are replaced. Old file: default.json.pre-dotfiles
#
# PowerToys stores a shortcut as virtual-key codes joined by ';' (modifiers first):
#   Win 91, Ctrl 17, Alt 18, Shift 16 (in that order), Enter 13, Esc 27, Space 32, Home 36, Left 37, Up 38, Right 39, Down 40
$ErrorActionPreference = 'Stop'

function First-Existing([string[]]$paths) { $paths | Where-Object { Test-Path $_ } | Select-Object -First 1 }

# Win+Enter opens your terminal. WezTerm needs a real GPU, so VMs (QEMU display) get Windows Terminal.
$isVm = (Get-CimInstance Win32_ComputerSystem).Manufacturer -match 'QEMU'
$wezterm = First-Existing @("$env:ProgramFiles\WezTerm\wezterm-gui.exe")
$terminal = if ($wezterm -and -not $isVm) { $wezterm } else { "$env:LOCALAPPDATA\Microsoft\WindowsApps\wt.exe" }
$browser = First-Existing @("$env:LOCALAPPDATA\Vivaldi\Application\vivaldi.exe", "$env:ProgramFiles\Vivaldi\Application\vivaldi.exe")

# Same keys as config/desktop/hypr/.config/hypr/hyprland.lua, mapped to the nearest Windows action.
$remaps = @(
    @{ from = '91;32';    to = '91;18;32' }   # Win+Space       launcher -> PowerToys Command Palette (Win+Alt+Space)
    @{ from = '91;87';    to = '18;115' }     # Win+W           close window -> Alt+F4
    @{ from = '91;16;72'; to = '91;37' }      # Win+Shift+H     window to the left half  (Win+Left)
    @{ from = '91;16;74'; to = '91;40' }      # Win+Shift+J     restore / minimise       (Win+Down)
    @{ from = '91;16;75'; to = '91;38' }      # Win+Shift+K     maximise                 (Win+Up)
    @{ from = '91;16;76'; to = '91;39' }      # Win+Shift+L     window to the right half (Win+Right)
    @{ from = '91;16;70'; to = '91;38' }      # Win+Shift+F     fullscreen -> maximise   (Win+Up)
    @{ from = '91;79';    to = '91;73' }      # Win+O           settings (Win+I)
    @{ from = '91;36';    to = '91;65' }      # Win+Home        control centre -> quick settings (Win+A)
    @{ from = '91;16;86'; to = '91;86' }      # Win+Shift+V     clipboard history (Win+V)
    # Workspaces -> virtual desktops. Win+Ctrl+arrows (the Windows default) keep working too.
    @{ from = '91;17;72'; to = '91;17;37' }   # Win+Ctrl+H      previous desktop
    @{ from = '91;17;76'; to = '91;17;39' }   # Win+Ctrl+L      next desktop
    @{ from = '91;17;78'; to = '91;17;68' }   # Win+Ctrl+N      new desktop      (Win+Ctrl+D)
    @{ from = '91;17;87'; to = '91;17;115' }  # Win+Ctrl+W      close desktop    (Win+Ctrl+F4); its windows move to the next one
)
# Already the same on Windows, nothing to do: Win+E files, Win+Tab window switcher, Win+. emoji, volume keys.
$programs = @(
    @{ from = '91;13'; path = $terminal; args = '' }                                   # Win+Enter   terminal
    @{ from = '91;27'; path = "$env:WINDIR\System32\rundll32.exe"; args = 'user32.dll,LockWorkStation' }  # Win+Esc lock
)
if ($browser) { $programs += @{ from = '91;66'; path = $browser; args = '' } }   # Win+B   browser

$dir = Join-Path $env:LOCALAPPDATA 'Microsoft\PowerToys\Keyboard Manager'
$file = Join-Path $dir 'default.json'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$config = $null
if (Test-Path $file) {
    Copy-Item $file "$file.pre-dotfiles" -Force
    $config = Get-Content $file -Raw | ConvertFrom-Json
}
if (-not $config) { $config = [pscustomobject]@{} }
foreach ($section in 'remapKeys', 'remapKeysToText', 'remapShortcuts', 'remapShortcutsToText') {
    if ($config.PSObject.Properties.Name -notcontains $section) { $config | Add-Member $section ([pscustomobject]@{}) }
}
foreach ($pair in @(@('remapKeys', 'inProcess'), @('remapKeysToText', 'inProcess'),
                    @('remapShortcuts', 'global'), @('remapShortcuts', 'appSpecific'),
                    @('remapShortcutsToText', 'global'), @('remapShortcutsToText', 'appSpecific'))) {
    $node = $config.($pair[0])
    if ($node.PSObject.Properties.Name -notcontains $pair[1]) { $node | Add-Member $pair[1] @() }
}

$ours = @($remaps.from) + @($programs.from)
$global = @($config.remapShortcuts.global | Where-Object { $_ -and $ours -notcontains $_.originalKeys })
foreach ($r in $remaps) {
    $global += [pscustomobject]@{ originalKeys = $r.from; exactMatch = $false; operationType = 0; newRemapKeys = $r.to }
}
foreach ($p in $programs) {
    # operationType 1 = run program; StartAnother (1) opens a new window each press, like on Linux.
    $global += [pscustomobject]@{
        originalKeys = $p.from; exactMatch = $false; operationType = 1; newRemapKeys = ''
        runProgramFilePath = $p.path; runProgramArgs = $p.args; runProgramStartInDir = ''
        runProgramElevationLevel = 0; runProgramAlreadyRunningAction = 1; runProgramStartWindowType = 0
    }
}
$config.remapShortcuts.global = $global
[System.IO.File]::WriteAllText($file, ($config | ConvertTo-Json -Depth 16))

$kbmSettings = Join-Path $dir 'settings.json'
if (-not (Test-Path $kbmSettings)) {
    $s = @{ name = 'Keyboard Manager'; version = '1'; properties = @{ activeConfiguration = @{ value = 'default' } } }
    [System.IO.File]::WriteAllText($kbmSettings, ($s | ConvertTo-Json -Depth 8))
}
$powertoys = First-Existing @("$env:LOCALAPPDATA\PowerToys\PowerToys.exe", "$env:ProgramFiles\PowerToys\PowerToys.exe")
if ($powertoys) {
    # Shortcuts only work while PowerToys runs; a fresh install does not start it at sign-in by itself.
    New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'PowerToys' `
        -Value "`"$powertoys`"" -PropertyType String -Force | Out-Null
    # A fresh PowerToys writes settings.json (Keyboard Manager OFF by default) only on its first start:
    # start it, wait for the file, stop it, switch the module on, start it again with the shortcuts.
    $ptSettings = Join-Path $env:LOCALAPPDATA 'Microsoft\PowerToys\settings.json'
    if (-not (Get-Process PowerToys -ErrorAction SilentlyContinue)) { Start-Process $powertoys }
    for ($i = 0; $i -lt 60 -and -not (Test-Path $ptSettings); $i++) { Start-Sleep -Milliseconds 500 }
    Get-Process PowerToys -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1
    $pt = Get-Content $ptSettings -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
    if (-not $pt) { $pt = [pscustomobject]@{} }
    if (-not $pt.enabled) { $pt | Add-Member 'enabled' ([pscustomobject]@{}) -Force }
    $pt.enabled | Add-Member 'Keyboard Manager' $true -Force
    [System.IO.File]::WriteAllText($ptSettings, ($pt | ConvertTo-Json -Depth 16))
    Start-Process $powertoys
    Write-Host "Keybinds set: $($global.Count) PowerToys shortcuts."
} else {
    Write-Warning 'PowerToys is not installed: winget install --id Microsoft.PowerToys, then run this again.'
}
