-- Salesforce development support:
-- • Apex (.cls, .trigger) → filetype detection + apex_ls LSP (via Mason) + treesitter
-- • LWC / Aura (JS, HTML, CSS, XML) → prettier formatting via conform.nvim

---@module 'lazy'
---@type LazySpec
return {
  -- Filetype detection for Salesforce file extensions + treesitter folding for apex
  {
    'nvim-treesitter/nvim-treesitter',
    optional = true,
    init = function()
      vim.filetype.add {
        extension = {
          cls = 'apex',
          trigger = 'apex',
          apex = 'apex',
        },
      }
      vim.api.nvim_create_autocmd('FileType', {
        pattern = 'apex',
        callback = function(args)
          vim.treesitter.start(args.buf, 'apex') -- explicit attach, bypasses nvim-treesitter's get_installed check
          vim.wo.foldmethod = 'expr'
          vim.wo.foldexpr = 'v:lua.vim.treesitter.foldexpr()'
          vim.wo.foldlevel = 99 -- start with all folds open
          vim.wo.foldtext = "v:lua.require('custom.apex_foldtext').foldtext()"
          vim.wo.fillchars = 'fold: ' -- suppress trailing ··· dots
          -- Remove the Folded background highlight for apex windows only
          vim.api.nvim_set_hl(0, 'ApexFolded', { bg = 'NONE' })
          vim.wo.winhighlight = 'Folded:ApexFolded'
        end,
      })
    end,
  },

  -- Apex LSP: Mason installs the JAR as 'apex-language-server' (requires Java)
  -- apex_ls is NOT in the main servers table to avoid Mason name mismatch.
  -- Uses init (not config) to avoid replacing kickstart's lspconfig config function.
  {
    'neovim/nvim-lspconfig',
    optional = true,
    init = function()
      local jar = vim.fn.stdpath 'data' .. '/mason/share/apex-language-server/apex-jorje-lsp.jar'
      local java = (vim.env.JAVA_HOME and (vim.env.JAVA_HOME .. '/bin/java')) or 'java'
      vim.lsp.config('apex_ls', {
        cmd = {
          java,
          '-cp', jar,
          '-Ddebug.internal.errors=true',
          '-Ddebug.semantic.errors=false',
          '-Ddebug.completion.statistics=false',
          '-Dlwc.typegeneration.disabled=true',
          'apex.jorje.lsp.ApexLanguageServerLauncher',
        },
        filetypes = { 'apex' },
        root_dir = function(bufnr, on_dir)
          on_dir(vim.fs.root(bufnr, { 'sfdx-project.json' }))
        end,
      })
      vim.lsp.enable 'apex_ls'
    end,
  },

  -- Prettier formatting for LWC (JS/HTML/CSS) and Aura (XML) components
  {
    'stevearc/conform.nvim',
    optional = true,
    opts = function(_, opts)
      opts.formatters_by_ft = opts.formatters_by_ft or {}
      opts.formatters_by_ft.javascript = opts.formatters_by_ft.javascript or { 'prettier', stop_after_first = true }
      opts.formatters_by_ft.html = opts.formatters_by_ft.html or { 'prettier', stop_after_first = true }
      opts.formatters_by_ft.css = opts.formatters_by_ft.css or { 'prettier', stop_after_first = true }
      opts.formatters_by_ft.xml = opts.formatters_by_ft.xml or { 'prettier', stop_after_first = true }
      return opts
    end,
  },
}