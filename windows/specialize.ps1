# Machine-wide cleanup before the first user exists. Log: C:\Windows\Setup\Scripts\specialize.log
$dir = 'C:\Windows\Setup\Scripts'
Start-Transcript -Path "$dir\specialize.log" -Append
function Set-Value($path, $name, $value, $type = 'DWord') {
    # Only create a missing key: New-Item -Force on an existing key recreates it empty.
    if (-not (Test-Path -LiteralPath $path)) { New-Item -Path $path -Force | Out-Null }
    New-ItemProperty -LiteralPath $path -Name $name -Value $value -PropertyType $type -Force | Out-Null
}

# Store apps nobody asked for: gone for every user created from now on.
$names = Get-Content "$dir\remove-appx.txt" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') }
$provisioned = Get-AppxProvisionedPackage -Online
foreach ($name in $names) {
    $provisioned | Where-Object DisplayName -eq $name | ForEach-Object {
        Remove-AppxProvisionedPackage -Online -PackageName $_.PackageName | Out-Null
        "removed $name"
    }
}
# Windows Update would bring the new Outlook and Dev Home back.
Remove-Item -Path 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\Orchestrator\UScheduler_Oobe\OutlookUpdate',
                  'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\Orchestrator\UScheduler_Oobe\DevHomeUpdate' -Force -ErrorAction SilentlyContinue

Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent' 'DisableWindowsConsumerFeatures' 1     # no auto-installed "suggested" apps
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent' 'DisableConsumerAccountStateContent' 1
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection' 'AllowTelemetry' 1                  # "required" only (Pro's minimum)
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo' 'DisabledByGroupPolicy' 1
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Dsh' 'AllowNewsAndInterests' 0                               # Widgets
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot' 'TurnOffWindowsCopilot' 1
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsAI' 'DisableAIDataAnalysis' 1                 # Recall
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Windows Search' 'DisableWebSearch' 1                 # no Bing in search
Set-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\GameDVR' 'AllowGameDVR' 0                            # no background game recording
Set-Value 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' 'HiberbootEnabled' 0            # Fast Startup off: a real shutdown

# WSL 2 needs both; the reboot after this pass turns them on.
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
# Developer Mode: a normal user can create symlinks (the bootstrap links its configs).
New-Item -Force 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' | Out-Null
New-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -Name AllowDevelopmentWithoutDevLicense -PropertyType DWord -Value 1 -Force | Out-Null
# Test VMs built with --ssh-pubkey: an SSH server for host-run checks (never on a real PC).
if (Test-Path "C:\Windows\Setup\Scripts\vm-ssh.ps1") { & "C:\Windows\Setup\Scripts\vm-ssh.ps1" }
Stop-Transcript
