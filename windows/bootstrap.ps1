# One-line start on Windows (PowerShell, not admin):
#   irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/bootstrap.ps1 | iex
# The Windows counterpart of get.sh: installs Git + MSYS2 (fish and python for the bootstrap itself),
# clones the dotfiles to ~/Projects/dotfiles, then hands off to the same ./bootstrap.sh as on Linux.
$ErrorActionPreference = 'Stop'
foreach ($id in 'Git.Git', 'MSYS2.MSYS2') {
    winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    # 0 = installed; -1978335189 = already installed, no newer version
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget could not install $id (exit $LASTEXITCODE)" }
}
$msys = 'C:\msys64'
# MSYS2 shells inherit the Windows PATH (Git for Windows, winget tools), use the Windows home as $HOME,
# and make ln -s create real NTFS symlinks.
[Environment]::SetEnvironmentVariable('MSYS2_PATH_TYPE', 'inherit', 'User')
[Environment]::SetEnvironmentVariable('MSYS', 'winsymlinks:nativestrict', 'User')
$env:MSYS2_PATH_TYPE = 'inherit'
$env:MSYS = 'winsymlinks:nativestrict'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$bash = "$msys\usr\bin\bash.exe"
# MSYS2's first-start setup (package keyring, /dev/shm, /etc/mtab) only runs when $HOME does not exist,
# which is never true when HOME is already set (Windows sshd, some tools). Run its scripts directly;
# each one is safe to repeat.
$env:PATH = "$msys\usr\bin;$env:PATH"
& $bash -c 'for f in /etc/post-install/*.post; do . $f; done'
if (-not (Test-Path "$msys\etc\pacman.d\gnupg")) { throw 'MSYS2 first-start setup did not create its package keyring' }
$nsswitch = "$msys\etc\nsswitch.conf"
(Get-Content $nsswitch) -replace '^db_home:.*', 'db_home: windows' | Set-Content $nsswitch -Encoding ascii
# The first -Syu may only update the core and stop; the second finishes the rest.
& $bash -lc 'pacman -Syu --noconfirm'
& $bash -lc 'pacman -Syu --noconfirm'
& $bash -lc 'pacman -S --needed --noconfirm fish python jq'
if ($LASTEXITCODE -ne 0) { throw "MSYS2 packages failed (exit $LASTEXITCODE)" }
$repo = Join-Path $env:USERPROFILE 'Projects\dotfiles'   # same place as get.sh on Linux ($HOME/Projects)
if (-not (Test-Path $repo)) {
    # LF even before .gitattributes is read: Git for Windows defaults to core.autocrlf=true.
    git.exe -c core.autocrlf=false clone https://github.com/rafaelsm993/dotfiles $repo
    if ($LASTEXITCODE -ne 0) { throw 'git clone failed' }
} elseif (-not (git.exe -C $repo status --porcelain)) {
    # A rerun picks up fixes; a clone with local changes is left as it is.
    git.exe -C $repo pull --ff-only
    if ($LASTEXITCODE -ne 0) { Write-Warning "could not update $repo; using it as it is" }
} else {
    Write-Warning "$repo has local changes; using it without updating"
}
$posix = & "$msys\usr\bin\cygpath.exe" -u $repo
# irm | iex takes no arguments: set DOTFILES_BOOTSTRAP_ARGS (e.g. '--non-interactive --only winget') to pass options.
& $bash -lc "cd '$posix' && ./bootstrap.sh $env:DOTFILES_BOOTSTRAP_ARGS"
exit $LASTEXITCODE
