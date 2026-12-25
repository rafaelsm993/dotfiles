# Test VMs only (build_unattend.py --target vm --ssh-pubkey FILE): the host runs checks over SSH.
# Runs as SYSTEM from specialize.ps1. A --target pc answer file never carries this script.
# The OpenSSH.Server capability stays "InstallPending" until the next reboot, with no sshd service yet,
# so this script schedules itself at startup and finishes (service on, task removed) once sshd exists.
$dir = 'C:\Windows\Setup\Scripts'
$task = 'dotfiles-vm-ssh'
$key = (Get-Content "$dir\vm-ssh.key" -Raw).Trim()
# Members of Administrators (the VM's user is one) read their keys from here, not from ~\.ssh.
$auth = 'C:\ProgramData\ssh\administrators_authorized_keys'
New-Item -ItemType Directory -Force (Split-Path $auth) | Out-Null
Set-Content -Path $auth -Value $key -Encoding ascii
icacls $auth /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F' | Out-Null
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -PropertyType String -Force `
    -Value 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' | Out-Null
# libvirt's NAT network is an unidentified, so "Public", network; the stock sshd rule may not cover it.
if (-not (Get-NetFirewallRule -Name 'dotfiles-vm-ssh' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'dotfiles-vm-ssh' -DisplayName 'SSH for host-run checks (test VM)' -Direction Inbound `
        -Protocol TCP -LocalPort 22 -Action Allow -Profile Any | Out-Null
}

if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {
    Get-WindowsCapability -Online -Name 'OpenSSH.Server*' | Add-WindowsCapability -Online | Out-Null
}
if (Get-Service sshd -ErrorAction SilentlyContinue) {
    Set-Service sshd -StartupType Automatic
    Start-Service sshd
    Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
} elseif (-not (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)) {
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File $dir\vm-ssh.ps1"
    Register-ScheduledTask -TaskName $task -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) `
        -User 'SYSTEM' -RunLevel Highest | Out-Null
}
