# Neovim plugins and cleanup record

37 plugins, pinned in `config/editor/nvim/.config/nvim/lazy-lock.json` (now tracked).
"Start" means loaded at startup; everything else loads on a key, command,
event or file type.

| Plugin | Loads | Why it stays |
|---|---|---|
| tokyonight.nvim | start | theme engine; Noctalia colours are applied through it (`lua/custom/theme`) |
| mini.nvim | start | textobjects, surround, statusline |
| gitsigns.nvim | start | hunks in the sign column, `<leader>h*` |
| guess-indent.nvim | start | detects indentation per file |
| indent-blankline.nvim, mini.indentscope | start / lazy | indent guides and current scope |
| nvim-treesitter (+ context, ts-autotag) | start / lazy | parsers listed in `lua/custom/lsp/tools.lua` |
| nvim-lspconfig, mason, mason-lspconfig, mason-tool-installer | start / lazy | servers for the languages in `/mnt/FILES/Projects` |
| conform.nvim | lazy | format on save (stylua, prettier, prettier-plugin-apex) |
| blink.cmp, LuaSnip, blink-copilot, copilot.lua | lazy | completion; Copilot stays (Hermes has no inline provider, `docs/hermes-workflow.md`) |
| telescope.nvim (+ fzf-native, ui-select) | lazy | `<leader>s*` search |
| which-key.nvim | lazy | key hints |
| todo-comments.nvim, fidget.nvim, nvim-web-devicons, plenary.nvim | lazy | small helpers / dependencies |
| bufferline.nvim | lazy | buffer tabs, follows the theme |
| nvim-colorizer.lua | lazy | colour swatches in CSS/Lua |
| multicursor.nvim | start | `<leader>n`, `Ctrl+N` multi-cursor |
| yazi.nvim | lazy | file explorer, `<leader>-` (no Oil) |
| lazygit.nvim | lazy | `<leader>gg/gf/gl/gL` |
| diffview.nvim | lazy | Git diff and history, `<leader>gd/gD/gh/gH/gx`; stays because CodeDiff history skips merge commits (`docs/git-diff.md`) |
| codediff.nvim | lazy | Salesforce org-vs-local diff, `<leader>F=` |
| vim-dadbod (+ ui, completion) | lazy | SQL browser, `<leader>db`; kept on demand |
| salesforce-sf-keymaps | start | local spec: `<leader>F*`, code in `lua/custom/salesforce/` |

Language tools (`lua/custom/lsp/tools.lua`): Lua, TypeScript/JavaScript,
Svelte, Apex, StyLua. `rust_analyzer` and `pyright` are enabled only when the
project toolchain provides them.

## Removed

| What | Why |
|---|---|
| `lua/matugen.lua`, `lua/plugins/base16.lua` | old Matugen/base16 theme path; it crashed on startup and is replaced by `lua/custom/theme` |
| `lua/kickstart/plugins/{autopairs,debug,lint,neo-tree,indent_line}.lua` | Kickstart examples never imported by this config |
| `config/editor/nvim/.config/nvim/.github/` | Kickstart's upstream issue templates and CI |
| repo root `6.1`, `=0.3.3`, `=1.17`, `=2`, `=2.27`, `=2.28`, `=2.3.1`, `=20181109-3`, `=4.10` | stray files from a mistyped shell redirect |
| `config/shell/fish/.config/fish/functions/lutris.fish` | **deleted outside this refactor** (not by its scripts or agents). It wrapped `/usr/bin/lutris`, which is not installed. Restore with `git checkout -- config/shell/fish/.config/fish/functions/lutris.fish` if wanted. |
