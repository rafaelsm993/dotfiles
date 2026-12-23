return {
  {
    'akinsho/bufferline.nvim',
    event = 'VimEnter',
    dependencies = { 'nvim-tree/nvim-web-devicons' },
    config = function()
      require('bufferline').setup {
        options = {
          diagnostics             = 'nvim_lsp',
          show_buffer_close_icons = true,
          show_close_icon         = false,
          separator_style         = 'thin',
          always_show_bufferline  = true,
          -- Keep windows and tab pages (an open CodeDiff tab) when closing buffers.
          close_command           = function(buf) require('custom.buffers').close(buf) end,
          right_mouse_command     = function(buf) require('custom.buffers').close(buf) end,
          offsets = {
            { filetype = 'NvimTree', text = 'File Explorer', highlight = 'Directory' },
          },
        },
        highlights = function(defaults)
          local inactive = vim.api.nvim_get_hl(0, { name = 'TabLine', link = false })
          local active = vim.api.nvim_get_hl(0, { name = 'TabLineSel', link = false })
          local fill = vim.api.nvim_get_hl(0, { name = 'TabLineFill', link = false }).bg
          if not (inactive.bg and active.bg and fill) then return {} end

          local function hex(color) return color and ('#%06x'):format(color) end
          local background, selected, strip = hex(inactive.bg), hex(active.bg), hex(fill)
          local highlights = {}
          for name in pairs(defaults.highlights) do
            highlights[name] = { bg = name:match('_selected$') and selected or background }
          end
          for _, name in ipairs { 'background', 'buffer_visible', 'tab', 'close_button', 'close_button_visible' } do
            highlights[name].fg = hex(inactive.fg)
          end
          for _, name in ipairs { 'buffer_selected', 'tab_selected', 'close_button_selected' } do
            highlights[name].fg = hex(active.fg)
          end
          highlights.fill.bg = strip
          highlights.tab_close.bg = strip
          highlights.trunc_marker.bg = strip
          -- A thin divider sits on the strip, not on either adjacent tab.
          for _, name in ipairs { 'separator', 'separator_visible', 'separator_selected', 'tab_separator', 'tab_separator_selected' } do
            highlights[name] = { bg = strip, fg = selected }
          end
          return highlights
        end,
      }
    end,
    keys = {
      { '<S-l>',      '<cmd>BufferLineCycleNext<cr>',      desc = 'Next buffer tab' },
      { '<S-h>',      '<cmd>BufferLineCyclePrev<cr>',      desc = 'Prev buffer tab' },
      { '<M-S-l>',    '<cmd>BufferLineMoveNext<cr>',       desc = '[B]uffer: move right' },
      { '<M-S-h>',    '<cmd>BufferLineMovePrev<cr>',       desc = '[B]uffer: move left' },
      { '<leader>bx', function() require('custom.buffers').close(0) end, desc = '[B]uffer: close' },
      { '<leader>bX', '<cmd>BufferLineCloseOthers<cr>',    desc = '[B]uffer: close others' },
      { '<leader>bp', '<cmd>BufferLineTogglePin<cr>',      desc = '[B]uffer: pin/unpin' },
      { '<leader>b1', '<cmd>BufferLineGoToBuffer 1<cr>',   desc = '[B]uffer: go to 1' },
      { '<leader>b2', '<cmd>BufferLineGoToBuffer 2<cr>',   desc = '[B]uffer: go to 2' },
      { '<leader>b3', '<cmd>BufferLineGoToBuffer 3<cr>',   desc = '[B]uffer: go to 3' },
      { '<leader>b4', '<cmd>BufferLineGoToBuffer 4<cr>',   desc = '[B]uffer: go to 4' },
      { '<leader>b5', '<cmd>BufferLineGoToBuffer 5<cr>',   desc = '[B]uffer: go to 5' },
    },
  },
}
