# sf-neovim-dx: publish, mirror and OOP refactor — Implementation Plan

> **Execution rules.** Plugin work happens in `/mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx` (its own git repo);
> dotfiles work in `/mnt/FILES/Projects/dotfiles` (dirty worktree: never `git checkout`/`git stash`/`git add -A` there).
> **The agent never commits, pushes or creates repos.** Every "Checkpoint (user)" block is a command list the user runs
> himself, and only after the gate printed in that block is green. Keymaps and their descriptions must not change
> (contract: dotfiles `tests/fixtures/keymaps-baseline.json`). `gd` stays unmapped. Format Lua with
> `~/.local/share/nvim/mason/bin/stylua --config-path nvim/.config/nvim/.stylua.toml <files>`.

**Goal:** Publish the existing plugin to `rafaelsm993/sf-neovim-dx`, register it as the dotfiles submodule mirror, then
restructure the plugin into small single-purpose classes without changing any user-visible behaviour.

**Architecture:** One composition root (`app.lua`) builds shared services (`Cli`, `Orgs`, `Lifecycle`, runners) and
injects them into one command class per feature area (`commands/*.lua`); `keymaps.lua` only maps keys to
`commands[group]:method(project)`. The diff feature uses the strategy pattern: `Session` owns the scratch project and the
retrieve, while `FileComparison` / `ManifestComparison` own *what* is compared, removing every `if mode == 'manifest'`
branch. The self-updater is a dotfiles concern and moves out of the public plugin into the dotfiles, talking to the
plugin only through the public `require('sf_neovim_dx').when_idle(fn)`.

**Stack:** Neovim 0.13 (plugin requires 0.11+), Lua/LuaJIT, `sf` CLI 2.161, Node (manifest resolver), Python 3
(mirror updater), lazy.nvim, codediff.nvim, git submodules.

---

## Current context (read-only inspection, 2026-12-18 12:50)

- `git ls-remote https://github.com/rafaelsm993/sf-neovim-dx.git` → exit 0, **no refs**: the public repo exists but is
  empty. Local `plugins/sf-neovim-dx`: `git init` done, **0 commits, no remote**, everything untracked.
- Dotfiles: `.gitmodules` (untracked) already holds `[submodule "plugins/sf-neovim-dx"] path/url/branch=main`;
  `git ls-files -s plugins/sf-neovim-dx` prints nothing (no gitlink yet). `gh auth status` → not logged in.
- Plugin size today: 15 Lua files, 1,068 Lua lines, 14 lines over 120 columns. Largest: `actions.lua` 109 lines,
  `diff/session.lua` 103, `diff/view.lua` 95, `mirror.lua` 90, `orgs.lua` 89.
- Plugin test runner: `tests/run.lua` dofiles every `tests/test_*.lua`; today 11 files →
  `SF_NEOVIM_DX_TESTS_OK 11 files`. Plus `tests/test_mirror.py`. Dotfiles gate `./tests/run_all.sh` runs the plugin
  suite (line 28), `test_mirror.py` (line 30), `tests/nvim/test_sf_neovim_dx.lua` (CodeDiff integration) and
  `tests/nvim/reload_sf_neovim_dx.lua` (hot reload, lines 33–37). Last full gate: green, Python `Ran 171 tests`.

### Problems this plan fixes (file:line, measured)

| # | Problem | Where |
|---|---------|-------|
| P1 | Dotfiles-only self-updater ships in the public plugin: hard-coded origin URL, `DOTFILES_MIRROR_*` env vars, `vim.g.sf_neovim_dx_update_scheduled`, a `check_upstream` field patched onto the module from outside | `mirror.lua:5,59-64,75`, `scripts/update-mirror.py`, dotfiles `salesforce_sf.lua:49` |
| P2 | `'[SF] '` prefix + `vim.notify` level repeated in 7 places | `actions.lua:10-11,33,75`, `transfer.lua:21`, `apex.lua:28`, `session.lua:43`, `ui/terminal.lua:28`, `ui/output.lua:27` |
| P3 | "resolve target org, append `--target-org`" duplicated | `transfer.lua:13-16`, `apex.lua:20-23` |
| P4 | "No file open" guard duplicated | `transfer.lua:21`, `apex.lua:28` |
| P5 | Safe JSON-file read duplicated | `project.lua:24-25`, `orgs.lua:77-81` |
| P6 | `packageDirectories` → real roots duplicated (and only one copy checks `type(pkg.path)`) | `project.lua:45-47`, `diff/manifest.lua:35-38` |
| P7 | Diff mode branching spread over two classes; `manifest.lua` writes `session.manifest_path/local_dir/remote_dir/job` into another object | `session.lua:69-77,90-97`, `view.lua:32-36,49-62`, `manifest.lua:13,47,64-65` |
| P8 | Runners have different signatures, so `Lifecycle:adapter` needs a positional callback index (3 vs 4) | `init.lua:55-56`, `lifecycle.lua:38-56`, `ui/output.lua:5` vs `ui/terminal.lua:5` |
| P9 | `actions.lua` mixes org selection, login + port probing (in `init.lua:44-53`), transfer, Apex, ctags and diff orchestration | `actions.lua`, `init.lua` |
| P10 | Org rows are raw tables with static helpers `Orgs.label/name/is_sandbox(org, sfdx_dir)` | `orgs.lua:41-87` |
| P11 | Plugin root found with 4 nested `vim.fs.dirname` calls | `diff/manifest.lua:3-4` |

## Design rules for the implementer

1. **A class per responsibility, a file per class.** Use `core/class.lua` (`local Foo = Class()`, `function Foo:init()`,
   `Foo.new(...)`). Dependencies come in through `init` (constructor injection); no module reaches into another
   object's fields.
2. **Not everything is a class.** Stateless lookups stay plain function modules: `sf/metadata.lua`, `core/json.lua`,
   `core/notify.lua`, `core/editor.lua`.
3. **Split by consumer count or by weight, not by line count** (user preference). Deliberately *not* split: the OAuth
   port probe (1 consumer, stays local in `commands/org.lua`), snapshot helpers (1 consumer, local in
   `diff/manifest_comparison.lua`), window decoration (stays in `diff/view.lua`). Split because heavy or shared: the Node
   resolver (external process boundary), scratch project (used by session, both comparisons and the view).
4. Every public method gets a one-line `---` doc comment saying what it does or returns.

## Target layout (end of Wave 5)

```text
lua/sf_neovim_dx/
  init.lua                     public API: setup(opts), when_idle(fn)
  app.lua                      composition root: builds services and commands once
  keymaps.lua                  <leader>F keys (contract) + :SFDiffCancel
  core/class.lua               class helper
  core/lifecycle.lua           active-work counter, when_idle, track(runner)
  core/notify.lua              '[SF] ' info/warn/error
  core/json.lua                read_file(path), value(v)
  core/editor.lua              current_file(), selection(buf)
  sf/cli.lua                   `sf ... --json` process boundary
  sf/project.lua               sfdx project paths, package_roots()
  sf/metadata.lua              source path -> Type:Name
  sf/org.lua                   Org value object (label, name, from_list)
  sf/orgs.lua                  org service (target, with_target, set_target, check, list, is_sandbox)
  runners/terminal.lua         floating terminal runner
  runners/output.lua           output split runner
  commands/org.lua             select, login
  commands/transfer.lua        deploy / retrieve: file, project, preview
  commands/apex.lua            anonymous Apex: file, selection
  commands/tags.lua            ctags
  commands/diff.lua            open / cancel comparisons
  diff/session.lua             one comparison: scratch + retrieve + view
  diff/scratch.lua             private scratch sfdx project
  diff/file_comparison.lua     strategy: one source file
  diff/manifest_comparison.lua strategy: everything a package.xml selects
  diff/manifest_resolver.lua   Node + SDR registry resolver process
  diff/view.lua                CodeDiff tab, labels, read-only org side
```

Removed from the plugin: `actions.lua`, `transfer.lua`, `apex.lua`, `orgs.lua`, `project.lua`, `metadata.lua`,
`cli.lua`, `lifecycle.lua`, `mirror.lua`, `ui/`, `diff/manifest.lua`, `scripts/update-mirror.py`,
`tests/test_mirror.py`. Added to the dotfiles: `nvim/.config/nvim/lua/custom/plugin_mirror.lua`,
`scripts/update-plugin-mirror.py`, `tests/python/test_plugin_mirror.py`.

## Commands used by every task

- **P (plugin suite):**
  `cd /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx && nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua'`
  GREEN = last line `SF_NEOVIM_DX_TESTS_OK <n> files`, exit 0. RED = a line `test_<name>.lua: <error>` on stderr, exit 1,
  no OK line.
- **G (full dotfiles gate):** `cd /mnt/FILES/Projects/dotfiles && ./tests/run_all.sh > "$TMPDIR/sfdx-gate.log" 2>&1; echo GATE_EXIT=$?`
  GREEN = `GATE_EXIT=0`.
- **F (format):** `cd /mnt/FILES/Projects/dotfiles && ~/.local/share/nvim/mason/bin/stylua --config-path nvim/.config/nvim/.stylua.toml plugins/sf-neovim-dx/lua plugins/sf-neovim-dx/tests nvim/.config/nvim/lua/custom tests/nvim`
  then the same with `--check` → no output, exit 0.

Before starting Wave 1, run **P** and **G** once and record the baseline: `SF_NEOVIM_DX_TESTS_OK 11 files`, `GATE_EXIT=0`.

> While executing, Neovim windows the user has open will hot-reload intermediate plugin states (the mirror watcher).
> Ask the user to close Neovim sessions that use Salesforce, or start them with `DOTFILES_MIRROR_UPDATE=0 nvim`, until
> Wave 5 is green.

---

## Wave 0 — Publish the current plugin and register the submodule (user steps)

Publishing first (instead of after the refactor) makes the mirror real now and makes each refactor wave a reviewable
GitHub diff. All commands run from `/mnt/FILES/Projects/dotfiles`, one per step.

1. Log in (once): `gh auth login`
2. Let git use that login for HTTPS pushes: `gh auth setup-git`
3. Stage the plugin: `git -C plugins/sf-neovim-dx add -A`
4. First commit: `git -C plugins/sf-neovim-dx commit -m "Initial release"`
5. Add the remote: `git -C plugins/sf-neovim-dx remote add origin https://github.com/rafaelsm993/sf-neovim-dx.git`
6. Push: `git -C plugins/sf-neovim-dx push -u origin main`
7. Register the existing checkout as the submodule: `git submodule add -b main https://github.com/rafaelsm993/sf-neovim-dx.git plugins/sf-neovim-dx`
   Expected: `Adding existing repo at 'plugins/sf-neovim-dx' to the index`.
8. Commit only those two paths: `git commit -m "Add sf-neovim-dx submodule" -- .gitmodules plugins/sf-neovim-dx`

**Agent verification (read-only) after the user reports done:**

- `git ls-remote https://github.com/rafaelsm993/sf-neovim-dx.git` → one line ending `refs/heads/main` (plus `HEAD`).
- `git -C /mnt/FILES/Projects/dotfiles ls-files -s plugins/sf-neovim-dx` → `160000 <sha> 0	plugins/sf-neovim-dx`.
- `fish /mnt/FILES/Projects/dotfiles/bootstrap.fish --dry-run --profile desktop --only stow 2>&1 | grep -A1 'Plugin mirror'`
  → `plugins/sf-neovim-dx already available; leaving its checkout untouched` (no "no published gitlink yet" warning).
- `python3 plugins/sf-neovim-dx/scripts/update-mirror.py plugins/sf-neovim-dx https://github.com/rafaelsm993/sf-neovim-dx.git 0`
  → `current`.

Stop if any check differs; do not start Wave 1 on an unpublished plugin.

---

## Wave 1 — Move the self-updater into the dotfiles (fixes P1)

### Task 1.1: Public `when_idle` seam — RED

**File:** modify `plugins/sf-neovim-dx/tests/test_setup.lua` — append at the end:

```lua
local ran = false
sf_neovim_dx.when_idle(function() ran = true end)
assert(vim.wait(500, function() return ran end), 'when_idle runs at once when nothing is active')
```

Run **P** → RED: `test_setup.lua: ...attempt to call field 'when_idle' (a nil value)`.

### Task 1.2: Public `when_idle` seam — GREEN

**File:** modify `plugins/sf-neovim-dx/lua/sf_neovim_dx/init.lua` — insert above the final `return M`:

```lua
---Run `fn` once no Salesforce command or comparison is active.
---Editor setups use it to reload the plugin without tearing down running work.
function M.when_idle(fn) assert(M.lifecycle, 'sf_neovim_dx.setup() has not run'):reload_when_idle(fn) end
```

Run **P** → `SF_NEOVIM_DX_TESTS_OK 11 files`.

### Task 1.3: Updater test in the dotfiles — RED

**File:** create `tests/python/test_plugin_mirror.py`:

```python
"""scripts/update-plugin-mirror.py fast-forwards only a clean main from its trusted origin."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/update-plugin-mirror.py'


def git(cwd, *args):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def commit(repo, name):
    (repo / name).write_text(name)
    git(repo, 'add', name)
    git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=f@example.test', 'commit', '-qm', name)


class PluginMirrorTest(unittest.TestCase):
    def test_dirty_behind_ahead_diverged_and_untrusted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            origin, editor, local = (root / name for name in ('remote', 'editor', 'local'))
            git(root, 'init', '-q', '--bare', '-b', 'main', str(origin))
            git(root, 'clone', '-q', str(origin), str(editor))
            commit(editor, 'first')
            git(editor, 'push', '-q', 'origin', 'main')
            git(root, 'clone', '-q', str(origin), str(local))
            commit(editor, 'second')
            git(editor, 'push', '-q')

            def update(interval=0, trusted=str(origin)):
                return subprocess.check_output(
                    [sys.executable, str(SCRIPT), str(local), trusted, str(interval)], text=True).strip()

            self.assertEqual(update(trusted='https://example.test/other.git'), 'no-trusted-origin')
            (local / 'new-file').write_text('keep')
            self.assertEqual(update(), 'dirty')
            (local / 'new-file').unlink()
            self.assertEqual(update(), 'updated')
            self.assertEqual((local / 'second').read_text(), 'second')
            self.assertEqual(update(21600), 'throttled')
            self.assertEqual(update(), 'current')
            commit(local, 'local-commit')
            self.assertEqual(update(), 'ahead')
            commit(editor, 'remote-commit')
            git(editor, 'push', '-q')
            self.assertEqual(update(), 'diverged')
            self.assertEqual((local / 'local-commit').read_text(), 'local-commit')


if __name__ == '__main__':
    unittest.main()
```

Run `cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -m unittest tests.python.test_plugin_mirror -v`
→ RED: `CalledProcessError ... returned non-zero exit status 2` (script missing).

### Task 1.4: Updater script in the dotfiles — GREEN

**File:** create `scripts/update-plugin-mirror.py` (same logic as the plugin's `scripts/update-mirror.py`; only the lock
and stamp names become plugin-neutral):

```python
"""Fast-forward a clean editor plugin checkout from its explicitly trusted origin.

usage: update-plugin-mirror.py <checkout> <trusted origin url> <min seconds between fetches>
prints one status: updated | current | ahead | diverged | dirty | not-main | unborn |
                   throttled | busy | no-trusted-origin | changed-during-fetch | verification-failed
"""
import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path


def update(repo, trusted, interval):
    def git(*args, check=True):
        return subprocess.run(
            ['git', '-C', repo, '-c', 'core.hooksPath=/dev/null', *args],
            check=check, capture_output=True, text=True, timeout=30,
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GIT_OPTIONAL_LOCKS': '0'},
        )

    origin = git('remote', 'get-url', 'origin', check=False)
    if origin.returncode or origin.stdout.strip() != trusted:
        return 'no-trusted-origin'
    git_dir = Path(git('rev-parse', '--absolute-git-dir').stdout.strip())
    with (git_dir / 'plugin-mirror-update.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 'busy'
        stamp = git_dir / 'plugin-mirror-last-fetch'

        def ineligible():
            if git('symbolic-ref', '--short', '-q', 'HEAD', check=False).stdout.strip() != 'main':
                return 'not-main'
            if git('status', '--porcelain', '--untracked-files=all').stdout:
                return 'dirty'
            if git('rev-parse', '--verify', 'HEAD', check=False).returncode != 0:
                return 'unborn'
            return None

        status = ineligible()
        if status:
            return status
        if stamp.exists() and time.time() - stamp.stat().st_mtime < interval:
            return 'throttled'
        stamp.touch()
        starting = git('rev-parse', 'HEAD').stdout.strip()
        git('fetch', '--quiet', '--no-tags', 'origin', '+refs/heads/main:refs/remotes/origin/main')
        target = git('rev-parse', 'refs/remotes/origin/main').stdout.strip()
        status = ineligible()
        if status or starting != git('rev-parse', 'HEAD').stdout.strip():
            return status or 'changed-during-fetch'
        ahead, behind = map(int, git('rev-list', '--left-right', '--count', f'{starting}...{target}').stdout.split())
        if ahead:
            return 'diverged' if behind else 'ahead'
        if not behind:
            return 'current'
        git('merge', '--ff-only', '--no-overwrite-ignore', '--quiet', target)
        return 'updated' if git('rev-parse', 'HEAD').stdout.strip() == target else 'verification-failed'


if __name__ == '__main__':
    try:
        print(update(sys.argv[1], sys.argv[2], int(sys.argv[3])))
    except (OSError, subprocess.SubprocessError) as exc:
        print(getattr(exc, 'stderr', None) or str(exc), file=sys.stderr)
        sys.exit(1)
```

Run the Task 1.3 command → `Ran 1 test ... OK`.

### Task 1.5: Generic mirror watcher in the dotfiles

**File:** create `nvim/.config/nvim/lua/custom/plugin_mirror.lua` (it lives outside `custom/plugins/`, so lazy.nvim does
not import it as a spec):

```lua
---Keeps a plugin that lazy.nvim loads from a local working tree (`dir =`) current:
---  * a changed Lua file (saved here or edited elsewhere) reloads the plugin;
---  * once per `interval` seconds a clean `main` fast-forwards from its trusted origin, then reloads.
---Both wait for the plugin's `when_idle`, so a running command or an open diff is never torn down.
local M = {}
local api, uv = vim.api, vim.uv

local fetch_scheduled = {} -- dir -> true once this Neovim scheduled its upstream check
local current_request = {} -- dir -> request() of the live attachment (re-attached after every reload)

---{path = {mtime, size, inode}} of every Lua file below `dir`/lua.
local function lua_files(dir)
  local snapshot = {}
  for _, path in ipairs(vim.fn.glob(dir .. '/lua/**/*.lua', false, true)) do
    local stat = uv.fs_stat(path)
    if stat then snapshot[path] = { stat.mtime.sec, stat.mtime.nsec, stat.size, stat.ino } end
  end
  return snapshot
end

---true, or false and the first syntax error (a broken save must not replace a working plugin).
local function compiles(dir)
  for path in pairs(lua_files(dir)) do
    local chunk, err = loadfile(path)
    if not chunk then return false, err end
  end
  return true
end

local function warn(opts, message) vim.notify(('[%s] %s'):format(opts.name, message), vim.log.levels.WARN) end

---Run the updater once; call `request` when it fast-forwarded.
function M.check_upstream(opts, request)
  vim.system(
    { 'python3', opts.updater, opts.dir, opts.origin, tostring(opts.interval or 21600) },
    { text = true },
    vim.schedule_wrap(function(result)
      local status = vim.trim(result.stdout or '')
      if status == 'updated' then
        request()
      elseif status == 'diverged' then
        warn(opts, 'checkout diverged from origin/main; not updating.')
      elseif result.code ~= 0 then
        warn(opts, 'update failed: ' .. vim.trim(result.stderr or ''))
      end
    end)
  )
end

---@param opts {name: string, dir: string, origin: string, updater?: string, interval?: integer, when_idle: fun(fn: function), reload: function}
function M.attach(opts)
  local dir = assert(uv.fs_realpath(opts.dir))
  opts = vim.tbl_extend('force', opts, { dir = dir })
  local group = api.nvim_create_augroup('PluginMirror_' .. opts.name, { clear = true })
  local timer = assert(uv.new_timer())
  local stopped, previous = false, lua_files(dir)

  local function stop()
    if stopped then return end
    stopped = true
    timer:stop()
    timer:close()
    api.nvim_del_augroup_by_id(group)
  end

  local function request()
    opts.when_idle(function()
      if stopped then return end
      local ok, err = compiles(dir)
      if not ok then return warn(opts, 'reload skipped: ' .. err) end
      stop()
      opts.reload()
    end)
  end
  current_request[dir] = request

  local function check()
    if stopped then return end
    local now = lua_files(dir)
    if not vim.deep_equal(previous, now) then
      previous = now
      request()
    end
  end

  timer:start(900, 900, vim.schedule_wrap(check))
  timer:unref()
  api.nvim_create_autocmd('BufWritePost', {
    group = group,
    callback = function(ev)
      local path = uv.fs_realpath(ev.file)
      if path and vim.startswith(path, dir .. '/lua/') then check() end
    end,
  })
  api.nvim_create_autocmd('VimLeavePre', { group = group, once = true, callback = stop })

  if opts.updater and uv.fs_stat(opts.updater) and not fetch_scheduled[dir] and vim.fn.executable 'python3' == 1 then
    fetch_scheduled[dir] = true
    vim.defer_fn(function()
      M.check_upstream(opts, function() current_request[dir]() end)
    end, 3000)
  end
end

return M
```

### Task 1.6: Point the lazy spec at the new watcher

**File:** replace the whole `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua` with:

```lua
local config = vim.uv.fs_realpath(vim.fn.stdpath 'config' .. '/init.lua')
local root = config and vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(config))))
local mirrors = vim.env.DOTFILES_PLUGINS or (root and root .. '/plugins')
local mirror = mirrors and mirrors .. '/sf-neovim-dx'
if not mirror or not vim.uv.fs_stat(mirror .. '/lua/sf_neovim_dx/init.lua') then
  return {} -- bootstrap initializes the published submodule; never fetch code from Neovim startup here
end
local updater = vim.fs.dirname(mirrors) .. '/scripts/update-plugin-mirror.py'

local configured = false

---@module 'lazy'
---@type LazySpec
return {
  {
    -- which-key: register the <leader>F group label only (descriptions come from sf_neovim_dx's keymaps)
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
    -- Load the working tree directly, without a second lazy.nvim checkout.
    dir = mirror,
    name = 'sf-neovim-dx',
    main = 'sf_neovim_dx',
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
        configured = true
        local sf = require 'sf_neovim_dx'
        sf.setup()
        if vim.env.DOTFILES_MIRROR_UPDATE == '0' then return end
        require('custom.plugin_mirror').attach {
          name = 'sf-neovim-dx',
          dir = mirror,
          origin = 'https://github.com/rafaelsm993/sf-neovim-dx.git',
          updater = vim.env.DOTFILES_MIRROR_FETCH ~= '0' and updater or nil,
          when_idle = sf.when_idle,
          reload = function() vim.cmd 'Lazy reload sf-neovim-dx' end,
        }
      end
      if configured or vim.v.vim_did_enter == 1 then
        setup() -- :Lazy reload
      else
        vim.api.nvim_create_autocmd('User', { pattern = 'LazyDone', once = true, callback = setup })
      end
    end,
  },
}
```

### Task 1.7: Remove the updater from the plugin and the gate

1. `git -C /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/mirror.lua scripts/update-mirror.py tests/test_mirror.py`
2. In `tests/run_all.sh` delete line 30 exactly: `/usr/bin/python3 plugins/sf-neovim-dx/tests/test_mirror.py`
3. In `plugins/sf-neovim-dx/README.md` delete exactly the text `` and `python3 tests/test_mirror.py` `` from the
   last paragraph (it then reads: Run `nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua'` from
   this directory.).
4. Check nothing still references the old names:
   `grep -rn "sf_neovim_dx.mirror\|update-mirror.py\|test_mirror.py\|check_upstream\|sf_neovim_dx_update_scheduled" /mnt/FILES/Projects/dotfiles --include=*.lua --include=*.py --include=*.sh --include=*.md --include=*.fish -l | grep -v '.hermes/plans'`
   → only `nvim/.config/nvim/lua/custom/plugin_mirror.lua` (its own `M.check_upstream`).

Run **P** → `SF_NEOVIM_DX_TESTS_OK 11 files`. Run **F**. Run **G** → `GATE_EXIT=0`; in the log,
`grep -c SF_NEOVIM_DX_RELOAD_OK "$TMPDIR/sfdx-gate.log"` → `1` (hot reload still works through `when_idle`), and the
Python line reads `Ran 172 tests` (171 + the moved mirror test). Stop if either differs.

**Checkpoint (user):**
- `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Move the self-updater out of the plugin; add when_idle()"`
- (dotfiles commit happens once, in Wave 6.)

---

## Wave 2 — Core building blocks (fixes P2, P4, P5)

### Task 2.1: Class helper

1. RED — create `plugins/sf-neovim-dx/tests/test_class.lua`:

```lua
local Class = require 'sf_neovim_dx.core.class'

local Counter = Class()
function Counter:init(start) self.value = start end
function Counter:bump()
  self.value = self.value + 1
  return self
end

local a, b = Counter.new(1), Counter.new(10)
assert(a:bump().value == 2 and b.value == 10, 'instances keep their own state')
assert(getmetatable(a) == Counter, 'instances use the class as metatable')
local Plain = Class()
assert(next(Plain.new()) == nil, 'init is optional')
```

   Run **P** → RED `test_class.lua: ...module 'sf_neovim_dx.core.class' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/core/class.lua`:

```lua
---Tiny class helper shared by every stateful module:
---  local Foo = Class()
---  function Foo:init(a, b) self.a = a end
---  local foo = Foo.new(1, 2)
---@return table class with `new(...)`; define `:init(...)` to set the instance up
return function()
  local class = {}
  class.__index = class
  function class.new(...)
    local self = setmetatable({}, class)
    if self.init then self:init(...) end
    return self
  end
  return class
end
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 12 files`.

### Task 2.2: Notifications in one place

1. RED — create `plugins/sf-neovim-dx/tests/test_notify.lua`:

```lua
local notify = require 'sf_neovim_dx.core.notify'
local seen = {}
local original = vim.notify
vim.notify = function(msg, level) seen[#seen + 1] = { msg, level } end
notify.info 'done'
notify.warn 'careful'
notify.error 'broken'
vim.notify = original
assert(
  vim.deep_equal(seen, {
    { '[SF] done', vim.log.levels.INFO },
    { '[SF] careful', vim.log.levels.WARN },
    { '[SF] broken', vim.log.levels.ERROR },
  }),
  vim.inspect(seen)
)
```

   Run **P** → RED `module 'sf_neovim_dx.core.notify' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/core/notify.lua`:

```lua
---Every user-facing message, prefixed once. Looks up vim.notify at call time so tests and
---notification plugins that replace it later still receive the messages.
local M = {}

local PREFIX = '[SF] '

local function sender(level)
  return function(message) vim.notify(PREFIX .. message, level) end
end

M.info = sender(vim.log.levels.INFO)
M.warn = sender(vim.log.levels.WARN)
M.error = sender(vim.log.levels.ERROR)

return M
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 13 files`.

### Task 2.3: JSON helpers

1. RED — create `plugins/sf-neovim-dx/tests/test_json.lua`:

```lua
local json = require 'sf_neovim_dx.core.json'
local dir = vim.fn.tempname()
vim.fn.mkdir(dir, 'p')
vim.fn.writefile({ '{"a":1}' }, dir .. '/ok.json')
vim.fn.writefile({ 'not json' }, dir .. '/bad.json')
assert(json.read_file(dir .. '/ok.json').a == 1)
assert(json.read_file(dir .. '/bad.json') == nil, 'invalid JSON reads as nil')
assert(json.read_file(dir .. '/missing.json') == nil, 'a missing file reads as nil')
assert(json.value(vim.NIL) == nil and json.value 'x' == 'x' and json.value(false) == false)
vim.fn.delete(dir, 'rf')
```

   Run **P** → RED `module 'sf_neovim_dx.core.json' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/core/json.lua`:

```lua
---JSON helpers for CLI output and for files the CLI and the project keep on disk.
local M = {}

---Decoded JSON at `path`, or nil when the file is missing or is not valid JSON.
function M.read_file(path)
  if not vim.uv.fs_stat(path) then return nil end
  local ok, data = pcall(vim.json.decode, table.concat(vim.fn.readfile(path), '\n'))
  return ok and type(data) == 'table' and data or nil
end

---`value` with JSON null (vim.NIL) turned into nil.
function M.value(value)
  if value == vim.NIL then return nil end
  return value
end

return M
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 14 files`.

### Task 2.4: Editor state

1. RED — create `plugins/sf-neovim-dx/tests/test_editor.lua`:

```lua
local editor = require 'sf_neovim_dx.core.editor'

local notices = {}
local original = vim.notify
vim.notify = function(msg) notices[#notices + 1] = msg end
vim.cmd.enew()
assert(editor.current_file() == nil and notices[1] == '[SF] No file open', vim.inspect(notices))
vim.notify = original

local path = vim.fn.tempname() .. '.apex'
vim.fn.writefile({ 'alpha beta', 'gamma delta' }, path)
vim.cmd.edit(vim.fn.fnameescape(path))
assert(editor.current_file() == path)
vim.api.nvim_feedkeys(vim.keycode 'gg0wvj0e<Esc>', 'x', false)
assert(vim.deep_equal(editor.selection(0), { 'beta', 'gamma' }), vim.inspect(editor.selection(0)))
vim.api.nvim_feedkeys(vim.keycode 'ggVj<Esc>', 'x', false)
assert(vim.deep_equal(editor.selection(0), { 'alpha beta', 'gamma delta' }), 'linewise keeps whole lines')
vim.cmd 'bwipeout!'
os.remove(path)
```

   Run **P** → RED `module 'sf_neovim_dx.core.editor' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/core/editor.lua` (the selection code moves verbatim from
   `apex.lua:5-17`; `apex.lua` keeps its copy until Wave 5 deletes it):

```lua
---What the user is looking at: the current file and the last visual selection.
local notify = require 'sf_neovim_dx.core.notify'

local M = {}

---Path of the current buffer, or nil (after a warning) for an unnamed buffer.
function M.current_file()
  local path = vim.api.nvim_buf_get_name(0)
  if path ~= '' then return path end
  notify.warn 'No file open'
end

---Lines of the last visual selection in `buf`; charwise selections are cut to their columns.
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

return M
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 15 files`. Run **F**, then **G** → `GATE_EXIT=0`.

**Checkpoint (user):** `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Add core class, notify, json and editor modules"`

---

## Wave 3 — Salesforce domain under `sf/` (fixes P5, P6, P10)

### Task 3.1: Move `Cli`

1. Update requirers first (RED): in each file replace `require 'sf_neovim_dx.cli'` / `require('sf_neovim_dx.cli')` with
   the `sf_neovim_dx.sf.cli` path:
   - `plugins/sf-neovim-dx/tests/test_cli.lua:1`, `tests/test_session.lua:2`, `tests/test_manifest.lua:3`
   - `plugins/sf-neovim-dx/lua/sf_neovim_dx/init.lua:40`
   - dotfiles `tests/nvim/test_sf_neovim_dx.lua:9`

   Run **P** → RED `test_cli.lua: ...module 'sf_neovim_dx.sf.cli' not found`.
2. GREEN — `git -C plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/cli.lua` and create
   `plugins/sf-neovim-dx/lua/sf_neovim_dx/sf/cli.lua`:

```lua
---Salesforce CLI process boundary. Commands are argv lists; nothing goes through a shell.
local Class = require 'sf_neovim_dx.core.class'

---@class sf_neovim_dx.Cli
---@field bin string
local Cli = Class()

---@param opts? {bin?: string, system?: function, lifecycle?: sf_neovim_dx.Lifecycle}
function Cli:init(opts)
  opts = opts or {}
  self.bin = opts.bin or (vim.fn.has 'win32' == 1 and 'sf.cmd' or 'sf')
  self.system = opts.system or vim.system
  self.lifecycle = opts.lifecycle
end

---Full argv for `sf <args...>`.
function Cli:argv(args) return vim.list_extend({ self.bin }, args) end

---true, result for a successful `--json` reply; false, message otherwise.
local function decode(res)
  local ok, data = pcall(vim.json.decode, res.stdout or '')
  if not ok or type(data) ~= 'table' then
    local err = vim.trim(res.stderr or '')
    return false, err ~= '' and err or ('invalid CLI response (exit ' .. tostring(res.code) .. ')')
  end
  if res.code == 0 and data.status == 0 then return true, data.result end
  return false, data.message or ('sf exited with code ' .. tostring(res.code))
end

---Run `sf <args> --json` in `cwd`. on_done(true, result) or on_done(false, message), on the main loop.
---Returns the process handle so callers can cancel it (nil when it could not start).
function Cli:json(args, cwd, on_done, timeout)
  local argv = self:argv(vim.list_extend(vim.list_slice(args), { '--json' }))
  local release = self.lifecycle and self.lifecycle:begin() or function() end
  local launched, handle = pcall(
    self.system,
    argv,
    { cwd = cwd, text = true, timeout = timeout },
    vim.schedule_wrap(function(res)
      release()
      on_done(decode(res))
    end)
  )
  if not launched then
    release()
    vim.schedule(function() on_done(false, tostring(handle)) end)
    return nil
  end
  return handle
end

return Cli
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 15 files`.

### Task 3.2: Move `Project`, add `package_roots()`

1. RED — replace `plugins/sf-neovim-dx/tests/test_project.lua` with:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Project = require 'sf_neovim_dx.sf.project'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"pkg"}],"sourceApiVersion":"64.0"}' },
  ['pkg/main/default/classes/Demo.cls'] = { 'x' },
  ['pkg/main/default/lwc/hello/hello.js'] = { 'x' },
}
assert(project and project.root == vim.uv.fs_realpath(root))
assert(Project.find(root .. '/pkg/main/default/classes/Demo.cls').root == project.root, 'found from a file')
assert(Project.find(vim.fn.tempname()) == nil, 'nothing outside a project')
assert(project:config().sourceApiVersion == '64.0')
assert(vim.deep_equal(project:package_roots(), { vim.uv.fs_realpath(root .. '/pkg') }))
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

local escaping, outside = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":".."},{"path":"pkg"},{"path":42}]}' },
  ['pkg/x'] = { 'x' },
}
assert(#escaping:package_roots() == 1, 'package directories outside the project or without a path are ignored')
vim.fn.delete(outside, 'rf')
```

   and in `plugins/sf-neovim-dx/tests/helpers.lua` change `require('sf_neovim_dx.project')` to
   `require('sf_neovim_dx.sf.project')`. Run **P** → RED `module 'sf_neovim_dx.sf.project' not found`.
2. GREEN — `git -C plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/project.lua` and create
   `plugins/sf-neovim-dx/lua/sf_neovim_dx/sf/project.lua`:

```lua
---An sfdx project: its root, its sfdx-project.json and the paths commands act on.
local Class = require 'sf_neovim_dx.core.class'
local json = require 'sf_neovim_dx.core.json'

---@class sf_neovim_dx.Project
---@field root string real path of the directory holding sfdx-project.json
local Project = Class()

local BUNDLE_KINDS = { lwc = true, aura = true }

local function within(path, root) return path == root or vim.startswith(path, root .. '/') end

function Project:init(root) self.root = vim.uv.fs_realpath(root) or root end

---Nearest project containing `path` (file or directory), or nil.
function Project.find(path)
  local dir = vim.fn.isdirectory(path) == 1 and path or vim.fs.dirname(path)
  local file = vim.fs.find('sfdx-project.json', { upward = true, path = dir, limit = 1 })[1]
  return file and Project.new(vim.fs.dirname(file)) or nil
end

---Project of the current buffer, or of the cwd for unnamed buffers.
function Project.current()
  local name = vim.api.nvim_buf_get_name(0)
  return Project.find(name ~= '' and name or vim.fn.getcwd())
end

---Decoded sfdx-project.json ({} when unreadable).
function Project:config() return json.read_file(self.root .. '/sfdx-project.json') or {} end

---Real paths of the packageDirectories that exist and stay inside the project.
function Project:package_roots()
  local roots = {}
  for _, pkg in ipairs(self:config().packageDirectories or {}) do
    local root = type(pkg.path) == 'string' and vim.uv.fs_realpath(self.root .. '/' .. pkg.path)
    if root and within(root, self.root) then roots[#roots + 1] = root end
  end
  return roots
end

---`--manifest manifest/package.xml` when the project has one, else `--source-dir force-app`.
function Project:scope_flags()
  local manifest = self.root .. '/manifest/package.xml'
  if vim.uv.fs_stat(manifest) then return { '--manifest', manifest } end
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
  if not source then return nil end
  for _, root in ipairs(self:package_roots()) do
    local prefix = root .. '/main/default/'
    if vim.startswith(source, prefix) then return source:sub(#prefix + 1) end
  end
end

return Project
```

3. Update the other requirers of the old path: `lua/sf_neovim_dx/init.lua:3`, `lua/sf_neovim_dx/transfer.lua:2`, dotfiles
   `tests/nvim/test_sf_neovim_dx.lua:10` → `sf_neovim_dx.sf.project`. In `lua/sf_neovim_dx/diff/manifest.lua` replace
   lines 34–38 (the `local roots = {}` loop) with `local roots = session.project:package_roots()` (P6).

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 15 files`.

### Task 3.3: Org value object and service — RED

Replace `plugins/sf-neovim-dx/tests/test_orgs.lua` with:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Orgs = require 'sf_neovim_dx.sf.orgs'
local project = { root = '/p' }

local orgs = Orgs.new(H.fake_cli {
  ['config get target-org'] = { true, { { value = 'DEV' } } },
  ['org list'] = {
    true,
    {
      nonScratchOrgs = { { username = 'dev@x', alias = 'DEV' }, { username = 'prod@x', alias = vim.NIL } },
      other = { { username = 'dev@x', alias = 'DEV' } },
    },
  },
  ['org display --target-org DEV'] = { false, 'expired' },
})
assert(H.await(function(cb) orgs:target(project, cb) end) == 'DEV')

local list = H.await(function(cb) orgs:list(project, cb) end)
assert(#list == 2, 'deduplicated by username')
local dev = vim.iter(list):find(function(o) return o.username == 'dev@x' end)
assert(dev.is_default and dev:label() == 'DEV (dev@x) ✓' and dev:name() == 'DEV')
local prod = vim.iter(list):find(function(o) return o.username == 'prod@x' end)
assert(not prod.is_default and prod:label() == 'prod@x' and prod:name() == 'prod@x')

local args, org = H.await(function(cb) orgs:with_target(project, { 'apex', 'run' }, cb) end)
assert(vim.deep_equal(args, { 'apex', 'run', '--target-org', 'DEV' }) and org == 'DEV', vim.inspect(args))

local ok, message = H.await(function(cb) orgs:check(project, 'DEV', cb) end)
assert(ok == false and message == 'Session invalid: expired\nRe-authenticate with <leader>Fl or run:\n  sf org login web --alias DEV', message)

local unset = Orgs.new(H.fake_cli { ['config get target-org'] = { true, { {} } } })
assert(H.await(function(cb) unset:target(project, cb) end) == nil)
local bare = H.await(function(cb) unset:with_target(project, { 'apex', 'run' }, cb) end)
assert(vim.deep_equal(bare, { 'apex', 'run' }), 'no org flag without a target org')

local sfdx = vim.fn.tempname()
vim.fn.mkdir(sfdx, 'p')
vim.fn.writefile({ '{"orgs":{"UAT":"uat@x"}}' }, sfdx .. '/alias.json')
vim.fn.writefile({ '{"loginUrl":"https://test.salesforce.com"}' }, sfdx .. '/uat@x.json')
local stored = Orgs.new(H.fake_cli {}, sfdx)
assert(stored:is_sandbox 'UAT' and not stored:is_sandbox 'DEV' and not stored:is_sandbox '../x')
vim.fn.delete(sfdx, 'rf')
```

Also in `plugins/sf-neovim-dx/tests/test_transfer.lua:3` change `require 'sf_neovim_dx.orgs'` to
`require 'sf_neovim_dx.sf.orgs'`. Run **P** → RED `module 'sf_neovim_dx.sf.orgs' not found`.

### Task 3.4: `Org` value object

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/sf/org.lua`:

```lua
---One authenticated org, as listed by `sf org list`.
local Class = require 'sf_neovim_dx.core.class'
local json = require 'sf_neovim_dx.core.json'

---@class sf_neovim_dx.Org
---@field username string
---@field alias? string
---@field is_default boolean
local Org = Class()

---@param row table one org entry of `sf org list --json`
---@param default? string the project's target-org (alias or username)
function Org:init(row, default)
  self.username = row.username
  self.alias = type(row.alias) == 'table' and row.alias[1] or json.value(row.alias)
  self.is_default = row.isDefaultUsername or row.isDefaultDevHubUsername or default == self.alias or default == self.username or false
end

---Name for `--target-org` and `config set`: the alias when there is one.
function Org:name() return self.alias or self.username end

---Picker label: `alias (username)`, with ✓ on the default org.
function Org:label()
  local mark = self.is_default and ' ✓' or ''
  if self.alias then return ('%s (%s)%s'):format(self.alias, self.username, mark) end
  return self.username .. mark
end

---Orgs in a `sf org list` result (groups of rows, or rows), one per username.
---@return sf_neovim_dx.Org[]
function Org.from_list(result, default)
  local orgs, seen = {}, {}
  local function add(row)
    if type(row) ~= 'table' or not row.username or seen[row.username] then return end
    seen[row.username] = true
    orgs[#orgs + 1] = Org.new(row, default)
  end
  for _, group in pairs(type(result) == 'table' and result or {}) do
    if type(group) == 'table' and group.username then
      add(group)
    elseif type(group) == 'table' then
      for _, row in ipairs(group) do
        add(row)
      end
    end
  end
  return orgs
end

return Org
```

### Task 3.5: `Orgs` service — GREEN

1. `git -C plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/orgs.lua` and create
   `plugins/sf-neovim-dx/lua/sf_neovim_dx/sf/orgs.lua`:

```lua
---Org lookup and selection through the CLI. No cache: a `sf config set` run outside
---Neovim must be visible to the next command.
local Class = require 'sf_neovim_dx.core.class'
local Org = require 'sf_neovim_dx.sf.org'
local json = require 'sf_neovim_dx.core.json'

---@class sf_neovim_dx.Orgs
local Orgs = Class()

---@param cli sf_neovim_dx.Cli
---@param sfdx_dir? string where the CLI keeps aliases and auth files (default ~/.sfdx)
function Orgs:init(cli, sfdx_dir)
  self.cli = cli
  self.sfdx_dir = sfdx_dir or vim.fs.normalize '~/.sfdx'
end

---on_done(name|nil): the project's target-org alias or username.
function Orgs:target(project, on_done)
  self.cli:json({ 'config', 'get', 'target-org' }, project.root, function(ok, result)
    local entry = ok and type(result) == 'table' and result[1] or {}
    on_done(json.value(entry.value))
  end)
end

---on_done(args, org): a copy of `args` plus `--target-org <org>` when the project has a target org.
function Orgs:with_target(project, args, on_done)
  self:target(project, function(org)
    local full = vim.list_slice(args)
    if org then vim.list_extend(full, { '--target-org', org }) end
    on_done(full, org)
  end)
end

---on_done(ok, message): make `name` the project's target-org.
function Orgs:set_target(project, name, on_done) self.cli:json({ 'config', 'set', 'target-org=' .. name }, project.root, on_done) end

---Message shown when an org session cannot be used.
function Orgs.reauth_hint(org, message)
  return ('Session invalid: %s\nRe-authenticate with <leader>Fl or run:\n  sf org login web --alias %s'):format(message, org)
end

---on_done(true) or on_done(false, hint). `sf org display` refreshes the token when it can.
function Orgs:check(project, org, on_done)
  self.cli:json({ 'org', 'display', '--target-org', org }, project.root, function(ok, result)
    if ok then return on_done(true) end
    on_done(false, Orgs.reauth_hint(org, tostring(result)))
  end)
end

---on_done(orgs): authenticated orgs (sf_neovim_dx.Org[]), the project's target marked default.
function Orgs:list(project, on_done)
  self:target(project, function(default)
    self.cli:json({ 'org', 'list' }, project.root, function(ok, result) on_done(ok and Org.from_list(result, default) or {}) end)
  end)
end

---True when the CLI's stored auth marks `name` as a sandbox (isSandbox or a test.salesforce.com login URL).
function Orgs:is_sandbox(name)
  local aliases = json.read_file(self.sfdx_dir .. '/alias.json') or {}
  local username = aliases.orgs and aliases.orgs[name] or name
  if type(username) ~= 'string' or username:find '[/\\]' then return false end
  local auth = json.read_file(self.sfdx_dir .. '/' .. username .. '.json') or {}
  return auth.isSandbox == true or (auth.loginUrl or ''):find 'test%.salesforce%.com' ~= nil
end

return Orgs
```

2. Temporary consumer edits (both files are deleted in Wave 5):
   - `lua/sf_neovim_dx/init.lua:54`: `require('sf_neovim_dx.orgs').new(cli)` → `require('sf_neovim_dx.sf.orgs').new(cli)`
   - `lua/sf_neovim_dx/actions.lua`: delete line 2 (`local Orgs = require 'sf_neovim_dx.orgs'`); in `select_org`
     replace `format_item = Orgs.label` with `format_item = function(org) return org:label() end` and
     `local name = Orgs.name(org)` with `local name = org:name()`; in `login` replace `Orgs.is_sandbox(org)` with
     `self.ctx.orgs:is_sandbox(org)`.

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 15 files`.

### Task 3.6: Move `metadata`

1. RED: `plugins/sf-neovim-dx/tests/test_metadata.lua:1` → `local metadata = require 'sf_neovim_dx.sf.metadata'`.
   Run **P** → RED `module 'sf_neovim_dx.sf.metadata' not found`.
2. GREEN: `git -C plugins/sf-neovim-dx mv lua/sf_neovim_dx/metadata.lua lua/sf_neovim_dx/sf/metadata.lua` (content
   unchanged: a pure lookup module stays plain functions), and `lua/sf_neovim_dx/diff/session.lua:4` →
   `local metadata = require 'sf_neovim_dx.sf.metadata'`.

Run **P** → `SF_NEOVIM_DX_TESTS_OK 15 files`. Run **F**, then **G** → `GATE_EXIT=0`.

**Checkpoint (user):** `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Group the Salesforce domain under sf/; add Org value object"`

---

## Wave 4 — Diff as strategies (fixes P7, P11)

### Task 4.1: Scratch project

1. RED — create `plugins/sf-neovim-dx/tests/test_scratch.lua`:

```lua
local ScratchProject = require 'sf_neovim_dx.diff.scratch'

local scratch = ScratchProject.new '64.0'
assert(vim.fs.basename(scratch.root):match '^sf%-diff%-', scratch.root)
local config = vim.json.decode(table.concat(vim.fn.readfile(scratch.root .. '/sfdx-project.json'), '\n'))
assert(config.sourceApiVersion == '64.0' and config.packageDirectories[1].path == 'force-app')
assert(scratch:org_path 'classes/Demo.cls' == scratch.root .. '/force-app/main/default/classes/Demo.cls')
assert(scratch:contains(scratch.root .. '/org/x') and not scratch:contains(scratch.root .. '-other/x'))
local other = ScratchProject.new()
assert(other.root ~= scratch.root, 'one directory per comparison')
scratch:delete()
other:delete()
assert(vim.fn.isdirectory(scratch.root) == 0 and vim.fn.isdirectory(other.root) == 0)
```

   Run **P** → RED `module 'sf_neovim_dx.diff.scratch' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/scratch.lua`:

```lua
---Private sfdx project under $TMPDIR that receives the org's copy of the compared metadata.
---The CLI never retrieves into the user's checkout: retrieve-over-local destroys work.
local Class = require 'sf_neovim_dx.core.class'

---@class sf_neovim_dx.ScratchProject
---@field root string real path of the scratch project
local ScratchProject = Class()

---@param api_version? string the checkout's sourceApiVersion, so the retrieve matches it
function ScratchProject:init(api_version)
  local base = vim.env.TMPDIR or vim.fs.dirname(vim.fn.tempname())
  self.root = assert(vim.uv.fs_realpath(assert(vim.uv.fs_mkdtemp(base .. '/sf-diff-XXXXXX'))))
  vim.fn.mkdir(self.root .. '/force-app')
  local config = { packageDirectories = { { path = 'force-app', default = true } }, sourceApiVersion = api_version }
  assert(vim.fn.writefile({ vim.json.encode(config) }, self.root .. '/sfdx-project.json') == 0)
end

---Where the org's copy of `relative` (e.g. `classes/Demo.cls`) lands.
function ScratchProject:org_path(relative) return self.root .. '/force-app/main/default/' .. relative end

---True for any path inside this scratch project.
function ScratchProject:contains(path) return vim.startswith(path, self.root .. '/') end

function ScratchProject:delete() vim.fn.delete(self.root, 'rf') end

return ScratchProject
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 16 files`.

### Task 4.2: Comparison strategies — RED

Create `plugins/sf-neovim-dx/tests/test_comparison.lua`:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local FileComparison = require 'sf_neovim_dx.diff.file_comparison'
local ManifestComparison = require 'sf_neovim_dx.diff.manifest_comparison'
local ScratchProject = require 'sf_neovim_dx.diff.scratch'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"pkg"}]}' },
  ['pkg/main/default/classes/Demo.cls'] = { 'x' },
  ['pkg/main/default/staticresources/readme.txt'] = { 'x' },
}
local scratch = ScratchProject.new()

-- One source file.
local file = FileComparison.new(project, root .. '/pkg/main/default/classes/Demo.cls')
assert(file.kind == 'file' and file:local_snapshot '/any' == nil)
assert(vim.deep_equal(file:retrieve_flags(scratch), { '--metadata', 'ApexClass:Demo' }))
assert(vim.deep_equal(file:codediff_args(scratch, '/live/Demo.cls'), { 'file', scratch:org_path 'classes/Demo.cls', '/live/Demo.cls' }))
local ok, err = H.await(function(cb) file:prepare(scratch, cb) end)
assert(ok == false and err == 'Requested file missing from org response', err)
local unsupported = FileComparison.new(project, root .. '/pkg/main/default/staticresources/readme.txt')
assert(not pcall(unsupported.retrieve_flags, unsupported, scratch), 'unknown metadata is refused, never guessed')

-- A package.xml buffer: its unsaved text is what gets retrieved.
local buf = vim.api.nvim_create_buf(false, true)
vim.api.nvim_buf_set_lines(buf, 0, -1, false, { '<Package/>' })
local manifest = ManifestComparison.new(project, buf, { missing = function() return 'Manifest diff requires Node.js' end })
assert(manifest.kind == 'manifest' and manifest:local_snapshot '/any' == nil)
assert(vim.deep_equal(manifest:retrieve_flags(scratch), { '--manifest', scratch.root .. '/package.xml' }))
assert(vim.fn.readfile(scratch.root .. '/package.xml')[1] == '<Package/>')
local ready, problem = H.await(function(cb) manifest:prepare(scratch, cb) end)
assert(ready == false and problem == 'Manifest diff requires Node.js', problem)

vim.api.nvim_buf_delete(buf, { force = true })
scratch:delete()
vim.fn.delete(root, 'rf')
```

Run **P** → RED `module 'sf_neovim_dx.diff.file_comparison' not found`.

### Task 4.3: `FileComparison`

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/file_comparison.lua`:

```lua
---Strategy: compare one source file — the live buffer, unsaved edits included — with its org copy.
local Class = require 'sf_neovim_dx.core.class'
local metadata = require 'sf_neovim_dx.sf.metadata'

---@class sf_neovim_dx.FileComparison
---@field relative? string path below <package>/main/default/, nil outside every package directory
local FileComparison = Class()
FileComparison.kind = 'file'

---@param project sf_neovim_dx.Project
---@param path string the compared buffer's file
function FileComparison:init(project, path) self.relative = project:relative(path) end

---`--metadata Type:Name` for the file; errors for metadata the plugin does not know.
function FileComparison:retrieve_flags()
  local selector = assert(self.relative and metadata.selector(self.relative), 'Unsupported Salesforce package or metadata type')
  return { '--metadata', selector }
end

---done(true) when the org copy arrived, else done(false, message).
function FileComparison:prepare(scratch, done)
  if vim.fn.filereadable(scratch:org_path(self.relative)) ~= 1 then return done(false, 'Requested file missing from org response') end
  done(true)
end

---`:CodeDiff file <org copy> <live file>`.
function FileComparison:codediff_args(scratch, path) return { 'file', scratch:org_path(self.relative), path } end

---Single-file comparisons show the live buffer, never a snapshot.
function FileComparison:local_snapshot() return nil end

function FileComparison:cancel() end

return FileComparison
```

### Task 4.4: `ManifestResolver`

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/manifest_resolver.lua` (fixes P11 with `vim.fs.root`):

```lua
---Asks the metadata registry shipped with the npm-installed Salesforce CLI which source files a
---package.xml selects (scripts/manifest-paths.cjs). Reads local files only; never contacts an org.
local Class = require 'sf_neovim_dx.core.class'

local HELPER = (function()
  local here = assert(vim.uv.fs_realpath(debug.getinfo(1, 'S').source:sub(2)))
  return vim.fs.root(here, 'scripts') .. '/scripts/manifest-paths.cjs'
end)()

---@class sf_neovim_dx.ManifestResolver
local ManifestResolver = Class()

function ManifestResolver:init()
  self.sf = vim.fn.exepath 'sf'
  self.node = vim.fn.executable 'node' == 1 and 'node' or nil
end

---Why resolving cannot work on this machine, or nil when Node and an npm-installed sf are available.
function ManifestResolver:missing()
  if self.sf == '' or not self.node then return 'Manifest diff requires Node.js and an npm-installed Salesforce CLI on PATH' end
end

---on_done(true, {relative = absolute}) or on_done(false, message): files `manifest` selects below
---the package directories `dirs`, resolved from `cwd`. Returns the process handle.
function ManifestResolver:resolve(manifest, cwd, dirs, on_done)
  return vim.system(
    { self.node, HELPER, self.sf, manifest, cwd, vim.json.encode(dirs) },
    { text = true, cwd = cwd, timeout = 60000 },
    vim.schedule_wrap(function(result)
      local ok, paths = pcall(vim.json.decode, result.stdout or '')
      if result.code ~= 0 or not ok or type(paths) ~= 'table' then
        return on_done(false, 'Cannot resolve package.xml: ' .. vim.trim(result.stderr or 'unknown error'))
      end
      on_done(true, paths)
    end)
  )
end

return ManifestResolver
```

### Task 4.5: `ManifestComparison` — GREEN for Task 4.2

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/manifest_comparison.lua` (snapshot helpers move from
`diff/manifest.lua:6-29` and stay local: this class is their only consumer):

```lua
---Strategy: compare everything a package.xml selects. Both sides become read-only snapshot
---directories (the local side includes unsaved buffers), shown as one CodeDiff directory diff.
local Class = require 'sf_neovim_dx.core.class'
local ManifestResolver = require 'sf_neovim_dx.diff.manifest_resolver'
local api = vim.api

---Write the buffer's current text (not the file on disk) to `path`.
local function write_buffer(buf, path)
  local lines = api.nvim_buf_get_lines(buf, 0, -1, false)
  if vim.bo[buf].endofline then lines[#lines + 1] = '' end
  assert(vim.fn.writefile(lines, path, 'b') == 0, 'Could not snapshot ' .. path)
end

---Loaded buffers with unsaved edits, keyed by their real path.
local function unsaved_buffers()
  local buffers = {}
  for _, buf in ipairs(api.nvim_list_bufs()) do
    if api.nvim_buf_is_loaded(buf) and vim.bo[buf].modified then
      local source = vim.uv.fs_realpath(api.nvim_buf_get_name(buf))
      if source then buffers[source] = buf end
    end
  end
  return buffers
end

---Copy every `{relative = source}` below `destination`, taking unsaved text from `buffers`.
local function materialize(paths, destination, buffers)
  vim.fn.mkdir(destination, 'p')
  for relative, source in pairs(paths) do
    local target = destination .. '/' .. relative
    vim.fn.mkdir(vim.fs.dirname(target), 'p')
    if buffers[source] then
      write_buffer(buffers[source], target)
    else
      assert(vim.uv.fs_copyfile(source, target), 'Could not snapshot ' .. relative)
    end
  end
end

---@class sf_neovim_dx.ManifestComparison
---@field local_dir? string snapshot of the checkout (after prepare)
---@field remote_dir? string snapshot of the org (after prepare)
local ManifestComparison = Class()
ManifestComparison.kind = 'manifest'

---@param project sf_neovim_dx.Project
---@param buf integer the package.xml buffer
---@param resolver? sf_neovim_dx.ManifestResolver
function ManifestComparison:init(project, buf, resolver)
  self.project, self.buf = project, buf
  self.resolver = resolver or ManifestResolver.new()
end

---Snapshot the manifest buffer into the scratch project and retrieve exactly that manifest.
function ManifestComparison:retrieve_flags(scratch)
  self.manifest = scratch.root .. '/package.xml'
  write_buffer(self.buf, self.manifest)
  return { '--manifest', self.manifest }
end

---Resolve both sides, then write `<scratch>/local` and `<scratch>/org`. done(true) or done(false, message).
function ManifestComparison:prepare(scratch, done)
  local missing = self.resolver:missing()
  if missing then return done(false, missing) end
  local buffers = unsaved_buffers()
  self:resolve(self.project.root, self.project:package_roots(), done, function(local_paths)
    self:resolve(scratch.root, { scratch.root .. '/force-app' }, done, function(org_paths)
      local ok, err = pcall(function()
        assert(next(local_paths) or next(org_paths), 'No source files matched package.xml')
        self.local_dir, self.remote_dir = scratch.root .. '/local', scratch.root .. '/org'
        materialize(local_paths, self.local_dir, buffers)
        materialize(org_paths, self.remote_dir, {})
      end)
      done(ok, err)
    end)
  end)
end

---One resolver run; `next_step(paths)` on success, `done(false, message)` on failure, nothing once cancelled.
function ManifestComparison:resolve(cwd, dirs, done, next_step)
  self.job = self.resolver:resolve(self.manifest, cwd, dirs, function(ok, paths)
    self.job = nil
    if self.cancelled then return end
    if not ok then return done(false, paths) end
    next_step(paths)
  end)
end

---`:CodeDiff dir <org snapshot> <local snapshot>`.
function ManifestComparison:codediff_args() return { 'dir', self.remote_dir, self.local_dir } end

---Path of `name` inside the local snapshot (its LOCAL label), or nil for any other window.
function ManifestComparison:local_snapshot(name)
  if self.local_dir and vim.startswith(name, self.local_dir .. '/') then return name:sub(#self.local_dir + 2) end
end

---Stop a resolver that is still running; later callbacks are ignored.
function ManifestComparison:cancel()
  self.cancelled = true
  if self.job then pcall(self.job.kill, self.job, 15) end
end

return ManifestComparison
```

Run **P** → `SF_NEOVIM_DX_TESTS_OK 17 files`.

### Task 4.6: `Session` uses the strategies — RED

1. In `plugins/sf-neovim-dx/tests/test_session.lua`:
   - inside `view.open` replace `session:org_path()` with `session.scratch:org_path(session.comparison.relative)`;
   - replace `a.tmpdir ~= b.tmpdir` with `a.scratch.root ~= b.scratch.root` and
     `vim.fn.isdirectory(b.tmpdir)` with `vim.fn.isdirectory(b.scratch.root)`;
   - in the `failed/bad/slow` loop replace `session:cancel()` with `session:close()` and `session.tmpdir` with
     `session.scratch.root`.
2. In `plugins/sf-neovim-dx/tests/test_manifest.lua` inside `view.open` replace `s.local_dir` with
   `s.comparison.local_dir` (3×) and `s.remote_dir` with `s.comparison.remote_dir` (2×).
3. In dotfiles `tests/nvim/test_sf_neovim_dx.lua` replace `manifest.mode == 'manifest'` with
   `manifest.comparison.kind == 'manifest'`, `manifest.remote_dir` with `manifest.comparison.remote_dir`,
   `manifest.local_dir` with `manifest.comparison.local_dir` and `manifest.tmpdir` with `manifest.scratch.root`.

Run **P** → RED `test_session.lua: ...attempt to index field 'scratch' (a nil value)`.

### Task 4.7: `Session` — GREEN

1. `git -C plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/diff/manifest.lua`
2. Replace `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/session.lua` with:

```lua
---One org-vs-local comparison: a private scratch project, one retrieve, then the view.
---What is compared (one file or a whole package.xml) is decided once, by the comparison strategy.
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'
local ScratchProject = require 'sf_neovim_dx.diff.scratch'
local FileComparison = require 'sf_neovim_dx.diff.file_comparison'
local ManifestComparison = require 'sf_neovim_dx.diff.manifest_comparison'
local api = vim.api

local RETRIEVE_TIMEOUT_MS = 120000

---@class sf_neovim_dx.Session
---@field scratch? sf_neovim_dx.ScratchProject set by start()
---@field tab? integer CodeDiff tabpage once open
---@field left? integer the org-side buffer once open
---@field error? string why the session failed
---@field closed? boolean
---@field on_close? fun(session: sf_neovim_dx.Session)
local Session = Class()

---@param opts {buf: integer, project: sf_neovim_dx.Project, org: string, cli: sf_neovim_dx.Cli, view: table, notify?: fun(message: string)}
function Session:init(opts)
  self.buf, self.project, self.org, self.cli, self.view = opts.buf, opts.project, opts.org, opts.cli, opts.view
  self.path = api.nvim_buf_get_name(opts.buf)
  self.notify = opts.notify or notify.error
  if vim.fs.basename(self.path) == 'package.xml' then
    self.comparison = ManifestComparison.new(self.project, self.buf)
  else
    self.comparison = FileComparison.new(self.project, self.path)
  end
end

---True while the compared buffer still shows the same file.
function Session:source_unchanged() return api.nvim_buf_is_valid(self.buf) and api.nvim_buf_get_name(self.buf) == self.path end

---Create the scratch project and start the retrieve.
function Session:start()
  local ok, err = pcall(function()
    assert(vim.uv.fs_realpath(self.path), 'Save the file once before comparing')
    self.scratch = ScratchProject.new(self.project:config().sourceApiVersion)
    self:close_on_exit()
    local args = vim.list_extend({ 'project', 'retrieve', 'start', '--target-org', self.org }, self.comparison:retrieve_flags(self.scratch))
    self.job = self.cli:json(args, self.scratch.root, function(done, result) self:finish(done, result) end, RETRIEVE_TIMEOUT_MS)
  end)
  if not ok then self:fail(err) end
end

---Delete the scratch project even when Neovim quits mid-comparison.
function Session:close_on_exit()
  self.group = api.nvim_create_augroup('sf-diff-' .. vim.fs.basename(self.scratch.root), {})
  api.nvim_create_autocmd('VimLeavePre', { group = self.group, callback = function() self:close() end })
end

---Retrieve finished: let the comparison prepare its sides, then open the view.
function Session:finish(ok, result)
  self.job = nil
  if self.closed then return end
  if not ok then return self:fail('Retrieve failed: ' .. tostring(result)) end
  if not self:source_unchanged() then return self:fail 'Source closed or renamed' end
  local started, err = pcall(self.comparison.prepare, self.comparison, self.scratch, function(prepared, problem)
    if self.closed then return end
    if not prepared then return self:fail(problem) end
    local opened, failure = pcall(self.view.open, self.view, self)
    if not opened then self:fail(failure) end
  end)
  if not started then self:fail(err) end
end

---Stop background work, delete the scratch project and tell the owner. Safe to call twice.
function Session:close()
  if self.closed then return end
  self.closed = true
  if self.job then pcall(self.job.kill, self.job, 15) end
  self.comparison:cancel()
  if self.group then api.nvim_del_augroup_by_id(self.group) end
  if self.scratch then self.scratch:delete() end
  if self.on_close then self.on_close(self) end
end

---Close and show `err` to the user.
function Session:fail(err)
  self.error = tostring(err)
  self:close()
  self.notify(self.error)
end

return Session
```

3. Temporary consumer edits in `lua/sf_neovim_dx/actions.lua` (deleted in Wave 5): replace the line
   `if not vim.api.nvim_buf_is_valid(buf) or vim.api.nvim_buf_get_name(buf) ~= session.path then return session:close() end`
   with `if not session:source_unchanged() then return session:close() end`, and in `Actions:cancel_diff` replace
   `session:cancel()` with `session:close()`.

Run **P** → RED only in the dotfiles integration (view still reads `session.mode`); the plugin suite itself is
`SF_NEOVIM_DX_TESTS_OK 17 files` because its views are stubs.

### Task 4.8: `View` asks the strategy

In `plugins/sf-neovim-dx/lua/sf_neovim_dx/diff/view.lua`:

1. Replace the body of `View:open` with:

```lua
function View:open(session)
  local previous = api.nvim_get_current_tabpage()
  load_codediff()
  session.retrieved_at = self.clock()
  api.nvim_cmd({ cmd = 'CodeDiff', args = session.comparison:codediff_args(session.scratch, session.path) }, {})
  session.tab = api.nvim_get_current_tabpage()
  assert(session.tab ~= previous, 'CodeDiff could not open a new tab')
  self:decorate(session)
  self:follow(session)
end
```

2. Replace `View:decorate` (and add the `lock` helper above it) with:

```lua
---Make a snapshot buffer read-only and drop it with its window.
local function lock(buf)
  vim.bo[buf].readonly = true
  vim.bo[buf].modifiable = false
  vim.bo[buf].bufhidden = 'wipe'
end

---Org-side buffers read-only; every file window labelled ORG or LOCAL.
function View:decorate(session)
  if not (session.tab and api.nvim_tabpage_is_valid(session.tab)) then return end
  for _, win in ipairs(api.nvim_tabpage_list_wins(session.tab)) do
    local buf = api.nvim_win_get_buf(win)
    local name = api.nvim_buf_get_name(buf)
    local snapshot = session.comparison:local_snapshot(name)
    if session.scratch:contains(name) and not snapshot then
      session.left = buf
      lock(buf)
      vim.wo[win].winbar = winbar(('ORG · %s · retrieved %s'):format(session.org, session.retrieved_at))
    elseif vim.bo[buf].buftype == '' and name ~= '' then
      if snapshot then lock(buf) end
      vim.wo[win].winbar = winbar('LOCAL · ' .. (snapshot or session.project:relative(name) or vim.fn.fnamemodify(name, ':~:.')))
    end
  end
end
```

3. Replace the file header comment (lines 1–4) with:

```lua
---Shows a diff Session in a CodeDiff tab: org copy read-only on the left, local on the right,
---each window labelled ORG or LOCAL. The comparison strategy supplies the CodeDiff arguments.
```

Check no old fields remain:
`grep -rn "session.mode\|\.tmpdir\|org_path()\|session.local_dir\|session.remote_dir\|:cancel()" /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx/lua /mnt/FILES/Projects/dotfiles/tests/nvim`
→ only `comparison:cancel()` in `diff/session.lua`.

Run **P** → `SF_NEOVIM_DX_TESTS_OK 17 files`. Run **F**, then **G** → `GATE_EXIT=0` (the CodeDiff integration in
`tests/nvim/test_sf_neovim_dx.lua` passes for both the file and the manifest view).

**Checkpoint (user):** `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Split the diff into scratch project and comparison strategies"`

---

## Wave 5 — Commands, runners, composition root (fixes P2, P3, P4, P8, P9)

Tasks 5.1–5.8 add the new classes next to the old ones; Task 5.9 switches `init.lua` over and deletes the old files.
The suite is RED from Task 5.5 until Task 5.9 (expected: the end-to-end tests drive the old wiring).

### Task 5.1: `Lifecycle` with `track()`

1. RED — replace `plugins/sf-neovim-dx/tests/test_lifecycle.lua` with:

```lua
local Lifecycle = require 'sf_neovim_dx.core.lifecycle'

local ops = Lifecycle.new()
local calls = 0
local release_login, release_diff = ops:begin(), ops:begin()
for _ = 1, 3 do
  ops:when_idle(function() calls = calls + 1 end)
end
assert(calls == 0)
release_login()
release_login()
assert(calls == 0, 'still waiting for diff')
release_diff()
assert(vim.wait(400, function() return calls == 1 end), 'one pending callback runs after idle')
assert(ops.active == 0)

-- track(): a runner's command counts as work until its on_exit, even when it never launches.
local seen = {}
local runner = ops:track {
  run = function(_, argv, opts)
    seen.argv, seen.finish = argv, opts.on_exit
  end,
}
runner:run({ 'sf' }, { cwd = '/p', on_exit = function(code) seen.code = code end })
assert(ops.active == 1 and vim.deep_equal(seen.argv, { 'sf' }))
seen.finish(0)
assert(ops.active == 0 and seen.code == 0)
local broken = ops:track { run = function() error 'no sf' end }
local ok = pcall(broken.run, broken, { 'sf' }, { cwd = '/p', on_exit = function(code) seen.code = code end })
assert(not ok and ops.active == 0 and seen.code == 1, 'a launch error releases the work and reports exit 1')
```

   Run **P** → RED `module 'sf_neovim_dx.core.lifecycle' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/core/lifecycle.lua` (the old `lua/sf_neovim_dx/lifecycle.lua`
   stays until Task 5.9):

```lua
---Counts the plugin's active work (CLI calls, terminals, open comparisons) and runs one
---pending callback once that count is back to zero.
local Class = require 'sf_neovim_dx.core.class'

---@class sf_neovim_dx.Lifecycle
---@field active integer
---@field pending? function
local Lifecycle = Class()

function Lifecycle:init() self.active = 0 end

---Mark one piece of work as started. Returns its release function (safe to call twice).
function Lifecycle:begin()
  self.active = self.active + 1
  local released = false
  return function()
    if released then return end
    released = true
    self.active = self.active - 1
    self:flush()
  end
end

---Run `callback` once idle. A newer callback replaces one still waiting.
function Lifecycle:when_idle(callback)
  self.pending = callback
  self:flush()
end

function Lifecycle:flush()
  if self.scheduled or self.active ~= 0 or not self.pending then return end
  self.scheduled = true
  vim.schedule(function()
    self.scheduled = false
    if self.active ~= 0 or not self.pending then return end
    local callback = self.pending
    self.pending = nil
    callback()
  end)
end

---Wrap `runner` so each command it runs counts as work until it exits. On a launch error
---on_exit(1) still runs (callers clean up temp files there) and the error is re-raised.
function Lifecycle:track(runner)
  return {
    run = function(_, argv, opts)
      local release = self:begin()
      local on_exit = opts.on_exit
      local tracked = vim.tbl_extend('force', opts, {
        on_exit = function(code)
          release()
          if on_exit then return on_exit(code) end
        end,
      })
      local ok, result = pcall(runner.run, runner, argv, tracked)
      if not ok then
        tracked.on_exit(1)
        error(result, 0)
      end
      return result
    end,
  }
end

return Lifecycle
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 17 files`.

### Task 5.2: Runners with one signature `run(argv, {cwd, on_exit})`

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/runners/terminal.lua`:

```lua
---Floating terminal for commands the user should watch (deploy, retrieve, login).
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'

---@class sf_neovim_dx.TerminalRunner
local TerminalRunner = Class()

local function open_float()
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
  return buf
end

---Run `argv` in a terminal float; `q` closes it once the command finished.
---@param opts {cwd: string, on_exit?: fun(code: integer)}
function TerminalRunner:run(argv, opts)
  local buf = open_float()
  local job = vim.fn.jobstart(argv, {
    term = true,
    cwd = opts.cwd,
    on_exit = function(_, code)
      if vim.api.nvim_buf_is_valid(buf) then
        for _, mode in ipairs { 'n', 't' } do
          vim.keymap.set(mode, 'q', '<cmd>bdelete!<cr>', { buffer = buf, silent = true })
        end
      end
      notify.info 'Command finished. Press q to close.'
      if opts.on_exit then opts.on_exit(code) end
    end,
  })
  if job <= 0 then
    vim.api.nvim_buf_delete(buf, { force = true })
    error 'Could not start Salesforce CLI; check sf is on PATH'
  end
  vim.cmd.startinsert()
  return buf
end

return TerminalRunner
```

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/runners/output.lua`:

```lua
---Split showing a command's combined output (anonymous Apex); `q` closes it.
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'

---@class sf_neovim_dx.OutputRunner
local OutputRunner = Class()

---@param opts? {system?: function}
function OutputRunner:init(opts) self.system = (opts or {}).system or vim.system end

local function open_split(argv)
  local buf = vim.api.nvim_create_buf(false, true)
  vim.bo[buf].bufhidden = 'wipe'
  vim.bo[buf].filetype = 'sf-output'
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, { '⏳ Running: ' .. table.concat(argv, ' '), '' })
  vim.keymap.set('n', 'q', '<cmd>bdelete!<cr>', { buffer = buf, silent = true })
  vim.cmd 'botright split'
  vim.api.nvim_win_set_buf(0, buf)
  pcall(vim.api.nvim_buf_set_name, buf, '[SF: Apex Output]') -- a second open output keeps no name instead of E95
  return buf
end

local function show(buf, result)
  if not vim.api.nvim_buf_is_valid(buf) then return end
  local lines = vim.split((result.stdout or '') .. (result.stderr or ''), '\n')
  while #lines > 0 and lines[#lines] == '' do
    table.remove(lines)
  end
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, #lines > 0 and lines or { '(no output)' })
  vim.bo[buf].modifiable = false
  notify.info 'Apex finished. Press q to close.'
end

---Run `argv` and show its output when it ends; on_exit(code) runs first.
---@param opts {cwd: string, on_exit?: fun(code: integer)}
function OutputRunner:run(argv, opts)
  local buf = open_split(argv)
  self.system(
    argv,
    { cwd = opts.cwd, text = true },
    vim.schedule_wrap(function(result)
      if opts.on_exit then opts.on_exit(result.code) end
      show(buf, result)
    end)
  )
  return buf
end

return OutputRunner
```

Syntax check: `for f in /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx/lua/sf_neovim_dx/runners/*.lua; do luajit -bl "$f" >/dev/null || echo BAD $f; done` → no output.

### Task 5.3: `TransferCommands`

1. RED — replace `plugins/sf-neovim-dx/tests/test_transfer.lua` with:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local TransferCommands = require 'sf_neovim_dx.commands.transfer'
local Orgs = require 'sf_neovim_dx.sf.orgs'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"force-app"}]}' },
  ['force-app/main/default/lwc/hello/hello.js'] = { 'x' },
  ['force-app/main/default/classes/Demo.cls'] = { 'x' },
}
local runs = {}
local function deps(org)
  local cli = H.fake_cli { ['config get target-org'] = { true, { { value = org } } } }
  return {
    cli = cli,
    orgs = Orgs.new(cli),
    terminal = { run = function(_, argv, opts) runs[#runs + 1] = { argv = argv, cwd = opts.cwd } end },
  }
end

local deploy = TransferCommands.new('deploy', deps 'DEV')
local lwc = root .. '/force-app/main/default/lwc/hello'
vim.cmd.edit(vim.fn.fnameescape(lwc .. '/hello.js'))
deploy:file(project)
assert(vim.deep_equal(runs[1].argv, { 'sf', 'project', 'deploy', 'start', '--source-dir', lwc, '--target-org', 'DEV' }), vim.inspect(runs[1]))
assert(runs[1].cwd == project.root)

TransferCommands.new('retrieve', deps(nil)):project(project)
assert(vim.deep_equal(runs[2].argv, { 'sf', 'project', 'retrieve', 'start', '--source-dir', project.root .. '/force-app' }), 'no org flag without a target org')

deploy:preview(project)
assert(vim.deep_equal(vim.list_slice(runs[3].argv, 1, 4), { 'sf', 'project', 'deploy', 'preview' }))

local original = vim.notify
vim.notify = function() end
vim.cmd.enew()
deploy:file(project)
vim.notify = original
assert(#runs == 3, 'an unnamed buffer runs nothing')
vim.cmd '%bwipeout!'
vim.fn.delete(root, 'rf')
```

   Run **P** → RED `module 'sf_neovim_dx.commands.transfer' not found`.
2. GREEN — create `plugins/sf-neovim-dx/lua/sf_neovim_dx/commands/transfer.lua`:

```lua
---`sf project deploy|retrieve` for the current file/bundle, the whole project, or a preview.
local Class = require 'sf_neovim_dx.core.class'
local Project = require 'sf_neovim_dx.sf.project'
local editor = require 'sf_neovim_dx.core.editor'

---@class sf_neovim_dx.TransferCommands
local TransferCommands = Class()

---@param verb 'deploy'|'retrieve'
---@param deps {cli: sf_neovim_dx.Cli, orgs: sf_neovim_dx.Orgs, terminal: table}
function TransferCommands:init(verb, deps)
  self.verb, self.cli, self.orgs, self.terminal = verb, deps.cli, deps.orgs, deps.terminal
end

---`sf project <verb> <action> <flags> [--target-org <org>]` in the terminal float.
function TransferCommands:run(project, action, flags)
  self.orgs:with_target(
    project,
    vim.list_extend({ 'project', self.verb, action }, flags),
    function(args) self.terminal:run(self.cli:argv(args), { cwd = project.root }) end
  )
end

---The current file, or its whole LWC/Aura bundle.
function TransferCommands:file(project)
  local path = editor.current_file()
  if path then self:run(project, 'start', { '--source-dir', Project.bundle_target(path) }) end
end

---The project's manifest, or force-app when it has none.
function TransferCommands:project(project) self:run(project, 'start', project:scope_flags()) end

---What `project` would transfer, without transferring it.
function TransferCommands:preview(project) self:run(project, 'preview', project:scope_flags()) end

return TransferCommands
```

   Run **P** → `SF_NEOVIM_DX_TESTS_OK 17 files`.

### Task 5.4: `ApexCommands`, `TagsCommand`

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/commands/apex.lua`:

```lua
---Anonymous Apex: the current file, or the last visual selection through a temp file.
local Class = require 'sf_neovim_dx.core.class'
local editor = require 'sf_neovim_dx.core.editor'

---@class sf_neovim_dx.ApexCommands
local ApexCommands = Class()

---@param deps {cli: sf_neovim_dx.Cli, orgs: sf_neovim_dx.Orgs, output: table}
function ApexCommands:init(deps)
  self.cli, self.orgs, self.output = deps.cli, deps.orgs, deps.output
end

---`sf apex run --file <file> [--target-org <org>]` in the output split.
function ApexCommands:run(project, file, on_exit)
  self.orgs:with_target(
    project,
    { 'apex', 'run', '--file', file },
    function(args) self.output:run(self.cli:argv(args), { cwd = project.root, on_exit = on_exit }) end
  )
end

---Run the current file.
function ApexCommands:file(project)
  local path = editor.current_file()
  if path then self:run(project, path) end
end

---Run the last visual selection; its temp file is removed when the run ends.
function ApexCommands:selection(project)
  local tmp = vim.fn.tempname() .. '.apex'
  vim.fn.writefile(editor.selection(0), tmp)
  self:run(project, tmp, function() os.remove(tmp) end)
end

return ApexCommands
```

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/commands/tags.lua`:

```lua
---Universal Ctags index of the project's Apex sources, prepended to 'tags' (jump with Ctrl-]).
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'

---@class sf_neovim_dx.TagsCommand
local TagsCommand = Class()

function TagsCommand:generate(project)
  local tags = project.root .. '/tags'
  vim.fn.jobstart({ 'ctags', '-R', '--languages=Java', '--langmap=Java:.cls.trigger.apex', '-f', tags, project.root .. '/force-app' }, {
    on_exit = function(_, code)
      if code ~= 0 then return notify.error 'ctags failed (is universal-ctags installed?)' end
      vim.opt.tags:prepend(tags)
      notify.info 'Tags generated — use Ctrl-] to jump to a tag'
    end,
  })
end

return TagsCommand
```

### Task 5.5: `OrgCommands` — RED

Replace `plugins/sf-neovim-dx/tests/test_login.lua` with:

```lua
local plugin = require 'sf_neovim_dx'
local occupied = true
local commands, notices = {}, {}
local notify = vim.notify
vim.notify = function(msg) notices[#notices + 1] = msg end
local app = plugin.setup {
  bin = 'sf',
  system = function(_, _, callback) callback { code = 0, stdout = '{"status":0,"result":[{}]}' } end,
  port_busy = function() return occupied, 'EADDRINUSE' end,
  terminal = {
    run = function(_, argv, opts)
      commands[#commands + 1] = { argv = argv, cwd = opts.cwd }
      opts.on_exit(1) -- CLI bind race or other error
    end,
  },
}
app.commands.org:login { root = '/work' }
assert(vim.wait(600, function() return #notices > 0 end))
assert(#commands == 0 and notices[1]:find('1717', 1, true), vim.inspect(notices))
occupied = false
app.commands.org:login { root = '/work' }
assert(vim.wait(600, function() return #commands == 1 end))
assert(vim.deep_equal(commands[1], { argv = { 'sf', 'org', 'login', 'web' }, cwd = '/work' }))
assert(notices[2]:find('Login failed', 1, true), vim.inspect(notices))
assert(app.lifecycle.active == 0)
vim.notify = notify
```

and in `plugins/sf-neovim-dx/tests/test_apex.lua` replace the `output = {...}` stub with:

```lua
  output = {
    run = function(_, argv, opts)
      captured = { argv = argv, lines = vim.fn.readfile(argv[5]) }
      if opts.on_exit then opts.on_exit(0) end
    end,
  },
```

Run **P** → RED `test_login.lua: ...attempt to index field 'commands' (a nil value)` (stays RED until Task 5.9).

### Task 5.6: `OrgCommands`

Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/commands/org.lua`:

```lua
---<leader>Fo picks the project's target org; <leader>Fl opens the browser login.
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'

local OAUTH_PORT = 1717

---true (and the reason) when another program already listens on the OAuth callback port.
local function oauth_port_busy()
  local socket = assert(vim.uv.new_tcp())
  local bound, err = socket:bind('127.0.0.1', OAUTH_PORT)
  local listening
  if bound then
    listening, err = socket:listen(1, function() end)
  end
  socket:close()
  return not listening, err
end

---@class sf_neovim_dx.OrgCommands
local OrgCommands = Class()

---@param deps {cli: sf_neovim_dx.Cli, orgs: sf_neovim_dx.Orgs, terminal: table, port_busy?: fun(): boolean, string?}
function OrgCommands:init(deps)
  self.cli, self.orgs, self.terminal = deps.cli, deps.orgs, deps.terminal
  self.port_busy = deps.port_busy or oauth_port_busy
end

---Pick an authenticated org and make it the project's target-org.
function OrgCommands:select(project)
  self.orgs:list(project, function(orgs)
    if #orgs == 0 then return notify.warn 'No authenticated orgs found. Run: sf org login web' end
    vim.ui.select(orgs, { prompt = 'Select Salesforce Org', format_item = function(org) return org:label() end }, function(org)
      if not org then return end
      self.orgs:set_target(project, org:name(), function(ok)
        if not ok then return notify.error 'Failed to set org' end
        notify.info('Default org set to: ' .. org:name())
      end)
    end)
  end)
end

---Browser login, without killing another program on the OAuth callback port.
function OrgCommands:login(project)
  self.orgs:target(project, function(org)
    local busy, reason = self.port_busy()
    if busy then return notify.warn(('OAuth port %d is unavailable. Close the other application and retry <leader>Fl. %s'):format(OAUTH_PORT, reason or '')) end
    self.terminal:run(self.cli:argv(self:login_args(org)), {
      cwd = project.root,
      on_exit = function(code)
        if code ~= 0 then notify.warn(('Login failed; check terminal output. If port %d is in use, close its owner and retry.'):format(OAUTH_PORT)) end
      end,
    })
  end)
end

---`org login web`, against test.salesforce.com for sandboxes and saved under the org's alias.
function OrgCommands:login_args(org)
  local args = { 'org', 'login', 'web' }
  if not org then return args end
  if self.orgs:is_sandbox(org) then vim.list_extend(args, { '--instance-url', 'https://test.salesforce.com' }) end
  return vim.list_extend(args, { '--alias', org })
end

return OrgCommands
```

### Task 5.7: `DiffCommands`

1. Test (new file; RED until Task 5.9) — create `plugins/sf-neovim-dx/tests/test_diff_command.lua`:

```lua
local H = dofile(vim.fn.getcwd() .. '/tests/helpers.lua')
local Cli = require 'sf_neovim_dx.sf.cli'
local Lifecycle = require 'sf_neovim_dx.core.lifecycle'
local DiffCommands = require 'sf_neovim_dx.commands.diff'

local project, root = H.project {
  ['sfdx-project.json'] = { '{"packageDirectories":[{"path":"pkg"}]}' },
  ['pkg/main/default/classes/Demo.cls'] = { 'saved' },
}
vim.cmd.edit(vim.fn.fnameescape(root .. '/pkg/main/default/classes/Demo.cls'))
local opened, notices = {}, {}
local original = vim.notify
vim.notify = function(msg) notices[#notices + 1] = msg end
local lifecycle = Lifecycle.new()
local diff = DiffCommands.new {
  cli = Cli.new { bin = vim.fn.getcwd() .. '/tests/fixtures/sf-cli.py' },
  orgs = { target = function(_, _, cb) cb 'test' end, check = function(_, _, _, cb) cb(true) end },
  lifecycle = lifecycle,
  view = { open = function(_, session) opened[#opened + 1] = session end },
}
diff:open(project)
assert(vim.wait(4000, function() return #opened == 1 end), 'comparison did not reach the view: ' .. vim.inspect(notices))
assert(lifecycle.active == 1, 'an open comparison counts as active work')
diff:open(project)
assert(notices[#notices]:find('already active', 1, true), vim.inspect(notices))
opened[1]:close()
assert(lifecycle.active == 0 and next(diff.sessions) == nil, 'closing releases the work and the buffer')
vim.notify = original
vim.cmd 'bwipeout!'
vim.fn.delete(root, 'rf')
```

2. Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/commands/diff.lua`:

```lua
---<leader>F= compares the current buffer (or package.xml) with the target org; :SFDiffCancel
---stops a comparison that is still being prepared.
local Class = require 'sf_neovim_dx.core.class'
local notify = require 'sf_neovim_dx.core.notify'
local Session = require 'sf_neovim_dx.diff.session'

---@class sf_neovim_dx.DiffCommands
---@field sessions table<integer, sf_neovim_dx.Session> buffer -> comparison still preparing or open
local DiffCommands = Class()

---@param deps {cli: sf_neovim_dx.Cli, orgs: sf_neovim_dx.Orgs, lifecycle: sf_neovim_dx.Lifecycle, view: table}
function DiffCommands:init(deps)
  self.cli, self.orgs, self.lifecycle, self.view = deps.cli, deps.orgs, deps.lifecycle, deps.view
  self.sessions = {}
end

---Start one comparison for the current buffer after checking the org session.
function DiffCommands:open(project)
  local buf = vim.api.nvim_get_current_buf()
  self.orgs:target(project, function(org)
    if not org then return notify.warn 'Select a target org with <leader>Fo' end
    if not vim.api.nvim_buf_is_valid(buf) then return end
    if self.sessions[buf] then return notify.warn 'A comparison is already active for this buffer' end
    local session = self:track(Session.new { buf = buf, project = project, org = org, cli = self.cli, view = self.view })
    self.orgs:check(project, org, function(ok, hint)
      if session.closed or self.sessions[buf] ~= session then return end
      if not ok then return session:fail(hint) end
      if not session:source_unchanged() then return session:close() end
      session:start()
    end)
  end)
end

---Count `session` as active work and as its buffer's comparison until it closes.
function DiffCommands:track(session)
  local release = self.lifecycle:begin()
  self.sessions[session.buf] = session
  session.on_close = function()
    release()
    if self.sessions[session.buf] == session then self.sessions[session.buf] = nil end
  end
  return session
end

---Stop the current buffer's comparison while it is still preparing (an open one closes with its tab).
function DiffCommands:cancel()
  local session = self.sessions[vim.api.nvim_get_current_buf()]
  if session and not session.tab then session:close() end
end

return DiffCommands
```

### Task 5.8: Keymaps and composition root

1. Test — append to `plugins/sf-neovim-dx/tests/test_setup.lua`:

```lua
local app = sf_neovim_dx.setup {}
for _, key in ipairs(require('sf_neovim_dx.keymaps').KEYS) do
  local _, lhs, group, method = unpack(key)
  assert(type(app.commands[group][method]) == 'function', ('<leader>%s has no command %s:%s'):format(lhs, group, method))
end
```

2. Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/keymaps.lua`:

```lua
---The <leader>F keys. Keys and descriptions are a contract (dotfiles tests/fixtures/keymaps-baseline.json).
local Project = require 'sf_neovim_dx.sf.project'
local notify = require 'sf_neovim_dx.core.notify'

local M = {}

---{mode, key after <leader>, command group, method, description}
M.KEYS = {
  { 'n', 'Fo', 'org', 'select', '[F]orce: select [o]rg' },
  { 'n', 'Fl', 'org', 'login', '[F]orce: [l]ogin / re-authenticate org' },
  { 'n', 'Fd', 'deploy', 'file', '[F]orce: [d]eploy file/bundle' },
  { 'n', 'FD', 'deploy', 'project', '[F]orce: [D]eploy project' },
  { 'n', 'Fr', 'retrieve', 'file', '[F]orce: [r]etrieve file/bundle' },
  { 'n', 'FR', 'retrieve', 'project', '[F]orce: [R]etrieve project' },
  { 'n', 'F=', 'diff', 'open', '[F]orce: diff file vs org' },
  { 'n', 'Fp', 'deploy', 'preview', '[F]orce: [p]review deploy' },
  { 'n', 'FP', 'retrieve', 'preview', '[F]orce: [P]review retrieve' },
  { 'n', 'Fa', 'apex', 'file', '[F]orce: run [a]nonymous Apex file' },
  { 'x', 'Fa', 'apex', 'selection', '[F]orce: run [a]nonymous Apex selection' },
  { 'n', 'Ft', 'tags', 'generate', '[F]orce: generate Apex [t]ags' },
}

local function handler(commands, mode, group, method)
  return function()
    if mode == 'x' then
      vim.cmd.normal { vim.keycode '<Esc>', bang = true } -- leave Visual so '< and '> are this selection
    end
    local project = Project.current()
    if not project then return notify.warn 'Not inside an sfdx-project (no sfdx-project.json found)' end
    local command = commands[group]
    command[method](command, project)
  end
end

---Map every key and :SFDiffCancel. Calling it again replaces the previous mappings.
function M.apply(commands)
  for _, key in ipairs(M.KEYS) do
    local mode, lhs, group, method, desc = unpack(key)
    vim.keymap.set(mode, '<leader>' .. lhs, handler(commands, mode, group, method), { desc = desc })
  end
  pcall(vim.api.nvim_del_user_command, 'SFDiffCancel')
  vim.api.nvim_create_user_command('SFDiffCancel', function() commands.diff:cancel() end, { desc = 'Cancel the current Salesforce comparison' })
end

return M
```

3. Create `plugins/sf-neovim-dx/lua/sf_neovim_dx/app.lua`:

```lua
---Composition root: builds the shared services once and hands them to each command group.
local Class = require 'sf_neovim_dx.core.class'
local Lifecycle = require 'sf_neovim_dx.core.lifecycle'
local Cli = require 'sf_neovim_dx.sf.cli'
local Orgs = require 'sf_neovim_dx.sf.orgs'
local TerminalRunner = require 'sf_neovim_dx.runners.terminal'
local OutputRunner = require 'sf_neovim_dx.runners.output'
local View = require 'sf_neovim_dx.diff.view'
local OrgCommands = require 'sf_neovim_dx.commands.org'
local TransferCommands = require 'sf_neovim_dx.commands.transfer'
local ApexCommands = require 'sf_neovim_dx.commands.apex'
local TagsCommand = require 'sf_neovim_dx.commands.tags'
local DiffCommands = require 'sf_neovim_dx.commands.diff'

---@class sf_neovim_dx.App
---@field lifecycle sf_neovim_dx.Lifecycle
---@field commands {org: sf_neovim_dx.OrgCommands, deploy: sf_neovim_dx.TransferCommands, retrieve: sf_neovim_dx.TransferCommands, apex: sf_neovim_dx.ApexCommands, tags: sf_neovim_dx.TagsCommand, diff: sf_neovim_dx.DiffCommands}
local App = Class()

---Every field of `opts` is an optional test seam; users call setup() without options.
---@param opts {bin?: string, system?: function, sfdx_dir?: string, port_busy?: function, terminal?: table, output?: table, view?: table}
function App:init(opts)
  self.lifecycle = Lifecycle.new()
  local cli = Cli.new { bin = opts.bin, system = opts.system, lifecycle = self.lifecycle }
  local orgs = Orgs.new(cli, opts.sfdx_dir)
  local terminal = self.lifecycle:track(opts.terminal or TerminalRunner.new())
  local output = self.lifecycle:track(opts.output or OutputRunner.new())
  local transfer = { cli = cli, orgs = orgs, terminal = terminal }
  self.commands = {
    org = OrgCommands.new { cli = cli, orgs = orgs, terminal = terminal, port_busy = opts.port_busy },
    deploy = TransferCommands.new('deploy', transfer),
    retrieve = TransferCommands.new('retrieve', transfer),
    apex = ApexCommands.new { cli = cli, orgs = orgs, output = output },
    tags = TagsCommand.new(),
    diff = DiffCommands.new { cli = cli, orgs = orgs, lifecycle = self.lifecycle, view = opts.view or View.new() },
  }
end

return App
```

### Task 5.9: Switch over and delete the old wiring — GREEN

1. Replace `plugins/sf-neovim-dx/lua/sf_neovim_dx/init.lua` with:

```lua
---sf-neovim-dx — Salesforce CLI workflow: org selection, login, deploy/retrieve,
---anonymous Apex and org-vs-local CodeDiff.
local M = {}

---Build the plugin and map its keys. Safe to call again (e.g. after :Lazy reload).
---@param opts? table test seams only (see sf_neovim_dx.app); users pass nothing
---@return sf_neovim_dx.App
function M.setup(opts)
  local app = require('sf_neovim_dx.app').new(opts or {})
  require('sf_neovim_dx.keymaps').apply(app.commands)
  M.app = app
  return app
end

---Run `fn` once no Salesforce command or comparison is active.
---Editor setups use it to reload the plugin without tearing down running work.
function M.when_idle(fn) assert(M.app, 'sf_neovim_dx.setup() has not run').lifecycle:when_idle(fn) end

return M
```

2. Delete the old files:
   `git -C /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx rm -q lua/sf_neovim_dx/actions.lua lua/sf_neovim_dx/transfer.lua lua/sf_neovim_dx/apex.lua lua/sf_neovim_dx/lifecycle.lua lua/sf_neovim_dx/ui/terminal.lua lua/sf_neovim_dx/ui/output.lua`
3. Dotfiles `tests/nvim/reload_sf_neovim_dx.lua`: replace `plugin.lifecycle:begin()` with
   `plugin.app.lifecycle:begin()` and `plugin.lifecycle.pending` with `plugin.app.lifecycle.pending`.
4. No stale references:
   `grep -rnE "sf_neovim_dx\.(actions|transfer|apex|lifecycle|orgs|project|metadata|cli|ui\.|mirror)['\"]|reload_when_idle|lifecycle:adapter" /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx /mnt/FILES/Projects/dotfiles/nvim /mnt/FILES/Projects/dotfiles/tests`
   → no output.

Run **P** → `SF_NEOVIM_DX_TESTS_OK 18 files`. Run **F**, then **G** → `GATE_EXIT=0` with `SF_NEOVIM_DX_RELOAD_OK`
in the log.

**Manual smoke (user, real org, non-mutating keys only):** in a fresh Neovim, open a class in an sfdx project and
press `<leader>Fo` (picker lists orgs, the default has ✓), `<leader>F=` (CodeDiff tab with ORG/LOCAL winbars) and
`<leader>Fp` (deploy preview runs in the float). Do not press deploy/retrieve keys for this check.

**Checkpoint (user):** `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Commands, runners and composition root replace actions.lua"`

---

## Wave 6 — Style, docs, publish, bump the mirror

### Task 6.1: StyLua config in the plugin

Create `plugins/sf-neovim-dx/.stylua.toml` (same rules as the dotfiles, so the public repo formats identically):

```toml
column_width = 160
line_endings = "Unix"
indent_type = "Spaces"
indent_width = 2
quote_style = "AutoPreferSingle"
call_parentheses = "None"
collapse_simple_statement = "Always"
```

Run `cd /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx && ~/.local/share/nvim/mason/bin/stylua --check lua tests`
→ no output, exit 0.

### Task 6.2: Plugin README code-layout section

In `plugins/sf-neovim-dx/README.md` insert before the paragraph starting `` `gd` is not remapped``:

```markdown
## Code layout

| Path | Responsibility |
| --- | --- |
| `init.lua` | Public API: `setup()`, `when_idle(fn)` |
| `app.lua` | Composition root: builds services once and injects them into the commands |
| `keymaps.lua` | The `<leader>F` keys and `:SFDiffCancel` |
| `core/` | Class helper, active-work lifecycle, notifications, JSON and editor helpers |
| `sf/` | Salesforce domain: CLI process boundary, project paths, metadata types, orgs |
| `runners/` | Floating terminal and output split; both `run(argv, {cwd, on_exit})` |
| `commands/` | One class per key group: org, transfer, apex, tags, diff |
| `diff/` | Comparison session, scratch project, file/manifest strategies, CodeDiff view |
```

### Task 6.3: Dotfiles docs and skill reference

1. In dotfiles `README.md`, "Salesforce in Neovim" section, replace the two sentences starting
   `After publication and registration of the gitlink` (through `from the configured trusted origin only.`) with:

   ```markdown
   The bootstrap `stow` phase initializes the submodule and never replaces an existing checkout.
   `nvim/.config/nvim/lua/custom/plugin_mirror.lua` reloads local edits and fast-forwards a clean `main`
   from `rafaelsm993/sf-neovim-dx` (`scripts/update-plugin-mirror.py`), only while the plugin is idle.
   ```

2. Patch skill `linux-dotfiles-config` `references/neovim.md` (via `skill_manage`): replace the
   `sf_neovim_dx.diff.session retrieves into a private scratch sfdx project` wording with the new layout
   (`diff/session.lua` + `diff/scratch.lua` + `file_comparison`/`manifest_comparison` strategies) and add the line
   "The mirror updater is dotfiles code (`custom/plugin_mirror.lua`, `scripts/update-plugin-mirror.py`); the plugin
   exposes only `when_idle(fn)`."

Run **G** → `GATE_EXIT=0`; `git -C /mnt/FILES/Projects/dotfiles diff --check` → no output.

### Task 6.4: Publish and bump (user)

From `/mnt/FILES/Projects/dotfiles`, one command per step:

1. `git -C plugins/sf-neovim-dx add -A && git -C plugins/sf-neovim-dx commit -m "Add StyLua config and code layout docs"`
2. `git -C plugins/sf-neovim-dx push`
3. Stage the dotfiles side together with the new gitlink (only these paths):
   `git add plugins/sf-neovim-dx nvim/.config/nvim/lua/custom/plugin_mirror.lua nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua scripts/update-plugin-mirror.py tests/python/test_plugin_mirror.py tests/run_all.sh tests/nvim/test_sf_neovim_dx.lua tests/nvim/reload_sf_neovim_dx.lua README.md`
4. `git commit -m "Mirror the refactored sf-neovim-dx; move its updater into the dotfiles"`

**Agent verification:** `git -C plugins/sf-neovim-dx status --short --branch` → `## main...origin/main` and nothing
else; the SHA in `git ls-files -s plugins/sf-neovim-dx` equals `git -C plugins/sf-neovim-dx rev-parse HEAD`;
`python3 scripts/update-plugin-mirror.py plugins/sf-neovim-dx https://github.com/rafaelsm993/sf-neovim-dx.git 0` →
`current`.

---

## Test count ledger (plugin suite)

| After | Files | Change |
| --- | --- | --- |
| Baseline, Wave 0, Wave 1 | 11 | `test_setup` gains `when_idle`; `test_mirror.py` moves to the dotfiles |
| Wave 2 | 15 | + class, notify, json, editor |
| Wave 3 | 15 | orgs and project tests rewritten |
| Wave 4 | 17 | + scratch, comparison |
| Wave 5 | 18 | + diff_command |

Dotfiles Python suite: 171 → 172 tests (the mirror test moves into `tests/python`).

## Risks, tradeoffs, open questions

- **More files (15 → 26 Lua files).** Accepted because you asked for separated responsibilities; each new file has
  two or more consumers or is a heavy boundary (CLI, Node resolver, CodeDiff view). Kept together on purpose: snapshot
  helpers, the OAuth port probe and window decoration. Veto any split you find pointless before execution.
- **Public API change.** `setup()` now returns the `App` (`app.commands.org:login(...)`) instead of the old `Actions`
  object, and `require('sf_neovim_dx').lifecycle` becomes `.app.lifecycle`. The GitHub repo is empty until Wave 0, so
  there are no outside users and no compatibility shim is planned.
- **Small behaviour changes (all safer):** closing a comparison now always kills a running retrieve or resolver
  (`Session:close` absorbs `cancel`); a `packageDirectories` entry without a string `path` is now ignored in file diffs
  too (P6); the updater's lock and stamp files are renamed, so the first fetch after the upgrade skips the old 6-hour
  throttle once.
- **Hot reload during execution.** Open Neovim sessions reload each intermediate state; start them with
  `DOTFILES_MIRROR_UPDATE=0 nvim` until Wave 5 is green.
- **Real-org behaviour is covered only by the manual smoke in Task 5.9.** All automated tests use the fake CLI.
- **Open question — CI:** add a GitHub Actions workflow to the public repo (headless Neovim + the plugin suite; the
  manifest test also needs Node and `npm i -g @salesforce/cli`, about 1 minute)? Not in this plan unless you say yes.
- **Open question — history:** Wave 0 publishes the current code first, so GitHub shows the refactor as reviewable
  commits. If you prefer one clean "Initial release" of the refactored code, skip Wave 0 steps 3–8, run Waves 1–6
  without plugin commits (Wave 1's mirror checks then report `unborn`), and run Wave 0 at the end instead.
