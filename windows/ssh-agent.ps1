# Windows' OpenSSH agent keeps unlocked keys across reboots, so the GitHub key passphrase is asked once.
# The service ships Disabled; turning it on needs admin (one UAC prompt, only while it is off).
. "$PSScriptRoot\admin.ps1"
$svc = Get-Service ssh-agent -ErrorAction Stop
if ($svc.StartType -eq 'Automatic' -and $svc.Status -eq 'Running') { exit 0 }
Invoke-AsAdmin 'Set-Service ssh-agent -StartupType Automatic; Start-Service ssh-agent'
$svc = Get-Service ssh-agent
if ($svc.StartType -ne 'Automatic' -or $svc.Status -ne 'Running') { Write-Error 'ssh-agent is still not running'; exit 1 }
