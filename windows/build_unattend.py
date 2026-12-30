#!/usr/bin/env python3
r"""Render the Windows 11 answer file (autounattend.xml) from the repo. With
--merge, also write a copy of the Win11 ISO that carries it and boots without
"press any key": Windows then installs with no questions.

  python3 windows/build_unattend.py --user rafael --target vm --out /mnt/FILES/VMs/win11 \
      --merge /mnt/FILES/VMs/win11/iso/Win11_25H2_EnglishInternational_x64_v2.iso
"""
import argparse
import getpass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
SCRIPTS = 'C:\\Windows\\Setup\\Scripts'
# Written to C:\Windows\Setup\Scripts during setup; these repo files are the only source.
EMBEDDED = ('specialize.ps1', 'first-logon.ps1', 'bootstrap.ps1', 'keybinds.ps1', 'remove-appx.txt', 'apps.txt',
            'redhat-drivers.cer')   # public cert of the VirtIO drivers' publisher (VM trust prompt)
SETTINGS = {
    'UI_LANGUAGE': 'en-GB',                         # the only language on the EnglishInternational ISO
    'INPUT_LOCALE': '0409:00000409',                # US keyboard
    'USER_LOCALE': 'en-GB',                         # dates, numbers, currency
    'TIME_ZONE': 'E. South America Standard Time',  # UTC-03:00
    'EDITION': 'Windows 11 Pro',
    'PRODUCT_KEY': 'VK7JG-NPHTM-C97JM-9MPGT-3V66T',  # Microsoft's public generic Pro key: picks the edition, no activation
}
DISK_VM = """      <DiskConfiguration>
        <Disk wcm:action="add">
          <CreatePartitions>
            <CreatePartition wcm:action="add"><Order>1</Order><Size>300</Size><Type>EFI</Type></CreatePartition>
            <CreatePartition wcm:action="add"><Order>2</Order><Size>16</Size><Type>MSR</Type></CreatePartition>
            <CreatePartition wcm:action="add"><Extend>true</Extend><Order>3</Order><Type>Primary</Type></CreatePartition>
          </CreatePartitions>
          <DiskID>0</DiskID>
          <ModifyPartitions>
            <ModifyPartition wcm:action="add"><Format>FAT32</Format><Label>System</Label><Order>1</Order><PartitionID>1</PartitionID></ModifyPartition>
            <ModifyPartition wcm:action="add"><Order>2</Order><PartitionID>2</PartitionID></ModifyPartition>
            <ModifyPartition wcm:action="add"><Format>NTFS</Format><Label>Windows</Label><Letter>C</Letter><Order>3</Order><PartitionID>3</PartitionID></ModifyPartition>
          </ModifyPartitions>
          <WillWipeDisk>true</WillWipeDisk>
        </Disk>
      </DiskConfiguration>"""
INSTALL_TO = {
    'vm': '          <InstallTo><DiskID>0</DiskID><PartitionID>3</PartitionID></InstallTo>',
    'pc': '          <WillShowUI>Always</WillShowUI>',  # Setup asks which disk: never wipes the wrong one
}
WIM_LIMIT = 4 * 1024 ** 3 - 1  # largest single file ISO 9660 (and FAT32) handles everywhere
SWM_PART_MB = '3800'


def render(user, password, target, computer_name=None, ssh_pubkey=None):
    if not password:
        raise ValueError('a Windows password is required')
    if target not in INSTALL_TO:
        raise ValueError('target must be vm or pc')
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,20}', user):
        raise ValueError('user name: letters, digits, . _ - (at most 20)')
    values = dict(SETTINGS, USER=user, PASSWORD=escape(password),
                  COMPUTER_NAME=computer_name or ('WIN11-VM' if target == 'vm' else '*'),
                  DISK=DISK_VM if target == 'vm' else '', INSTALL_TO=INSTALL_TO[target])
    text = (HERE / 'autounattend.template.xml').read_text()
    for key, value in values.items():
        text = text.replace('{{' + key + '}}', value)
    left = re.findall(r'\{\{(\w+)\}\}', text)
    if left != ['EXTRACT', 'FILES']:
        raise ValueError(f'template placeholders not filled: {left}')
    # Scripts last: their own text may contain {{ }} and must not be treated as placeholders.
    embedded = {name: (HERE / name).read_text() for name in EMBEDDED}
    if target == 'vm' and ssh_pubkey:   # test VMs only: the host checks them over SSH
        embedded['vm-ssh.ps1'] = (HERE / 'vm-ssh.ps1').read_text()
        embedded['vm-ssh.key'] = ssh_pubkey.strip() + '\n'
    files = '\n'.join(f'    <File path="{SCRIPTS}\\{name}">{escape(content)}</File>'
                      for name, content in embedded.items())
    text = text.replace('{{EXTRACT}}', escape((HERE / 'extract.ps1').read_text()))
    return text.replace('{{FILES}}', files)


def build(out, user, password, target, *, computer_name=None, ssh_pubkey=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    answer = out / 'autounattend.xml'
    fd = os.open(answer, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', newline='\n') as stream:
        stream.write(render(user, password, target, computer_name, ssh_pubkey))
    os.chmod(answer, 0o600)  # an older copy keeps its mode through O_TRUNC
    return answer


def split_wim(tree, run=subprocess.run):
    """Setup reads install.swm parts too; each part stays under the 4 GiB file limit."""
    wim = Path(tree) / 'sources' / 'install.wim'
    if not wim.is_file() or wim.stat().st_size <= WIM_LIMIT:
        return False
    run(['wimlib-imagex', 'split', str(wim), str(wim.with_suffix('.swm')), SWM_PART_MB], check=True)
    wim.unlink()
    return True


def _writable(tree):
    # Files extracted from an ISO are read-only; rmtree needs write access to every folder.
    for path in [Path(tree), *Path(tree).rglob('*')]:
        if not path.is_symlink():
            path.chmod(path.stat().st_mode | 0o700 if path.is_dir() else path.stat().st_mode | 0o200)


def merge(source, out, answer, run=subprocess.run):
    """<out>/win11-unattended.iso: the source ISO + autounattend.xml, booting with no key press."""
    out = Path(out)
    tree = out / '.win11-build'
    image = out / 'win11-unattended.iso'
    if tree.exists():
        _writable(tree)
        shutil.rmtree(tree)
    try:
        run(['7z', 'x', '-y', f'-o{tree}', str(source)], check=True, stdout=subprocess.DEVNULL)
        _writable(tree)
        shutil.copyfile(answer, tree / 'autounattend.xml')
        split_wim(tree, run)
        run(['xorriso', '-as', 'mkisofs', '-quiet', '-iso-level', '3', '-J', '-joliet-long', '-r',
             '-V', 'WIN11_UNATTENDED', '-o', str(image),
             '-b', 'boot/etfsboot.com', '-no-emul-boot', '-boot-load-size', '8',        # BIOS PCs
             '-eltorito-alt-boot', '-e', 'efi/microsoft/boot/efisys_noprompt.bin', '-no-emul-boot',  # UEFI, no key press
             str(tree)], check=True)
    finally:
        if tree.exists():
            _writable(tree)
            shutil.rmtree(tree)
    os.chmod(image, 0o600)  # it carries the answer file, so the password
    return image


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--user', required=True)
    parser.add_argument('--target', choices=('vm', 'pc'), required=True,
                        help='vm: wipes disk 0 without asking. pc: Setup asks which disk')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--merge', type=Path, metavar='WIN11_ISO',
                        help='also write <out>/win11-unattended.iso (needs 7z, wimlib-imagex, xorriso)')
    parser.add_argument('--computer-name')
    parser.add_argument('--ssh-pubkey', type=Path, metavar='PUBKEY',
                        help='vm only: install the OpenSSH server and trust this public key (host-run checks)')
    args = parser.parse_args(argv)
    password = getpass.getpass(f'Windows password for {args.user}: ')
    if getpass.getpass('Same password again: ') != password:
        print('the passwords differ; nothing written', file=sys.stderr)
        return 1
    if args.ssh_pubkey and args.target != 'vm':
        parser.error('--ssh-pubkey is for --target vm only')
    pubkey = args.ssh_pubkey.read_text() if args.ssh_pubkey else None
    answer = build(args.out, args.user, password, args.target, computer_name=args.computer_name, ssh_pubkey=pubkey)
    print(f'wrote {answer}')
    if args.merge:
        print(f'merging into a copy of {args.merge} (a few minutes)...')
        print(f'wrote {merge(args.merge, args.out, answer)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
