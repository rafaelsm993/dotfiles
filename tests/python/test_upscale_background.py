"""apps/screen-themes/upscale.py builds an ultrawide login background from an upstream clip."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load():
    path = ROOT / 'apps/screen-themes/upscale.py'
    spec = importlib.util.spec_from_file_location('screen_theme_upscale', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UpscaleBackground(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def test_fill_matches_the_greeter_fill_mode(self):
        self.assertEqual(self.module.fill(3440, 1440),
                         'scale=3440:1440:force_original_aspect_ratio=increase:flags=lanczos,crop=3440:1440')

    def test_upscale_uses_the_anime_video_model_at_2x_with_bundled_models(self):
        argv = self.module.upscale_argv('/opt/esr/realesrgan-ncnn-vulkan', Path('in'), Path('out'), 1)
        self.assertEqual(argv, ['/opt/esr/realesrgan-ncnn-vulkan', '-i', 'in', '-o', 'out',
                                '-m', '/opt/esr/models', '-n', 'realesr-animevideov3', '-s', '2',
                                '-f', 'png', '-g', '1'])

    def test_encode_is_silent_high_quality_h264_at_the_source_rate(self):
        argv = self.module.encode_argv(Path('big'), '25/1', 3440, 1440, Path('out.mp4'))
        joined = ' '.join(argv)
        for part in ('-framerate 25/1', '-c:v libx264', '-crf 16', '-pix_fmt yuv420p',
                     '-movflags +faststart', '-an'):
            self.assertIn(part, joined)
        self.assertEqual(argv[argv.index('-vf') + 1], self.module.fill(3440, 1440))
        self.assertEqual(argv[-1], 'out.mp4')

    def test_pipeline_order_output_names_and_mangohud_guard(self):
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))

        with tempfile.TemporaryDirectory() as out, \
                patch.object(self.module.subprocess, 'run', side_effect=fake_run), \
                patch.object(self.module, 'frame_rate', return_value='25/1'):
            video, still = self.module.upscale(Path('/src/rei.mp4'), Path('/src/rei.png'), Path(out),
                                               '/opt/esr/realesrgan-ncnn-vulkan', 1, 3440, 1440)
        programs = [Path(argv[0]).name for argv, _ in calls]
        self.assertEqual(programs, ['ffmpeg', 'realesrgan-ncnn-vulkan', 'ffmpeg', 'realesrgan-ncnn-vulkan', 'ffmpeg'])
        self.assertEqual((video.name, still.name), ('rei-3440x1440.mp4', 'rei-3440x1440.png'))
        for _, kwargs in calls:
            self.assertTrue(kwargs['check'])
            self.assertEqual(kwargs['env']['DISABLE_MANGOHUD'], '1')


if __name__ == '__main__':
    unittest.main()
