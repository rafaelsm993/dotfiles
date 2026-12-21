"""Acceptance contract for MangoHud's native, ordered preset cycle."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
HUD = ROOT / 'config/gaming/mangohud/.config/MangoHud'


def options(text):
    result = {}
    for line in text.splitlines():
        line = line.split('#', 1)[0].strip()
        if line:
            key, sep, value = line.partition('=')
            result[key.strip()] = value.strip() if sep else '1'
    return result


class MangoHudPresets(unittest.TestCase):
    def test_native_cycle_keeps_shortcuts_and_hidden_start(self):
        config = options((HUD / 'MangoHud.conf').read_text())
        self.assertEqual(config.get('preset'), '1,2,3')
        self.assertEqual(config.get('no_display'), '1')
        for key, function in [('F11', 'toggle_hud'), ('F10', 'toggle_hud_position'),
                              ('F9', 'toggle_preset'), ('F8', 'reset_fps_metrics'),
                              ('F1', 'toggle_fps_limit'), ('F2', 'toggle_logging'),
                              ('F3', 'upload_log'), ('F4', 'reload_cfg')]:
            self.assertEqual(config[function], 'Control_R+' + key)
        # Global telemetry would override all three native preset sections.
        for key in ('fps', 'frametime', 'frame_timing', 'cpu_stats', 'gpu_stats', 'ram', 'vram'):
            self.assertNotIn(key, config)
        self.assertEqual(config['font_size'], '20')
        self.assertEqual(config['background_alpha'], '0.4')

    def test_three_distinct_safe_telemetry_profiles(self):
        path = HUD / 'presets.conf'
        self.assertTrue(path.exists(), 'Native presets.conf is missing')
        import configparser
        parser = configparser.ConfigParser(allow_no_value=True)
        parser.read(path)
        self.assertEqual(parser.sections(), ['preset 1', 'preset 2', 'preset 3'])
        profiles = [options('\n'.join(
            k + '=' + (v if v is not None else '1') for k, v in parser[s].items()
        )) for s in parser.sections()]
        minimal, balanced, full = profiles
        for profile in profiles:
            self.assertEqual(profile['legacy_layout'], '0')
            self.assertEqual(profile['fps'], '1')
            for key in ('full', 'inherit', 'exec', 'output_folder', 'autostart_log',
                        'upload_logs', 'fps_limit', 'vsync', 'gl_vsync', 'fcat'):
                self.assertNotIn(key, profile)
        self.assertEqual(minimal['horizontal'], '1')
        self.assertEqual(minimal['horizontal_stretch'], '0')
        for key in ('cpu_stats', 'gpu_stats', 'frametime', 'frame_timing'):
            self.assertEqual(minimal[key], '0')
        for key in ('cpu_stats', 'gpu_stats', 'cpu_temp', 'gpu_temp', 'ram', 'vram',
                    'frametime', 'frame_timing'):
            self.assertEqual(balanced[key], '1')
        self.assertEqual(balanced['fps_metrics'], 'avg,0.01')
        for key in ('cpu_power', 'cpu_mhz', 'core_load', 'core_type', 'gpu_core_clock',
                    'gpu_mem_clock', 'gpu_junction_temp', 'gpu_mem_temp', 'gpu_power',
                    'gpu_power_limit', 'gpu_fan', 'gpu_voltage', 'cpu_efficiency',
                    'gpu_efficiency', 'procmem', 'proc_vram', 'io_read', 'io_write',
                    'network', 'swap', 'vulkan_driver', 'wine', 'present_mode', 'resolution',
                    'display_server', 'throttling_status', 'frame_timing_detailed'):
            self.assertEqual(full.get(key), '1', key)
        self.assertEqual(full['fps_metrics'], 'avg,0.01,0.001')


if __name__ == '__main__':
    unittest.main()
