assert(not vim.lsp.is_enabled('stylua'), 'StyLua is a formatter, not an LSP')
local tools = require 'custom.lsp.tools'
assert(vim.tbl_contains(tools.packages,'apex-language-server'))
assert(vim.tbl_contains(tools.packages,'stylua'))
assert(not vim.tbl_contains(tools.parsers,'c'))
for _,lang in ipairs({'apex','typescript','javascript','css','svelte','lua'}) do assert(vim.tbl_contains(tools.parsers,lang),lang) end
local plugins = require('lazy.core.config').plugins
assert(plugins['yazi.nvim'] and not plugins['oil.nvim'])
local opts = require('lazy.core.plugin').values(plugins['blink.cmp'],'opts',false)
for _,src in ipairs({'lsp','path','snippets','copilot'}) do assert(vim.tbl_contains(opts.sources.default,src),src) end
