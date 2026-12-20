import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ascii_import', ROOT / 'scripts/fastfetch-ascii-import.py')
assert spec and spec.loader
ascii_import = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ascii_import)

FULL, EMPTY = '\u28ff', '\u2800'


class ResizeTest(unittest.TestCase):
    def test_every_art_gets_the_target_height(self):
        for lines in (10, 40):
            art = [FULL * 20] * lines
            out = ascii_import.resize(art, target_lines=16, max_width=48, stretch=1.0)
            self.assertEqual(len(out), 16)

    def test_keeps_proportions_with_the_stretch(self):
        square = [FULL * 10] * 10  # 20 x 40 dots
        out = ascii_import.resize(square, target_lines=20, max_width=48, stretch=1.25)
        self.assertEqual(len(out), 20)
        self.assertEqual(len(out[0]), 16)  # twice as tall, width x2 / 1.25

    def test_wide_arts_are_capped(self):
        out = ascii_import.resize([FULL * 100] * 30, target_lines=16, max_width=48, stretch=1.0)
        self.assertLessEqual(max(map(len, out)), 48)
        self.assertGreaterEqual(len(out), ascii_import.MIN_TARGET_LINES)
        self.assertIsNone(ascii_import.resize([FULL * 120] * 10, target_lines=16, max_width=48, stretch=1.0))

    def test_shape_survives(self):
        # Left half drawn, right half empty: still split after resizing.
        out = ascii_import.resize([FULL * 10 + EMPTY * 10] * 20, target_lines=12, max_width=48, stretch=1.0)
        self.assertTrue(all(line.startswith(FULL) and not line.endswith(FULL) for line in out))

    def test_text_arts_are_skipped(self):
        self.assertIsNone(ascii_import.resize(['hello', FULL * 2]))

    def test_fit_resizes_own_arts_in_place(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            big, small = Path(tmp, 'big.txt'), Path(tmp, 'small.txt')
            big.write_text('\n' + '\n'.join([FULL * 20 + '\U0001f528'] * 40) + '\n\n')
            small.write_text(FULL * 3 + '\n')
            self.assertIn('stray symbols dropped', ascii_import.fit(big))
            lines = big.read_text().splitlines()
            self.assertEqual(len(lines), ascii_import.TARGET_LINES)
            self.assertTrue(all(set(line) <= set(FULL) for line in lines))
            self.assertEqual(ascii_import.fit(small), 'already fits')
            self.assertEqual(small.read_text(), FULL * 3 + '\n')


if __name__ == '__main__':
    unittest.main()
