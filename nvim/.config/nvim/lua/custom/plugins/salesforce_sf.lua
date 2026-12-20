local config = vim.uv.fs_realpath(vim.fn.stdpath 'config' .. '/init.lua')
local dotfiles = config and vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(config))))
-- sf-neovim-dx is its own repository, cloned next to the dotfiles (bootstrap `projects` phase).
local plugin_dir = vim.env.SF_NEOVIM_DX_DIR or (dotfiles and vim.fs.dirname(dotfiles) .. '/sf-neovim-dx')
if not plugin_dir or not vim.uv.fs_stat(plugin_dir .. '/lua/sf_neovim_dx/init.lua') then
  return {} -- not cloned on this machine: ./bootstrap.fish --profile desktop --only projects
end

local configured = false

---@module 'lazy'
---@type LazySpec
return {
  {
    -- which-key: register the <leader>F group label only (descriptions come from sf_neovim_dx's keymaps)
    'folke/which-key.nvim',
    optional = true,
    opts = function(_, opts)
      opts.spec = opts.spec or {}
      vim.list_extend(opts.spec, {
        { '<leader>F', group = '[F]orce / Salesforce', icon = '☁' },
        { '<leader>F', group = '[F]orce / Salesforce', icon = '☁', mode = 'v' },
      })
      return opts
    end,
  },
  {
    -- Load the working tree directly, without a second lazy.nvim checkout.
    dir = plugin_dir,
    name = 'sf-neovim-dx',
    main = 'sf_neovim_dx',
    lazy = false,
    init = function()
      -- sf is a mise npm tool: make it reachable when Neovim starts without mise's shims on PATH.
      if vim.fn.has 'win32' == 0 and vim.fn.executable 'sf' == 0 then
        local data_home = vim.env.XDG_DATA_HOME or vim.fn.expand '~/.local/share'
        local shims = (vim.env.MISE_DATA_DIR or data_home .. '/mise') .. '/shims'
        if vim.fn.executable(shims .. '/sf') == 1 then
          local path = vim.env.PATH
          vim.env.PATH = path and path ~= '' and (path .. ':' .. shims) or shims
        end
      end
    end,
    config = function()
      local function setup()
        configured = true
        local sf = require 'sf_neovim_dx'
        sf.setup()
        sf.stop_watch = require('sf_neovim_dx.mirror').attach(plugin_dir, sf.lifecycle, function() vim.cmd 'Lazy reload sf-neovim-dx' end)
      end
      if configured or vim.v.vim_did_enter == 1 then
        setup() -- :Lazy reload
      else
        vim.api.nvim_create_autocmd('User', { pattern = 'LazyDone', once = true, callback = setup })
      end
    end,
  },
}
