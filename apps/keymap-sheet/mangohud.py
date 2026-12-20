"""MangoHud config and sided X-key chords; pure logic, no GTK or settings schema."""
import re
from storage import ValidationError, _read, _replace

_GDK_MODIFIER = re.compile(r"(Control|Shift|Alt|Meta|Super|Hyper)_[LR]\Z|ISO_|Caps_Lock\Z|Num_Lock\Z")

# ── MangoHud: the in-game overlay key lives in MangoHud.conf ────────────────

MANGOHUD_ACTION = "mangohud:toggle_hud"
# Not MangoHud's own Shift_R+F12: the Aula F75 sends Print for F12, which Hyprland gives to
# flameshot before any game sees it. Every MangoHud key here is on Right Ctrl.
MANGOHUD_DEFAULT = "Control_R+F11"
MANGOHUD_DESCRIPTION = "Show or hide the in-game performance overlay (MangoHud)"
# MangoHud's other keys, built in unless MangoHud.conf sets them: listed, and never taken.
MANGOHUD_BUILTIN_KEYS = {
    "toggle_hud_position": "Shift_R+F11",
    "toggle_preset": "Shift_R+F10",
    "reset_fps_metrics": "Shift_R+F9",
    "toggle_fps_limit": "Shift_L+F1",
    "toggle_logging": "Shift_L+F2",
    "upload_log": "Shift_L+F3",
    "reload_cfg": "Shift_L+F4",
}
# MangoHud uses X key names and tells left from right modifiers.
MANGOHUD_MODIFIERS = (
    "Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R", "Super_L", "Super_R",
)
MANGOHUD_KEYS = {
    # No Print: Hyprland hands it (with any modifier) to flameshot.
    "Page_Up", "Page_Down", "Home", "End", "Insert", "Delete", "Pause", "Scroll_Lock",
    "space", "Tab", "Return", "BackSpace", "Left", "Right", "Up", "Down",
} | {f"F{n}" for n in range(1, 25)} | set("abcdefghijklmnopqrstuvwxyz0123456789")
_MANGOHUD_GENERIC = {"Control": "CTRL", "Alt": "ALT", "Shift": "SHIFT", "Super": "SUPER"}
_MANGOHUD_LINE = re.compile(rb"^[ \t]*toggle_hud[ \t]*=[ \t]*(.*?)[ \t]*$", re.M)


def _generic(mods, key):
    return frozenset(mods), key.upper()


def hyprland_chords(index):
    """Hyprland's global binds as {(modifiers, KEY): description}: Hyprland gets those keys
    before any game, so MangoHud would never see them."""
    chords = {}
    for item in index:
        if item["app"] == "Hyprland" and item["mode"] == "global":
            *mods, key = [part.strip().upper() for part in item["key"].split("+")]
            chords[_generic(mods, key)] = f"Hyprland {item['key']}: {item['description']}"
    return chords


def mangohud_other_keys(raw):
    """MangoHud's other keys as configured in MangoHud.conf (`raw`), else built in."""
    keys = dict(MANGOHUD_BUILTIN_KEYS)
    for action in keys:
        match = re.search(rb"^[ \t]*" + action.encode() + rb"[ \t]*=[ \t]*(.*?)[ \t]*$", raw or b"", re.M)
        if match:
            keys[action] = match[1].decode()
    return keys


def mangohud_problem(chord, hyprland=None, others=None):
    """Why `chord` cannot be the overlay key, or None if it can."""
    if not isinstance(chord, str) or not chord:
        return "is not a key such as Shift_R+F12"
    *mods, key = chord.split("+")
    if any(mod not in MANGOHUD_MODIFIERS for mod in mods):
        return f"{chord} uses an unknown modifier (allowed: {', '.join(MANGOHUD_MODIFIERS)})"
    if mods != [mod for mod in MANGOHUD_MODIFIERS if mod in mods]:
        return f"{chord} must list each modifier once, in the order Control, Alt, Shift, Super"
    if key not in MANGOHUD_KEYS:
        return f"{chord} must end in a letter, a digit, F1..F24 or a key such as Page_Up"
    if not mods:
        return f"{chord} needs a modifier (a bare key would also reach the game)"
    for action, other in (others or MANGOHUD_BUILTIN_KEYS).items():
        if chord == other:
            return f"{chord} is MangoHud's {action} key"
    generic = _generic([_MANGOHUD_GENERIC[mod.split("_")[0]] for mod in mods], key)
    if hyprland and generic in hyprland:
        return f"{chord} is taken by {hyprland[generic]}"
    return None


def capture_mangohud(key_name, held):
    """Interpret one key press in the Change dialog for the MangoHud key.

    `held` lists the modifier keys held, by name (Shift_R, Control_L, ...), as MangoHud
    tells left from right. Same results as `capture`.
    """
    if key_name in MANGOHUD_MODIFIERS or _GDK_MODIFIER.match(key_name):
        return "pending", None
    if key_name == "Escape" and not held:
        return "cancel", None
    key = key_name.lower() if len(key_name) == 1 else key_name
    chord = "+".join([mod for mod in MANGOHUD_MODIFIERS if mod in held] + [key])
    problem = mangohud_problem(chord)
    return ("invalid", problem) if problem else ("chord", chord)


def load_mangohud(path):
    """Return (overlay key, raw file content or None)."""
    raw = _read(path)
    match = _MANGOHUD_LINE.search(raw or b"")
    return (match[1].decode() if match else MANGOHUD_DEFAULT), raw


def save_mangohud(path, chord, raw, hyprland=None):
    """Set toggle_hud in MangoHud.conf, leaving every other line as it is. Returns the bytes
    written; raises ValidationError, ConflictError or SaveError with the file untouched."""
    problem = mangohud_problem(chord, hyprland, mangohud_other_keys(raw))
    if problem:
        raise ValidationError([problem])
    line = b"toggle_hud=" + chord.encode()
    text = raw or b""
    if _MANGOHUD_LINE.search(text):
        payload = _MANGOHUD_LINE.sub(lambda _match: line, text, count=1)
    else:
        payload = text + (b"\n" if text and not text.endswith(b"\n") else b"") + line + b"\n"
    return _replace(path, payload, raw)


