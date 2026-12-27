# Runs one PowerShell command with admin rights: directly when this shell is elevated, otherwise
# through one UAC prompt. Dot-source it:  . "$PSScriptRoot\admin.ps1"
function Invoke-AsAdmin([string]$Command) {
    $principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Invoke-Expression $Command
    } else {
        Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList '-NoProfile', '-Command', $Command
    }
}
