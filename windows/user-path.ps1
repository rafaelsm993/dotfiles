# Appends the dotfiles' command folders to the END of the user PATH (safe to repeat):
#   C:\msys64\usr\bin        fish for herdr panes and popups (the Linux herdr config says just "fish")
#   %USERPROFILE%\.local\bin  dotfiles-herdr-work(.cmd), the same folder as on Linux
# At the end, so Windows' own tools (sort, find, bash = WSL) and winget's (git, python) keep priority.
$add = @('C:\msys64\usr\bin', (Join-Path $env:USERPROFILE '.local\bin'))
New-Item -ItemType Directory -Force -Path $add[1] | Out-Null
$key = Get-Item 'HKCU:\Environment'
$path = $key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
$parts = @($path -split ';' | Where-Object { $_ })
$expanded = @($parts | ForEach-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') })
$missing = @($add | Where-Object { $expanded -notcontains $_.TrimEnd('\') })
if (-not $missing) { 'user PATH already has the dotfiles folders'; return }
Set-ItemProperty -Path 'HKCU:\Environment' -Name Path -Value (($parts + $missing) -join ';') -Type ExpandString
# Tell Explorer (and so every new terminal) that the environment changed.
Add-Type -Namespace Dotfiles -Name Env -MemberDefinition @'
[DllImport("user32.dll", CharSet = CharSet.Unicode)]
public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, UIntPtr wParam, string lParam, uint flags, uint timeout, out UIntPtr result);
'@
$result = [UIntPtr]::Zero
[Dotfiles.Env]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]$result) | Out-Null
"user PATH += $($missing -join ', ')"
