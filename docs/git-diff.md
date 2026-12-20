# Git diff in Neovim: Diffview stays, CodeDiff is not a drop-in yet

Plan step F5 asked whether CodeDiff (`esmuellert/codediff.nvim`) can replace
Diffview (`sindrets/diffview.nvim`) behind the existing shortcuts without
changing their behaviour. It cannot yet: CodeDiff's history views never list
merge commits. `lua/custom/plugins/git.lua` is therefore unchanged, and CodeDiff
remains in use only for the Salesforce org diff (`<leader>F=`).

Measured with codediff.nvim v4.2.2 (`5e9cbc1`), diffview.nvim `4516612`,
Neovim 0.13.0, git 2.56.1, headless, against scratch repositories under `$TMPDIR`.

## What is tested

`tests/nvim/test_git.lua` builds a scratch repository (six commits, one of them
a hand-resolved conflict merge, plus staged, unstaged and untracked changes) and
checks two things:

1. **The contract of the shortcuts**, through the real mappings and independent
   of the plugin: file list, content of both diff panes, which pane is editable,
   and that `<leader>gx` returns to the file and is a no-op outside a diff view.
2. **The CodeDiff equivalents against the same specs**, with the one known gap
   named explicitly. If CodeDiff starts listing merge commits, the test prints a
   line starting with `F5:`.

| Key | Today (Diffview) | CodeDiff equivalent | Same result? |
| --- | --- | --- | --- |
| `<leader>gd` | `DiffviewOpen` | `CodeDiff` | yes |
| `<leader>gD` | `DiffviewOpen HEAD~1` | `CodeDiff HEAD~1` | yes |
| `<leader>gh` | `DiffviewFileHistory %` | `CodeDiff history HEAD %` | **no**: merge commits missing |
| `<leader>gH` | `DiffviewFileHistory` | `CodeDiff history HEAD` | **no**: merge commits missing |
| `<leader>gx` | `DiffviewClose` | `:CodeDiff` only when `require('codediff').get_session()` is set | yes |
| (command) | `DiffviewOpen base...target` | `CodeDiff base...target` | yes |

Closing was also checked with CodeDiff's own `q` and with a plain `:tabclose`:
the session is cleaned up, `CodeDiffClose` carries the tab handle, `q` is only
ever a buffer-local map and is gone afterwards, and unsaved edits in the file
buffer survive.

## The blocking gap: merge commits are missing from history

File history of a file whose conflict was resolved by hand in merge `h4`
(panel header and commit rows, condensed):

```
DiffviewFileHistory %     File History (4)          h4 merge side (conflict resolved), h3, h2, h1
CodeDiff history %        File History: m.txt (3)   h3, h2, h1
```

Repository history with one merge commit (condensed):

```
DiffviewFileHistory       File History (6)     c6, c5 merge feature, c4, c3, c2, c1
CodeDiff history          Commit History (5)   c6, c4, c3, c2, c1
```

The content of a hand-resolved merge exists in no other commit, so it cannot be
reviewed from CodeDiff history at all. The cause is
`lua/codediff/commands/handlers/history.lua`, which always passes
`no_merges = true` (`git log --no-merges`). There is no flag, option or public
API parameter to change it.

With the trial mapping from the table applied, the contract test fails exactly
there (panel text abridged):

```
tests/nvim/test_git.lua:78: <leader>gh: panel lacks "c5 merge feature"
  backend = "codediff-history",
  panel = "File History: a.txt (4) | c6 a four | c3 feature | c2 a upper | c1 base"
```

## Differences that a migration would have to handle

These do not block on their own; each has a supported answer or is a deliberate
trade-off.

- **History length.** `:CodeDiff history` stops at 100 commits. Passing a range
  lifts the limit: `history` listed 100 of 133 commits, `history HEAD` all 133;
  for one file 100 versus 130. Diffview's default cap is 256 (read from its
  config, not measured: its panel does not finish loading long histories in
  headless mode).
- **Clean working tree.** Diffview opens an empty view. CodeDiff prints
  `No changes to show` and opens nothing unless `explorer.open_on_empty = true`.
- **Close.** `:CodeDiff` without arguments toggles: inside a view it closes,
  elsewhere it opens the explorer. `<leader>gx` needs the session check from the
  table to stay a no-op outside a diff view.
- **Index pane.** Diffview's index side is an editable buffer. CodeDiff's is
  read-only; staging goes through `-` (file) and `<leader>hs` / `<leader>hu` /
  `<leader>hr` (hunk). While a view is open these, and `]c` / `[c`, replace the
  gitsigns maps of the same name on the file buffer; the gitsigns maps are back
  after closing.
- **Untracked files.** `:CodeDiff HEAD~1` lists untracked files as well;
  `DiffviewOpen HEAD~1` does not.
- **Keys inside the view.** Next and previous file are `]f` / `[f` instead of
  `<Tab>` / `<S-Tab>`. The panels share `<CR>`, `-`, `R`, `S`, `U`, `X`, `i`,
  `gf`, `g?`, `<leader>e`, `<leader>b` and the fold keys.
- **Native watcher download.** The first explorer or history view makes CodeDiff
  download a `codediff-watcher` binary from its GitHub releases into the plugin
  directory. The Salesforce diff (`CodeDiff file a b`) does not request it.
  Setting `CODEDIFF_WATCHER_NO_AUTO_INSTALL=1` skips the download and falls back
  to a 500 ms polling timer. The variable is not mentioned in the plugin's
  README or help file. `test_git.lua` sets it so the suite never needs the
  network.

## If the gap is accepted or fixed upstream

Replace the Diffview spec in `git.lua` with this fragment (lazy.nvim merges it
into the spec in `codediff.lua`), then run `./tests/run_all.sh`. Part 1 of the
test must pass unchanged, including the merge commit rows.

```lua
{
  'esmuellert/codediff.nvim',
  opts = { explorer = { open_on_empty = true } },
  keys = {
    { '<leader>gd', '<cmd>CodeDiff<cr>',                desc = '[G]it: diff working tree' },
    { '<leader>gD', '<cmd>CodeDiff HEAD~1<cr>',         desc = '[G]it: diff vs last commit' },
    { '<leader>gh', '<cmd>CodeDiff history HEAD %<cr>', desc = '[G]it: file history' },
    { '<leader>gH', '<cmd>CodeDiff history HEAD<cr>',   desc = '[G]it: repo history' },
    { '<leader>gx', function()
        if require('codediff').get_session() then vim.cmd('CodeDiff') end
      end, desc = '[G]it: close diff view' },
  },
}
```

Decide first whether the watcher binary may be downloaded on that machine.
