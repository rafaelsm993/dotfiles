"""Developer Keymap Sheet: pure-logic tests (no display needed).

Run from the repo root:
    /usr/bin/python3 -m unittest discover -s tests/python -p 'test_keymap_sheet.py'
"""
import importlib.util
import json
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # never leave __pycache__ in the repo

REPO = Path(__file__).resolve().parents[2]
APP_DIR = REPO / "apps" / "keymap-sheet"
sys.path.insert(0, str(APP_DIR))


def load_module(name):
    spec = importlib.util.spec_from_file_location(f"keymap_sheet_{name}", APP_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ks = load_module("settings")
mh = load_module("mangohud")
build = load_module("build")

INITIAL = b'{"theme":"auto","bindings":{}}\n'


class TempDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="keymap-sheet-test.")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "settings.json"

    def write(self, raw=INITIAL):
        self.path.write_bytes(raw)
        return ks.load(self.path)

    def assert_rejected(self, settings, raw, fragment):
        before = sorted(p.name for p in self.dir.iterdir())
        with self.assertRaises(ks.ValidationError) as caught:
            ks.save(self.path, settings, raw)
        self.assertIn(fragment, str(caught.exception))
        self.assertEqual(self.path.read_bytes(), raw, "a rejected save must write nothing")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before, "no temp files left")


CONF = b"""### MangoHud config
position=top-left
fps

toggle_hud=Shift_R+F12
"""


class MangoHud(TempDirCase):
    """The MangoHud overlay key: read from and written to MangoHud.conf."""

    def setUp(self):
        super().setUp()
        self.conf = self.dir / "MangoHud.conf"
        self.conf.write_bytes(CONF)

    def test_reads_the_configured_key_or_the_default(self):
        self.assertEqual(mh.load_mangohud(self.conf), ("Shift_R+F12", CONF))
        self.conf.write_bytes(b"fps\n")
        self.assertEqual(mh.load_mangohud(self.conf)[0], mh.MANGOHUD_DEFAULT)
        self.assertEqual(mh.load_mangohud(self.dir / "missing.conf"), (mh.MANGOHUD_DEFAULT, None))

    def test_save_replaces_only_the_toggle_line(self):
        _, raw = mh.load_mangohud(self.conf)
        written = mh.save_mangohud(self.conf, "Control_L+Alt_L+h", raw)
        self.assertEqual(written, CONF.replace(b"Shift_R+F12", b"Control_L+Alt_L+h"))
        self.assertEqual(self.conf.read_bytes(), written)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["MangoHud.conf"])

    def test_save_adds_the_line_when_missing(self):
        self.conf.write_bytes(b"fps")
        written = mh.save_mangohud(self.conf, "Shift_L+F8", b"fps")
        self.assertEqual(written, b"fps\ntoggle_hud=Shift_L+F8\n")

    def test_save_writes_through_the_stow_link(self):
        link = self.dir / "link.conf"
        link.symlink_to(self.conf)
        mh.save_mangohud(link, "Shift_L+F8", CONF)
        self.assertTrue(link.is_symlink())
        self.assertIn(b"toggle_hud=Shift_L+F8", self.conf.read_bytes())

    def test_refuses_a_changed_file_and_bad_keys(self):
        with self.assertRaises(ks.ConflictError):
            mh.save_mangohud(self.conf, "Shift_L+F8", b"other")
        for chord, fragment in (
            ("F8", "modifier"),
            ("Shift_R+F11", "toggle_hud_position"),
            ("Hyper_L+F8", "unknown"),
            ("Shift_L+Shift_L+F8", "once"),
            ("Shift_L+nosuchkey", "key"),
            ("SUPER+F8", "unknown"),
        ):
            with self.subTest(chord=chord):
                with self.assertRaises(ks.ValidationError) as caught:
                    mh.save_mangohud(self.conf, chord, CONF)
                self.assertIn(fragment, str(caught.exception))
        self.assertEqual(self.conf.read_bytes(), CONF)

    def test_refuses_a_key_hyprland_takes_first(self):
        index = [build.entry("Hyprland", "global", "SUPER + SHIFT + F", "window.fullscreen()")]
        problem = mh.mangohud_problem("Shift_R+Super_L+f", mh.hyprland_chords(index))
        self.assertIn("Hyprland", problem)
        self.assertIsNone(mh.mangohud_problem("Shift_R+Super_L+g", mh.hyprland_chords(index)))

    def test_capture_keeps_left_and_right_modifiers(self):
        self.assertEqual(mh.capture_mangohud("Shift_R", []), ("pending", None))
        self.assertEqual(mh.capture_mangohud("F12", ["Shift_R"]), ("chord", "Shift_R+F12"))
        self.assertEqual(mh.capture_mangohud("H", ["Alt_L", "Control_R"]), ("chord", "Control_R+Alt_L+h"))
        self.assertEqual(mh.capture_mangohud("Escape", []), ("cancel", None))
        self.assertEqual(mh.capture_mangohud("F8", [])[0], "invalid")

    def test_rows_show_it_editable_with_the_other_overlay_keys(self):
        rows = [row for row in ks.rows([], ks.validate(ks.DEFAULT_SETTINGS), "Control_L+F8") if row["app"] == "MangoHud"]
        self.assertEqual(rows[0]["key"], "Control_L+F8")
        self.assertTrue(rows[0]["editable"] and rows[0]["overridden"])
        self.assertEqual(rows[0]["action"], mh.MANGOHUD_ACTION)
        self.assertEqual({row["key"] for row in rows[1:]}, set(mh.MANGOHUD_BUILTIN_KEYS.values()))
        self.assertFalse(any(row["editable"] for row in rows[1:]))

    def test_other_keys_come_from_the_conf_with_builtin_fallback(self):
        raw = CONF + b"toggle_logging=Control_R+F2\n"
        others = mh.mangohud_other_keys(raw)
        self.assertEqual(others["toggle_logging"], "Control_R+F2")
        self.assertEqual(others["reload_cfg"], mh.MANGOHUD_BUILTIN_KEYS["reload_cfg"])
        self.assertIn("toggle_logging", mh.mangohud_problem("Control_R+F2", others=others))
        self.assertIsNone(mh.mangohud_problem("Shift_L+F2", others=others), "the old built-in key is free")
        rows = [row for row in ks.rows([], ks.validate(ks.DEFAULT_SETTINGS), "Control_R+F11", others)
                if row["app"] == "MangoHud" and not row["editable"]]
        self.assertIn("Control_R+F2", {row["key"] for row in rows})
        self.conf.write_bytes(raw)
        with self.assertRaises(ks.ValidationError):
            mh.save_mangohud(self.conf, "Control_R+F2", raw)  # taken by the conf's own logging key

    def test_repo_conf_puts_every_mangohud_key_on_right_ctrl(self):
        conf = REPO / "config/gaming/mangohud" / ".config" / "MangoHud" / "MangoHud.conf"
        chord, raw = mh.load_mangohud(conf)
        self.assertEqual(chord, "Control_R+F11")
        keys = [chord, *mh.mangohud_other_keys(raw).values()]
        self.assertTrue(all(key.startswith("Control_R+") for key in keys), keys)
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(any(key.endswith("+F12") for key in keys), "F12 is Print on the Aula F75")

    def test_repo_conf_holds_the_default_and_starts_hidden(self):
        conf = REPO / "config/gaming/mangohud" / ".config" / "MangoHud" / "MangoHud.conf"
        self.assertEqual(mh.load_mangohud(conf)[0], mh.MANGOHUD_DEFAULT)
        self.assertIsNone(mh.mangohud_problem(mh.MANGOHUD_DEFAULT))
        self.assertNotIn("F12", mh.MANGOHUD_DEFAULT, "F12 is Print on the Aula F75 (flameshot)")
        self.assertIn("no_display", conf.read_text().splitlines(), "every game starts with it hidden")

    def test_session_loads_mangohud_into_every_vulkan_game(self):
        env_file = REPO / "config/desktop/uwsm" / ".config" / "uwsm" / "env"
        out = subprocess.run(["/bin/sh", "-c", f'. "{env_file}"; echo "$MANGOHUD"'], capture_output=True,
                             text=True, env={"HOME": "/nonexistent", "PATH": "/usr/bin:/bin"}).stdout.strip()
        self.assertEqual(out, "1")

    def test_print_is_never_the_overlay_key(self):
        self.assertIn("key", mh.mangohud_problem("Shift_R+Print"))


class RepoSettingsFile(unittest.TestCase):
    def test_shipped_settings_hold_only_the_initial_preferences(self):
        data = json.loads((APP_DIR / "settings.json").read_text())
        self.assertEqual(ks.validate(data), data)
        self.assertLessEqual(set(data), {"theme", "bindings", "opacity"})

    def test_defaults_are_the_four_wezterm_events(self):
        self.assertEqual(
            ks.effective_bindings(ks.DEFAULT_SETTINGS),
            {
                "toggle-noctalia": "CTRL+SHIFT+P",
                "toggle-transparency": "CTRL+SHIFT+O",
                "increase-transparency": "CTRL+SHIFT+PageDown",
                "decrease-transparency": "CTRL+SHIFT+PageUp",
            },
        )


class LoadAndSave(TempDirCase):
    def test_missing_file_loads_defaults(self):
        settings, raw = ks.load(self.path)
        self.assertEqual(settings, {"theme": "auto", "bindings": {}})
        self.assertIsNone(raw)

    def test_save_round_trips_and_returns_the_exact_bytes_written(self):
        settings, raw = self.write()
        settings = ks.set_binding(settings, "toggle-noctalia", "CTRL+SHIFT+T")
        written = ks.save(self.path, settings, raw)
        self.assertEqual(self.path.read_bytes(), written)
        self.assertEqual(
            json.loads(written), {"theme": "auto", "bindings": {"toggle-noctalia": "CTRL+SHIFT+T"}}
        )
        self.assertEqual(ks.load(self.path), (settings, written))

    def test_save_leaves_no_temp_file_and_keeps_a_readable_mode(self):
        settings, raw = self.write()
        os.chmod(self.path, 0o644)
        ks.save(self.path, ks.set_theme(settings, "tokyo"), raw)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["settings.json"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o644)

    def test_save_refuses_when_the_file_changed_since_load(self):
        settings, raw = self.write()
        other = b'{"theme":"tokyo","bindings":{}}\n'
        self.path.write_bytes(other)  # another editor saved in between
        with self.assertRaises(ks.ConflictError):
            ks.save(self.path, ks.set_binding(settings, "toggle-noctalia", "CTRL+SHIFT+T"), raw)
        self.assertEqual(self.path.read_bytes(), other)

    def test_save_refuses_when_the_file_appeared_since_load(self):
        settings, raw = ks.load(self.path)
        self.path.write_bytes(INITIAL)
        with self.assertRaises(ks.ConflictError):
            ks.save(self.path, settings, raw)

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_read_only_checkout_reports_an_error_and_changes_nothing(self):
        settings, raw = self.write()
        os.chmod(self.dir, 0o500)
        self.addCleanup(os.chmod, self.dir, 0o700)
        with self.assertRaises(ks.SaveError):
            ks.save(self.path, ks.set_theme(settings, "tokyo"), raw)
        self.assertEqual(self.path.read_bytes(), INITIAL)

    def test_invalid_file_on_disk_is_reported_not_silently_replaced(self):
        self.path.write_bytes(b"{not json")
        with self.assertRaises(ks.ValidationError):
            ks.load(self.path)

    def test_writes_through_a_symlink_keep_the_link(self):
        self.write()
        link = self.dir / "link.json"
        link.symlink_to(self.path)
        settings, raw = ks.load(link)
        ks.save(link, ks.set_theme(settings, "tokyo"), raw)
        self.assertTrue(link.is_symlink())
        self.assertEqual(json.loads(self.path.read_text())["theme"], "tokyo")


class Overrides(TempDirCase):
    def test_reset_removes_only_the_chosen_override(self):
        settings, _ = self.write(
            b'{"theme":"tokyo","bindings":{"toggle-noctalia":"CTRL+SHIFT+T",'
            b'"toggle-transparency":"CTRL+ALT+O"},"opacity":0.8}\n'
        )
        reset = ks.reset_binding(settings, "toggle-noctalia")
        self.assertEqual(
            reset,
            {"theme": "tokyo", "bindings": {"toggle-transparency": "CTRL+ALT+O"}, "opacity": 0.8},
        )
        self.assertIn("toggle-noctalia", settings["bindings"], "the input is not mutated")

    def test_rebinding_to_the_default_stores_no_override(self):
        settings = ks.set_binding(ks.DEFAULT_SETTINGS, "toggle-noctalia", "CTRL+SHIFT+T")
        self.assertEqual(ks.set_binding(settings, "toggle-noctalia", "CTRL+SHIFT+P")["bindings"], {})

    def test_an_override_replaces_its_default_instead_of_adding_a_second_chord(self):
        settings = ks.set_binding(ks.DEFAULT_SETTINGS, "toggle-noctalia", "CTRL+SHIFT+T")
        chords = ks.effective_bindings(settings)
        self.assertEqual(chords["toggle-noctalia"], "CTRL+SHIFT+T")
        self.assertNotIn("CTRL+SHIFT+P", chords.values())

    def test_opacity_can_be_set_and_cleared(self):
        settings = ks.set_opacity(ks.DEFAULT_SETTINGS, 0.849)
        self.assertEqual(settings["opacity"], 0.85)
        self.assertNotIn("opacity", ks.set_opacity(settings, None))
        self.assertNotIn("opacity", ks.DEFAULT_SETTINGS)


class Validation(TempDirCase):
    def test_duplicate_chord_between_two_overrides(self):
        settings, raw = self.write()
        settings["bindings"] = {
            "toggle-noctalia": "CTRL+SHIFT+T",
            "toggle-transparency": "CTRL+SHIFT+T",
        }
        self.assert_rejected(settings, raw, "CTRL+SHIFT+T")

    def test_duplicate_chord_against_another_actions_default(self):
        settings, raw = self.write()
        settings["bindings"] = {"toggle-noctalia": "CTRL+SHIFT+O"}
        self.assert_rejected(settings, raw, "toggle-transparency")

    def test_swapping_two_chords_is_allowed(self):
        settings, raw = self.write()
        settings["bindings"] = {
            "toggle-noctalia": "CTRL+SHIFT+O",
            "toggle-transparency": "CTRL+SHIFT+P",
        }
        ks.save(self.path, settings, raw)
        self.assertEqual(ks.load(self.path)[0]["bindings"], settings["bindings"])

    def test_reserved_chords(self):
        settings, raw = self.write()
        for chord, owner in (
            ("CTRL+Space", "Herdr"),
            ("CTRL+SHIFT+C", "WezTerm"),
            ("CTRL+SHIFT+V", "WezTerm"),
            ("CTRL+SHIFT+L", "WezTerm"),
        ):
            with self.subTest(chord=chord):
                settings["bindings"] = {"toggle-noctalia": chord}
                self.assert_rejected(settings, raw, owner)

    def test_extra_reserved_chords_from_the_live_index(self):
        with self.assertRaises(ks.ValidationError):
            ks.validate(
                {"theme": "auto", "bindings": {"toggle-noctalia": "CTRL+SHIFT+K"}},
                reserved={"CTRL+SHIFT+K": "WezTerm: something new"},
            )

    def test_unknown_action_id(self):
        settings, raw = self.write()
        settings["bindings"] = {"close-window": "CTRL+SHIFT+T"}
        self.assert_rejected(settings, raw, "close-window")

    def test_malformed_chords(self):
        settings, raw = self.write()
        for chord in (
            "", "T", "SHIFT+T", "ctrl+shift+t", "CTRL+SHIFT+t", "SHIFT+CTRL+T", "CTRL+CTRL+T",
            "CTRL+", "CTRL+SHIFT", "CTRL|SHIFT+T", "CTRL+SHIFT+TT", "CTRL+pagedown",
            "CTRL+SHIFT+ T", "HYPER+T", "CTRL+SHIFT+F25", "CTRL+SHIFT+é", 5, None, ["CTRL+T"],
            "F5", "SHIFT+F12", "CTRL+Escape", "CTRL+Delete", "CTRL+SHIFT+1", "CTRL+,",
        ):
            with self.subTest(chord=chord):
                settings["bindings"] = {"toggle-noctalia": chord}
                self.assert_rejected(settings, raw, "toggle-noctalia")

    def test_well_formed_chords(self):
        for chord in (
            "CTRL+SHIFT+T", "CTRL+ALT+SHIFT+SUPER+T", "ALT+7", "SUPER+PageUp", "CTRL+ALT+PageDown",
            "CTRL+F5", "ALT+SHIFT+F12", "CTRL+Home", "ALT+LeftArrow", "CTRL+1",
        ):
            with self.subTest(chord=chord):
                data = {"theme": "auto", "bindings": {"toggle-noctalia": chord}}
                self.assertEqual(ks.validate(data), data)

    @unittest.skipUnless(shutil.which("wezterm"), "wezterm not installed")
    def test_every_accepted_key_name_loads_in_the_installed_wezterm(self):
        # One key name WezTerm does not know makes it drop the whole config.
        keys = sorted(ks.NAMED_KEYS) + ["t", "7"]
        config = self.dir / "probe.lua"
        config.write_text(
            "local wezterm = require 'wezterm'\n"
            "local config = wezterm.config_builder()\n"
            "config.disable_default_key_bindings = true\n"
            "config.keys = {}\n"
            "for _, key in ipairs { %s } do\n"
            "  table.insert(config.keys, { key = key, mods = 'CTRL|ALT',"
            " action = wezterm.action.EmitEvent('probe-' .. key) })\n"
            "end\n"
            "return config\n" % ", ".join(f"'{key}'" for key in keys)
        )
        scratch = {name: str(self.dir / name.lower()) for name in (
            "HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"
        )}
        for directory in scratch.values():
            os.mkdir(directory, 0o700)
        result = subprocess.run(
            ["wezterm", "--config-file", str(config), "show-keys"],
            capture_output=True, text=True, timeout=60, env={"PATH": os.environ["PATH"], **scratch},
        )
        for key in keys:
            with self.subTest(key=key):
                self.assertIn(f'EmitEvent("probe-{key}")', result.stdout)

    def test_opacity_out_of_range_or_not_a_number(self):
        settings, raw = self.write()
        for opacity in (0.49, 1.01, 0, -1, 2, "0.8", True, None, float("nan"), float("inf")):
            with self.subTest(opacity=opacity):
                self.assert_rejected({**settings, "opacity": opacity}, raw, "opacity")

    def test_opacity_bounds_are_inclusive(self):
        for opacity in (0.5, 0.75, 1, 1.0):
            with self.subTest(opacity=opacity):
                self.assertEqual(
                    ks.validate({"theme": "auto", "bindings": {}, "opacity": opacity})["opacity"], opacity
                )

    def test_unknown_theme(self):
        settings, raw = self.write()
        for theme in ("dark", "noctalia", "", None, 1):
            with self.subTest(theme=theme):
                self.assert_rejected({**settings, "theme": theme}, raw, "theme")

    def test_unknown_setting_and_wrong_shapes(self):
        settings, raw = self.write()
        self.assert_rejected({**settings, "font": "x"}, raw, "font")
        self.assert_rejected({**settings, "bindings": []}, raw, "bindings")
        self.assert_rejected([], raw, "object")

    def test_all_problems_are_reported_together(self):
        with self.assertRaises(ks.ValidationError) as caught:
            ks.validate({"theme": "dark", "bindings": {"nope": "CTRL+T"}, "opacity": 3})
        self.assertEqual(len(caught.exception.errors), 3)


class Capture(unittest.TestCase):
    """What the Change dialog does with each key press (GDK key names, held modifiers)."""

    def test_letters_digits_and_named_keys_become_canonical_chords(self):
        for name, mods, chord in (
            ("t", ["SHIFT", "CTRL"], "CTRL+SHIFT+T"),
            ("T", ["CTRL", "SHIFT"], "CTRL+SHIFT+T"),
            ("7", ["ALT"], "ALT+7"),
            ("Page_Down", ["CTRL", "SHIFT"], "CTRL+SHIFT+PageDown"),
            ("Prior", ["SUPER"], "SUPER+PageUp"),
            ("F5", ["CTRL"], "CTRL+F5"),
            ("Left", ["ALT"], "ALT+LeftArrow"),
            ("ISO_Left_Tab", ["CTRL", "SHIFT"], "CTRL+SHIFT+Tab"),
            ("space", ["CTRL", "SHIFT"], "CTRL+SHIFT+Space"),
        ):
            with self.subTest(name=name, mods=mods):
                self.assertEqual(ks.capture(name, mods), ("chord", chord))

    def test_a_modifier_alone_keeps_waiting(self):
        for name in ("Control_L", "Shift_R", "Alt_L", "Super_L", "Meta_L", "ISO_Level3_Shift"):
            self.assertEqual(ks.capture(name, ["CTRL"]), ("pending", None))

    def test_plain_escape_cancels(self):
        self.assertEqual(ks.capture("Escape", []), ("cancel", None))

    def test_unusable_keys_explain_why(self):
        for name, mods in (
            ("t", []), ("t", ["SHIFT"]), ("comma", ["CTRL"]), ("Escape", ["CTRL"]), ("F5", []),
            ("1", ["CTRL", "SHIFT"]), ("Delete", ["CTRL"]),
        ):
            with self.subTest(name=name, mods=mods):
                state, message = ks.capture(name, mods)
                self.assertEqual(state, "invalid")
                self.assertTrue(message)

    def test_the_unshifted_key_is_tried_when_the_typed_symbol_is_unusable(self):
        # The window passes [key as typed, key without Shift]: Ctrl+Shift+1 types "!".
        self.assertEqual(ks.capture_any(["P", "p"], ["CTRL", "SHIFT"]), ("chord", "CTRL+SHIFT+P"))
        self.assertEqual(ks.capture_any(["eacute", "2"], ["CTRL"]), ("chord", "CTRL+2"))
        state, message = ks.capture_any(["exclam", "1"], ["CTRL", "SHIFT"])
        self.assertEqual(state, "invalid")
        self.assertIn("SHIFT with a digit", message)
        self.assertEqual(ks.capture_any(["Shift_L", "Shift_L"], ["SHIFT"]), ("pending", None))
        self.assertEqual(ks.capture_any([], []), ("pending", None))

    def test_conflicts_are_reported_before_saving(self):
        settings = ks.DEFAULT_SETTINGS
        self.assertIsNone(ks.binding_problem(settings, "toggle-noctalia", "CTRL+SHIFT+T"))
        self.assertIn("Herdr", ks.binding_problem(settings, "toggle-noctalia", "CTRL+Space"))
        self.assertIn(
            "toggle-transparency", ks.binding_problem(settings, "toggle-noctalia", "CTRL+SHIFT+O")
        )
        self.assertIn(
            "taken", ks.binding_problem(settings, "toggle-noctalia", "CTRL+SHIFT+K", {"CTRL+SHIFT+K": "taken"})
        )


WEZTERM_LUA = """
config.mouse_bindings = {
  { event = { Up = { streak = 1, button = 'Left' } }, mods = 'NONE',
    action = act.CompleteSelection 'ClipboardAndPrimarySelection' },
}
config.keys = {
  { key = 'c', mods = 'CTRL|SHIFT', action = act.CopyTo 'Clipboard' },
  { key = "l", mods = "SHIFT|CTRL", action = act.ShowDebugOverlay },
  -- { key = 'x', mods = 'CTRL', action = act.Nop },
  { key = 'PageDown', mods = 'CTRL|SHIFT', action = act.EmitEvent 'increase-transparency' },
  { key = 'p', mods = 'CTRL|SHIFT', action = act.EmitEvent 'toggle-noctalia' },
}
"""

HERDR_TOML = """
[keys]
prefix = "ctrl+space"
split_vertical = ["prefix+backslash", "prefix+v"]
focus_pane_left = "prefix+h"

[[keys.command]]
key = "prefix+alt+g"
type = "popup"
command = "lazygit"
description = "lazygit <b>review</b> & diffs"
"""

HYPR_LUA = """
local terminal    = "wezterm"
local function noc(cmd) return hl.dsp.exec_cmd(noctCall .. cmd) end
local mainMod = "SUPER"
hl.bind(mainMod .. " + Return",     hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + space",       noc "panel-toggle launcher")
hl.bind(mainMod .. " + H",     hl.dsp.focus({ direction = "left" }),  { repeating = true })
hl.bind(mainMod .. " + SHIFT + R",   hl.dsp.layout("colresize -conf"))  -- cycle width reverse
-- hl.bind("F1", hl.dsp.exec_cmd("nope"))
hl.define_submap("resize", function()
    hl.bind("H",      hl.dsp.window.resize({ x = -resizeStep, y = 0, relative = true }), { repeating = true })
    for i = 1, 10 do
        local key = i % 10
        hl.bind(mainMod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    end
    hl.bind("Escape", hl.dsp.submap("reset"), { transparent = true })
end)
hl.bind("Print",                 hl.dsp.exec_cmd("flameshot gui --clipboard " .. flameshotSavePath),    { locked = true })
"""

FISH = """
if status is-interactive
    bind -M insert ctrl-r history-pager
    bind -M insert ctrl-f accept-autosuggestion  # take the suggestion
    bind alt-e 'edit_command_buffer; commandline -f repaint'
    # Forcing IPv4 makes it bind 127.0.0.1, which Windows can reach.
end
"""


def pairs(entries):
    return [(e["mode"], e["key"], e["description"]) for e in entries]


class Parsers(unittest.TestCase):
    def test_wezterm_keys(self):
        entries = build.parse_wezterm(WEZTERM_LUA)
        self.assertEqual({e["app"] for e in entries}, {"WezTerm"})
        self.assertEqual(
            pairs(entries),
            [
                ("", "CTRL+SHIFT+C", "CopyTo Clipboard"),
                ("", "CTRL+SHIFT+L", "ShowDebugOverlay"),
                ("", "CTRL+SHIFT+PageDown", "EmitEvent increase-transparency"),
                ("", "CTRL+SHIFT+P", "EmitEvent toggle-noctalia"),
            ],
        )
        self.assertEqual([e.get("action") for e in entries], [None, None, "increase-transparency", "toggle-noctalia"])

    def test_herdr_keys(self):
        self.assertEqual(
            pairs(build.parse_herdr(HERDR_TOML)),
            [
                ("", "ctrl+space", "prefix"),
                ("", "prefix+backslash", "split vertical"),
                ("", "prefix+v", "split vertical"),
                ("", "prefix+h", "focus pane left"),
                ("", "prefix+alt+g", "lazygit <b>review</b> & diffs"),
            ],
        )

    def test_hyprland_binds(self):
        self.assertEqual(
            pairs(build.parse_hyprland(HYPR_LUA)),
            [
                ("global", "SUPER + Return", 'exec_cmd("wezterm")'),
                ("global", "SUPER + space", 'noc "panel-toggle launcher"'),
                ("global", "SUPER + H", 'focus({ direction = "left" })'),
                ("global", "SUPER + SHIFT + R", 'layout("colresize -conf") (cycle width reverse)'),
                ("submap resize", "H", "window.resize({ x = -resizeStep, y = 0, relative = true })"),
                ("submap resize", "SUPER + <key>", "focus({ workspace = i }) [i = 1..10]"),
                ("submap resize", "Escape", 'submap("reset")'),
                ("global", "Print", 'exec_cmd("flameshot gui --clipboard " .. flameshotSavePath)'),
            ],
        )

    def test_fish_binds(self):
        self.assertEqual(
            pairs(build.parse_fish(FISH)),
            [
                ("insert", "ctrl-r", "history-pager"),
                ("insert", "ctrl-f", "accept-autosuggestion"),
                ("default", "alt-e", "edit_command_buffer; commandline -f repaint"),
            ],
        )

    def test_neovim_baseline_shows_the_leader_and_readable_modes(self):
        baseline = json.dumps(
            [
                {"mode": "n", "key": "  ", "description": "[ ] Find existing buffers"},
                {"mode": "x", "key": " sw", "description": "[S]earch current [W]ord"},
                {"mode": "i", "key": "<C-S>", "description": "signature help"},
            ]
        )
        self.assertEqual(
            pairs(build.parse_neovim(baseline, leader=" ")),
            [
                ("normal", "<leader><Space>", "[ ] Find existing buffers"),
                ("visual", "<leader>sw", "[S]earch current [W]ord"),
                ("insert", "<C-S>", "signature help"),
            ],
        )


class RealIndex(unittest.TestCase):
    """The read-only list comes from the repo's real config files."""

    @classmethod
    def setUpClass(cls):
        cls.index = build.build_index(REPO)

    def find(self, app, key):
        return [e for e in self.index if e["app"] == app and e["key"] == key]

    def test_every_source_contributes(self):
        self.assertEqual(
            list(dict.fromkeys(e["app"] for e in self.index)),
            ["WezTerm", "Neovim", "Herdr", "Fish", "Hyprland"],
        )

    def test_entries_have_exactly_the_text_fields(self):
        for entry in self.index:
            self.assertLessEqual({"app", "mode", "key", "description"}, set(entry))
            self.assertTrue(all(isinstance(value, str) for value in entry.values()), entry)
            self.assertTrue(entry["key"].strip(), entry)

    def test_neovim_matches_the_exported_baseline(self):
        baseline = json.loads((REPO / "tests/fixtures/keymaps-baseline.json").read_text())
        self.assertEqual(len([e for e in self.index if e["app"] == "Neovim"]), len(baseline))
        self.assertEqual(self.find("Neovim", "<leader>sf")[0]["description"], "[S]earch [F]iles")

    def test_known_shortcuts_from_each_config(self):
        self.assertTrue(self.find("WezTerm", "CTRL+SHIFT+C"))
        self.assertEqual(self.find("Herdr", "ctrl+space")[0]["description"], "prefix")
        self.assertTrue(self.find("Herdr", "prefix+alt+y"))
        self.assertTrue(self.find("Fish", "ctrl-r"))
        self.assertTrue(self.find("Hyprland", "SUPER + Return"))

    def test_missing_sources_are_skipped_not_fatal(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(build.build_index(empty), [])

    def test_exporter_prints_the_index_as_json_and_writes_nothing(self):
        before = sorted(p.name for p in APP_DIR.iterdir())
        result = subprocess.run(
            [sys.executable, "-B", str(APP_DIR / "build.py")], capture_output=True, text=True, check=True
        )
        self.assertEqual(json.loads(result.stdout), self.index)
        self.assertEqual(sorted(p.name for p in APP_DIR.iterdir()), before)


class RowsAndSearch(unittest.TestCase):
    INDEX = (
        build.parse_wezterm(WEZTERM_LUA)
        + build.parse_herdr(HERDR_TOML)
        + build.parse_hyprland(HYPR_LUA)
        + build.parse_fish(FISH)
    )

    def rows(self, settings=ks.DEFAULT_SETTINGS):
        return ks.rows(self.INDEX, settings)

    def test_only_the_four_wezterm_events_and_the_mangohud_key_are_editable(self):
        editable = [row for row in self.rows() if row["editable"]]
        self.assertEqual([row["action"] for row in editable], [*ks.ACTIONS, mh.MANGOHUD_ACTION])
        for row in self.rows():
            if row["app"] not in ("WezTerm", "MangoHud"):
                self.assertFalse(row["editable"], row)

    def test_editable_rows_replace_their_parsed_entries(self):
        keys = [row["key"] for row in self.rows() if row["app"] == "WezTerm"]
        self.assertEqual(len(keys), len(set(keys)), "an action is listed once")
        self.assertEqual(len(keys), 4 + 2)  # four events + copy + debug overlay

    def test_editable_rows_show_the_current_value_and_the_default(self):
        settings = ks.set_binding(ks.DEFAULT_SETTINGS, "toggle-noctalia", "CTRL+SHIFT+T")
        by_action = {row["action"]: row for row in self.rows(settings) if row["editable"]}
        self.assertEqual(by_action["toggle-noctalia"]["key"], "CTRL+SHIFT+T")
        self.assertEqual(by_action["toggle-noctalia"]["default"], "CTRL+SHIFT+P")
        self.assertTrue(by_action["toggle-noctalia"]["overridden"])
        self.assertEqual(by_action["toggle-transparency"]["key"], "CTRL+SHIFT+O")
        self.assertFalse(by_action["toggle-transparency"]["overridden"])

    def test_grouping_keeps_one_section_per_application(self):
        groups = ks.group(self.rows())
        self.assertEqual([app for app, _ in groups], ["WezTerm", "Herdr", "Hyprland", "Fish", "MangoHud"])
        self.assertEqual(sum(len(rows) for _, rows in groups), len(self.rows()))

    def test_search_covers_app_mode_key_and_description(self):
        rows = self.rows()
        for query, app, key in (
            ("fish", "Fish", "ctrl-r"),
            ("submap esc", "Hyprland", "Escape"),
            ("prefix+h", "Herdr", "prefix+h"),
            ("LAZYGIT", "Herdr", "prefix+alt+g"),
            ("pagedown", "WezTerm", "CTRL+SHIFT+PageDown"),
            ("toggle-noctalia", "WezTerm", "CTRL+SHIFT+P"),
        ):
            with self.subTest(query=query):
                found = [(row["app"], row["key"]) for row in ks.search(rows, query)]
                self.assertIn((app, key), found)

    def test_every_search_word_must_match(self):
        rows = self.rows()
        self.assertEqual(ks.search(rows, "fish zzz"), [])
        self.assertEqual([row["key"] for row in ks.search(rows, "  insert   ctrl-f ")], ["ctrl-f"])

    def test_empty_search_shows_everything(self):
        self.assertEqual(ks.search(self.rows(), "  "), self.rows())

    def test_labels_are_kept_as_plain_text(self):
        (row,) = ks.search(self.rows(), "<b>review</b> &")
        self.assertEqual(row["description"], "lazygit <b>review</b> & diffs")

    def test_reserved_chords_include_the_live_wezterm_keys_and_herdr_prefix(self):
        reserved = ks.reserved_chords(self.INDEX)
        self.assertLessEqual(set(ks.RESERVED), set(reserved))
        self.assertNotIn("CTRL+SHIFT+P", reserved, "an editable action's own default is not reserved")
        extra = build.parse_wezterm("{ key = 'k', mods = 'CTRL|SHIFT', action = act.Nop },")
        self.assertIn("CTRL+SHIFT+K", ks.reserved_chords(extra))
        moved = build.parse_herdr('[keys]\nprefix = "ctrl+b"\n')
        self.assertIn("CTRL+B", ks.reserved_chords(moved))


class LiveApply(TempDirCase):
    """Saving, the WezTerm acknowledgement and the temporary login override."""

    def setUp(self):
        super().setUp()
        self.runtime = self.dir / "run"
        self.runtime.mkdir()
        self.override = self.runtime / "dotfiles-terminal-theme"
        self.ack = self.runtime / "dotfiles-theme-ack"

    def test_an_explicit_theme_change_drops_the_temporary_login_override(self):
        old, raw = self.write()
        self.override.write_text("tokyo")
        payload = ks.commit(self.path, old, ks.set_theme(old, "tokyo"), raw, self.runtime)
        self.assertEqual(self.path.read_bytes(), payload)
        self.assertFalse(self.override.exists())

    def test_other_changes_keep_the_temporary_login_override(self):
        old, raw = self.write()
        self.override.write_text("tokyo")
        raw = ks.commit(self.path, old, ks.set_opacity(old, 0.8), raw, self.runtime)
        new = ks.set_binding(ks.load(self.path)[0], "toggle-noctalia", "CTRL+SHIFT+T")
        ks.commit(self.path, ks.load(self.path)[0], new, raw, self.runtime)
        self.assertEqual(self.override.read_text(), "tokyo")

    def test_a_rejected_theme_change_touches_nothing(self):
        old, raw = self.write()
        self.override.write_text("tokyo")
        with self.assertRaises(ks.ValidationError):
            ks.commit(self.path, old, ks.set_theme(old, "solarized"), raw, self.runtime)
        self.assertEqual(self.path.read_bytes(), INITIAL)
        self.assertTrue(self.override.exists())

    def test_commit_works_without_a_runtime_dir(self):
        old, raw = self.write()
        ks.commit(self.path, old, ks.set_theme(old, "tokyo"), raw, None)
        self.assertEqual(ks.load(self.path)[0]["theme"], "tokyo")

    def test_ack_with_the_exact_saved_bytes_means_applied(self):
        clock = iter([0.0, 0.5, 1.0]).__next__
        wait = ks.AckWait(self.runtime, INITIAL, clock=clock)
        self.assertIsNone(wait.poll(), "no ack yet: keep waiting")
        self.ack.write_bytes(INITIAL)
        self.assertEqual(wait.poll(), "Applied")

    def test_a_stale_or_different_ack_is_not_applied(self):
        self.ack.write_bytes(b'{"theme":"tokyo","bindings":{}}\n')
        clock = iter([0.0, 1.0, 2.9, 3.1]).__next__
        wait = ks.AckWait(self.runtime, INITIAL, clock=clock)
        self.assertIsNone(wait.poll())
        self.assertIsNone(wait.poll())
        self.assertEqual(wait.poll(), "Saved - applies when WezTerm starts")

    def test_the_wait_is_at_most_three_seconds(self):
        self.assertLessEqual(ks.ACK_TIMEOUT, 3.0)

    def test_without_a_runtime_dir_nothing_can_acknowledge(self):
        wait = ks.AckWait(None, INITIAL, clock=iter([0.0, 0.1]).__next__)
        self.assertEqual(wait.poll(), "Saved - applies when WezTerm starts")


class Colours(TempDirCase):
    TOKYO = {"mode": "tokyo", "surface": "#1a1b26", "on_surface": "#c0caf5", "primary": "#7aa2f7"}

    def palette(self, content):
        (self.dir / "dotfiles-palette.json").write_text(content)
        return ks.load_palette(self.dir)

    def test_tokyo_night_when_there_is_no_palette(self):
        self.assertEqual(ks.load_palette(self.dir), self.TOKYO)
        self.assertEqual(ks.load_palette(None), self.TOKYO)

    def test_noctalia_palette_is_used_when_present(self):
        noctalia = {"mode": "noctalia", "surface": "#101418", "on_surface": "#E0E2E8", "primary": "#9ccbfb"}
        self.assertEqual(self.palette(json.dumps({**noctalia, "extra": 1})), noctalia)

    def test_broken_or_hostile_palettes_fall_back_to_tokyo_night(self):
        good = {"mode": "noctalia", "surface": "#101418", "on_surface": "#e0e2e8", "primary": "#9ccbfb"}
        for content in (
            "{nope",
            "[]",
            json.dumps({**good, "primary": "red; } window { background: url(http://x) "}),
            json.dumps({**good, "surface": "#12345"}),
            json.dumps({**good, "mode": "light"}),
            json.dumps({k: v for k, v in good.items() if k != "on_surface"}),
            json.dumps({**good, "primary": 7}),
        ):
            with self.subTest(content=content):
                self.assertEqual(self.palette(content), self.TOKYO)

    def test_css_uses_only_the_three_palette_colours(self):
        palette = {"mode": "noctalia", "surface": "#101418", "on_surface": "#e0e2e8", "primary": "#9ccbfb"}
        css = ks.css(palette)
        for colour in ("#101418", "#e0e2e8", "#9ccbfb"):
            self.assertIn(colour, css)
        self.assertEqual(set(re.findall(r"#[0-9a-fA-F]{6}\b", css)), {"#101418", "#e0e2e8", "#9ccbfb"})
        self.assertNotIn("url(", css)
        self.assertNotIn("@import", css)

    def test_effective_theme_is_shown_separately_from_the_saved_choice(self):
        noctalia = {**self.TOKYO, "mode": "noctalia"}
        self.assertEqual(ks.effective_theme("auto", noctalia), "Noctalia")
        self.assertEqual(ks.effective_theme("tokyo", noctalia), "Tokyo Night")
        self.assertTrue(ks.effective_theme("auto", self.TOKYO).startswith("Tokyo Night ("))


PACKAGE = REPO / "config/apps/keymap-sheet" / ".local"
LAUNCHER = PACKAGE / "bin" / "dotfiles-keymaps"
DESKTOP = PACKAGE / "share" / "applications" / "dotfiles-keymaps.desktop"
ICON = PACKAGE / "share" / "icons" / "hicolor" / "scalable" / "apps" / "dotfiles-keymaps.svg"

DESKTOP_ENTRY = """\
[Desktop Entry]
Type=Application
Name=Developer Keymap Sheet
Comment=Search shortcuts and adjust keyboard, theme and transparency settings
Exec=sh -c "exec \\\\"\\\\$HOME/.local/bin/dotfiles-keymaps\\\\""
Icon=dotfiles-keymaps
Terminal=false
Categories=Development;
Keywords=shortcuts;keybindings;settings;keymaps;Neovim;Hermes;Herdr;Yazi;
StartupNotify=false
"""


class Launcher(TempDirCase):
    """The stowed launcher finds the repo through its own real path."""

    def install(self, with_app=True):
        repo = self.dir / "my dot files"
        target = repo / "config/apps/keymap-sheet" / ".local" / "bin" / "dotfiles-keymaps"
        target.parent.mkdir(parents=True)
        (repo / "bootstrap.fish").touch()
        shutil.copy(LAUNCHER, target)
        if with_app:
            app = repo / "apps" / "keymap-sheet" / "app.py"
            app.parent.mkdir(parents=True)
            app.write_text("import os, sys\nprint('APP', os.path.realpath(__file__), sys.argv[1:])\n")
        link = self.dir / "home of me" / ".local" / "bin" / "dotfiles-keymaps"
        link.parent.mkdir(parents=True)
        link.symlink_to(target)  # what `stow keymap-sheet` creates
        return repo, link

    def run_launcher(self, link, *args):
        return subprocess.run(
            [str(link), *args], capture_output=True, text=True, cwd="/", env={"PATH": "/usr/bin:/bin"}
        )

    def test_launcher_is_executable(self):
        self.assertTrue(os.access(LAUNCHER, os.X_OK))

    def test_runs_the_app_from_the_real_repo_through_a_symlink_with_spaces(self):
        repo, link = self.install()
        result = self.run_launcher(link, "--smoke", "two words")
        self.assertEqual(result.returncode, 0, result.stderr)
        app = os.path.realpath(repo / "apps" / "keymap-sheet" / "app.py")
        self.assertEqual(result.stdout.strip(), f"APP {app} ['--smoke', 'two words']")

    def test_fails_clearly_when_the_app_is_missing(self):
        repo, link = self.install(with_app=False)
        result = self.run_launcher(link)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("apps/keymap-sheet/app.py", result.stderr)
        self.assertIn(os.path.realpath(repo), result.stderr)

    def test_launcher_leaves_no_bytecode_in_the_repo(self):
        repo, link = self.install()
        self.run_launcher(link)
        self.assertEqual([p for p in repo.rglob("__pycache__")], [])


class DesktopEntry(unittest.TestCase):
    def test_desktop_entry_is_exactly_the_planned_one(self):
        self.assertEqual(DESKTOP.read_text(), DESKTOP_ENTRY)

    def test_app_launcher_session_finds_the_command(self):
        # Launchers (Noctalia) inherit the uwsm session PATH, not fish's; the
        # entry's bare Exec only resolves if ~/.local/bin is on it.
        env_file = REPO / "config/desktop/uwsm" / ".config" / "uwsm" / "env"
        with tempfile.TemporaryDirectory() as home:
            bin_dir = Path(home, ".local", "bin")
            bin_dir.mkdir(parents=True)
            (bin_dir / "dotfiles-keymaps").write_text("#!/bin/sh\n")
            (bin_dir / "dotfiles-keymaps").chmod(0o755)
            script = f'. "{env_file}"; . "{env_file}"; command -v dotfiles-keymaps; echo "$PATH"'
            out = subprocess.run(["/bin/sh", "-c", script], capture_output=True, text=True,
                                 env={"HOME": home, "PATH": "/usr/bin:/bin"}).stdout.splitlines()
        self.assertEqual(out[0], str(bin_dir / "dotfiles-keymaps"))
        self.assertEqual(out[1].split(":").count(str(bin_dir)), 1, "sourcing twice must not repeat it")

    def test_entry_starts_without_local_bin_on_path(self):
        # A launcher started before (or without) the uwsm PATH change must
        # still start the sheet: GLib parses Exec like Noctalia's launcher.
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
        except (ImportError, ValueError):
            self.skipTest("PyGObject not installed")
        with tempfile.TemporaryDirectory() as home:
            bin_dir = Path(home, ".local", "bin")
            bin_dir.mkdir(parents=True)
            marker = Path(home, "started")
            fake = bin_dir / "dotfiles-keymaps"
            fake.write_text(f'#!/bin/sh\necho "$@" > "{marker}"\n')
            fake.chmod(0o755)
            info = Gio.DesktopAppInfo.new_from_filename(str(DESKTOP))
            context = Gio.AppLaunchContext()
            context.setenv("HOME", home)
            context.setenv("PATH", "/usr/bin:/bin")
            self.assertTrue(info.launch([], context))
            for _ in range(50):
                if marker.exists():
                    break
                time.sleep(0.1)
            self.assertTrue(marker.exists(), "Exec did not reach ~/.local/bin/dotfiles-keymaps")

    @unittest.skipUnless(shutil.which("desktop-file-validate"), "desktop-file-utils not installed")
    def test_desktop_entry_validates(self):
        result = subprocess.run(["desktop-file-validate", str(DESKTOP)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # The planned entry has two main categories, which only draws a "hint:" line.
        for line in (result.stdout + result.stderr).splitlines():
            self.assertIn(": hint: ", line)

    def test_icon_is_a_self_contained_svg(self):
        import xml.etree.ElementTree as ET

        root = ET.parse(ICON).getroot()
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        text = ICON.read_text()
        for remote in ("href", "<script", "<image", "http://", "https://"):
            self.assertNotIn(remote, text.replace('xmlns="http://www.w3.org/2000/svg"', ""))


class Boundaries(unittest.TestCase):
    """No shell, no network, plain-text labels, two scoped configuration targets."""

    ALLOWED_IMPORTS = {
        "gi", "json", "math", "os", "re", "shlex", "sys", "tempfile", "time", "tomllib",
        "settings", "build", "storage", "mangohud",
    }

    def sources(self):
        return {name: (APP_DIR / name).read_text() for name in ("app.py", "settings.py", "build.py", "storage.py", "mangohud.py")}

    def test_modules_import_only_the_allowlist(self):
        for name, source in self.sources().items():
            imported = set()
            for node in ast.walk(ast.parse(source, name)):
                if isinstance(node, ast.Import):
                    imported |= {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom):
                    imported.add((node.module or "").split(".")[0])
            self.assertLessEqual(imported, self.ALLOWED_IMPORTS, name)

    def test_no_process_spawning_or_markup_rendering(self):
        for name, source in self.sources().items():
            for banned in ("os.system", "os.popen", "os.exec", "os.spawn", "set_markup", "use_markup", "eval("):
                self.assertNotIn(banned, source, f"{banned} in {name}")

    def test_pure_logic_does_not_need_gtk(self):
        for name in ("settings.py", "build.py", "storage.py", "mangohud.py"):
            self.assertNotIn("gi", {
                alias.name.split(".")[0]
                for node in ast.walk(ast.parse(self.sources()[name]))
                if isinstance(node, ast.Import)
                for alias in node.names
            })

    def test_app_directory_holds_no_generated_files(self):
        names = sorted(p.name for p in APP_DIR.iterdir())
        self.assertEqual([n for n in names if n.startswith((".", "__")) or n.endswith((".pyc", ".tmp"))], [])
        self.assertLessEqual({"README.md", "app.py", "build.py", "settings.json", "settings.py"}, set(names))

    @unittest.skipUnless(os.environ.get("KEYMAP_SHEET_SMOKE") == "1", "set KEYMAP_SHEET_SMOKE=1 (shows a window)")
    def test_gtk_smoke_start(self):
        result = subprocess.run(
            ["/usr/bin/python3", "-B", str(APP_DIR / "app.py"), "--smoke"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()