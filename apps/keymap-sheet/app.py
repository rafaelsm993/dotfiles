#!/usr/bin/python3
"""Developer Keymap Sheet: one GTK 4 window to search every shortcut and change a few.

Editable: theme, opacity, the four WezTerm events (see settings.ACTIONS) and MangoHud's
overlay key. Read-only: everything else, parsed from the repo's configs by build.py.
Files written: settings.json next to this script, and the toggle_hud line of the repo's
MangoHud.conf; all rules live in settings.py.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)

import gi  # noqa: E402

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import build  # noqa: E402
import settings as ks
import mangohud as mh  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
SETTINGS = os.path.join(HERE, "settings.json")
MANGOHUD = os.path.join(REPO, "config", "gaming", "mangohud", ".config", "MangoHud", "MangoHud.conf")
APPEARANCE = {"app": "Appearance", "description": "theme auto noctalia tokyo night opacity transparency"}
HELD = (
    (Gdk.ModifierType.CONTROL_MASK, "CTRL"),
    (Gdk.ModifierType.ALT_MASK, "ALT"),
    (Gdk.ModifierType.SHIFT_MASK, "SHIFT"),
    (Gdk.ModifierType.SUPER_MASK, "SUPER"),
    (Gdk.ModifierType.META_MASK, "SUPER"),
)
VERTICAL = Gtk.Orientation.VERTICAL


def label(text, *classes, **properties):
    """A plain-text label: config descriptions are never interpreted as markup."""
    properties.setdefault("xalign", 0)
    widget = Gtk.Label(label=text, **properties)
    for name in classes:
        widget.add_css_class(name)
    return widget


def key_names(display, keyval, keycode):
    """GDK names to try for a key press: the key as typed, then the unshifted key
    (so Shift+1 is '1', not 'exclam')."""
    names = [Gdk.keyval_name(Gdk.keyval_to_lower(keyval)) or ""]
    found, keys, keyvals = display.map_keycode(keycode)
    if found:
        names += [Gdk.keyval_name(value) or "" for key, value in zip(keys, keyvals) if key.level == 0]
    return names


class Sheet(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Developer Keymap Sheet", default_width=800, default_height=760)
        self.add_css_class("sheet")
        self.runtime = os.environ.get("XDG_RUNTIME_DIR") or None
        self.index = build.build_index(REPO)
        self.reserved = ks.reserved_chords(self.index)
        self.hyprland = mh.hyprland_chords(self.index)
        self.busy = False  # True while widgets are being set from the settings
        self.matches = set()
        self.opacity_timer = 0
        self.ack_round = 0
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            self.get_display(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.restyle()
        self.load()
        self.build()
        self.refresh()
        self.say(
            self.problem
            or f"{len(self.rows)} shortcuts · theme, opacity, {len(ks.ACTIONS)} WezTerm keys"
            " and the MangoHud overlay key are editable"
        )
        self.search.grab_focus()

    # ── state ────────────────────────────────────────────────────────────────

    def load(self):
        try:
            self.settings, self.raw = ks.load(SETTINGS)
            self.problem = None
        except (ks.ValidationError, OSError) as error:
            self.settings, self.raw = ks.validate(ks.DEFAULT_SETTINGS), None
            self.problem = f"Editing is off until settings.json is fixed: {error}"
        try:
            self.mangohud, self.mangohud_raw = mh.load_mangohud(MANGOHUD)
        except OSError:
            self.mangohud, self.mangohud_raw = mh.MANGOHUD_DEFAULT, None
        self.mangohud_others = mh.mangohud_other_keys(self.mangohud_raw)

    def restyle(self):
        self.palette = ks.load_palette(self.runtime)
        self.css.load_from_string(ks.css(self.palette))

    def say(self, text):
        self.status.set_label(text)

    def commit(self, new):
        """Validate + save + wait for WezTerm's ack. On any error nothing is written."""
        try:
            payload = ks.commit(SETTINGS, self.settings, new, self.raw, self.runtime, self.reserved)
        except ks.ValidationError as error:
            self.say(f"Not saved: {error}")
        except ks.ConflictError:
            self.load()
            self.say(self.problem or "Not saved: settings.json changed on disk. Reloaded it; try again.")
        except ks.SaveError as error:
            self.say(f"Not saved: {error}")
        else:
            self.settings, self.raw = ks.validate(new, self.reserved), payload
            self.say("Saved, waiting for WezTerm…")
            self.ack_round += 1
            GLib.timeout_add(100, self.poll_ack, ks.AckWait(self.runtime, payload), self.ack_round)
        self.refresh()

    def commit_mangohud(self, chord):
        """Write MangoHud's overlay key; running games reload MangoHud.conf on their own."""
        try:
            self.mangohud_raw = mh.save_mangohud(MANGOHUD, chord, self.mangohud_raw, self.hyprland)
        except ks.ValidationError as error:
            self.say(f"Not saved: {error}")
        except ks.ConflictError:
            self.load()
            self.say("Not saved: MangoHud.conf changed on disk. Reloaded it; try again.")
        except ks.SaveError as error:
            self.say(f"Not saved: {error}")
        else:
            self.mangohud = chord
            self.say(f"Saved: MangoHud overlay is now {chord} (running games pick it up)")
        self.refresh()

    def reset(self, row):
        if row.data["action"] == mh.MANGOHUD_ACTION:
            self.commit_mangohud(mh.MANGOHUD_DEFAULT)
        else:
            self.commit(ks.reset_binding(self.settings, row.data["action"]))

    def poll_ack(self, wait, ack_round):
        if ack_round != self.ack_round:
            return False  # a newer save is being waited for
        result = wait.poll()
        if result is None:
            return True
        self.say(result)
        self.restyle()  # the shell palette may have changed with the theme
        self.refresh()
        return False

    # ── widgets ──────────────────────────────────────────────────────────────

    def build(self):
        root = Gtk.Box(
            orientation=VERTICAL, spacing=8, margin_top=12, margin_bottom=10, margin_start=14, margin_end=14
        )
        self.set_child(root)
        self.search = Gtk.SearchEntry(placeholder_text="Search app, mode, key or description")
        self.search.set_key_capture_widget(self)  # typing anywhere searches
        self.search.connect("search-changed", self.filter)
        root.append(self.search)

        body = Gtk.Box(orientation=VERTICAL)
        body.append(self.build_appearance())
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=False)
        self.list.set_placeholder(label("No shortcut matches", "dim", margin_top=20))
        self.rows = [self.build_row(data) for data in ks.rows(self.index, self.settings, self.mangohud, self.mangohud_others)]
        for row in self.rows:
            self.list.append(row)
        self.list.set_filter_func(lambda row: id(row.data) in self.matches)
        self.list.set_header_func(self.header)
        self.list.connect("row-activated", lambda _list, row: self.change(row))
        body.append(self.list)
        root.append(Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=body))

        self.status = label("", "dim", wrap=True)
        root.append(self.status)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)

    def build_appearance(self):
        box = Gtk.Box(orientation=VERTICAL, spacing=6)
        box.append(label("Appearance", "heading"))

        line = Gtk.Box(spacing=12)
        line.append(label("Theme", width_chars=8))
        self.themes = {}
        for theme, title in ks.THEMES.items():
            button = Gtk.ToggleButton(label=title)
            if self.themes:
                button.set_group(next(iter(self.themes.values())))
            button.connect("toggled", self.on_theme, theme)
            self.themes[theme] = button
            line.append(button)
        self.effective = label("", "dim", hexpand=True, wrap=True)
        line.append(self.effective)
        box.append(line)

        line = Gtk.Box(spacing=12)
        line.append(label("Opacity", width_chars=8))
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, ks.OPACITY_MIN, ks.OPACITY_MAX, 0.05)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.connect("value-changed", self.on_opacity)
        line.append(self.scale)
        self.opacity_value = label("", "key", width_chars=8)
        line.append(self.opacity_value)
        self.opacity_reset = Gtk.Button(label="Reset", tooltip_text="Back to the WezTerm default")
        self.opacity_reset.connect("clicked", lambda _button: self.commit(ks.set_opacity(self.settings, None)))
        line.append(self.opacity_reset)
        box.append(line)
        self.appearance = box
        return box

    def build_row(self, data):
        row = Gtk.ListBoxRow()
        row.data = data
        box = Gtk.Box(spacing=12)
        row.key = label(
            data["key"], "key", width_chars=24, max_width_chars=24, wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR, valign=Gtk.Align.CENTER,
        )
        box.append(row.key)
        box.append(label(data["mode"], "dim", width_chars=13, max_width_chars=13, wrap=True))
        box.append(label(data["description"], hexpand=True, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR))
        if data["editable"]:
            row.note = label("", "dim")
            row.change = Gtk.Button(label="Change", valign=Gtk.Align.CENTER)
            row.change.connect("clicked", lambda _button: self.change(row))
            row.reset = Gtk.Button(label="Reset", valign=Gtk.Align.CENTER)
            row.reset.connect("clicked", lambda _button: self.reset(row))
            for widget in (row.note, row.change, row.reset):
                box.append(widget)
        row.set_child(box)
        return row

    def header(self, row, before):
        if before is None or before.data["app"] != row.data["app"]:
            row.set_header(label(row.data["app"], "heading"))
        else:
            row.set_header(None)

    def refresh(self):
        """Set every widget from self.settings (the saved state)."""
        self.busy = True
        editing = self.problem is None
        theme, opacity = self.settings["theme"], self.settings.get("opacity")
        self.themes[theme].set_active(True)
        for button in self.themes.values():
            button.set_sensitive(editing)
        self.effective.set_label(f"In effect: {ks.effective_theme(theme, self.palette)}")
        self.scale.set_value(ks.OPACITY_MAX if opacity is None else opacity)
        self.scale.set_sensitive(editing)
        self.opacity_value.set_label("default" if opacity is None else f"{opacity:.2f}")
        self.opacity_reset.set_sensitive(editing and opacity is not None)
        for row, data in zip(self.rows, ks.rows(self.index, self.settings, self.mangohud, self.mangohud_others)):
            row.data = data
            if data["editable"]:
                usable = editing or data["action"] == mh.MANGOHUD_ACTION  # its own file
                row.key.set_label(data["key"])
                row.note.set_label(f"default {data['default']}" if data["overridden"] else "")
                row.change.set_sensitive(usable)
                row.reset.set_sensitive(usable and data["overridden"])
        self.busy = False
        self.filter()

    def filter(self, *_):
        query = self.search.get_text()
        self.matches = {id(data) for data in ks.search([row.data for row in self.rows], query)}
        self.list.invalidate_filter()
        self.list.invalidate_headers()
        self.appearance.set_visible(bool(ks.search([APPEARANCE], query)))

    # ── input ────────────────────────────────────────────────────────────────

    def on_key(self, _controller, keyval, _keycode, state):
        if keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
                self.search.grab_focus()
            else:
                self.close()
            return True
        if keyval == Gdk.KEY_f and state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        focus = self.get_focus()
        if keyval == Gdk.KEY_Down and focus is not None and focus.is_ancestor(self.search):
            for row in self.rows:
                if id(row.data) in self.matches:
                    self.list.select_row(row)
                    row.grab_focus()
                    return True
        return False

    def on_theme(self, button, theme):
        if not self.busy and button.get_active() and theme != self.settings["theme"]:
            self.commit(ks.set_theme(self.settings, theme))

    def on_opacity(self, scale):
        if self.busy:
            return
        self.opacity_value.set_label(f"{scale.get_value():.2f}")
        if self.opacity_timer:
            GLib.source_remove(self.opacity_timer)
        self.opacity_timer = GLib.timeout_add(350, self.save_opacity)  # save once the slider rests

    def save_opacity(self):
        self.opacity_timer = 0
        self.commit(ks.set_opacity(self.settings, self.scale.get_value()))
        return False

    def change(self, row):
        """Capture a replacement chord for an editable row. Enter saves, Esc cancels."""
        data = row.data
        mangohud = data.get("action") == mh.MANGOHUD_ACTION
        if not data["editable"] or (self.problem and not mangohud):
            return None
        dialog = Gtk.Window(transient_for=self, modal=True, title="Change shortcut", resizable=False)
        dialog.add_css_class("sheet")
        box = Gtk.Box(
            orientation=VERTICAL, spacing=8, margin_top=16, margin_bottom=16, margin_start=18, margin_end=18
        )
        dialog.set_child(box)
        box.append(label(data["description"], wrap=True))
        box.append(label(f"Now {data['key']} · default {data['default']}", "dim"))
        shown = label("Press the new shortcut", "big", xalign=0.5, width_chars=30)
        box.append(shown)
        hint = label("Esc cancels", "dim", wrap=True, max_width_chars=44)
        box.append(hint)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        save = Gtk.Button(label="Save", sensitive=False)
        buttons.append(cancel)
        buttons.append(save)
        box.append(buttons)
        chosen = []
        pressed = []  # MangoHud: modifier keys held, by name (it tells Shift_L from Shift_R)

        def finish(*_):
            dialog.close()
            if chosen and mangohud:
                self.commit_mangohud(chosen[0])
            elif chosen:
                self.commit(ks.set_binding(self.settings, data["action"], chosen[0]))

        def on_release(_controller, keyval, _keycode, _state):
            name = Gdk.keyval_name(keyval) or ""
            if name in pressed:
                pressed.remove(name)

        def on_key(_controller, keyval, keycode, state):
            held = {name for mask, name in HELD if state & mask}
            names = key_names(dialog.get_display(), keyval, keycode)
            if names[0] in ("Return", "KP_Enter") and not held and chosen:
                finish()
                return True
            if mangohud:
                name = Gdk.keyval_name(keyval) or ""
                if name in mh.MANGOHUD_MODIFIERS and name not in pressed:
                    pressed.append(name)
                typed = [name for name in names if name]
                key = next((name for name in typed if name.lower() in mh.MANGOHUD_KEYS or name in mh.MANGOHUD_KEYS), typed[0])
                kind, value = mh.capture_mangohud(key, pressed)
            else:
                kind, value = ks.capture_any([name for name in names if name], held)
            if kind == "cancel":
                dialog.close()
            elif kind != "pending":
                chosen.clear()
                problem = value if kind == "invalid" else None
                shown.set_label(value if kind == "chord" else "Press the new shortcut")
                if kind == "chord":
                    if value == data["key"]:
                        problem = "That is already the current shortcut."
                    elif mangohud:
                        problem = mh.mangohud_problem(value, self.hyprland, self.mangohud_others)
                    else:
                        problem = ks.binding_problem(self.settings, data["action"], value, self.reserved)
                    if not problem:
                        chosen.append(value)
                hint.set_label(problem or "Enter saves · Esc cancels")
                save.set_sensitive(bool(chosen))
            return True  # nothing typed here reaches the buttons or the main window

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", on_key)
        keys.connect("key-released", on_release)
        dialog.add_controller(keys)
        cancel.connect("clicked", lambda _button: dialog.close())
        save.connect("clicked", finish)
        dialog.present()
        return dialog


def main(argv):
    smoke = argv[1:] == ["--smoke"]
    if argv[1:] and not smoke:
        print("usage: dotfiles-keymaps [--smoke]", file=sys.stderr)
        return 2
    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        print("dotfiles-keymaps: no display to open a window on (WAYLAND_DISPLAY/DISPLAY)", file=sys.stderr)
        return 1
    GLib.set_prgname("dotfiles-keymaps")  # Wayland app id = desktop entry name, so the icon matches
    app = Gtk.Application(flags=Gio.ApplicationFlags.NON_UNIQUE)
    failed = []

    def guarded(function):
        # PyGObject only prints exceptions raised in callbacks; turn them into exit code 1.
        def run(*args):
            try:
                return function(*args)
            except Exception:  # noqa: BLE001
                sys.excepthook(*sys.exc_info())
                failed.append(True)
                app.quit()
                return False
        return run

    def smoke_test(window):
        window.search.set_text("leader")
        window.filter()
        dialog = window.change(window.rows[0])
        names = key_names(window.get_display(), Gdk.KEY_p, 33)
        dialog.close()
        overlay = next(row for row in window.rows if row.data.get("action") == mh.MANGOHUD_ACTION)
        window.change(overlay).close()
        print(
            f"SMOKE OK: {len(window.rows)} rows, {len(window.matches)} match 'leader', "
            f"palette {window.palette['mode']}, keycode 33 -> {names}, MangoHud {overlay.data['key']}, "
            f"status: {window.status.get_label()}"
        )
        app.quit()
        return False

    def activate(_app):
        window = Sheet(app)
        window.present()
        if smoke:
            GLib.timeout_add(400, guarded(smoke_test), window)

    app.connect("activate", guarded(activate))
    code = app.run(None)
    return 1 if failed else code


if __name__ == "__main__":
    sys.exit(main(sys.argv))