# Review and repair of the Windows Neovim fixes (Yazi E685, SF project, Yazi hjkl)

> **Execution rules:**
> - Work inline, in order.
> - `./tests/run_all.sh` must be green before each hand-off.
> - The agent never commits, pushes or runs sudo. It lists the files and the user commits.
> - Label commands HOST / VM-PS (Windows PowerShell) / VM-FISH (fish in Windows Terminal or herdr).
> - Never use `git add -A`, `git stash` or `git checkout`. Leave `apps/vivaldi/look-and-feel/look-and-feel.json` alone.
> - TDD: every RED must fail for the stated reason before its GREEN.

**Goal:**
- Fix the cause of the Yazi E685 error instead of its symptom.
- Make the tramontina-sf LWC test setup reproducible on any machine: track it in tramontina-sf, and have the bootstrap
  run `npm ci` after cloning.
- Find out why Yazi's h/j/k/l don't move between folders on the VM.

**Architecture:**
- **Fix 1:** a small fish function, called from `config.fish` after MSYS2's own startup file, leaves exactly one
  `TEMP`/`TMP` pair (the Windows temp folder) for every program fish starts. The uncommitted Neovim workaround is
  deleted.
- **Fix 2:** the LWC test setup moves into tramontina-sf itself. The tests are already tracked there; the
  configuration, mocks and npm manifests become tracked too. One generic dotfiles change makes the bootstrap's repos
  step run `npm ci` in any repo it clones that has a `package-lock.json`.
- **Yazi hjkl:** diagnosis first, with a fixed test matrix, because no evidence exists yet.

**Tech stack:** fish 4 (MSYS2 build on the VM), Neovim 0.13, yazi.nvim, Salesforce CLI 2.16x, herdr 0.9.5, Python 3 plugin
`apps/herdr-worktree-setup`.

**Starting point (read 2026-12-30 23:58):**
- HOST: `/mnt/FILES/Projects/dotfiles` at `a54e216`.
  - Uncommitted: `config/editor/nvim/.config/nvim/lua/custom/config/options.lua`, the handoff's Neovim block, 26 lines
    added.
  - Untracked: `.hermes/plans/2026-12-30_windows-nvim-yazi-sf-handoff.md`.
- VM: dotfiles at `a54e216`, with two files already modified (`lazy-lock.json`, `fish_variables`).

---

## Decisions

| # | Decision | Source |
|---|---|---|
| A1 | Fix the duplicate TEMP/TMP in our fish `config.fish`, MSYS2 only: keep TEMP/TMP set to the Windows temp folder and drop the lowercase pair. **Delete the uncommitted Neovim block.** | user, 2026-12-30 |
| A2 | **Track the LWC test setup in tramontina-sf** (the user leads the team and approved it). This replaces the earlier "generate by hand with `sf project generate`": generated files would block the `git pull` that brings the tracked ones ("untracked working tree files would be overwritten"). | user, 2026-12-31 |
| A3 | **Everything local** goes into git: `sfdx-project.json`, `package.json`, `package-lock.json`, `.forceignore`, `.npmrc`, `.prettierrc`, `.prettierignore`, `eslint.config.js`, `jest.config.js`, `jest-mocks/`, `config/`. They stay out: `.husky/` (holds only husky's generated `_/`, no hook of yours), `.sf/` and `.sfdx/` (per-user default org), and `node_modules/`. | user, 2026-12-31 |
| A7 | Bootstrap: after the repos step clones (or finds) a repo with `package-lock.json` and no `node_modules`, it runs `npm ci` there. It's generic (no repo name in the public dotfiles), so the "no recipes" and "nothing private here" rules hold. | proposal, to execute |
| A4 | The Yazi item is "h/j/k/l in Yazi don't move between folders", on the **VM**. It is diagnosis-first: no fix code until Task Y1 names the failing setup. | user, 2026-12-30 |
| A6 | Delete the other session's handoff file. It is untracked, so a plain `rm` is enough (Task 0). | user, 2026-12-30 |
| A5 | **My addition:** the fish fix lives in `functions/__dotfiles_msys_temp.fish`, and `config.fish` calls it. It has one caller, but `config.fish` can't be sourced in tests (it loads CachyOS, mise and oh-my-posh), so the function is the test boundary. Veto it and the code goes inline, untested. | proposal |

## What the review found

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| R1 | The handoff fixed a symptom in Neovim only. The duplicates come from MSYS2's own fish startup file. | VM `/etc/fish/msys2.fish:100-105`: `set -e TMP; set -e TEMP; set -x tmp (cygpath -w "$ORIGINAL_TMP"); set -x temp (cygpath -w "$ORIGINAL_TEMP"); set -x TMP "/tmp"; set -x TEMP "/tmp"` | Every native program started from fish gets both pairs (nvim, herdr, node, sf, python). Fix it once in fish (A1). |
| R2 | The fix can't go in `conf.d/`. | fish reads `conf.d/*` first, then `/etc/fish/config.fish` (which runs `msys2.fish` at its line 17, seen in the VM's startup trace), then `~/.config/fish/config.fish`. | `msys2.fish` would add the lowercase pair back after a `conf.d` fix. The fix must run from `config.fish`. |
| R3 | The handoff's Neovim block has no test. | `tests/nvim/*.lua` has nothing for it; the block is gated on `has('win32')`, so the host suite never runs it. | Deleted per A1. The new fish function gets a test. |
| R4 | The handoff's "proposed follow-up: have the worktree hook copy them" already exists. | `apps/herdr-worktree-setup/rules.toml` copies 14 entries for `tramontina-sf`, including `sfdx-project.json` and `.forceignore`. `setup.py:47-48` skips entries the source lacks (`"(not in source)"`). | The worktree got only 2 files because the VM's main clone has only 2 (VM listing: `.git .github force-app manifest .forceignore .gitignore sfdx-project.json`). Fill the main clone (A2/A3), then rerun the plugin. |
| R5 | `sf project generate` recreates most of the toolchain, but not all of it (this is why A2 changed). | Compared the CLI's built-in template (`@salesforce/templates/lib/templates/project`) with HOST `/mnt/FILES/Projects/tramontina-sf`, read-only. Identical: `eslint.config.js`. Different: `package.json` (90 diff lines: newer versions, and HOST has `lint:lines`, a custom `lint`), `jest.config.js` (HOST adds `moduleNameMapper` for `lightning/navigation`, `c/formFieldKit` …), `.prettierrc`, `.prettierignore`, `.forceignore`, `config/project-scratch-def.json`. Not in the template at all: `jest-mocks/` (26 hand-made files), `.npmrc` (`allow-scripts=salesforce-app`). | Generated files give working lint, prettier and plain jest. Suites that rely on HOST's mappings and mocks fail on the VM unless A3 applies. |
| R6 | Yazi has no custom keys. | `config/terminal/yazi/.config/yazi/` contains only `yazi.toml` (image limits). The VM's `%APPDATA%\yazi\config` links to it. | h/j/k/l are Yazi defaults, so a config typo is ruled out. Likely causes (unproven): (a) in Neovim, the Yazi float opened while the terminal was in normal mode, so h/j/k/l move Neovim's cursor; (b) before Fix 1, E685 stopped the float from opening at all; (c) keys don't reach native `yazi.exe` inside herdr/ConPTY. Task Y1 tells these apart. |
| R8 | The tests are tracked; only the setup that runs them isn't. | `git ls-tree -r origin/main` has 40 `__tests__/` files, `origin/tickets/OSF-2274` has 45. `jest.config.js`, `package.json` and `jest-mocks` were never committed (`git log --all` on them is empty). The worktrees' copies are identical to the main checkout's (`diff -rq` clean). | Any fresh clone (CI, teammate, VM) has tests it can't run. Tracking the setup fixes that for everyone. |
| R9 | `origin/HEAD` points at `origin/production`, which no longer exists. | `git symbolic-ref refs/remotes/origin/HEAD` → `refs/remotes/origin/production`; `git branch -r` shows no `production`. | The setup branch starts from `origin/main`. |
| R7 | Over SSH, the VM can't follow the dotfiles' directory symlinks ("Permission denied"); `yazi.exe` from the WinGet links won't start either. | SSH probes this session. | Every VM check in this plan runs on the VM screen, not over SSH. |

---

## Task 0: remove the replaced handoff (HOST)

```bash
rm .hermes/plans/2026-12-30_windows-nvim-yazi-sf-handoff.md; git status --short .hermes/plans/
```
Expected: only this plan is listed (`?? .hermes/plans/2026-12-31_000031-windows-fixes-review.md`).

## Part 1: TEMP/TMP fixed at the source (HOST, about 15 min)

Baseline (HOST, repo root):
```bash
./tests/run_all.sh > "$TMPDIR/g.log" 2>&1; echo GATE_EXIT=$?; grep -aE '# pass|Ran [0-9]+|^OK|FAILED' "$TMPDIR/g.log"
```
Expected: `GATE_EXIT=0`, `# pass 87, fail 0`, `Ran 603 tests`, `OK (skipped=1)`. Record the counts if they differ.

### Task 1.1: remove the Neovim workaround

**File:** `config/editor/nvim/.config/nvim/lua/custom/config/options.lua`

Delete the whole block that starts at `-- MSYS2 fish hands native programs both TEMP/TMP (its own tmp) and temp/tmp (the`
and ends at the `end` that closes `if vim.fn.has 'win32' == 1 then … os_setenv(upper, keep) … end`, plus the blank
line after it. Use an editor or the patch tool; never `git checkout` (execution rules).

Verify:
```bash
git diff --stat -- config/editor/nvim/.config/nvim/lua/custom/config/options.lua
```
Expected: no output, so the file matches `HEAD` again.

### Task 1.2: failing test

**Create:** `tests/fish/test_msys_temp.fish`
```fish
# MSYS2's /etc/fish/msys2.fish exports TMP/TEMP=/tmp AND lowercase tmp/temp (the Windows folders).
# Windows ignores case, so native children get duplicate keys: Neovim's jobstart(env) fails with
# E685 duplicate key "TEMP" (Yazi in Neovim, VM 2026-12-30). One pair must remain: the Windows folder.
function fail -a why
    echo "FAIL msys-temp: $why"
    exit 1
end
function cygpath # stub: only `cygpath -u C:\…` is used
    string replace -a '\\' / -- $argv[2] | string replace -r '^C:' /c
end
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/functions/__dotfiles_msys_temp.fish

# Not MSYS2 (Linux): nothing changes.
set -e MSYSTEM
set -gx TEMP /tmp
set -gx temp 'C:\Users\u\AppData\Local\Temp'
__dotfiles_msys_temp
test "$TEMP" = /tmp; and set -q temp; or fail 'changed the environment outside MSYS2'

# MSYS2: TEMP/TMP become the Windows folder (as a /c/ path) and the lowercase pair is gone.
set -gx MSYSTEM MSYS
set -gx TMP /tmp
set -gx TEMP /tmp
set -gx tmp 'C:\Users\u\AppData\Local\Temp'
set -gx temp 'C:\Users\u\AppData\Local\Temp'
__dotfiles_msys_temp
set -q tmp; and fail 'lowercase tmp still set'
set -q temp; and fail 'lowercase temp still set'
test "$TEMP" = /c/Users/u/AppData/Local/Temp; or fail "TEMP=$TEMP"
test "$TMP" = /c/Users/u/AppData/Local/Temp; or fail "TMP=$TMP"
set -qx TEMP; and set -qx TMP; or fail 'TEMP/TMP no longer exported'

# MSYS2 without the lowercase pair (a nested fish): nothing to do, nothing breaks.
set -gx TEMP /c/Users/u/AppData/Local/Temp
__dotfiles_msys_temp
test "$TEMP" = /c/Users/u/AppData/Local/Temp; or fail 'second run changed TEMP'

# config.fish must call it (after /etc/fish/config.fish ran msys2.fish; conf.d would run too early).
string match -q '__dotfiles_msys_temp' -- (string trim < $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/config.fish)
or fail 'config.fish does not call __dotfiles_msys_temp'
echo DOTFILES_MSYS_TEMP_OK
```

**Modify:** `tests/run_all.sh`. After the line
`fish --no-config tests/fish/test_login.fish | grep -q DOTFILES_LOGIN_OK`, add:
```bash
fish --no-config tests/fish/test_msys_temp.fish | grep -q DOTFILES_MSYS_TEMP_OK
```
Before editing, check how the script reaches `DOTFILES_TEST_ROOT`: `grep -n DOTFILES_TEST_ROOT tests/run_all.sh`.
If it is exported only for some lines, add the same prefix the `test_fastfetch.fish` line uses.

Run (HOST):
```bash
DOTFILES_TEST_ROOT=$PWD fish --no-config tests/fish/test_msys_temp.fish
```
Expected RED: `source: Error encountered while sourcing file '…/functions/__dotfiles_msys_temp.fish'` (it doesn't
exist yet), then `fish: Unknown command: __dotfiles_msys_temp`, and no `DOTFILES_MSYS_TEMP_OK`.

### Task 1.3: the function and its caller

**Create:** `config/shell/fish/.config/fish/functions/__dotfiles_msys_temp.fish`
```fish
# MSYS2's /etc/fish/msys2.fish exports TMP/TEMP=/tmp plus lowercase tmp/temp (the Windows folders).
# Windows ignores case, so every native program started from here would get two TEMPs and two TMPs
# (Neovim: E685 duplicate key "TEMP" in Yazi). Keep one pair, the Windows folder: MSYS2 tools take
# the /c/ path, and MSYS2 converts TMP/TEMP to C:\… for native programs.
function __dotfiles_msys_temp
    set -q MSYSTEM; or return 0
    test -n "$temp"; and set -gx TEMP (cygpath -u $temp)
    test -n "$tmp"; and set -gx TMP (cygpath -u $tmp)
    set -e temp tmp
end
```

**Modify:** `config/shell/fish/.config/fish/config.fish`. Right after the vi-mode bind block (the line
`bind -M insert ctrl-e end-of-line`) and before `# CachyOS-specific config`, insert:
```fish

# MSYS2 (Windows): one TEMP/TMP pair for native programs. Here, not in conf.d: MSYS2's
# /etc/fish/config.fish runs after conf.d and would add the duplicates back.
__dotfiles_msys_temp
```

Run:
```bash
DOTFILES_TEST_ROOT=$PWD fish --no-config tests/fish/test_msys_temp.fish
fish -n config/shell/fish/.config/fish/config.fish config/shell/fish/.config/fish/functions/__dotfiles_msys_temp.fish; echo syntax=$?
```
Expected: `DOTFILES_MSYS_TEMP_OK`, then `syntax=0`.

Then the gate (baseline command). Expected: `GATE_EXIT=0` with the same fish and Python counts as the baseline.
`run_all.sh` lines are plain `grep -q` checks, so no count changes. Also expected: `DOTFILES_NVIM_TESTS_OK` still
passes, because the Neovim block was never tested.

If `tests/python/test_ssh_agent_env.py` or the verifier golden test reads `config.fish` and fails, read its assertion
first; only update it if it checks line positions.

Hand-off, files to commit (HOST):
```
git add config/shell/fish/.config/fish/functions/__dotfiles_msys_temp.fish config/shell/fish/.config/fish/config.fish tests/fish/test_msys_temp.fish tests/run_all.sh
```
Add this plan to the commit if the user wants it in history: `.hermes/plans/2026-12-31_000031-windows-fixes-review.md`.

### Task 1.4: VM check (after the user pushes)

**VM-FISH:**
```fish
git -C ~/Projects/dotfiles pull --ff-only
```
Then close every Windows Terminal window, open the "Fish (dotfiles)" profile, and run:
```fish
env | string match -ri '^te?mp='
```
Expected: exactly two lines, `TEMP=/c/Users/user/AppData/Local/Temp` and `TMP=/c/Users/user/AppData/Local/Temp`. No
lowercase lines.

Then:
```fish
herdr server stop; herdr
```
In a herdr pane, run `nvim .`, then press `<Space>-`. Expected: the Yazi float opens with no `E685`.
`:lua print(vim.env.TEMP)` prints `C:\Users\user\AppData\Local\Temp`. The agent takes a screenshot (`virsh screenshot`)
and looks at it.

---

## Part 2: the LWC test setup tracked in tramontina-sf (about 30 min)

**Repo:** `/mnt/FILES/Projects/tramontina-sf` (HOST). The user creates branches and commits; the agent proposes the
commands and runs only the checks.

### Task 2.1: branch and whitelist (user creates the branch)

**HOST:**
```bash
cd /mnt/FILES/Projects/tramontina-sf
git fetch origin
git worktree add ../tramontina-sf-worktrees/lwc-test-setup -b chore/lwc-test-setup origin/main
cd ../tramontina-sf-worktrees/lwc-test-setup
```
Expected: `Preparing worktree (new branch 'chore/lwc-test-setup')`.

The herdr plugin isn't involved, because this worktree is made by plain git, so copy the files by hand from the main
checkout:
```bash
src=/mnt/FILES/Projects/tramontina-sf
cp -r $src/{sfdx-project.json,package.json,package-lock.json,.forceignore,.npmrc,.prettierrc,.prettierignore,eslint.config.js,jest.config.js,jest-mocks,config} .
```

**Modify:** `.gitignore`. Append these lines after `!/.github/copilot-instructions.md`:
```
# LWC test setup: SFDX project, npm, Jest (+ mocks of org-only bundles), lint and format.
# Per-user org config (.sf/, .sfdx/), node_modules/ and husky's generated .husky/_ stay ignored.
!/sfdx-project.json
!/package.json
!/package-lock.json
!/.forceignore
!/.npmrc
!/.prettierrc
!/.prettierignore
!/eslint.config.js
!/jest.config.js
!/jest-mocks
!/config
```

Verify:
```bash
git status --short --untracked-files=all | wc -l; git status --short | sort
git check-ignore -q node_modules .sf .sfdx .husky && echo still-ignored
```
Expected:
- the count is 37: 9 single files, 26 in `jest-mocks/`, 1 in `config/`, and the modified `.gitignore`;
- the sorted list shows ` M .gitignore` and `??` for the 11 entries;
- `still-ignored`.

### Task 2.2: prove a fresh clone runs the tests (before any commit)

Install and run in this worktree first:
```bash
npm ci; echo npm=$?
npx jest --listTests | wc -l
npm run test:unit 2>&1 | tee "$TMPDIR/jest-setup.log" | tail -6
grep -c "Cannot find module" "$TMPDIR/jest-setup.log"
```
Expected:
- `npm=0`;
- 40 test files, the same as `git ls-tree -r origin/main --name-only | grep -c '__tests__/'`;
- a `Tests:` summary;
- `0` "Cannot find module" lines, which proves the mocks and mappings resolve.

Record the pass/fail numbers. Failures must also fail with HOST's untracked setup on the same commit; the files are
identical (R8), so any new failure means a file was missed.

Then the real reproducibility proof, a clone that sees only what git has. It needs the commit from Task 2.3, so run it
after that commit and before pushing:
```bash
rm -rf "$TMPDIR/fresh" && git clone -q -b chore/lwc-test-setup /mnt/FILES/Projects/tramontina-sf "$TMPDIR/fresh"
cd "$TMPDIR/fresh" && npm ci >/dev/null && npm run test:unit 2>&1 | tail -6; cd -
```
Expected: the same `Tests:` line as above.

### Task 2.3: user commits and pushes

```bash
git add .gitignore sfdx-project.json package.json package-lock.json .forceignore .npmrc .prettierrc .prettierignore eslint.config.js jest.config.js jest-mocks config
```
The user writes the commit message, runs the fresh-clone proof from Task 2.2, then pushes and opens the PR into `main`.

### Task 2.4: existing checkouts take the tracked files (after the PR is merged into main)

Every existing checkout holds untracked copies of these files, so `git merge`/`git pull` would stop with "untracked
working tree files would be overwritten". They are identical to the committed ones (R8), so delete them first.

**HOST**, for each checkout: the main clone and every worktree from `git worktree list`.
```bash
for w in $(git -C /mnt/FILES/Projects/tramontina-sf worktree list --porcelain | awk '/^worktree/{print $2}'); do
  git -C $w diff --quiet || { echo "$w has uncommitted changes, skipped"; continue; }
  (cd $w && rm -rf sfdx-project.json package.json package-lock.json .forceignore .npmrc .prettierrc .prettierignore eslint.config.js jest.config.js jest-mocks config && git merge --no-edit origin/main) || echo "$w: merge needs a hand"
done
```
Expected: one merge result per checkout and no "would be overwritten". `node_modules` links survive, because they are
ignored.

**VM-FISH**, in the main clone and in `tickets-OSF-2274` (each holds only the two files the handoff copied in):
```fish
for w in ~/Projects/tramontina-sf ~/Projects/tramontina-sf-worktrees/tickets-OSF-2274
    rm -f $w/sfdx-project.json $w/.forceignore; and git -C $w pull --ff-only; or git -C $w merge --no-edit origin/main
end
cd ~/Projects/tramontina-sf; and npm ci
```
Expected: both checkouts list the tracked files, and `npm ci` exits 0. Then `<Space>Fl` in Neovim on
`manifest\package.xml` opens the login picker (screenshot).

---

## Part 2b: the bootstrap prepares cloned npm projects (dotfiles, HOST, about 15 min)

### Task 2.5: failing test

**Modify:** `tests/python/test_github_repos.py`.

1. In `class Cmd.__call__`, extend the `git clone` branch so a fake repo can carry a lockfile. Replace
   ```python
            else:
                Path(argv[3], '.git').mkdir(parents=True)
   ```
   with
   ```python
            else:
                Path(argv[3], '.git').mkdir(parents=True)
                if name in self.npm:
                    Path(argv[3], 'package-lock.json').write_text('{}')
   ```
2. In `Cmd.__init__`, add the parameter `npm=()`, and add the line `self.npm, self.cwds = set(npm), []`.
3. At the top of `__call__`, after `self.calls.append(argv)`, add `self.cwds.append(kwargs.get('cwd'))`.
4. Add to `class Flow`:
   ```python
    def test_a_cloned_npm_project_gets_its_dependencies(self):
        # tramontina-sf's LWC tests need node_modules; a lockfile means `npm ci` reproduces it exactly.
        self.remember.write_text('me/work\nme/journal\n')
        cmd = Cmd(npm=('me/work',))
        self.assertEqual(self.run_flow(cmd), 0)
        installs = [(c, d) for c, d in zip(cmd.calls, cmd.cwds) if c[:2] == ['npm', 'ci']]
        self.assertEqual(installs, [(['npm', 'ci'], str(self.root / 'work'))])   # journal has no lockfile

    def test_an_npm_project_with_node_modules_is_left_alone(self):
        (self.root / 'work/.git').mkdir(parents=True)
        (self.root / 'work/package-lock.json').write_text('{}')
        (self.root / 'work/node_modules').mkdir()
        self.remember.write_text('me/work\n')
        cmd = Cmd()
        self.assertEqual(self.run_flow(cmd), 0)
        self.assertNotIn(['npm', 'ci'], cmd.calls)
   ```

Run:
```bash
(cd tests/python && python3 -B -m unittest test_github_repos.Flow.test_a_cloned_npm_project_gets_its_dependencies test_github_repos.Flow.test_an_npm_project_with_node_modules_is_left_alone 2>&1 | tail -3)
```
Expected RED: `AssertionError: Lists differ: [] != [(['npm', 'ci'], …work')]` and `FAILED (failures=1)`. The second
test already passes; it guards the GREEN.

### Task 2.6: GREEN

**Modify:** `scripts/bootstrap/github_repos.py`, function `_clone`. Replace the whole function with:
```python
def _clone(cmd, root, name):
    folder = root / name.split('/')[1]
    if (folder / '.git').is_dir():
        print(f'  ok {name} already at {folder}')
    else:
        print(f'==> cloning {name}')
        if cmd(['git', 'clone', f'git@github.com:{name}.git', str(folder)]).returncode != 0:
            return None
    # A lockfile pins the dependencies (tramontina-sf: Jest, mocks' runtime, lint): install them exactly,
    # once. node_modules present = done, also when it is a worktree link to the main clone.
    if (folder / 'package-lock.json').is_file() and not (folder / 'node_modules').exists():
        print(f'==> npm ci in {folder}')
        if cmd(['npm', 'ci'], cwd=str(folder)).returncode != 0:
            print(f'  npm ci failed in {folder}: run it there by hand, then ./bootstrap.sh --resume')
            return None
    return folder
```
A failed `npm ci` returns `None`, so the repo counts as a failure to retry, the same as a failed clone
(`test_failed_clone_of_a_remembered_repo_is_a_failure_to_retry`).

Run `(cd tests/python && python3 -B -m unittest test_github_repos)`. Expected: `OK`. Then the full gate (Part 1's
baseline command): `GATE_EXIT=0`, Python +2.

### Task 2.7: the worktree rules after the merge

`apps/herdr-worktree-setup/rules.toml` keeps its copy list until every active branch has merged `main`. Old branches
still need the copies, and files that already exist in a worktree always win, so the tracked files are never
overwritten.

Follow-up, not in this plan: once `git branch -r --no-merged origin/main` lists no active ticket branch, shrink
`copy` to `[".sf/config.json", ".sfdx/sfdx-config.json"]`, with a RED test in `tests/python/test_herdr_worktree_setup.py`.

Hand-off (dotfiles, HOST):
```
git add scripts/bootstrap/github_repos.py tests/python/test_github_repos.py
```

---

## Part 3: Yazi h/j/k/l on the VM (diagnosis only, about 10 min, after Task 1.4)

No code until this table is filled. Each row starts in a new tab, on the VM screen, from `~/Projects/dotfiles`
(it has folders to move between). For each row:
- press `j` twice, then `l`, then `h`;
- record whether the selection moves and whether `l` enters the folder;
- take a screenshot after the `j j`.

### Task Y1: test matrix

| Row | Where | How to start | If it fails, what it means |
|---|---|---|---|
| 1 | Windows Terminal, "Fish (dotfiles)" | `yazi` | keys don't reach native `yazi.exe` from MSYS2 fish |
| 2 | Windows Terminal, "Windows PowerShell" | `yazi` | a Yazi-on-Windows problem, not fish |
| 3 | herdr pane | `yazi` | herdr/ConPTY key passing |
| 4 | herdr pane, Neovim | `nvim .` then `<Space>-` | only inside Neovim's terminal |
| 5 | as row 4, then press `i` before `j j` | | the float opened in normal mode: h/j/k/l moved Neovim's cursor (R6a) |

**Stop/go:**
- Rows 1-3 pass, row 4 fails, row 5 passes: cause R6a. Write a follow-up TDD task: a `tests/nvim/test_yazi.lua` check
  that the Yazi buffer is in terminal mode (`vim.api.nvim_get_mode().mode == 't'`) after `:Yazi`, then the fix in
  `config/editor/nvim/.config/nvim/lua/custom/plugins/yazi.lua`. Find out first which autocmd or plugin leaves normal
  mode, by reading the `TermOpen` handlers: `:verbose autocmd TermOpen`.
- Row 1 or 3 fails while row 2 passes: record the key bytes Yazi gets (Yazi's debug log:
  `$env:YAZI_LOG='debug'; yazi`, log in `%APPDATA%\yazi\state\yazi.log`). Then plan the fix in the shell or herdr
  layer.
- Every row passes: Fix 1 already solved it (R6b, E685 stopped the float opening). Close the item.

Report the filled table to the user before any code.

---

## Risks, tradeoffs, open questions

- **MSYS2 tools now use the Windows temp folder.** TEMP/TMP point at `/c/Users/user/AppData/Local/Temp` instead of
  `/tmp`, for MSYS2 tools too. MSYS2 handles that path, and `$TMPDIR` (which most Unix tools read first) is
  untouched. A tool that hard-codes `/tmp` still uses `C:\msys64\tmp`.
- **Fix 1 doesn't cover programs started without fish.** Programs started without fish (Explorer, PowerShell profile)
  never had duplicates. The deleted Neovim block covered them, but there was nothing to cover.
- **Tracked mocks can go stale.** The mocks are copies of org-only bundles from PREPROD; when PREPROD changes, someone
  refreshes them in a normal PR. `jest.config.js` already warns never to mock a bundle that exists in `force-app`.
- **Failing tests become visible to the team.** Any pre-existing failures become visible to everyone. There is no CI
  workflow (`.github/` has no `workflows/`), so nothing goes red; adding a CI test job is a separate decision.
- **`npm ci` needs Node on PATH during the repos step.** On Windows it comes from mise; the bootstrap's `npm` and
  `sfplugins` steps already rely on it.
- **Open:** a GitHub Actions job running `npm ci && npm run test:unit` on PRs into `main`. Now possible, not planned.
- **Not in scope:** the VM's modified `lazy-lock.json` and `fish_variables`. Both are tracked files that change on
  their own, and they don't block `git pull --ff-only`.
