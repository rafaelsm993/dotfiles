# Hermes skin at startup + forcekit.nvim (Salesforce plugin as a mirrored repo) — Implementation Plan

> **Execution:** inline, foreground, wave by wave. Each wave must pass the full gate
> (`./tests/run_all.sh`) before the next starts. **No commits, branches, pushes or GitHub repo
> creation by the agent** — every `git commit` / `gh repo create` below is a step the user runs or
> explicitly authorizes. Preserve the dirty worktree (97 entries in `git status --short` at plan time).

**Goal:** New Hermes CLI processes start with the `noctalia-sync` skin without typing `/skin`, and the
Neovim Salesforce integration becomes `forcekit.nvim` — its own git repo, mirrored inside the dotfiles,
split into small classes, with clearer org-vs-local CodeDiff views, live local edits and automatic
pickup of GitHub updates.

**Architecture:** (1) `hermes-live` imports Hermes' `cli` module before Hermes resolves the profile, so
the CLI reads the *root* profile's config (`skin: default`); importing `hermes_cli.main` first fixes it,
and a startup guard re-applies the configured skin if anything regresses. (2) The 5 Salesforce Lua
files move into `plugins/forcekit.nvim` (a git submodule of the dotfiles) built from `Cli`, `Project`,
`Orgs`, `Transfer`, `Session` and `View` objects; lazy.nvim's built-in `dev` mode loads that checkout
directly, so saving a file is live, and a small `LocalMirror` fast-forwards a clean `main` from GitHub.

**Tech Stack:** Python 3.14 (Hermes' interpreter), Lua / Neovim 0.13, lazy.nvim `dev`, codediff.nvim
(`5e9cbc1`), Salesforce CLI 2.161.16, Fish bootstrap, git submodules.

---

## Decisions (assumed defaults — veto any before execution)

- **A1 (assumed)** "Salesforce custom login" = the whole custom Salesforce module, including its
  `<leader>Fl` login. The analysis below covers login as one part.
- **A2 (assumed)** Plugin name `forcekit.nvim`, Lua module `forcekit` (matches the `[F]orce` key
  group). No name clash among the installed plugins. GitHub name availability **not checked**.
- **A3 (assumed)** GitHub repo `rafaelsm993/forcekit.nvim`, **public**, MIT. The dotfiles repo is
  already public, and the code has no secrets.
- **A4** Mirror = **git submodule** at `plugins/forcekit.nvim`. It is a real repo you commit and push
  from; the dotfiles record only its pointer. lazy.nvim `dev` mode loads it from there.
- **A5** "Updated version available → picked up automatically": 3 s after Neovim starts, at most
  once every 6 h. It runs `git fetch` and fast-forwards **only** a clean `main` that is strictly
  behind `origin/main`, then reloads the plugin in place. It never touches dirty, ahead, diverged
  or non-`main` checkouts; a divergence gets a warning.
- **A6** "Local changes reflect instantly": writing any `lua/**` file of the mirror runs
  `:Lazy reload forcekit.nvim` in that editor. Newly started editors read the checkout directly
  (no copy, no restow).
- **A7 (my addition)** In an LWC/Aura bundle, `<leader>F=` opens a **directory** comparison of the
  whole bundle (CodeDiff Explorer lists A/D/M files). If any buffer of that bundle has unsaved
  changes, it keeps the single-file view, because a directory view reads disk and would hide your
  unsaved text.
- **A8** No new keys. All 12 `<leader>F*` mappings keep their keys and descriptions; `gd` and
  `:SFDiffCancel` stay. Apex filetype, `apex_ls` and Conform specs (`plugins/salesforce.lua`) stay in
  the dotfiles because they configure other plugins.

---

## Current context (read this session, 2026-12-17)

### Hermes skin — root cause (source-traced, not yet executed)

- Live process: `hermes-live -c OSF-2274 -p trismegistus`, started from fish (PID 51912). The fish
  `hermes` function routes interactive shells through `~/.local/bin/hermes-live`, which is stowed from
  `hermes-live/.local/bin/hermes-live`.
- Config: `~/.hermes/profiles/trismegistus/config.yaml:249` has `skin: noctalia-sync`. The root
  profile `~/.hermes/config.yaml:68` has `skin: default`. `~/.hermes/active_profile` = `trismegistus`.
- `hermes-live` `prepare_hermes()` sets `HERMES_HOME=~/.hermes` (the root), then calls `install()`.
  `install()` runs `import cli`, and only **afterwards** imports `hermes_cli.main`.
- Hermes `cli.py:338-346` runs at import time: `_hermes_home = get_hermes_home()`,
  `CLI_CONFIG = load_cli_config()`, `_init_logging_and_display_from_config()`.
  `cli_config_load.py:223` → `init_skin_from_config(CLI_CONFIG)`.
- `hermes_cli/main.py:512` calls `_apply_profile_override()` at import. It switches `HERMES_HOME`
  to the `-p`/sticky profile, but that is too late: `cli` already loaded the root config and skin.
  `main.py` imports `cli` lazily (`main.py:1546`), so reversing the import order is safe.
- Why `/skin noctalia-sync` fixes it: by then `HERMES_HOME` points at trismegistus.
- Why the watcher never corrects it: `SkinWatcher` reads the config through `load_config_readonly()`
  (trismegistus = `noctalia-sync`), records it as "seen" and never compares it with the *active*
  skin (`default`).
- Side effect of the same bug: every classic CLI value read from `CLI_CONFIG` came from the root
  config. 69 `display.*`/`agent.*`/`model*`/`terminal.*` keys differ between the two files; most are
  unset in the root file (Hermes defaults apply), the skin is the visible one. After the fix,
  hermes-live sessions use trismegistus' CLI settings, which is what plain `hermes -p trismegistus` does.

### Salesforce integration — full analysis

**Inventory** (`nvim/.config/nvim/lua/custom/`):

- `salesforce/init.lua` (289 lines): 11 actions (`select_org`, `deploy_file`, `deploy_project`,
  `retrieve_file`, `retrieve_project`, `preview_deploy`, `preview_retrieve`, `exec_apex_file`,
  `exec_apex_selection`, `login_org`, `diff_file`), plus `setup()`. `setup()` contains the keymaps,
  the inline ctags action and a global `gd` override.
- `salesforce/cli.lua` (75): `sf_bin`, `sh -c` wrapper, scratch output buffer, floating terminal,
  project root.
- `salesforce/orgs.lua` (97): target org (sync), auth-file read, session check, org list, label.
- `salesforce/diff_session.lua` (109): the only class (`Diff`). It retrieves into a private scratch
  sfdx project and opens `:CodeDiff file`.
- `plugins/salesforce_sf.lua` (41): which-key group, the mise PATH shim, and a fake plugin
  (`dir = stdpath('config')`) whose `LazyDone` hook calls `setup()`.
- `plugins/salesforce.lua` (77): Apex filetype/folding, `apex_ls`, Conform. Stays in the dotfiles (A8).
- `plugins/codediff.lua` (5): CodeDiff spec, `q` quits.
- Tests: only `tests/nvim/test_salesforce_diff.lua` (46 lines) with the fake CLI `tests/fixtures/sf-cli.py`.
  The other 10 actions and the login have **no tests**.
- Git state: `salesforce/`, `tests/nvim/`, `tests/fixtures/sf-cli.py` and `hermes-live/` are
  **untracked** (`??`); `salesforce.lua` and `salesforce_sf.lua` are modified. Moving the code
  must keep a copy until the user commits the plugin repo (Task F2.6).

**How the login (`<leader>Fl`) works** (`init.lua:174-191`):

1. It reads the target org with a **blocking** `sf config get target-org`.
2. It reads `~/.sfdx/alias.json` → username → `~/.sfdx/<username>.json`, and treats the org as a
   sandbox when `isSandbox` is set or `loginUrl` contains `test.salesforce.com`. Both files exist on
   this host.
3. It builds one shell string: `fuser -k 1717/tcp; sf org login web [--instance-url https://test.salesforce.com] [--alias <org>]; fuser -k 1717/tcp`,
   and runs it with `sh -c` in a floating terminal. `fuser -k` kills **any** process on the CLI's
   OAuth redirect port 1717, before and after.

**Findings** (each one is fixed by the task named in brackets):

1. **UI freeze on every command.** `orgs.lua:4-14` waits synchronously (`vim.system():wait()`) for
   `sf config get target-org` before every deploy, retrieve, preview, Apex run, login and diff.
   Measured in `tramontina-sf`: **1188 / 1172 / 1172 ms** per call. [F1.5 async `Orgs:target`]
2. **Broken `gd` in LSP buffers.** `init.lua:280` calls `vim.lsp.util.jump_to_location`, which is
   `nil` in the installed Neovim 0.13 (checked headless). Every `gd` whose LSP answers a definition
   errors. The global `gd` replaces the default in every buffer (`telescope.lua:52` maps only `grd`).
   [F1.9 `show_document`]
3. **Duplication.** The `--target-org` flag is built 8 times (`init.lua:52,60,89,97,113,129,155,163`),
   the manifest-or-source-dir choice 6 times (`56,61,93,98,114,164`), and bundle-dir detection twice
   (`45,82`). [F1.6 `Transfer`, F1.3 `Project`]
4. **Shell strings.** Commands are concatenated into `sh -c` (`cli.lua:5-7`, `init.lua:153,183-189`).
   `shellescape` is used, but Apex selection cleanup is `; rm -f <tmp>` and the login chains `fuser`.
   [F1.2/F1.7/F1.8 argv lists only; cleanup in Lua]
5. **Visual-selection bug.** `exec_apex_selection` reads `'<`/`'>` (`init.lua:135`) while still in
   Visual mode, so it runs the **previous** selection, or nothing on the first use. [F1.7 + test]
6. **Second Apex run errors.** `nvim_buf_set_name(buf, '[SF: Apex Output]')` (`cli.lua:20`) raises
   E95 while an output buffer with that name is still open. [F1.2 output]
7. **Deprecated APIs.** `vim.fn.termopen` (`cli.lua:55`) → `jobstart{term=true}`;
   `make_position_params(0, 'utf-16')` ignores the client's encoding. [F1.2, F1.9]
8. **Wrong messages.** The diff failure is prefixed `[SF] [SF] Session invalid…` (`orgs.lua:45`
   plus `diff_session.lua` `fail`). The suggested fix `sf org login web --target-org` names a flag
   `org login web` does not have; it should be `--alias`. [F1.4]
9. **Leak.** `pending[buf]` in `init.lua` is never cleared after a diff finishes. [F1.11]
10. **Readability of the diff.** The org window is a scratch path
    (`/…/sf-diff-XXXX/force-app/main/default/classes/X.cls`) with no label saying which org or
    when. LWC/Aura retrieve the whole bundle but show one file, and a file that exists only locally
    fails with "Requested file missing". `diff_session.lua` is written without spaces (e.g.
    `local kind,bundle=path:match(...)`). [F3.x labels + bundle directory view; F1.10 formatting]
11. **Inconsistent root.** `<leader>Ft` (ctags) finds the project from the **cwd**; every other
    action uses the buffer's directory. [F1.11 uses `Project.current()`]

**Safety rules the existing diff gets right — keep them** (skill `references/neovim.md`): retrieve
only into a private `mkdtemp` sfdx project; the org buffer is `readonly`/`nomodifiable`/
`bufhidden=wipe`; the user's buffer is never modified (`changedtick` and `modified` asserted); one
session per run with cleanup on `CodeDiffClose`, `TabClosed`, `VimLeavePre`, failure and
`:SFDiffCancel`; unknown metadata types are refused.

**CodeDiff facts used here** (installed `5e9cbc1`, README:529-570 and source):
- `:CodeDiff file a b` and `:CodeDiff dir d1 d2` work without git.
- `User CodeDiffRender` passes `data.tabpage`, `original_bufnr` and `modified_bufnr`
  (`ui/view/render.lua:277`); `User CodeDiffClose` passes `data.tabpage`.
- CodeDiff sets a `winbar` only in conflict mode, so labels on our windows don't fight it.
- Explorer views may download a watcher binary unless `CODEDIFF_WATCHER_NO_AUTO_INSTALL=1` is set
  (existing skill note). Tests set it.

### Repository facts

- Dotfiles `/mnt/FILES/Projects/dotfiles`, branch `main`, HEAD `1380983`, remote
  `https://github.com/rafaelsm993/dotfiles.git`.
- Gate: `./tests/run_all.sh`. It copies `nvim/.config/nvim` into a scratch `XDG_CONFIG_HOME` (so
  `init.lua` there is **not** a symlink), runs `tests/nvim/run.lua`, and checks every key in
  `tests/fixtures/keymaps-baseline.json`. That file holds the 12 Salesforce keys: n `Fo Fl Fd FD Fr FR F= Fp FP Fa Ft`, x `Fa`.
- Last full gate: `# pass 34, fail 0`, Python `Ran 149 … OK (skipped=2)`.
- StyLua: `~/.local/share/nvim/mason/bin/stylua --config-path nvim/.config/nvim/.stylua.toml`.
- Stow: `--no-folding`; `plugins/` is **not** a stow package.

---

## Wave H — Hermes starts with the configured skin (independent; do first)

### Task H1: Capture the RED evidence (probe, no code change)

**Objective:** Record what the CLI module sees at import, before the fix.

Run (agent, bash or fish; Hermes' Python path comes from line 2 of `~/.hermes/hermes-agent/.hermes/bin/hermes`):

```bash
env -u HERMES_HOME /home/user/.hermes/tools/python-3.14.9+20261021-linux-x64/bin/python3 -I -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("hermes_live", "/home/user/.local/bin/hermes-live")
spec = importlib.util.spec_from_loader("hermes_live", loader)
live = importlib.util.module_from_spec(spec)
loader.exec_module(live)
sys.argv = ["hermes-live"]
live.prepare_hermes()
import cli
from hermes_cli.skin_engine import get_active_skin_name
print("home:", cli._hermes_home)
print("config skin:", cli.CLI_CONFIG["display"]["skin"])
print("active skin:", get_active_skin_name())
'
```

Expected now (not run here): `home: /home/user/.hermes`, `config skin: default`, `active skin: default`.
**Stop/go:** if it prints `profiles/trismegistus` and `noctalia-sync`, the cause is different. Stop and
report; do not apply H2-H4.

### Task H2: Failing test — `cli` must import after profile resolution

**Files:** Modify `tests/python/test_hermes_live.py` (add `import sys` to the imports, then add the class).

```python
class StartupOrderTest(unittest.TestCase):
    """Hermes' cli module reads config and skin at import; profile resolution must run first."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'hermes_cli').mkdir()
        (root / 'hermes_bootstrap.py').write_text('')
        (root / 'hermes_constants.py').write_text("def get_default_hermes_root():\n    return '/hermes-root'\n")
        (root / 'hermes_cli/__init__.py').write_text('')
        (root / 'hermes_cli/main.py').write_text(
            "import os\nos.environ['HERMES_HOME'] = '/hermes-root/profiles/work'\n\ndef main():\n    return 0\n")
        (root / 'cli.py').write_text(
            "import os\nHOME_AT_IMPORT = os.environ['HERMES_HOME']\n\n"
            "class HermesCLI:\n"
            "    def _get_extra_tui_widgets(self):\n        return []\n\n"
            "    def _apply_tui_skin_style(self):\n        return True\n")
        self.saved = (hermes_live.HERMES_ROOT, list(sys.path), list(sys.argv), os.environ.get('HERMES_HOME'))
        hermes_live.HERMES_ROOT = root
        os.environ.pop('HERMES_HOME', None)

    def tearDown(self):
        hermes_live.HERMES_ROOT, path, argv, home = self.saved
        sys.path[:] = path
        sys.argv[:] = argv
        if home is None:
            os.environ.pop('HERMES_HOME', None)
        else:
            os.environ['HERMES_HOME'] = home
        for name in ('cli', 'hermes_bootstrap', 'hermes_constants', 'hermes_cli', 'hermes_cli.main'):
            sys.modules.pop(name, None)
        if hasattr(sys, '_hermes_pin_default_home'):
            del sys._hermes_pin_default_home
        self.tmp.cleanup()

    def test_cli_is_imported_after_profile_resolution(self):
        hermes_live.prepare_hermes()
        import cli
        self.assertEqual(cli.HOME_AT_IMPORT, '/hermes-root/profiles/work')
```

Run: `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_hermes_live.StartupOrderTest -v`
Expected: FAIL — `AssertionError: '/hermes-root' != '/hermes-root/profiles/work'`.

### Task H3: Fix the import order

**Files:** Modify `hermes-live/.local/bin/hermes-live`, function `prepare_hermes`. Replace the whole function:

```python
def prepare_hermes():
    """Hermes' main(), set up like its launcher (.hermes/bin/hermes) after the
    update-recovery preamble, with the watching CLI installed."""
    sys.path.insert(0, str(HERMES_ROOT))
    sys._hermes_pin_default_home = True
    import hermes_bootstrap  # noqa: F401

    if not os.environ.get('HERMES_HOME'):
        from hermes_constants import get_default_hermes_root

        os.environ['HERMES_HOME'] = str(get_default_hermes_root())
    # Importing hermes_cli.main applies -p / active_profile to HERMES_HOME. `cli`
    # reads its config and skin at import time, so install() (which imports cli)
    # must run after it; the other order loads the root profile's skin.
    from hermes_cli.main import main

    if not install():
        raise ImportError('HermesCLI has no extension seam')
    sys.argv[0] = 'hermes'
    return main
```

Run the H2 command. Expected: `OK`.

### Task H4: Startup guard — apply the configured skin if another one is active

**Objective:** If a future Hermes changes import timing again, the first prompt still gets the right skin.

**Step 1 — failing tests.** In `tests/python/test_hermes_live.py`, change `FakeHermes.__init__` to add
`self.active_name = 'noctalia-sync'`, add `active=lambda: self.active_name,` to the
`types.SimpleNamespace(...)` in `FakeHermes.engine`, and add these to `SkinWatcherTest`:

```python
    def test_startup_applies_the_configured_skin(self):
        self.hermes.active_name = 'default'
        self.assertTrue(self.watcher.sync_on_start())
        self.assertEqual(self.hermes.applied, ['noctalia-sync'])
        self.assertEqual((self.hermes.accent_resets, self.hermes.repaints), (1, 1))

    def test_startup_leaves_a_matching_skin_alone(self):
        self.assertFalse(self.watcher.sync_on_start())
        self.assertEqual(self.hermes.applied, [])
```

Run: `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_hermes_live -v`
Expected: 2 errors — `AttributeError: 'SkinWatcher' object has no attribute 'sync_on_start'`.

**Step 2 — implement.** In `hermes-live`, add this method to `SkinWatcher` (after `check`):

```python
    def sync_on_start(self):
        """Apply the configured skin when startup left a different one active."""
        try:
            name = self.engine.configured()
            if self.engine.active() == name:
                return False
            self.engine.set_active_skin(name)
            self.engine.reset_accent()
            self.engine.repaint()
            debug('startup skin corrected:', name)
            return True
        except Exception as error:
            debug('startup sync failed:', repr(error))
            return False
```

In `hermes_engine`, add `active=skin_engine.get_active_skin_name,` to the returned `SimpleNamespace`.
In `install()` → `LiveSkinCLI._get_extra_tui_widgets`, call the guard right after the watcher is created:

```python
                watcher = self._dotfiles_skin_watcher = SkinWatcher(hermes_engine(self))
                watcher.sync_on_start()
```

`_get_extra_tui_widgets` runs while the TUI layout is built, before the prompt_toolkit style is
created from the active skin. So `set_active_skin` alone is enough there; `repaint` returning `False`
(no `_app` yet) is expected.

Run the module again. Expected: `Ran 7 tests … OK`.

### Task H5: GREEN evidence, docs, gate

1. Rerun the H1 probe. Expected: `home: /home/user/.hermes/profiles/trismegistus`, `config skin: noctalia-sync`, `active skin: noctalia-sync`.
2. Live check (agent): open a new WezTerm window running `hermes`, screenshot it, and confirm the
   prompt/rule colour is the `noctalia-sync` `prompt` value (currently `#67a2e4`, from
   `~/.hermes/profiles/trismegistus/skins/noctalia-sync.yaml`), not gold `#FFD700`. Use the
   `hyprland-app-screenshot` recipe. Then close the probe window. This creates one ordinary Hermes
   session in the profile.
3. `docs/hermes-workflow.md`: below the paragraph about the watcher, add:
   "hermes-live imports Hermes' `hermes_cli.main` before `cli`: `cli` loads config and skin at import,
   and only `main` resolves `-p`/`active_profile`. The other order started every session with the
   root profile's skin; `SkinWatcher.sync_on_start` re-applies the configured skin if that regresses."
4. Gate: `./tests/run_all.sh; echo GATE_EXIT=$?` → `GATE_EXIT=0`, Python `Ran 152 … OK (skipped=2)`.
5. Ask the user to open a new terminal and run `hermes`; no `/skin` should be needed. Already-running
   sessions keep their old start-up state until restarted.
6. Commit (only if authorized): `git add hermes-live/.local/bin/hermes-live tests/python/test_hermes_live.py docs/hermes-workflow.md && git commit -m "fix(hermes-live): resolve profile before importing cli so the configured skin loads"`
   (`hermes-live/` is untracked today, so this adds the whole package).

---

## Wave F1 — Build `forcekit.nvim` with parity + bug fixes (old code stays live)

All paths in this wave are relative to `/mnt/FILES/Projects/dotfiles/plugins/forcekit.nvim/`.
The plugin's own suite runs without lazy.nvim or CodeDiff:

```bash
cd /mnt/FILES/Projects/dotfiles/plugins/forcekit.nvim && nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua'
```

It prints `FORCEKIT_TESTS_OK <n> files`, or the failing file's traceback and exits non-zero.

### Task F1.1: Scaffold repo, runner, helpers, fixture

1. `mkdir -p /mnt/FILES/Projects/dotfiles/plugins && git init -b main /mnt/FILES/Projects/dotfiles/plugins/forcekit.nvim`
   (creates an empty repo; **no commit**).
2. Copy the StyLua config: `cp nvim/.config/nvim/.stylua.toml plugins/forcekit.nvim/.stylua.toml` (run from the dotfiles root).
3. Create `tests/run.lua`:

```lua
-- Headless unit suite. Run from the plugin root:
--   nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua'
vim.g.mapleader = ' '
vim.g.maplocalleader = ' '
local files = vim.fn.glob(vim.fn.getcwd() .. '/tests/test_*.lua', false, true)
local failures = 0
for _, file in ipairs(files) do
  local ok, err = xpcall(dofile, debug.traceback, file)
  if not ok then
    failures = failures + 1
    io.stderr:write(vim.fs.basename(file) .. ': ' .. tostring(err) .. '\n')
  end
end
if failures > 0 or #files == 0 then
  vim.cmd 'cquit'
end
io.stdout:write(('FORCEKIT_TESTS_OK %d files\n'):format(#files))
vim.cmd 'qa!'
```

4. Create `tests/helpers.lua`:

```lua
local H = {}

---Cli stand-in: records calls and answers `json` from `replies['<args joined by space>'] = {ok, value}`.
function H.fake_cli(replies)
  local calls = {}
  return {
    calls = calls,
    argv = function(_, args)
      return vim.list_extend({ 'sf' }, args)
    end,
    json = function(_, args, cwd, on_done)
      calls[#calls + 1] = { args = args, cwd = cwd }
      local reply = replies[table.concat(args, ' ')] or { false, 'no reply for ' .. table.concat(args, ' ') }
      on_done(reply[1], reply[2])
    end,
  }
end

---Temporary sfdx project from {relative path = lines}; returns the Project and its root.
function H.project(files, suffix)
  local root = vim.fn.tempname() .. (suffix or '')
  vim.fn.mkdir(root, 'p')
  for path, lines in pairs(files) do
    vim.fn.mkdir(vim.fs.dirname(root .. '/' .. path), 'p')
    vim.fn.writefile(lines, root .. '/' .. path)
  end
  return require('forcekit.project').find(root), root
end

---Call fn(callback) and wait until the callback ran; returns its arguments.
function H.await(fn)
  local result
  fn(function(...)
    result = { n = select('#', ...), ... }
  end)
  assert(vim.wait(5000, function()
    return result ~= nil
  end), 'callback never ran')
  return unpack(result, 1, result.n)
end

return H
```

5. Create `tests/fixtures/sf-cli.py`. It is the existing fake, plus a two-file LWC bundle; `chmod +x` it:

```python
#!/usr/bin/python3
"""Fake `sf project retrieve start --json`: writes 'org version' files into the scratch project."""
import json
import sys
import time
from pathlib import Path

args = sys.argv[1:]
assert args[:3] == ['project', 'retrieve', 'start'] and '--json' in args
assert Path.cwd().name.startswith('sf-diff-')
assert Path('sfdx-project.json').is_file()
org = args[args.index('--target-org') + 1]
if org == 'failed':
    sys.exit(1)
if org == 'bad':
    print('not-json')
    sys.exit()
if org == 'slow':
    time.sleep(3)
files = {
    'ApexClass:Demo': ['classes/Demo.cls'],
    'LightningComponentBundle:hello': ['lwc/hello/hello.js', 'lwc/hello/hello.js-meta.xml'],
}[args[args.index('--metadata') + 1]]
written = []
for file in files:
    path = Path('force-app/main/default') / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('org version\n')
    written.append({'filePath': str(path.absolute())})
print(json.dumps({'status': 0, 'result': {'files': written}}))
```

Run the suite command. Expected: exit 1 and no `FORCEKIT_TESTS_OK` (zero test files yet).

### Task F1.2: `Cli` — argv-only process boundary

**RED** — create `tests/test_cli.lua`:

```lua
local Cli = require 'forcekit.cli'

local function cli_with(result)
  local seen = {}
  local cli = Cli.new {
    bin = 'sf',
    system = function(argv, opts, callback)
      seen.argv, seen.opts = argv, opts
      callback(result)
    end,
  }
  return cli, seen
end

local function run(cli, args)
  local got
  cli:json(args, '/p', function(ok, value)
    got = { ok, value }
  end)
  assert(vim.wait(1000, function()
    return got ~= nil
  end))
  return got
end

local cli, seen = cli_with { code = 0, stdout = '{"status":0,"result":{"x":1}}' }
local got = run(cli, { 'org', 'list' })
assert(vim.deep_equal(seen.argv, { 'sf', 'org', 'list', '--json' }), vim.inspect(seen.argv))
assert(seen.opts.cwd == '/p' and seen.opts.text == true)
assert(got[1] == true and got[2].x == 1)

got = run(cli_with { code = 1, stdout = '{"status":1,"message":"No org"}' }, { 'org', 'display' })
assert(got[1] == false and got[2] == 'No org', vim.inspect(got))

got = run(cli_with { code = 0, stdout = 'not-json', stderr = '' }, { 'org', 'display' })
assert(got[1] == false and got[2] == 'invalid CLI response (exit 0)', vim.inspect(got))

assert(vim.deep_equal(Cli.new({ bin = 'sf' }):argv { 'apex', 'run' }, { 'sf', 'apex', 'run' }))
```

Run the suite → FAIL `module 'forcekit.cli' not found`.

**GREEN** — create `lua/forcekit/cli.lua`:

```lua
---Salesforce CLI process boundary. Commands are argv lists; nothing goes through a shell.
local Cli = {}
Cli.__index = Cli

---@param opts? {bin?: string, system?: function}
function Cli.new(opts)
  opts = opts or {}
  return setmetatable({
    bin = opts.bin or (vim.fn.has 'win32' == 1 and 'sf.cmd' or 'sf'),
    system = opts.system or vim.system,
  }, Cli)
end

---Full argv for `sf <args...>`.
function Cli:argv(args)
  return vim.list_extend({ self.bin }, args)
end

---Run `sf <args> --json` in `cwd`. on_done(true, result) or on_done(false, message), on the main loop.
---Returns the process handle so callers can cancel it.
function Cli:json(args, cwd, on_done, timeout)
  local argv = self:argv(vim.list_extend(vim.list_slice(args), { '--json' }))
  return self.system(argv, { cwd = cwd, text = true, timeout = timeout }, vim.schedule_wrap(function(res)
    local ok, data = pcall(vim.json.decode, res.stdout or '')
    if not ok or type(data) ~= 'table' then
      local err = vim.trim(res.stderr or '')
      return on_done(false, err ~= '' and err or ('invalid CLI response (exit ' .. tostring(res.code) .. ')'))
    end
    if res.code == 0 and data.status == 0 then
      return on_done(true, data.result)
    end
    on_done(false, data.message or ('sf exited with code ' .. tostring(res.code)))
  end))
end

return Cli
```

Run → `FORCEKIT_TESTS_OK 1 files`.

### Task F1.3: `metadata` + `Project`

**RED** — create `tests/test_metadata.lua`:

```lua
local metadata = require 'forcekit.metadata'
assert(metadata.selector 'lwc/hello/hello.js' == 'LightningComponentBundle:hello')
assert(metadata.selector 'aura/box/boxController.js' == 'AuraDefinitionBundle:box')
assert(metadata.selector 'classes/Demo.cls-meta.xml' == 'ApexClass:Demo')
assert(metadata.selector 'triggers/T.trigger' == 'ApexTrigger:T')
assert(metadata.selector 'objects/Thing__c/fields/Test__c.field-meta.xml' == 'CustomField:Thing__c.Test__c')
assert(metadata.selector 'bad/Demo.zz' == nil)
assert(metadata.bundle 'lwc/hello/hello.js' == 'lwc/hello')
assert(metadata.bundle 'classes/Demo.cls' == nil)
```

and `tests/test_project.lua`:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Project = require 'forcekit.project'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"pkg"}],"sourceApiVersion":"64.0"}' },
  ['pkg/main/default/classes/Demo.cls'] = { 'x' },
  ['pkg/main/default/lwc/hello/hello.js'] = { 'x' },
}
assert(project and project.root == vim.uv.fs_realpath(root))
assert(Project.find(root .. '/pkg/main/default/classes/Demo.cls').root == project.root, 'found from a file')
assert(Project.find(vim.fn.tempname()) == nil, 'nothing outside a project')
assert(project:config().sourceApiVersion == '64.0')
assert(project:relative(root .. '/pkg/main/default/classes/Demo.cls') == 'classes/Demo.cls')
assert(project:relative(root .. '/sfdx-project.json') == nil)
local lwc = root .. '/pkg/main/default/lwc/hello'
assert(Project.bundle_target(lwc .. '/hello.js') == lwc, 'bundles act on their directory')
assert(Project.bundle_target(root .. '/pkg/main/default/classes/Demo.cls') == root .. '/pkg/main/default/classes/Demo.cls')
assert(vim.deep_equal(project:scope_flags(), { '--source-dir', project.root .. '/force-app' }))
vim.fn.mkdir(root .. '/manifest', 'p')
vim.fn.writefile({ '<Package/>' }, root .. '/manifest/package.xml')
assert(vim.deep_equal(project:scope_flags(), { '--manifest', project.root .. '/manifest/package.xml' }))
vim.fn.delete(root, 'rf')
```

Run → FAIL `module 'forcekit.metadata' not found`.

**GREEN** — create `lua/forcekit/metadata.lua`:

```lua
---Maps a path below `<package>/main/default/` to the `--metadata` selector the CLI retrieves.
local M = {}

local TYPES = {
  cls = 'ApexClass',
  trigger = 'ApexTrigger',
  page = 'ApexPage',
  component = 'ApexComponent',
  object = 'CustomObject',
  flow = 'Flow',
  permissionset = 'PermissionSet',
  layout = 'Layout',
  resource = 'StaticResource',
}
local BUNDLES = { lwc = 'LightningComponentBundle', aura = 'AuraDefinitionBundle' }
local OBJECT_CHILDREN = {
  field = 'CustomField',
  validationRule = 'ValidationRule',
  recordType = 'RecordType',
  listView = 'ListView',
}

---Bundle directory (`lwc/hello`) and selector for a file inside an LWC/Aura bundle, else nil.
function M.bundle(relative)
  local kind, name = relative:match '^(%w+)/([%w_]+)/'
  if BUNDLES[kind] then
    return kind .. '/' .. name, BUNDLES[kind] .. ':' .. name
  end
end

---`Type:Name` selector, or nil for metadata this plugin does not know (never guess).
function M.selector(relative)
  local _, bundle_selector = M.bundle(relative)
  if bundle_selector then
    return bundle_selector
  end
  local without_meta = relative:gsub('%-meta%.xml$', '')
  local name, ext = without_meta:match '/([%w_ .%-]+)%.(%w+)$'
  if not name then
    return nil
  end
  local object = relative:match '^objects/([%w_]+)/'
  if object and OBJECT_CHILDREN[ext] then
    return OBJECT_CHILDREN[ext] .. ':' .. object .. '.' .. name
  end
  return TYPES[ext] and (TYPES[ext] .. ':' .. name) or nil
end

return M
```

and `lua/forcekit/project.lua`:

```lua
---An sfdx project: its root, its sfdx-project.json and the paths commands act on.
local Project = {}
Project.__index = Project

local BUNDLE_KINDS = { lwc = true, aura = true }

---Nearest project containing `path` (file or directory), or nil.
function Project.find(path)
  local dir = vim.fn.isdirectory(path) == 1 and path or vim.fs.dirname(path)
  local file = vim.fs.find('sfdx-project.json', { upward = true, path = dir, limit = 1 })[1]
  if not file then
    return nil
  end
  local root = vim.fs.dirname(file)
  return setmetatable({ root = vim.uv.fs_realpath(root) or root }, Project)
end

---Project of the current buffer, or of the cwd for unnamed buffers.
function Project.current()
  local name = vim.api.nvim_buf_get_name(0)
  return Project.find(name ~= '' and name or vim.fn.getcwd())
end

---Decoded sfdx-project.json ({} when unreadable).
function Project:config()
  local ok, data = pcall(vim.json.decode, table.concat(vim.fn.readfile(self.root .. '/sfdx-project.json'), '\n'))
  return ok and type(data) == 'table' and data or {}
end

---`--manifest manifest/package.xml` when the project has one, else `--source-dir force-app`.
function Project:scope_flags()
  local manifest = self.root .. '/manifest/package.xml'
  if vim.uv.fs_stat(manifest) then
    return { '--manifest', manifest }
  end
  return { '--source-dir', self.root .. '/force-app' }
end

---Deploy/retrieve target for a file: LWC/Aura files act on their whole bundle directory.
function Project.bundle_target(path)
  local parent = vim.fs.dirname(path)
  return BUNDLE_KINDS[vim.fs.basename(vim.fs.dirname(parent))] and parent or path
end

---Path below `<packageDirectory>/main/default/`, or nil outside every package directory.
function Project:relative(path)
  local source = vim.uv.fs_realpath(path)
  if not source then
    return nil
  end
  for _, pkg in ipairs(self:config().packageDirectories or {}) do
    local base = vim.uv.fs_realpath(self.root .. '/' .. pkg.path)
    if base and (base == self.root or vim.startswith(base, self.root .. '/')) then
      local prefix = base .. '/main/default/'
      if vim.startswith(source, prefix) then
        return source:sub(#prefix + 1)
      end
    end
  end
end

return Project
```

Run → `FORCEKIT_TESTS_OK 3 files`.

### Task F1.4: `Orgs` — async target, list, check, sandbox

**RED** — `tests/test_orgs.lua`:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Orgs = require 'forcekit.orgs'
local project = { root = '/p' }

local orgs = Orgs.new(H.fake_cli {
  ['config get target-org'] = { true, { { value = 'DEV' } } },
  ['org list'] = {
    true,
    {
      nonScratchOrgs = { { username = 'dev@x', alias = 'DEV' }, { username = 'prod@x' } },
      other = { { username = 'dev@x', alias = 'DEV' } },
    },
  },
  ['org display --target-org DEV'] = { false, 'expired' },
})
assert(H.await(function(cb)
  orgs:target(project, cb)
end) == 'DEV')

local list = H.await(function(cb)
  orgs:list(project, cb)
end)
assert(#list == 2, 'deduplicated by username')
local dev = vim.iter(list):find(function(o)
  return o.username == 'dev@x'
end)
assert(dev.is_default and Orgs.label(dev) == 'DEV (dev@x) ✓' and Orgs.name(dev) == 'DEV')
local prod = vim.iter(list):find(function(o)
  return o.username == 'prod@x'
end)
assert(Orgs.label(prod) == 'prod@x' and Orgs.name(prod) == 'prod@x')

local ok, message = H.await(function(cb)
  orgs:check(project, 'DEV', cb)
end)
assert(ok == false and message == 'Session invalid: expired\nRe-authenticate with <leader>Fl or run:\n  sf org login web --alias DEV', message)

local unset = Orgs.new(H.fake_cli { ['config get target-org'] = { true, { {} } } })
assert(H.await(function(cb)
  unset:target(project, cb)
end) == nil)

local sfdx = vim.fn.tempname()
vim.fn.mkdir(sfdx, 'p')
vim.fn.writefile({ '{"orgs":{"UAT":"uat@x"}}' }, sfdx .. '/alias.json')
vim.fn.writefile({ '{"loginUrl":"https://test.salesforce.com"}' }, sfdx .. '/uat@x.json')
assert(Orgs.is_sandbox('UAT', sfdx) and not Orgs.is_sandbox('DEV', sfdx))
vim.fn.delete(sfdx, 'rf')
```

Run → FAIL `module 'forcekit.orgs' not found`.

**GREEN** — `lua/forcekit/orgs.lua`:

```lua
---Org lookup and selection through the CLI. No cache: a `sf config set` run outside
---Neovim must be visible to the next command.
local Orgs = {}
Orgs.__index = Orgs

function Orgs.new(cli)
  return setmetatable({ cli = cli }, Orgs)
end

local function value(v)
  if v == nil or v == vim.NIL then
    return nil
  end
  return v
end

---on_done(org|nil): the project's target-org alias or username.
function Orgs:target(project, on_done)
  self.cli:json({ 'config', 'get', 'target-org' }, project.root, function(ok, result)
    local entry = ok and type(result) == 'table' and result[1] or {}
    on_done(value(entry.value))
  end)
end

---on_done(ok, message): make `org` the project's target-org.
function Orgs:set_target(project, org, on_done)
  self.cli:json({ 'config', 'set', 'target-org=' .. org }, project.root, on_done)
end

---Message shown when an org session cannot be used.
function Orgs.reauth_hint(org, message)
  return ('Session invalid: %s\nRe-authenticate with <leader>Fl or run:\n  sf org login web --alias %s'):format(message, org)
end

---on_done(true) or on_done(false, hint). `sf org display` refreshes the token when it can.
function Orgs:check(project, org, on_done)
  self.cli:json({ 'org', 'display', '--target-org', org }, project.root, function(ok, result)
    if ok then
      return on_done(true)
    end
    on_done(false, Orgs.reauth_hint(org, tostring(result)))
  end)
end

---on_done(orgs): authenticated orgs, one per username, with `is_default` set.
function Orgs:list(project, on_done)
  self:target(project, function(default)
    self.cli:json({ 'org', 'list' }, project.root, function(ok, result)
      local orgs, seen = {}, {}
      local function add(o)
        if type(o) ~= 'table' or not o.username or seen[o.username] then
          return
        end
        seen[o.username] = true
        local alias = type(o.alias) == 'table' and o.alias[1] or value(o.alias)
        orgs[#orgs + 1] = {
          username = o.username,
          alias = alias,
          is_default = o.isDefaultUsername or o.isDefaultDevHubUsername or default == alias or default == o.username,
        }
      end
      for _, group in pairs(ok and type(result) == 'table' and result or {}) do
        if type(group) == 'table' and group.username then
          add(group)
        elseif type(group) == 'table' then
          for _, o in ipairs(group) do
            add(o)
          end
        end
      end
      on_done(orgs)
    end)
  end)
end

function Orgs.label(org)
  local mark = org.is_default and ' ✓' or ''
  if org.alias then
    return ('%s (%s)%s'):format(org.alias, org.username, mark)
  end
  return org.username .. mark
end

function Orgs.name(org)
  return org.alias or org.username
end

---True when the CLI's stored auth marks the org as a sandbox (isSandbox or a test.salesforce.com login URL).
function Orgs.is_sandbox(org, sfdx_dir)
  sfdx_dir = sfdx_dir or vim.fs.normalize '~/.sfdx'
  local function read(path)
    if not vim.uv.fs_stat(path) then
      return nil
    end
    local ok, data = pcall(vim.json.decode, table.concat(vim.fn.readfile(path), '\n'))
    return ok and type(data) == 'table' and data or nil
  end
  local aliases = read(sfdx_dir .. '/alias.json') or {}
  local username = aliases.orgs and aliases.orgs[org] or org
  local auth = read(sfdx_dir .. '/' .. username .. '.json') or {}
  return auth.isSandbox == true or (auth.loginUrl or ''):find('test%.salesforce%.com') ~= nil
end

return Orgs
```

Run → `FORCEKIT_TESTS_OK 4 files`.

### Task F1.5: UI runners (terminal, output) — no unit test, covered by F1.6/F1.7 fakes and F2

Create `lua/forcekit/ui/terminal.lua`:

```lua
---Floating terminal for commands the user should watch (deploy, retrieve, login).
local M = {}

---Run `argv` in `cwd`; `q` closes the window once it finished. on_exit(code) is optional.
function M.run(argv, cwd, on_exit)
  local buf = vim.api.nvim_create_buf(false, true)
  local width, height = math.floor(vim.o.columns * 0.85), math.floor(vim.o.lines * 0.75)
  vim.api.nvim_open_win(buf, true, {
    relative = 'editor',
    width = width,
    height = height,
    row = math.floor((vim.o.lines - height) / 2),
    col = math.floor((vim.o.columns - width) / 2),
    style = 'minimal',
    border = 'rounded',
    title = ' Salesforce ',
    title_pos = 'center',
  })
  vim.fn.jobstart(argv, {
    term = true,
    cwd = cwd,
    on_exit = function(_, code)
      if vim.api.nvim_buf_is_valid(buf) then
        for _, mode in ipairs { 'n', 't' } do
          vim.keymap.set(mode, 'q', '<cmd>bdelete!<cr>', { buffer = buf, silent = true })
        end
      end
      vim.notify('[SF] Command finished. Press q to close.', vim.log.levels.INFO)
      if on_exit then
        on_exit(code)
      end
    end,
  })
  vim.cmd.startinsert()
  return buf
end

return M
```

Create `lua/forcekit/ui/output.lua`:

```lua
---Split that shows a command's combined output (anonymous Apex); `q` closes it.
local M = {}

---Run `argv` in `cwd`; on_exit(code) runs after the process ends (optional).
function M.run(argv, cwd, system, on_exit)
  system = system or vim.system
  local buf = vim.api.nvim_create_buf(false, true)
  vim.bo[buf].bufhidden = 'wipe'
  vim.bo[buf].filetype = 'sf-output'
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, { '⏳ Running: ' .. table.concat(argv, ' '), '' })
  vim.keymap.set('n', 'q', '<cmd>bdelete!<cr>', { buffer = buf, silent = true })
  vim.cmd 'botright split'
  vim.api.nvim_win_set_buf(0, buf)
  pcall(vim.api.nvim_buf_set_name, buf, '[SF: Apex Output]') -- a second open output keeps no name instead of E95
  system(argv, { cwd = cwd, text = true }, vim.schedule_wrap(function(result)
    if on_exit then
      on_exit(result.code)
    end
    if not vim.api.nvim_buf_is_valid(buf) then
      return
    end
    local lines = vim.split((result.stdout or '') .. (result.stderr or ''), '\n')
    while #lines > 0 and lines[#lines] == '' do
      table.remove(lines)
    end
    vim.api.nvim_buf_set_lines(buf, 0, -1, false, #lines > 0 and lines or { '(no output)' })
    vim.bo[buf].modifiable = false
    vim.notify('[SF] Apex finished. Press q to close.', vim.log.levels.INFO)
  end))
  return buf
end

return M
```

Run the suite → still `FORCEKIT_TESTS_OK 4 files` (load check: `nvim --headless -u NONE -c 'set rtp^=.' -c 'lua require"forcekit.ui.terminal"; require"forcekit.ui.output"' -c qa` exits 0).

### Task F1.6: `Transfer` — deploy/retrieve/preview in one object

**RED** — `tests/test_transfer.lua`:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Transfer = require 'forcekit.transfer'
local Orgs = require 'forcekit.orgs'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"force-app"}]}' },
  ['force-app/main/default/lwc/hello/hello.js'] = { 'x' },
  ['force-app/main/default/classes/Demo.cls'] = { 'x' },
}
local runs = {}
local function context(org)
  local cli = H.fake_cli { ['config get target-org'] = { true, { { value = org } } } }
  return {
    cli = cli,
    orgs = Orgs.new(cli),
    terminal = {
      run = function(argv, cwd)
        runs[#runs + 1] = { argv = argv, cwd = cwd }
      end,
    },
  }
end

local deploy = Transfer.new('deploy', context 'DEV')
local lwc = root .. '/force-app/main/default/lwc/hello'
deploy:file(project, lwc .. '/hello.js')
assert(vim.deep_equal(runs[1].argv, { 'sf', 'project', 'deploy', 'start', '--source-dir', lwc, '--target-org', 'DEV' }), vim.inspect(runs[1]))
assert(runs[1].cwd == project.root)

Transfer.new('retrieve', context(nil)):project(project)
assert(vim.deep_equal(runs[2].argv, { 'sf', 'project', 'retrieve', 'start', '--source-dir', project.root .. '/force-app' }), 'no org flag without a target org')

deploy:preview(project)
assert(vim.deep_equal(vim.list_slice(runs[3].argv, 1, 4), { 'sf', 'project', 'deploy', 'preview' }))

deploy:file(project, '')
assert(#runs == 3, 'an unnamed buffer runs nothing')
vim.fn.delete(root, 'rf')
```

Run → FAIL `module 'forcekit.transfer' not found`.

**GREEN** — `lua/forcekit/transfer.lua`:

```lua
---`sf project deploy|retrieve` for the current file/bundle, the whole project, or a preview.
local Project = require 'forcekit.project'

local Transfer = {}
Transfer.__index = Transfer

---@param verb 'deploy'|'retrieve'
---@param ctx {cli: table, orgs: table, terminal: table}
function Transfer.new(verb, ctx)
  return setmetatable({ verb = verb, ctx = ctx }, Transfer)
end

---`sf project <verb> <action> <flags> [--target-org <org>]` in a floating terminal.
function Transfer:run(project, action, flags)
  self.ctx.orgs:target(project, function(org)
    local args = vim.list_extend({ 'project', self.verb, action }, flags)
    if org then
      vim.list_extend(args, { '--target-org', org })
    end
    self.ctx.terminal.run(self.ctx.cli:argv(args), project.root)
  end)
end

function Transfer:file(project, path)
  if path == '' then
    return vim.notify('[SF] No file open', vim.log.levels.WARN)
  end
  self:run(project, 'start', { '--source-dir', Project.bundle_target(path) })
end

function Transfer:project(project)
  self:run(project, 'start', project:scope_flags())
end

function Transfer:preview(project)
  self:run(project, 'preview', project:scope_flags())
end

return Transfer
```

Run → `FORCEKIT_TESTS_OK 5 files`.

### Task F1.7: Diff `Session` (port, readable, unchanged safety)

**RED** — `tests/test_session.lua` (port of the dotfiles test, with a fake view):

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Cli = require 'forcekit.cli'
local Session = require 'forcekit.diff.session'

local project, root = H.project({
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"pkg"}],"sourceApiVersion":"64.0"}' },
  ['pkg/main/default/classes/Demo.cls'] = { 'saved' },
}, ' project')
local path = root .. '/pkg/main/default/classes/Demo.cls'
vim.cmd('noautocmd edit ' .. vim.fn.fnameescape(path))
local buf = vim.api.nvim_get_current_buf()
vim.api.nvim_buf_set_lines(buf, 0, -1, false, { 'unsaved' })
local tick = vim.api.nvim_buf_get_changedtick(buf)

local cli = Cli.new { bin = vim.fn.getcwd() .. '/tests/fixtures/sf-cli.py' }
local seen = {}
local view = {
  open = function(_, session)
    assert(vim.fn.readfile(session:org_path())[1] == 'org version')
    seen[session] = true
  end,
}
local function start(org)
  local session = Session.new { buf = buf, project = project, org = org, cli = cli, view = view, notify = function() end }
  session:start()
  return session
end

local a, b = start 'test', start 'test'
assert(a.tmpdir ~= b.tmpdir, 'one scratch project per comparison')
assert(vim.wait(4000, function()
  return seen[a] and seen[b]
end), a.error or b.error or 'no result')
a:close()
assert(vim.fn.isdirectory(b.tmpdir) == 1, 'closing one session keeps the other')
b:close()

for _, org in ipairs { 'failed', 'bad', 'slow' } do
  local session = start(org)
  if org == 'slow' then
    session:cancel()
  end
  assert(vim.wait(4000, function()
    return session.closed
  end), org)
  assert(not seen[session] and vim.fn.isdirectory(session.tmpdir) == 0, org)
end

assert(vim.api.nvim_buf_get_changedtick(buf) == tick and vim.bo[buf].modified, 'local buffer untouched')
assert(vim.fn.readfile(path)[1] == 'saved', 'local file untouched')
vim.cmd('bwipeout! ' .. buf)
vim.fn.delete(root, 'rf')
```

Run → FAIL `module 'forcekit.diff.session' not found`.

**GREEN** — `lua/forcekit/diff/session.lua`:

```lua
---One org-vs-local comparison. The org copy is retrieved into a private scratch sfdx
---project; the CLI never points at the user's checkout (retrieve-over-local destroys work).
local metadata = require 'forcekit.metadata'
local api = vim.api

local Session = {}
Session.__index = Session

---@param opts {buf: integer, project: table, org: string, cli: table, view: table, notify?: function}
function Session.new(opts)
  return setmetatable({
    buf = opts.buf,
    path = api.nvim_buf_get_name(opts.buf),
    project = opts.project,
    org = opts.org,
    cli = opts.cli,
    view = opts.view,
    notify = opts.notify or vim.notify,
  }, Session)
end

---Absolute path of `relative` (default: the compared file) inside the scratch project.
function Session:org_path(relative)
  return self.tmpdir .. '/force-app/main/default/' .. (relative or self.relative)
end

function Session:close()
  if self.closed then
    return
  end
  self.closed = true
  if self.group then
    api.nvim_del_augroup_by_id(self.group)
  end
  if self.tmpdir then
    vim.fn.delete(self.tmpdir, 'rf')
  end
  if self.on_close then
    self.on_close(self)
  end
end

function Session:cancel()
  if self.closed then
    return
  end
  if self.job then
    pcall(self.job.kill, self.job, 15)
  end
  self:close()
end

function Session:fail(err)
  self.error = tostring(err)
  self:close()
  self.notify('[SF] ' .. self.error, vim.log.levels.ERROR)
end

---Private sfdx project with the checkout's API version, so the retrieve matches it.
function Session:create_scratch()
  local base = vim.env.TMPDIR or vim.fs.dirname(vim.fn.tempname())
  local work = assert(vim.uv.fs_mkdtemp(base .. '/sf-diff-XXXXXX'))
  self.tmpdir = vim.uv.fs_realpath(work)
  self.group = api.nvim_create_augroup('sf-diff-' .. vim.fs.basename(work), {})
  api.nvim_create_autocmd('VimLeavePre', {
    group = self.group,
    callback = function()
      self:cancel()
    end,
  })
  vim.fn.mkdir(self.tmpdir .. '/force-app')
  local config = {
    packageDirectories = { { path = 'force-app', default = true } },
    sourceApiVersion = self.project:config().sourceApiVersion,
  }
  assert(vim.fn.writefile({ vim.json.encode(config) }, self.tmpdir .. '/sfdx-project.json') == 0)
end

function Session:start()
  local ok, err = pcall(function()
    assert(vim.uv.fs_realpath(self.path), 'Save the file once before comparing')
    self.relative = self.project:relative(self.path)
    local selector = assert(self.relative and metadata.selector(self.relative), 'Unsupported Salesforce package or metadata type')
    self:create_scratch()
    local args = { 'project', 'retrieve', 'start', '--metadata', selector, '--target-org', self.org }
    self.job = self.cli:json(args, self.tmpdir, function(done, result)
      self:finish(done, result)
    end, 120000)
  end)
  if not ok then
    self:fail(err)
  end
end

function Session:finish(ok, result)
  self.job = nil
  if self.closed then
    return
  end
  local shown, err = pcall(function()
    assert(ok, 'Retrieve failed: ' .. tostring(result))
    assert(api.nvim_buf_is_valid(self.buf) and api.nvim_buf_get_name(self.buf) == self.path, 'Source closed or renamed')
    assert(vim.fn.filereadable(self:org_path()) == 1, 'Requested file missing from org response')
    self.view:open(self)
  end)
  if not shown then
    self:fail(err)
  end
end

return Session
```

Run → `FORCEKIT_TESTS_OK 6 files`.

### Task F1.8: Parity `View` (CodeDiff file view, read-only org side)

Create `lua/forcekit/diff/view.lua` (tested through CodeDiff in F2.4; F3 replaces it):

```lua
---Shows a diff Session in CodeDiff: org copy on the left (read-only), the user's buffer on the right.
local api = vim.api

local View = {}
View.__index = View

function View.new()
  return setmetatable({}, View)
end

local function load_codediff()
  local ok, lazy = pcall(require, 'lazy')
  if ok then
    lazy.load { plugins = { 'codediff.nvim' } }
  end
end

function View:open(session)
  local previous = api.nvim_get_current_tabpage()
  load_codediff()
  local org_path = session:org_path()
  api.nvim_cmd({ cmd = 'CodeDiff', args = { 'file', org_path, session.path } }, {})
  session.tab = api.nvim_get_current_tabpage()
  assert(session.tab ~= previous, 'CodeDiff could not open a new tab')
  session.left = vim.fn.bufnr(org_path)
  assert(session.left > 0 and vim.fn.bufwinid(session.left) ~= -1, 'Org buffer not found')
  vim.bo[session.left].readonly = true
  vim.bo[session.left].modifiable = false
  vim.bo[session.left].bufhidden = 'wipe'
  self:close_with_tab(session)
end

---Close the session (deleting its scratch project) when its CodeDiff tab closes.
function View:close_with_tab(session)
  local function ours(ev)
    return ev.data and ev.data.tabpage == session.tab
  end
  api.nvim_create_autocmd('User', {
    group = session.group,
    pattern = 'CodeDiffClose',
    callback = function(ev)
      if ours(ev) then
        session:close()
      end
    end,
  })
  api.nvim_create_autocmd('TabClosed', {
    group = session.group,
    callback = function()
      vim.schedule(function()
        if not api.nvim_tabpage_is_valid(session.tab) then
          session:close()
        end
      end)
    end,
  })
end

return View
```

### Task F1.9: `apex` + `navigation`

**RED** — `tests/test_apex.lua` (fails today's way: marks read inside Visual mode):

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local forcekit = require 'forcekit'

local _, root = H.project {
  ['sfdx-project.json'] = { '{}' },
  ['scripts/a.apex'] = { 'one', 'two', 'three' },
}
local captured
forcekit.setup {
  system = function(_, _, callback)
    callback { code = 0, stdout = '{"status":0,"result":[{}]}' }
  end,
  output = {
    run = function(argv, _, _, on_exit)
      captured = { argv = argv, lines = vim.fn.readfile(argv[5]) }
      if on_exit then
        on_exit(0)
      end
    end,
  },
  terminal = { run = function() end },
}
vim.cmd('edit ' .. vim.fn.fnameescape(root .. '/scripts/a.apex'))
vim.api.nvim_feedkeys(vim.keycode 'ggjVj<Space>Fa', 'x', false)
assert(vim.wait(1000, function()
  return captured ~= nil
end), 'Apex selection did not run')
assert(vim.deep_equal(captured.lines, { 'two', 'three' }), vim.inspect(captured.lines))
assert(vim.deep_equal(vim.list_slice(captured.argv, 1, 4), { 'sf', 'apex', 'run', '--file' }))
assert(vim.fn.filereadable(captured.argv[5]) == 0, 'temp file removed after the run')
vim.cmd 'bwipeout!'
vim.fn.delete(root, 'rf')
```

(It fails with `module 'forcekit' not found` until F1.10, then passes only with the `<Esc>` in F1.10.)

**GREEN** — `lua/forcekit/apex.lua`:

```lua
---Anonymous Apex: the current file, or the last visual selection through a temp file.
local M = {}

---Lines of the last visual selection; charwise selections are cut to their columns.
function M.selection(buf)
  local first, last = vim.api.nvim_buf_get_mark(buf, '<'), vim.api.nvim_buf_get_mark(buf, '>')
  local lines = vim.api.nvim_buf_get_lines(buf, first[1] - 1, last[1], false)
  if vim.fn.visualmode() == 'v' and #lines > 0 then
    if #lines == 1 then
      lines[1] = lines[1]:sub(first[2] + 1, last[2] + 1)
    else
      lines[1] = lines[1]:sub(first[2] + 1)
      lines[#lines] = lines[#lines]:sub(1, last[2] + 1)
    end
  end
  return lines
end

local function run(ctx, project, file, on_exit)
  ctx.orgs:target(project, function(org)
    local args = { 'apex', 'run', '--file', file }
    if org then
      vim.list_extend(args, { '--target-org', org })
    end
    ctx.output.run(ctx.cli:argv(args), project.root, nil, on_exit)
  end)
end

function M.run_file(ctx, project, path)
  if path == '' then
    return vim.notify('[SF] No file open', vim.log.levels.WARN)
  end
  run(ctx, project, path)
end

function M.run_lines(ctx, project, lines)
  local tmp = vim.fn.tempname() .. '.apex'
  vim.fn.writefile(lines, tmp)
  run(ctx, project, tmp, function()
    os.remove(tmp)
  end)
end

return M
```

`lua/forcekit/navigation.lua`:

```lua
---`gd`: LSP definition first; ctags when the server has nothing (apex_ls often has nothing).
local M = {}

local function tag_jump(word, quiet)
  local ok, err = pcall(vim.cmd.tag, word)
  if not ok and not quiet then
    vim.notify('[SF] Tag not found: ' .. tostring(err), vim.log.levels.WARN)
  end
end

function M.definition()
  local word = vim.fn.expand '<cword>'
  local client = vim.iter(vim.lsp.get_clients { bufnr = 0 }):find(function(c)
    return c:supports_method 'textDocument/definition'
  end)
  if not client then
    return tag_jump(word, true)
  end
  local params = vim.lsp.util.make_position_params(0, client.offset_encoding)
  client:request('textDocument/definition', params, function(err, result)
    if err or not result or vim.tbl_isempty(result) then
      vim.notify('[SF] LSP found nothing — jumping via tags', vim.log.levels.INFO)
      return tag_jump(word)
    end
    local location = vim.islist(result) and result[1] or result
    vim.lsp.util.show_document(location, client.offset_encoding, { focus = true })
  end, 0)
end

return M
```

### Task F1.10: `Actions` + `setup` (keys unchanged)

**RED** — `tests/test_setup.lua`:

```lua
local forcekit = require 'forcekit'
forcekit.setup {}
forcekit.setup {}
local count = 0
for _, map in ipairs(vim.api.nvim_get_keymap 'n') do
  if map.desc == '[F]orce: diff file vs org' then
    count = count + 1
  end
end
assert(count == 1, 'setup twice leaves one mapping')
assert(vim.fn.exists ':SFDiffCancel' == 2)
for _, lhs in ipairs { ' Fo', ' Fl', ' Fd', ' FD', ' Fr', ' FR', ' F=', ' Fp', ' FP', ' Fa', ' Ft' } do
  assert(vim.fn.maparg(lhs, 'n') ~= '', 'missing n ' .. lhs)
end
assert(vim.fn.maparg(' Fa', 'x') ~= '', 'missing x Fa')
assert(vim.fn.maparg('gd', 'n') ~= '', 'missing gd')
```

Run → FAIL `module 'forcekit' not found`.

**GREEN** — `lua/forcekit/actions.lua`:

```lua
---What each <leader>F key does. Every method receives the current Project.
local Orgs = require 'forcekit.orgs'
local Transfer = require 'forcekit.transfer'
local Session = require 'forcekit.diff.session'
local apex = require 'forcekit.apex'

local Actions = {}
Actions.__index = Actions

local function info(msg)
  vim.notify('[SF] ' .. msg, vim.log.levels.INFO)
end
local function warn(msg)
  vim.notify('[SF] ' .. msg, vim.log.levels.WARN)
end

---@param ctx {cli: table, orgs: table, terminal: table, output: table, view: table}
function Actions.new(ctx)
  return setmetatable({
    ctx = ctx,
    deploy = Transfer.new('deploy', ctx),
    retrieve = Transfer.new('retrieve', ctx),
    pending = {}, -- buffer -> diff Session still retrieving or open
  }, Actions)
end

function Actions:select_org(project)
  self.ctx.orgs:list(project, function(orgs)
    if #orgs == 0 then
      return warn 'No authenticated orgs found. Run: sf org login web'
    end
    vim.ui.select(orgs, { prompt = 'Select Salesforce Org', format_item = Orgs.label }, function(org)
      if not org then
        return
      end
      local name = Orgs.name(org)
      self.ctx.orgs:set_target(project, name, function(ok)
        if ok then
          info('Default org set to: ' .. name)
        else
          vim.notify('[SF] Failed to set org', vim.log.levels.ERROR)
        end
      end)
    end)
  end)
end

---Browser login; frees the CLI's OAuth redirect port before and after (an old login may hold it).
function Actions:login(project)
  local function free_port()
    if vim.fn.executable 'fuser' == 1 then
      vim.system({ 'fuser', '-k', '1717/tcp' }):wait()
    end
  end
  self.ctx.orgs:target(project, function(org)
    local args = { 'org', 'login', 'web' }
    if org then
      if Orgs.is_sandbox(org) then
        vim.list_extend(args, { '--instance-url', 'https://test.salesforce.com' })
      end
      vim.list_extend(args, { '--alias', org })
    end
    free_port()
    self.ctx.terminal.run(self.ctx.cli:argv(args), vim.fn.getcwd(), free_port)
  end)
end

function Actions:deploy_file(project)
  self.deploy:file(project, vim.api.nvim_buf_get_name(0))
end
function Actions:deploy_project(project)
  self.deploy:project(project)
end
function Actions:preview_deploy(project)
  self.deploy:preview(project)
end
function Actions:retrieve_file(project)
  self.retrieve:file(project, vim.api.nvim_buf_get_name(0))
end
function Actions:retrieve_project(project)
  self.retrieve:project(project)
end
function Actions:preview_retrieve(project)
  self.retrieve:preview(project)
end

function Actions:run_apex_file(project)
  apex.run_file(self.ctx, project, vim.api.nvim_buf_get_name(0))
end
function Actions:run_apex_selection(project)
  apex.run_lines(self.ctx, project, apex.selection(0))
end

function Actions:generate_tags(project)
  local tags = project.root .. '/tags'
  local argv = { 'ctags', '-R', '--languages=Java', '--langmap=Java:.cls.trigger.apex', '-f', tags, project.root .. '/force-app' }
  vim.fn.jobstart(argv, {
    on_exit = function(_, code)
      if code == 0 then
        vim.opt.tags:prepend(tags)
        info 'Tags generated — gd now works across all Apex files'
      else
        vim.notify('[SF] ctags failed (is universal-ctags installed?)', vim.log.levels.ERROR)
      end
    end,
  })
end

function Actions:diff_file(project)
  local buf = vim.api.nvim_get_current_buf()
  self.ctx.orgs:target(project, function(org)
    if not org then
      return warn 'Select a target org with <leader>Fo'
    end
    local session = Session.new { buf = buf, project = project, org = org, cli = self.ctx.cli, view = self.ctx.view }
    self.pending[buf] = session
    session.on_close = function()
      if self.pending[buf] == session then
        self.pending[buf] = nil
      end
    end
    self.ctx.orgs:check(project, org, function(ok, hint)
      if session.closed or self.pending[buf] ~= session then
        return
      end
      if not ok then
        return session:fail(hint)
      end
      if not vim.api.nvim_buf_is_valid(buf) or vim.api.nvim_buf_get_name(buf) ~= session.path then
        return session:close()
      end
      session:start()
    end)
  end)
end

---:SFDiffCancel — stop a comparison that is still retrieving (an open diff closes with its tab).
function Actions:cancel_diff()
  local session = self.pending[vim.api.nvim_get_current_buf()]
  if session and not session.tab then
    session:cancel()
  end
end

return Actions
```

`lua/forcekit/init.lua`:

```lua
---forcekit.nvim — Salesforce CLI workflow: org selection, login, deploy/retrieve,
---anonymous Apex and org-vs-local CodeDiff.
local Project = require 'forcekit.project'

local M = {}

-- Keys and descriptions are a contract (dotfiles tests/fixtures/keymaps-baseline.json).
local KEYS = {
  { 'n', 'Fo', 'select_org', '[F]orce: select [o]rg' },
  { 'n', 'Fl', 'login', '[F]orce: [l]ogin / re-authenticate org' },
  { 'n', 'Fd', 'deploy_file', '[F]orce: [d]eploy file/bundle' },
  { 'n', 'FD', 'deploy_project', '[F]orce: [D]eploy project' },
  { 'n', 'Fr', 'retrieve_file', '[F]orce: [r]etrieve file/bundle' },
  { 'n', 'FR', 'retrieve_project', '[F]orce: [R]etrieve project' },
  { 'n', 'F=', 'diff_file', '[F]orce: diff file vs org' },
  { 'n', 'Fp', 'preview_deploy', '[F]orce: [p]review deploy' },
  { 'n', 'FP', 'preview_retrieve', '[F]orce: [P]review retrieve' },
  { 'n', 'Fa', 'run_apex_file', '[F]orce: run [a]nonymous Apex file' },
  { 'v', 'Fa', 'run_apex_selection', '[F]orce: run [a]nonymous Apex selection' },
  { 'n', 'Ft', 'generate_tags', '[F]orce: generate Apex [t]ags' },
}

local function bind(actions, mode, method)
  return function()
    if mode == 'v' then
      vim.cmd.normal { vim.keycode '<Esc>', bang = true } -- leave Visual so '< and '> are this selection
    end
    local project = Project.current()
    if not project then
      return vim.notify('[SF] Not inside an sfdx-project (no sfdx-project.json found)', vim.log.levels.WARN)
    end
    actions[method](actions, project)
  end
end

---Idempotent: safe to call again (e.g. after :Lazy reload).
---@param opts? {bin?: string, system?: function, terminal?: table, output?: table, view?: table}
function M.setup(opts)
  opts = opts or {}
  local cli = require('forcekit.cli').new { bin = opts.bin, system = opts.system }
  local ctx = {
    cli = cli,
    orgs = require('forcekit.orgs').new(cli),
    terminal = opts.terminal or require 'forcekit.ui.terminal',
    output = opts.output or require 'forcekit.ui.output',
    view = opts.view or require('forcekit.diff.view').new(),
  }
  local actions = require('forcekit.actions').new(ctx)
  M.actions = actions
  for _, key in ipairs(KEYS) do
    local mode, suffix, method, desc = unpack(key)
    vim.keymap.set(mode, '<leader>' .. suffix, bind(actions, mode, method), { desc = desc })
  end
  pcall(vim.api.nvim_del_user_command, 'SFDiffCancel')
  vim.api.nvim_create_user_command('SFDiffCancel', function()
    actions:cancel_diff()
  end, { desc = 'Cancel the current Salesforce comparison' })
  vim.keymap.set('n', 'gd', require('forcekit.navigation').definition, { desc = 'LSP: Go to Definition (with ctags fallback)' })
  return actions
end

return M
```

Run → `FORCEKIT_TESTS_OK 8 files` (cli, metadata, project, orgs, transfer, session, apex, setup).

### Task F1.11: Format, README, plugin gate

1. `~/.local/share/nvim/mason/bin/stylua --config-path plugins/forcekit.nvim/.stylua.toml plugins/forcekit.nvim/lua plugins/forcekit.nvim/tests` (from the dotfiles root), then rerun the suite → `FORCEKIT_TESTS_OK 8 files`.
2. Create `plugins/forcekit.nvim/README.md`: one paragraph of purpose, the 12-key table (copy the KEYS descriptions), `:SFDiffCancel`, "Requires the Salesforce CLI (`sf`), codediff.nvim for `<leader>F=`, universal-ctags for `<leader>Ft`", the lazy spec from F2.2, the test command, and the safety rules from the analysis. Add `LICENSE` (MIT, `Copyright (c) 2026 Rafael Moraes`) per A3.
3. Green checkpoint (user commits inside the plugin repo, only if authorized):
   `git -C plugins/forcekit.nvim add -A && git -C plugins/forcekit.nvim commit -m "feat: forcekit.nvim — Salesforce CLI workflow extracted from dotfiles"`.

---

## Wave F2 — Switch the dotfiles to the plugin (keys and behaviour identical)

### Task F2.1: Failing integration test

Delete `tests/nvim/test_salesforce_diff.lua` and `tests/fixtures/sf-cli.py`; they moved into the plugin.
Create `tests/nvim/test_forcekit.lua`:

```lua
-- forcekit.nvim loads from the dotfiles mirror and opens org-vs-local diffs in CodeDiff.
vim.env.CODEDIFF_WATCHER_NO_AUTO_INSTALL = '1'
local api = vim.api
local plugin = require('lazy.core.config').plugins['forcekit.nvim']
local mirror = vim.env.DOTFILES_TEST_ROOT .. '/plugins/forcekit.nvim'
assert(plugin and plugin.dir == mirror, 'forcekit not loaded from the mirror: ' .. vim.inspect(plugin and plugin.dir))
assert(vim.fn.exists ':SFDiffCancel' == 2, 'forcekit setup did not run')

local Cli = require 'forcekit.cli'
local Project = require 'forcekit.project'
local Session = require 'forcekit.diff.session'
local View = require 'forcekit.diff.view'

local root = vim.fn.tempname() .. ' project'
local function write(rel, lines)
  vim.fn.mkdir(vim.fs.dirname(root .. '/' .. rel), 'p')
  vim.fn.writefile(lines, root .. '/' .. rel)
end
write('sfdx-project.json', { '{"packageDirectories":[{"path":"pkg"}],"sourceApiVersion":"64.0"}' })
write('pkg/main/default/classes/Demo.cls', { 'saved' })
local project = Project.find(root)

local path = root .. '/pkg/main/default/classes/Demo.cls'
vim.cmd('edit ' .. vim.fn.fnameescape(path))
local buf = api.nvim_get_current_buf()
api.nvim_buf_set_lines(buf, 0, -1, false, { 'unsaved' })
local tick = api.nvim_buf_get_changedtick(buf)
local session = Session.new {
  buf = buf,
  project = project,
  org = 'test',
  cli = Cli.new { bin = mirror .. '/tests/fixtures/sf-cli.py' },
  view = View.new(),
  notify = function() end,
}
session:start()
assert(vim.wait(4000, function()
  return session.tab or session.error
end), 'CodeDiff did not open')
assert(session.tab, session.error)
assert(vim.wait(1200, function()
  return vim.bo[session.left].readonly and not vim.bo[session.left].modifiable
end), 'org side not read-only')
assert(vim.fn.bufwinid(buf) ~= -1, 'local buffer not in the diff')
assert(api.nvim_buf_get_changedtick(buf) == tick and vim.bo[buf].modified, 'local buffer untouched')
assert(vim.fn.readfile(path)[1] == 'saved', 'local file untouched')
vim.cmd 'tabclose'
assert(vim.wait(1000, function()
  return session.closed
end), 'session not closed with its tab')
vim.cmd('bwipeout! ' .. buf)
vim.fn.delete(root, 'rf')
```

Run: `./tests/run_all.sh` → FAIL: `forcekit not loaded from the mirror: nil`.

### Task F2.2: lazy `dev` path + plugin spec

1. `nvim/.config/nvim/lua/custom/config/lazy.lua` — insert above `require('lazy').setup(`:

```lua
-- Plugins developed inside the dotfiles repo (plugins/<name>, git submodules) load
-- straight from that checkout: saved edits apply without copying or restowing.
-- Without a checkout (fresh machine before bootstrap) lazy clones them from GitHub.
local function dotfiles_plugins()
  if vim.env.DOTFILES_PLUGINS then
    return vim.env.DOTFILES_PLUGINS
  end
  local repo = vim.uv.fs_realpath(vim.fn.stdpath 'config' .. '/init.lua') -- <repo>/nvim/.config/nvim/init.lua
  if not repo then
    return vim.fn.stdpath 'data' .. '/dev'
  end
  for _ = 1, 4 do
    repo = vim.fs.dirname(repo)
  end
  return repo .. '/plugins'
end
```

and add `dev = { path = dotfiles_plugins(), fallback = true },` as the first entry of the options
table (before `ui = {`).

2. Replace `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua` entirely:

```lua
---@module 'lazy'
---@type LazySpec
return {
  {
    -- which-key: register the <leader>F group label only (descriptions come from forcekit's keymaps)
    'folke/which-key.nvim',
    optional = true,
    opts = function(_, opts)
      opts.spec = opts.spec or {}
      vim.list_extend(opts.spec, {
        { '<leader>F', group = '[F]orce / Salesforce', icon = '☁' },
        { '<leader>F', group = '[F]orce / Salesforce', icon = '☁', mode = 'v' },
      })
      return opts
    end,
  },
  {
    -- Developed in the dotfiles at plugins/forcekit.nvim (see lua/custom/config/lazy.lua `dev`).
    'rafaelsm993/forcekit.nvim',
    dev = true,
    lazy = false,
    init = function()
      -- sf is a mise npm tool: make it reachable when Neovim starts without mise's shims on PATH.
      if vim.fn.has 'win32' == 0 and vim.fn.executable 'sf' == 0 then
        local data_home = vim.env.XDG_DATA_HOME or vim.fn.expand '~/.local/share'
        local shims = (vim.env.MISE_DATA_DIR or data_home .. '/mise') .. '/shims'
        if vim.fn.executable(shims .. '/sf') == 1 then
          local path = vim.env.PATH
          vim.env.PATH = path and path ~= '' and (path .. ':' .. shims) or shims
        end
      end
    end,
    config = function()
      local function setup()
        require('forcekit').setup()
      end
      if vim.v.vim_did_enter == 1 then
        setup() -- :Lazy reload
      else
        vim.api.nvim_create_autocmd('User', { pattern = 'LazyDone', once = true, callback = setup })
      end
    end,
  },
}
```

3. `tests/run_all.sh` — after the `export TMPDIR=… XDG_CACHE_HOME=$t/cache` line add:

```bash
export DOTFILES_PLUGINS=$PWD/plugins DOTFILES_MIRROR_UPDATE=0 CODEDIFF_WATCHER_NO_AUTO_INSTALL=1
```

and before the `nvim --headless -i NONE -c 'doautocmd VimEnter'` line add:

```bash
(cd plugins/forcekit.nvim && nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua') 2>&1 | tee "$t/forcekit.log"
grep -q FORCEKIT_TESTS_OK "$t/forcekit.log"
```

### Task F2.3: Remove the old modules and their links

1. Safety copy first: `tar -czf "$TMPDIR/salesforce-lua-before-forcekit.tgz" -C nvim/.config/nvim/lua/custom salesforce`
   (the directory is untracked; this is its only backup until the plugin repo is committed).
2. `rm -r nvim/.config/nvim/lua/custom/salesforce`
3. Remove exactly the now-dangling links:
   `for f in cli diff_session init orgs; do l=~/.config/nvim/lua/custom/salesforce/$f.lua; test -L "$l" && rm "$l"; done; rmdir ~/.config/nvim/lua/custom/salesforce 2>/dev/null; true`
4. `rg -n "custom.salesforce" nvim tests` → expected: no output.

### Task F2.4: Gate + live check

1. `./tests/run_all.sh; echo GATE_EXIT=$?` → `GATE_EXIT=0`. The keymap baseline still resolves all
   12 keys; `FORCEKIT_TESTS_OK 8 files`; `DOTFILES_NVIM_TESTS_OK`.
2. Live check in the real editor: `nvim --headless -c 'lua io.stdout:write(require("lazy.core.config").plugins["forcekit.nvim"].dir.."\n")' -c qa`
   → `/mnt/FILES/Projects/dotfiles/plugins/forcekit.nvim`.
3. Ask the user to open an Apex class in `tramontina-sf` and press `<leader>F=` against a real org.
   That is the real-org acceptance step; until it is done, report the fake CLI as the only evidence.
4. Commit (user, only if authorized): plugin pointer and dotfiles changes come in F4.6 together
   with `.gitmodules`.

---

## Wave F3 — Readable org-vs-local diffs (labels + whole-bundle view)

### Task F3.1: Failing tests

Append to `tests/nvim/test_forcekit.lua`, before the final `vim.fn.delete(root, 'rf')`:

```lua
-- Labels: each window says which side it is, which org and when it was retrieved.
local function winbars(tab)
  local bars = {}
  for _, win in ipairs(api.nvim_tabpage_list_wins(tab)) do
    local bar = vim.wo[win].winbar
    if bar ~= '' then
      bars[#bars + 1] = bar
    end
  end
  table.sort(bars)
  return bars
end
local function compare(rel)
  local target = root .. '/' .. rel
  if api.nvim_buf_get_name(0) ~= target then
    vim.cmd('edit ' .. vim.fn.fnameescape(target))
  end
  local s = Session.new {
    buf = api.nvim_get_current_buf(),
    project = project,
    org = 'test',
    cli = Cli.new { bin = mirror .. '/tests/fixtures/sf-cli.py' },
    view = View.new {
      clock = function()
        return '12:00'
      end,
    },
    notify = function() end,
  }
  s:start()
  assert(vim.wait(4000, function()
    return s.tab or s.error
  end), 'CodeDiff did not open for ' .. rel)
  assert(s.tab, s.error)
  return s
end

local cls = compare 'pkg/main/default/classes/Demo.cls'
assert(cls.mode == 'file')
assert(vim.wait(1200, function()
  return #winbars(cls.tab) == 2
end), vim.inspect(winbars(cls.tab)))
local bars = winbars(cls.tab)
assert(bars[1] == ' LOCAL · classes/Demo.cls' and bars[2] == ' ORG · test · retrieved 12:00', vim.inspect(bars))
vim.cmd 'tabclose'
assert(vim.wait(1000, function()
  return cls.closed
end))

-- LWC: the whole bundle as a directory comparison, including a file that exists only locally.
write('pkg/main/default/lwc/hello/hello.js', { 'local js' })
write('pkg/main/default/lwc/hello/hello.css', { '.only-local {}' })
local lwc = compare 'pkg/main/default/lwc/hello/hello.js'
assert(lwc.mode == 'dir', 'bundle did not open as a directory comparison')
vim.cmd 'tabclose'
assert(vim.wait(1000, function()
  return lwc.closed
end))

-- An unsaved bundle buffer keeps the single-file view, so the unsaved text is what gets compared.
api.nvim_buf_set_lines(0, 0, -1, false, { 'unsaved js' })
local dirty = compare 'pkg/main/default/lwc/hello/hello.js'
assert(dirty.mode == 'file', 'unsaved bundle must use the single-file view')
vim.cmd 'tabclose'
assert(vim.wait(1000, function()
  return dirty.closed
end))
for _, b in ipairs(api.nvim_list_bufs()) do
  if vim.startswith(api.nvim_buf_get_name(b), root) then
    vim.cmd('bwipeout! ' .. b)
  end
end
```

Run `./tests/run_all.sh` → FAIL `assertion failed!` at `cls.mode == 'file'` (`mode` is nil in the parity view).

### Task F3.2: Replace `View` and `Session:finish`

Replace `plugins/forcekit.nvim/lua/forcekit/diff/view.lua` entirely:

```lua
---Shows a diff Session in CodeDiff: org copy on the left (read-only), local on the right,
---each window labelled. LWC/Aura bundles open as a directory comparison so every file of
---the component is listed (Added/Deleted/Modified). A bundle with unsaved buffers keeps the
---single-file view: a directory comparison reads disk and would hide the unsaved text.
local metadata = require 'forcekit.metadata'
local api = vim.api

local View = {}
View.__index = View

---@param opts? {clock?: fun(): string}
function View.new(opts)
  opts = opts or {}
  return setmetatable({
    clock = opts.clock or function()
      return os.date '%H:%M'
    end,
  }, View)
end

local function load_codediff()
  local ok, lazy = pcall(require, 'lazy')
  if ok then
    lazy.load { plugins = { 'codediff.nvim' } }
  end
end

local function has_unsaved(dir)
  for _, buf in ipairs(api.nvim_list_bufs()) do
    if api.nvim_buf_is_loaded(buf) and vim.bo[buf].modified and vim.startswith(api.nvim_buf_get_name(buf), dir .. '/') then
      return true
    end
  end
  return false
end

local function winbar(text)
  local escaped = text:gsub('%%', '%%%%')
  return ' ' .. escaped
end

function View:open(session)
  local previous = api.nvim_get_current_tabpage()
  load_codediff()
  session.retrieved_at = self.clock()
  local bundle = metadata.bundle(session.relative)
  if bundle and not has_unsaved(vim.fs.dirname(session.path)) then
    session.mode = 'dir'
    local local_dir = vim.fs.dirname(vim.uv.fs_realpath(session.path))
    api.nvim_cmd({ cmd = 'CodeDiff', args = { 'dir', session:org_path(bundle), local_dir } }, {})
  else
    assert(vim.fn.filereadable(session:org_path()) == 1, 'This file is not in the org yet; save the bundle to compare it as a whole')
    session.mode = 'file'
    api.nvim_cmd({ cmd = 'CodeDiff', args = { 'file', session:org_path(), session.path } }, {})
  end
  session.tab = api.nvim_get_current_tabpage()
  assert(session.tab ~= previous, 'CodeDiff could not open a new tab')
  self:decorate(session)
  self:follow(session)
end

---Org-side buffers read-only; every file window labelled ORG or LOCAL.
function View:decorate(session)
  if not (session.tab and api.nvim_tabpage_is_valid(session.tab)) then
    return
  end
  for _, win in ipairs(api.nvim_tabpage_list_wins(session.tab)) do
    local buf = api.nvim_win_get_buf(win)
    local name = api.nvim_buf_get_name(buf)
    if vim.startswith(name, session.tmpdir .. '/') then
      session.left = buf
      vim.bo[buf].readonly = true
      vim.bo[buf].modifiable = false
      vim.bo[buf].bufhidden = 'wipe'
      vim.wo[win].winbar = winbar(('ORG · %s · retrieved %s'):format(session.org, session.retrieved_at))
    elseif vim.bo[buf].buftype == '' and name ~= '' then
      local relative = session.project:relative(name) or vim.fn.fnamemodify(name, ':~:.')
      vim.wo[win].winbar = winbar('LOCAL · ' .. relative)
    end
  end
end

---Re-label after CodeDiff renders another file; close the session with its tab.
function View:follow(session)
  local function ours(ev)
    return ev.data and ev.data.tabpage == session.tab
  end
  api.nvim_create_autocmd('User', {
    group = session.group,
    pattern = 'CodeDiffRender',
    callback = function(ev)
      if ours(ev) then
        self:decorate(session)
      end
    end,
  })
  api.nvim_create_autocmd('User', {
    group = session.group,
    pattern = 'CodeDiffClose',
    callback = function(ev)
      if ours(ev) then
        session:close()
      end
    end,
  })
  api.nvim_create_autocmd('TabClosed', {
    group = session.group,
    callback = function()
      vim.schedule(function()
        if not api.nvim_tabpage_is_valid(session.tab) then
          session:close()
        end
      end)
    end,
  })
end

return View
```

In `lua/forcekit/diff/session.lua`, replace the line
`assert(vim.fn.filereadable(self:org_path()) == 1, 'Requested file missing from org response')` with:

```lua
    local bundle = metadata.bundle(self.relative)
    local retrieved = bundle and vim.fn.isdirectory(self:org_path(bundle)) == 1 or vim.fn.filereadable(self:org_path()) == 1
    assert(retrieved, 'Requested metadata missing from org response')
```

Run the plugin suite → `FORCEKIT_TESTS_OK 8 files`; run `./tests/run_all.sh` → `GATE_EXIT=0`.

### Task F3.3: Visual check

Run the F3.1 scenario in a real WezTerm window (`nvim` + `:luafile` of a scratch copy of the test
without the `tabclose` lines), screenshot it with the `hyprland-app-screenshot` recipe and check:
both labels are readable on the transparent Tokyo Night/Noctalia background; the LWC view shows the
Explorer with `hello.js` M, `hello.css` A and `hello.js-meta.xml` D. If a label is unreadable, add
`vim.wo[win].winhighlight = 'WinBar:Title'` in `decorate` (one line) and recheck. Not before the
screenshot shows a problem.

**Residual risk:** whether CodeDiff's directory mode loads files as real buffers (so `decorate` can
recognise the org side by path) is checked only by this visual step. If the org side shows no
`ORG` label there, record it and leave dir mode unlabelled. Do not hack around CodeDiff internals.

---

## Wave F4 — Mirror: submodule, auto-update, live reload, bootstrap

### Task F4.1: `LocalMirror` failing test

Create `tests/nvim/test_mirror.lua`:

```lua
-- LocalMirror fast-forwards only a clean `main` that is strictly behind origin/main.
local Mirror = require 'custom.mirror'
local function git(dir, ...)
  local r = vim.system(vim.list_extend({ 'git', '-C', dir }, { ... }), { text = true }):wait()
  assert(r.code == 0, table.concat({ ... }, ' ') .. ': ' .. (r.stderr or ''))
  return vim.trim(r.stdout or '')
end
local function commit(dir, name)
  vim.fn.writefile({ name }, dir .. '/' .. name)
  git(dir, 'add', name)
  git(dir, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', name)
end

local base = vim.fn.tempname()
vim.fn.mkdir(base, 'p')
local origin, work, clone = base .. '/origin.git', base .. '/work', base .. '/clone'
assert(vim.system({ 'git', 'init', '-q', '--bare', '-b', 'main', origin }):wait().code == 0)
assert(vim.system({ 'git', 'init', '-q', '-b', 'main', work }):wait().code == 0)
git(work, 'remote', 'add', 'origin', origin)
commit(work, 'a')
git(work, 'push', '-q', '-u', 'origin', 'main')
assert(vim.system({ 'git', 'clone', '-q', origin, clone }):wait().code == 0)
commit(work, 'b')
git(work, 'push', '-q')

local stamp = base .. '/stamp'
local function update(opts)
  local status
  Mirror.new(clone, vim.tbl_extend('force', { stamp = stamp, interval = 0 }, opts or {})):update(function(s)
    status = s
  end)
  assert(vim.wait(10000, function()
    return status ~= nil
  end), 'mirror update timed out')
  return status
end

vim.fn.writefile({ 'local edit' }, clone .. '/a')
assert(update() == 'skipped:dirty')
git(clone, 'checkout', '--', 'a')
assert(update() == 'updated' and vim.fn.filereadable(clone .. '/b') == 1)
assert(update() == 'current')
commit(clone, 'c')
assert(update() == 'skipped:ahead')
commit(work, 'd')
git(work, 'push', '-q')
assert(update() == 'skipped:diverged')
git(clone, 'switch', '-q', '-c', 'feature')
assert(update() == 'skipped:not-on-main')
assert(update { interval = 3600 } == 'throttled', 'checked at most once per interval')
vim.fn.delete(base, 'rf')
```

Run `./tests/run_all.sh` → FAIL `module 'custom.mirror' not found`.

### Task F4.2: Implement `custom/mirror.lua`

Create `nvim/.config/nvim/lua/custom/mirror.lua`, then `stow -n -v --target=/home/user nvim`
(expect exactly one new LINK line, no CONFLICT) and `stow -v --target=/home/user nvim`:

```lua
---Keeps a plugin developed inside the dotfiles (plugins/<name>, a git submodule) current
---with GitHub without touching local work: it fast-forwards only a clean `main` that is
---strictly behind origin/main, and reloads the plugin when one of its files is saved.
local LocalMirror = {}
LocalMirror.__index = LocalMirror

---@param dir string checkout path
---@param opts? {interval?: integer, stamp?: string, system?: function, now?: function}
function LocalMirror.new(dir, opts)
  opts = opts or {}
  return setmetatable({
    dir = dir,
    interval = opts.interval or 6 * 3600,
    stamp = opts.stamp or (vim.fn.stdpath 'state' .. '/mirror-' .. vim.fs.basename(dir)),
    system = opts.system or vim.system,
    now = opts.now or os.time,
  }, LocalMirror)
end

function LocalMirror:git(args, on_done)
  self.system(vim.list_extend({ 'git', '-C', self.dir }, args), { text = true }, vim.schedule_wrap(function(r)
    on_done(r.code == 0, vim.trim(r.stdout or ''))
  end))
end

function LocalMirror:due()
  local stat = vim.uv.fs_stat(self.stamp)
  return not stat or self.now() - stat.mtime.sec >= self.interval
end

---on_done(status): 'updated' | 'current' | 'throttled' | 'skipped:<dirty|ahead|diverged|not-on-main>' | 'error:<step>'.
function LocalMirror:update(on_done)
  if not self:due() then
    return on_done 'throttled'
  end
  vim.fn.mkdir(vim.fs.dirname(self.stamp), 'p')
  vim.fn.writefile({}, self.stamp)
  self:git({ 'symbolic-ref', '--short', '-q', 'HEAD' }, function(on_branch, branch)
    if not on_branch or branch ~= 'main' then
      return on_done 'skipped:not-on-main'
    end
    self:git({ 'status', '--porcelain' }, function(listed, changes)
      if not listed then
        return on_done 'error:status'
      end
      if changes ~= '' then
        return on_done 'skipped:dirty'
      end
      self:git({ 'fetch', '--quiet', 'origin', 'main' }, function(fetched)
        if not fetched then
          return on_done 'error:fetch'
        end
        self:git({ 'rev-list', '--left-right', '--count', 'HEAD...origin/main' }, function(counted, counts)
          local ahead, behind = counts:match '^(%d+)%s+(%d+)$'
          if not counted or not ahead then
            return on_done 'error:compare'
          end
          if ahead ~= '0' then
            return on_done(behind ~= '0' and 'skipped:diverged' or 'skipped:ahead')
          end
          if behind == '0' then
            return on_done 'current'
          end
          self:git({ 'merge', '--ff-only', '--quiet', 'origin/main' }, function(merged)
            on_done(merged and 'updated' or 'error:merge')
          end)
        end)
      end)
    end)
  end)
end

---Saving any Lua file of the checkout reloads the plugin in this editor.
function LocalMirror:reload_on_write(plugin_name)
  vim.api.nvim_create_autocmd('BufWritePost', {
    group = vim.api.nvim_create_augroup('mirror-reload-' .. plugin_name, { clear = true }),
    pattern = self.dir .. '/lua/*',
    callback = function()
      vim.cmd.Lazy { args = { 'reload', plugin_name } }
    end,
  })
end

---Wire a lazy plugin that loads from the dotfiles plugins/ dir: reload on save, and
---3 s after startup fast-forward it from GitHub. Lazy's own updater owns other plugins.
function LocalMirror.attach(plugin)
  local dev_path = require('lazy.core.config').options.dev.path
  if vim.env.DOTFILES_MIRROR_UPDATE == '0' or type(dev_path) ~= 'string' or not vim.startswith(plugin.dir, dev_path) then
    return nil
  end
  local mirror = LocalMirror.new(plugin.dir)
  mirror:reload_on_write(plugin.name)
  vim.defer_fn(function()
    mirror:update(function(status)
      if status == 'updated' then
        vim.cmd.Lazy { args = { 'reload', plugin.name } }
        vim.notify(('[%s] updated from GitHub and reloaded'):format(plugin.name), vim.log.levels.INFO)
      elseif status == 'skipped:diverged' then
        vim.notify(('[%s] local main and GitHub diverged; not updating'):format(plugin.name), vim.log.levels.WARN)
      end
    end)
  end, 3000)
  return mirror
end

return LocalMirror
```

Run `./tests/run_all.sh` → the mirror test passes, `GATE_EXIT=0`.

### Task F4.3: Attach the mirror in the spec

In `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua` change `config = function()` to
`config = function(plugin)` and add as its last line:

```lua
      require('custom.mirror').attach(plugin)
```

Gate again → `GATE_EXIT=0` (the gate sets `DOTFILES_MIRROR_UPDATE=0`, so tests never fetch).

### Task F4.4: Submodule declaration + bootstrap (TDD)

1. Failing test — add to `tests/test_bootstrap.fish`:

```fish
function test_stow_prepares_plugin_mirrors
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'plugins/forcekit.nvim' $out
end
```

Run `fish tests/run.fish` → `FAIL test_stow_prepares_plugin_mirrors`.

2. Create `.gitmodules` at the dotfiles root:

```ini
[submodule "plugins/forcekit.nvim"]
	path = plugins/forcekit.nvim
	url = https://github.com/rafaelsm993/forcekit.nvim.git
	branch = main
```

3. In `scripts/bootstrap/phases/dotfiles.fish`, add before `function phase_stow`:

```fish
# Plugins developed in this repo are git submodules under plugins/. A fresh clone
# gets them checked out on main, so Neovim's mirror updater can fast-forward them;
# an existing checkout (maybe on a feature branch) is never moved.
function sync_plugin_mirrors
    test -f $REPO_ROOT/.gitmodules; or return 0
    for path in (git -C $REPO_ROOT config --file .gitmodules --get-regexp '^submodule\..*\.path$' | string split -f2 ' ')
        set -l dir $REPO_ROOT/$path
        if test -e $dir/.git
            log_skip "$path already checked out"
            continue
        end
        run git -C $REPO_ROOT submodule update --init -- $path; or return 1
        run git -C $dir switch main
    end
end
```

and call `sync_plugin_mirrors` in `phase_stow` right before its final
`test $PROFILE = wsl; and log_skip …` line.

4. `fish -n scripts/bootstrap/phases/dotfiles.fish && fish_indent --check scripts/bootstrap/phases/dotfiles.fish`,
   then `fish tests/run.fish` → `# pass 35, fail 0`.

### Task F4.5: Docs

- `README.md` Neovim section: "Salesforce (`<leader>F…`) lives in `plugins/forcekit.nvim`, its own
  repo (git submodule). Edit it there: saving reloads it; new editors use it at once. Neovim
  fast-forwards it from GitHub (clean `main` only, ≤ every 6 h). Commit and push inside
  `plugins/forcekit.nvim`, then commit the new pointer in the dotfiles."
- `docs/FRESH-INSTALL-DESKTOP.md`: a fresh clone needs `git clone --recurse-submodules`, or the stow
  phase runs `git submodule update --init`.
- After execution, update skill `linux-dotfiles-config` `references/neovim.md` ("Salesforce
  org-vs-local diff") with the new module paths and the mirror rules.

### Task F4.6: Publish + record the pointer (user-run, after all gates are green)

One command per step, run from `/mnt/FILES/Projects/dotfiles`:

1. `git -C plugins/forcekit.nvim add -A && git -C plugins/forcekit.nvim commit -m "feat: forcekit.nvim — Salesforce CLI workflow extracted from dotfiles"`
   (skip if already committed in F1.11). This creates the plugin history.
2. `gh repo create rafaelsm993/forcekit.nvim --public --source plugins/forcekit.nvim --remote origin --push`
   creates the GitHub repo and pushes `main` (A3).
3. `git -C plugins/forcekit.nvim branch --set-upstream-to=origin/main main` makes the mirror
   updater compare with GitHub.
4. `git add .gitmodules plugins/forcekit.nvim nvim/.config/nvim tests scripts/bootstrap/phases/dotfiles.fish README.md docs/FRESH-INSTALL-DESKTOP.md && git commit -m "feat(nvim): forcekit.nvim submodule replaces custom.salesforce"`
   records the submodule pointer and the dotfiles side. `git add plugins/forcekit.nvim` adds a
   gitlink because the directory is a repo with a commit.

---

## Tests / validation summary

- **Per wave gate:** `./tests/run_all.sh; echo GATE_EXIT=$?` → `GATE_EXIT=0`.
- **Expected counts after all waves** (computed from this plan's tests, not run here):
  - Fish: `# pass 35, fail 0`.
  - Python: `Ran 152 tests … OK (skipped=2)` (149 + 3 Hermes tests).
  - `FORCEKIT_TESTS_OK 8 files`.
  - `DOTFILES_NVIM_TESTS_OK` (`test_forcekit.lua` and `test_mirror.lua` replace `test_salesforce_diff.lua`).
- **Keymap contract:** `tests/nvim/run.lua` asserts every key in `keymaps-baseline.json`, including
  the 12 `<leader>F` keys. It is not re-captured: an unchanged baseline is the proof.
- **Evidence kinds, reported separately at handoff:** fake-CLI tests; headless CodeDiff; the
  screenshot (F3.3); the real-org `<leader>F=` (user, F2.4); the real Hermes window (H5).

## Risks, tradeoffs, open questions

- **Hermes internals.** The fix depends on `hermes_cli.main` resolving the profile at import (`main.py:512`)
  and importing `cli` lazily (`main.py:1546`). A Hermes update can change that. The H2 test pins the
  ordering contract with stubs; `sync_on_start` limits the damage if it regresses.
- **Default-profile CLI settings disappear.** After H3, values that leaked from `~/.hermes/config.yaml`
  into classic sessions are replaced by trismegistus' own. Expected and correct; mention it at handoff.
- **`fuser -k 1717/tcp`** still kills any process on that port during `<leader>Fl` (unchanged
  behaviour). Is that acceptable, or should it only warn? Kept as-is by default.
- **Global `gd`.** It still overrides `gd` in every buffer, not just Apex (unchanged contract).
  Scoping it to `apex` would be a behaviour change. Ask before doing it.
- **Submodule friction.** Plugin commits need two steps (push the plugin, then commit the pointer).
  The updater leaves the dotfiles showing `M plugins/forcekit.nvim` after a fast-forward until you
  commit the pointer. That is intended: the dotfiles record a known-good version.
- **Private vs public (A3).** A private repo would need `gh auth setup-git` before lazy's GitHub
  fallback or `submodule update` works on a new machine.
- **Bundle directory view (A7).** A file deleted locally but present in the org shows as `D`. The
  unsaved-buffer fallback compares only the current file.
- **Not checked:** GitHub availability of `forcekit.nvim`; CodeDiff dir-mode buffer naming (F3.3);
  real-org behaviour of every action (only `<leader>F=` has a scheduled acceptance step).
