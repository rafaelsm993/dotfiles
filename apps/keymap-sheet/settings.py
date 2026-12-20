"""Developer Keymap Sheet: pure logic (no GTK import, unit-testable without a display).

settings.json holds explicit preferences only; MangoHud.conf is handled by mangohud.py:

    {"theme": "auto" | "tokyo", "bindings": {"<action id>": "CTRL+SHIFT+P"}, "opacity": 0.50..1.00}

Defaults stay in the original configs; a binding here replaces the default chord of that action.

MangoHud's overlay key is a separate protocol: MangoHud only reads MangoHud.conf (and reloads it
in running games when it changes), so that key is read from and written to its toggle_hud line.
"""
import mangohud as mh
import json
import math
import os
import re
from storage import ValidationError, ConflictError, SaveError, _read, _replace
import time

THEMES = {"auto": "Auto (Noctalia)", "tokyo": "Tokyo Night"}
OPACITY_MIN, OPACITY_MAX = 0.50, 1.00

# The only editable controls: WezTerm events that WezTerm re-reads from settings.json.
ACTIONS = {
    "toggle-noctalia": ("CTRL+SHIFT+P", "Switch this login between the Noctalia and Tokyo Night theme"),
    "toggle-transparency": ("CTRL+SHIFT+O", "Toggle terminal and Neovim transparency"),
    "increase-transparency": ("CTRL+SHIFT+PageDown", "More transparent"),
    "decrease-transparency": ("CTRL+SHIFT+PageUp", "Less transparent"),
}

# Chords an editable action may never take, whatever the parsed index says.
RESERVED = {
    "CTRL+Space": "Herdr prefix",
    "CTRL+SHIFT+C": "WezTerm copy",
    "CTRL+SHIFT+V": "WezTerm paste",
    "CTRL+SHIFT+L": "WezTerm debug overlay",
}

DEFAULT_SETTINGS = {"theme": "auto", "bindings": {}}

MODIFIERS = ("CTRL", "ALT", "SHIFT", "SUPER")
# Key names WezTerm accepts (an unknown name makes it reject its whole config; the unit
# tests load every one of these in the installed WezTerm).
NAMED_KEYS = {
    "PageUp", "PageDown", "Home", "End", "Insert", "Space", "Tab", "Enter", "Backspace",
    "LeftArrow", "RightArrow", "UpArrow", "DownArrow",
} | {f"F{n}" for n in range(1, 25)}
_PLAIN_KEY = re.compile(r"[A-Z0-9]\Z")


# ── chords ───────────────────────────────────────────────────────────────────

def chord_problem(chord):
    """Return why `chord` is not a canonical chord string, or None when it is one."""
    if not isinstance(chord, str) or not chord:
        return "is not a shortcut such as CTRL+SHIFT+P"
    *mods, key = chord.split("+")
    if any(mod not in MODIFIERS for mod in mods):
        return "uses an unknown modifier (allowed: CTRL, ALT, SHIFT, SUPER)"
    if mods != [mod for mod in MODIFIERS if mod in mods]:
        return "must list each modifier once, in the order CTRL, ALT, SHIFT, SUPER"
    if not _PLAIN_KEY.match(key) and key not in NAMED_KEYS:
        return "must end in an uppercase letter, a digit or a named key such as PageUp or F5"
    if not set(mods) & {"CTRL", "ALT", "SUPER"}:
        return "needs CTRL, ALT or SUPER"
    if "SHIFT" in mods and key.isdigit():
        return "cannot combine SHIFT with a digit (the terminal sees the symbol instead)"
    return None


_GDK_KEYS = {
    "Page_Up": "PageUp", "Prior": "PageUp", "Page_Down": "PageDown", "Next": "PageDown",
    "space": "Space", "Tab": "Tab", "ISO_Left_Tab": "Tab", "Return": "Enter", "KP_Enter": "Enter",
    "BackSpace": "Backspace", "Left": "LeftArrow", "Right": "RightArrow", "Up": "UpArrow",
    "Down": "DownArrow",
}
_GDK_MODIFIER = re.compile(r"(Control|Shift|Alt|Meta|Super|Hyper)_[LR]\Z|ISO_|Caps_Lock\Z|Num_Lock\Z")


def capture(key_name, held):
    """Interpret one key press in the Change dialog.

    `key_name` is the GDK name of the unshifted key, `held` the modifiers held with it.
    Returns ("pending", None) for a lone modifier, ("cancel", None) for plain Escape,
    ("chord", "CTRL+SHIFT+T") for a usable shortcut, else ("invalid", reason).
    """
    if key_name == "ISO_Left_Tab":
        pass  # Shift+Tab: a real key, not a modifier
    elif _GDK_MODIFIER.match(key_name):
        return "pending", None
    held = set(held)
    if key_name == "Escape" and not held:
        return "cancel", None
    key = _GDK_KEYS.get(key_name, key_name.upper() if len(key_name) == 1 else key_name)
    chord = "+".join([mod for mod in MODIFIERS if mod in held] + [key])
    problem = chord_problem(chord)
    return ("invalid", f"{chord} {problem}") if problem else ("chord", chord)


def capture_any(key_names, held):
    """`capture` over candidate names for one key press: the key as typed, then the key
    without Shift (Ctrl+Shift+1 types "!"). The first usable reading wins; if none is,
    the reason for the last (physical) key is the one worth showing."""
    result = ("pending", None)
    for name in key_names:
        result = capture(name, held)
        if result[0] != "invalid":
            break
    return result


# ── validation ───────────────────────────────────────────────────────────────

def effective_bindings(settings):
    """Chord in force for every editable action: the override if present, else the default."""
    overrides = settings.get("bindings", {})
    return {action: overrides.get(action, default) for action, (default, _) in ACTIONS.items()}


def validate(data, reserved=None):
    """Return the canonical settings dict, or raise ValidationError listing every problem."""
    reserved = RESERVED if reserved is None else {**reserved, **RESERVED}
    if not isinstance(data, dict):
        raise ValidationError(["settings must be a JSON object"])
    errors = [f"unknown setting: {key!r}" for key in data if key not in ("theme", "bindings", "opacity")]

    theme = data.get("theme", "auto")
    if not isinstance(theme, str) or theme not in THEMES:
        errors.append(f"theme must be one of {', '.join(THEMES)}, not {theme!r}")

    bindings = data.get("bindings", {})
    if not isinstance(bindings, dict):
        errors.append("bindings must be an object of action id -> shortcut")
        bindings = {}
    for action, chord in bindings.items():
        if action not in ACTIONS:
            errors.append(f"unknown action id: {action!r}")
            continue
        problem = chord_problem(chord)
        if problem:
            errors.append(f"{action}: {chord!r} {problem}")
        elif chord in reserved:
            errors.append(f"{action}: {chord} is reserved ({reserved[chord]})")
    if not errors:
        owners = {}
        for action, chord in effective_bindings({"bindings": bindings}).items():
            if chord in owners:
                errors.append(f"{chord} would be used by both {owners[chord]} and {action}")
            owners.setdefault(chord, action)

    if "opacity" in data:
        opacity = data["opacity"]
        if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or not math.isfinite(opacity):
            errors.append(f"opacity must be a number, not {opacity!r}")
        elif not OPACITY_MIN <= opacity <= OPACITY_MAX:
            errors.append(f"opacity must be between {OPACITY_MIN:.2f} and {OPACITY_MAX:.2f}, not {opacity}")

    if errors:
        raise ValidationError(errors)
    clean = {"theme": theme, "bindings": {action: bindings[action] for action in sorted(bindings)}}
    if "opacity" in data:
        clean["opacity"] = data["opacity"]
    return clean


def binding_problem(settings, action, chord, reserved=None):
    """Why `action` cannot take `chord` (conflict, reserved, malformed), or None if it can."""
    try:
        validate(set_binding(settings, action, chord), reserved)
    except ValidationError as error:
        return str(error)
    return None


# ── the list: index entries + editable rows, search, grouping ────────────────

def _herdr_chord(key):
    *mods, last = key.split("+")
    return "+".join([mod.upper() for mod in mods] + [last.upper() if len(last) == 1 else last.capitalize()])


def reserved_chords(index):
    """RESERVED plus what the live configs claim: WezTerm's other keys and the Herdr prefix."""
    reserved = {}
    for item in index:
        if item["app"] == "WezTerm" and item.get("action") not in ACTIONS:
            reserved[item["key"]] = f"WezTerm: {item['description']}"
        elif item["app"] == "Herdr" and item["description"] == "prefix":
            reserved[_herdr_chord(item["key"])] = "Herdr prefix"
    return {**reserved, **RESERVED}


def rows(index, settings, mangohud=None, mangohud_others=None):
    """Rows to display: the editable WezTerm events first, then every parsed shortcut read-only,
    then MangoHud's overlay key (editable) and its other built-in keys."""
    overrides = settings.get("bindings", {})
    editable = [
        {
            "app": "WezTerm", "mode": "", "key": chord, "description": ACTIONS[action][1],
            "editable": True, "action": action, "default": ACTIONS[action][0],
            "overridden": action in overrides,
        }
        for action, chord in effective_bindings(settings).items()
    ]
    fixed = [{**item, "editable": False} for item in index if item.get("action") not in ACTIONS]
    wezterm = [row for row in fixed if row["app"] == "WezTerm"]
    mangohud = mangohud or mh.MANGOHUD_DEFAULT
    overlay = [{
        "app": "MangoHud", "mode": "in game", "key": mangohud, "description": mh.MANGOHUD_DESCRIPTION,
        "editable": True, "action": mh.MANGOHUD_ACTION, "default": mh.MANGOHUD_DEFAULT,
        "overridden": mangohud != mh.MANGOHUD_DEFAULT,
    }] + [
        {"app": "MangoHud", "mode": "in game", "key": chord, "description": action.replace("_", " "),
         "editable": False}
        for action, chord in (mangohud_others or mh.MANGOHUD_BUILTIN_KEYS).items()
    ]
    return editable + wezterm + [row for row in fixed if row["app"] != "WezTerm"] + overlay


def search(rows, query):
    """Rows matching every word of `query` (case-insensitive) in any of their text fields."""
    words = query.casefold().split()
    if not words:
        return list(rows)

    def haystack(row):
        return " ".join(value for value in row.values() if isinstance(value, str)).casefold()

    return [row for row in rows if all(word in haystack(row) for word in words)]


def group(rows):
    """[(app, [rows])] in first-appearance order."""
    groups = {}
    for row in rows:
        groups.setdefault(row["app"], []).append(row)
    return list(groups.items())


# ── edits (each returns a new dict; the input is never mutated) ──────────────

def _copy(settings):
    return {**settings, "bindings": dict(settings.get("bindings", {}))}


def set_binding(settings, action, chord):
    new = _copy(settings)
    if action in ACTIONS and chord == ACTIONS[action][0]:
        new["bindings"].pop(action, None)  # the default is not an override
    else:
        new["bindings"][action] = chord
    return new


def reset_binding(settings, action):
    new = _copy(settings)
    new["bindings"].pop(action, None)
    return new


def set_theme(settings, theme):
    return {**_copy(settings), "theme": theme}


def set_opacity(settings, opacity):
    new = _copy(settings)
    if opacity is None:
        new.pop("opacity", None)
    else:
        new["opacity"] = round(opacity, 2)
    return new


# ── persistence ──────────────────────────────────────────────────────────────


def load(path):
    """Return (settings, raw). `raw` is the exact file content (None if missing) and is the
    token `save` uses to detect that someone else changed the file in the meantime."""
    raw = _read(path)
    if raw is None:
        return validate(DEFAULT_SETTINGS), None
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise ValidationError([f"settings.json is not valid JSON: {error}"]) from error
    return validate(data), raw


def serialize(settings):
    return (json.dumps(settings, separators=(",", ":")) + "\n").encode()


def save(path, settings, raw, reserved=None):
    """Validate, check for a concurrent change, then replace the file atomically.

    Returns the exact bytes written. Raises ValidationError, ConflictError or SaveError;
    in every error case the file on disk is left untouched.
    """
    return _replace(path, serialize(validate(settings, reserved)), raw)


# ── live apply: WezTerm polls settings.json and acknowledges what it applied ─

ACK_TIMEOUT = 3.0
APPLIED = "Applied"
SAVED_ONLY = "Saved - applies when WezTerm starts"


def commit(path, old, new, raw, runtime_dir, reserved=None):
    """Save `new`; on an explicit theme change also drop the temporary login override
    ($XDG_RUNTIME_DIR/dotfiles-terminal-theme) so the saved choice takes effect now."""
    payload = save(path, new, raw, reserved)
    if runtime_dir and new.get("theme") != old.get("theme"):
        try:
            os.unlink(os.path.join(runtime_dir, "dotfiles-terminal-theme"))
        except OSError:
            pass
    return payload


class AckWait:
    """Poll for WezTerm's ack file holding the exact bytes that were saved."""

    def __init__(self, runtime_dir, payload, timeout=ACK_TIMEOUT, clock=time.monotonic):
        self.path = os.path.join(runtime_dir, "dotfiles-theme-ack") if runtime_dir else None
        self.payload, self.clock = payload, clock
        self.deadline = clock() + timeout

    def poll(self):
        """APPLIED once acknowledged, SAVED_ONLY after the timeout, None while still waiting."""
        if self.path is None:
            return SAVED_ONLY
        if _read_quietly(self.path) == self.payload:
            return APPLIED
        return SAVED_ONLY if self.clock() >= self.deadline else None


def _read_quietly(path):
    try:
        return _read(path)
    except OSError:
        return None


# ── colours ──────────────────────────────────────────────────────────────────

TOKYO_NIGHT = {"mode": "tokyo", "surface": "#1a1b26", "on_surface": "#c0caf5", "primary": "#7aa2f7"}
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def load_palette(runtime_dir):
    """The shell's live palette ($XDG_RUNTIME_DIR/dotfiles-palette.json) or Tokyo Night.
    Anything that is not exactly three #rrggbb colours and a known mode is ignored."""
    try:
        data = json.loads(_read(os.path.join(runtime_dir, "dotfiles-palette.json")))
        palette = {key: data[key] for key in TOKYO_NIGHT}
    except (OSError, TypeError, ValueError, KeyError):
        return dict(TOKYO_NIGHT)
    colours = [palette[key] for key in ("surface", "on_surface", "primary")]
    if palette["mode"] not in ("noctalia", "tokyo") or not all(
        isinstance(colour, str) and _COLOUR.match(colour) for colour in colours
    ):
        return dict(TOKYO_NIGHT)
    return palette


def effective_theme(saved, palette):
    """What is on screen now, as opposed to the saved choice."""
    if saved == "tokyo":
        return THEMES["tokyo"]
    if palette["mode"] == "noctalia":
        return "Noctalia"
    return "Tokyo Night (Noctalia colours not active: fallback or temporary toggle)"


def css(palette):
    """GTK CSS built from the three palette colours; selection is a filled background."""
    surface, text, primary = palette["surface"], palette["on_surface"], palette["primary"]
    return f"""
window.sheet {{ background-color: {surface}; color: {text}; }}
.sheet label {{ color: {text}; }}
.sheet .dim {{ color: alpha({text}, 0.62); }}
.sheet .heading {{ color: {primary}; font-weight: bold; margin: 14px 0 4px 0; }}
.sheet .key {{ color: {primary}; font-family: monospace; }}
.sheet .big {{ font-family: monospace; font-size: 1.4em; margin: 10px; }}
.sheet entry, .sheet button {{
  background-image: none; background-color: mix({surface}, {text}, 0.10); color: {text};
  border: 1px solid mix({surface}, {text}, 0.28); border-radius: 6px; box-shadow: none;
}}
.sheet button {{ padding: 2px 10px; }}
.sheet button:hover {{ background-color: mix({surface}, {text}, 0.20); }}
.sheet button:disabled {{ opacity: 0.4; }}
.sheet scale trough {{ background-color: mix({surface}, {text}, 0.22); }}
.sheet scale highlight, .sheet scale slider {{ background-color: {primary}; }}
.sheet list, .sheet scrolledwindow, .sheet viewport {{ background-color: transparent; }}
.sheet row {{ border-radius: 6px; padding: 3px 8px; }}
.sheet row:hover {{ background-color: mix({surface}, {text}, 0.07); }}
.sheet button:checked, .sheet row:selected {{ background-color: {primary}; color: {surface}; }}
.sheet button:checked label, .sheet row:selected label {{ color: {surface}; }}
.sheet row:selected button label {{ color: {text}; }}
.sheet *:focus-visible {{ outline: 2px solid {primary}; outline-offset: -2px; }}
"""