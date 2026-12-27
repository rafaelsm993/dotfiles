# Windows setup: fewer wizard pages, your repos, herdr + nvim in Windows Terminal

> **Execution:** inline, in the foreground, one wave at a time. The gate `./tests/run_all.sh` must be green
> before every hand-off. The agent never commits, pushes or runs `sudo`: it lists the files and the user commits.
> Each wave stops at its hand-off and waits for the user's "go". Label every command **HOST**, **VM-PS** or
> **VM-FISH**. TDD: write the test, run it, see it fail for the stated reason, then implement.
> Never `git add -A`, `git stash` or `git checkout`.

**Goal:** On Windows, the bootstrap wizard shows only pages with something to choose (no wallpaper/theme page),
clones your public and private GitHub repos into `C:\Users\<you>\Projects`, leaves a Windows Terminal
profile where fish, nvim and herdr work, and gives fish the same tools as Linux: mise (node, java), npm
globals, Salesforce CLI + plugins, Claude Code/Copilot, Rust + Tauri (desktop and Android) and, opt-in, Hermes.

**Architecture:** Three small changes to the existing engine (fish inside MSYS2 driving native Windows tools):
1. The wizard skips every page between Welcome and Review that has nothing to toggle, and the Appearance page
   (login-screen/wallpaper themes) has rows only on the `desktop` profile.
2. The existing `projects` (public repos from `scripts/projects.txt`), `git` (GitHub SSH key + git identity)
   and `repos` (your repos, private too, picked after the GitHub CLI sign-in) steps join the `windows` profile,
   same SSH flow as Linux. The Linux-only bits of `git` get Windows equivalents: Windows' own `ssh-agent`
   service instead of systemd (keys stay unlocked across reboots), Git for Windows pointed at that OpenSSH,
   and an NTFS permission fix for the key file.
3. herdr comes from winget (`Herdr.Herdr`), its config file is linked like the other configs, and a Windows
   Terminal fragment adds a "Fish (dotfiles)" profile (Tokyo Night, Nerd Font). A small script makes it the
   default profile and frees Ctrl+V for nvim.

**Tech stack:** fish 4.9 (MSYS2), Python 3.15 (MSYS2), curses wizard (`scripts/bootstrap/setup_ui.py`),
winget, GitHub CLI, Windows Terminal 1.25 JSON fragments, Python `unittest`, the fish test runner `tests/run.fish`.

---

## 0. Decisions

| # | Decision | Status |
|---|---|---|
| D1 | "Steps that don't need any selection" means **wizard pages** with nothing to toggle: on Windows that's Platform (all 13 tools are required), Applications, Configurations, Appearance and Remove apps. They're skipped; Review still lists every tool that will install. | assumed from the request |
| D2 | "No need for wallpapers" means the **Appearance** page (`rei`, `anime-sea`, `moon-wreck`, `berserk`: login-screen and wallpaper presets). It shows rows only on `desktop`; on `windows` and `wsl` it is empty and so skipped by D1. | assumed from the request |
| D3 | Public repos: the default clones come from `scripts/projects.txt` (user rule: "make the default clones by the txt we have"). Private repos: picked **after** the GitHub CLI sign-in (user rule: "for private repo make it after gh auth"). Nothing private is written into this public repo. | user rule |
| D4 | On Windows, private repos clone **over an SSH key, like Linux**: the `git` step (restore/import/create the GitHub key, `ssh -T` check, git identity) runs on Windows too, with Windows' `ssh-agent` service (enabled once, one UAC prompt). `github_repos.py` is unchanged: GitHub CLI signs in only to list your repos. | user, 2026-12-26 |
| D5 | Windows Terminal: the new "Fish (dotfiles)" profile becomes the **default profile**, and **Ctrl+V is unbound** so nvim's visual-block mode receives it (paste stays on Ctrl+Shift+V). | user, 2026-12-26 |
| D9 | Tauri prerequisites (VS Build Tools 2022 + C++ workload, rustup, WebView2) are **always installed** on Windows. | user, 2026-12-26 |
| D10 | Hermes on Windows is **offered, off by default**, like the desktop. Native installer (`install.ps1`), data in `%LOCALAPPDATA%\hermes`. No FILES drive: restore a zip you point to, or a fresh setup. | user, 2026-12-26 |
| D11 | Tauri **Android** is in scope: Android Studio from winget, SDK/NDK from its first-run wizard (same as Linux, where `android-studio` is an AUR row and the SDK comes from its first run), `conf.d/android.fish` finds the Windows SDK path. | user, 2026-12-26 |
| D12 | A step whose `owner` (the catalog item that gates it) **doesn't exist in this profile's catalog** is not gated by it. Today `mise` is owned by `config:shell/mise` and `rust` by `package:pacman:rustup`; neither id exists on Windows, so both would be skipped forever. Same rule for `requires` on items: drop a requirement whose id isn't in the catalog. | my addition |
| D8 | The two Windows scripts that need admin (`developer-mode.ps1`, new `ssh-agent.ps1`) share one helper, `windows/admin.ps1` (`Invoke-AsAdmin`): two consumers justify it. | my addition |
| D6 | herdr's `dotfiles-herdr-work` keybindings (prefix+t, prefix+c, prefix+shift+n) are **out of scope**: it's a Python script launched through `cmd.exe` on Windows. Wave E checks them, and the result is recorded. Panes, splits, lazygit and yazi keys are in scope. | my addition |
| D7 | The JetBrainsMono Nerd Font joins `scripts/winget-dev.txt`, so a machine set up only with the one-liner (no unattended install) still gets icons in nvim and the prompt. | my addition |

## 1. Current context (read 2026-12-26, HEAD `02408c3`)

- **Pending, uncommitted fix batch:** `scripts/bootstrap/phases/verify.fish`, `scripts/bootstrap/phases/windows.fish`,
  `scripts/bootstrap/run.fish`, `scripts/bootstrap/setup_state.py`, `tests/python/test_setup_state.py`,
  `tests/test_bootstrap.fish`. Task 0 has the user commit these first. Last gate: fish 74, Python 569.
- **Wizard pages** (`scripts/bootstrap/setup_ui.py:11`): `PAGES = ('Welcome', 'Platform and tools', 'Applications',
  'Configurations', 'Projects', 'Appearance', 'Remove apps and extras', 'Review')`. `rows()` (line 238) builds each page;
  `key()` (line 322) moves with `self.page += 1` (line 374) and `self.page -= 1` (line 350), and `action:back`
  sets `self.page = 1` (line 379).
- **Seen live in the win11 VM:** pages 2/8 (13 required tools only), 3/8, 4/8, 5/8 empty; 6/8 the four themes;
  7/8 "Nothing to remove"; 8/8 Review lists the 13 winget packages.
- **Steps** (`scripts/bootstrap/modules.toml`): `projects` has `profiles = ["desktop"]` and `depends = ["mise"]`;
  `git` has `profiles = ["desktop", "wsl"]`; `repos` has `profiles = ["desktop", "wsl"]`, `owner = "feature:repos"`,
  `depends = ["packages", "git"]`. `setup_tasks.build_tasks` (line 439) keeps only dependencies present in the run,
  so `mise`/`packages` missing on Windows are dropped, not blockers. Windows order after the change:
  `winget links projects git repos verify`.
- **`github_ssh`** (`scripts/bootstrap/phases/shell.fish:114`) restores the key from the FILES drive (or
  `DOTFILES_SSH_BACKUP`), imports a file, or creates one; adds GitHub's host keys; sets `pushInsteadOf`; then
  runs `systemctl --user enable --now ssh-agent.socket` (line 172), `github_ssh_agent` (a Unix socket), the
  desktop-only keyring, and `github_ssh_check` (`ssh -T`, `ssh-add` on demand). On Windows, `systemctl` and the
  socket don't exist; Windows OpenSSH's agent is a service (Disabled out of the box, probe §1.1 of the native
  plan) reached through a named pipe; Git for Windows uses its bundled ssh unless `core.sshCommand` says otherwise;
  MSYS2's `chmod` doesn't change NTFS ACLs, and Windows OpenSSH refuses a private key other accounts can read.
- `config/shell/ssh/.ssh/config` holds only the `Host github.com` block (IdentityFile `~/.ssh/id_ed25519_github`,
  `AddKeysToAgent yes`), which Windows OpenSSH reads from `%USERPROFILE%\.ssh\config`.
- **Duplicate test:** `tests/test_bootstrap.fish` defines `test_links_phase_links_configs_where_windows_apps_read_them`
  twice (lines 395 and 430). fish keeps the later one, so the first (which asserts a marker the dry run never
  prints) is dead code. Task A0 deletes it.
- **`phase_projects`** (`scripts/bootstrap/phases/projects.fish:1`) clones public rows over HTTPS into
  `$HOME/Projects` (or the FILES drive); the `dotfiles` row is skipped because the running checkout is already
  `$HOME/Projects/dotfiles`. All rows have empty tool/prep columns, so mise is never called.
- **`drive_mount`** (`scripts/bootstrap/phases/storage.fish:3`) calls `mountpoint`, which MSYS2 doesn't have.
- **`github_repos.py`** (`scripts/bootstrap/github_repos.py`) clones over the SSH key (`git@github.com:...`),
  needs `~/.ssh/id_ed25519_github`, and uses `gh` only to list repos. It stays as it is; `phase_repos`
  (`projects.fish:80`) runs it with `/usr/bin/python3` (present in MSYS2).
- **MSYS2 has no `git` or `ssh`:** fish uses Git for Windows (`/c/Program Files/Git/cmd/git`) and Windows OpenSSH.
- **herdr:** native Windows build, GA (herdr.dev/tui/docs/windows-beta). winget ID `Herdr.Herdr` 0.9.5 (checked
  with `winget search herdr` in the VM). Windows config path: `%APPDATA%\herdr\config.toml` (herdr docs). Custom
  key commands run through `cmd.exe /d /c` on Windows. The repo config (`config/terminal/herdr/.config/herdr/config.toml`)
  has `default_shell = "fish"`, `onboarding = false`, prefix `ctrl+space`, and one command `exec fish` (line 115),
  which `cmd.exe` can't run.
- **Windows Terminal** 1.25.3551 is installed in the VM; the folder `%LOCALAPPDATA%\Microsoft\Windows Terminal\Fragments`
  does not exist yet. Fragments may add **profiles and color schemes only** (Microsoft Learn, "JSON fragment
  extensions"); the default profile and key unbinding live in `settings.json`. Documented unbind form:
  `{"id": "unbound", "keys": "ctrl+v"}` in `keybindings`.
- Profile GUID for app `dotfiles`, profile `Fish (dotfiles)`, computed with Microsoft's documented uuid5 recipe
  (recipe sanity-checked against its 'Git Bash' example, `{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}`):
  **`{9a0e6597-5e55-5cc8-b8aa-d697305da746}`**.

## 2. Test-count ledger (gate after each wave)

| After | fish (`# pass`) | Python (`Ran N tests`) | New tests |
|---|---|---|---|
| Task 0 (baseline) | 74 | 569 | none |
| Wave A | 76 | 572 | fish +2 (drive_mount, git on windows); Python +3 (windows catalog, admin helper, ssh-agent script). The duplicate links test removed in A0 was never counted. |
| Wave B | 76 | 575 | Python +3 (EmptyPages) |
| Wave C | 76 | 576 | Python +1 (herdr link and commands) |
| Wave D | 76 | 580 | Python +4 (fragment, 3 × wt-settings) |
| Wave F | 77 | 583 | fish +1 (mise shims phase); Python +3 (owner rule, catalog requires rule, windows sf/npm rows) |
| Wave G | 78 | 584 | fish +1 (winget override rows); Python +1 (tauri rows always required) |
| Wave H | 79 | 585 | fish +1 (hermes on windows); Python +1 (hermes offered off) |

If a gate shows a different count, recount the tests in this plan before you change code.

Gate command (**HOST**), used everywhere below:
```
./tests/run_all.sh > "$TMPDIR/g.log" 2>&1; echo GATE_EXIT=$?; grep -aE '^FAIL|^ERROR|# pass|Ran [0-9]+|FAILED|^OK' "$TMPDIR/g.log"
```

---

## Task 0: Commit the pending fixes (user)

**HOST** (user):
```
git add scripts/bootstrap/phases/verify.fish scripts/bootstrap/phases/windows.fish scripts/bootstrap/run.fish scripts/bootstrap/setup_state.py tests/python/test_setup_state.py tests/test_bootstrap.fish
git commit -m "windows: journal accepts the windows profile, verify checks only windows tools"
git push
```
Then run the gate. Expected: `GATE_EXIT=0`, `# pass 74, fail 0`, `Ran 569 tests`, `OK (skipped=1)`.

---

## Wave A: public and private repos on Windows (SSH, like Linux)

### Task A0: remove the dead duplicate links test

**Files:** Modify `tests/test_bootstrap.fish`.

Delete the **first** `function test_links_phase_links_configs_where_windows_apps_read_them` (line 395, the one
that starts with `set -l home (mktemp -d)` and ends with `assert_contains 'AllowDevelopmentWithoutDevLicense' $out`)
and its `end`. Keep the second one (the one that runs with `USERPROFILE=/c/Users/u`).
Run the gate. Expected: unchanged, fish `# pass 74`.

### Task A1: `projects`, `git` and `repos` join the windows profile

**Files:** Modify `scripts/bootstrap/modules.toml`, `tests/python/test_registry.py`, `tests/python/test_guided_setup.py`, `tests/python/test_github_repos.py`.

**Step 1 (RED).** In `tests/python/test_registry.py`:
- Under the `WSL = ...` line (line 17) add:
  ```python
  WINDOWS = 'winget links projects git repos verify'.split()
  ```
- In `test_phase_order_per_profile_is_unchanged`, add the line `self.assertEqual(self.reg.phases('windows'), WINDOWS)`.
- In `test_every_dependency_runs_earlier_in_every_profile`, change `for profile in ('desktop', 'wsl'):` to `for profile in ('desktop', 'wsl', 'windows'):`.

Both are edits to existing tests, not new tests.

In `tests/python/test_guided_setup.py`, add to `class WindowsCatalog` (line 64):
```python
    def test_windows_offers_public_projects_and_your_repos(self):
        ids = {item['id'] for item in setup.catalog(ROOT, 'windows')}
        for identifier in ('feature:projects', 'project:sf-neovim-dx', 'project:tauri-app', 'feature:repos'):
            self.assertIn(identifier, ids)
```
In `tests/python/test_github_repos.py`, `test_catalog_offers_your_repos_by_default` (line 204): change `for profile in ('desktop', 'wsl'):` to `for profile in ('desktop', 'wsl', 'windows'):`.

**Step 2.** Run **HOST** `cd tests/python && python3 -m unittest test_registry test_guided_setup test_github_repos 2>&1 | grep -E '^(FAIL|ERROR)|^Ran|FAILED|^OK'`.
Expected: FAIL `test_phase_order_per_profile_is_unchanged` (`['winget', 'links', 'verify']` != WINDOWS), FAIL
`test_windows_offers_public_projects_and_your_repos`, and a `StopIteration` ERROR in `test_catalog_offers_your_repos_by_default`.

**Step 3 (GREEN).** In `scripts/bootstrap/modules.toml`:
- In the `id = "projects"` block, change `profiles = ["desktop"]` to `profiles = ["desktop", "windows"]`.
- In the `id = "git"` block, change `profiles = ["desktop", "wsl"]` to `profiles = ["desktop", "wsl", "windows"]`.
- In the `id = "repos"` block, change `profiles = ["desktop", "wsl"]` to `profiles = ["desktop", "wsl", "windows"]`.

**Step 4.** Rerun the Step 2 command. Expected: `OK`.

### Task A2: `drive_mount` stays quiet without `mountpoint`

**Files:** Modify `scripts/bootstrap/phases/storage.fish:3`, `tests/test_bootstrap.fish`.

**Step 1 (RED).** Append to `tests/test_bootstrap.fish`:
```fish
function test_drive_mount_is_empty_where_mountpoint_does_not_exist
    # MSYS2 has no mountpoint(1): the FILES drive check must report no drive, silently.
    set -l empty (mktemp -d)
    ln -s (command -v cat) $empty/cat
    set -l out (fish --no-config -c "set -g REPO_ROOT $REPO_ROOT; source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/phases/storage.fish; set -gx PATH $empty; drive_mount; echo rc=\$status" 2>&1)
    rm -rf $empty
    test "$out" = rc=0; or begin; echo "    got: $out"; return 1; end
end
```
**Step 2.** Run the gate. Expected: `FAIL test_drive_mount_is_empty_where_mountpoint_does_not_exist`, with
`got:` showing fish's `Unknown command: mountpoint`.

**Step 3 (GREEN).** In `scripts/bootstrap/phases/storage.fish`, make the first line of `function drive_mount`:
```fish
    type -q mountpoint; or return 0   # MSYS2 (windows profile): no mountpoint(1) and no FILES drive
```
**Step 4.** Run the gate. Expected: fish `# pass 75, fail 0`.

### Task A3: one admin helper; turn on Windows' ssh-agent

**Files:** Create `windows/admin.ps1`, `windows/ssh-agent.ps1`; replace `windows/developer-mode.ps1`; modify `tests/python/test_windows_unattend.py`.

**Step 1 (RED).** In `tests/python/test_windows_unattend.py`, replace `test_windows_gets_developer_mode_for_config_symlinks`
(line 151) with these three tests:
```python
    def test_windows_gets_developer_mode_for_config_symlinks(self):
        # MSYS=winsymlinks:nativestrict needs it: without it a normal (non-elevated) user cannot ln -s.
        marker = 'AllowDevelopmentWithoutDevLicense'
        self.assertIn(marker, (WIN / 'specialize.ps1').read_text())
        script = (WIN / 'developer-mode.ps1').read_text()
        for text in (marker, 'admin.ps1', 'Invoke-AsAdmin'):
            self.assertIn(text, script)

    def test_one_helper_asks_for_admin_rights(self):
        admin = (WIN / 'admin.ps1').read_text()
        for text in ('function Invoke-AsAdmin', '-Verb RunAs', 'WindowsBuiltInRole]::Administrator'):
            self.assertIn(text, admin)

    def test_ssh_agent_is_turned_on_once_and_survives_reboots(self):
        script = (WIN / 'ssh-agent.ps1').read_text()
        for text in ('admin.ps1', 'Invoke-AsAdmin', 'Set-Service ssh-agent -StartupType Automatic', 'Start-Service ssh-agent'):
            self.assertIn(text, script)
```
**Step 2.** Run **HOST** `cd tests/python && python3 -m unittest test_windows_unattend 2>&1 | grep -E '^(FAIL|ERROR)|^Ran|FAILED|^OK'`.
Expected: 1 FAIL (`admin.ps1` not in developer-mode.ps1) and 2 ERRORs (`FileNotFoundError` for `admin.ps1`, `ssh-agent.ps1`).

**Step 3 (GREEN).** Create `windows/admin.ps1`:
```powershell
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
```
Replace the whole of `windows/developer-mode.ps1` with:
```powershell
# Developer Mode lets a normal user create symlinks (the bootstrap's links step, MSYS2 ln -s).
# Idempotent; asks for elevation (one UAC prompt) only when it is still off.
. "$PSScriptRoot\admin.ps1"
$key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock'
if ((Get-ItemProperty $key -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense -eq 1) { exit 0 }
Invoke-AsAdmin "if (-not (Test-Path '$key')) { New-Item '$key' | Out-Null }; New-ItemProperty '$key' -Name AllowDevelopmentWithoutDevLicense -PropertyType DWord -Value 1 -Force | Out-Null"
if ((Get-ItemProperty $key -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense -ne 1) { Write-Error 'Developer Mode is still off'; exit 1 }
```
Create `windows/ssh-agent.ps1`:
```powershell
# Windows' OpenSSH agent keeps unlocked keys across reboots, so the GitHub key passphrase is asked once.
# The service ships Disabled; turning it on needs admin (one UAC prompt, only while it is off).
. "$PSScriptRoot\admin.ps1"
$svc = Get-Service ssh-agent -ErrorAction Stop
if ($svc.StartType -eq 'Automatic' -and $svc.Status -eq 'Running') { exit 0 }
Invoke-AsAdmin 'Set-Service ssh-agent -StartupType Automatic; Start-Service ssh-agent'
$svc = Get-Service ssh-agent
if ($svc.StartType -ne 'Automatic' -or $svc.Status -ne 'Running') { Write-Error 'ssh-agent is still not running'; exit 1 }
```
**Step 4.** Rerun the Step 2 command. Expected: `OK`. `test_developer_mode_never_recreates_the_appmodelunlock_key`
must still pass (the new file has no `New-Item -Force`).

### Task A4: the `git` step on Windows

**Files:** Modify `scripts/bootstrap/phases/shell.fish` (`github_ssh`, `github_ssh_agent`, `github_ssh_create`),
`scripts/bootstrap/phases/windows.fish`, `scripts/links-windows.txt`, `tests/test_bootstrap.fish`.

**Step 1 (RED).** Append to `tests/test_bootstrap.fish`:
```fish
function test_git_phase_on_windows_uses_the_windows_ssh_agent
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only git 2>&1)
    rm -rf $backup
    assert_contains "install -D -m 600 $backup/id_ed25519_github $HOME/.ssh/id_ed25519_github" $out; or return 1
    # Windows OpenSSH refuses a key other accounts can read; MSYS2's chmod doesn't touch NTFS ACLs.
    assert_contains 'icacls.exe' $out; or return 1
    assert_contains 'windows/ssh-agent.ps1' $out; or return 1
    # Git for Windows must use Windows' OpenSSH (and so its agent), not its bundled ssh.
    assert_contains 'git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe' $out; or return 1
    assert_contains 'ssh -T git@github.com' $out; or return 1
    for linux in systemctl dotfiles-ssh-keys
        string match -q -- "*$linux*" $out; and begin; echo "    $linux ran on windows"; return 1; end
    end
    return 0
end
```
In the remaining `test_links_phase_links_configs_where_windows_apps_read_them`, insert **before** its last line
(the yazi `assert_contains`):
```fish
    assert_contains "ln -sfn $REPO_ROOT/config/shell/ssh/.ssh/config /c/Users/u/.ssh/config" $out; or return 1
```
**Step 2.** Run the gate. Expected: `FAIL test_git_phase_on_windows_uses_the_windows_ssh_agent` (`icacls.exe`
missing) and `FAIL test_links_phase_links_configs_where_windows_apps_read_them`.

**Step 3 (GREEN).**

a) `scripts/bootstrap/phases/windows.fish`, append:
```fish
# Windows OpenSSH refuses a private key that other accounts can read, and MSYS2's chmod doesn't change
# NTFS ACLs: give the key to you alone. No-op on Linux profiles.
function _windows_key_acl --argument-names key
    test "$PROFILE" = windows; or return 0
    run icacls.exe (_winpath_w $key) /inheritance:r /grant:r (whoami):F
end
```
b) `scripts/bootstrap/phases/shell.fish`, `github_ssh`:
- Right after the key block's closing `end` (line 156, after the `if test -f $key ... else ... end` chain), add:
  ```fish
      if test -f $key; or test $DOTFILES_DRY_RUN -eq 1
          _windows_key_acl $key
      end
  ```
- Replace
  ```fish
      # An agent to unlock a passphrase key into (WSL runs systemd too); the login keyring is desktop-only.
      run systemctl --user enable --now ssh-agent.socket
  ```
  with
  ```fish
      if test "$PROFILE" = windows
          # Windows' own agent: a service whose unlocked keys survive reboots (passphrase once).
          run powershell.exe -NoProfile -ExecutionPolicy Bypass -File (_winpath_w $REPO_ROOT/windows/ssh-agent.ps1); or return 1
          # Git for Windows ships its own ssh, which can't see that agent.
          run git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe
      else
          # An agent to unlock a passphrase key into (WSL runs systemd too); the login keyring is desktop-only.
          run systemctl --user enable --now ssh-agent.socket
      end
  ```
c) `github_ssh_agent`: make its first line
```fish
    test "$PROFILE" = windows; and begin; set -e SSH_AUTH_SOCK; return 0; end   # named pipe, no socket
```
d) `github_ssh_create`, inside `if test $DOTFILES_DRY_RUN -eq 0`, after the `xdg-open` block, add:
```fish
        if have clip.exe
            clip.exe <$key.pub; and log_ok "copied to the clipboard"
            powershell.exe -NoProfile -Command Start-Process https://github.com/settings/ssh/new
        end
```
e) Append to `scripts/links-windows.txt`:
```
config/shell/ssh/.ssh/config               | %USERPROFILE%/.ssh/config
```
**Step 4.** Run the gate. Expected: `GATE_EXIT=0`, fish `# pass 76, fail 0`, `Ran 572 tests`, `OK (skipped=1)`.
The desktop and WSL git tests (`test_git_phase_restores_github_ssh_key_from_the_drive`,
`test_git_phase_on_wsl_starts_the_ssh_agent_too`) must still pass unchanged.

**Wave A hand-off:** the user commits `scripts/bootstrap/modules.toml scripts/bootstrap/phases/storage.fish
scripts/bootstrap/phases/shell.fish scripts/bootstrap/phases/windows.fish scripts/links-windows.txt
windows/admin.ps1 windows/ssh-agent.ps1 windows/developer-mode.ps1 tests/test_bootstrap.fish
tests/python/test_registry.py tests/python/test_guided_setup.py tests/python/test_github_repos.py
tests/python/test_windows_unattend.py`.

---

## Wave B: the wizard shows only pages with a choice

### Task B1: skip empty pages; no themes off the desktop

**Files:** Modify `scripts/bootstrap/setup_ui.py`, `tests/python/test_guided_setup.py`.

**Step 1 (RED).** Append to `tests/python/test_guided_setup.py`, before `if __name__ == '__main__':`:
```python
class EmptyPages(unittest.TestCase):
    """Only pages with something to choose: Welcome and Review always, the rest when they have a toggle."""

    def walk(self, model):
        seen = [model.page]
        while model.page < len(setup_ui.PAGES) - 1:
            model.key('l')
            seen.append(model.page)
        return [setup_ui.PAGES[page] for page in seen]

    def test_windows_walks_welcome_projects_review_and_back(self):
        model = setup_ui.WizardModel(setup.catalog(ROOT, 'windows'), resolve, repo='/r', profile='windows')
        self.assertEqual(self.walk(model), ['Welcome', 'Projects', 'Review'])
        model.key('h')
        self.assertEqual(setup_ui.PAGES[model.page], 'Projects')
        model.key('h')
        self.assertEqual(model.page, 0)

    def test_no_wallpaper_themes_off_the_desktop(self):
        for profile in ('windows', 'wsl'):
            model = setup_ui.WizardModel(setup.catalog(ROOT, profile), resolve, repo='/r', profile=profile)
            model.page = setup_ui.PAGES.index('Appearance')
            self.assertEqual(model.rows(), [], profile)

    def test_desktop_still_shows_every_page(self):
        model = setup_ui.WizardModel(setup.catalog(ROOT, 'desktop'), resolve, repo='/r', profile='desktop')
        self.assertEqual(self.walk(model), list(setup_ui.PAGES))
```
The page-number fixture in `class VimMotions` (line 162) has no app and no project, so two of its tests would
start skipping pages. Keep their meaning by giving those pages a row: in `VimMotions.model`, after the
`rows += [dict(id='config:shell/fish', ...)]` line, add
```python
        rows += [dict(id='app:a', label='a', kind='app', default=True, required=False, requires=[]),
                 dict(id='feature:projects', label='projects', kind='feature', default=True, required=False, requires=[])]
```

**Step 2.** Run **HOST** `cd tests/python && python3 -m unittest test_guided_setup 2>&1 | grep -E '^(FAIL|ERROR)|^Ran|FAILED|^OK'`.
Expected: FAIL `test_windows_walks_welcome_projects_review_and_back` (walk shows all 8 pages) and FAIL
`test_no_wallpaper_themes_off_the_desktop` (4 theme rows). `test_desktop_still_shows_every_page` already passes,
which is right: it guards the desktop.

**Step 3 (GREEN).** In `scripts/bootstrap/setup_ui.py`:

a) Page 5 in `rows()` (line 275-276) becomes:
```python
        if self.page == 5:
            # Login-screen/wallpaper presets exist only on the desktop profile.
            if self.profile != 'desktop':
                return []
            return [row('theme:' + name, name) for name in ('rei', 'anime-sea', 'moon-wreck', 'berserk')]
```
b) Add these two methods to `WizardModel`, right before `def key(self, key):`:
```python
    def _has_choices(self, page):
        """Welcome and Review always show; any other page only when it has something to toggle."""
        if page in (0, len(PAGES) - 1):
            return True
        current = self.page
        self.page = page
        try:
            rows = self.rows()
        finally:
            self.page = current
        return any(not r['id'].startswith(('info:', 'action:', 'review:')) for r in rows)

    def _turn(self, step):
        """Move one page forward (+1) or back (-1), skipping pages with nothing to choose."""
        page = self.page + step
        while 0 < page < len(PAGES) - 1 and not self._has_choices(page):
            page += step
        self.page, self.cursor = page, 0
```
c) In `key()`:
- Replace
  ```python
              self.page -= 1
              self.cursor = 0
  ```
  (inside `if key == 'ESC':`) with `            self._turn(-1)`.
- Replace
  ```python
              if self.page < len(PAGES) - 1:
                  self.page += 1
                  self.cursor = 0
  ```
  with
  ```python
              if self.page < len(PAGES) - 1:
                  self._turn(1)
  ```
- Replace the `action:back` branch body
  ```python
                      self.page = 1
                      self.cursor = 0
  ```
  with
  ```python
                      self.page = 0
                      self._turn(1)   # first page with a choice
  ```

**Step 4.** Rerun the Step 2 command. Expected: `OK`. Run the gate. Expected: fish 76, `Ran 575 tests`, `OK (skipped=1)`.
If another existing test fails, it walks into a page its fixture leaves empty: add a fixture row for that page
(as done for `VimMotions`). Don't change its assertion.

**Wave B hand-off:** the user commits `scripts/bootstrap/setup_ui.py tests/python/test_guided_setup.py tests/python/test_setup_ui.py`.
(Done 2026-12-26: `test_setup_ui.items()` also needed an optional `package:git` row, because its only package is required and Platform was skipped.)

---

## Wave C: herdr on Windows

### Task C1: install herdr and the Nerd Font with winget; verify checks herdr

**Files:** Modify `scripts/winget-dev.txt`, `scripts/bootstrap/phases/windows.fish` (`_winget_command`), `tests/test_bootstrap.fish`.

**Step 1 (RED).** In `tests/test_bootstrap.fish`, `test_windows_verify_checks_only_what_the_windows_profile_sets_up`:
- Change `for c in nvim rg lazygit zig fzf` to `for c in nvim rg lazygit zig fzf herdr`.
- Change `for c in stow mise herdr Bibata ' sf '` to `for c in stow mise Bibata ' sf '`.

**Step 2.** Run the gate. Expected: `FAIL test_windows_verify_checks_only_what_the_windows_profile_sets_up`, with `verify does not check herdr`.

**Step 3 (GREEN).**
- Append to `scripts/winget-dev.txt`:
  ```
  # herdr, the terminal multiplexer for coding agents (native Windows build; config in %APPDATA%\herdr)
  Herdr.Herdr
  # Icons in nvim, yazi and the prompt inside Windows Terminal / WezTerm
  DEVCOM.JetBrainsMonoNerdFont
  ```
- In `scripts/bootstrap/phases/windows.fish`, `_winget_command`, add before `end` of the `switch`:
  ```fish
          case Herdr.Herdr; echo herdr
  ```
  (The font has no command, so verify skips it, as it does MSYS2.)

**Step 4.** Run the gate. Expected: fish 76 pass, 0 fail. `test_winget_phase_installs_each_listed_id` reads the
file, so it covers both new IDs on its own.

### Task C2: link the herdr config file; commands work under `cmd.exe`

**Files:** Modify `scripts/links-windows.txt`, `config/terminal/herdr/.config/herdr/config.toml:115`, `tests/python/test_windows_unattend.py`.

**Step 1 (RED).** In `tests/python/test_windows_unattend.py`, add `import tomllib` to the imports, then add to `class Lists`:
```python
    def test_herdr_config_is_linked_and_its_commands_run_under_cmd(self):
        rows = dict(tuple(part.strip() for part in line.split('|', 1))
                    for line in (ROOT / 'scripts/links-windows.txt').read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith('#'))
        # The file, not the folder: herdr writes its logs next to config.toml.
        self.assertEqual(rows['config/terminal/herdr/.config/herdr/config.toml'], '%APPDATA%/herdr/config.toml')
        toml = tomllib.loads((ROOT / 'config/terminal/herdr/.config/herdr/config.toml').read_text())
        commands = [k['command'] for k in toml['keys']['command']]
        # Windows runs key commands through cmd.exe /d /c, which has no `exec`.
        self.assertFalse([c for c in commands if c.startswith('exec ')], commands)
```
**Step 2.** Run **HOST** `cd tests/python && python3 -m unittest test_windows_unattend 2>&1 | grep -E '^(FAIL|ERROR)|^Ran|FAILED|^OK'`.
Expected: ERROR `KeyError: 'config/terminal/herdr/.config/herdr/config.toml'`.

**Step 3 (GREEN).**
- Append to `scripts/links-windows.txt`:
  ```
  config/terminal/herdr/.config/herdr/config.toml | %APPDATA%/herdr/config.toml
  ```
  In its header comment, replace `# herdr and mise get their rows in the waves that install them on Windows.`
  with `# herdr: the config file only (herdr writes logs next to it). mise gets its row in the wave that installs it.`
- In `config/terminal/herdr/.config/herdr/config.toml` line 115, change `command = "exec fish"` to `command = "fish"`.
  On Linux it still runs through `/bin/sh -c`; the only difference is one extra `sh` process for the pane.

**Step 4.** Rerun the Step 2 command, then the gate. Expected: fish 76, `Ran 576 tests`, `OK (skipped=1)`.

**Wave C hand-off:** the user commits `scripts/winget-dev.txt scripts/bootstrap/phases/windows.fish
scripts/links-windows.txt config/terminal/herdr/.config/herdr/config.toml tests/test_bootstrap.fish
tests/python/test_windows_unattend.py`.

---

## Wave D: a Windows Terminal profile for fish, nvim and herdr

### Task D1: the "Fish (dotfiles)" fragment

**Files:** Create `config/terminal/windows-terminal/dotfiles.json`; modify `scripts/links-windows.txt`, `tests/python/test_windows_unattend.py`, `tests/test_bootstrap.fish`.

**Step 1 (RED).** In `tests/python/test_windows_unattend.py` add `import json` if missing, then add to `class Lists`:
```python
    def test_windows_terminal_gets_a_fish_profile_in_tokyo_night(self):
        fragment = json.loads((ROOT / 'config/terminal/windows-terminal/dotfiles.json').read_text())
        profile = fragment['profiles'][0]
        self.assertEqual(profile['name'], 'Fish (dotfiles)')
        self.assertEqual(profile['guid'], '{9a0e6597-5e55-5cc8-b8aa-d697305da746}')
        self.assertEqual(profile['commandline'], 'C:\\msys64\\usr\\bin\\fish.exe -l')
        self.assertEqual(profile['font']['face'], 'JetBrainsMono Nerd Font')
        scheme = fragment['schemes'][0]
        self.assertEqual((profile['colorScheme'], scheme['name']), ('Tokyo Night', 'Tokyo Night'))
        colors = ('black red green yellow blue purple cyan white brightBlack brightRed brightGreen '
                  'brightYellow brightBlue brightPurple brightCyan brightWhite background foreground').split()
        self.assertFalse([c for c in colors if c not in scheme])   # fragments need the full colour table
```
In `tests/test_bootstrap.fish`, `test_links_phase_links_configs_where_windows_apps_read_them`: change its last
line `assert_contains "ln -sfn $REPO_ROOT/config/terminal/yazi/.config/yazi /c/Users/u/AppData/Roaming/yazi/config" $out`
to end with `; or return 1`, then add:
```fish
    assert_contains "ln -sfn $REPO_ROOT/config/terminal/windows-terminal/dotfiles.json /c/Users/u/AppData/Local/Microsoft/Windows Terminal/Fragments/dotfiles/dotfiles.json" $out
```
**Step 2.** Run the gate. Expected: Python ERROR `FileNotFoundError ... dotfiles.json`, and fish
`FAIL test_links_phase_links_configs_where_windows_apps_read_them`.

**Step 3 (GREEN).** Create `config/terminal/windows-terminal/dotfiles.json`:
```json
{
    "profiles": [
        {
            "guid": "{9a0e6597-5e55-5cc8-b8aa-d697305da746}",
            "name": "Fish (dotfiles)",
            "commandline": "C:\\msys64\\usr\\bin\\fish.exe -l",
            "startingDirectory": "%USERPROFILE%",
            "icon": "C:\\msys64\\msys2.ico",
            "font": { "face": "JetBrainsMono Nerd Font", "size": 11 },
            "colorScheme": "Tokyo Night",
            "cursorShape": "filledBox"
        }
    ],
    "schemes": [
        {
            "name": "Tokyo Night",
            "background": "#1A1B26",
            "foreground": "#C0CAF5",
            "cursorColor": "#C0CAF5",
            "selectionBackground": "#33467C",
            "black": "#15161E",
            "red": "#F7768E",
            "green": "#9ECE6A",
            "yellow": "#E0AF68",
            "blue": "#7AA2F7",
            "purple": "#BB9AF7",
            "cyan": "#7DCFFF",
            "white": "#A9B1D6",
            "brightBlack": "#414868",
            "brightRed": "#F7768E",
            "brightGreen": "#9ECE6A",
            "brightYellow": "#E0AF68",
            "brightBlue": "#7AA2F7",
            "brightPurple": "#BB9AF7",
            "brightCyan": "#7DCFFF",
            "brightWhite": "#C0CAF5"
        }
    ]
}
```
(fish gets the Windows PATH and native symlinks from the user variables `MSYS2_PATH_TYPE=inherit` and
`MSYS=winsymlinks:nativestrict`, which `windows/bootstrap.ps1` lines 14-15 already set. No profile environment is needed.)

Append to `scripts/links-windows.txt`:
```
config/terminal/windows-terminal/dotfiles.json | %LOCALAPPDATA%/Microsoft/Windows Terminal/Fragments/dotfiles/dotfiles.json
```
**Step 4.** Run the gate. Expected: fish 76 pass, Python `Ran 577 tests`, OK.

### Task D2: default profile and Ctrl+V for nvim (`windows/wt-settings.py`)

**Files:** Create `windows/wt-settings.py`; modify `scripts/bootstrap/phases/windows.fish` (`phase_links`), `tests/python/test_windows_unattend.py`, `tests/test_bootstrap.fish`.

**Step 1 (RED).** Add to `tests/python/test_windows_unattend.py`, a new class before `if __name__`:
```python
spec_wt = importlib.util.spec_from_file_location('wt_settings', WIN / 'wt-settings.py')


class WindowsTerminalSettings(unittest.TestCase):
    def setUp(self):
        self.wt = importlib.util.module_from_spec(spec_wt)
        spec_wt.loader.exec_module(self.wt)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'settings.json'

    def test_fish_becomes_default_and_ctrl_v_reaches_nvim_once(self):
        self.path.write_text(json.dumps({'defaultProfile': '{x}', 'profiles': {'list': []}}), encoding='utf-8')
        for _ in range(2):
            self.assertEqual(self.wt.main(str(self.path)), 0)
        data = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(data['defaultProfile'], '{9a0e6597-5e55-5cc8-b8aa-d697305da746}')
        self.assertEqual(data['keybindings'], [{'id': None, 'keys': 'ctrl+v'}])
        self.assertEqual(data['profiles'], {'list': []})

    def test_missing_settings_is_left_for_later(self):
        self.assertEqual(self.wt.main(str(self.path)), 0)
        self.assertFalse(self.path.exists())

    def test_settings_with_comments_are_never_rewritten(self):
        text = '{\n  // mine\n  "defaultProfile": "{x}"\n}\n'
        self.path.write_text(text, encoding='utf-8')
        self.assertEqual(self.wt.main(str(self.path)), 0)
        self.assertEqual(self.path.read_text(encoding='utf-8'), text)
```
In `tests/test_bootstrap.fish`, in the same links test, change the fragment `assert_contains` line to end with
`; or return 1`, then add:
```fish
    assert_contains "wt-settings.py /c/Users/u/AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json" $out
```
**Step 2.** Run the gate. Expected: 3 Python ERRORs (`FileNotFoundError ... wt-settings.py`) and the fish links test FAILs.

**Step 3 (GREEN).** Create `windows/wt-settings.py`:
```python
#!/usr/bin/env python3
"""Windows Terminal: open the dotfiles fish profile by default and leave Ctrl+V to nvim/herdr.

Changes only defaultProfile and one keybinding. Leaves settings.json alone when it doesn't exist yet
(Windows Terminal writes it on first start) or isn't plain JSON (comments: you edited it by hand).
"""
import json
from pathlib import Path
import sys

PROFILE = '{9a0e6597-5e55-5cc8-b8aa-d697305da746}'  # uuid5 of app 'dotfiles', profile 'Fish (dotfiles)'
UNBIND = {'id': None, 'keys': 'ctrl+v'}            # "id": null unbinds; paste stays on Ctrl+Shift+V


def main(path):
    path = Path(path)
    if not path.is_file():
        print(f'{path} does not exist yet: open Windows Terminal once, then ./bootstrap.sh --only links')
        return 0
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError:
        print(f'{path} is not plain JSON: pick "Fish (dotfiles)" as the default profile in Settings by hand')
        return 0
    data['defaultProfile'] = PROFILE
    bindings = data.setdefault('keybindings', [])
    if UNBIND not in bindings:
        bindings.append(dict(UNBIND))
    path.write_text(json.dumps(data, indent=4) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
```
In `scripts/bootstrap/phases/windows.fish`, replace the last line of `phase_links`, `    windows_links`, with:
```fish
    windows_links; or return 1
    run /usr/bin/python3 -B $REPO_ROOT/windows/wt-settings.py (_winpath_u $LOCALAPPDATA)/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json
```
**Step 4.** Run the gate. Expected: fish `# pass 76, fail 0`, Python `Ran 580 tests`, `OK (skipped=1)`.

(Done 2026-12-26: unbind is `"id": null` per the Windows Terminal actions docs, not `"unbound"`; GUID checked against WT's fragment uuid5 scheme.)

**Wave D hand-off:** the user commits `config/terminal/windows-terminal/dotfiles.json scripts/links-windows.txt
windows/wt-settings.py scripts/bootstrap/phases/windows.fish tests/python/test_windows_unattend.py tests/test_bootstrap.fish`
and pushes. The VM clones from GitHub `main`.

---

## Wave F: mise, node, npm globals, Salesforce CLI and plugins

### Task F1: an owner (or requirement) that this profile doesn't have doesn't gate anything (D12)

**Files:** Modify `scripts/bootstrap/setup_tasks.py` (`build_tasks`, ~line 372), `scripts/bootstrap/setup.py` (`catalog`, ~line 161), `tests/python/test_setup_tasks.py`, `tests/python/test_guided_setup.py`.

**Step 1 (RED).** In `tests/python/test_setup_tasks.py`, add (reuse that file's existing helper that writes a
selection and calls `build_tasks`; if it has none, call `setup_tasks.build_tasks` the way its nearest windows/
profile test does):
```python
    def test_owner_missing_from_this_profile_does_not_skip_the_step(self):
        # mise is owned by config:shell/mise, rust by package:pacman:rustup: neither exists on windows.
        ids = [t.phase for t in self.tasks_for('windows', everything=True)]
        for phase in ('mise', 'rust'):
            self.assertIn(phase, ids)
```
In `tests/python/test_guided_setup.py`, `class WindowsCatalog`:
```python
    def test_windows_tools_need_nothing_the_windows_catalog_lacks(self):
        items = setup.catalog(ROOT, 'windows')
        ids = {i['id'] for i in items}
        missing = {(i['id'], r) for i in items for r in i['requires'] if r not in ids}
        self.assertEqual(missing, set())
```
**Step 2.** Run **HOST** `cd tests/python && python3 -m unittest test_setup_tasks test_guided_setup 2>&1 | grep -E '^(FAIL|ERROR)|^Ran|FAILED|^OK'`.
Expected: both FAIL (the second only after F2 adds the windows npm/sf rows; until then it passes vacuously, so do F2 Step 3 first if it does).

**Step 3 (GREEN).** `scripts/bootstrap/setup_tasks.py`, in `build_tasks` after `items = [...]`:
```python
    known = {item['id'] for item in catalog(repo, data['profile'])}
```
and change `if owner and owner not in selected:` to `if owner and owner in known and owner not in selected:`.
`scripts/bootstrap/setup.py`, at the end of the `for item in result:` loop body, after `item['requires'].extend(dependencies)`:
```python
    ids_here = {item['id'] for item in result}
    for item in result:
        item['requires'] = [r for r in item['requires'] if r in ids_here]   # D12: only what this profile has
```
(Place it after the loop, before `ids = [...]`.)

**Step 4.** Rerun Step 2. Expected: `OK`.

### Task F2: mise, npm and sfplugins join windows; mise from winget; its config linked

**Files:** Modify `scripts/bootstrap/modules.toml`, `scripts/winget-dev.txt`, `scripts/bootstrap/phases/windows.fish` (`_winget_command`), `scripts/links-windows.txt`, `tests/python/test_registry.py`, `tests/test_bootstrap.fish`.

**Step 1 (RED).**
- `tests/python/test_registry.py`: `WINDOWS = 'winget links mise npm sfplugins rust projects git repos hermes verify'.split()`
  (this is the final order after waves F-H; it fails until H, so set it to
  `'winget links mise npm sfplugins projects git repos verify'` now and extend it in G1 and H1).
- `tests/test_bootstrap.fish`, `test_windows_verify_checks_only_what_the_windows_profile_sets_up`: checked list
  `for c in nvim rg lazygit zig fzf herdr mise node npm sf`; not-checked list `for c in stow Bibata`.
- Same file, links test: add before the yazi line
  `assert_contains "ln -sfn $REPO_ROOT/config/shell/mise/.config/mise /c/Users/u/.config/mise" $out; or return 1`.

**Step 2.** Run the gate. Expected: registry FAIL (phases), fish FAILs for verify and links.

**Step 3 (GREEN).**
- `modules.toml`: `profiles` of `mise`, `npm`, `sfplugins` → `["desktop", "wsl", "windows"]`.
- `scripts/winget-dev.txt`: append `jdx.mise` (comment: `# mise: node, java, sf CLI, Claude Code, Copilot (config/shell/mise)`).
- `_winget_command`: `case jdx.mise; echo mise`.
- `scripts/links-windows.txt`: `config/shell/mise/.config/mise | %USERPROFILE%/.config/mise`.
- `scripts/bootstrap/phases/verify.fish`, windows branch: after the winget loop add
  ```fish
          contains mise $cmds; and set -a cmds node npm sf   # mise's tools (config/shell/mise)
  ```

**Step 4.** Gate. Expected: green.

### Task F3: one way to put mise's tools on PATH (Linux and Windows)

**Files:** Modify `scripts/bootstrap/phases/runtimes.fish` (`phase_mise`, `phase_npm`), `tests/test_bootstrap.fish`.

`phase_mise` hard-codes `$HOME/.local/share/mise/shims` (Linux); on Windows the shims are in
`%LOCALAPPDATA%\mise\shims`. `phase_npm` adds `(mise where node)/bin`, which doesn't exist on Windows
(node.exe sits at the root). mise knows its own shim dir on both: `mise activate fish --shims` prints
`fish_add_path --global --move --path <shims>` (probed in the VM).

**Step 1 (RED).** Append to `tests/test_bootstrap.fish`:
```fish
function test_mise_tools_reach_path_through_mise_itself
    for f in phase_mise phase_npm
        set -l body (fish --no-config -c "source $REPO_ROOT/scripts/bootstrap/phases/runtimes.fish; functions $f")
        string match -q -- '*mise activate fish --shims*' $body; or begin; echo "    $f: no mise activate --shims"; return 1; end
        string match -q -- '*.local/share/mise/shims*' $body; and begin; echo "    $f: Linux shim path"; return 1; end
    end
    return 0
end
```
**Step 2.** Gate. Expected: `FAIL test_mise_tools_reach_path_through_mise_itself` (`phase_mise: no mise activate --shims`).

**Step 3 (GREEN).** In `phase_mise` replace `        set -gx PATH $HOME/.local/share/mise/shims $PATH` with
`        mise activate fish --shims | source`. In `phase_npm` replace the whole inner block
```fish
            set -l nodebin (mise where node 2>/dev/null)/bin
            if test -d $nodebin
                set -gx PATH $nodebin $PATH
            end
```
with `            mise activate fish --shims | source`.

**Step 4.** Gate. Expected: fish 77 pass.

### Task F4: sf plugin allowlist where sf reads it on Windows

**Files:** Modify `scripts/bootstrap/phases/salesforce.fish` (`phase_sfplugins`), `tests/test_bootstrap.fish`.

**Step 1 (RED).** Add to the fish tests:
```fish
function test_sf_allowlist_lives_in_localappdata_on_windows
    set -l out (env LOCALAPPDATA=/c/Users/u/AppData/Local fish --no-config -c "set -g REPO_ROOT $REPO_ROOT; set -g PROFILE windows; source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/phases/salesforce.fish; _sf_config_dir")
    assert_eq /c/Users/u/AppData/Local/sf "$out"
end
```
**Step 2.** Gate: `FAIL` (`Unknown command: _sf_config_dir`).

**Step 3 (GREEN).** At the top of `salesforce.fish`:
```fish
# Where sf (oclif) keeps its config: %LOCALAPPDATA%\sf on Windows, ~/.config/sf elsewhere.
function _sf_config_dir
    if test "$PROFILE" = windows
        echo (_winpath_u $LOCALAPPDATA)/sf
    else
        echo $HOME/.config/sf
    end
end
```
`_winpath_u` lives in `windows.fish`; on the Linux test host it echoes its argument, and on Windows `windows.fish`
is always sourced. If the test can't see it, add `source $REPO_ROOT/scripts/bootstrap/phases/windows.fish` to the
test's `-c` string, not a copy of the function. In `phase_sfplugins` change
`set -l allow $HOME/.config/sf/unsignedPluginAllowList.json` to `set -l allow (_sf_config_dir)/unsignedPluginAllowList.json`.

**Step 4.** Gate. Expected: green (the new test counts in F's ledger row). (Done 2026-12-26, deviations:
- D12 is narrowed: `feature:` owners (hermes, loginactivate, vmguest) always gate, because they are opt-in
  switches. Only a package/config owner that's missing from the catalog stops gating.
  `test_selected_phases_and_real_package_readback` now has `config:shell/mise` in its mock catalog, unselected, so it still checks an unselected owner.
- The Windows wizard now shows "Platform and tools" (optional npm globals and sf plugins); EmptyPages walk updated.
- Added `test_every_windows_step_starts_with_the_current_windows_path`: `bootstrap_run` refreshes the Windows
  PATH before any phase, since each wizard step is a fresh process and `--only mise` would not see mise.
- Pre-existing flake: `test_setup_ui.TerminalTests.test_real_sigint_restores_terminal_without_start` fails ~1/5
  alone, also on an exported HEAD (3/15). Rerun the gate when it is the only failure.
- Ledger after F: fish 79, Python 582.)

**Wave F hand-off** lists every file above.

---

## Wave G: Rust and Tauri (always), Android

### Task G1: winget rows can carry installer options; Tauri prerequisites

**Files:** Modify `scripts/winget-dev.txt`, `scripts/bootstrap/phases/windows.fish` (`phase_winget`, `_winget_command`), `scripts/bootstrap/modules.toml` (`rust`), `tests/test_bootstrap.fish`, `tests/python/test_registry.py`, `tests/python/test_guided_setup.py`.

**Step 1 (RED).**
```fish
function test_winget_rows_pass_their_installer_options
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only winget 2>&1)
    assert_contains "winget.exe install --id Microsoft.VisualStudio.2022.BuildTools --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity --override --quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended" $out; or return 1
    assert_contains 'winget.exe install --id Rustlang.Rustup' $out; or return 1
    assert_contains 'winget.exe install --id Google.AndroidStudio' $out
end
```
Python, `WindowsCatalog`:
```python
    def test_tauri_prerequisites_are_always_installed(self):
        items = {i['id']: i for i in setup.catalog(ROOT, 'windows')}
        for name in ('Rustlang.Rustup', 'Microsoft.VisualStudio.2022.BuildTools', 'Microsoft.EdgeWebView2Runtime', 'Google.AndroidStudio'):
            self.assertTrue(items['package:winget:' + name]['required'], name)
```
`test_registry.py`: `WINDOWS = 'winget links mise npm sfplugins rust projects git repos verify'.split()`.

**Step 2.** Gate. Expected: fish FAIL, 2 Python FAILs (`KeyError`, phases).

**Step 3 (GREEN).**
- Append to `scripts/winget-dev.txt`:
  ```
  # Tauri (desktop): Rust, the MSVC C++ build tools, WebView2 (already in Windows 11; kept for older images)
  Rustlang.Rustup
  Microsoft.VisualStudio.2022.BuildTools | --quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended
  Microsoft.EdgeWebView2Runtime
  # Tauri (Android): Android Studio; its first run installs the SDK and NDK
  Google.AndroidStudio
  ```
- `phase_winget`: replace the loop head and install line with
  ```fish
      for row in (selected_read_list $REPO_ROOT/scripts/winget-dev.txt)
          set -l parts (string split -m1 '|' -- $row | string trim)
          set -l id $parts[1]
          set -l extra
          set -q parts[2]; and set extra --override $parts[2]
  ```
  keep the `winget.exe list` skip check (it uses `$id`), and make the install line
  `if not run winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity $extra`.
  `$parts[2]` is one string, so winget gets one `--override` value. Then, so a "reboot required" result isn't a failure:
  ```fish
          set -l rc $status   # (put this right after the run line, and test $rc instead of the run's status)
          if test $rc -ne 0; and test $rc -ne 3010
  ```
  i.e. the block becomes `run winget.exe install ... $extra; set -l rc $status; if test $rc -ne 0; and test $rc -ne 3010; log_error ...; set failures ...; end`.
- `verify.fish` windows loop: `_winget_command (string split -m1 '|' -- $id)[1] | string trim` instead of `_winget_command $id`
  (rows may now carry options). `_winget_command`: `case Rustlang.Rustup; echo rustup` (Build Tools, WebView2 and Android Studio have no command).
- `modules.toml` `rust`: `profiles = ["desktop", "windows"]`. (Its owner `package:pacman:rustup` isn't in the windows catalog, so F1 lets it run.)

**Step 4.** Gate. Expected: fish 78, Python 584, green. `test_winget_phase_installs_each_listed_id` reads the
ids from the file: if it now sees `ID | options` as one id, make it split on `|` too (fix the test helper, not the file).

### Task G2: Android SDK path and Next steps

**Files:** Modify `config/shell/fish/.config/fish/conf.d/android.fish`, `scripts/bootstrap/run.fish`.

No new test: one path choice in an interactive-only conf.d file. Replace the first `if` line of `android.fish` with:
```fish
# Linux: ~/Android/Sdk. Windows: Android Studio puts it in %LOCALAPPDATA%\Android\Sdk.
set -l sdk $HOME/Android/Sdk
set -q LOCALAPPDATA; and type -q cygpath; and set sdk (cygpath -u $LOCALAPPDATA)/Android/Sdk
if test -d $sdk
    set -gx ANDROID_HOME $sdk
```
(keep the rest of the block, with `$HOME/Android/Sdk` replaced by `$ANDROID_HOME` where it appears).
`run.fish` Next steps, windows branch, add two lines:
`  - Reboot once before the first cargo/tauri build (the C++ build tools ask for it)` and
`  - Tauri Android: open Android Studio once; its setup wizard installs the SDK; add the NDK in SDK Manager > SDK Tools`.
Gate: unchanged counts, green.

(Done 2026-12-26, deviations:
- Rows stay plain ids. A `| options` column would leak into catalog ids (`package:winget:<id> | --quiet...`),
  so Build Tools' options live in `windows.fish` `_winget_override`, next to `_winget_command`.
- No exit-code 3010 check. MSYS2 sees only the low 8 bits of a Windows exit code, and winget's own
  reboot-needed code is unverified. After a non-zero install, `winget list --id` decides: listed means
  installed (warn: reboot); otherwise it's a failure. Test: `test_winget_reboot_required_is_not_a_failure`.
- Found and fixed: fish `selected_phase` gated mise on `config:shell/mise` and rust on `package:pacman:rustup`.
  Under the wizard on Windows both were skipped silently; now they use the winget rows
  (`test_windows_wizard_runs_mise_and_rust_when_their_winget_rows_are_picked`).
- android.fish: `ANDROID_HOME` is `cygpath -m` (C:/...) on Windows for Gradle/Tauri, and PATH entries stay POSIX.
  Covered by `test_android_sdk_is_found_on_linux_and_windows`.
- Test bug fixed in 2 earlier stub tests: `env PATH=$stub:$PATH` expands per PATH entry in fish (only the last
  survives); use `env PATH=(string join : $stub $PATH)`.
- Ledger after G: fish 83, Python 583.)

**Wave G hand-off** lists every file above.

---

## Wave H: Hermes on Windows (opt-in)

### Task H1: offered on windows, off by default; native installer and data dir

**Files:** Modify `scripts/bootstrap/setup.py` (line 147), `scripts/bootstrap/modules.toml` (`hermes`), `scripts/bootstrap/phases/hermes.fish`, `tests/python/test_guided_setup.py`, `tests/python/test_registry.py`, `tests/test_bootstrap.fish`.

**Step 1 (RED).** Python, `WindowsCatalog`:
```python
    def test_windows_offers_hermes_off_by_default(self):
        item = next(x for x in setup.catalog(ROOT, 'windows') if x['id'] == 'feature:hermes')
        self.assertFalse(item['default'])
```
`test_registry.py`: `WINDOWS = 'winget links mise npm sfplugins rust projects git repos hermes verify'.split()`.
fish:
```fish
function test_hermes_on_windows_uses_the_native_installer_and_localappdata
    set -l out (env LOCALAPPDATA=/c/Users/u/AppData/Local DOTFILES_ANSWER_hermes_source=fresh \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only hermes 2>&1)
    assert_contains 'install.ps1' $out; or return 1
    assert_contains 'hermes setup' $out; or return 1
    string match -q -- '*install.sh*' $out; and begin; echo '    ran the POSIX installer'; return 1; end
    return 0
end
```
**Step 2.** Gate. Expected: 2 Python FAILs (StopIteration, phases), fish FAIL.

**Step 3 (GREEN).**
- `setup.py` line 147: `if profile == 'desktop':` block keeps cleanup/loginactivate/vmguest; move hermes out:
  ```python
      if 'hermes' in backend['phases']:
          add('feature:hermes', 'hermes', default=False)
  ```
  and change the loop to `for feature in ('loginactivate', 'vmguest'):`.
- `modules.toml` `hermes`: `profiles = ["desktop", "windows"]`.
- `hermes.fish`, `phase_hermes`: replace `set -lx HERMES_HOME $HOME/.hermes` with
  ```fish
      set -lx HERMES_HOME $HOME/.hermes
      test "$PROFILE" = windows; and set HERMES_HOME (_winpath_u $LOCALAPPDATA)/hermes   # native install's data dir
  ```
  and the install branch with
  ```fish
          if test "$PROFILE" = windows
              run powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((irm https://hermes-agent.nousresearch.com/install.ps1))) -NonInteractive"; or return 1
              _windows_refresh_path
          else
              run bash -o pipefail -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'; or return 1
              fish_add_path -g $HOME/.local/bin
          end
  ```
  Then replace every `$HOME/.hermes` below that line with `$HERMES_HOME` (4 places: `.restored-from` twice,
  `state.db`, `profiles/*/state.db`).
  If `[scriptblock]::Create` fails with "The assignment expression is not valid" (UTF-8 BOM, Hermes docs), use the
  plain `irm https://hermes-agent.nousresearch.com/install.ps1 | iex` form and set `$env:HERMES_INSTALL_NONINTERACTIVE`
  only if the docs name it; otherwise accept the interactive stages (the bootstrap runs in a terminal).
- `scripts/bootstrap/setup_ui.py` `EXTRAS['feature:hermes']` mentions the FILES drive: make it
  `'Hermes Agent: install it, then restore a backup (FILES drive or a zip you point to) or set it up fresh'`.
- The Windows wizard walk becomes Welcome → Projects → Remove apps and extras → Review: update
  `EmptyPages.test_windows_walks_welcome_projects_review_and_back` to expect that (and rename it
  `test_windows_walks_welcome_projects_extras_review_and_back`). Page 6 still says "Nothing to remove", then the extra.

**Step 4.** Gate. Expected: fish 79, Python 585, green. Desktop hermes tests (`test_hermes_*`) unchanged.
(Done 2026-12-26, deviations:
- Installer: download to `%TEMP%\hermes-install.ps1` and run it with `-NonInteractive`. Hermes docs: the
  scriptblock form breaks on a UTF-8 BOM, and `irm | iex` can't pass parameters.
- `HERMES_HOME` on windows is `_winpath_m` (C:/.../hermes, new helper in windows.fish), so MSYS2 `test -f` and
  hermes.exe (Python) both read it.
- The fish test hides the host's own `hermes` from PATH so the install branch runs.
- Ledger after H: fish 84, Python 584.)

**Wave H hand-off** lists every file above.

---

## Wave E: live acceptance in the win11 VM

Before starting: the user has pushed waves A-D and F-H, and the VM is at `user@192.168.122.236` (host key `SHA256:0h1LZDegtCuIGlPGCfomx4APiCHU978+H5h+KFO9Rhs`).

1. **VM-PS** (user, in Windows Terminal): `irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/bootstrap.ps1 | iex`
   - Expected wizard pages: Welcome (one machine row, "native Windows ... (detected)") → Projects (public projects plus
     "Your GitHub repositories, private ones too") → Review, which lists 15 winget packages, the 3 projects and
     `feature:repos`. No Appearance, Applications, Configurations or Remove page.
2. Start. Expected:
   - `winget` installs Herdr.Herdr and the Nerd Font (the other 13 are skipped as installed).
   - `links` links 8 rows.
   - `projects` clones `sf-neovim-dx` and `tauri-app` into `C:\Users\user\Projects` and skips `dotfiles`.
   - `git` (no FILES drive on Windows) asks "Use a key I already have" / "Create a new key and add it to GitHub".
     For the VM, pick **Create**: a VM-only key you delete from GitHub afterwards. Your real key goes into the VM
     only if you say so. One UAC prompt turns on `ssh-agent`; the passphrase is asked once; `ssh -T` greets you.
   - `repos`: Done / add by name / list. "List" signs in to GitHub CLI once in the browser; pick private repos.
   - `mise` installs node, java, sf, claude, copilot; `npm` installs prettier + prettier-plugin-apex;
     `sfplugins` installs the 3 plugins; `rust` sets `stable` (msvc host); Build Tools takes 10-20 min.
   - `verify` ends with `all checks passed`.
   - Tick Hermes on the "Remove apps and extras" page (with H1 it is no longer empty on Windows, so it shows) for one run: install.ps1 runs, then "fresh" → `hermes setup`.
3. **HOST** checks (the agent; script file plus scp, as before):
   ```
   ls /c/Users/user/Projects            -> dotfiles  sf-neovim-dx  tauri-app  <your picks>
   git -C /c/Users/user/Projects/<a private pick> remote get-url origin   -> git@github.com:<you>/<repo>.git
   git config --global core.sshCommand  -> C:/Windows/System32/OpenSSH/ssh.exe
   sc.exe qc ssh-agent                  -> START_TYPE : 2 AUTO_START ;  sc.exe query ssh-agent -> RUNNING
   ssh-add -l                           -> the id_ed25519_github fingerprint
   readlink "$APPDATA/herdr/config.toml"   -> .../dotfiles/config/terminal/herdr/.config/herdr/config.toml
   herdr --version; herdr config check     -> both exit 0
   python3 -c "import json;print(json.load(open('$LOCALAPPDATA/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json'))['defaultProfile'])"
                                           -> {9a0e6597-5e55-5cc8-b8aa-d697305da746}
   ```
4. **VM** (user, new Windows Terminal window: it must open "Fish (dotfiles)" with the oh-my-posh prompt):
   - `nvim` → the dashboard with icons; in a buffer, `Ctrl+V` shows `-- VISUAL BLOCK --`; `:checkhealth` has no
     treesitter compiler error.
   - `herdr` → a pane running fish; prefix `Ctrl+Space` then `v` splits; the lazygit and yazi keys open them;
     the scratch-shell key opens fish.
   - `node -v; sf --version; sf plugins; claude --version; rustc -V` print versions; `cargo tauri --version`
     after `cargo install tauri-cli` in `tauri-app`, then `cargo tauri dev` opens the window (after the reboot).
   - Android Studio opens; after its setup wizard, a new fish shows `echo $ANDROID_HOME` = `/c/Users/user/AppData/Local/Android/Sdk`.
   - D6 check (record only): prefix+t (`dotfiles-herdr-work tab`). If it fails, write the error into §5 as a
     follow-up; don't fix it in this plan.
5. The agent appends a "Result" block to this plan: wave SHAs, gate counts, each expected line above marked
   seen or not seen, and the D6 outcome.

---

## 5. Risks, tradeoffs, open questions

- **R1, key-file permissions:** Windows OpenSSH rejects a private key that other accounts can read ("bad
  permissions"). `_windows_key_acl` resets the ACL to you alone after a restore/import; `ssh-keygen` (create) already
  writes a private ACL. E2's `ssh -T` greeting is the real check.
- **R2, `~/.ssh/config` as a symlink:** if Windows OpenSSH complains about the config's owner or permissions
  through the link, replace that one row with a copy step. That's a new decision; ask first.
- **R8, Obsidian:** it uses Git for Windows, which reads the global `core.sshCommand`, so it reaches the same
  agent and key. Checked when the vault is cloned in a later wave.
- **R3, settings.json format:** if Windows Terminal ever writes comments into `settings.json`, `wt-settings.py`
  leaves it alone and prints how to pick the profile by hand (tested). It never rewrites a commented file.
- **R4, herdr inside ConPTY with MSYS2 fish panes:** herdr documents cursor flicker on native Windows; its default
  `host_cursor = "auto"` draws its own cursor. Wave E step 4 is the real check. If panes don't start fish, set
  `default_shell = "C:/msys64/usr/bin/fish.exe"` for Windows. That needs a Windows-only config, a new decision.
- **R5, nvim colours in Windows Terminal:** if colours look wrong in E4, export `COLORTERM=truecolor` when
  `WT_SESSION` is set (fish `conf.d`). Not planned until seen.
- **R6, `sf-neovim-dx` without `sf`:** the nvim Salesforce plugin is now cloned next to the dotfiles. Without the
  Salesforce CLI (W6) it should stay idle; if nvim shows an error at start in E4, guard the plugin on `executable('sf')`.
- **R7, page numbers:** skipped pages keep their numbers (Windows shows 1/8, 5/8, 8/8). Kept on purpose: renumbering
  would touch the journal's saved `wizard_page`.
- **R9, sf config dir on Windows:** oclif puts `unsignedPluginAllowList.json` in `%LOCALAPPDATA%\sf` on Windows
  (not `~/.config/sf`). F4 assumes that; E checks `sf plugins` lists the 3 plugins without a signature prompt.
- **R10, VS Build Tools:** ~6 GB and a UAC prompt; `--wait` blocks winget until the installer ends (10-20 min in
  the VM). Exit code 3010 means "reboot required": `phase_winget` treats it as success (G1) and the Next steps
  line says to reboot before the first `cargo build`.
- **R11, Android SDK/NDK:** come from Android Studio's first-run wizard (manual, as on Linux). `tauri android init`
  adds the Rust Android targets itself. E only checks that `ANDROID_HOME` is set once the SDK exists.
- **R12, mise in MSYS2 (probed 2026-12-26 in the VM):** `mise activate fish` emits POSIX paths
  (`/c/Users/user/AppData/Local/mise/shims ...`), the shims are real `.exe` files, `node --version` works from fish
  through the shim, config is `%USERPROFILE%\.config\mise\config.toml`. The probe left a
  `~/.config/mise/config.toml` (node@22) in the VM; the links step backs it up to `.pre-dotfiles`.
- No open questions: D4, D5, D9, D10, D11 were answered on 2026-12-26.
