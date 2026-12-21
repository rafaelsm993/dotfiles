import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / 'config/apps/swash/.local/bin/dotfiles-screenshot'
PNG = b'\x89PNG\r\n\x1a\nfixture-image'


def load():
    loader = importlib.machinery.SourceFileLoader('screenshot', str(LAUNCHER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Screenshot(unittest.TestCase):
    def setUp(self):
        self.module = load()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / 'with spaces/Screenshots'
        self.calls = []
        self.sleep = []

    def run_command(self, args, **kwargs):
        self.calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, b'10,20 100x90\n' if args[0] == 'slurp' else PNG, b'')

    def capture(self, mode='region', **kwargs):
        return self.module.capture(mode, directory=self.directory, run=self.run_command,
                                   sleep=self.sleep.append, **kwargs)

    def test_region_opens_in_memory_without_saving_or_copying(self):
        self.assertEqual(self.capture(), 0)
        self.assertEqual([c[0][0] for c in self.calls], ['slurp', 'grim', 'swash'])
        self.assertEqual(self.calls[1][0], ['grim', '-g', '10,20 100x90', '-'])
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.calls[2][0][:3], ['swash', '--stdin', '--name'])
        self.assertTrue(self.calls[2][0][3].endswith('.png'))
        self.assertEqual(self.calls[2][1]['input'], PNG)

    def test_cli_refuses_missing_dependency_before_capture(self):
        from unittest.mock import patch
        with patch.object(self.module.shutil, 'which', return_value=None), patch.object(self.module, 'capture') as capture:
            self.assertEqual(self.module.main(['region']), 1)
            capture.assert_not_called()

    def test_cli_rejects_bad_delay_or_mode(self):
        for args in (['region', '--delay', '-1'], ['unknown']):
            with self.assertRaises(SystemExit) as error:
                self.module.main(args)
            self.assertEqual(error.exception.code, 2)

    def test_clipboard_failure_does_not_open_editor(self):
        def failed(args, **kwargs):
            if args[0] == 'wl-copy':
                raise subprocess.CalledProcessError(1, args)
            return self.run_command(args, **kwargs)
        with self.assertRaises(subprocess.CalledProcessError):
            self.module.capture('clipboard', directory=self.directory, run=failed)
        self.assertNotIn('swash', [c[0][0] for c in self.calls])

    def test_full_opens_in_memory_without_selector_or_saving(self):
        self.assertEqual(self.capture('full'), 0)
        self.assertEqual([c[0][0] for c in self.calls], ['grim', 'swash'])
        self.assertEqual(self.calls[0][0], ['grim', '-'])
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.calls[1][1]['input'], PNG)

    def test_clipboard_does_not_create_a_directory(self):
        self.assertEqual(self.capture('clipboard'), 0)
        self.assertFalse(self.directory.exists())
        self.assertEqual([c[0][0] for c in self.calls], ['grim', 'wl-copy'])

    def test_delay_happens_before_selection(self):
        def sleep(seconds):
            self.assertEqual(self.calls, [])
            self.sleep.append(seconds)
        self.assertEqual(self.module.capture('region', 3, directory=self.directory,
                                            run=self.run_command, sleep=sleep), 0)
        self.assertEqual(self.sleep, [3])

    def test_cancel_is_a_noop(self):
        def cancelled(args, **kwargs):
            self.calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 1, b'', b'')
        self.assertEqual(self.module.capture('region', directory=self.directory, run=cancelled), 0)
        self.assertFalse(self.directory.exists())
        self.assertEqual(len(self.calls), 1)

    def test_selector_error_is_not_cancel(self):
        def failed(args, **kwargs):
            return subprocess.CompletedProcess(args, 1, b'', b'cannot connect to display')
        with self.assertRaisesRegex(RuntimeError, 'slurp'):
            self.module.capture('region', directory=self.directory, run=failed)

    def test_invalid_capture_does_not_touch_clipboard_or_files(self):
        def empty(args, **kwargs):
            self.calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, b'not a png', b'')
        with self.assertRaisesRegex(RuntimeError, 'PNG'):
            self.module.capture('full', directory=self.directory, run=empty)
        self.assertFalse(self.directory.exists())
        self.assertEqual(len(self.calls), 1)

    def test_capture_failure_does_not_touch_clipboard_or_files(self):
        def failed(args, **kwargs):
            raise subprocess.CalledProcessError(1, args, stderr=b'capture denied')
        with self.assertRaises(subprocess.CalledProcessError):
            self.module.capture('full', directory=self.directory, run=failed)
        self.assertFalse(self.directory.exists())

    def test_two_captures_do_not_create_any_files(self):
        self.capture('full')
        self.capture('full')
        self.assertFalse(self.directory.exists())


if __name__ == '__main__':
    unittest.main()
