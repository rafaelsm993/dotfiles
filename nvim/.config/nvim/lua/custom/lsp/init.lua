vim.api.nvim_create_autocmd('LspAttach', {
  group = vim.api.nvim_create_augroup('kickstart-lsp-attach', { clear = true }),
  callback = function(event)
    local map = function(keys, func, desc, mode)
      mode = mode or 'n'
      vim.keymap.set(mode, keys, func, { buffer = event.buf, desc = 'LSP: ' .. desc })
    end

    map('grn', vim.lsp.buf.rename, '[R]e[n]ame')

    map('gra', vim.lsp.buf.code_action, '[G]oto Code [A]ction', { 'n', 'x' })

    map('grD', vim.lsp.buf.declaration, '[G]oto [D]eclaration')

    local client = vim.lsp.get_client_by_id(event.data.client_id)
    if client and client:supports_method('textDocument/documentHighlight', event.buf) then
      local highlight_augroup = vim.api.nvim_create_augroup('kickstart-lsp-highlight', { clear = false })
      vim.api.nvim_create_autocmd({ 'CursorHold', 'CursorHoldI' }, {
        buffer = event.buf,
        group = highlight_augroup,
        callback = vim.lsp.buf.document_highlight,
      })

      vim.api.nvim_create_autocmd({ 'CursorMoved', 'CursorMovedI' }, {
        buffer = event.buf,
        group = highlight_augroup,
        callback = vim.lsp.buf.clear_references,
      })

      vim.api.nvim_create_autocmd('LspDetach', {
        group = vim.api.nvim_create_augroup('kickstart-lsp-detach', { clear = true }),
        callback = function(event2)
          vim.lsp.buf.clear_references()
          vim.api.nvim_clear_autocmds { group = 'kickstart-lsp-highlight', buffer = event2.buf }
        end,
      })
    end

    local type_hover_ft = { svelte = true, typescript = true, typescriptreact = true, javascript = true, javascriptreact = true }
    if client and client:supports_method('textDocument/hover', event.buf) and type_hover_ft[vim.bo[event.buf].filetype] then
      vim.api.nvim_create_autocmd('CursorHold', {
        buffer = event.buf,
        group = vim.api.nvim_create_augroup('type-hover-' .. event.buf, { clear = true }),
        callback = function()
          if vim.fn.mode() ~= 'n' or not vim.fn.expand('<cword>'):match '^[%a_$][%w_$]*$' then return end
          local params = vim.lsp.util.make_position_params(0, client.offset_encoding)
          client:request('textDocument/hover', params, function(err, result)
            if err or not (result and result.contents) then return end
            local lines = vim.lsp.util.convert_input_to_markdown_lines(result.contents)
            if #lines == 0 then return end
            local text = table.concat(lines, '\n')
            local _, win = vim.lsp.util.open_floating_preview(lines, 'markdown', {
              border = 'rounded',
              focusable = false,
              focus_id = 'type-hover',
              max_width = 80,
              max_height = 12,
              close_events = { 'CursorMoved', 'InsertEnter', 'BufLeave' },
            })
            if text:match '%f[%w]any%f[%W]' or text:match '%f[%w]unknown%f[%W]' then vim.wo[win].winhighlight = 'FloatBorder:DiagnosticWarn' end
          end, event.buf)
        end,
      })
    end

    if client and client:supports_method('textDocument/inlayHint', event.buf) then
      map('<leader>th', function() vim.lsp.inlay_hint.enable(not vim.lsp.inlay_hint.is_enabled { bufnr = event.buf }) end, '[T]oggle Inlay [H]ints')
    end
  end,
})

local servers = {
  ts_ls = {}, -- JavaScript / TypeScript — powers gd, hover, references for LWC and JS files
  svelte = {}, -- .svelte files: completion, hover, diagnostics for <script> (TS/JS), markup and <style>
  lua_ls = {
    on_init = function(client)
      client.server_capabilities.documentFormattingProvider = false -- Disable formatting (formatting is done by stylua)

      if client.workspace_folders then
        local path = client.workspace_folders[1].name
        if path ~= vim.fn.stdpath 'config' and (vim.uv.fs_stat(path .. '/.luarc.json') or vim.uv.fs_stat(path .. '/.luarc.jsonc')) then return end
      end

      client.config.settings.Lua = vim.tbl_deep_extend('force', client.config.settings.Lua, {
        runtime = {
          version = 'LuaJIT',
          path = { 'lua/?.lua', 'lua/?/init.lua' },
        },
        workspace = {
          checkThirdParty = false,
          library = vim.tbl_extend('force', vim.api.nvim_get_runtime_file('', true), {
            '${3rd}/luv/library',
            '${3rd}/busted/library',
          }),
        },
      })
    end,
    settings = {
      Lua = {
        format = { enable = false }, -- Disable formatting (formatting is done by stylua)
      },
    },
  },
}

if vim.fn.executable 'rust-analyzer' == 1 then servers.rust_analyzer = {} end
if vim.fn.executable 'pyright-langserver' == 1 then servers.pyright = {} end
local tools = require 'custom.lsp.tools'
require('mason-tool-installer').setup { ensure_installed = tools.packages, run_on_start = not vim.env.DOTFILES_TEST_ROOT }
for name, server in pairs(servers) do
  vim.lsp.config(name, server)
  vim.lsp.enable(name)
end
