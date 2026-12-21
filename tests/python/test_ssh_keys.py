"""dotfiles-ssh-keys keeps SSH key passphrases in the login keyring and loads
them into the user ssh-agent at login. Every external tool is a fake on PATH."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'config/shell/ssh/.local/bin/dotfiles-ssh-keys'
UNIT = ROOT / 'config/shell/ssh/.config/systemd/user/dotfiles-ssh-keys.service'

# A tiny keyring: one file per (attribute, value) pair, holding the secret.
FAKE_SECRET_TOOL = r'''#!/usr/bin/env python3
import hashlib, os, pathlib, sys
store = pathlib.Path(os.environ['FAKE_KEYRING'])
args = sys.argv[1:]
log = store / 'calls'
with log.open('a') as f:
    f.write(' '.join(args) + '\n')
if os.environ.get('FAKE_KEYRING_LOCKED'):
    sys.exit(1)
command = args.pop(0)
options = [a for a in args if a.startswith('-')]
pairs = [a for a in args if not a.startswith('-')]
name = store / hashlib.sha1(' '.join(pairs).encode()).hexdigest()
if command == 'store':
    name.write_bytes(sys.stdin.buffer.read())
elif command == 'lookup':
    if not name.exists():
        sys.exit(1)
    sys.stdout.buffer.write(name.read_bytes())
elif command == 'clear':
    name.unlink(missing_ok=True)
'''

FAKE_SSH_ADD = r'''#!/usr/bin/env python3
import os, pathlib, subprocess, sys
state = pathlib.Path(os.environ['FAKE_AGENT'])
loaded = state / 'loaded'
if sys.argv[1:] == ['-l']:
    print(loaded.read_text() if loaded.exists() else 'The agent has no identities.', end='')
    sys.exit(0 if loaded.exists() else 1)
key = sys.argv[-1]
assert os.environ.get('SSH_ASKPASS_REQUIRE') == 'force'
given = subprocess.run([os.environ['SSH_ASKPASS'], 'Enter passphrase for ' + key + ':'],
                       capture_output=True, text=True).stdout.rstrip('\n')
if given != (state / 'passphrase').read_text():
    sys.exit(1)
with loaded.open('a') as f:
    f.write('256 SHA256:fp-' + pathlib.Path(key).name + ' comment (ED25519)\n')
'''

FAKE_SSH_KEYGEN = r'''#!/bin/sh
# ssh-keygen -lf KEY.pub
name=$(basename "$3" .pub)
echo "256 SHA256:fp-$name comment (ED25519)"
'''


def load_module():
    loader = importlib.machinery.SourceFileLoader('dotfiles_ssh_keys', str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class SshKeys(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home, self.bin, self.keyring, self.agent = (tmp / n for n in ('home', 'bin', 'keyring', 'agent'))
        for d in (self.home / '.ssh', self.bin, self.keyring, self.agent):
            d.mkdir(parents=True)
        for name, body in (('secret-tool', FAKE_SECRET_TOOL), ('ssh-add', FAKE_SSH_ADD),
                           ('ssh-keygen', FAKE_SSH_KEYGEN)):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        self.key = self.home / '.ssh/id_ed25519_github'
        self.key.write_text('private')
        (self.home / '.ssh/id_ed25519_github.pub').write_text('public')
        (self.agent / 'passphrase').write_text('correct horse')
        self.env = dict(os.environ, HOME=str(self.home), PATH=f'{self.bin}:/usr/bin:/bin',
                        FAKE_KEYRING=str(self.keyring), FAKE_AGENT=str(self.agent))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.module = load_module()

    def run_script(self, *args):
        return subprocess.run([str(SCRIPT), *args], env=self.env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def remember(self, passphrase):
        with patch('getpass.getpass', return_value=passphrase):
            return self.module.remember(self.key)

    def loaded(self):
        path = self.agent / 'loaded'
        return path.read_text() if path.exists() else ''

    def test_remember_stores_in_login_keyring_and_loads_the_key(self):
        self.assertEqual(self.remember('correct horse'), 0)
        self.assertIn('fp-id_ed25519_github', self.loaded())
        calls = (self.keyring / 'calls').read_text()
        self.assertIn('--collection=/org/freedesktop/secrets/collection/login', calls)

    def test_wrong_passphrase_is_not_kept(self):
        self.assertEqual(self.remember('wrong'), 1)
        self.assertEqual(self.loaded(), '')
        self.assertEqual(self.run_script('load').returncode, 0)  # nothing stored, nothing to load
        self.assertEqual(self.loaded(), '')

    def test_login_load_uses_the_keyring_without_prompting(self):
        self.assertEqual(self.remember('correct horse'), 0)
        (self.agent / 'loaded').unlink()  # fresh login: empty agent
        result = self.run_script('load')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('fp-id_ed25519_github', self.loaded())

    def test_load_skips_keys_already_in_the_agent(self):
        self.assertEqual(self.remember('correct horse'), 0)
        (self.agent / 'passphrase').write_text('changed')  # a re-add would now fail
        self.assertEqual(self.run_script('load').returncode, 0)

    def test_load_with_locked_keyring_does_not_fail_the_session(self):
        self.assertEqual(self.remember('correct horse'), 0)
        (self.agent / 'loaded').unlink()
        result = subprocess.run([str(SCRIPT), 'load'], env=dict(self.env, FAKE_KEYRING_LOCKED='1'),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.loaded(), '')

    def test_forget_removes_the_saved_passphrase(self):
        self.assertEqual(self.remember('correct horse'), 0)
        self.assertEqual(self.run_script('forget', str(self.key)).returncode, 0)
        (self.agent / 'loaded').unlink()
        self.run_script('load')
        self.assertEqual(self.loaded(), '')

    def test_status_reports_without_printing_the_secret(self):
        self.assertEqual(self.remember('correct horse'), 0)
        result = self.run_script('status')
        self.assertEqual(result.returncode, 0)
        self.assertIn('id_ed25519_github: remembered', result.stdout)
        self.assertNotIn('correct horse', result.stdout + result.stderr)

    def test_remember_refuses_without_a_terminal(self):
        result = self.run_script('remember', str(self.key))
        self.assertEqual(result.returncode, 2)
        self.assertIn('terminal', result.stderr)

    def test_login_unit_runs_load_against_the_user_agent(self):
        text = UNIT.read_text()
        self.assertIn('ExecStart=%h/.local/bin/dotfiles-ssh-keys load', text)
        self.assertIn('Environment=SSH_AUTH_SOCK=%t/ssh-agent.socket', text)
        self.assertIn('WantedBy=graphical-session.target', text)

    def test_systemd_launched_apps_get_the_agent(self):
        # Obsidian (Flatpak) and anything started by the systemd user manager only
        # forward the agent when the manager's own environment has SSH_AUTH_SOCK.
        conf = ROOT / 'config/desktop/uwsm/.config/environment.d/10-ssh-agent.conf'
        generator = Path('/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator')
        if not generator.exists():
            self.skipTest('systemd environment.d generator not installed')
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'environment.d'
            target.mkdir()
            (target / conf.name).write_text(conf.read_text())
            out = subprocess.run([str(generator)], capture_output=True, text=True, check=True,
                                 env={'XDG_RUNTIME_DIR': '/run/user/4242', 'XDG_CONFIG_HOME': tmp,
                                      'HOME': tmp}).stdout
        self.assertIn('SSH_AUTH_SOCK=/run/user/4242/ssh-agent.socket', out)


if __name__ == '__main__':
    unittest.main()
