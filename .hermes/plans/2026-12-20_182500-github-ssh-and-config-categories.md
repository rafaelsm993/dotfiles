# GitHub over SSH in the bootstrap + grouping the config packages into categories — Implementation Plan

> **Execution rules.**
> - The agent never commits, pushes, runs `sudo`, or reads or prints private key material. Steps that touch the private key are **user steps**.
> - Never `git add -A`, `git stash` or `git checkout` in `/mnt/FILES/Projects/dotfiles`.
> - Every step says **where** it runs: **host** (this PC) or **VM** (`cachyos`, `user@192.168.122.110`).
> - TDD per task: write the test, see it fail, implement, see it pass. The gate is `./tests/run_all.sh`, never bare `fish tests/run.fish`; five tests fail outside the gate's isolated HOME.
> - Decisions D1 and D2 are settled (see the end of the plan).

**Goal:** A fresh install clones the private projects and can push without any web/device login, using one passphrase-protected SSH key kept on the FILES drive. The ~25 config folders at the repo root are grouped into a few category folders.

**Architecture:**
- **Part A:**
  - The `git` phase restores `~/.ssh/id_ed25519_github` from `<FILES>/Backups/ssh/`, adds GitHub's published host keys, enables the systemd user `ssh-agent.socket`, and sets `url."git@github.com:".pushInsteadOf https://github.com/`.
  - A new stow package `ssh` links `~/.ssh/config` (key per host, `AddKeysToAgent yes`), so the passphrase is typed once per login.
  - The `projects` phase clones with `git clone git@github.com:<owner>/<repo>.git` and no longer needs `gh`.
- **Part B:** every stow package moves to `config/<category>/<package>`. The `stow` phase uses `--dir=config/<category>`. The five scripts that find the repo by counting `dirname` levels instead walk up to `bootstrap.fish`.

**Stack:** fish bootstrap (`scripts/bootstrap/`), GNU Stow 2.4, OpenSSH 10.6 (`ssh-agent.socket` ships in `openssh`), git, `tests/run_all.sh` gate, libvirt VM `cachyos`.

---

## Current context (probed 2026-12-20 18:20, read-only)

- **Why web login hurts:** `scripts/bootstrap/phases/projects.fish` refuses to run without `gh auth token` and clones with `gh repo clone`. `docs/FRESH-INSTALL-DESKTOP.md` Step 6 and `README.md` line 55 tell you to run `gh auth login && gh auth setup-git`, the device flow that is flaky on fresh installs (skill notes: "Press Enter" trap, timeouts).
- **Host state:**
  - `gh auth token` → rc 1 (gh is not logged in).
  - Global git `credential.helper store` (a plaintext `~/.git-credentials` from older work; left alone).
  - `origin` of the dotfiles is `https://github.com/rafaelsm993/dotfiles.git`.
  - `~/.ssh/id_ed25519` (created today, has a passphrase, comment `user@host`) is the VM login key and is **not** on GitHub (`ssh -T git@github.com` → `Permission denied (publickey)`). The plan uses a **separate** GitHub key so the VM key stays a VM key.
- **Agent:** `ssh-agent.socket` (user unit from `openssh`) listens on `%t/ssh-agent.socket` = `/run/user/1000/ssh-agent.socket`. It was started by hand today, not enabled.
- **Packages:** `github-cli` and `openssh` are in `scripts/packages.txt` (lines 17, 21). `gh` stays installed for PR work; the bootstrap just stops depending on it.
- **Bootstrap facts:**
  - The phase order puts `git` (in `scripts/bootstrap/phases/shell.fish`, `function phase_git`) before `projects`.
  - `drive_mount` (`scripts/bootstrap/phases/storage.fish`) echoes the FILES mount or nothing.
  - `run CMD` prints `would run: CMD` in `--dry-run`.
  - Dry runs must not FAIL on state an earlier phase would create; they log instead.
  - `tests/run_all.sh` line 14 stubs `gh` (`auth token` succeeds) and line 15 stubs `mountpoint` (always "not mounted").
- **Projects:** `scripts/projects.txt` lists 7 repos, all `rafaelsm993/*`. Tests that assert the clone command:
  - `tests/test_bootstrap.fish` → `test_projects_restores_bruno_from_the_dedicated_repo` (line ~138)
  - `test_projects_clones_sf_neovim_dx_next_to_dotfiles` (line ~228)
- **GitHub's published SSH host keys** (`https://api.github.com/meta` → `ssh_keys`, fetched 2026-12-20; also documented at docs.github.com "GitHub's SSH key fingerprints"): see Task A3.
- **VM:**
  - The stand-in FILES disk is mounted at `/mnt/FILES`. `/mnt/FILES/Projects` has dotfiles, apis-collection, obisidian-journal, tauri-app and tramontina-cgapp, but **not** sf-neovim-dx or tramontina-sf, so a real `projects` run there performs two genuine SSH clones.
  - Agent SSH to the VM needs `export SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket` (the host key is passphrase-protected and loaded in that agent).
- **Root layout today:**
  - 22 stow packages: `bruno fastfetch fish flameshot gtk hardware-hubs herdr hermes-live hypr keymap-sheet mangohud mise noctalia nvim obs qt6ct screen-themes uwsm vivaldi wallpapers wezterm yazi`.
  - Non-package dirs: `apps docs integrations scripts tests`.
  - Files: `bootstrap.fish bootstrap.sh README.md .stowrc`.
  - Tracked text references of the form `<pkg>/.config|.local`: 45 lines in 24 files (`git grep`, excluding `.hermes/`).
  - Scripts that locate the repo by counting `dirname` levels: `keymap-sheet/.local/bin/dotfiles-keymaps`, `screen-themes/.local/bin/dotfiles-lock`, `screen-themes/.local/bin/dotfiles-screen-theme`, `vivaldi/.local/bin/dotfiles-vivaldi-look`, `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua`.
  - The enabled `dotfiles-vivaldi-look.timer` wants-link points at the absolute repo path `…/dotfiles/vivaldi/.config/systemd/user/…`.

## Commands

- **G (gate, host):** `cd /mnt/FILES/Projects/dotfiles && ./tests/run_all.sh > "$TMPDIR/gate.log" 2>&1; echo GATE_EXIT=$?; grep -aoE 'Ran [0-9]+ tests|# pass [0-9]+, fail [0-9]+|^FAIL.*' "$TMPDIR/gate.log"`
  - Baseline: `GATE_EXIT=0`, `Ran 203 tests`, `# pass 38, fail 0`.

---

# Part A — GitHub over SSH, no web login

## A0 (user, host, once ever): create the GitHub key and keep it on FILES

1. `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_github -C "rafaelsm993 github (dotfiles)"`
   - Set a passphrase; the file is copied to FILES, so it must be encrypted.
   - Expected: `Your identification has been saved in /home/user/.ssh/id_ed25519_github`.
2. Open `https://github.com/settings/ssh/new` in Vivaldi on this PC. Use title `dotfiles`, key type *Authentication Key*, and paste the output of `cat ~/.ssh/id_ed25519_github.pub`. This is a normal browser page on a working PC, not the device flow, and is done once.
3. `install -d -m 700 /mnt/FILES/Backups/ssh && install -m 600 ~/.ssh/id_ed25519_github /mnt/FILES/Backups/ssh/ && install -m 644 ~/.ssh/id_ed25519_github.pub /mnt/FILES/Backups/ssh/`
   - Expected: no output. `ls -la /mnt/FILES/Backups/ssh` shows `-rw-------` and `-rw-r--r--`.
4. `env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh-add ~/.ssh/id_ed25519_github`
   - Type the passphrase → `Identity added: …`.
5. `env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh -i ~/.ssh/id_ed25519_github -T git@github.com`
   - Expected: `Hi rafaelsm993! You've successfully authenticated, but GitHub does not provide shell access.`

## A1: tests — RED

**Modify `tests/run_all.sh`:** delete line 14, which stubs `gh`:

```sh
printf '%s\n' '#!/bin/sh' '[ "$*" = "auth token" ]' > "$t/bin/gh"
```

The suite must now pass without any gh login. The real `gh` on the host is not logged in (rc 1), so leftover gh dependencies fail loudly.

**Modify `tests/test_bootstrap.fish`.**

(a) In `test_projects_restores_bruno_from_the_dedicated_repo`, replace

```fish
    if not string match -q -- '*gh repo clone rafaelsm993/apis-collection */Projects/apis-collection' $out
```

with

```fish
    if not string match -q -- '*git clone git@github.com:rafaelsm993/apis-collection.git */Projects/apis-collection' $out
```

(b) In `test_projects_clones_sf_neovim_dx_next_to_dotfiles`, replace

```fish
    if not string match -q -- '*gh repo clone rafaelsm993/sf-neovim-dx */Projects/sf-neovim-dx' $out
```

with

```fish
    if not string match -q -- '*git clone git@github.com:rafaelsm993/sf-neovim-dx.git */Projects/sf-neovim-dx' $out
```

(c) Append these tests at the end of the file:

```fish
function test_projects_clone_over_ssh_without_gh_login
    set -l out (_boot --dry-run --profile desktop --only projects)
    assert_contains 'Phase: projects' $out; or return 1
    if string match -q -- '*gh auth*' $out; or string match -q -- '*gh repo clone*' $out
        echo '    projects still depends on a gh web login'
        return 1
    end
    assert_contains 'id_ed25519_github' $out
end

function test_git_phase_restores_github_ssh_key_from_the_drive
    set -l backup (mktemp -d -t dotfiles-ssh.XXXXXXXX)
    echo fixture >$backup/id_ed25519_github
    echo fixture-pub >$backup/id_ed25519_github.pub
    set -l out (env DOTFILES_SSH_BACKUP=$backup fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only git 2>&1)
    rm -rf $backup
    assert_contains "install -D -m 600 $backup/id_ed25519_github $HOME/.ssh/id_ed25519_github" $out; or return 1
    assert_contains "install -m 644 $backup/id_ed25519_github.pub $HOME/.ssh/id_ed25519_github.pub" $out; or return 1
    assert_contains "would add GitHub's published host keys" $out; or return 1
    assert_contains 'git config --global url.git@github.com:.pushInsteadOf https://github.com/' $out; or return 1
    assert_contains 'systemctl --user enable --now ssh-agent.socket' $out
end

function test_git_phase_explains_a_missing_github_key
    set -l out (_boot --dry-run --profile desktop --only git)
    assert_contains 'no GitHub SSH key' $out; or return 1
    assert_contains 'Backups/ssh' $out
end

function test_ssh_config_is_stowed_on_both_profiles
    for profile in wsl desktop
        set -l out (_boot --dry-run --profile $profile --only stow)
        assert_contains 'stowed ssh' $out; or return 1
    end
    grep -Fxq '    IdentityFile ~/.ssh/id_ed25519_github' $REPO_ROOT/ssh/.ssh/config
end

function test_github_known_hosts_are_the_published_keys
    set -l file $REPO_ROOT/scripts/github-known-hosts
    assert_eq 3 (read_list $file | count); or return 1
    for line in (read_list $file)
        string match -q 'github.com *' -- $line; or return 1
    end
end
```

Run **G**. Expected RED: `# pass 38, fail 7`:
- the 2 edited clone tests;
- 5 new ones: projects still says `gh`, there is no key restore, no message, no `ssh` package, no host-key file.

## A2: the `ssh` stow package

**Create `ssh/.ssh/config`:**

```text
# GitHub over SSH with the dotfiles key (restored by the bootstrap git phase from
# <FILES>/Backups/ssh). The passphrase is asked once per login: the user ssh-agent
# (ssh-agent.socket, SSH_AUTH_SOCK in ~/.config/uwsm/env) keeps the key.
Host github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_github
    IdentitiesOnly yes
    AddKeysToAgent yes
```

**Modify `scripts/bootstrap/profiles.fish`:** add `ssh` to both `STOW_PACKAGES` lines.
- WSL: `set -g STOW_PACKAGES fish nvim fastfetch mise herdr yazi hermes-live ssh`
- Desktop: insert `ssh` after `hermes-live`; the rest of the line is unchanged.

**Modify `uwsm/.config/uwsm/env`:** add after the `PATH` block:

```sh
# The user ssh-agent (ssh-agent.socket, enabled by the bootstrap git phase): every
# terminal and git GUI shares one agent, so the GitHub key passphrase is typed once.
export SSH_AUTH_SOCK="$XDG_RUNTIME_DIR/ssh-agent.socket"
```

## A3: GitHub's host keys as repo data

**Create `scripts/github-known-hosts`:**

```text
# GitHub's published SSH host keys (https://api.github.com/meta "ssh_keys",
# docs.github.com: "GitHub's SSH key fingerprints"). Fetched 2026-12-20.
# Added to ~/.ssh/known_hosts by the git phase, so the first clone never asks to trust a key.
github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl
github.com ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBEmKSENjQEezOmxkZMy7opKgwFB9nkt5YRrYMjNuG5N87uRgg6CLrbo5wAdT/y6v0mKV0U2w0WZ2YB/++Tpockg=
github.com ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQCj7ndNxQowgcQnjshcLrqPEiiphnt+VTTvDP6mHBL9j1aNUkY4Ue1gvwnGLVlOhGeYrnZaMgRK6+PKCUXaDbC7qtbW8gIkhL7aGCsOr/C56SJMy/BCZfxd1nWzAOxSDPgVsmerOBYfNqltV9/hWCqBywINIR+5dIg6JTJ72pcEpEjcYgXkE2YEFXV1JHnsKgbLWNlhScqb2UmyRkQyytRLtL+38TGxkxCflmO+5Z8CSSNY7GidjMIZ7Q4zMjA2n1nGrlTDkzwDCsw+wqFPGQA179cnfGWOWRVruj16z6XyvxvjJwbz0wQZ75XK5tKSb7FNyeIEs4TT4jk+S4dhPeAUC5y+bDYirYgM4GC7uEnztnZyaVWQ7B381AK4Qdrwt51ZqExKbQpTUNn+EjqoTwvqNj4kqx5QUCI0ThS/YkOxJCXmPUWZbhjpCg56i+2aB6CmK2JGhn57K5mj0MNdBXA4/WnwH6XoPWJzK5Nyu2zB3nAZp+S5hpQs+p1vN1/wsjk=
```

Cross-check before saving (host): `ssh-keygen -lf scripts/github-known-hosts`. Expected fingerprints:
- `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU` (ED25519)
- `SHA256:p2QAMXNIC1TJYWeIOttrVc98/R1BUFWu3/LiyKgUfQM` (ECDSA)
- `SHA256:uNiVztksCsDhcc0u9e8BujQXVUpKZIDTMczCvj3tD2s` (RSA)

These are GitHub's documented fingerprints. If any differs, stop and report; never "fix" a host key.

## A4: `git` phase — restore the key, host keys, agent, push over SSH

**Modify `scripts/bootstrap/phases/shell.fish`:** in `function phase_git`, add `github_ssh` as the first line after `log_info "Phase: git config"`. Append this new function to the end of the file:

```fish
# GitHub over SSH, no web login: the key comes from the FILES drive (encrypted with
# a passphrase), pushes to https remotes go over SSH, and the user ssh-agent asks
# for the passphrase once per login.
function github_ssh
    set -l name id_ed25519_github
    set -l key $HOME/.ssh/$name
    set -l backup
    set -l mnt (drive_mount)
    test -n "$mnt"; and set backup $mnt/Backups/ssh
    set -q DOTFILES_SSH_BACKUP; and set backup $DOTFILES_SSH_BACKUP

    if test -f $key
        log_skip "GitHub SSH key present: $key"
    else if test -n "$backup"; and test -f $backup/$name
        run install -D -m 600 $backup/$name $key; or return 1
        run install -m 644 $backup/$name.pub $key.pub; or return 1
        run chmod 700 $HOME/.ssh
        log_ok "GitHub SSH key restored from $backup"
    else
        log_warn "no GitHub SSH key: put $name and $name.pub in <FILES>/Backups/ssh (docs/FRESH-INSTALL-DESKTOP.md, 'GitHub key'), then re-run --only git"
    end

    set -l known $HOME/.ssh/known_hosts
    if test -f $known; and ssh-keygen -F github.com -f $known >/dev/null 2>&1
        log_skip "github.com host keys already known"
    else if test $DOTFILES_DRY_RUN -eq 1
        log_info "would add GitHub's published host keys to $known"
    else
        mkdir -p $HOME/.ssh; and chmod 700 $HOME/.ssh
        read_list $REPO_ROOT/scripts/github-known-hosts >>$known
        log_ok "added GitHub's published host keys to $known"
    end

    # Fetch public repos over https; push everything to GitHub over SSH.
    run git config --global url.git@github.com:.pushInsteadOf https://github.com/
    if test $PROFILE = desktop
        run systemctl --user enable --now ssh-agent.socket
        # This run (before the next login) must use the agent too.
        set -q SSH_AUTH_SOCK; or set -gx SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket
    end
    return 0
end
```

Lint: `fish --no-execute scripts/bootstrap/phases/shell.fish` → no output.

## A5: `projects` phase — clone over SSH

**Modify `scripts/bootstrap/phases/projects.fish`.**

(a) Replace the whole block from `if not have gh` down to the `end` that closes the `gh auth token` check (lines 4–13) with:

```fish
    # Private repos clone over SSH with the key the git phase restored; no web login.
    set -l key $HOME/.ssh/id_ed25519_github
    if not test -f $key
        if test $DOTFILES_DRY_RUN -eq 1
            log_warn "no GitHub SSH key yet ($key) - the git phase restores it from the FILES drive"
        else
            log_error "no GitHub SSH key ($key) - run: ./bootstrap.fish --only git (see docs/FRESH-INSTALL-DESKTOP.md, 'GitHub key')"
            return 1
        end
    end
```

(b) Replace `else if not run retry 3 gh repo clone $repo $dir` with:

```fish
        else if not run retry 3 git clone git@github.com:$repo.git $dir
```

**Modify `scripts/projects.txt` line 2:** `# drive is mounted, else ~/Projects (needs: gh auth login).` → `# drive is mounted, else ~/Projects (needs the GitHub SSH key the git phase restores).`

**Modify `scripts/bootstrap/run.fish`:** replace the next-steps line `echo "  - Projects: gh auth login && gh auth setup-git, then ./bootstrap.fish --only projects"` with:

```fish
        echo "  - Projects: ./bootstrap.fish --only projects (asks the GitHub key passphrase once)"
```

Run **G** → `GATE_EXIT=0`, `# pass 43, fail 0` (38 + 5 new), `Ran 203 tests`.

## A6: docs

- **`docs/FRESH-INSTALL-DESKTOP.md`, Step 6:** replace the two lines `gh auth login` / `gh auth setup-git` with nothing. Keep `./bootstrap.fish --only projects`. Insert this paragraph below the code block:

```markdown
No web login: the `git` phase restored `~/.ssh/id_ed25519_github` from `<FILES>/Backups/ssh`.
The first clone asks for the key's passphrase once; the user ssh-agent keeps it until logout.
Pushes to `https://github.com/...` remotes go over SSH automatically (`pushInsteadOf`).

**GitHub key (once ever, on a working machine):** `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_github`
(with a passphrase), add the `.pub` at https://github.com/settings/ssh/new, then copy both files to
`/mnt/FILES/Backups/ssh/` (folder 700, key 600). `gh` stays installed for PR work; `gh auth login`
is optional and no longer needed by the bootstrap.
```

- **`README.md` line 55:** replace `gh auth login && gh auth setup-git` with `# GitHub over SSH: key restored from <FILES>/Backups/ssh by the git phase (see docs/FRESH-INSTALL-DESKTOP.md)`.

Run **G** → `GATE_EXIT=0`. `git diff --check` → no output.

## A7 (agent, host): apply on this PC

Run after A0.
1. `cd /mnt/FILES/Projects/dotfiles && stow -n -v --target=/home/user ssh`
   - Expected: `LINK: .ssh/config => …`, and no `CONFLICT`.
2. `stow -v --target=/home/user ssh && fish bootstrap.fish --profile desktop --only git < /dev/null 2>&1 | grep -E 'GitHub|github|pushInsteadOf|ssh-agent'`
   - Expected: `GitHub SSH key present`, `added GitHub's published host keys` (or `already known` from A0 step 5), and the `systemctl … ssh-agent.socket` line.
3. `systemctl --user is-enabled ssh-agent.socket` → `enabled`. `git config --global --get url.git@github.com:.pushInsteadOf` → `https://github.com/`.
4. `env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh -T git@github.com`
   - Expected: `Hi rafaelsm993! …` with no `-i` (the stowed config picks the key).
5. `env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket git -C /mnt/FILES/Projects/dotfiles push --dry-run origin HEAD 2>&1 | tail -2`
   - Expected: a line `To github.com:rafaelsm993/dotfiles.git` (SSH form) and `Everything up-to-date` or a ref line. `--dry-run` writes nothing.

**Checkpoint (user commit, host):**

```
git -C /mnt/FILES/Projects/dotfiles add ssh scripts/github-known-hosts scripts/bootstrap/phases/shell.fish scripts/bootstrap/phases/projects.fish scripts/bootstrap/profiles.fish scripts/bootstrap/run.fish scripts/projects.txt uwsm/.config/uwsm/env tests/run_all.sh tests/test_bootstrap.fish docs/FRESH-INSTALL-DESKTOP.md README.md
```

Then `git -C /mnt/FILES/Projects/dotfiles commit -m "Bootstrap: GitHub over SSH, no web login"`.

## A8: VM — prove a fresh machine clones and pushes without web login

1. **User, host:** `sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish revert test-ready`.
   - Agent: start the VM (`virsh -c qemu:///system start cachyos` via `newgrp libvirt`), then wait for SSH.
2. **Agent:** `rsync -a --delete --exclude .hermes/ --exclude __pycache__/ /mnt/FILES/Projects/dotfiles/ user@192.168.122.110:/mnt/FILES/Projects/dotfiles/` (after saving VM-local edits with `git diff > ~/vm-local-edits.diff` in the VM).
3. **User, host:** `scp -p /mnt/FILES/Backups/ssh/id_ed25519_github /mnt/FILES/Backups/ssh/id_ed25519_github.pub user@192.168.122.110:/mnt/FILES/Backups/ssh/`
   - The VM's stand-in drive plays the FILES drive. Expected: two progress lines. (Run `ssh user@192.168.122.110 mkdir -p -m 700 /mnt/FILES/Backups/ssh` first if scp says "No such file or directory".)
4. **Agent:** `ssh user@192.168.122.110 'test -f ~/.ssh/id_ed25519_github; echo $status; gh auth token >/dev/null 2>&1; echo gh=$status'`
   - Expected: `1` and `gh=1`. There is no key yet and no gh login, which is exactly what a fresh install looks like.
5. **User, VM terminal:** `cd /mnt/FILES/Projects/dotfiles; and ./bootstrap.fish --profile desktop --only stow --only git --only projects`
   - Expected:
     - `stowed ssh`, `GitHub SSH key restored from /mnt/FILES/Backups/ssh`, `added GitHub's published host keys`.
     - A passphrase prompt **once**, at the first clone.
     - `sf-neovim-dx` and `tramontina-sf` cloned, the others `already cloned`, then `Bootstrap complete.`
   - No browser opens and no device code is shown.
6. **Agent:** `ssh user@192.168.122.110 'git -C /mnt/FILES/Projects/sf-neovim-dx remote get-url origin; ls /mnt/FILES/Projects/tramontina-sf/sfdx-project.json'`
   - Expected: `git@github.com:rafaelsm993/sf-neovim-dx.git` and the file listed.
7. **User, VM terminal:** `git -C /mnt/FILES/Projects/dotfiles push --dry-run origin HEAD`
   - Expected: `To github.com:rafaelsm993/dotfiles.git`, no password or browser prompt. The agent was unlocked in step 5, so there is no new passphrase prompt within the same session.

## A9 (user, optional): clean up the old https credentials on this PC

- `git config --global --unset credential.helper && rm ~/.git-credentials`
  - Only once A7 step 5 works. That file holds a plaintext token from the old setup.
  - Revoke that token at https://github.com/settings/tokens if you no longer use it.

---

# Part B — group the root config folders into categories

## D2: the category list (needs the user's OK before B1)

All stow packages move under one new top-level `config/` folder. Code, data and tooling stay where they are.

- **`config/shell/`** — the login shell and its tooling: `fish`, `mise`, `fastfetch`, `ssh` (from Part A)
- **`config/terminal/`** — terminal and terminal-side tools: `wezterm`, `herdr`, `yazi`
- **`config/editor/`** — `nvim`
- **`config/desktop/`** — compositor, shell UI, look of the session, login/lock: `hypr`, `noctalia`, `uwsm`, `gtk`, `qt6ct`, `wallpapers`, `screen-themes`
- **`config/apps/`** — individual desktop apps (approved 2026-12-20): `vivaldi`, `obs`, `flameshot`, `bruno`, `keymap-sheet`, `hardware-hubs`
- **`config/gaming/`** — `mangohud`
- **`config/agents/`** — AI agent integration: `hermes-live`

Unchanged at the root: `apps/` (Python apps behind several packages), `docs/`, `integrations/`, `scripts/`, `tests/`, `bootstrap.fish`, `bootstrap.sh`, `README.md`, `.stowrc`.

Approved: the user wants vivaldi, obs, flameshot and bruno under `apps`. They go in `config/apps/`, NOT the top-level `apps/`. The top-level `apps/` holds the Python behind them (`apps/vivaldi/look.py`, `apps/obs/configure.py`, …). Stow links every file in a package folder into `$HOME`, so mixing the two would put `look.py` and friends into `~/`. `keymap-sheet` and `hardware-hubs` (launchers for the Aula/Rapoo hub apps) join them.

## B1: tests — RED

Append to `tests/test_bootstrap.fish`:

```fish
function test_every_stow_package_lives_in_a_config_category
    set -l out (_boot --dry-run --profile desktop --only stow)
    for pkg in (string split ' ' -- (fish -c "source $REPO_ROOT/scripts/lib.fish; source $REPO_ROOT/scripts/bootstrap/profiles.fish; set -g PROFILE desktop; set_profile_vars; echo \$STOW_PACKAGES"))
        test -d $REPO_ROOT/config/$pkg; or begin
            echo "    missing config/$pkg"
            return 1
        end
        assert_contains "stowed "(path basename $pkg) $out; or return 1
    end
    for dir in fish nvim hypr noctalia wezterm vivaldi
        test -e $REPO_ROOT/$dir; and begin
            echo "    $dir is still at the repo root"
            return 1
        end
    end
    return 0
end
```

Create `tests/fish/test_repo_root_lookup.fish`:

```fish
# Launchers find the repo by walking up to bootstrap.fish, at any package depth.
function test_launchers_find_the_repo_from_a_category_folder
    for launcher in config/apps/keymap-sheet/.local/bin/dotfiles-keymaps config/desktop/screen-themes/.local/bin/dotfiles-lock config/desktop/screen-themes/.local/bin/dotfiles-screen-theme config/apps/vivaldi/.local/bin/dotfiles-vivaldi-look
        grep -q 'bootstrap.fish' $REPO_ROOT/$launcher; or begin
            echo "    $launcher still counts dirname levels"
            return 1
        end
    end
end
```

Run **G** → expect these to fail (`missing config/shell/fish`, then the launcher check).

## B2: the stow phase understands `category/package`

**Modify `scripts/bootstrap/profiles.fish`:** replace both `STOW_PACKAGES` lines.

```fish
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh
```

```fish
            set -g STOW_PACKAGES shell/fish editor/nvim shell/fastfetch shell/mise terminal/herdr terminal/yazi agents/hermes-live shell/ssh terminal/wezterm desktop/hypr desktop/noctalia desktop/uwsm desktop/gtk desktop/qt6ct apps/flameshot gaming/mangohud desktop/wallpapers apps/bruno apps/hardware-hubs apps/keymap-sheet desktop/screen-themes apps/obs apps/vivaldi
```

**Modify `scripts/bootstrap/phases/dotfiles.fish`, `phase_stow`:** replace the loop body's paths:

```fish
    for entry in $STOW_PACKAGES
        set -l dir $REPO_ROOT/config/(path dirname $entry)
        set -l pkg (path basename $entry)
        if not test -d $dir/$pkg
            log_warn "no such stow package: config/$entry"
            continue
        end

        # Real files (often from /etc/skel or an app's first run) block stow.
        # Back each one up instead of failing or clobbering it.
        for rel in (stow_conflicts $dir $HOME $pkg)
            set -l backup $HOME/$rel.pre-stow.(date +%Y%m%d%H%M%S)
            log_warn "$HOME/$rel is in the way - backing up to $backup"
            run mv $HOME/$rel $backup
        end

        # --no-folding: link files, not whole dirs, so runtime state
        # (herdr sessions/logs, fish_variables churn) never lands in the repo.
        if run stow --no-folding --restow --target=$HOME --dir=$dir $pkg
            log_ok "stowed $pkg"
        else
            log_error "stow failed for $pkg"
        end
    end
```

## B3: launchers walk up to `bootstrap.fish`

In each of the 4 launchers, replace the line starting with `repo=$(dirname -- "$(dirname -- …` with:

```sh
repo=$(dirname -- "$self")
while [ "$repo" != / ] && [ ! -f "$repo/bootstrap.fish" ]; do repo=$(dirname -- "$repo"); done
```

In `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua` line 2, replace the four-`dirname` expression with:

```lua
local dotfiles = config and vim.fs.root(config, 'bootstrap.fish')
```

Do this **before** the move (B4): it works at either depth, so it is verified twice.

## B4 (agent, host): move, re-link, verify — one sitting, no apps restarted

1. Record the current links:
   `find ~/.config ~/.local ~/.ssh -lname '*Projects/dotfiles/*' 2>/dev/null | sort > $TMPDIR/links-before.txt; wc -l < $TMPDIR/links-before.txt`
2. Unstow the old layout (from the repo root, with the **old** package names):
   `for p in bruno fastfetch fish flameshot gtk hardware-hubs herdr hermes-live hypr keymap-sheet mangohud mise noctalia nvim obs qt6ct screen-themes ssh uwsm vivaldi wallpapers wezterm yazi; stow -D --target=/home/user --dir=/mnt/FILES/Projects/dotfiles $p; end`
3. Move with history kept:
   `mkdir -p config/{shell,terminal,editor,desktop,apps,gaming,agents}`, then one `git mv` per package following D2, e.g. `git mv fish config/shell/fish`.
   - These are moves, not staged commits. The user commits.
4. `fish bootstrap.fish --profile desktop --only stow < /dev/null 2>&1 | grep -cE '^ok|stowed'` → 23 `stowed` lines, no `error`.
5. `find ~/.config ~/.local ~/.ssh -lname '*Projects/dotfiles/*' 2>/dev/null | sort > $TMPDIR/links-after.txt; wc -l < $TMPDIR/links-after.txt`
   - Expected: the same count as step 1.
6. `find ~/.config ~/.local ~/.ssh -xtype l -lname '*dotfiles*'` → no output (no dangling links).
7. Re-point the Vivaldi timer, whose wants-link is absolute:
   `systemctl --user reenable dotfiles-vivaldi-look.timer && systemctl --user list-timers dotfiles-vivaldi-look.timer --no-pager | head -2` → one row.
8. `hyprctl reload && hyprctl configerrors` (with `HYPRLAND_INSTANCE_SIGNATURE` set) → empty.
9. `ls ~/*.pre-stow.* ~/.config/**/*.pre-stow.* 2>/dev/null` → only files older than today.
   - A new one means an app (Noctalia writes through its links) wrote during steps 2–4. Diff it against the repo copy and report it instead of deleting.

## B5: rewrite every path reference

Run once (host, repo root). It rewrites `<pkg>/.config` and `<pkg>/.local` references in tracked text files, but never in `.hermes/` or the historical `docs/HANDOFF-*.md`:

```python
import re, subprocess
from pathlib import Path

CATEGORY = {
    'fish': 'shell', 'mise': 'shell', 'fastfetch': 'shell', 'ssh': 'shell',
    'wezterm': 'terminal', 'herdr': 'terminal', 'yazi': 'terminal', 'nvim': 'editor',
    'hypr': 'desktop', 'noctalia': 'desktop', 'uwsm': 'desktop', 'gtk': 'desktop', 'qt6ct': 'desktop',
    'wallpapers': 'desktop', 'screen-themes': 'desktop',
    'vivaldi': 'apps', 'obs': 'apps', 'flameshot': 'apps', 'bruno': 'apps',
    'keymap-sheet': 'apps', 'hardware-hubs': 'apps', 'mangohud': 'gaming', 'hermes-live': 'agents',
}
names = '|'.join(sorted(map(re.escape, CATEGORY), key=len, reverse=True))
pattern = re.compile(r'(?<![\w/.-])(' + names + r')/(?=\.(?:config|local|ssh)\b)')
files = subprocess.run(['git', 'ls-files', '-z'], capture_output=True, check=True).stdout.decode().split('\0')
changed = 0
for name in files:
    path = Path(name)
    if not name or name.startswith('.hermes/') or name.startswith('docs/HANDOFF-') or not path.is_file():
        continue
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue
    new = pattern.sub(lambda m: 'config/' + CATEGORY[m.group(1)] + '/' + m.group(1) + '/', text)
    if new != text:
        path.write_text(new)
        changed += 1
print('files changed:', changed)
```

Then:
1. **`tests/run_all.sh`** (the loop that copies configs): `for pkg in nvim wezterm herdr; do cp -r "$pkg/.config/$pkg" "$t/conf/"; done` → `for pkg in editor/nvim terminal/wezterm terminal/herdr; do cp -r "config/$pkg/.config/${pkg#*/}" "$t/conf/"; done`
2. `git grep -nE "(^|[\"' (/\$])(fish|nvim|hypr|noctalia|wezterm|vivaldi|obs|screen-themes|keymap-sheet)/\.(config|local)" -- ':!.hermes' ':!docs/HANDOFF-*' ':!config/'`
   - Expected: no output. Anything left is a reference the script missed; fix it by hand.
3. Run **G** → `GATE_EXIT=0`, the counts from A plus 2 (`# pass 45, fail 0`).
4. **Live checks:**
   - `dotfiles-lock --preview` opens (then close it).
   - `dotfiles-vivaldi-look check` → `matches`.
   - `dotfiles-keymaps --help` → usage.
   - Headless nvim prints the sf-neovim-dx dir: `nvim --headless "+lua print(require('lazy.core.config').plugins['sf-neovim-dx'].dir)" +qa` → `/mnt/FILES/Projects/sf-neovim-dx`.

**Checkpoint (user commit):** `git -C /mnt/FILES/Projects/dotfiles status --short` shows the renames plus the edited files. Stage with `git add -A config` plus the exact edited paths listed by `git status --short | grep '^ M'`, then `git commit -m "Group stow packages into config/<category>"`. This is the one case where a directory add is right, because every file under `config/` is part of the move.

## B6: VM

Same as A8 steps 1–2 (revert, sync), then in the VM terminal: `./bootstrap.fish --profile desktop --only stow` → 23 `stowed` lines. Log out and back in on the VM desktop. Then the agent takes a `virsh screenshot` and compares it with the host: same bar, wallpaper and theme.

---

## Risks, tradeoffs, open questions

- **The key lives on the FILES drive.** It is protected only by its passphrase; anyone with the drive and the passphrase has push access to every repo. Choose a strong passphrase. Revoke the key at github.com/settings/keys if the drive is lost.
- **WSL:** the key and host keys are restored there too, but no agent is enabled, so each SSH connection asks for the passphrase. Acceptable for occasional use. An agent there is a later, separate change.
- **Public https clones** (SilentSDDM in the login phase, the releases API) stay https; only pushes are rewritten. Fetching a *private* repo through an old https remote would still prompt. Every project is cloned with an SSH URL, so that case only applies to remotes made by hand.
- **Part B is big but mechanical:** 23 moves, ~45 reference lines in ~24 files, 5 repo-finding scripts, 1 absolute systemd link. Between B4 steps 2 and 4 the configs are unlinked for a few seconds. Hyprland keeps its loaded config, and the Noctalia writes during that window are caught by stow's `.pre-stow` backup (B4.9).
- **History:** `git mv` keeps file history (`git log --follow`); blame across the move needs `-M`.
- **D1 (decided):** its own key, `id_ed25519_github`, separate from the VM-login key `id_ed25519`.
- **D2 (decided):** the list above, with `programs` renamed to `apps`.
