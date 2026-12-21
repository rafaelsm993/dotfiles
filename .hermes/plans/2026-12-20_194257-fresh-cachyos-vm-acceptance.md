# Fresh CachyOS VM Bootstrap Acceptance Plan

> **Execution:** Planning only in this turn. When approved, execute inline with visible checkpoints. The user performs sudo, passphrase entry and VM logout/reboot. Never reboot, log out, lock or restart the host's display manager. No commits, branches, pushes or folder reorganization are authorized by this plan.

**Goal:** Simulate reinstalling CachyOS while preserving the FILES drive, then prove that the current dotfiles bootstrap restores the desktop, apps, developer tools and SSH-based project access in the existing `cachyos` VM.

**Architecture:** Roll back the VM's OS disk to `post-instal`, reattach its existing, independent FILES stand-in disk, and provision from the current host working tree. Preserve a rollback checkpoint first, audit how clean the old OS snapshot really is, and distinguish a surviving-drive reinstall from a blank-two-disks install. Validate the full bootstrap, one real authenticated project clone, the running desktop and an idempotent second run; keep optional SDDM activation, real locking and Hermes secret migration outside the default test.

**Tech stack:** CachyOS/Hyprland/Noctalia, fish bootstrap, GNU Stow, OpenSSH user agent, libvirt/qemu on `qemu:///system`, qcow2 internal snapshots, Btrfs FILES stand-in.

## Observed context (read-only inspection, 2026-12-20)

- Host repo: `/mnt/FILES/Projects/dotfiles`, HEAD `4f82790ce325f2166f5dba9e031d565d003a3c5d`. Dirty SSH/bootstrap and Vivaldi changes are not all committed. Test the working tree; do not pretend a public clone includes it.
- Current root layout still uses top-level stow packages. The proposed `config/<category>/` migration has NOT happened and is not part of this run.
- VM: `cachyos`, running, IP lease `192.168.122.110`, user `user`, shell fish. Current root has about 34 GiB free; FILES about 33 GiB free. Re-measure after rollback.
- VM OS disk: `/mnt/FILES/VMs/cachyos.qcow2`, target `vda`.
- VM FILES disk: `/mnt/FILES/VMs/apps-test.qcow2`, target `vdb`; guest filesystem is Btrfs with label `FILES`, mounted at `/mnt/FILES`.
- Snapshot metadata exists for `post-instal`, `test-ready`, `run2-projects`, each with `domain.xml` and `VARS.fd`.
- **Important measured difference:** `post-instal/domain.xml` lists only `vda`; `test-ready/domain.xml` lists both `vda` and `vdb`. Restoring `post-instal` removes the FILES attachment from the domain. The plan must reattach the existing test disk before boot; never recreate or format it.
- `tests/vm-snap.fish revert NAME` restores the XML, applies named snapshots to disks in that XML, restores NVRAM and leaves the VM OFF. It forcibly stops a running VM. `save NAME` first shuts it down cleanly, snapshots every attached disk and restarts it if previously running.
- `test-ready` is not pristine: prior bootstrap runs installed apps/configs there. Do not use it as proof of a fresh OS.
- `post-instal` is the earliest candidate, but its installed-package/home cleanliness has not been inspected. Task 4 is a mandatory stop/go gate, not a promise that the snapshot is clean.
- GitHub SSH was already proven on the current VM: authentication as `rafaelsm993`, a real clone of `sf-neovim-dx`, and a successful dotfiles push dry-run. The rollback must prove provisioning again, not reuse the already-unlocked VM agent.
- Private key backup exists on host and current VM FILES: `Backups/ssh/id_ed25519_github` plus `.pub`. Never read or print the private file. User handles copying it if missing.
- The VM currently also has an old `gh` login; it must not be used as proof of the new path. After rollback, record presence only, never print its token.
- Existing bootstrap desktop order (`scripts/bootstrap/profiles.fish`): packages, aur, appsdrive, flatpak, appimage, stow, mise, npm, sfplugins, omp, herdr, rust, services, desktop, obs, vivaldi, prune, login, loginactivate, shell, git, projects, hermes, verify. `projects`, `hermes`, `loginactivate` are opt-in.
- `bootstrap.sh` may install fish/git/stow even with `--dry-run`. Use `fish bootstrap.fish --dry-run` for the non-mutating preview.
- `phase_verify` in `scripts/bootstrap/phases/verify.fish` checks commands, stow coverage, Herdr and cursor; it does NOT prove appearance, authentication, tab stacking, actual CLI launches or peripheral access.
- Last observed host gate before this plan: 43 bootstrap tests and 203 Python tests passed. Re-run it; do not hard-code these as a future result.

## Scope and safety decisions

1. **Default scenario:** fresh OS, surviving FILES. Existing AppImages/Flatpak payloads/projects on FILES are expected to survive. Record every skip honestly; this does not prove a cold download of every app.
2. Host FILES is never mounted inside the VM. Only the existing `apps-test.qcow2` is attached. The same guest path and filesystem label do not mean the same physical disk.
3. Host worktree, host app profiles, host SSH keys and host desktop remain intact. No `git stash`, `git checkout`, `git add -A`, commits or pushes.
4. Sudo is user-driven. Give one host/VM command at a time. Do not ask the user to paste long logs; inspect them over SSH.
5. Do not copy live browser profiles, bookmarks, sessions, passwords, cookies, Salesforce auth, project `.env` files or a whole host HOME. The checked-in Vivaldi appearance export is allowed.
6. No Hermes backup restore by default: it contains secrets and can duplicate gateway activity. No host-profile manipulation.
7. Real lock/PAM, display-manager activation, USB passthrough, Salesforce org auth and Android SDK account setup are separate approvals. A preview or provisioning check must not be reported as successful real authentication/hardware operation.

## Execution environment conventions

- Host shell commands below are fish unless labelled Bash. SSH remote commands use fish as well.
- Before host SSH/rsync commands:

```fish
set -gx SSH_AUTH_SOCK /run/user/1000/ssh-agent.socket
```

- If the host VM-login key is not loaded, the user runs on the **host**:

```fish
env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh-add ~/.ssh/id_ed25519
```

- Run `virsh -c qemu:///system ...` directly if permitted. If group membership is stale, use the same command through `newgrp libvirt`; do not run sudo as the agent.
- Runtime evidence is stored on the host outside the repo in `$TMPDIR/fresh-vm-acceptance/` (scratch is pruned after inactivity; attach/copy final evidence to the user if durable retention is wanted). It must not contain secrets.

---

## Task 1 — Record the source and preserve current VM work (2–5 minutes)

**Where:** agent, host; read-only VM inspection plus an evidence backup. No bootstrap changes.

1. Create evidence directory and record exact source state:

```fish
mkdir -p "$TMPDIR/fresh-vm-acceptance"
git -C /mnt/FILES/Projects/dotfiles status --short
git -C /mnt/FILES/Projects/dotfiles rev-parse HEAD
virsh -c qemu:///system domblklist cachyos
```

Expected: the two disk paths above, and actual dirty paths recorded. Any different disk identity is a STOP.

2. Preserve VM-local edits outside the VM before rollback:

```fish
ssh user@192.168.122.110 'git -C /mnt/FILES/Projects/dotfiles diff --binary' > "$TMPDIR/fresh-vm-acceptance/vm-before.diff"
ssh user@192.168.122.110 'git -C /mnt/FILES/Projects/dotfiles status --short' > "$TMPDIR/fresh-vm-acceptance/vm-before-status.txt"
```

Review status; if untracked VM files matter, copy those specific files to the evidence directory before proceeding. A diff does not back them up. A full VM checkpoint follows.

3. Record current domain XML (read only from libvirt):

```fish
virsh -c qemu:///system dumpxml --inactive cachyos > "$TMPDIR/fresh-vm-acceptance/domain-before.xml"
```

## Task 2 — Create a recoverable checkpoint (user, host; 2–5 minutes)

**This shuts down/restarts the VM only. Tell the user before handing off.**

```fish
sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish save before-fresh-20261220
```

Expected: `saved ...cachyos.qcow2`, `saved ...apps-test.qcow2`, saved NVRAM/XML, then restart if it was running. Do not reuse the name if it already exists: the helper overwrites same-name snapshots; choose a new suffix first.

Agent verifies metadata exists and both disks are in the saved XML. Ask user to run `... list` if internal snapshot tags cannot be inspected with current permissions. Metadata alone does not prove that disk snapshots succeeded; require the successful save output for both disks.

**Rollback command, user on host:**

```fish
sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish revert before-fresh-20261220
```

Then agent can start `cachyos`. Restoring this checkpoint rolls back BOTH VM disks. No host partition is reverted.

## Task 3 — Restore earliest OS baseline and attach surviving FILES (2–5 minutes)

**User, host:**

```fish
sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish revert post-instal
```

Expected: revert of `cachyos.qcow2`, restored XML/NVRAM, VM remains shut off. This snapshot XML has no vdb, so the current FILES disk contents are not rolled back by this command.

**Agent, host, before boot:**

```fish
virsh -c qemu:///system domblklist cachyos
```

Expected: OS `vda` only (plus empty optical drive). If `vdb` already exists, inspect its source and do not attach twice.

```fish
virsh -c qemu:///system attach-disk cachyos /mnt/FILES/VMs/apps-test.qcow2 vdb --targetbus virtio --driver qemu --subdriver qcow2 --config
```

Expected: disk attached successfully. Read back `domblklist --inactive cachyos` and require exactly `vda=cachyos.qcow2`, `vdb=apps-test.qcow2` before starting.

```fish
virsh -c qemu:///system start cachyos
```

Expected: domain started. Do not boot the old current state before the revert finishes.

## Task 4 — Prove the baseline is clean enough (2–5 minutes; STOP/GO)

**User, VM console:** log in as `user`. If SSH access was lost by rollback, enable its service from the VM terminal:

```fish
sudo systemctl enable --now sshd
```

**User, host (only if key login no longer works):**

```fish
ssh-copy-id -i ~/.ssh/id_ed25519.pub user@192.168.122.110
```

Type the VM password locally. Never regenerate host keys. If SSH reports a changed server key, compare the VM console's `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` with the warning first; update only this IP's known-host entry after verification.

**Agent, via SSH:**

```fish
ssh user@192.168.122.110 'pacman -Q fish git stow mise vivaldi quickshell 2>&1; test -L ~/.config/fish/config.fish; echo fish_stowed=$status; test -e ~/.ssh/id_ed25519_github; echo github_key_present=$status; test -e ~/.config/vivaldi/Default/Preferences; echo browser_profile_present=$status; test -e ~/.hermes; echo hermes_present=$status; gh auth token >/dev/null 2>&1; echo gh_login=$status; lsblk -o NAME,FSTYPE,LABEL,MOUNTPOINTS; df -h / /mnt/FILES'
```

Expected clean baseline: no dotfiles stow links, no GitHub private key in HOME, no previous Vivaldi profile, no Hermes restoration. Distribution-supplied fish/git or settings are normal; record versions rather than demanding an empty OS.

**STOP if prior dotfiles/toolchains/app profiles are clearly present:** do not hide contamination by deleting scattered files or calling it pristine. Report the finding. Either explicitly accept a limited baseline test or ask the user to reinstall CachyOS Hyprland onto the VM's **vda only**, preserving vdb. No installer/partition automation is authorized here. Resume only once the baseline audit passes.

If gh is logged in, record this as contamination for the auth test. SSH cloning still proves SSH transport, but do not claim absence of gh login. A truly clean root is preferred.

## Task 5 — Mount the stand-in drive and transfer the exact working tree (2–5 minutes)

**User, VM**, only if `findmnt -M /mnt/FILES` says not mounted:

```fish
sudo mkdir -p /mnt/FILES
```

```fish
sudo mount LABEL=FILES /mnt/FILES
```

**Agent verifies:** `ssh ... 'findmnt -M /mnt/FILES; lsblk -o NAME,LABEL,MOUNTPOINTS'` must show `/dev/vdb` with label FILES. Stop on any other device.

Keep the prior guest checkout (including VM-specific settings) outside the new working path rather than rsync-deleting it:

```fish
ssh user@192.168.122.110 'if test -e /mnt/FILES/Projects/dotfiles; test ! -e /mnt/FILES/Projects/dotfiles.before-fresh-20261220; or exit 1; mv /mnt/FILES/Projects/dotfiles /mnt/FILES/Projects/dotfiles.before-fresh-20261220; end; mkdir -p /mnt/FILES/Projects/dotfiles'
```

```fish
rsync -a --exclude .hermes/ --exclude __pycache__/ /mnt/FILES/Projects/dotfiles/ user@192.168.122.110:/mnt/FILES/Projects/dotfiles/
```

Verify the copy with the same exclusions (rsync read-only checksum comparison):

```fish
rsync -anrc --itemize-changes --exclude .hermes/ --exclude __pycache__/ /mnt/FILES/Projects/dotfiles/ user@192.168.122.110:/mnt/FILES/Projects/dotfiles/
```

Expected: no listed differences before apps are launched. Source includes dirty/untracked implementation files; retain source HEAD + status in the receipt. Do not call this a GitHub-from-zero test.

Verify key backup metadata only: guest `stat -c '%a %s %n' /mnt/FILES/Backups/ssh/id_ed25519_github /mnt/FILES/Backups/ssh/id_ed25519_github.pub`. Expected private 600, public 644, sizes matching host. If absent, have user copy individual files; never copy all of `.ssh` or read the private key.

## Task 6 — Source gate and non-mutating preview (2–5 minutes of hands-on work)

**Agent, host:**

```fish
cd /mnt/FILES/Projects/dotfiles
./tests/run_all.sh
```

Expected exit 0, no failed tests. Capture actual counts, not estimates. Stop on introduced failures. Pre-existing failures must be identified and explicitly accepted, not silently ignored.

**VM preview, agent**, if fish exists:

```fish
ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and fish bootstrap.fish --profile desktop --dry-run'
```

Expected desktop phase list, no actual installation, `projects`, `hermes`, `loginactivate` opted out. Missing tools in later phases can be a dry-run limitation because earlier installers were not executed; classify them from source, do not wave away arbitrary errors. If fish is absent, defer preview until user runs the shim; do not claim `bootstrap.sh --dry-run` is non-mutating.

Before installation, inspect package transaction resolution where available (`pacman -Sp --needed` against missing manifest packages). Report package conflicts rather than entering blind into `--noconfirm` failures.

## Task 7 — Run the complete default desktop bootstrap (user, VM)

**Long-running task:** user interaction is short, downloads may take much longer than 5 minutes. Keep one run, do not launch parallel installers.

**User in a VM terminal:**

```fish
cd /mnt/FILES/Projects/dotfiles
```

```fish
bash -o pipefail -c './bootstrap.sh --profile desktop 2>&1 | tee "$HOME/bootstrap-fresh-desktop.log"'
```

The user enters sudo passwords inside the VM. Expected: packages/apps installed or already-present payloads reused; 23 stow packages linked; GitHub key restored from FILES; SSH agent enabled; no web authentication; final `all checks passed` and `Bootstrap complete.` with exit 0.

`login` installs theme assets but `loginactivate` remains opted out. No display-manager switch in this test.

**Agent after completion:** retrieve/read `~/bootstrap-fresh-desktop.log` and inspect every `phase '...' failed` / `Bootstrap finished with failures` message. The bootstrap continues after failures, so the last line is not sufficient evidence. Never infer completion just because the SSH connection is reachable.

If a phase fails: capture exact error, fix only the established cause, sync exact changed files, rerun that phase. Finish with one full default rerun after all fixes. Don't invent an implementation patch before the failure exists.

## Task 8 — Apply the session environment (user, VM only)

After the complete run passes, ask user explicitly to log out and back into **the VM's Hyprland session** (prefer uwsm-managed entry). Do not do it from the agent. Do not restart any host session.

This applies shell/group/PATH/XDG/SSH_AUTH_SOCK changes. A complete reboot is optional and requires a separate explicit user action. Before any reboot check the FILES mount is persistent and the VM console is accessible.

**Agent checks after login:**

```fish
ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and fish -l -c "./bootstrap.fish --profile desktop --only verify"; findmnt -M /mnt/FILES; systemctl --user is-enabled ssh-agent.socket; stat -c "%a %n" ~/.ssh/id_ed25519_github ~/.ssh/id_ed25519_github.pub'
```

Expected verify exit 0, FILES mounted, agent enabled, permissions 600/644. Also inspect the actual running VM terminal/session process environment for `SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket`; explicit `env` in an SSH command alone does not prove GUI inheritance.

## Task 9 — Projects over SSH without browser auth (2–5 minutes hands-on)

The surviving FILES drive already contains projects. Do NOT delete them just to manufacture a fresh clone. Use a new scratch destination for the real transport probe, then exercise the existing projects phase.

**User, VM terminal:**

```fish
env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh-add ~/.ssh/id_ed25519_github
```

Expected `Identity added:` after one passphrase entry. The host and VM sockets have identical paths but are different agents. Verify VM agent identities remotely before asking the user to repeat this.

**Agent:**

```fish
ssh user@192.168.122.110 'env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket ssh -o BatchMode=yes -T git@github.com'
```

Expected greeting `Hi rafaelsm993! ...` (GitHub returns exit 1 for this successful greeting).

**Agent, VM scratch:**

```fish
ssh user@192.168.122.110 'set -l probe (mktemp -d "$HOME/github-fresh-probe.XXXXXXXX"); and env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket GIT_TERMINAL_PROMPT=0 git clone git@github.com:rafaelsm993/sf-neovim-dx.git $probe/repo; and git -C $probe/repo remote get-url origin; and test -f $probe/repo/lua/sf_neovim_dx/init.lua'
```

Expected fresh clone, SSH remote, file check exit 0. Record scratch path; cleanup only that newly created probe after acceptance.

**User, VM terminal:**

```fish
bash -o pipefail -c 'cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --profile desktop --only projects 2>&1 | tee "$HOME/bootstrap-fresh-projects.log"'
```

Expected existing repos skipped, missing repos cloned, project toolchains/prep successful, no browser/device code. Read log over SSH. Do not claim every project was freshly cloned when it was preserved on FILES.

**Agent:**

```fish
ssh user@192.168.122.110 'env SSH_AUTH_SOCK=/run/user/1000/ssh-agent.socket git -C /mnt/FILES/Projects/dotfiles push --dry-run origin HEAD'
```

Expected successful dry-run, no remote writes. Do not commit or push to make a non-fast-forward warning go away; if current local HEAD differs from GitHub, record divergence separately from auth success.

## Task 10 — Functional and visual acceptance (2–5 minutes per subcheck)

### 10a. Real tools, not just executable paths

Run in a fresh VM login shell: `sf --version`, `node --version`, `npm --version`, `cargo --version`, `rustc --version`, `herdr --version`, `herdr config check`, `nvim --version`, `vivaldi-stable --version`.

Expected each exits 0. No Salesforce login/deploy is required. Keep the desktop real keychain; do not set generic Unix keychain variables.

Check `flatpak list --installation=apps-drive --app`, AppImage launchers under `~/.local/share/applications`, and the app manifests in `scripts/`. Require every configured item present or a specifically documented blocker. Don't replace missing real apps with dummy launchers.

Open Neovim in the VM: lazy.nvim completes, Yazi remains its explorer, sibling `sf-neovim-dx` resolves. Record plugin/download failures as failures, not a successful `command -v` result.

### 10b. Desktop appearance and links

Capture guest screenshot from host:

```fish
virsh -c qemu:///system screenshot cachyos "$TMPDIR/fresh-vm-acceptance/desktop.png"
```

Load it with the image tool. Compare against host configuration and, with permission if switching workspace is needed, a host screenshot. Require same intended theme, wallpaper, bar widgets/order, terminal appearance, avatar and shortcuts. Different monitor topology/resolution is an explicit exception; don't copy guest monitor names back to host.

Use guest Hyprland instance discovery, then `hyprctl configerrors`: expected empty. Do not guess a nonrunning instance. Inspect Noctalia config/state file lists and relevant settings on host vs guest; exclude generated caches/colors and document monitor-specific differences.

Record VM `git status --short` after apps run. Noctalia/template writers can change stowed files. Inspect every diff; never overwrite host source with a guest export.

### 10c. Vivaldi look and feel

Launch Vivaldi in the VM only; expect normal start page, Pokémon-room theme, auto-hide behavior, tabs on top with two-level stacking. Hover to reveal the tab bar and create a harmless test stack if needed to verify two actual rows (do not copy host private tab URLs).

Close Vivaldi normally, then:

```fish
ssh user@192.168.122.110 'cd /mnt/FILES/Projects/dotfiles; and python3 -B apps/vivaldi/look.py check; systemctl --user is-enabled dotfiles-vivaldi-look.timer'
```

Expected look matches and timer enabled. Confirm wizard did not override layout. Settings inspection alone is not a visual two-row test. No Sync login/browser personal data should appear.

### 10d. OBS, launchers and lock

Verify OBS starts in the VM with its configured UI/hotkeys; report VM graphics/audio limits separately from host recording functionality. Open Bruno after projects exist, without entering/copying API secrets. Validate hardware-hub desktop launchers; physical device permission/communication is untested without USB passthrough.

Animated lock: `dotfiles-lock --preview` only, user closes preview. Verify the animation actually changes frames. Never invoke real Super+Escape or suspend as part of automated acceptance. A working preview does not prove PAM/security.

SDDM assets may be inspected in test mode with `DISABLE_MANGOHUD=1`; do not enable/restart display-manager services without separate approval.

## Task 11 — Idempotent rerun and checkpoint

**User, VM:** rerun the exact Task 7 logged command with log filename `bootstrap-fresh-rerun.log`. Expected exit 0; installations/stow/key restore settle to skip/ok, no `.pub` overwrite, no repeated prep of successfully prepared projects, no new config drift. Network metadata refresh is allowed; do not demand a literally empty run.

**Agent:** verify logs and compare VM config changes with pre-rerun evidence. Run `--only verify` again. If fixes touched source, run host `./tests/run_all.sh` and actual VM affected phases again before success.

**User, host, after acceptance:**

```fish
sudo fish /mnt/FILES/Projects/dotfiles/tests/vm-snap.fish save fresh-bootstrap-accepted-20261220
```

This shuts down/restarts the VM and saves both disks. Require the user's readiness; do not do it automatically. Avoid overwriting an existing same-name checkpoint.

## Task 12 — Final report

Report compactly:
- Source HEAD plus working-tree status (working-tree test vs published repo test).
- OS snapshot and baseline audit; preserved FILES source identity.
- Actual full-gate counts, bootstrap exit statuses and any failed/retried phases.
- SSH authentication, fresh clone and dry-run receipts.
- Screenshots seen, appearance differences and runtime CLI results.
- Unverified hardware/PAM/SDDM/Hermes behavior, not implied successes.
- Checkpoint and rollback command; exact remaining user actions.

Do not say “fresh install fully verified” if the baseline was contaminated, major default phases failed, appearance was not compared, or rerun was skipped.

## Code changes / TDD / commits

No implementation is required by this plan; use the existing bootstrap and snapshot helper. Its deliverable is execution evidence, not another installer framework.

If a real run reveals a bug, pause at its failure and follow a bounded repair cycle:
1. Read the exact failing phase in `scripts/bootstrap/phases/<name>.fish` and existing matching tests in `tests/test_bootstrap.fish` or `tests/python/`.
2. Write the smallest regression test reproducing the measured failure; run the full isolated `./tests/run_all.sh` and verify that regression fails for the intended reason.
3. Patch only the measured cause, rerun the full gate to GREEN, sync exact changed files to guest, rerun the failed phase and complete default/rerun acceptance.
4. Report exact edited paths and offer a user-owned commit checkpoint. No auto-commit or branch; don't sweep unrelated Vivaldi/SSH edits into a fix.

Exact regression code cannot be specified honestly before a failure exists; stop for a concrete repair package rather than prebuilding speculative changes.

## Risks, tradeoffs and optional follow-ups

- **Snapshot cleanliness:** `post-instal` may not be pristine. Mandatory audit prevents a false fresh-install claim. A true reinstall onto VM vda is a separate user-operated fallback, not permission to touch host disks.
- **Surviving FILES vs empty disk:** retained app payloads/projects intentionally mirror this user's reinstall. A second blank FILES scenario needs a separate new disposable qcow2 and explicit capacity approval; never format the current disk.
- **Rolling distribution:** old snapshot package databases and current repositories can produce upgrade, mirror or Qt/Quickshell mismatches. Capture actual versions. Fix partial updates properly; don't suppress crash warnings and report success.
- **Capacity:** pre-rollback free space is not an installation guarantee. Re-measure after revert and monitor `/`, `/mnt/FILES` and host qcow2 storage during downloads.
- **Auth:** passphrase is entered in VM, not host. Old gh login does not satisfy the no-web-login acceptance. Never print tokens to demonstrate absence.
- **Source completeness:** this plan deliberately tests uncommitted working-tree changes. After the user independently commits/pushes, optionally repeat from a public GitHub clone to prove repository completeness. Do not make a push an execution prerequisite without permission.
- **Session boundary:** some paths only work after login. Record GUI environment and test real tools; an SSH process with an explicitly set PATH/socket is not enough.
- **Known optional surfaces:** SDDM next-boot activation, secure lock/PAM, suspend, physical peripherals, Salesforce login, Hermes restoration/gateway and Android SDK first-run remain explicitly untested unless separately approved.
