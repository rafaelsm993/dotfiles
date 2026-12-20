-- Run only against an isolated copy of the plugin checkout. Never edits the live plugin.
local function test()
  local plugin = require 'sf_neovim_dx'
  local release = plugin.lifecycle:begin()
  local root = assert(vim.env.SF_NEOVIM_DX_DIR)
  local file = root .. '/lua/sf_neovim_dx/init.lua'
  local lines = vim.fn.readfile(file)
  table.insert(lines, 1, 'vim.g.sf_dx_reload_proof = (vim.g.sf_dx_reload_proof or 0) + 1')
  assert(vim.fn.writefile(lines, file) == 0)
  -- Wait for the external edit watcher to see it while the operation is held.
  assert(vim.wait(3000, function() return plugin.lifecycle.pending ~= nil end), 'external edit was not queued')
  assert(vim.g.sf_dx_reload_proof == nil, 'reload must wait for active work')
  release()
  assert(vim.wait(4000, function() return vim.g.sf_dx_reload_proof == 1 end), 'Lazy did not reload')
  assert(require 'sf_neovim_dx' ~= plugin, 'Lazy did not clear the old module')
  assert(vim.fn.maparg(' F=', 'n') ~= '' and vim.fn.maparg('gd', 'n') == '')
end
local ok, err = xpcall(test, debug.traceback)
if not ok then
  io.stderr:write(err .. '\n')
  vim.cmd 'cquit'
end
print 'SF_NEOVIM_DX_RELOAD_OK'
vim.cmd 'qa!'
