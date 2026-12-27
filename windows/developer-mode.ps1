# Developer Mode lets a normal user create symlinks (the bootstrap's links step, MSYS2 ln -s).
# Idempotent; asks for elevation (one UAC prompt) only when it is still off.
. "$PSScriptRoot\admin.ps1"
$key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock'
if ((Get-ItemProperty $key -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense -eq 1) { exit 0 }
Invoke-AsAdmin "if (-not (Test-Path '$key')) { New-Item '$key' | Out-Null }; New-ItemProperty '$key' -Name AllowDevelopmentWithoutDevLicense -PropertyType DWord -Value 1 -Force | Out-Null"
if ((Get-ItemProperty $key -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense -ne 1) { Write-Error 'Developer Mode is still off'; exit 1 }
