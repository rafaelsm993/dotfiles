# Testing the bootstrap in the VM

Commands for the test VM `cachyos` (snapshot `fresh-ssh`: clean CachyOS with SSH and an
empty FILES test disk). **HOST** lines run on your PC (fish), **VM** lines in the VM.
The VM always pulls the dotfiles from GitHub, so push before testing.

## 1. Reset the VM (HOST)

```fish
virsh -c qemu:///system destroy cachyos
virsh -c qemu:///system snapshot-revert cachyos fresh-ssh
virsh -c qemu:///system start cachyos
set -g vm user@192.168.122.110
```

The revert also resets the FILES test disk, so the backups below are copied again each time.

## 2. Start the setup (VM)

```sh
curl -fsSL https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh | sh
```

It mounts the FILES disk, then opens the wizard. Copy the backups (step 3) while you are
still on the wizard pages: the guided steps read them at the end.

## 3. Give the VM your backups (HOST)

Folders on the test disk (asks the VM's sudo password once):

```fish
ssh -t $vm 'sudo install -d -o user -g user /mnt/FILES/Projects; sudo install -d -o user -g user -m 700 /mnt/FILES/Backups /mnt/FILES/Backups/ssh /mnt/FILES/Backups/hermes'
```

GitHub key (the guided GitHub step restores it without asking):

```fish
scp ~/.ssh/id_ed25519_github ~/.ssh/id_ed25519_github.pub $vm:/mnt/FILES/Backups/ssh/
```

To test the import instead, copy it anywhere else and pick "Use a key I already have":

```fish
scp ~/.ssh/id_ed25519_github ~/.ssh/id_ed25519_github.pub $vm:/tmp/
```

Your picked repos (the repos step clones them without asking):

```fish
scp /mnt/FILES/Projects/.dotfiles-repos.txt $vm:/mnt/FILES/Projects/
```

This PC keeps the list at that path (your picks from the last VM run). Leave it out to test adding repos by name.

### Hermes backup

Make a fresh one on the HOST. `--routines-paused` pauses the scheduled jobs inside the
copy, so the VM never runs your routines a second time:

```fish
hermes backup --routines-paused -o /mnt/FILES/Backups/hermes/hermes-backup-(date +%Y%m%d-%H%M%S).zip
```

Then copy the newest one to the VM:

```fish
set zip (path sort /mnt/FILES/Backups/hermes/hermes-backup-*.zip)[-1]
scp $zip $vm:/mnt/FILES/Backups/hermes/
```

The zip holds every key and login. Don't start the Hermes gateway in the VM while the
one on this PC runs (bots would answer twice).

## 4. Check the result (HOST)

```fish
ssh $vm 'ssh -T git@github.com; git -C /mnt/FILES/Projects/dotfiles status --short | head; hermes profile list'
ssh $vm 'ls -l ~/.local/state/dotfiles/bootstrap/logs/'
```

Resume after a reboot or a fix (VM):

```sh
curl -fsSL https://raw.githubusercontent.com/rafaelsm993/dotfiles/main/get.sh | sh -s -- --resume
```
