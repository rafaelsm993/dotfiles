#!/usr/bin/python3
"""Developer Keymap Sheet: offline shortcut index, parsed from the repo's real configs.

    /usr/bin/python3 -B apps/keymap-sheet/build.py        # prints the index as JSON

Every entry is {"app", "mode", "key", "description"} (WezTerm events also carry "action").
Nothing is written and nothing is executed: the configs are read as text.
"""
import json
import os
import re
import shlex
import sys
import tomllib

MODIFIERS = ("CTRL", "ALT", "SHIFT", "SUPER")
NVIM_MODES = {
    "n": "normal", "i": "insert", "x": "visual", "v": "visual+select", "s": "select",
    "o": "operator", "t": "terminal", "c": "command",
}


def entry(app, mode, key, description, **extra):
    return {"app": app, "mode": mode, "key": key, "description": description, **extra}


# ── WezTerm: config.keys rows in wezterm.lua ─────────────────────────────────

_WEZTERM_KEY = re.compile(
    r"""\{\s*key\s*=\s*(['"])(?P<key>.+?)\1\s*,\s*mods\s*=\s*(['"])(?P<mods>.*?)\3\s*,"""
    r"""\s*action\s*=\s*act\.(?P<action>.+?)\s*\}"""
)


def wezterm_chord(key, mods):
    """('c', 'CTRL|SHIFT') -> 'CTRL+SHIFT+C' (the format settings.json uses)."""
    held = [mod.strip().upper() for mod in mods.split("|") if mod.strip().upper() not in ("", "NONE")]
    ordered = [mod for mod in held if mod not in MODIFIERS] + [mod for mod in MODIFIERS if mod in held]
    if len(key) == 1:
        key = "Space" if key == " " else key.upper()
    return "+".join(ordered + [key])


def parse_wezterm(text):
    entries = []
    for line in text.splitlines():
        match = None if line.lstrip().startswith("--") else _WEZTERM_KEY.search(line)
        if not match:
            continue
        description = " ".join(re.sub(r"""['"(){}]""", " ", match["action"]).split())
        extra = {}
        if description.startswith("EmitEvent "):
            extra["action"] = description.split(" ", 1)[1]
        entries.append(entry("WezTerm", "", wezterm_chord(match["key"], match["mods"]), description, **extra))
    return entries


# ── Neovim: the exported baseline (tests/fixtures/keymaps-baseline.json) ─────

def neovim_leader(init_lua):
    match = re.search(r"""vim\.g\.mapleader\s*=\s*(['"])(.*?)\1""", init_lua)
    return match[2] if match else None


def parse_neovim(text, leader=None):
    entries = []
    for item in json.loads(text):
        key = item["key"]
        if leader and key.startswith(leader):
            key = "<leader>" + key[len(leader):]
        key = key.replace(" ", "<Space>")
        entries.append(entry("Neovim", NVIM_MODES.get(item["mode"], item["mode"]), key, item["description"]))
    return entries


# ── Herdr: [keys] in config.toml ─────────────────────────────────────────────

def parse_herdr(text):
    entries = []
    for name, value in tomllib.loads(text).get("keys", {}).items():
        if name == "command":
            for command in value:
                label = command.get("description") or command.get("command", "command")
                entries.append(entry("Herdr", "", str(command.get("key", "")), str(label)))
            continue
        for key in value if isinstance(value, list) else [value]:
            entries.append(entry("Herdr", "", str(key), name.replace("_", " ")))
    return entries


# ── Fish: bind lines in config.fish ──────────────────────────────────────────

def parse_fish(text):
    entries = []
    for line in text.splitlines():
        if not line.lstrip().startswith("bind "):
            continue
        try:
            words = shlex.split(line, comments=True)[1:]
        except ValueError:
            continue
        mode, rest = "default", []
        while words:
            word = words.pop(0)
            if word in ("-M", "--mode") and words:
                mode = words.pop(0)
            elif word in ("-m", "--sets-mode") and words:
                words.pop(0)
            elif not word.startswith("-") or rest:
                rest.append(word)
        if len(rest) >= 2:
            entries.append(entry("Fish", mode, rest[0], " ".join(rest[1:])))
    return entries


# ── Hyprland: hl.bind(...) lines in hyprland.lua ─────────────────────────────

_LUA_STRING_LOCAL = re.compile(r"""^\s*local\s+(\w+)\s*=\s*(['"])(.*?)\2\s*(?:--.*)?$""")
_LUA_BIND = re.compile(r"^(\s*)hl\.bind\((.*)$")
_LUA_SUBMAP = re.compile(r"""^(\s*)hl\.define_submap\(\s*(['"])(.+?)\2""")
_LUA_FOR = re.compile(r"^(\s*)for\s+(\w+)\s*=\s*(\d+)\s*,\s*(\d+)\s+do\b")


def _call_args(text):
    """Split `a, b(c, d), e) -- rest` into (['a', 'b(c, d)', 'e'], ' -- rest')."""
    args, depth, quote, start, index = [], 0, None, 0, 0
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                return args + [text[start:index]], text[index + 1:]
            depth -= 1
        elif char == "," and depth == 0:
            args.append(text[start:index])
            start = index + 1
        index += 1
    return None, ""


def _lua_concat(expression, variables):
    parts = []
    for part in re.split(r"\s*\.\.\s*", expression.strip()):
        if len(part) >= 2 and part[0] in "\"'" and part[-1] == part[0]:
            parts.append(part[1:-1])
        else:
            parts.append(variables.get(part, f"<{part}>"))
    return "".join(parts)


def parse_hyprland(text):
    entries, variables, submap, loop = [], {}, None, None
    for line in text.splitlines():
        if line.lstrip().startswith("--"):
            continue
        if match := _LUA_STRING_LOCAL.match(line):
            variables[match[1]] = match[3]
        elif match := _LUA_SUBMAP.match(line):
            submap = (match[1], match[3])
        elif match := _LUA_FOR.match(line):
            loop = (match[1], f" [{match[2]} = {match[3]}..{match[4]}]")
        elif submap and re.match(re.escape(submap[0]) + r"end\)", line):
            submap = None
        elif loop and re.match(re.escape(loop[0]) + r"end\b", line):
            loop = None
        match = _LUA_BIND.match(line)
        if not match:
            continue
        args, rest = _call_args(match[2])
        if not args or len(args) < 2:
            continue
        action = " ".join(args[1].split()).removeprefix("hl.dsp.")
        if (call := re.fullmatch(r"exec_cmd\((\w+)\)", action)) and call[1] in variables:
            action = f'exec_cmd("{variables[call[1]]}")'
        if comment := re.match(r"\s*--\s*(.+?)\s*$", rest):
            action += f" ({comment[1]})"
        if loop:
            action += loop[1]
        mode = f"submap {submap[1]}" if submap else "global"
        entries.append(entry("Hyprland", mode, _lua_concat(args[0], variables), action))
    return entries


# ── the index ────────────────────────────────────────────────────────────────

def _read(repo, relative):
    with open(os.path.join(repo, relative), encoding="utf-8") as handle:
        return handle.read()


def build_index(repo):
    """Parse every source that exists under `repo`; a missing or broken source is skipped."""
    repo = os.fspath(repo)

    def neovim():
        try:
            leader = neovim_leader(_read(repo, "config/editor/nvim/.config/nvim/init.lua"))
        except OSError:
            leader = None
        return parse_neovim(_read(repo, "tests/fixtures/keymaps-baseline.json"), leader)

    sources = (
        lambda: parse_wezterm(_read(repo, "config/terminal/wezterm/.config/wezterm/wezterm.lua")),
        neovim,
        lambda: parse_herdr(_read(repo, "config/terminal/herdr/.config/herdr/config.toml")),
        lambda: parse_fish(_read(repo, "config/shell/fish/.config/fish/config.fish")),
        lambda: parse_hyprland(_read(repo, "config/desktop/hypr/.config/hypr/hyprland.lua")),
    )
    index = []
    for source in sources:
        try:
            index += source()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return index


if __name__ == "__main__":
    here = os.path.dirname(os.path.realpath(__file__))
    json.dump(build_index(os.path.dirname(os.path.dirname(here))), sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
