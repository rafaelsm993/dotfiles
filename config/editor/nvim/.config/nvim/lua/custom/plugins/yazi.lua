-- Neovim's terminal cannot draw WezTerm's inline images, but Yazi trusts the
-- terminal variables and would try anyway (blank preview). Its Wayland overlay
-- (ueberzugpp) is no option either: Hyprland's Lua config rejects the hyprctl
-- calls ueberzugpp uses to float and place its window, so it opens as a tiled
-- window beside the terminal. Hiding both makes Yazi preview with chafa, drawn
-- as text inside the float. Yazi's `cc` copy still reaches the clipboard via
-- OSC 52, which Neovim's terminal forwards. Everything else is untouched.
local OUTER_TERMINAL = {
  'TERM_PROGRAM',
  'TERM_PROGRAM_VERSION',
  'WEZTERM_EXECUTABLE',
  'WEZTERM_EXECUTABLE_DIR',
  'XDG_SESSION_TYPE',
  'WAYLAND_DISPLAY',
  'DISPLAY',
}

local function without_outer_terminal(open)
  return function(...)
    local saved = {}
    for _, name in ipairs(OUTER_TERMINAL) do
      saved[name], vim.env[name] = vim.env[name], nil
    end
    local ok, err = pcall(open, ...)
    for name, value in pairs(saved) do
      vim.env[name] = value
    end
    if not ok then error(err, 0) end
  end
end

---@type LazySpec
return {
  'mikavilpas/yazi.nvim',
  version = '*',
  event = 'VeryLazy',
  dependencies = {
    { 'nvim-lua/plenary.nvim', lazy = true },
  },
  keys = {
    { '<leader>-', mode = { 'n', 'v' }, '<cmd>Yazi<cr>', desc = 'Open yazi at the current file' },
    { '<leader>cw', '<cmd>Yazi cwd<cr>', desc = "Open the file manager in nvim's working directory" },
    { '<c-up>', '<cmd>Yazi toggle<cr>', desc = 'Resume the last yazi session' },
  },
  ---@type YaziConfig | {}
  opts = {
    open_for_directories = false,
    keymaps = { show_help = '<f1>' },
  },
  config = function(_, opts)
    local yazi = require 'yazi'
    yazi.setup(opts)
    -- :Yazi, :Yazi cwd and :Yazi toggle all start Yazi through this function.
    yazi.yazi = without_outer_terminal(yazi.yazi)
  end,
  init = function()
    -- Keep netrw out of the way (https://github.com/mikavilpas/yazi.nvim/issues/802).
    vim.g.loaded_netrwPlugin = 1
  end,
}
