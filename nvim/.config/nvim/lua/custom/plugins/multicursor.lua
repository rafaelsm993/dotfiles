-- Multiple cursors, VS Code Ctrl+D style. <C-n> is the vim-visual-multi convention
-- (Ctrl+D is taken by half-page scroll; blink's <C-n> is insert-mode only).
--   <C-n>      add a cursor at the next match of the word / selection
--   <leader>n  add cursors at every match in the buffer (VS Code Ctrl+Shift+L)
--   while several cursors exist:
--     q        skip this match and jump to the next one
--     <Esc>    back to a single cursor
-- With the cursors placed, edit as usual: `ciw`, `c` on a selection, `A`, `.`...
---@module 'lazy'
---@type LazySpec
return {
  'jake-stewart/multicursor.nvim',
  branch = '1.0',
  config = function()
    local mc = require 'multicursor-nvim'
    mc.setup()

    local set = vim.keymap.set
    set({ 'n', 'x' }, '<C-n>', function() mc.matchAddCursor(1) end, { desc = 'Multicursor: add next match' })
    set({ 'n', 'x' }, '<leader>n', mc.matchAllAddCursors, { desc = 'Multicursor: add all matches' })

    -- Only active while there is more than one cursor.
    mc.addKeymapLayer(function(layerSet)
      layerSet({ 'n', 'x' }, 'q', function() mc.matchSkipCursor(1) end)
      layerSet('n', '<Esc>', function()
        if not mc.cursorsEnabled() then
          mc.enableCursors()
        else
          mc.clearCursors()
        end
      end)
    end)

    local hl = vim.api.nvim_set_hl
    hl(0, 'MultiCursorCursor', { reverse = true })
    hl(0, 'MultiCursorVisual', { link = 'Visual' })
    hl(0, 'MultiCursorSign', { link = 'SignColumn' })
    hl(0, 'MultiCursorMatchPreview', { link = 'Search' })
    hl(0, 'MultiCursorDisabledCursor', { reverse = true })
    hl(0, 'MultiCursorDisabledVisual', { link = 'Visual' })
    hl(0, 'MultiCursorDisabledSign', { link = 'SignColumn' })
  end,
}
