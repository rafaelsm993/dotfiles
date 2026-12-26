# Windows-native developer environment: implementation plan

> **Execution:** inline, in the foreground, one wave at a time. The gate (`./tests/run_all.sh`) must be green
> before every hand-off. The agent never commits, pushes or runs `sudo`; it lists the files to commit and the
> user commits them. Each wave stops at its handoff and waits for the user's "go".
> Label every command **HOST**, **VM-PS** (PowerShell in the Windows VM) or **VM-FISH** (fish inside the
> Windows VM).

**Goal:** one `bootstrap` (the same wizard, steps, state and verify logic as on CachyOS) sets up a Windows 11
PC so that the terminal, git, Obsidian, Salesforce and the Tauri app all run as native Windows programs. The
shell should feel the same as on Linux: fish, nvim, yazi, lazygit, herdr and the same prompt.

**Architecture:** the bootstrap engine (Python wizard + fish phases) runs unchanged inside **MSYS2**, which
provides a POSIX `/usr/bin/python3`, `/usr/bin/fish` and `curses`/`fcntl`/`termios`. It drives Windows-native
programs: winget apps, Git for Windows, Windows OpenSSH, mise for Windows, the Salesforce CLI, MSVC and rustup.
A new `windows` profile in `scripts/bootstrap/modules.toml` reuses the shared steps (mise, npm, sfplugins,
git, repos, verify). It replaces the Linux-only steps (pacman, stow, systemd) with Windows backends
(winget, a link table, Windows services). WSL is removed from the Windows setup completely [A2].

**Tech stack:** MSYS2 (fish 4.9, python 3.12+), winget, Git for Windows, Windows OpenSSH (client, agent and
test-VM server), mise for Windows, Salesforce CLI, Visual Studio Build Tools (MSVC), rustup (msvc), WebView2,
WezTerm, Neovim, yazi, lazygit, herdr, oh-my-posh, Obsidian, PowerToys.

---

## 0. Decisions (answered 2026-12-25, do not re-ask)

| # | Decision | Answer | Why (evidence in §2) |
|---|---|---|---|
| A1 | Interactive shell on Windows | **fish from MSYS2**, started by WezTerm (user's choice) | Same `config.fish`, functions and prompt; the bootstrap engine runs unchanged (§2.4) |
| A2 | Role of WSL | **Dropped completely** from the Windows setup (user's choice): no `install-wsl.ps1`, no `wsl-init.sh`, no Arch Terminal profile | Windows apps can't use WSL files well: Obsidian `EISDIR` and 9P slowness (§2.1, §2.2) |
| A3 | Where projects live | **`C:\Users\<you>\Projects`** (user's choice), i.e. `$HOME/Projects`, the same path `get.sh` uses on Linux. No Dev Drive | Simple and identical to Linux; Defender exclusions cover the speed gap (§2.3, §2.5) |
| A4 | Package sources | **winget** for apps and toolchains, **mise** for language runtimes and npm CLIs (as on Linux), **MSYS2 pacman** only for fish, python, jq | One source per job, the same split as pacman/mise on Linux (my default; not asked) |
| A5 | git binary | **Git for Windows** first on PATH everywhere (fish, Obsidian, nvim, herdr); MSYS2's own git **not installed** | One git and one SSH agent for every app (my default; not asked) |
| A6 | SSH agent | **Windows OpenSSH `ssh-agent` service** (Automatic); keys added once survive reboots; `core.sshCommand` = Windows ssh | Same "type the passphrase once" behavior as the Linux keyring step (my default; not asked) |
| A7 | Test automation | **Yes, VM only** (user's choice): `--target vm --ssh-pubkey` installs OpenSSH Server plus the host's key; `--target pc` never does | Each check becomes a command with real output |
| A8 | Real-PC validation | **After** the VM refinement is finished (user's choice). Speed claims stay "unmeasured" until then | The VM has no GPU |
| A9 | The bootstrap's own `wsl` profile (`modules.toml`, `packages-wsl.txt`, `wslconf` step, `scripts/wsl.conf.template`) | **ASSUMED: removed in W8** as part of "drop WSL completely". It has no remaining consumer. Veto to keep it | Follows from A2 |

---

## 1. Current context

- Repo `/mnt/FILES/Projects/dotfiles`, branch `main`, HEAD `c12ab8f` ("updates").
  - Uncommitted: `scripts/bootstrap/phases/shell.fish` and `tests/test_bootstrap.fish` (the WSL ssh-agent
    fix), plus the user's own `apps/vivaldi/look-and-feel/look-and-feel.json`, which must never be committed.
  - Gate at the last run: **fish 66 pass, Python 552 OK (skipped=1)**.
- Bootstrap layout (read this session):
  - `bootstrap.sh` (POSIX shim) runs the Python wizard `scripts/bootstrap/setup.py`/`setup_entry.py` (uses
    `curses`, `fcntl`, `termios`) or the fish backend `bootstrap.fish`.
  - Steps are declared once in `scripts/bootstrap/modules.toml` (`id`, `profiles`, `backend`, `depends`,
    `verify`…).
  - `scripts/bootstrap/registry.py:12` has `PROFILES = ('desktop', 'wsl')`.
  - Each step's backend is `scripts/bootstrap/phases/<backend>.fish` defining `function phase_<id>`.
  - Profile detection is in `scripts/lib.fish:96` `detect_profile` (reads `/proc/version`) and in
    `scripts/bootstrap/setup.py:68` `detect_machine`.
  - `/usr/bin/python3` is hard-coded 29 times outside `tests/`. MSYS2 provides exactly that path, so those
    references keep working there.
- The `windows/` folder (unattended install) already exists:
  - `first-logon.ps1` runs `apps.txt` through winget, then `keybinds.ps1` (PowerToys), then `install-wsl.ps1`.
  - `build_unattend.py` embeds the scripts in `autounattend.xml`.
  - The tests are in `tests/python/test_windows_unattend.py`.
- Tauri app (`/mnt/FILES/Projects/tauri-app`):
  - `docs/BUILD_AND_RUN.md` already documents and justifies Windows-native builds (MSVC + WebView2, not
    WSL).
  - It ships `scripts/verify.ps1`, `dev.ps1`, `build.ps1` and `gate.ps1`. `scripts/wdev.sh` only exists to
    drive them from WSL, which becomes unnecessary in a native shell.
- Things observed in the Win11 VM this session:
  - Obsidian refused a vault under `\\wsl.localhost\…` (`EISDIR: illegal operation on a directory, watch`).
  - The Obsidian Git plugin failed with `cannot run git command` (no Windows git).
  - WezTerm can't open in the GPU-less VM; Windows Terminal works.
  - The VM is `win11` with snapshot `win-ready`, 8 vCPU, 12 GB RAM, SPICE guest tools installed.

### 1.1 Probe results (W0, `windows/probe.ps1` over SSH, 2026-12-25, VM `win11` from snapshot `win-ready`)

| Fact | Value | Consequence |
|---|---|---|
| windows build / edition | 10.0.26300.0 / Professional | Dev Drive not needed [A3] |
| developer mode | not set | **R4 applies**: W3 must enable it (unprivileged symlinks) |
| winget | v1.30.320 | W2 can rely on it |
| git on PATH | none | W2 installs Git for Windows |
| ssh on PATH | `C:\WINDOWS\System32\OpenSSH\ssh.exe` | Windows OpenSSH client is present [A6] |
| ssh-agent service | **Disabled** | W4 must set it to Automatic (elevated) |
| mise config dir | (mise not installed) | rerun the probe after W2 |
| msys2 fish | False | W2 installs MSYS2 |
| New-VHD available | False | moot (no Dev Drive) |
| defender realtime | on | W6 exclusions are useful |
| wsl distros | archlinux | removed in W8 [A2] |

Learned while enabling SSH (now handled in `windows/vm-ssh.ps1`):
- `Add-WindowsCapability OpenSSH.Server` reports `RestartNeeded: False` but leaves the capability
  `InstallPending`, with no `sshd` service, until a reboot.
- libvirt's NAT network counts as a "Public" network, and Windows Firewall blocked port 22 until a rule with
  `-Profile Any` was added.

## 2. Research summary (sources read this session)

### 2.1 WSL versus Windows files: Microsoft's own numbers
- Microsoft Learn, *WSL interop*, performance table:
  - Linux process on `/home`: fast.
  - Windows process on `C:\`: fast.
  - Linux process on `/mnt/c`, and Windows process on `\\wsl$`: **slow (9P)**. Avoid them for build
    systems, `node_modules` and git repos.
- SemiAnalysis replay of 5,597 agent commands:
  - bare Linux 67 s;
  - WSL2 on its own disk 112 s (1.67×);
  - Git Bash on NTFS 507 s (7.6×);
  - **WSL2 on `/mnt/c` 940 s (14×)**.
- Conclusion: a project has to live on the side whose tools touch it. Windows Obsidian, Windows Salesforce
  extensions and the Windows Tauri build mean Windows-side projects. Shell tools must then also be Windows
  programs, or every `git status` crosses 9P.

### 2.2 Obsidian
- Windows Obsidian can't watch a `\\wsl.localhost` folder (observed `EISDIR`).
- Its Git plugin calls the Windows `git` on PATH (observed `cannot run git command` without Git for Windows).
- So the vault goes on NTFS, with Git for Windows plus the Windows ssh-agent [A5, A6].

### 2.3 Salesforce CLI
- Salesforce's setup guide: *"The Salesforce CLI works best within the native Windows command prompt
  (cmd.exe) and Microsoft PowerShell. We do not recommend using the Salesforce CLI with a Linux terminal
  emulator, such as WSL, cygwin, or MinGW."*
- *Windows Performance Suggestions* page:
  - use a local, non-OneDrive file system;
  - install with the official installer and exclude `C:\Program Files\Salesforce CLI` from Defender;
  - exclude the project folder.
- A Windows CLI driven from a WSL wrapper breaks on path translation (Illuminated Cloud thread).
- **Answer to "would the CLI perform better outside WSL?":** yes, for Windows-side projects. A WSL `sf` on
  `/mnt/c` pays the 14× 9P cost on every metadata read. A WSL `sf` on WSL disk is fast, but then
  Windows-side editors and Obsidian can't reach the files fast.
- MinGW/MSYS2 caveat: `sf` itself runs as a Windows node program (installed by mise for Windows). fish only
  launches it, so `sf` never runs *inside* the POSIX layer. The caveat applies to running node under MSYS2,
  which we don't do. To verify in Wave 6 with `sf project deploy validate`.

### 2.4 The shell: can Linux fish run "natively"?
- fish has no native Win32 build; issue #10155 was closed as a duplicate.
- fish ≥ 4.1 officially supports **Cygwin/MSYS2** (release notes: "Cygwin support has been reintroduced").
- MSYS2 ships `fish 4.9.3-2`, with MSYS2-specific WezTerm and Windows Terminal fixes in 4.1–4.2.
- mise for Windows supports `mise activate fish` **inside MSYS2** and writes PATH in MSYS2 form
  (mise docs, *Windows shells*).
- Trade-off: MSYS2 emulates `fork`, so fork-heavy *shell scripts* are slower (Git Bash 7.6× in §2.1).
  Interactive use, and running native `.exe` tools from fish, is not fork-heavy.
- Alternative: PowerShell 7 + oh-my-posh (`config/shell/fish/.config/fish/tokyo.omp.json` already
  exists). That's native, but it means a second shell config and a separate bootstrap backend in PowerShell.

### 2.5 Dev Drive
- Microsoft: ReFS Dev Drive plus Defender **performance mode** (asynchronous scanning) gives "up to 30%
  better build times".
- Independent measurement with Defender on and no exclusions:
  - fresh worktree 13.79 s on C: versus 10.17 s on the Dev Drive;
  - `npm ci` 7.10 s versus 5.61 s;
  - delete 2.01 s versus 0.85 s.

### 2.6 Native Windows status of every tool we use

| Linux item (repo source) | Windows-native equivalent | Install source [A4] | Config location on Windows | Verdict |
|---|---|---|---|---|
| fish (`config/shell/fish`) | fish 4.9 in MSYS2 | MSYS2 pacman | `~/.config/fish` with `HOME=%USERPROFILE%` | ✅ [A1] |
| oh-my-posh prompt (`omp` step) | oh-my-posh.exe | winget `JanDeDobbeleer.OhMyPosh` | same `tokyo.omp.json` | ✅ |
| WezTerm (`config/terminal/wezterm`) | wezterm-gui.exe | winget (already in `windows/apps.txt`) | `%USERPROFILE%\.config\wezterm\wezterm.lua` (already branches on `target_triple:find('windows')`, line 297) | ✅ needs `default_prog` → fish |
| Neovim (`config/editor/nvim`) | nvim.exe | winget `Neovim.Neovim` | `%LOCALAPPDATA%\nvim` | ✅ needs a C compiler for treesitter: **zig** (winget `zig.zig`) |
| yazi (`config/terminal/yazi`) | yazi.exe | winget `sxyazi.yazi` | `%APPDATA%\yazi\config` | ✅ uses `file.exe` from Git for Windows (`YAZI_FILE_ONE`) |
| lazygit, fd, ripgrep, fzf, jq, bat-less tools (`scripts/packages.txt`) | native .exe | winget (`JesseDuffield.lazygit`, `sharkdp.fd`, `BurntSushi.ripgrep.MSVC`, `junegunn.fzf`, `jqlang.jq`) | — | ✅ |
| fastfetch | fastfetch.exe | winget `Fastfetch-cli.Fastfetch` | `~/.config/fastfetch` | ✅ |
| herdr (`config/terminal/herdr`) | herdr.exe (native Windows is GA; ConPTY) | `irm https://herdr.dev/install.ps1 \| iex` | `%APPDATA%\herdr\config.toml` | ✅ with documented limits (no live handoff) |
| mise (`config/shell/mise`) | mise.exe | `irm https://mise.run/powershell \| iex` | `~/.config/mise/config.toml` (**probe in W0**) | ✅ core tools + npm backend; no asdf plugins |
| node, java temurin-21 (mise) | via mise for Windows | mise | — | ✅ |
| `npm:@salesforce/cli` (mise) | sf for Windows | mise npm backend, or the official installer | `%LOCALAPPDATA%\sf` | ✅ **plus Defender exclusions** |
| sf plugins (`scripts/sf-plugins.txt`) | same | `sf plugins install` | — | ⚠ the modeler plugin builds native modules with node-gyp → needs MSVC (already needed for Tauri) |
| Claude Code (mise `claude`) | native Windows build (runs commands through Git Bash) | mise | — | ✅ |
| git + github-cli | Git for Windows + gh | winget `Git.Git`, `GitHub.cli` | `~/.gitconfig` | ✅ [A5] |
| ssh key + agent (`git` step) | Windows OpenSSH agent | Windows optional feature (client present by default) | `~/.ssh` | ✅ [A6] |
| Obsidian | Obsidian.exe | winget (already) | vault in `<Projects>\obisidian-journal` | ✅ needs A5 + A6 |
| Tauri toolchain | MSVC Build Tools + rustup msvc + WebView2 + node | winget `Microsoft.VisualStudio.2022.BuildTools` (with workload), `Rustlang.Rustup` | — | ✅ (already proven by `tauri-app/docs/BUILD_AND_RUN.md`) |
| Hermes Agent | native Windows (Tier 1) | `iex (irm https://hermesagent.com/install.ps1)` | `%LOCALAPPDATA%\hermes` | ✅ (separate data from WSL `~/.hermes`) |
| stow (`stow` step) | **no stow** → link table + native symlinks (Developer Mode) | — | — | 🔁 new `links` step |
| systemd services, snapper, pacman, aur, flatpak, appimage, hypr/noctalia/uwsm/gtk/qt6ct | none | — | — | ❌ not on Windows (profile excludes them) |
| Vivaldi look, OBS, Bruno, swash | Windows apps exist; their config steps are Linux-path based | winget | — | ⏸ out of scope (YAGNI) unless asked |

## 3. Target layout on a Windows PC

```
C:\msys64\                         MSYS2 (fish, python, jq; MSYS2_PATH_TYPE=inherit)
%USERPROFILE%\                     = MSYS2 $HOME (db_home: windows)
  .config\fish\  -> repo config/shell/fish/.config/fish        (symlink)
  .config\wezterm\ -> repo …/wezterm/.config/wezterm           (symlink)
  .config\mise\  -> repo …/mise/.config/mise                   (symlink)
  .config\fastfetch\ -> repo …                                 (symlink)
  .ssh\ id_ed25519_github(.pub), known_hosts, config           (copied, not linked)
%LOCALAPPDATA%\nvim -> repo config/editor/nvim/.config/nvim    (symlink)
%APPDATA%\yazi\config -> repo config/terminal/yazi/.config/yazi
%APPDATA%\herdr -> repo config/terminal/herdr/.config/herdr
%USERPROFILE%\Projects\  [A3]       dotfiles, obisidian-journal, tauri-app, tramontina-*, …
```

## 4. Waves (authoritative schedule)

| Wave | Outcome the user sees | Depends on |
|---|---|---|
| W0 | The agent can run commands in the test VM over SSH; probe facts recorded | — |
| W1 | `bootstrap.sh` knows a `windows` profile (detection, registry, wizard) | W0 |
| W2 | MSYS2 + winget step: every tool in §2.6 installed by the bootstrap | W1 |
| W3 | `links` step: configs linked, fish starts in WezTerm with the same prompt | W2 |
| W4 | git + SSH agent: `ssh -T` works everywhere; Obsidian Git plugin pushes | W3 |
| W5 | Repos cloned into `C:\Users\<you>\Projects`, Obsidian vault opens | W4 |
| W6 | Salesforce: mise sf + plugins + Defender exclusions; deploy validate works | W5 |
| W7 | Tauri: MSVC + rustup; `npm run tauri dev` from fish | W5 |
| W8 | Unattended install runs the native bootstrap; all WSL code removed [A2, A9] | W2–W7 |
| W9 | Fresh-install acceptance in the VM + docs | W8 |

Branch policy: the user decides (no branches without his OK). Commits only by the user, after each wave's
full gate.

---

## W0: test access and probes

### Task 0.1: the test VM accepts the host's SSH key (`--target vm` only)

**Objective:** `build_unattend.py --target vm --ssh-pubkey FILE` installs OpenSSH Server in the VM, trusts
that key and makes PowerShell the SSH shell. `--target pc` never does this.

**Files:**
- Modify: `windows/build_unattend.py` (argparse + `render()` gets `ssh_pubkey=None`)
- Create: `windows/vm-ssh.ps1`
- Modify: `windows/specialize.ps1` (call `vm-ssh.ps1` when present)
- Test: `tests/python/test_windows_unattend.py`

**Step 1: failing test** (append to class `Unattend`, which has `self.mod`):

```python
    def test_vm_target_can_trust_the_hosts_ssh_key(self):
        key = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKey host'
        vm = ET.fromstring(self.mod.render('user', 'pw', 'vm', ssh_pubkey=key))
        files = {f.get('path'): f.text for f in vm.iter(f'{X}File')}
        self.assertEqual(files[SCRIPTS + 'vm-ssh.key'], key + '\n')
        self.assertIn(SCRIPTS + 'vm-ssh.ps1', files)
        pc = ET.fromstring(self.mod.render('user', 'pw', 'pc', ssh_pubkey=key))
        self.assertNotIn(SCRIPTS + 'vm-ssh.key', {f.get('path') for f in pc.iter(f'{X}File')})
        script = (WIN / 'vm-ssh.ps1').read_text()
        for marker in ('OpenSSH.Server', 'administrators_authorized_keys', "Set-Service sshd -StartupType Automatic",
                       'DefaultShell', '/inheritance:r'):
            self.assertIn(marker, script)
```

Before writing it, check that `X` and `SCRIPTS` are the module-level names the existing `<File>` tests use:
`grep -n "^X =\|^SCRIPTS =" tests/python/test_windows_unattend.py`. If they're named differently, use the
real names.

**Step 2:** run `cd tests/python && python3 -m unittest test_windows_unattend 2>&1 | tail -3`.
Expected: `FAILED (errors=1)` (`render() got an unexpected keyword argument 'ssh_pubkey'`).

**Step 3: implement.**

`windows/vm-ssh.ps1`:

```powershell
# Test VMs only (build_unattend.py --target vm --ssh-pubkey): lets the host run checks over SSH.
# Runs as SYSTEM during specialize. Never part of --target pc.
$dir = 'C:\Windows\Setup\Scripts'
$key = Get-Content "$dir\vm-ssh.key" -Raw
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
$auth = 'C:\ProgramData\ssh\administrators_authorized_keys'
New-Item -ItemType Directory -Force (Split-Path $auth) | Out-Null
Set-Content -Path $auth -Value $key.Trim() -Encoding ascii
icacls $auth /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F' | Out-Null
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -PropertyType String -Force `
    -Value 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' | Out-Null
Set-Service sshd -StartupType Automatic
Start-Service sshd
```

Note: this file uses PowerShell backticks. It's a repo file, not pasted through Telegram, so it's safe.

In `windows/build_unattend.py`:
- add `'vm-ssh.ps1'` to the files embedded **only when** `target == 'vm' and ssh_pubkey`;
- add `vm-ssh.key` with content `ssh_pubkey.strip() + '\n'`;
- add the argparse option `--ssh-pubkey PATH` (read the file).

Implementer: open `render()` and the `files = ''.join(...)` expression around line 73. Build the list as
`names = list(EMBEDDED)`, append for vm, and emit the key with the same `<File path=...>` template the loop
uses.

In `windows/specialize.ps1`, append:

```powershell
if (Test-Path 'C:\Windows\Setup\Scripts\vm-ssh.ps1') { & 'C:\Windows\Setup\Scripts\vm-ssh.ps1' }
```

**Step 4:** the same unittest command. Expected `OK`. Then run the full gate:
`./tests/run_all.sh > "$TMPDIR/g.log" 2>&1; echo GATE_EXIT=$?`. Expected: `GATE_EXIT=0`, Python 553.

### Task 0.2: probe script (read-only facts the later waves rely on)

**Objective:** one PowerShell script, run in the VM over SSH, that prints facts the plan currently
**assumes**.

**Files:** Create `windows/probe.ps1` (read-only; no test needed beyond `pwsh`-free syntax, because it is a
diagnostic).

```powershell
# Read-only facts for the Windows-native plan. Run: ssh <vm> powershell -File C:\…\probe.ps1
$ErrorActionPreference = 'Continue'
function Row($k, $v) { '{0,-28} {1}' -f $k, $v }
Row 'windows build'      ([Environment]::OSVersion.Version)
Row 'developer mode'     ((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -ea 0).AllowDevelopmentWithoutDevLicense)
Row 'winget'             ((winget --version) 2>&1)
Row 'git on PATH'        ((Get-Command git -ea 0).Source)
Row 'ssh on PATH'        ((Get-Command ssh -ea 0).Source)
Row 'ssh-agent service'  ((Get-Service ssh-agent -ea 0).StartType)
Row 'mise config dir'    ((& mise.exe doctor --json 2>$null | ConvertFrom-Json).dirs.config)
Row 'msys2'              (Test-Path C:\msys64\usr\bin\fish.exe)
Row 'defender realtime'  ((Get-MpPreference).DisableRealtimeMonitoring -eq $false)
```

The `mise config dir` row is empty until W2 installs mise; rerun the probe after W2.

**Step:** **HOST**:
`scp windows/probe.ps1 user@<vm-ip>:probe.ps1 && ssh user@<vm-ip> powershell -File probe.ps1`.
Expected: 9 rows. Record them in §1 of this plan (labelled with the date) before W1.

### Task 0.3: first SSH connection (user, host key)

**HOST** (the user runs it, because the host key must be accepted by a person; never disable
StrictHostKeyChecking): `ssh user@<vm-ip> hostname`. Expected: the VM's computer name. The IP comes from
`virsh -c qemu:///system domifaddr win11`.

**W0 handoff:** gate counts, probe output, VM IP, files to commit: `windows/build_unattend.py`,
`windows/vm-ssh.ps1`, `windows/specialize.ps1`, `windows/probe.ps1`,
`tests/python/test_windows_unattend.py`.

---

## W1: the `windows` profile exists

### Task 1.1: `detect_profile` recognises MSYS2

**Files:** Modify `scripts/lib.fish:96-104`. Test: `tests/test_lib.fish`.

**Step 1: failing test** (after `test_detect_profile_desktop`):

```fish
function test_detect_profile_windows_msys2
    set -l f (mktemp)
    echo 'MSYS_NT-10.0-26100 version 3.5.4-0bc1222b.x86_64 (runneradmin@fv-az1234) 2026-10-01' >$f
    set -l got (detect_profile $f)
    rm -f $f
    assert_eq windows "$got"
end
```

**Step 2:** `./tests/run_all.sh > "$TMPDIR/g.log" 2>&1; grep -a 'detect_profile_windows' "$TMPDIR/g.log"`.
Expected: `FAIL test_detect_profile_windows_msys2`.

**Step 3:** replace the function:

```fish
function detect_profile
    set -l version_file /proc/version
    set -q argv[1]; and set version_file $argv[1]
    if grep -qi microsoft $version_file 2>/dev/null
        echo wsl
    else if grep -qiE '^(MSYS|MINGW64|UCRT64|CYGWIN)_NT' $version_file 2>/dev/null
        echo windows
    else
        echo desktop
    end
end
```

**Step 4:** gate. Expected `# pass 67, fail 0`.

### Task 1.2: the registry accepts `windows`

**Files:** `scripts/bootstrap/registry.py:12`; test `tests/python/test_registry.py`.

**Step 1: failing test** (append to the test class):

```python
    def test_windows_is_a_known_profile(self):
        self.assertIn('windows', registry.PROFILES)
        reg = registry.load()
        self.assertEqual(reg.phases('windows'), [i for i in reg.order if 'windows' in reg.steps[i].profiles])
```

**Step 2:** `cd tests/python && python3 -m unittest test_registry 2>&1 | tail -1`. Expected `FAILED`.

**Step 3:** `PROFILES = ('desktop', 'wsl', 'windows')`.

**Step 4:** expected `OK`. `test_phase_order_per_profile_is_unchanged` stays green because desktop and wsl
are untouched.

### Task 1.3: the wizard knows the machine `windows`

**Files:** `scripts/bootstrap/setup.py` (lines 12, 68–74, 85, 254, 262); `scripts/bootstrap/setup_entry.py:43`;
test `tests/python/test_guided_setup.py:36-49`.

**Step 1: failing test.**
- Update the frozen dict assertion at `test_guided_setup.py:49` to
  `{'pc': 'desktop', 'vm': 'desktop', 'wsl': 'wsl', 'windows': 'windows'}`.
- Add:

```python
    def test_msys2_is_detected_as_windows(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write('MSYS_NT-10.0-26100 version 3.5.4\n')
        try:
            self.assertEqual(setup.detect_machine(Path(f.name), virt=lambda: 'none'), 'windows')
        finally:
            os.unlink(f.name)
```

Check the file's imports for `tempfile`/`os`/`Path` and add any that are missing.

**Step 2:** run it. Expected 2 failures.

**Step 3:**
- `MACHINES = {'pc': 'desktop', 'vm': 'desktop', 'wsl': 'wsl', 'windows': 'windows'}`.
- In `detect_machine`, after the `microsoft` check, add:

```python
        text = Path(version_file).read_text()
        if re.match(r'(MSYS|MINGW64|UCRT64|CYGWIN)_NT', text, re.I):
            return 'windows'
```

  `re` is already imported (§1 grep shows three `import re`; confirm that `setup.py` is one of them, else add
  it). Read the file once inside the `try` and reuse `text` for the `microsoft` test.
- `backend_inputs`: change `('desktop', 'wsl')` to `registry.PROFILES` (import `registry`, which is already
  on `sys.path` in that folder).
- argparse `choices=registry.PROFILES`.
- Line 262 and `setup_entry.py:43`: map `windows` → machine `'windows'` the same way `wsl` is mapped.
- `virt()` calls `systemd-detect-virt`, which doesn't exist on MSYS2. The windows return happens before
  `virt()` runs, so nothing else changes.

**Step 4:** focused test, then gate. Expected Python 555.

### Task 1.4: `profiles.fish` case for windows

**Files:** `scripts/bootstrap/profiles.fish` (`set_profile_vars`). Test: `tests/test_bootstrap.fish`.

**Step 1: failing test:**

```fish
function test_windows_profile_lists_only_windows_steps
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only verify 2>&1)
    assert_contains 'Phase: verify' $out
end
```

**Step 2:** expected FAIL (`set_profile_vars` returns 1 → unknown profile).

**Step 3:** add before `case '*'`:

```fish
        case windows
            # No stow: the links step reads scripts/links-windows.txt. Native Windows apps,
            # driven from fish inside MSYS2 (docs/WINDOWS-NATIVE.md).
            set -g STOW_PACKAGES
            set -g PHASES (registry_list phases windows)
```

In W1 only `verify` gets `windows` in its `profiles`. Each other shared step (`mise`, `npm`, `sfplugins`,
`omp`, `herdr`, `git`, `repos`) gets it in the wave that gives it a Windows-ready dependency chain. The
registry rejects a step whose dependencies (e.g. `stow`) don't run earlier in the same profile.
(Deviation recorded in the W1 handoff.)

**Done in W1, deviations from this text:**
- `registry_list` (`profiles.fish`) ended in `string split`, which exits 1 when there is nothing to split.
  Any one-step profile therefore "failed" `set_profile_vars`. It now returns python's status only.
- The `--help` loop and the "valid profiles" message in `cli.fish` list `windows`; `registry.py`'s usage
  line derives from `PROFILES`.
- The test asserts `Phase: verification` (the real header), not `Phase: verify`.
- Known gap for W2+: `verify` on the windows profile still checks Linux-only items (e.g. the Bibata
  cursor). Every wave that adds a windows step must also make verify skip Linux-only checks on windows.

**Step 4:** gate. The golden (`tests/fixtures/verifier-golden.json`) may change. If
`test_behaviour_matches_the_recorded_golden` fails, regenerate it with
`python3 -B tests/python/verifier_golden.py > tests/fixtures/verifier-golden.json` and **read the diff**:
only `windows` keys may be added.

**W1 handoff:** gate fish 68 / Python 555 (recount from the actual run), files list.

---

## W2: MSYS2 and the winget step

### Task 2.1: data files

Create `scripts/winget-dev.txt`. Every row is a winget ID, verified with `winget show --id <id> --exact` in
the VM over SSH **before** committing. Any ID that fails is replaced, and the replacement is noted in the
handoff.

```
# Native Windows tools for the windows profile (winget IDs). Apps live in windows/apps.txt.
Git.Git
GitHub.cli
JanDeDobbeleer.OhMyPosh
Neovim.Neovim
zig.zig
sxyazi.yazi
JesseDuffield.lazygit
sharkdp.fd
BurntSushi.ripgrep.MSVC
junegunn.fzf
jqlang.jq
Fastfetch-cli.Fastfetch
MSYS2.MSYS2
```

Create `scripts/msys2-packages.txt`:

```
# MSYS2 packages: only what the bootstrap engine itself needs (fish + POSIX python for the wizard).
fish
python
jq
```

### Task 2.2: `winget` step (TDD)

**Files:**
- `scripts/bootstrap/modules.toml`: new step after `packages`:

```toml
[[step]]
id = "winget"
title = "Windows tools"
why = "Installs git, nvim, yazi, lazygit and the other native Windows tools with winget."
backend = "windows"
profiles = ["windows"]
inputs = ["scripts/winget-dev.txt"]
verify_each = ["winget.exe", "list", "--id", "{row}", "--exact"]
```

  Implementer: check how `verify_each` is spelled in existing steps (`grep -n verify_each
  scripts/bootstrap/modules.toml`) and copy that form.
- Create `scripts/bootstrap/phases/windows.fish`.
- Test in `tests/test_bootstrap.fish`.

**Step 1: failing test:**

```fish
function test_winget_phase_installs_each_listed_id
    set -l out (fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only winget 2>&1)
    for id in Git.Git Neovim.Neovim sxyazi.yazi MSYS2.MSYS2
        assert_contains "winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity" $out; or return 1
    end
end
```

**Step 2:** expected FAIL.

**Step 3:** `scripts/bootstrap/phases/windows.fish`:

```fish
# Native Windows steps for the windows profile (fish inside MSYS2 drives .exe tools).

function phase_winget
    log_info "Phase: Windows tools (winget)"
    set -l failures 0
    for id in (selected_read_list $REPO_ROOT/scripts/winget-dev.txt)
        if test $DOTFILES_DRY_RUN -eq 0; and winget.exe list --id $id --exact >/dev/null 2>&1
            log_skip "$id already installed"
            continue
        end
        if not run winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
            log_error "winget could not install $id"
            set failures (math $failures + 1)
        end
    end
    test $failures -eq 0
end
```

`selected_read_list` and `run` already exist (they're used by `phase_sfplugins`). In dry-run, `run` prints
the command; that's the string the test matches.

**Step 4:** gate green.

### Task 2.3: first-time MSYS2 bootstrap from PowerShell

There's a chicken-and-egg problem: fish and python live in MSYS2, so the very first step can't be fish.

Create `windows/bootstrap.ps1`, the Windows counterpart of `get.sh`:

```powershell
# One-line start on Windows (PowerShell, not admin):
#   irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/bootstrap.ps1 | iex
# Installs MSYS2 + Git, clones the dotfiles, then hands off to ./bootstrap.sh inside MSYS2 fish.
$ErrorActionPreference = 'Stop'
foreach ($id in 'Git.Git', 'MSYS2.MSYS2') {
    winget.exe install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
}
$msys = 'C:\msys64'
# Inherit the Windows PATH (Git for Windows, winget tools) and use the Windows home as $HOME.
[Environment]::SetEnvironmentVariable('MSYS2_PATH_TYPE', 'inherit', 'User')
[Environment]::SetEnvironmentVariable('MSYS', 'winsymlinks:nativestrict', 'User')
$env:MSYS2_PATH_TYPE = 'inherit'; $env:MSYS = 'winsymlinks:nativestrict'
$nsswitch = "$msys\etc\nsswitch.conf"
(Get-Content $nsswitch) -replace '^db_home:.*', 'db_home: windows' | Set-Content $nsswitch -Encoding ascii
& "$msys\usr\bin\bash.exe" -lc 'pacman -Syu --noconfirm; pacman -S --needed --noconfirm fish python jq'
$repo = Join-Path $env:USERPROFILE 'Projects\dotfiles'   # same place as get.sh on Linux ($HOME/Projects)
if (-not (Test-Path $repo)) { git.exe clone https://github.com/rafaelsm993/dotfiles $repo }
$posix = & "$msys\usr\bin\cygpath.exe" -u $repo
& "$msys\usr\bin\bash.exe" -lc "cd '$posix' && ./bootstrap.sh"
```

Test (append to `tests/python/test_windows_unattend.py`, class `Lists`):

```python
    def test_windows_one_line_start_hands_off_to_the_same_bootstrap(self):
        ps = (WIN / 'bootstrap.ps1').read_text()
        for marker in ("'MSYS2.MSYS2'", 'MSYS2_PATH_TYPE', 'winsymlinks:nativestrict', 'db_home: windows',
                       'pacman -S --needed --noconfirm fish python jq', './bootstrap.sh'):
            self.assertIn(marker, ps)
```

RED → write the file → GREEN → gate.

**Live check (VM over SSH, not run here):**
`ssh user@<vm> "powershell -c \"irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/<branch>/windows/bootstrap.ps1 | iex\""`.
It needs a push first. Expected: the wizard's first screen appears in the SSH session. Interactive runs
happen in the VM's terminal.

**Risk check in this wave:** `pacman -Syu` in MSYS2 may need two runs (core update). If the first run exits
non-zero with "core packages updated", run it twice in a row (`pacman -Syu --noconfirm; pacman -Syu
--noconfirm`). Decide from the real output, not in advance.

---

### W2 result (2026-12-25, live in the VM over SSH)

- All 13 winget IDs exist (`winget show`). The first run installed 12; Git was already there. The second run
  skipped all 13. `exit: 0`.
- fish in MSYS2 finds every tool: Git for Windows `2.56.1.windows.2`, nvim `0.13.0`, yazi/lazygit/fd/rg/
  fastfetch/zig via `WinGet\Links`, oh-my-posh via `WindowsApps`.
- `jq` resolves to MSYS2's `/usr/bin/jq` first. The winget `jqlang.jq` row is redundant; it's kept until a
  native consumer is shown not to need it.

Deviations found by the live runs (each with a RED test first):
1. **MSYS2 first-start setup never ran.** `/etc/profile` runs `/etc/post-install/*.post` (keyring, `/dev/shm`,
   `/etc/mtab`) only when `$HOME` does not exist, and Windows sshd (and some tools) set `HOME`. Without it
   pacman fails with "keyring is not writable". `bootstrap.ps1` now runs those scripts explicitly and throws
   if `etc\pacman.d\gnupg` is still missing.
2. **`bootstrap.sh` refused MSYS2** ("This script targets Arch Linux") and would have run
   `sudo pacman -S fish git stow python`. It now has an `uname -o = Msys` branch that only checks that fish
   and python3 exist.
3. **The fish preflight** also required `/etc/arch-release`. On the windows profile it now requires MSYS2
   (it warns in dry runs on the Linux test host and refuses real runs elsewhere).
4. **`bootstrap.fish` sources a fixed list of phase files.** `windows` was added to it.
5. **`bootstrap.ps1` exited 0 when the bootstrap failed.** It now ends with `exit $LASTEXITCODE`.
6. `irm | iex` takes no arguments, so `DOTFILES_BOOTSTRAP_ARGS` passes options (used for SSH checks).
7. Frozen contract tests updated on purpose: `BACKENDS` gains `winget`, and the fail-closed fixture gains a
   winget row (with no rows, verify passed trivially).
- Gotcha for SSH probes: PowerShell 5.1 splits native-command arguments that contain `"`. Run bash with a
  `.sh` file, never an inline `-lc "..."` that has double quotes.
- Flaky under host load: `test_setup_ui …test_real_sigint_restores_terminal_without_start`. It failed once
  while the VM was busy and passed on the rerun.

## W3: links instead of stow; the terminal feels like Linux

### Task 3.1: link table

Create `scripts/links-windows.txt` (`repo path | Windows target`; `%VAR%` expands at run time):

```
# Config links for the windows profile (replaces stow). Needs Developer Mode (unprivileged symlinks).
config/shell/fish/.config/fish        | %USERPROFILE%/.config/fish
config/terminal/wezterm/.config/wezterm | %USERPROFILE%/.config/wezterm
config/shell/mise/.config/mise        | %USERPROFILE%/.config/mise
config/shell/fastfetch/.config/fastfetch | %USERPROFILE%/.config/fastfetch
config/editor/nvim/.config/nvim       | %LOCALAPPDATA%/nvim
config/terminal/yazi/.config/yazi     | %APPDATA%/yazi/config
config/terminal/herdr/.config/herdr   | %APPDATA%/herdr
```

`config/shell/mise` depends on the W0 probe row "mise config dir". If mise reports another directory, use it.

### Task 3.2: `links` step (TDD)

`modules.toml`:

```toml
[[step]]
id = "links"
title = "Dotfiles links"
why = "Links the config files from this repo to where the Windows apps read them (no stow on Windows)."
backend = "windows"
profiles = ["windows"]
depends = ["winget"]
inputs = ["scripts/links-windows.txt"]
```

Failing test (`tests/test_bootstrap.fish`):

```fish
function test_links_phase_links_nvim_to_localappdata
    set -l out (env LOCALAPPDATA=/c/Users/u/AppData/Local USERPROFILE=/c/Users/u APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only links 2>&1)
    assert_contains "ln -sfn $REPO_ROOT/config/editor/nvim/.config/nvim /c/Users/u/AppData/Local/nvim" $out
end
```

Implementation (append to `phases/windows.fish`):

```fish
# Windows env paths (C:\...) as MSYS2 paths; on the Linux test host there is no cygpath, so keep them as is.
function _winpath_u --argument-names p
    if type -q cygpath
        cygpath -u $p
    else
        echo $p
    end
end

# "repo path | %VAR%/rest" rows -> native symlinks (MSYS=winsymlinks:nativestrict makes ln -s real NTFS links).
function phase_links
    log_info "Phase: dotfiles links (Windows)"
    for row in (read_list $REPO_ROOT/scripts/links-windows.txt)
        set -l parts (string split -m1 '|' -- $row | string trim)
        set -l var (string match -rg '^%([A-Z]+)%' -- $parts[2])
        set -l base (_winpath_u $$var)
        set -l target (string replace -r '^%[A-Z]+%' -- $base $parts[2])
        if test -L $target; and test (readlink $target) = $REPO_ROOT/$parts[1]
            log_skip "$target already linked"
            continue
        end
        if test -e $target; and not test -L $target
            run mv $target $target.pre-dotfiles; or return 1
        end
        run mkdir -p (dirname $target); or return 1
        run ln -sfn $REPO_ROOT/$parts[1] $target; or return 1
    end
end
```

The test passes POSIX-style env values, so `_winpath_u` returns them unchanged on the host. RED → GREEN → gate.

### Task 3.3: WezTerm starts fish on Windows

Modify `config/terminal/wezterm/.config/wezterm/wezterm.lua:297-298`:

```lua
if wezterm.target_triple:find('windows') then
  -- Native Windows: fish from MSYS2, Windows PATH inherited, the Windows home as $HOME.
  config.default_prog = { 'C:/msys64/usr/bin/fish.exe', '-l' }
  config.set_environment_variables = { MSYS2_PATH_TYPE = 'inherit', CHERE_INVOKING = '1', MSYS = 'winsymlinks:nativestrict' }
end
```

Test: add a lua-text assertion to an existing wezterm test if one exists
(`grep -rln "wezterm.lua" tests/`). Otherwise add to `tests/python/test_windows_unattend.py`:

```python
    def test_wezterm_on_windows_starts_msys2_fish(self):
        lua = (ROOT / 'config/terminal/wezterm/.config/wezterm/wezterm.lua').read_text()
        self.assertIn("'C:/msys64/usr/bin/fish.exe', '-l'", lua)
        self.assertNotIn("'wsl.exe', '-d', 'archlinux'", lua)
```

WSL is gone [A2], so nothing else needs a WezTerm entry for it.

### Task 3.4: fish config guards for Windows

Some `conf.d` files assume Linux: `ssh-agent.fish` (systemd socket) and `android.fish` (Linux SDK path).
For each file in `config/shell/fish/.config/fish/conf.d/`, add one line at the top when it is Linux-only:

```fish
test (uname -o) = Msys; and return
```

Test (`tests/test_bootstrap.fish`): source each conf.d file under a fake `uname` that prints `Msys` and
assert there's no error output. The implementer lists the files after reading each one; none is changed
without reading it first.

**Live check (VM, not run here):** open WezTerm. Expected: the same oh-my-posh prompt, `nvim --version`,
`yazi --version` and `lazygit --version` all work, and `which git` →
`/c/Program Files/Git/cmd/git`. In the GPU-less VM, WezTerm needs `config.front_end = 'Software'` when
`os.getenv('DOTFILES_VM')` is set; add that only if the VM check fails.

---

### W3 result (2026-12-25, live in the VM over SSH)

- `./bootstrap.sh --non-interactive --only links`: the first run linked 5 configs, the second skipped all 5. Both
  exit 0. Windows `dir /AL` shows real `<SYMLINKD>` entries. Developer Mode = 1.
- Apps read the links: fish `$__fish_config_dir=/c/Users/user/.config/fish` with vi bindings and the
  oh-my-posh prompt; nvim `MYVIMRC=C:/Users/user/AppData/Local/nvim/init.lua`, and treesitter parsers compiled
  on first start (zig works as the C compiler); fastfetch runs.

Deviations from the text above:
- The link targets were measured in the VM (nvim `stdpath('config')`, `fastfetch --list-config-paths`, fish
  `$__fish_config_dir`) or taken from the docs (yazi `%AppData%\yazi\config`). **herdr and mise rows are
  deferred** to the waves that install them on Windows.
- Developer Mode: `windows/developer-mode.ps1` is idempotent and elevates only when it's off. `phase_links`
  runs it, and `specialize.ps1` sets it on new installs. The R4 probe showed it was off.
- Shared helpers `_windows_link_rows` / `windows_links_ok` are used by the backend (skip) and by the wizard
  verifier `setup_tasks._windows_links`. Don't name it `_links`, which is the stow verifier's helper.
- WezTerm: `default_prog` is MSYS2 fish with `MSYS2_PATH_TYPE`/`MSYS`/`CHERE_INVOKING`. The opacity file falls
  back to `TEMP`/`USERNAME`.
- fish `conf.d`: all 8 files were read. Each already checks before acting (paths, sockets, `command -q`), so no
  guards were added (Task 3.4 not needed).
- Frozen tables updated on purpose: `BACKENDS.links`, `DEPENDENCIES.links=('winget',)`.
- Still open: the WezTerm GUI check in the VM (needs the user's desktop session; the VM has no GPU).

## W4: git and SSH, the same "passphrase once" behavior

### Task 4.1: `git` step on Windows

`scripts/bootstrap/phases/shell.fish` `github_ssh` already restores or imports the key and checks it with
`ssh -T`. On Windows it must use the **Windows** agent. Add this before `github_ssh_check $key`:

```fish
    if test $PROFILE = windows
        github_ssh_windows_agent $key; or return 1
    end
```

and:

```fish
# Windows OpenSSH agent (a service): keys added once survive reboots, for every app (Obsidian, nvim, herdr).
function github_ssh_windows_agent --argument-names key
    run powershell.exe -NoProfile -Command "if ((Get-Service ssh-agent).StartType -ne 'Automatic') { Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command','Set-Service ssh-agent -StartupType Automatic; Start-Service ssh-agent' }"; or return 1
    set -l winssh /c/Windows/System32/OpenSSH
    run git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe; or return 1
    if not $winssh/ssh-add.exe -l 2>/dev/null | string match -q "*"(ssh-keygen -lf $key.pub | string split ' ')[2]"*"
        log_info "Unlocking the GitHub key into the Windows agent (type its passphrase once; it is kept across reboots)"
        $winssh/ssh-add.exe (cygpath -w $key); or return 1
    end
end
```

`github_ssh_check` calls `ssh`. On Windows that must be the Windows `ssh.exe`, because MSYS2's ssh can't
reach the Windows agent's named pipe. Fix this through PATH: W2 doesn't install MSYS2 `openssh`, and
`MSYS2_PATH_TYPE=inherit` puts `C:\Windows\System32\OpenSSH` on PATH. Add a test that the windows profile
does **not** run `systemctl --user enable --now ssh-agent.socket`. The current unconditional call (from the
WSL fix) must become `test $PROFILE != windows; and run systemctl …`.

Tests (`tests/test_bootstrap.fish`), modelled on `test_git_phase_on_wsl_starts_the_ssh_agent_too`:

```fish
function test_git_phase_on_windows_uses_the_windows_agent
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only git 2>&1)
    rm -rf $backup
    assert_contains 'git config --global core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe' $out; or return 1
    if string match -q -- '*ssh-agent.socket*' $out
        echo '  systemd agent on windows'; return 1
    end
end
```

### Task 4.2: Obsidian works with no extra steps

There's nothing to build beyond A5/A6 plus the vault living on NTFS (W5). Acceptance:
- **Live (VM):** open the vault and press `Ctrl+P` → "Git: Commit-and-sync". Expected: the notice
  "Pushed N files" and no `cannot run git command`.
- **Over SSH:** `git -C $env:USERPROFILE/Projects/obisidian-journal log -1 --format=%s` shows the plugin's commit.

---

## W5: projects in `C:\Users\<you>\Projects`

### Task 5.1: `repos` on Windows clones into `$HOME/Projects`

With MSYS2's `db_home: windows`, `$HOME` is `/c/Users/<you>`, so the Linux default `$HOME/Projects` already
lands in `C:\Users\<you>\Projects` [A3]. Expected change: **none in code**; this task proves it.

**Step 1: test** (`tests/test_bootstrap.fish`):

```fish
function test_repos_on_windows_clone_into_home_projects
    set -l out (env HOME=/c/Users/u fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only repos 2>&1)
    assert_contains '/c/Users/u/Projects/' $out
end
```

**Step 2:** run the gate. If it passes immediately, the behavior already holds: keep the test as a guard and
note "already holds" in the handoff. If it fails, read `scripts/bootstrap/phases/projects.fish` and
`scripts/bootstrap/github_repos.py`, find where the root is chosen (e.g. a FILES-drive branch), and make the
windows profile take the `$HOME/Projects` branch. Then GREEN.

Extract `dotfiles_projects_root` (echoes the clone root) into `scripts/lib.fish` **only if** W6.2 needs the
same value; that makes two consumers, otherwise inline it.

## W6: Salesforce, native

### Task 6.1: mise on Windows installs sf

The shared `mise` step already runs `mise install` from `config/shell/mise/.config/mise/config.toml`
(java temurin-21, node latest, `npm:@salesforce/cli`, claude, `npm:@github/copilot`).
- Add `windows` to the step's profiles (done in 1.4).
- In `phases/runtimes.fish`, guard anything Linux-only (the implementer reads the file and lists each guard
  in the handoff).

Test: `--profile windows --only mise --dry-run` contains `mise install`.

### Task 6.2: Defender exclusions (Salesforce's own advice)

New step `defender` (profiles `["windows"]`, `system = true`). It runs one elevated PowerShell call that adds
the exclusions Salesforce documents:

```fish
function phase_defender
    log_info "Phase: Defender exclusions for the Salesforce CLI and your projects"
    set -l sf (cygpath -w $HOME/AppData/Local/mise/installs)
    set -l projects (cygpath -w $HOME/Projects)
    run powershell.exe -NoProfile -Command "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command','Add-MpPreference -ExclusionPath ''$sf'',''$projects'''"
end
```

Test: dry-run contains `Add-MpPreference -ExclusionPath` and `Projects`.

### Task 6.3: sf plugins on Windows

`phase_sfplugins` works as is, except for the node-gyp cache path (`$HOME/.cache/node-gyp`). On Windows
node-gyp uses `%LOCALAPPDATA%\node-gyp\Cache`. Make the path in `sf_plugin_install` depend on the profile.
The modeler plugin needs MSVC: add `depends = ["mise", "msvc"]` for windows via a new `msvc` step (W7.1).

**Acceptance (VM over SSH, needs an org login by the user; not run here):**
`cd ~/Projects/tramontina-sf; sf project deploy validate --source-dir force-app/main/default/classes --target-org <alias> --dry-run`.
Expected: `Status: Succeeded`. Record the timing next to the same command on the Linux host for the handoff.

---

## W7: Tauri, built and run on Windows

### Task 7.1: `msvc` step

New step `msvc` (profiles `["windows"]`, `system = true`):

```fish
function phase_msvc
    log_info "Phase: C++ build tools (MSVC) for Rust, Tauri and native npm modules"
    run winget.exe install --id Microsoft.VisualStudio.2022.BuildTools --exact --silent --accept-package-agreements --accept-source-agreements --override "--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
end
```

Verify: `"C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe" -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`
prints a path. Note: tauri-app's docs show Build Tools **18** (VS 2026) on the user's laptop. Check
`winget search Microsoft.VisualStudio.BuildTools` in the VM and use the newest ID it lists.

### Task 7.2: `rust` step on Windows

The existing `rust` step is desktop-only (`package:pacman:rustup`). Add a windows backend:
`winget install Rustlang.Rustup`, then `rustup default stable-x86_64-pc-windows-msvc`. The test asserts both
strings in dry-run.

### Task 7.3: the Tauri project runs from fish

Nothing to change in the dotfiles. tauri-app's `scripts/dev.ps1` already runs natively. From fish:
`powershell.exe -File scripts/dev.ps1`. Add a fish abbreviation only if the user wants one (YAGNI;
open question Q-T).

**Acceptance (VM, not run here):** `cd ~/Projects/tauri-app; powershell.exe -File scripts/verify.ps1` →
all checks pass. Then `powershell.exe -File scripts/dev.ps1` opens the app window. The VM has no GPU, so
expect software WebView2. The real speed check happens on the user's PC.

---

## W8: the unattended install runs the native bootstrap; WSL removed

### Task 8.1: `first-logon.ps1` hands off to `windows/bootstrap.ps1`

- Replace `& "$dir\install-wsl.ps1"` with a launch of `bootstrap.ps1`: a new WezTerm window, or Windows
  Terminal in a VM, using the same QEMU check `install-wsl.ps1` uses today (move that check into
  `bootstrap.ps1`).
- Add `'bootstrap.ps1'` to `EMBEDDED` in `windows/build_unattend.py`.

Test (`tests/python/test_windows_unattend.py`, class `Lists`):

```python
    def test_first_logon_starts_the_native_bootstrap(self):
        logon = (WIN / 'first-logon.ps1').read_text()
        self.assertIn('bootstrap.ps1', logon)
        self.assertNotIn('install-wsl', logon)
        self.assertIn('bootstrap.ps1', load().EMBEDDED)
```

**8.1 done early (2026-12-25, before the fresh VM install):** `first-logon.ps1` starts `bootstrap.ps1` in WezTerm,
or in Windows Terminal in a QEMU VM. `EMBEDDED` swaps `install-wsl.ps1` + `wsl-init.sh` for `bootstrap.ps1`. The
files themselves and their tests stay until 8.2.

**Fresh install #1 (2026-12-25) hung at "Installing 58%"** for more than 50 minutes after `specialize.ps1`. The VM
was nearly idle (about 6 CPU-s/min, no disk or network traffic). New since the last good install: the OpenSSH
capability install inside specialize. The exact cause is unconfirmed, but it is the only heavy new step, so it
moved:
- `vm-ssh.ps1` now runs at the start of `first-logon.ps1` (try/catch, so it can't block the apps).
- The WSL `dism` features are no longer enabled in specialize (part of 8.2, done early).
- Developer Mode in specialize uses `Set-Value`, and `developer-mode.ps1` creates the key only when it's
  missing. Both used `New-Item -Force`, which empties an existing registry key.

**Fresh install #2 (2026-12-25):** setup and first logon completed. The SSH server came up on its own, Developer
Mode = 1, both WSL features Disabled, no distro, MSYS2 and the clone present. Two problems:
- The SPICE driver prompt "install this device software?" needed a manual Install: trusting the installer's
  signer (Red Hat) isn't enough. Still open.
- **The wizard stopped right after starting.** `bootstrap.fish --print-catalog-inputs` failed: fish could not
  parse `lib.fish`/`runtimes.fish`. Git for Windows ships `core.autocrlf=true` (system gitconfig), so the
  clone had CRLF line endings, and a trailing `\` then no longer continues the line. Earlier waves copied
  files with tar, so they never hit this. Fix: `.gitattributes` `* text=auto eol=lf` (all 419 text blobs were
  already LF; the test uses `git check-attr eol`).

### Task 8.2: delete every WSL piece [A2, A9]

Delete, in one green checkpoint:
- `windows/specialize.ps1` lines enabling `Microsoft-Windows-Subsystem-Linux` and `VirtualMachinePlatform`
  (seen still running in the 2026-12-25 fresh install), and their test markers;
- `windows/install-wsl.ps1` and `windows/wsl-init.sh`; drop both from `EMBEDDED`;
- from `tests/python/test_windows_unattend.py`: the tests that read those files, found with
  `grep -n "install-wsl\|wsl-init\|wsl.conf" tests/python/test_windows_unattend.py`. Today that's
  `test_wsl_init_writes_the_bootstraps_own_wsl_conf`, `test_wsl_install_runs_the_same_one_line_start_as_linux`,
  `test_windows_terminal_opens_arch_with_the_nerd_font` and the CRLF/`sh -n` checks on `wsl-init.sh`. The
  executor lists each deleted test in the handoff. The Windows Terminal font part moves into `bootstrap.ps1`
  only if Windows Terminal stays the VM terminal; otherwise it's deleted with them.
- [A9, assumed] the bootstrap `wsl` profile:
  - remove `wsl` from every `profiles = [...]` in `modules.toml`;
  - delete the `wslconf` step and its `phase_wslconf`;
  - delete `scripts/packages-wsl.txt` and `scripts/wsl.conf.template`;
  - remove `case wsl` in `profiles.fish`, `'wsl'` from `registry.PROFILES`, `MACHINES['wsl']` and
    `detect_profile`'s `microsoft` branch;
  - edit the matching frozen tests (`tests/python/test_registry.py` `WSL` list, `test_guided_setup.py`
    MACHINES dict, `tests/test_lib.fish` `test_detect_profile_wsl`, `tests/test_bootstrap.fish`
    `test_git_phase_on_wsl_starts_the_ssh_agent_too` and every `--profile wsl` test) in the same checkpoint.
- Find leftovers with
  `grep -rnE "wsl|WSL" --include=*.fish --include=*.py --include=*.toml --include=*.md . | grep -v .hermes/`.
  Every remaining hit must be a doc sentence explaining that WSL isn't used, or nothing.

Golden: regenerate `tests/fixtures/verifier-golden.json` and confirm the diff only removes `wsl` keys.

## W9: acceptance in the VM

1. **HOST:** rebuild the ISO:
   `python3 windows/build_unattend.py --user (whoami) --target vm --ssh-pubkey ~/.ssh/id_ed25519.pub --out /mnt/FILES/VMs/win11 --merge …`.
2. Fresh VM install (same procedure as `docs/WIN11-VM.md`), then snapshot `win-native-ready`.
3. Run the checks over SSH from the host. Each one has an exact expected result:

| Check (VM over SSH) | Expected |
|---|---|
| `C:\msys64\usr\bin\fish.exe -lc 'echo $PROFILE_NAME; detect_profile'` | `windows` |
| `git --version; (Get-Command git).Source` | `git version 2.x.windows.N`, `C:\Program Files\Git\cmd\git.exe` |
| `ssh -T git@github.com` | `Hi rafaelsm993!` |
| `(Get-Service ssh-agent).StartType` | `Automatic` |
| `fish -lc 'readlink $LOCALAPPDATA/nvim'` | the repo's `config/editor/nvim/.config/nvim` |
| `nvim --headless "+checkhealth nvim-treesitter" +qa` | no `ERROR` lines |
| `sf --version` | `@salesforce/cli/2.x win32-x64` |
| `Get-MpPreference \| Select -Expand ExclusionPath` | contains the mise installs folder |
| `cargo --version; rustup show active-toolchain` | `stable-x86_64-pc-windows-msvc` |
| `wsl.exe --list --quiet` | no distro listed (WSL not installed) [A2] |
| `./bootstrap.sh --status` (inside fish) | every selected step `done` |

4. Manual in the VM (screenshots): open the Obsidian vault and run Commit-and-sync → pushed; WezTerm (in
   Software mode in the VM) → fish prompt; PowerToys `Win+Enter` → terminal.
5. Docs: create `docs/WINDOWS-NATIVE.md` with what goes where (§3), the one-line start, and why WSL isn't
   used. Point `README.md` and `docs/FRESH-INSTALL.md` at it, and remove their WSL sections.
6. After the user approves the VM result [A8]: the same checks on his real Windows PC. Record the WezTerm and
   `npm run tauri dev` startup times there; that's the first speed evidence.

---

## 5. Tests and validation summary

- Every code task follows RED → GREEN → full gate. Each assertion targets a dry-run string or a file-text
  marker, which keeps the suite runnable on the Linux host. Live behavior is verified in the VM over SSH
  (W0 enables this), never on the user's machine.
- Expected test counts (base fish 66 / Python 552; counted from this plan's own test blocks):
  - W0: +1 Python.
  - W1: +2 fish, +3 Python (one frozen-dict assertion edited, not added).
  - W2: +1 fish, +1 Python.
  - W3: +1 fish, +1 Python, +1 conf.d guard (fish).
  - W4: +1 fish.
  - W5–W7: +1 fish each for repos-windows, defender, mise-windows, msvc, rust-windows = +5.
  - W8: +1 Python, then deletions [A2, A9]: the WSL tests listed in 8.2. The executor counts them from the
    grep and reports `before − deleted + added`.
  - The end state can't be predicted to the unit before 8.2's grep runs. The handoff must reconcile every
    wave's actual count against this ledger.

## 6. Risks, trade-offs and open questions

- **R1 MSYS2 is a POSIX layer.**
  - The engine is fork-heavy in places (`run`, `retry`, many `string`/`grep` calls) and will be slower than on
    Linux. It's a one-time setup, so that's acceptable.
  - The interactive shell launches native `.exe` tools, so day-to-day speed is native.
  - Rollback: if fish under MSYS2 proves unusable in W3's live check, switch A1 to PowerShell 7 +
    oh-my-posh. Only W3.3/3.4 change; the Windows backends stay valid because they call `.exe` tools.
- **R2 Path translation.**
  - MSYS2 converts `/c/...` arguments for native programs automatically, which sometimes mangles arguments
    that look like paths (e.g. `sf --target-org /foo`).
  - Use `MSYS2_ARG_CONV_EXCL='*'` in the sf wrapper only if W6 shows mangling.
- **R3 winget IDs and the Build Tools version drift.** W2.1 verifies every ID in the VM before commit.
- **R4 Developer Mode** is needed for unprivileged symlinks. `specialize.ps1` already runs as SYSTEM and can
  set `HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock\AllowDevelopmentWithoutDevLicense=1`.
  That's a one-line addition in W3 with a marker test, done if the probe (W0) shows it off.
- **R5 The GPU-less VM can't prove rendering speed** (WezTerm, WebView2). Speed claims get checked on the
  user's real Windows PC after the VM refinement [A8]; until then they stay labelled "unmeasured".
- **R8 Windows reports optional features as done before they are** (see §1.1). Every live check therefore
  verifies the final state (service exists and is running, file exists), never the installer's exit
  message.
- **R7 Dropping WSL [A2, A9]** removes the only Linux environment on Windows. Anything that truly needs
  Linux (e.g. testing the Arch bootstrap) goes to the CachyOS VM instead.
- **R6 The Salesforce statement "not MinGW"** refers to running the CLI *inside* such a terminal. We launch
  the native `sf.exe` from fish. If an sf command misbehaves only from fish, the fallback is running it from
  PowerShell in the same WezTerm (a second WezTerm launch menu entry).
- **Open:** A9 (assumed: delete the bootstrap's `wsl` profile too); Q-T (fish abbreviations for tauri
  dev/build; default none, YAGNI).
