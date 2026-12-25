# Read-only facts the Windows-native plan relies on (.hermes/plans/*-windows-native-dev.md, Task 0.2).
#   HOST: scp windows/probe.ps1 user@<vm>:probe.ps1; ssh user@<vm> powershell -File probe.ps1
$ErrorActionPreference = 'Continue'
function Row($name, $value) { '{0,-22} {1}' -f $name, $value }
function Source($cmd) { (Get-Command $cmd -ErrorAction SilentlyContinue).Source }
Row 'windows build'     ([Environment]::OSVersion.Version)
Row 'edition'           ((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID)
Row 'developer mode'    ((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense)
Row 'winget'            ((winget.exe --version) 2>&1)
Row 'git on PATH'       (Source git)
Row 'ssh on PATH'       (Source ssh)
Row 'ssh-agent service' ((Get-Service ssh-agent -ErrorAction SilentlyContinue).StartType)
Row 'mise config dir'   ($(if (Source mise) { (mise.exe doctor --json 2>$null | ConvertFrom-Json).dirs.config }))
Row 'msys2 fish'        (Test-Path 'C:\msys64\usr\bin\fish.exe')
Row 'New-VHD available' ([bool](Get-Command New-VHD -ErrorAction SilentlyContinue))
Row 'defender realtime' ((Get-MpPreference).DisableRealtimeMonitoring -eq $false)
Row 'wsl distros'       (((wsl.exe --list --quiet) -replace "`0", '' | Where-Object { $_.Trim() }) -join ', ')
