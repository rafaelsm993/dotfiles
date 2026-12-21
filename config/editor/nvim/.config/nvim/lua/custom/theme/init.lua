local read_palette = require 'custom.theme.palette'
local contrast = require 'custom.theme.contrast'
local luminance, readable, apply_reading_highlights = contrast.luminance, contrast.readable, contrast.apply

-- Follow the published palette by default; Tokyo Night when there is none.
-- Theme selection and editor transparency are independent.
local noctalia_palette -- nil = Tokyo Night
local following = true -- <leader>un: override for this Neovim only
local editor_transparent = true

local function apply_editor_theme()
  local palette = noctalia_palette
  if not palette then
    vim.o.background = 'dark'
    require('tokyonight').load { style = 'night', transparent = editor_transparent }
    vim.api.nvim_exec_autocmds('ColorScheme', { pattern = vim.g.colors_name })
    return
  end

  local style = luminance(palette.surface) > luminance(palette.on_surface) and 'day' or 'night'
  vim.o.background = style == 'day' and 'light' or 'dark'
  require('tokyonight').load {
    style = style,
    transparent = editor_transparent,
    cache = false,
    on_colors = function(c)
      c.fg, c.fg_float, c.fg_sidebar = palette.on_surface, palette.on_surface, palette.on_surface
      c.bg, c.bg_dark, c.bg_popup, c.bg_statusline = palette.surface, palette.surface, palette.surface, palette.surface
      c.blue, c.border_highlight, c.info = palette.primary, palette.primary, palette.primary
      c.red, c.error = palette.error, palette.error
    end,
    on_highlights = function(hl, c)
      apply_reading_highlights(hl, c, palette)
      hl.Visual = { fg = palette.on_secondary, bg = palette.secondary }
      hl.TabLineFill = { bg = palette.surface }
      hl.TabLine = { bg = palette.surface, fg = readable(palette.on_surface, palette.surface) }
      hl.TabLineSel = { bg = palette.secondary, fg = readable(palette.on_secondary, palette.secondary), bold = true }
    end,
  }
  vim.api.nvim_exec_autocmds('ColorScheme', { pattern = vim.g.colors_name })
end

-- Re-read the published palette. An unreadable file keeps the current colours.
local function refresh(force)
  local palette = false
  if following then palette = read_palette() end
  if palette == nil then return end
  palette = palette or nil
  if force or not vim.deep_equal(palette, noctalia_palette) then
    noctalia_palette = palette
    apply_editor_theme()
  end
end

vim.keymap.set('n', '<leader>un', function()
  following = not following
  refresh(true)
end, { desc = '[U]I: Toggle [N]octalia palette' })

vim.keymap.set('n', '<leader>uT', function()
  editor_transparent = vim.api.nvim_get_hl(0, { name = 'Normal', link = false }).bg ~= nil
  apply_editor_theme()
end, { desc = '[U]I: [T]oggle Neovim transparency' })

-- Changing the desktop palette, the terminal override or the saved preference
-- reaches every open Neovim without a restart.
if vim.env.XDG_RUNTIME_DIR then
  local timer = vim.uv.new_timer()
  vim.api.nvim_create_autocmd('VimEnter', {
    once = true,
    callback = function() timer:start(0, 750, vim.schedule_wrap(function() refresh() end)) end,
  })
  vim.api.nvim_create_autocmd('VimLeavePre', { once = true, callback = function() timer:close() end })
end

return {
  setup = function()
    require('tokyonight').setup {
      transparent = true,
      on_highlights = function(hl, c)
        apply_reading_highlights(hl, c)
        hl.TabLineFill = { bg = c.bg_dark }
        hl.TabLine = { bg = c.bg, fg = c.fg_dark }
        hl.TabLineSel = { bg = c.bg_highlight, fg = c.fg, bold = true }
      end,
      styles = {
        comments = { italic = false }, -- Disable italics in comments
        sidebars = 'transparent',
        floats = 'transparent',
      },
    }
    vim.cmd.colorscheme 'tokyonight-night'
    refresh()
  end,
}