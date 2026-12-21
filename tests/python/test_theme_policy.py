"""Hermes and Yazi follow the effective palette that WezTerm publishes."""
import importlib.util
import json
import os
import re
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('theme_sync', ROOT / 'config/terminal/wezterm/.config/wezterm/theme-sync.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

TOKYO = {'mode': 'tokyo', 'surface': '#1a1b26', 'on_surface': '#c0caf5', 'primary': '#7aa2f7',
         'secondary': '#bb9af7', 'on_secondary': '#1a1b26', 'error': '#f7768e'}
LIGHT = {'mode': 'noctalia', 'surface': '#eeeeee', 'on_surface': '#171717', 'primary': '#e7e9ee',
         'secondary': '#eeeeee', 'on_secondary': '#000000', 'error': '#b00020'}
FAKE_HERMES = """#!/bin/sh
case "$2" in
  get) cat "$HOME/skin" 2>/dev/null || echo default ;;
  set) echo "$4" > "$HOME/skin" ;;
  path) echo "$HOME/.hermes/config.yaml" ;;
esac
"""


def ratio(fg, bg):
    a, b = sync.luminance(fg), sync.luminance(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


class Render(unittest.TestCase):
    def test_no_shell_is_tokyo_night_not_the_hermes_default(self):
        skin = json.loads(sync.render(TOKYO))
        self.assertEqual(skin['name'], 'tokyo-night-sync')
        self.assertEqual(skin['colors']['ui_accent'], '#7aa2f7')
        self.assertEqual(skin['colors']['ui_text'], '#c0caf5')
        self.assertEqual(skin['colors']['ui_ok'], '#9ece6a')
        self.assertNotIn('background', skin['colors'])

    def test_every_role_is_readable_on_dark_light_and_same_colour_palettes(self):
        mid = dict(LIGHT, surface='#777777', primary='#777777', secondary='#787878')
        for palette in (TOKYO, LIGHT, mid):
            skin = json.loads(sync.render(palette))
            for role, colour in skin['colors'].items():
                if role.endswith('_bg'):
                    continue  # backgrounds equal the surface, not text drawn on top of it
                self.assertGreaterEqual(ratio(colour, palette['surface']), 4.5, f'{role} on {palette["surface"]}')
        self.assertEqual(json.loads(sync.render(LIGHT))['name'], 'noctalia-sync')

    def test_dim_colours_are_lifted_not_replaced_by_white(self):
        # A real Noctalia palette: the purple secondary is too dark on the navy surface.
        live = {'mode': 'noctalia', 'surface': '#0d1e30', 'on_surface': '#f2f2f3', 'primary': '#67a2e4',
                'secondary': '#605cd6', 'on_secondary': '#e6eff8', 'error': '#fd4663'}
        skin = json.loads(sync.render(live))['colors']
        border = skin['ui_border']
        self.assertNotIn(border, ('#ffffff', '#000000'), 'still the palette colour, only lighter')
        r, g, b = (int(border[i:i + 2], 16) for i in (1, 3, 5))
        self.assertTrue(b > r > g, f'{border} keeps the purple hue of #605cd6')
        self.assertGreaterEqual(ratio(border, live['surface']), 4.5)
        self.assertEqual(skin['ui_accent'], '#67a2e4', 'readable colours stay exact')

    def test_footer_and_session_name_do_not_inherit_default_gold(self):
        for palette in (TOKYO, LIGHT):
            colors = json.loads(sync.render(palette))['colors']
            accent = sync.readable(palette['primary'], palette['surface'])
            self.assertEqual(colors.get('status_bar_strong'), accent)
            self.assertEqual(colors.get('status_bar_bg'), palette['surface'])
            self.assertEqual(colors.get('status_bar_dim'), colors['banner_dim'])
            self.assertEqual(colors['ui_label'], accent, 'session name above the answer uses the accent')
            self.assertEqual(colors['response_border'], accent)

    def test_invalid_palette_is_rejected(self):
        with self.assertRaises(ValueError):
            sync.render({'mode': 'noctalia', 'surface': 'red'})


class Propagate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        launcher = self.home / '.local/bin/hermes'
        launcher.parent.mkdir(parents=True)
        launcher.write_text(FAKE_HERMES)
        launcher.chmod(0o755)
        self.palette = self.home / 'dotfiles-palette.json'
        self.old = dict(os.environ)
        os.environ.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / '.config'))
        os.environ.pop('DOTFILES_HERMES_PROFILE', None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.old)
        self.tmp.cleanup()

    def publish(self, palette):
        self.palette.write_text(json.dumps(palette))

    def skin(self):
        return (self.home / 'skin').read_text().strip()

    def test_hermes_switches_between_the_two_managed_skins(self):
        self.publish(TOKYO)
        sync.sync_hermes(self.palette)
        self.assertEqual(self.skin(), 'tokyo-night-sync')
        target = self.home / '.hermes/skins/tokyo-night-sync.yaml'
        first = target.stat().st_mtime_ns
        sync.sync_hermes(self.palette)
        self.assertEqual(target.stat().st_mtime_ns, first, 'unchanged palette rewrote the skin')
        self.publish(LIGHT)
        sync.sync_hermes(self.palette)
        self.assertEqual(self.skin(), 'noctalia-sync')
        self.assertTrue((self.home / '.hermes/skins/noctalia-sync.yaml').exists())

    def test_a_skin_the_user_picked_is_left_alone(self):
        (self.home / 'skin').write_text('mono\n')
        self.publish(TOKYO)
        sync.sync_hermes(self.palette)
        self.assertEqual(self.skin(), 'mono')
        self.assertFalse((self.home / '.hermes/skins').exists())

    def test_yazi_uses_its_terminal_default_without_the_shell(self):
        theme = self.home / '.config/yazi/theme.toml'
        theme.parent.mkdir(parents=True)
        theme.write_text('[flavor]\ndark = "noctalia"\nlight = "noctalia"\n\n[mgr]\nratio = [1, 2, 3]\n')
        reloads = []
        self.publish(TOKYO)
        sync.sync_yazi(self.palette, reload=lambda: reloads.append(1))
        self.assertEqual(theme.read_text(), '[flavor]\ndark = ""\nlight = ""\n\n[mgr]\nratio = [1, 2, 3]\n')
        sync.sync_yazi(self.palette, reload=lambda: reloads.append(1))
        self.assertEqual(len(reloads), 1, 'unchanged selector reloaded Yazi')
        self.publish(LIGHT)
        sync.sync_yazi(self.palette, reload=lambda: reloads.append(1))
        self.assertEqual(len(reloads), 1, 'selected a flavor that is not installed')
        flavor = theme.parent / 'flavors/noctalia.yazi/flavor.toml'
        flavor.parent.mkdir(parents=True)
        flavor.write_text('')
        sync.sync_yazi(self.palette, reload=lambda: reloads.append(1))
        self.assertIn('dark = "noctalia"\nlight = "noctalia"', theme.read_text())
        self.assertEqual(len(reloads), 2)

    def test_yazi_without_a_theme_file_is_not_created(self):
        self.publish(TOKYO)
        sync.sync_yazi(self.palette, reload=lambda: self.fail('reloaded'))
        self.assertFalse((self.home / '.config/yazi').exists())


class Prompt(unittest.TestCase):
    def test_prompt_roles_are_readable_and_tokyo_is_exact(self):
        self.assertEqual(sync.prompt_colors(TOKYO)['frame'], '#7aa2f7')
        self.assertEqual(sync.prompt_colors(TOKYO)['vcs'], '#7dcfff')
        mid = dict(LIGHT, surface='#777777', primary='#777777', secondary='#787878')
        for palette in (TOKYO, LIGHT, mid):
            colors = sync.prompt_colors(palette)
            self.assertEqual(set(colors), {'frame', 'info', 'vcs', 'path', 'icon', 'highlight', 'error'})
            for role, colour in colors.items():
                self.assertGreaterEqual(ratio(colour, palette['surface']), 4.5, f'{role} on {palette["surface"]}')

    def test_prompt_file_is_written_once_per_palette(self):
        with tempfile.TemporaryDirectory() as tmp:
            palette = Path(tmp) / 'dotfiles-palette.json'
            palette.write_text(json.dumps(LIGHT))
            sync.sync_prompt(palette)
            target = Path(tmp) / 'dotfiles-prompt.env'
            lines = dict(line.split('=') for line in target.read_text().split())
            self.assertEqual(lines['frame'], sync.prompt_colors(LIGHT)['frame'])
            first = target.stat().st_mtime_ns
            sync.sync_prompt(palette)
            self.assertEqual(target.stat().st_mtime_ns, first)

    def test_oh_my_posh_config_uses_only_palette_roles(self):
        config = json.loads((ROOT / 'config/shell/fish/.config/fish/tokyo.omp.json').read_text())
        roles = set(config['palette'])
        self.assertEqual(roles, {'frame', 'info', 'vcs', 'path', 'icon', 'highlight', 'error'})
        text = json.dumps({k: v for k, v in config.items() if k != 'palette'})
        battery = {'#40c4ff', '#ff5722', '#4caf50', '#f36943'}  # charge state, intentionally fixed
        self.assertEqual(set(re.findall(r'#[0-9a-fA-F]{6}', text)) - battery, set())


if __name__ == '__main__':
    unittest.main()