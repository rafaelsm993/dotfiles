# herdr on native Windows: same config as Linux, working tab wizard, branch sidebar, bootstrap step

> **Execution rules:**
> - Work inline, one wave at a time. `./tests/run_all.sh` must be green before each hand-off.
> - The agent never commits, pushes or runs sudo. It lists the files and the user commits.
> - Label commands HOST / VM-PS / VM-FISH.
> - TDD: every RED must fail for the stated reason before the GREEN edit.
> - Never use `git add -A`, `git stash` or `git checkout`. Leave `apps/vivaldi/look-and-feel/look-and-feel.json` alone.

**Goal:** On Windows, herdr reads the *same* `config.toml` as Linux, and four things work with no manual setup after the
one-liner:
- panes open in fish;
- prefix+t / prefix+c / prefix+shift+n open the tab and workspace wizard;
- the Spaces sidebar shows the active tab's branch;
- the bootstrap's `herdr` step (agent integrations, skill, plugin) runs.

**Architecture:**
- Windows resolves the Linux config's bare command names the same way Linux does, through PATH.
- A new `windows/user-path.ps1` appends two folders to the end of the user PATH:
  - `C:\msys64\usr\bin`, so `fish` resolves;
  - `%USERPROFILE%\.local\bin`, the same folder as on Linux. It holds a link to `dotfiles-herdr-work` and a one-line
    `dotfiles-herdr-work.cmd` launcher, so `cmd.exe` can run it.
- The wizard and the herdr plugin run under native Windows Python (`py -3`).
- The plugin manifest gets Windows twins of its Linux commands.

**Tech stack:** Python 3 (unittest), fish (bootstrap phases), PowerShell 5.1, herdr 0.9.x, fzf, MSYS2.

**Starting point:**
- Branch `main`.
- Uncommitted fixes from today's VM run: `windows/keybinds.ps1`, `scripts/winget-dev.txt`,
  `scripts/bootstrap/phases/windows.fish`, `tests/python/test_windows_unattend.py`.
- Also modified: `apps/vivaldi/look-and-feel/look-and-feel.json`, which is user state.
- Run `git status --short` first.

---

## Decisions (made by the user, 2026-12-30)

| # | Decision |
|---|---|
| D1 | **MSYS2 on the Windows PATH, so the Linux herdr file works as is.** No second herdr config. The entries go at the *end* of the **user** PATH. Windows builds the effective PATH as Machine + User, so System32, Git for Windows and the winget tools still win over MSYS2's `sort`, `find`, `link.exe`, `python3` and `bash`. |
| D2 | **Native Windows Python through `py -3`** runs the wizard, the plugin and the fish branch hook. Herdr, git and `pathlib` all see real `C:\…` paths. |
| D3 | **Port the Spaces sidebar branch feature** (plugin `dotfiles.worktree-setup` and the fish hook `herdr-branch.fish`) to Windows. |
| D4 | **Run the bootstrap `herdr` step on Windows** (Wave 5), but only after the probe in Task 0.3 passes. |

## Evidence (gathered this session)

- **Panes:**
  - The VM screen showed every pane failing with `CreateProcessW "fish" … cannot find the file`.
  - The config has `default_shell = "fish"` (`config/terminal/herdr/.config/herdr/config.toml:18`).
  - `C:\msys64\usr\bin` is not on the Windows PATH.
  - The herdr server keeps running across launches. The user's first `herdr` ran from a PowerShell tab, so the server
    got PowerShell's PATH.
- **Wizard keys:**
  - `[[keys.command]]` prefix+t / prefix+c / prefix+shift+n run `dotfiles-herdr-work tab|workspace`.
  - On Windows, herdr runs key commands through `cmd.exe /d /c`, as the test
    `test_herdr_config_is_linked_and_its_commands_run_under_cmd` pins down.
  - `dotfiles-herdr-work` has no file extension and is not linked on Windows (`scripts/links-windows.txt` links only
    `config.toml`), so `cmd` can't run it. Task 0.1 confirms this.
- **Shell environment:**
  - The Windows Terminal profile "Fish (dotfiles)" starts `C:\msys64\usr\bin\fish.exe -l`
    (`config/terminal/windows-terminal/dotfiles.json`).
  - herdr's `terminal.shell_mode` accepts `auto`, `login` or `non_login` (default `auto`).
  - The fish config has no `status is-login` branch (grep of `config/shell/fish/.config/fish`), so a login shell changes
    nothing on Linux.
  - fish already runs `fish_add_path ~/.local/bin ~/bin` (`config.fish:20`).
- **Clone path:** fixed for every user by `windows/bootstrap.ps1:33` (`$repo = Join-Path $env:USERPROFILE 'Projects\dotfiles'`).
- **What blocks the wizard script** (`config/terminal/herdr/.local/bin/dotfiles-herdr-work`):
  - `Terminal.ask` runs `import readline`, which native Windows Python doesn't have.
  - `fzf_args` passes `--with-shell=sh -c`. It works once MSYS2 is on PATH (D1), but Task 3.2 makes it explicit.
  - Everything else is portable: it uses `HERDR_BIN_PATH`, `git -C`, and `Path.home()/'Projects'`.
- **Plugin** (`apps/herdr-worktree-setup/herdr-plugin.toml`):
  - It declares `platforms = ["linux"]`, and every command is `["python3", …]`.
  - herdr docs (herdr.dev/docs/plugins): "Build commands, startup hooks, actions, event hooks … can also declare their
    own `platforms`; item-level platforms override the top-level list", and "`command` values are argv arrays. Herdr
    does not run them through a shell".
  - On Windows `python3` is the Microsoft Store stub (the python.org install ships only `python.exe`), so the Windows
    twins use `["py", "-3", …]`.
  - Action ids must be unique in a plugin, so the Windows twin of action `setup` gets the id `setup-windows`.
  - `setup.py` is portable. Its `symlink_to` needs Developer Mode, which the `links` step already turns on.
- **Bootstrap:**
  - Step `herdr` has `profiles = ["desktop", "wsl"]` and `depends = ["stow", "npm"]`
    (`scripts/bootstrap/modules.toml:155-163`).
  - The registry test `test_every_dependency_runs_earlier_in_every_profile` ignores a dependency the profile doesn't
    have, so `stow` is fine on Windows.
  - `phase_herdr` (`scripts/bootstrap/phases/shell.fish`) runs `curl … install.sh | sh` when herdr is missing. That must
    never run on Windows.
  - It checks whether the plugin is already linked by searching for `"plugin_root":"<posix path>"`. On Windows, herdr
    stores a Windows path, so this check would never match.
  - The profile variable is `$PROFILE` (used in `shell.fish:174,235`).
  - `tests/*.fish` has no `assert_not_contains` helper.
  - On the host, herdr is at `~/.local/bin/herdr`, not `/usr/bin`.

---

## Execution log (2026-12-30)

- Wave 0 measured:
  - `cmd` can't find `dotfiles-herdr-work` or `fish`; `py` exists.
  - fish without login puts System32 first (`sort` = Windows'); `fish -l` puts `/usr/bin` first, so Wave 2 is required.
  - `herdr plugin link` works on Windows even with `platforms=["linux"]`.
  - The list JSON uses the key `"plugin_id"`, and `plugin_root` is `C:\\…`.
  - `integration install claude` exits 1 when there's no `~/.claude`; the phase already skips that case.
- Waves 1-5 done, gate 87 fish / 600 Python.
- Herdr runs only the current platform's items: after the Linux relink, only `python3` events ran.
- In the VM, `user-path.ps1` (run from a temp copy) added both folders as `ExpandString` and is idempotent.
  `py -3` loads the wizard (no readline needed, `picker_shell` = MSYS2 sh).
- Remaining: user commit and push, then Wave 6.

## Wave 0: probes (VM, read-only, about 10 min)

Run each probe in a **new** Windows Terminal tab (VM-PS = the "Windows PowerShell" profile).

### Task 0.1: confirm why the keys fail

**VM-PS:**
```powershell
cmd /d /c "dotfiles-herdr-work tab"; cmd /d /c "fish -c exit"; Get-Command py -ea 0 | Select-Object -Expand Source
```
Expected output:
1. `'dotfiles-herdr-work' is not recognized as an internal or external command, …`
2. `'fish' is not recognized …`
3. a path ending in `\Python\Launcher\py.exe`.

**Stop/go:**
- Line 1 differs (for example the script runs): stop. The prefix+t cause is something else; re-plan Wave 1.
- No `py`: run `winget install --id Python.Python.3.13 --exact`, then continue.

### Task 0.2: prove the PATH approach before writing code

**VM-PS** (this session only; nothing is saved):
```powershell
herdr server stop; $env:Path += ';C:\msys64\usr\bin'; herdr
```
In the first herdr pane (VM-FISH):
```fish
status is-login; echo login=$status; echo $PATH[1..3]; command -s sort find
```
Expected: the pane opens in fish. Record:
- `login=` (0 = login shell);
- the first PATH entries;
- the `sort` / `find` paths.

**Pass:** `/usr/bin` is one of the first three entries, and `sort` → `/usr/bin/sort`. Then Wave 2 is optional; keep it
anyway, because it matches the Windows Terminal profile.

**Fail:** `sort` → `/c/Windows/system32/sort`. Then Wave 2 (`shell_mode = "login"`) is required. Rerun this probe after
Wave 2.

Quit herdr with `herdr server stop`.

### Task 0.3: probe the herdr step's commands

**VM-FISH:**
```fish
herdr integration install claude; echo exit=$status
herdr plugin link /c/Users/user/Projects/dotfiles/apps/herdr-worktree-setup; echo exit=$status
herdr plugin list --json | head -c 600; echo
herdr plugin unlink dotfiles.worktree-setup 2>/dev/null; true
```
Expected:
- `exit=0` for the integration.
- The plugin link fails, because the manifest says `linux` only (this is what Wave 4 fixes). Record the message.
- The JSON shows the field names. Record whether it has `"id":"dotfiles.worktree-setup"` (compact, no space), because
  Task 5.2 matches on that exact text.

**Stop/go:** if `integration install` fails or asks a question, Wave 5 still runs, but Task 5.2 skips the integration
loop on Windows.

---

## Wave 1: PATH entries and the `cmd` launcher

Baseline first (HOST, repo root):
```bash
./tests/run_all.sh > "$TMPDIR/g.log" 2>&1; echo GATE_EXIT=$?; grep -aE '# pass|Ran [0-9]+|^OK|FAILED' "$TMPDIR/g.log"
```
Record the fish pass count **F** and Python count **P**. Expected around F = 85, P = 593, and `GATE_EXIT=0`.

### Task 1.1: failing tests

**Files:** `tests/python/test_windows_unattend.py` (class `Lists`), `tests/test_bootstrap.fish`.

Add to `Lists`, after `test_herdr_config_is_linked_and_its_commands_run_under_cmd`:
```python
    def test_user_path_gets_msys2_and_local_bin_at_the_end(self):
        # herdr reads the Linux config as is: bare `fish` and `dotfiles-herdr-work` must resolve from
        # CreateProcessW and cmd.exe (fresh VM, 2026-12-30: "CreateProcessW fish … cannot find the file").
        ps = (WIN / 'user-path.ps1').read_text()
        self.assertIn(r"'C:\msys64\usr\bin'", ps)
        self.assertIn(r"Join-Path $env:USERPROFILE '.local\bin'", ps)
        self.assertIn("'DoNotExpandEnvironmentNames'", ps)     # keeps %USERPROFILE%-style entries as they are
        self.assertIn('-Type ExpandString', ps)
        self.assertIn('($parts + $missing)', ps)                # appended: Windows' own tools keep priority
        self.assertIn('SendMessageTimeout', ps)                 # new windows see the PATH without a sign-out

    def test_wizard_runs_from_cmd_like_on_linux(self):
        cmd = (WIN / 'bin/dotfiles-herdr-work.cmd').read_bytes().decode()
        self.assertEqual(cmd, '@py -3 "%USERPROFILE%\\Projects\\dotfiles\\config\\terminal\\herdr\\.local\\bin\\dotfiles-herdr-work" %*\r\n')
        rows = {}
        for line in (ROOT / 'scripts/links-windows.txt').read_text().splitlines():
            if line.strip() and not line.startswith('#'):
                src, dst = (part.strip() for part in line.split('|', 1))
                rows[src] = dst
        self.assertEqual(rows['windows/bin/dotfiles-herdr-work.cmd'], '%USERPROFILE%/.local/bin/dotfiles-herdr-work.cmd')
        self.assertEqual(rows['config/terminal/herdr/.local/bin/dotfiles-herdr-work'],
                         '%USERPROFILE%/.local/bin/dotfiles-herdr-work')   # fish's branch hook finds it there
```
Before adding them, check that `WIN` and `ROOT` exist at the top of the file:
`grep -n "^WIN\|^ROOT" tests/python/test_windows_unattend.py`. If `WIN` is missing, use `ROOT / 'windows'`.

In `tests/test_bootstrap.fish`, `test_links_phase_links_configs_where_windows_apps_read_them`, add after the
`developer-mode.ps1` line:
```fish
    assert_contains 'user-path.ps1' $out; or return 1
    assert_contains "ln -sfn $REPO_ROOT/windows/bin/dotfiles-herdr-work.cmd /c/Users/u/.local/bin/dotfiles-herdr-work.cmd" $out; or return 1
```

Run:
```bash
(cd tests/python && python3 -B -m unittest test_windows_unattend.Lists.test_user_path_gets_msys2_and_local_bin_at_the_end test_windows_unattend.Lists.test_wizard_runs_from_cmd_like_on_linux 2>&1 | tail -3)
./tests/run_all.sh 2>&1 | grep -B1 -A3 'links_phase_links_configs'
```
Expected:
- Python: two `FileNotFoundError`s (`windows/user-path.ps1`, `windows/bin/dotfiles-herdr-work.cmd`), `FAILED (errors=2)`.
- fish: `test_links_phase_links_configs_where_windows_apps_read_them` fails on the `user-path.ps1` assertion.

### Task 1.2: `windows/user-path.ps1`

**Files:** create `windows/user-path.ps1`. Give it the same line endings as the other `.ps1` files; check with
`git check-attr eol -- windows/keybinds.ps1`.

```powershell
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
```

### Task 1.3: the launcher, the links, the phase

1. Create `windows/bin/dotfiles-herdr-work.cmd` (one line, CRLF):
   ```bash
   mkdir -p windows/bin && printf '@py -3 "%%USERPROFILE%%\\Projects\\dotfiles\\config\\terminal\\herdr\\.local\\bin\\dotfiles-herdr-work" %%*\r\n' > windows/bin/dotfiles-herdr-work.cmd
   cat -A windows/bin/dotfiles-herdr-work.cmd
   ```
   Expected: `@py -3 "%USERPROFILE%\Projects\dotfiles\config\terminal\herdr\.local\bin\dotfiles-herdr-work" %*^M$`.

   It uses the absolute repo path, not `%~dp0`, because `%~dp0` of a symlinked `.cmd` may resolve to the link target's
   folder.

   Add the line `windows/bin/*.cmd -text` to `.gitattributes`, so git keeps the CRLF. Check with
   `git check-attr text -- windows/bin/dotfiles-herdr-work.cmd`; expected `…: text: unset`.
2. `scripts/links-windows.txt`: after the herdr `config.toml` row, append:
   ```
   # The herdr wizard (keys prefix+t/c/shift+n): cmd.exe runs the .cmd, fish's branch hook the script itself.
   windows/bin/dotfiles-herdr-work.cmd | %USERPROFILE%/.local/bin/dotfiles-herdr-work.cmd
   config/terminal/herdr/.local/bin/dotfiles-herdr-work | %USERPROFILE%/.local/bin/dotfiles-herdr-work
   ```
3. `scripts/bootstrap/phases/windows.fish`, function `phase_links`, directly after the `developer-mode.ps1` line:
   ```fish
       # herdr runs the Linux config's bare "fish"/"dotfiles-herdr-work" through PATH (windows/user-path.ps1).
       run powershell.exe -NoProfile -ExecutionPolicy Bypass -File (_winpath_w $REPO_ROOT/windows/user-path.ps1); or return 1
       _windows_refresh_path
   ```
4. `scripts/bootstrap/modules.toml`, step `links`, set `inputs` to:
   ```toml
   inputs = ["scripts/links-windows.txt", "windows/developer-mode.ps1", "windows/user-path.ps1", "windows/bin/dotfiles-herdr-work.cmd"]
   ```
   With these inputs, a changed file reruns the step on resume.

Run the Task 1.1 commands again. Expected: Python `OK`, and the fish test passes.

### Task 1.4: wave gate

Run the baseline gate command. Expected: `GATE_EXIT=0`, fish F, Python P + 2.

- If `test_behaviour_matches_the_recorded_golden` fails: regenerate with
  `python3 -B tests/python/verifier_golden.py > "$TMPDIR/golden.json"`, diff it against
  `tests/fixtures/verifier-golden.json`, and copy it over only if the diff is just the `links` inputs.
- Known flake: `test_real_sigint_restores_terminal_without_start`. If it's the only failure, rerun it alone.

Hand-off, files to commit:
`windows/user-path.ps1 windows/bin/dotfiles-herdr-work.cmd .gitattributes scripts/links-windows.txt scripts/bootstrap/phases/windows.fish scripts/bootstrap/modules.toml tests/python/test_windows_unattend.py tests/test_bootstrap.fish` (+ `tests/fixtures/verifier-golden.json` if regenerated).

---

## Wave 2: herdr panes start a login fish (same as the Windows Terminal profile)

### Task 2.1

**Files:** `tests/python/test_herdr_work.py` (class `HerdrKeys`), `config/terminal/herdr/.config/herdr/config.toml`.

RED: add to `HerdrKeys`:
```python
    def test_panes_start_a_login_fish_on_every_os(self):
        # Windows: a login fish runs MSYS2's /etc/profile (puts /usr/bin first), like the WT profile `fish.exe -l`.
        terminal = tomllib.loads(HERDR_TOML.read_text())['terminal']
        self.assertEqual((terminal['default_shell'], terminal['shell_mode']), ('fish', 'login'))
```
Run `(cd tests/python && python3 -B -m unittest test_herdr_work.HerdrKeys.test_panes_start_a_login_fish_on_every_os)`.
Expected: `KeyError: 'shell_mode'`.

GREEN: in `config.toml`, replace
```toml
# Panes start in fish, matching the login shell.
default_shell = "fish"
```
with
```toml
# Panes start in fish, as a login shell like the Windows Terminal profile (fish.exe -l): on Windows that
# runs MSYS2's profile, which puts its own tools first. Resolved through PATH (windows/user-path.ps1).
default_shell = "fish"
shell_mode = "login"
```
Rerun the test; expected `OK`. Then HOST: `herdr config check` reports the config valid, exit 0.

---

## Wave 3: the wizard script runs under Windows Python

### Task 3.1: text prompts work without `readline`

**Files:**
- `config/terminal/herdr/.local/bin/dotfiles-herdr-work` (`Terminal.ask`, about line 203);
- `tests/python/test_herdr_work.py` (class `HerdrWork`). Add `import unittest.mock` to its imports.

RED: add to `HerdrWork`:
```python
    def test_text_prompt_works_without_readline(self):
        # Windows Python has no readline: the wizard still asks, showing the default in brackets.
        import builtins
        real_import = builtins.__import__
        def no_readline(name, *a, **k):
            if name == 'readline':
                raise ModuleNotFoundError(name)
            return real_import(name, *a, **k)
        asked = []
        with unittest.mock.patch('builtins.__import__', no_readline), \
             unittest.mock.patch('builtins.input', lambda p: asked.append(p) or ''):
            self.assertEqual(self.work.Terminal().ask('Branch', 'main'), 'main')
        self.assertIn('[main]', asked[0])
```
Run `(cd tests/python && python3 -B -m unittest test_herdr_work.HerdrWork.test_text_prompt_works_without_readline)`.
Expected: `ModuleNotFoundError: readline`.

GREEN: replace the whole `ask` method of `Terminal` with the code below. First read the current method
(`sed -n 200,216p config/terminal/herdr/.local/bin/dotfiles-herdr-work`). If its prompt hint text differs, keep that
text in the readline branch.
```python
    def ask(self, prompt, default=''):
        try:
            import readline
        except ModuleNotFoundError:   # Windows Python: no line editing, the default is shown in brackets
            readline = None
        if readline:
            readline.parse_and_bind('set editing-mode vi')  # starts in insert; Esc = normal mode (b/w/0/$/cw…)
            readline.set_startup_hook(lambda: readline.insert_text(default))
        hint = '(Enter ok · Esc vi-normal · Ctrl-C cancel)' if readline else f'[{default}] (Enter ok · Ctrl-C cancel)'
        try:
            return input(f'{prompt} {hint}: ').strip() or default
        except (EOFError, KeyboardInterrupt):
            return None
        finally:
            if readline:
                readline.set_startup_hook()
```
Run `(cd tests/python && python3 -B -m unittest test_herdr_work)`; expected `OK`.

### Task 3.2: fzf's transform shell on Windows

RED: add to `HerdrWork`:
```python
    def test_picker_shell_on_windows_is_msys2_sh(self):
        # Native fzf runs --with-shell through CreateProcess: use MSYS2's sh by its full path.
        with unittest.mock.patch.object(self.work.os, 'name', 'nt'):
            self.assertIn('--with-shell=C:/msys64/usr/bin/sh.exe -c', self.work.fzf_args('T'))
        self.assertIn('--with-shell=sh -c', self.work.fzf_args('T'))
```
Expected RED: `AssertionError: '--with-shell=C:/msys64/usr/bin/sh.exe -c' not found in [...]`.

GREEN: in `fzf_args`, replace `'--with-shell=sh -c',` with `f'--with-shell={picker_shell()} -c',`. Add above `fzf_args`:
```python
def picker_shell():
    """sh for fzf's transform actions; on native Windows MSYS2's, by full path (no PATH lookup needed)."""
    return 'C:/msys64/usr/bin/sh.exe' if os.name == 'nt' else 'sh'
```
Run `(cd tests/python && python3 -B -m unittest test_herdr_work)`; expected `OK`.
`test_picker_options_are_accepted_by_real_fzf` must still pass.

### Task 3.3: gate

Run the gate command; expected `GATE_EXIT=0`, Python P + 5.

Hand-off: `config/terminal/herdr/.config/herdr/config.toml config/terminal/herdr/.local/bin/dotfiles-herdr-work tests/python/test_herdr_work.py`.

---

## Wave 4: branch sidebar on Windows (plugin and fish hook)

### Task 4.1: failing manifest test, then adapt the existing ones

**Files:** `tests/python/test_herdr_work.py` (class `SidebarBranch`), `tests/python/test_herdr_worktree_setup.py`.

1. Two existing tests build `{e['on']: e['command']}`. With twins, that dict would keep the Windows entry, so make both
   look at Linux entries only:
   - `test_herdr_work.py`, `test_plugin_listens_to_focus_and_startup`:
     - change the `hooks = …` line to
       `hooks = {e['on']: e['command'] for e in manifest['events'] if e['platforms'] == ['linux']}`;
     - change `manifest['startup'][0]` to `[s for s in manifest['startup'] if s['platforms'] == ['linux']][0]`.
   - `test_herdr_worktree_setup.py`, `test_manifest_hooks_creation_and_offers_a_manual_action`:
     - change the `setup_hooks` comprehension condition to
       `if e['command'] == ['python3', 'setup.py'] and e['platforms'] == ['linux']`;
     - keep the line `manifest['actions'][0]['id'] == 'setup'`.
2. Add to `SidebarBranch`:
```python
    def test_plugin_has_a_windows_twin_of_every_linux_command(self):
        # Windows has no python3 (only the Store stub): the same scripts run with the py launcher.
        manifest = tomllib.loads((ROOT / 'apps/herdr-worktree-setup/herdr-plugin.toml').read_text())
        self.assertEqual(manifest['platforms'], ['linux', 'windows'])
        for table in ('events', 'startup', 'actions'):
            linux = [i for i in manifest[table] if i['platforms'] == ['linux']]
            windows = [i for i in manifest[table] if i['platforms'] == ['windows']]
            self.assertEqual(len(linux) + len(windows), len(manifest[table]), table)   # every item says its OS
            self.assertEqual([i['command'][0] for i in linux], ['python3'] * len(linux), table)
            self.assertEqual([['py', '-3', *i['command'][1:]] for i in linux], [i['command'] for i in windows], table)
            self.assertEqual([i.get('on') for i in linux], [i.get('on') for i in windows], table)
        actions = {a['id']: a for a in manifest['actions']}
        self.assertEqual(actions['setup-windows']['title'], actions['setup']['title'])
```
Run `(cd tests/python && python3 -B -m unittest test_herdr_work test_herdr_worktree_setup 2>&1 | tail -4)`. Expected:
- the new test fails with `AssertionError: ['linux'] != ['linux', 'windows']`;
- the two adapted tests fail with `KeyError: 'platforms'`.

### Task 4.2: rewrite the manifest

**Files:** replace `apps/herdr-worktree-setup/herdr-plugin.toml` completely with:
```toml
id = "dotfiles.worktree-setup"
name = "Worktree setup (dotfiles)"
version = "0.3.0"
min_herdr_version = "0.9.0"
description = "Prepare new worktrees (rules.toml) and show the active tab's branch in the Spaces sidebar"
platforms = ["linux", "windows"]
# Every command twice: python3 on Linux, the py launcher on Windows (python3 there is the Store stub).
# tests/python/test_herdr_work.py keeps the twins identical.

[[events]]
on = "worktree.created"
platforms = ["linux"]
command = ["python3", "setup.py"]

[[events]]
on = "worktree.created"
platforms = ["windows"]
command = ["py", "-3", "setup.py"]

# Spaces sidebar $branch/$sync = the ACTIVE tab's checkout (herdr's built-in
# `branch` follows the workspace root only). The fish prompt hook covers git switch.
[[startup]]
platforms = ["linux"]
command = ["python3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[startup]]
platforms = ["windows"]
command = ["py", "-3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "tab.focused"
platforms = ["linux"]
command = ["python3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "tab.focused"
platforms = ["windows"]
command = ["py", "-3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "pane.focused"
platforms = ["linux"]
command = ["python3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "pane.focused"
platforms = ["windows"]
command = ["py", "-3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "tab.closed"
platforms = ["linux"]
command = ["python3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "tab.closed"
platforms = ["windows"]
command = ["py", "-3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "workspace.created"
platforms = ["linux"]
command = ["python3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[events]]
on = "workspace.created"
platforms = ["windows"]
command = ["py", "-3", "../../config/terminal/herdr/.local/bin/dotfiles-herdr-work", "branch"]

[[actions]]
id = "setup"
title = "Set up worktree (copy untracked tooling)"
contexts = ["workspace"]
platforms = ["linux"]
command = ["python3", "setup.py"]

[[actions]]
id = "setup-windows"
title = "Set up worktree (copy untracked tooling)"
contexts = ["workspace"]
platforms = ["windows"]
command = ["py", "-3", "setup.py"]
```
Run the Task 4.1 command again; expected `OK`.

Then HOST:
```bash
herdr plugin unlink dotfiles.worktree-setup; herdr plugin link /mnt/FILES/Projects/dotfiles/apps/herdr-worktree-setup; echo exit=$?
```
Expected: `exit=0` with no warning, which proves herdr accepts the item-level `platforms`. Then check that the Linux
sidebar still shows the branch: open a repo tab and look at the Spaces row.

### Task 4.3: fish branch hook uses Windows Python on MSYS2

**Files:** `config/shell/fish/.config/fish/conf.d/herdr-branch.fish`, `tests/python/test_herdr_work.py` (`SidebarBranch`).

RED: add
```python
    def test_fish_hook_runs_the_wizard_with_windows_python_on_msys2(self):
        hook = (ROOT / 'config/shell/fish/.config/fish/conf.d/herdr-branch.fish').read_text()
        self.assertIn("string match -q 'MSYS_NT*' -- (uname -s)", hook)
        self.assertIn('py -3 (cygpath -w $work) branch --pane $HERDR_PANE_ID', hook)
        self.assertIn('command $work branch --pane $HERDR_PANE_ID', hook)
```
Expected RED: `AssertionError: "string match -q 'MSYS_NT*' -- (uname -s)" not found in …`.

GREEN: replace the three lines from `command -q dotfiles-herdr-work; or return` through `disown 2>/dev/null` with:
```fish
    set -l work (command -s dotfiles-herdr-work); or return
    if string match -q 'MSYS_NT*' -- (uname -s)
        # Native Windows Python: MSYS2's python3 would read herdr's C:\ paths as file names.
        command -q py; or return
        py -3 (cygpath -w $work) branch --pane $HERDR_PANE_ID >/dev/null 2>&1 &
    else
        command $work branch --pane $HERDR_PANE_ID >/dev/null 2>&1 &
    end
    disown 2>/dev/null
```
`uname` runs only after the "folder or branch changed" check above it, not at every prompt.
Run `(cd tests/python && python3 -B -m unittest test_herdr_work)`; expected `OK`.
HOST: `fish -n config/shell/fish/.config/fish/conf.d/herdr-branch.fish` prints nothing and exits 0.

### Task 4.4: gate

Run the gate command; expected `GATE_EXIT=0`, Python P + 7.

Hand-off: `apps/herdr-worktree-setup/herdr-plugin.toml config/shell/fish/.config/fish/conf.d/herdr-branch.fish tests/python/test_herdr_work.py tests/python/test_herdr_worktree_setup.py`.

---

## Wave 5: bootstrap `herdr` step on Windows

### Task 5.1: failing fish tests

**Files:** `tests/test_bootstrap.fish`. Add these after `test_herdr_phase_links_the_worktree_setup_plugin`:
```fish
function test_herdr_phase_on_windows_links_the_plugin_and_never_runs_the_linux_installer
    set -l out (env USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only herdr 2>&1)
    assert_contains 'Phase: herdr' $out; or return 1
    assert_contains "herdr plugin link $REPO_ROOT/apps/herdr-worktree-setup" $out; or return 1
    string match -q '*install.sh*' -- $out; and begin; echo '    ran the Linux installer'; return 1; end
    true
end

function test_herdr_phase_on_windows_wants_winget_when_herdr_is_missing
    # No curl|sh on Windows: herdr comes from winget (Herdr.Herdr in scripts/winget-dev.txt).
    # The host's herdr lives in ~/.local/bin, so PATH=/usr/bin:/bin hides it.
    set -l out (env PATH=/usr/bin:/bin USERPROFILE=/c/Users/u LOCALAPPDATA=/c/Users/u/AppData/Local APPDATA=/c/Users/u/AppData/Roaming \
        fish $REPO_ROOT/bootstrap.fish --dry-run --profile windows --only herdr 2>&1)
    assert_contains 'Herdr.Herdr' $out; or return 1
    string match -q '*install.sh*' -- $out; and begin; echo '    ran the Linux installer'; return 1; end
    true
end
```
Run `./tests/run_all.sh 2>&1 | grep -A3 herdr_phase_on_windows`. Expected: both fail, because `herdr` isn't a windows
step yet. Record the exact message (`--only herdr` is rejected or does nothing for the profile).

### Task 5.2: GREEN

1. `scripts/bootstrap/modules.toml`, step `herdr`: set `profiles = ["desktop", "wsl", "windows"]`.
2. `scripts/bootstrap/phases/shell.fish`, `phase_herdr`. Replace the install block (from the first
   `if have herdr; and test $DOTFILES_FORCE -eq 0` through the `end` of the following `fish_add_path` block) with:
   ```fish
       if have herdr; and test $DOTFILES_FORCE -eq 0
           log_skip "already installed ("(herdr --version 2>/dev/null)")"
       else if test "$PROFILE" = windows
           log_error "herdr missing: install Herdr.Herdr with winget (scripts/winget-dev.txt)"
           return 1
       else
           run mkdir -p $HOME/.local/bin
           run sh -c 'curl -fsSL https://herdr.dev/install.sh | sh'
       end

       if test $DOTFILES_DRY_RUN -eq 0; and not have herdr; and test "$PROFILE" != windows
           fish_add_path -g $HOME/.local/bin
       end
   ```
   Replace the plugin block at the end (from `# New worktrees get…` through the last `end` before the function's `end`) with:
   ```fish
       # New worktrees get their untracked tooling (apps/herdr-worktree-setup/rules.toml); the plugin also keeps
       # the Spaces sidebar branch current. Windows stores a Windows path as plugin_root, so match the id there.
       set -l plugin $REPO_ROOT/apps/herdr-worktree-setup
       set -l linked "*\"plugin_root\":\"$plugin\"*"
       test "$PROFILE" = windows; and set linked '*"id":"dotfiles.worktree-setup"*'
       if test $DOTFILES_DRY_RUN -eq 0; and herdr plugin list --json 2>/dev/null | string match -q -- $linked
           log_skip "herdr worktree-setup plugin already linked"
       else
           run herdr plugin link $plugin
       end
   ```
   - If Task 0.3 showed a space after the colon in the JSON, use `'*"id": "dotfiles.worktree-setup"*'`.
   - If Task 0.3 failed for `integration install`, wrap the agent `for pair in …` loop in
     `if test "$PROFILE" != windows … end`.
3. Run the two new tests (expected pass), then:
   - `(cd tests/python && python3 -B -m unittest test_registry)`. It must stay `OK`; on Windows, `npm` runs before `herdr`.
   - Regenerate the golden as in Task 1.4. The expected diff: `herdr` added to the windows profile.
   - Look for a Windows phase-order assertion: `grep -n "Phases (windows)" tests/test_bootstrap.fish tests/python/*.py`.
     If one exists, update it: `herdr` goes right after `sfplugins`.

### Task 5.3: gate

Run the gate command; expected `GATE_EXIT=0`, fish F + 2, Python P + 7.

Hand-off: `scripts/bootstrap/modules.toml scripts/bootstrap/phases/shell.fish tests/test_bootstrap.fish tests/fixtures/verifier-golden.json`.
The user commits Waves 1-5 and pushes.

---

## Wave 6: VM acceptance

### Task 6.1: apply to the running VM

**VM-FISH:**
```fish
cd /c/Users/user/Projects/dotfiles; and git pull --ff-only; and ./bootstrap.sh --resume
```
Expected:
- `links` reruns (its inputs changed) and prints `user PATH += C:\msys64\usr\bin, C:\Users\user\.local\bin`.
- `herdr` runs: integrations, skill, `plugin link`.

Close **all** Windows Terminal windows, open a new one, then:
```fish
herdr server stop; herdr
```
The agent screenshots each check:
1. The first pane is fish, with the dotfiles prompt. `command -s sort` → `/usr/bin/sort`.
2. prefix+alt+s opens the fish popup.
3. prefix+t opens the fzf list that starts with `+ Blank terminal`.
   - `/` filters, Esc goes back, Esc again closes.
   - Picking a project opens a tab in that folder.
4. prefix+shift+n asks for a name with a `[…]` default, then opens the workspace.
5. In a repo tab, the Spaces sidebar shows the branch. `git switch -c t/x` then Enter updates it; `git switch -` returns.
6. prefix+alt+g opens lazygit; prefix+alt+y opens yazi.

Agent checks over SSH (PowerShell):
```powershell
(Get-ItemProperty HKCU:\Environment).Path -split ';' | Select-Object -Last 2
where.exe python3 sort
herdr plugin list
```
Expected:
- The last two PATH entries are `C:\msys64\usr\bin` and `C:\Users\user\.local\bin`.
- `where.exe` lists `…\WindowsApps\python3.exe` or a native Python **before** `C:\msys64\usr\bin\python3.exe`, and
  `C:\Windows\System32\sort.exe` first.
- `dotfiles.worktree-setup` is listed.

### Task 6.2: guard against side effects of D1

**VM-FISH:**
```fish
./bootstrap.sh --resume --only sfplugins
```
Expected: `sfplugins` done, with node-gyp using the native Python, not MSYS2's.
- If it fails with an MSYS `python3` in the log, add a new TDD task: `windows/user-path.ps1` sets the user variable
  `npm_config_python` to the `py` launcher path. Then rerun.

Then check Rust: `cargo --version; rustc -vV | grep host` → `x86_64-pc-windows-msvc`.
- If the `rust` step already ran in this VM, rerun it: `./bootstrap.sh --resume --only rust`.
- It must still pass, because Rust finds MSVC's `link.exe` through Visual Studio, not PATH.

### Task 6.3: fresh run

1. Shut the VM down and revert it: `virsh -c qemu:///system snapshot-revert win11 win11-fresh`.
2. Start it and copy the GitHub key in again (consent already given).
3. Have the user run the one-liner in **PowerShell**.
4. Re-check Task 6.1 items 1-6.

This run also proves today's other fixes (PATH refresh, Windows Python, PowerToys Keyboard Manager).

---

## Risks, tradeoffs, open questions

- **MSYS2 on the Windows PATH (D1).**
  - The entries go at the end of the user PATH, so in normal Windows apps every name that exists elsewhere still
    resolves to the Windows or winget tool first.
  - Names that exist only in MSYS2 now resolve everywhere, in cmd, PowerShell and other apps: `ls`, `grep`, `sed`,
    `make`, and `python3` if no WindowsApps alias exists.
  - Task 6.2 checks the two known victims, node-gyp (Python) and Rust (`link.exe`).
  - Undo: remove the two entries in System Properties → Environment Variables.
- **`shell_mode = "login"` on Linux:** no fish file checks `is-login`, so nothing changes. herdr may start each pane
  slightly slower.
- **Plugin twins:** 14 entries instead of 7. The twin test catches drift. Herdr documents item-level `platforms`, and
  the Linux relink in Task 4.2 proves its parser accepts them.
- **Hard-coded `C:\msys64` and `%USERPROFILE%\Projects\dotfiles`:** both are where the bootstrap itself installs things
  (winget's MSYS2 default and `bootstrap.ps1:33`).
- **`py` required:**
  - It comes from `Python.Python.3.13` in `scripts/winget-dev.txt` (added today, still uncommitted).
  - Without it, prefix+t shows `'py' is not recognized`.
  - The fresh run in Task 6.3 proves the whole chain.
- **Open:** does `herdr integration install` on Windows write where Claude Code for Windows reads (`%USERPROFILE%\.claude`)?
  Task 0.3 shows the command succeeds. Task 6.1 should also run `herdr integration --help` and the list subcommand it
  shows, to confirm the result.
