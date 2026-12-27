# Hand-off: Wave E (fresh Windows VM acceptance) — ON HOLD (2026-12-27)

Parent plan: `.hermes/plans/2026-12-26_031617-windows-wizard-repos-herdr.md` (Waves A–D, F–H done; E pending).

## State when paused

- Gate green: 84 fish / 584 Python (`OK (skipped=1)`); known flake `test_real_sigint_restores_terminal_without_start`, rerun if it is the only failure.
- NOT pushed: HEAD = origin/main = `02408c3 win updateg`. Waves A–H are uncommitted in the worktree.
- VM `win11` was started on a REINSTALL from `/mnt/FILES/VMs/win11/win11-unattended.iso` (autounattend wipes the disk).
  It was left running and finishes unattended; old install #2 is gone.
  - Boot order was changed to cdrom then hd. Original XML: `/mnt/FILES/VMs/win11/win11-before-reinstall.xml`
    (also `$TMPDIR/win11-backup.xml`). Restore with `virsh -c qemu:///system define /mnt/FILES/VMs/win11/win11-before-reinstall.xml`
    while the VM is shut off.
  - SSH (192.168.122.236) was not up yet at pause time. The host key will change: show the new fingerprint and ask before `ssh-keygen -R`.
  - SPICE guest tools driver prompt may appear at first logon: user clicks Install.

## User answers (2026-12-27)

- GitHub key: copy the real `~/.ssh/id_ed25519_github` into the VM (consent given), AFTER the snapshot so it is not stored in it.
- Snapshot: yes. After SSH works and the boot order is restored, shut down once and save `win11-fresh`
  (clean Windows + SSH, before the dotfiles).

## Resume steps

1. HOST (user): commit + push A–H. `git add` list:
   config/shell/fish/.config/fish/conf.d/android.fish config/terminal/herdr/.config/herdr/config.toml config/terminal/windows-terminal/dotfiles.json scripts/bootstrap/modules.toml scripts/bootstrap/phases/hermes.fish scripts/bootstrap/phases/runtimes.fish scripts/bootstrap/phases/salesforce.fish scripts/bootstrap/phases/shell.fish scripts/bootstrap/phases/storage.fish scripts/bootstrap/phases/verify.fish scripts/bootstrap/phases/windows.fish scripts/bootstrap/run.fish scripts/bootstrap/selection.fish scripts/bootstrap/setup.py scripts/bootstrap/setup_state.py scripts/bootstrap/setup_tasks.py scripts/bootstrap/setup_ui.py scripts/links-windows.txt scripts/winget-dev.txt tests/python/test_github_repos.py tests/python/test_guided_setup.py tests/python/test_registry.py tests/python/test_setup_state.py tests/python/test_setup_tasks.py tests/python/test_setup_ui.py tests/python/test_windows_unattend.py tests/test_bootstrap.fish windows/admin.ps1 windows/developer-mode.ps1 windows/ssh-agent.ps1 windows/wt-settings.py .hermes/plans/2026-12-26_031617-windows-wizard-repos-herdr.md
   Excluded on purpose: `hyprland.lua` + TV plans (TV work), `apps/vivaldi/look-and-feel/look-and-feel.json`, `hyprtoolkit.conf`.
2. Agent: confirm `git log origin/main -1` has the push.
3. Agent: SSH check (new host key, ask before removing the old one), restore boot order, shut down, `virsh snapshot-create-as win11 win11-fresh`, start.
4. Agent: scp `id_ed25519_github` into `C:\Users\user\.ssh\`.
5. VM-PS (user, in Windows Terminal): `irm https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/windows/bootstrap.ps1 | iex`.
   User approves UAC (ssh-agent, Build Tools) and types the key passphrase; agent watches over SSH.
6. Reboot the VM only with the user's OK (Build Tools reboot before the Tauri build).
7. Check the Wave E list in the parent plan plus the open items below.

## Unverified (check in Wave E)

- sf reads its plugin allowlist from `%LOCALAPPDATA%\sf`.
- Claude Code's Windows binary installs through mise.
- Real Build Tools reboot exit + the `winget list` fallback.
- Native Hermes `install.ps1 -NonInteractive` from MSYS2 fish (dry-run only so far).
- `windows/ssh-agent.ps1` sets the service to Automatic and starts it.
- Windows OpenSSH accepts the linked `~/.ssh/config`; herdr/nvim inside WT "Fish (dotfiles)".

## Also on hold

- TV plug-and-play: `.hermes/plans/2026-12-27_183608-tv-plug-and-play.md` (decisions recorded, T0 next).
