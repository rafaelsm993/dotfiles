# Theme policy

One rule for every managed surface: **follow the Noctalia shell while it is
running, otherwise Tokyo Night.** No shortcut is needed after login.

## Who decides

WezTerm (`config/terminal/wezterm/.config/wezterm/wezterm.lua`) is the only place that decides.
On every status refresh it resolves the requested mode, checks that the shell
is alive, and publishes the result. Everything else only reads that result.

Requested mode, first match wins:

1. `$XDG_RUNTIME_DIR/dotfiles-terminal-theme` — login-scoped override written
   by `CTRL+SHIFT+P` (`tokyo` or `auto`). Hyprland deletes it at session start.
2. `~/.config/dotfiles/settings.json` `"theme"` — the saved preference, edited
   by the keymap sheet (`auto` or `tokyo`).
3. `auto`.

Effective palette:

| Situation | Result |
|---|---|
| Requested `tokyo` | Tokyo Night |
| No live shell (even if an old `~/.config/hypr/noctalia.lua` exists), WSL, Windows | Tokyo Night |
| Live shell, valid export | Noctalia colours |
| Live shell, export being rewritten | last good colours for 3 refreshes, then Tokyo Night |
| Shell starts or recovers | Noctalia colours again |

"Live" means the kernel lists the shell's bound socket
(`$XDG_RUNTIME_DIR/noctalia-wayland-*.sock` in `/proc/net/unix`). A leftover
socket file, an installed package or an old export do not count.

The export is read as data (`local role = "rgb(hex)"` lines). It is never
executed, and Noctalia's own `wezterm` and `neovim` templates stay disabled.

## Published result

`$XDG_RUNTIME_DIR/dotfiles-palette.json`, replaced atomically:

```json
{"mode":"noctalia","surface":"#061637","on_surface":"#f2f2f3","primary":"#7ca1f0","secondary":"#917cf0","on_secondary":"#181c25","error":"#fd4663"}
```

`mode` is `noctalia` or `tokyo`. In `tokyo` the roles are the Tokyo Night
reference values (`#1a1b26`, `#c0caf5`, `#7aa2f7`, `#bb9af7`, `#f7768e`).

## Consumers

| Surface | How it follows | Without the shell |
|---|---|---|
| WezTerm, Fish suggestions | per-window colour overrides; contrast-corrected ANSI | built-in `Tokyo Night` scheme |
| Oh My Posh prompt | `theme-sync.py` writes `$XDG_RUNTIME_DIR/dotfiles-prompt.env`; `conf.d/dotfiles-prompt.fish` re-exports it at the next prompt; `tokyo.omp.json` uses palette roles | Tokyo Night roles built into `tokyo.omp.json` |
| Herdr | `theme = "terminal"`; attached client gets `SIGWINCH` | inherits the terminal |
| Neovim | `lua/custom/theme` polls the published file every 750 ms; `<leader>un` is a per-editor override | `tokyonight-night` |
| Hermes | `theme-sync.py` writes the `noctalia-sync` or `tokyo-night-sync` skin and selects it; a skin you picked yourself is left alone | `tokyo-night-sync` |
| Hyprland borders | `hyprland.lua` builds the active-border gradient from the Noctalia export (primary -> secondary, inactive = surface); Hyprland reloads when Noctalia rewrites `noctalia.lua` | Tokyo Night gradient (#7aa2f7 -> #bb9af7) |
| fastfetch | `config.jsonc` uses the ANSI names blue (primary) and magenta (secondary), which WezTerm maps to the palette | Tokyo Night ANSI colours |
| Yazi | Noctalia's own template writes the flavor; `theme-sync.py` only sets the selector | Yazi default theme, which uses the terminal's Tokyo Night ANSI colours |
| Keymap sheet | reads the published file on start | Tokyo Night |
| GTK, Qt, Hyprland borders, btop | Noctalia's built-in templates | last generated files (not managed here) |

Opacity is separate: palette changes never touch `window_background_opacity`,
and Neovim keeps `Normal` without a background.

Battery charge-state colours in the prompt stay fixed on purpose.

## Tests

- `tests/wezterm/test_theme.lua` — decision table above, toggle, saved
  preference, rebinding and opacity from `settings.json`.
- `tests/nvim/test_theme.lua` — automatic follow, light/dark, contrast,
  transparency, local override, fallback.
- `tests/python/test_theme_policy.py` — Hermes skins, prompt roles and the Yazi selector.
- `tests/fish/test_prompt.fish` — the real Oh My Posh prompt follows the file live and falls back.