# Developer Keymap Sheet

One offline GTK 4 window that lists every shortcut of this setup, searchable, and lets you
change the few settings that can be applied live.

Start it from the app launcher ("Developer Keymap Sheet") or run `dotfiles-keymaps`
(Stow package `keymap-sheet`). There is no global shortcut for it.

## What you can change

| Control | Values | Stored in `settings.json` as |
| --- | --- | --- |
| Theme | Auto (follow the Noctalia shell, Tokyo Night fallback) or Tokyo Night | `"theme": "auto" \| "tokyo"` |
| Opacity | 0.50 to 1.00; Reset returns to the WezTerm default | `"opacity": 0.85` (absent = default) |
| WezTerm: switch theme for this login | default `CTRL+SHIFT+P` | `"bindings": {"toggle-noctalia": "…"}` |
| WezTerm: toggle transparency | default `CTRL+SHIFT+O` | `"bindings": {"toggle-transparency": "…"}` |
| WezTerm: more transparent | default `CTRL+SHIFT+PageDown` | `"bindings": {"increase-transparency": "…"}` |
| WezTerm: less transparent | default `CTRL+SHIFT+PageUp` | `"bindings": {"decrease-transparency": "…"}` |
| MangoHud: show/hide the in-game overlay | default `Control_R+F11` | `toggle_hud=…` in `config/gaming/mangohud/.config/MangoHud/MangoHud.conf` (not `settings.json`) |

MangoHud's other keys (position, preset, FPS limit, logging, reload, ...) are listed read-only,
as set in `MangoHud.conf` (all on Right Ctrl: `Control_R+F1..F4`, `F8..F10`), and can never be
taken by the overlay key.

Everything else (Neovim, Herdr, Fish, Hyprland and the other WezTerm keys) is listed
read-only: those apps cannot yet be re-bound live, so the sheet does not pretend to edit them.
Hermes and Yazi have no key config in this repo; they show up where the listed configs
mention them (search `yazi`, `lazygit`, ...).

## Keys inside the window

- Type anywhere: search across app, mode, key and description (every word must match).
- `Down` from the search box: into the list. `Enter` on a WezTerm row: change it.
- In the change dialog: press the new shortcut, `Enter` saves, `Esc` cancels.
- `Ctrl+F`: back to search. `Esc`: clear the search, then close the window.

## Rules for a shortcut

Written as `CTRL+SHIFT+P`: modifiers `CTRL`, `ALT`, `SHIFT`, `SUPER` in that order, then an
uppercase letter, a digit or one of `PageUp PageDown Home End Insert Space Tab Enter Backspace
LeftArrow RightArrow UpArrow DownArrow F1..F24`. It needs `CTRL`, `ALT` or `SUPER`, and `SHIFT`
cannot be combined with a digit (the terminal sees `!`, not `1`).

Refused, with nothing written:

- a chord another editable WezTerm action already uses;
- `CTRL+Space` (Herdr prefix), `CTRL+SHIFT+C`, `CTRL+SHIFT+V`, `CTRL+SHIFT+L` and any other key
  found in `wezterm.lua`;
- unknown action ids, malformed chords, opacity outside 0.50..1.00, unknown themes, unknown keys.

### The MangoHud key

Written as MangoHud does: X key names, left and right modifiers told apart, e.g. `Control_R+F11`,
`Control_L+Alt_L+h`. The default is not MangoHud's own `Shift_R+F12`: the Aula F75 sends `Print`
for F12, which Hyprland gives to flameshot, so `Print` is never accepted either. Modifiers in the order Control, Alt, Shift, Super; then a letter, a digit,
`F1..F24` or `Page_Up Page_Down Home End Insert Delete Pause Scroll_Lock space Tab Return
BackSpace Left Right Up Down`. It needs a modifier. Refused: MangoHud's other keys and any
global Hyprland bind (Hyprland takes those before the game sees them).

Saving replaces only the `toggle_hud=` line (added if missing), atomically, and is refused if
the file changed since the window loaded it. Running games reload `MangoHud.conf` by themselves. MangoHud is loaded into every Vulkan game
by `MANGOHUD=1` in `config/desktop/uwsm/.config/uwsm/env` and starts hidden (`no_display`).

## Saving and applying

- `settings.json` holds only explicit choices. Initial content: `{"theme":"auto","bindings":{}}`.
  Defaults stay in the original configs. Choosing the default again removes the override.
- A save writes a temp file in the same directory and renames it over `settings.json`.
  If the file changed since the window loaded it, the save is refused and the file is reloaded.
- It is the only file the app writes besides MangoHud's `toggle_hud` line, apart from deleting the temporary login override
  `$XDG_RUNTIME_DIR/dotfiles-terminal-theme` when you pick a theme here.
- WezTerm polls `settings.json` and writes the bytes it applied to
  `$XDG_RUNTIME_DIR/dotfiles-theme-ack`. The window waits up to 3 s for that and shows
  **Applied**, otherwise **Saved - applies when WezTerm starts**.
- Window colours come from `$XDG_RUNTIME_DIR/dotfiles-palette.json` when present, else Tokyo Night.
- No network, no shell commands, no commits.

## Files

- `app.py`: the GTK window (needs a display).
- `settings.py`: preferences validation, row assembly, search, colours and live-apply acknowledgement.
- `mangohud.py`: MangoHud config parsing, sided key chords and overlay edits.
- `storage.py`: shared atomic persistence/errors for settings and MangoHud; preserves symlinks and detects concurrent edits.
  These three logic modules have no GTK/network/process dependencies and are unit-tested.
- `build.py`: parses the real configs into the shortcut index. `python3 -B build.py` prints it as JSON.
  Sources: `tests/fixtures/keymaps-baseline.json` (Neovim export), `wezterm.lua`, Herdr
  `config.toml`, `hyprland.lua`, `config.fish`. The MangoHud rows come from `settings.py`
  and `mangohud.py`, which reads `MangoHud.conf`.
- `settings.json`: the saved preferences.

Dependencies (Arch/CachyOS): `python`, `python-gobject`, `gtk4`. Tests: `desktop-file-utils` for
the desktop-entry check.

```sh
/usr/bin/python3 -m unittest discover -s tests/python -p 'test_keymap_sheet.py'
/usr/bin/python3 -B apps/keymap-sheet/app.py --smoke   # opens the window briefly, exits 0
```