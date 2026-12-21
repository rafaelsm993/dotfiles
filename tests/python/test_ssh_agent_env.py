"""Shells must reach the user ssh-agent even when an inherited SSH_AUTH_SOCK is dead."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CONF = ROOT / 'config/shell/fish/.config/fish/conf.d/ssh-agent.fish'


def resolved(env):
    result = subprocess.run(['fish', '--no-config', '-c', f'source {CONF}; echo $SSH_AUTH_SOCK'],
                            env=env, capture_output=True, text=True, check=True)
    return result.stdout.strip()


class SshAgentEnv(unittest.TestCase):
    def setUp(self):
        # AF_UNIX paths are limited to ~107 bytes; the gate's TMPDIR is deep.
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        self.agent = self.tmp / 'ssh-agent.socket'
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(self.agent))
        self.addCleanup(server.close)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=str(self.tmp))

    def test_dangling_inherited_socket_falls_back_to_user_agent(self):
        dead = self.tmp / 'herdr.sock.agent'
        dead.symlink_to(self.tmp / 'herdr.sock.unavailable')
        self.assertEqual(resolved(dict(self.env, SSH_AUTH_SOCK=str(dead))), str(self.agent))

    def test_missing_socket_falls_back_to_user_agent(self):
        env = {k: v for k, v in self.env.items() if k != 'SSH_AUTH_SOCK'}
        self.assertEqual(resolved(env), str(self.agent))

    def test_live_forwarded_socket_is_kept(self):
        other = self.tmp / 'forwarded'
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(other))
        self.addCleanup(server.close)
        self.assertEqual(resolved(dict(self.env, SSH_AUTH_SOCK=str(other))), str(other))


if __name__ == '__main__':
    unittest.main()
