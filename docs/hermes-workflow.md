# Hermes in this setup

Measured against Hermes Agent v1.0.2 (`750c82d`) and the classic CLI
(`display.interface = cli`, Vim input). The TUI stays opt-in (`hermes --tui`).

## Theme

WezTerm publishes the effective palette and `theme-sync.py` writes and selects
one of two managed skins (`integrations/theme/README.md`):

- `noctalia-sync` while the Noctalia shell runs;
- `tokyo-night-sync` otherwise.

The footer is explicitly themed: `status_bar_bg` uses the surface,
`status_bar_strong` the primary accent, and `status_bar_dim` the readable
secondary. These must be set even when `banner_title` is set: Hermes merges
custom skins with `default`, so omitted fields otherwise keep the default gold.
`ui_label` and `session_label` use the accent for session-name labels;
`response_border` / `ui_accent` colour the answer heading. Warning/error
indicators retain their semantic colours. Already printed headings cannot be
recoloured; subsequent answers use the refreshed skin.

At startup the wrapper lets Hermes resolve `-p` or the sticky active profile
before importing the classic CLI. The initial prompt therefore uses that
profile's configured skin without requiring `/skin`; the watcher also checks
for a startup mismatch before waiting for palette changes.

A skin you pick yourself (anything other than `default` or those two) is left
alone.

**Open classic sessions repaint live** when started from an interactive fish
shell: `hermes` and `trismegistus` are fish functions that run
`hermes-live` (stow package `hermes-live`). It is the unchanged classic CLI,
with every command (`/plan`, `/skin`, ...), started through Hermes' documented
extension seam (a `HermesCLI` subclass, `developer-guide/extending-the-cli.md`).
It adds one thing: a watcher that checks `display.skin` and the active skin
file once a second and, on a change, does what `/skin` does
(`set_active_skin`, accent reset, `_apply_tui_skin_style`). Text already
printed keeps its colours; the prompt, rules, placeholders and new output use
the new palette.

- Scripts and other programs still call the plain launcher.
- If a Hermes update removes the pieces it uses, `hermes-live` runs the plain
  `hermes` instead (no live repaint, nothing else changes).
- `DOTFILES_HERMES_LIVE_LOG=/path/to/log hermes` logs what the watcher sees.
- Verified in a real WezTerm window: rewriting the skin file turned the prompt
  and rules red within a second and back after restoring it.

Why Hermes itself does not do it: the classic CLI ignores the gateway's
`skin.changed` event (only the TUI and desktop subscribe), and plugins run in
the gateway process.

## Screenshots from Swash

`Print`/`F12` selects a region with slurp/grim and passes it into Swash in memory.
`CTRL+Print` adds a 3-second delay; `SHIFT+Print` opens a full capture in Swash.
Nothing is saved or copied automatically in these editor modes: **Ctrl+C copies**,
**Ctrl+S saves**. `CTRL+SHIFT+Print` copies full screen directly with `wl-copy`,
without saving or opening the editor. No Flameshot daemon is required.

In a classic Hermes session, through Herdr or not:

| Key / command | Effect |
|---|---|
| `Alt+V` | attach the clipboard image (`cli_tui_mixin.py:1146`); silent if there is none |
| `/paste` | the same, with a message when there is no image |
| `CTRL+SHIFT+V` | pastes text; attaches an image only when the paste carries no text |

`Alt+V` reaches Hermes inside Herdr: Herdr only binds `alt+` keys after its
`CTRL+Space` prefix. It never submits the prompt, so you can type a question
first and press Enter yourself. Extraction uses `wl-paste` (from
`wl-clipboard`, in `scripts/packages.txt`); `hermes clipboard image <file>`
tests it on its own.

Sources read, not driven by a live key press in a test.

## Completion

- **Shell:** `config/shell/fish/.config/fish/completions/hermes.fish` loads Hermes' own
  `hermes completion fish` output, cached in `~/.cache/fish` and refreshed
  weekly. `trismegistus` completes like `hermes`.
- **Neovim inline suggestions:** Hermes has no inline-completion provider.
  `hermes lsp` only manages language servers for diagnostics on the agent's own
  edits, so Copilot (through blink.cmp) stays. Hermes can run as an ACP server
  (`hermes acp`) if a Neovim chat client is wanted later; nothing is installed
  for that.

## `/plan` → `error: permission_denied` (TUI)

Not reproduced in the classic CLI. Desktop/TUI clients get `permission_denied`
when a session command runs on a connection that does not own the session
(see the comment at `apps/desktop/src/api/client.ts:70`: resume the session on
the current socket first). The likely trigger was a TUI resuming a session
attached elsewhere; this was not confirmed. No permissions were changed.
